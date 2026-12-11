"""Windows WASAPI Loopback audio capture and 16kHz mono PCM resampling (zero-numpy, callback mode)."""

from __future__ import annotations

import array
import math
import queue
import threading
import time
from dataclasses import dataclass
from typing import Callable

try:
    import audioop
except ImportError:
    audioop = None  # Python 3.13+ fallback uses stdlib array

import pyaudiowpatch as pyaudio


TARGET_SAMPLE_RATE = 16000
CHUNK_DURATION_MS = 60  # 60ms chunks for lower latency


@dataclass
class LoopbackDevice:
    index: int
    name: str
    sample_rate: int
    channels: int
    is_default: bool = False


def list_loopback_devices() -> list[LoopbackDevice]:
    """Return available Windows WASAPI loopback devices."""
    devices: list[LoopbackDevice] = []
    p = pyaudio.PyAudio()
    try:
        try:
            wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
        except OSError:
            return devices

        default_out_idx = wasapi_info.get("defaultOutputDevice", -1)
        default_out_name = ""
        if default_out_idx >= 0:
            default_out_name = p.get_device_info_by_index(default_out_idx).get("name", "")

        for i in range(p.get_device_count()):
            info = p.get_device_info_by_index(i)
            if info.get("hostApi") == wasapi_info["index"] and info.get("isLoopbackDevice", False):
                name = info.get("name", f"Device {i}")
                devices.append(
                    LoopbackDevice(
                        index=i,
                        name=name,
                        sample_rate=int(info.get("defaultSampleRate", 48000)),
                        channels=max(1, int(info.get("maxInputChannels", 2))),
                        is_default=bool(default_out_name and default_out_name in name),
                    )
                )
    finally:
        p.terminate()
    return devices


def _downmix_to_mono_int16(audio_bytes: bytes, src_channels: int) -> bytes:
    """Convert multi-channel int16 PCM bytes to mono int16 PCM bytes."""
    if src_channels <= 1:
        return audio_bytes
    if src_channels == 2 and audioop is not None:
        return audioop.tomono(audio_bytes, 2, 0.5, 0.5)

    samples = array.array("h")
    samples.frombytes(audio_bytes)
    n_frames = len(samples) // src_channels
    mono = array.array("h", [0] * n_frames)
    for i in range(n_frames):
        base = i * src_channels
        total = 0
        for c in range(src_channels):
            total += samples[base + c]
        mono[i] = total // src_channels
    return mono.tobytes()


def _resample_to_16k_mono(
    audio_bytes: bytes,
    src_rate: int,
    src_channels: int,
    ratecv_state=None,
) -> tuple[bytes, float, object]:
    """Convert raw int16 PCM bytes to 16kHz mono int16 PCM bytes and return (pcm_bytes, rms, new_state)."""
    if not audio_bytes:
        return b"", 0.0, ratecv_state

    mono_bytes = _downmix_to_mono_int16(audio_bytes, src_channels)
    if not mono_bytes:
        return b"", 0.0, ratecv_state

    if audioop is not None:
        rms = audioop.rms(mono_bytes, 2) / 32768.0
        if src_rate != TARGET_SAMPLE_RATE:
            resampled, ratecv_state = audioop.ratecv(
                mono_bytes, 2, 1, src_rate, TARGET_SAMPLE_RATE, ratecv_state
            )
            return resampled, rms, ratecv_state
        return mono_bytes, rms, ratecv_state

    # Pure-Python fallback (Python 3.13+ without audioop)
    samples = array.array("h")
    samples.frombytes(mono_bytes)
    n = len(samples)
    if n == 0:
        return b"", 0.0, ratecv_state
    rms = math.sqrt(sum(s * s for s in samples) / n) / 32768.0
    if src_rate == TARGET_SAMPLE_RATE or n < 2:
        return mono_bytes, rms, ratecv_state

    target_len = max(1, int(round(n * TARGET_SAMPLE_RATE / src_rate)))
    out = array.array("h", [0] * target_len)
    scale = (n - 1) / max(1, target_len - 1)
    for i in range(target_len):
        pos = i * scale
        idx = int(pos)
        frac = pos - idx
        if idx + 1 < n:
            val = samples[idx] * (1.0 - frac) + samples[idx + 1] * frac
        else:
            val = samples[idx]
        out[i] = max(-32768, min(32767, int(round(val))))
    return out.tobytes(), rms, ratecv_state


class WasapiLoopbackCapturer:
    """Captures system audio via non-blocking WASAPI loopback callback and emits 16kHz mono PCM chunks."""

    def __init__(
        self,
        device_index: int | None = None,
        silence_threshold: float = 0.0015,
        silence_hangover_sec: float = 0.45,
        max_utterance_sec: float = 12.0,
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        self.device_index = device_index
        self.silence_threshold = silence_threshold
        self.silence_hangover_sec = silence_hangover_sec
        self.max_utterance_sec = max_utterance_sec
        self.on_error = on_error

        self.audio_queue: queue.Queue[bytes | None] = queue.Queue(maxsize=150)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.active_device_name: str = ""

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _resolve_device(self, p: pyaudio.PyAudio) -> dict:
        if self.device_index is not None:
            return p.get_device_info_by_index(self.device_index)

        wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
        default_speakers = p.get_device_info_by_index(wasapi_info["defaultOutputDevice"])
        if not default_speakers.get("isLoopbackDevice", False):
            for loopback in p.get_loopback_device_info_generator():
                if default_speakers["name"] in loopback["name"]:
                    return loopback
        return default_speakers

    def _put_item(self, item: bytes | None) -> None:
        try:
            self.audio_queue.put_nowait(item)
        except queue.Full:
            try:
                self.audio_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self.audio_queue.put_nowait(item)
            except queue.Full:
                pass

    def _run(self) -> None:
        p = pyaudio.PyAudio()
        stream = None
        lock = threading.Lock()
        state = {
            "speaking": False,
            "utterance_start": 0.0,
            "last_voice_time": 0.0,
            "ratecv_state": None,
        }

        try:
            dev = self._resolve_device(p)
            self.active_device_name = dev.get("name", "Unknown Loopback")
            src_rate = int(dev.get("defaultSampleRate", 48000))
            src_channels = max(1, int(dev.get("maxInputChannels", 2)))
            frames_per_buffer = max(256, int(src_rate * CHUNK_DURATION_MS / 1000))

            def _callback(in_data, frame_count, time_info, status_flags):
                if self._stop_event.is_set():
                    return (None, pyaudio.paComplete)
                if not in_data:
                    return (None, pyaudio.paContinue)

                with lock:
                    pcm16, rms, new_state = _resample_to_16k_mono(
                        in_data, src_rate, src_channels, state["ratecv_state"]
                    )
                    state["ratecv_state"] = new_state
                    if not pcm16:
                        return (None, pyaudio.paContinue)

                    now = time.monotonic()
                    if rms >= self.silence_threshold:
                        if not state["speaking"]:
                            state["speaking"] = True
                            state["utterance_start"] = now
                        state["last_voice_time"] = now
                        self._put_item(pcm16)

                        # Flush periodically during continuous audio (e.g. YouTube with BGM)
                        if now - state["utterance_start"] >= self.max_utterance_sec:
                            state["speaking"] = False
                            self._put_item(None)
                    elif state["speaking"]:
                        if now - state["last_voice_time"] <= self.silence_hangover_sec:
                            self._put_item(pcm16)
                        else:
                            state["speaking"] = False
                            self._put_item(None)

                return (None, pyaudio.paContinue)

            stream = p.open(
                format=pyaudio.paInt16,
                channels=src_channels,
                rate=src_rate,
                frames_per_buffer=frames_per_buffer,
                input=True,
                input_device_index=dev["index"],
                stream_callback=_callback,
            )
            stream.start_stream()

            # Watchdog loop: triggers turn-end even when WASAPI stops delivering frames on silence
            while not self._stop_event.is_set():
                time.sleep(0.08)
                with lock:
                    if state["speaking"]:
                        now = time.monotonic()
                        if now - state["last_voice_time"] > self.silence_hangover_sec:
                            state["speaking"] = False
                            self._put_item(None)

        except Exception as exc:
            if self.on_error:
                self.on_error(f"Audio capture error: {exc}")
        finally:
            if stream is not None:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass
            p.terminate()
