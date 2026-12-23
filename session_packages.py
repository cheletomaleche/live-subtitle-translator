"""T-016 package edition: five session packages, dual-track recording,
end-of-session outputs (text / audio / summary). Pure logic + WAV I/O,
no Qt and no network, so it is unit-testable off Windows.

Packages (supervisor decision, war room #310-#329):
  1) record only
  2) record + transcript
  3) record + transcript + translation
  4) transcript only (no audio file kept)
  5) transcript + translation (no audio file kept)

Recording packages (1/2/3) must show the privacy reminder before every
recording start; confirm starts, cancel does not; no "don't show again".
Packages 4/5 keep no audio file and show no reminder.
No speaker diarization anywhere.
"""
from __future__ import annotations

import array
import re
import shutil
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

SAMPLE_RATE = 16000
PRIVACY_REMINDER_ZH = "即將開始錄音。請確認你已取得對方同意，並遵守當地錄音相關法規。"
PRIVACY_REMINDER_EN = (
    "Recording is about to start. Please confirm you have the other "
    "party's consent and that you comply with local recording laws."
)


@dataclass(frozen=True)
class SessionPackage:
    id: int
    record: bool
    transcript: bool
    translation: bool

    @property
    def needs_privacy_reminder(self) -> bool:
        return self.record


PACKAGES: dict[int, SessionPackage] = {
    1: SessionPackage(1, record=True, transcript=False, translation=False),
    2: SessionPackage(2, record=True, transcript=True, translation=False),
    3: SessionPackage(3, record=True, transcript=True, translation=True),
    4: SessionPackage(4, record=False, transcript=True, translation=False),
    5: SessionPackage(5, record=False, transcript=True, translation=True),
}


def get_package(package_id: int) -> SessionPackage:
    if package_id not in PACKAGES:
        raise ValueError(f"unknown package: {package_id!r} (expected 1-5)")
    return PACKAGES[package_id]


class DualTrackRecorder:
    """Collects remote (app/system) + microphone PCM16 mono 16 kHz tracks.

    Both tracks share one start clock. ``feed`` pads silence when a track
    delivers late (e.g. WASAPI stops sending frames while silent), so the
    two WAVs stay time-aligned instead of drifting apart.
    """

    def __init__(self, sample_rate: int = SAMPLE_RATE) -> None:
        self.sample_rate = sample_rate
        self._lock = threading.Lock()
        self._tracks: dict[str, bytearray] = {"remote": bytearray(), "mic": bytearray()}
        self._started_at: float | None = None
        self._ended_at: float | None = None

    def start(self, now: float | None = None) -> None:
        with self._lock:
            self._started_at = time.monotonic() if now is None else now
            self._ended_at = None
            for buf in self._tracks.values():
                buf.clear()

    @property
    def started(self) -> bool:
        return self._started_at is not None

    def feed(self, track: str, pcm: bytes, now: float | None = None) -> None:
        if track not in self._tracks or not pcm:
            return
        pcm = pcm[: len(pcm) // 2 * 2]
        if not pcm:
            return
        with self._lock:
            if self._started_at is None:
                self._started_at = time.monotonic() if now is None else now
            t = time.monotonic() if now is None else now
            buf = self._tracks[track]
            have_sec = len(buf) / 2 / self.sample_rate
            elapsed = max(0.0, t - self._started_at)
            # Pad only real gaps (>0.25 s); small jitter is left alone so
            # we never insert silence into a continuously-fed track.
            if elapsed - have_sec > 0.25:
                pad_frames = int((elapsed - have_sec) * self.sample_rate)
                buf.extend(b"\x00\x00" * pad_frames)
            buf.extend(pcm)

    def stop(self, now: float | None = None) -> None:
        with self._lock:
            self._ended_at = time.monotonic() if now is None else now

    def duration_sec(self, track: str) -> float:
        with self._lock:
            return len(self._tracks[track]) / 2 / self.sample_rate

    def _aligned(self) -> dict[str, bytes]:
        with self._lock:
            data = {k: bytes(v) for k, v in self._tracks.items()}
            if self._started_at is not None and self._ended_at is not None:
                total = int(max(0.0, self._ended_at - self._started_at) * self.sample_rate) * 2
            else:
                total = max((len(v) for v in data.values()), default=0)
            for k, v in data.items():
                if len(v) < total:
                    data[k] = v + b"\x00" * (total - len(v))
            return data

    def write_wavs(self, out_dir: Path, stem: str = "session") -> dict[str, Path]:
        """Write <stem>_remote.wav, <stem>_mic.wav and a mixed <stem>.wav."""
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        data = self._aligned()
        paths: dict[str, Path] = {}
        for track in ("remote", "mic"):
            path = out_dir / f"{stem}_{track}.wav"
            _write_wav(path, data[track], self.sample_rate)
            paths[track] = path
        mixed = _mix(data["remote"], data["mic"])
        paths["mixed"] = out_dir / f"{stem}.wav"
        _write_wav(paths["mixed"], mixed, self.sample_rate)
        return paths


def _write_wav(path: Path, pcm: bytes, sample_rate: int) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)


def _mix(a: bytes, b: bytes) -> bytes:
    n = max(len(a), len(b)) // 2
    sa, sb = array.array("h"), array.array("h")
    sa.frombytes(a[: len(a) // 2 * 2])
    sb.frombytes(b[: len(b) // 2 * 2])
    out = array.array("h", bytes(2 * n))
    for i in range(n):
        va = sa[i] if i < len(sa) else 0
        vb = sb[i] if i < len(sb) else 0
        out[i] = max(-32768, min(32767, va + vb))
    return out.tobytes()


class MicCapturer:
    """Default-microphone capture (16 kHz mono PCM16) feeding a callback.

    Windows uses pyaudiowpatch, macOS plain PyAudio if installed;
    Linux goes through platform_audio.create_mic_capturer (parec).
    Import is lazy so this module loads anywhere. Errors go to
    ``on_error``, never raise.

    Capture is non-blocking ``stream_callback`` mode; only lifecycle
    calls (acquire/open/start/stop/close/release) go through the
    PortAudio hub -- a blocking read must never enter the hub's single
    thread (it would freeze loopback capture and enumeration too).
    """

    def __init__(
        self,
        on_chunk: Callable[[bytes], None],
        on_error: Callable[[str], None] | None = None,
        sample_rate: int = SAMPLE_RATE,
    ) -> None:
        self.on_chunk = on_chunk
        self.on_error = on_error
        self.sample_rate = sample_rate
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3.0)
            self._thread = None

    def _run(self) -> None:
        try:
            from audio_capture import (
                portaudio_acquire,
                portaudio_call,
                portaudio_release,
                pyaudio,
            )
            if pyaudio is None:
                raise RuntimeError("PortAudio is not installed")
        except Exception as exc:  # noqa: BLE001
            if self.on_error:
                self.on_error(f"Microphone unavailable: {exc}")
            return
        try:
            pa = portaudio_acquire()
        except Exception as exc:  # noqa: BLE001 - report, never die silently
            if self.on_error:
                self.on_error(f"Microphone unavailable: {exc}")
            return
        stream = None
        try:
            def _callback(in_data, frame_count, time_info, status_flags):
                if self._stop.is_set():
                    return (None, pyaudio.paComplete)
                if in_data:
                    self.on_chunk(in_data)
                return (None, pyaudio.paContinue)

            def _open_stream():
                st = pa.open(
                    format=pyaudio.paInt16,
                    channels=1,
                    rate=self.sample_rate,
                    input=True,
                    frames_per_buffer=960,
                    stream_callback=_callback,
                )
                st.start_stream()
                return st

            stream = portaudio_call(_open_stream)
            while not self._stop.is_set():
                self._stop.wait(timeout=0.1)
        except Exception as exc:  # noqa: BLE001
            if self.on_error and not self._stop.is_set():
                self.on_error(f"Microphone error: {exc}")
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
            except Exception as exc:  # noqa: BLE001 - e.g. hub timeout
                if self.on_error and not self._stop.is_set():
                    self.on_error(f"Microphone close error: {exc}")
            finally:
                try:
                    portaudio_release()
                except Exception as exc:  # noqa: BLE001
                    if self.on_error and not self._stop.is_set():
                        self.on_error(f"Microphone release error: {exc}")


def build_summary(entries: Iterable[dict], max_points: int = 8) -> str:
    """Extractive summary from transcript entries (local, no API cost).

    Picks the longest distinct utterances in original order. Honest
    scope: this is a key-points extract, not an AI-written abstract.
    """
    seen: set[str] = set()
    scored: list[tuple[int, int, str]] = []
    for idx, e in enumerate(entries):
        text = (e.get("original") or e.get("translated") or "").strip()
        text = re.sub(r"\s+", " ", text)
        if len(text) < 8 or text in seen:
            continue
        seen.add(text)
        scored.append((idx, len(text), text))
    if not scored:
        return ""
    top = sorted(scored, key=lambda s: -s[1])[:max_points]
    top.sort(key=lambda s: s[0])
    return "\n".join(f"- {text}" for _, _, text in top)


@dataclass
class SessionOutputs:
    package_id: int
    directory: Path
    text_path: Path | None = None
    audio_paths: dict[str, Path] | None = None
    summary_path: Path | None = None  # AI meeting minutes file (T-017)
    minutes_source: str = ""          # "ai" or "local"
    minutes_error: str = ""


def finalize_session(
    package: SessionPackage,
    out_dir: Path,
    entries: list[dict],
    recorder: DualTrackRecorder | None,
    *,
    stem: str = "session",
    header_lines: list[str] | None = None,
    minutes_generator: Callable[[list[dict]], object] | None = None,
) -> SessionOutputs:
    """Write the final outputs for a finished session.

    Text (final transcript, translation only when the package includes
    it) and meeting minutes are written when the package has a
    transcript (2/3/4/5); audio only when the package records.
    Packages 4/5 never write audio; package 1 (no transcript) gets no
    minutes. ``minutes_generator`` returns a meeting_minutes
    MinutesResult (AI by default); without one, or when it reports the
    local fallback, the extractive summary is written and labelled as
    NOT AI meeting minutes.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = SessionOutputs(package_id=package.id, directory=out_dir)

    if package.record and recorder is not None:
        outputs.audio_paths = recorder.write_wavs(out_dir, stem=stem)

    if package.transcript:
        lines: list[str] = list(header_lines or [])
        if lines:
            lines.append("")
        for e in entries:
            lines.append(f"### [{e.get('time_str', '')}]")
            if e.get("original"):
                lines.append(f"- Original: {e['original']}")
            if package.translation and e.get("translated"):
                lines.append(f"- Translation: {e['translated']}")
            lines.append("")
        outputs.text_path = out_dir / f"{stem}_transcript.md"
        outputs.text_path.write_text("\n".join(lines), encoding="utf-8")

        result = None
        if minutes_generator is not None:
            try:
                result = minutes_generator(entries)
            except Exception as exc:  # noqa: BLE001 - fall back to local
                outputs.minutes_error = str(exc)
        if result is not None and getattr(result, "source", "") == "ai":
            outputs.minutes_source = "ai"
            outputs.minutes_error = getattr(result, "error", "") or ""
            body = result.text
            header = "# AI Meeting Minutes / AI 會議紀要\n\n"
            provider = getattr(result, "provider", "")
            model = getattr(result, "model", "")
            if provider:
                header += f"<!-- generated by {provider} ({model}) -->\n\n"
            if outputs.minutes_error:
                header += f"<!-- note: {outputs.minutes_error} -->\n\n"
        else:
            outputs.minutes_source = "local"
            if result is not None:
                outputs.minutes_error = getattr(result, "error", "") or outputs.minutes_error
                body = result.text
            else:
                body = build_summary(entries)
            header = (
                "# Local Key-Points Extract / 本機重點節錄"
                "（非 AI 會議紀要 / NOT AI meeting minutes）\n\n"
            )
            # Never inject raw multi-line API error JSON into user-visible minutes.
        outputs.summary_path = out_dir / f"{stem}_minutes.md"
        outputs.summary_path.write_text(
            header + (body or "(no transcript content)") + "\n",
            encoding="utf-8",
        )
    return outputs


def copy_selected_outputs(
    outputs: SessionOutputs,
    dest_dir: Path,
    *,
    want_text: bool,
    want_audio: bool,
    want_summary: bool,
) -> list[Path]:
    """Copy the user-selected end-of-session outputs to ``dest_dir``."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    copied: list[Path] = []
    picks: list[Path] = []
    if want_text and outputs.text_path:
        picks.append(outputs.text_path)
    if want_summary and outputs.summary_path:
        picks.append(outputs.summary_path)
    if want_audio and outputs.audio_paths:
        picks.extend(outputs.audio_paths.values())
    for src in picks:
        dst = dest_dir / src.name
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
        copied.append(dst)
    return copied
