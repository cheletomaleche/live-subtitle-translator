"""T-014 step-1 verification probe (Windows only).

Checks, on the supervisor's Windows machine:
  1. A target app (LINE / WhatsApp / Telegram / Muse) is enumerable as a
     Process Loopback target.
  2. Its call audio can be captured via Process Loopback.
  3. The microphone can be captured at the same time, and the two
     tracks stay aligned (sample count vs wall-clock elapsed).

Usage:
    python verify_t014_audio.py --list
    python verify_t014_audio.py --app line.exe --seconds 60
    python verify_t014_audio.py --app WhatsApp.Root.exe --seconds 60
    python verify_t014_audio.py --app Telegram.exe --seconds 60
    python verify_t014_audio.py --app Muse.Root.exe --seconds 60
    (Muse.Root.exe / WhatsApp.Root.exe confirmed on the supervisor's
     Windows machine, 2026-12-22; run --list to see running targets)

Writes verify_out/<app>_remote.wav, <app>_mic.wav and prints a JSON
report (durations, RMS, non-silent ratio, drift). No network, no API
key, nothing is uploaded. Start a real call first, speak on both
sides, then run the probe; afterwards listen to both WAVs.
"""
from __future__ import annotations

import argparse
import array
import json
import math
import sys
import threading
import time
import wave
from pathlib import Path

SAMPLE_RATE = 16000


def _stats(pcm: bytes, elapsed: float) -> dict:
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    seconds = len(samples) / SAMPLE_RATE
    rms = math.sqrt(sum(s * s for s in samples) / len(samples)) / 32768.0 if samples else 0.0
    voiced = sum(1 for s in samples if abs(s) > 328)  # > ~1% full scale
    return {
        "seconds_captured": round(seconds, 3),
        "elapsed_wall": round(elapsed, 3),
        "drift_seconds": round(seconds - elapsed, 3),
        "rms": round(rms, 5),
        "non_silent_ratio": round(voiced / len(samples), 4) if samples else 0.0,
    }


def _write_wav(path: Path, pcm: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="list capturable target apps and exit")
    ap.add_argument("--app", default="line.exe", help="exe name, e.g. line.exe / WhatsApp.Root.exe / Telegram.exe / Muse.Root.exe")
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--out", default="verify_out")
    args = ap.parse_args()

    if sys.platform != "win32":
        print(json.dumps({"ok": False, "error": "Windows only (Process Loopback / WASAPI)"}))
        return 2

    from process_loopback import ProcessLoopbackCapturer, list_audio_target_apps

    apps = list_audio_target_apps()
    if args.list:
        print(json.dumps(
            [{"exe": a.exe_name, "pid": a.pid, "title": a.window_title} for a in apps],
            ensure_ascii=False, indent=2))
        return 0

    target = next((a for a in apps if a.exe_name.lower() == args.app.lower()), None)
    if target is None:
        print(json.dumps({"ok": False, "error": f"{args.app} not found among capturable apps",
                          "found": sorted({a.exe_name for a in apps})}, ensure_ascii=False))
        return 1

    errors: list[str] = []
    # silence_threshold=0: emit every chunk (the stock capturer drops
    # silence for translation, which would break recording/alignment).
    remote = ProcessLoopbackCapturer(
        target_pid=target.pid, target_app_name=target.exe_name,
        silence_threshold=0.0, max_utterance_sec=3600.0,
        on_error=errors.append)

    mic_pcm = bytearray()
    mic_stop = threading.Event()

    def mic_thread() -> None:
        # Lifecycle (acquire/open/start/stop/close/release) goes through
        # the PortAudio hub, same as the app: the remote capturer inits
        # PortAudio concurrently and concurrent native init is the
        # 2026-12-22 access-violation crash. The blocking stream.read()
        # loop stays on THIS probe thread -- never inside the hub, whose
        # single thread must stay free for lifecycle calls.
        from audio_capture import (
            portaudio_acquire,
            portaudio_call,
            portaudio_release,
            pyaudio,
        )

        if pyaudio is None:
            errors.append("mic: PortAudio (pyaudiowpatch) is not installed")
            return
        pa = None
        stream = None
        try:
            pa = portaudio_acquire()

            def _open_stream():
                st = pa.open(format=pyaudio.paInt16, channels=1,
                             rate=SAMPLE_RATE, input=True,
                             frames_per_buffer=960)
                st.start_stream()
                return st

            stream = portaudio_call(_open_stream)
            while not mic_stop.is_set():
                mic_pcm.extend(stream.read(960, exception_on_overflow=False))
        except Exception as exc:  # noqa: BLE001 - report, don't crash probe
            errors.append(f"mic: {exc}")
        finally:
            try:
                if stream is not None:
                    def _close_stream():
                        try:
                            stream.stop_stream()
                            stream.close()
                        except Exception:
                            pass

                    portaudio_call(_close_stream)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"mic close: {exc}")
            finally:
                if pa is not None:
                    try:
                        portaudio_release()
                    except Exception as exc:  # noqa: BLE001
                        errors.append(f"mic release: {exc}")

    remote_pcm = bytearray()
    t0 = time.monotonic()
    remote.start()
    mt = threading.Thread(target=mic_thread, daemon=True)
    mt.start()
    deadline = t0 + args.seconds
    while time.monotonic() < deadline:
        try:
            item = remote.audio_queue.get(timeout=0.2)
        except Exception:
            continue
        if item:
            remote_pcm.extend(item)
    elapsed = time.monotonic() - t0
    remote.stop()
    mic_stop.set()
    mt.join(timeout=3)

    stem = Path(args.app).stem.lower()
    out = Path(args.out)
    _write_wav(out / f"{stem}_remote.wav", bytes(remote_pcm))
    _write_wav(out / f"{stem}_mic.wav", bytes(mic_pcm))
    report = {
        "ok": not errors,
        "app": target.exe_name, "pid": target.pid, "window_title": target.window_title,
        "remote_track": _stats(bytes(remote_pcm), elapsed),
        "mic_track": _stats(bytes(mic_pcm), elapsed),
        "errors": errors,
        "files": [str(out / f"{stem}_remote.wav"), str(out / f"{stem}_mic.wav")],
        "pass_hint": "remote+mic non_silent_ratio > 0 while both sides speak; "
                     "|drift_seconds| small (<0.5s over 60s) and both WAVs intelligible",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
