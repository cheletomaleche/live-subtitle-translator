"""Windows WASAPI Loopback audio capture and 16kHz mono PCM resampling."""

from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass
from typing import Callable

import numpy as np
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


def _resample_to_16k_mono(audio_bytes: bytes, src_rate: int, src_channels: int) -> tuple[bytes, float]:
    """Convert raw int16 PCM bytes to 16kHz mono int16 PCM bytes and return (pcm_bytes, rms)."""
    samples = np.frombuffer(audio_bytes, dtype=np.int16)
    if samples.size == 0:
        return b"", 0.0

    if src_channels > 1:
        # Trim any incomplete frame and average channels to mono
        usable = (samples.size // src_channels) * src_channels
        mono = samples[:usable].reshape(-1, src_channels).astype(np.float32).mean(axis=1)
    else:
        mono = samples.astype(np.float32)

    rms = float(np.sqrt(np.mean(np.square(mono)))) / 32768.0 if mono.size else 0.0

    if src_rate != TARGET_SAMPLE_RATE and mono.size > 1:
        target_len = max(1, int(round(mono.size * TARGET_SAMPLE_RATE / src_rate)))
        x_old = np.linspace(0.0, 1.0, num=mono.size, endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
        mono = np.interp(x_new, x_old, mono)

    pcm16 = np.clip(np.round(mono), -32768, 32767).astype(np.int16)
    return pcm16.tobytes(), rms


class WasapiLoopbackCapturer:
    """Captures system audio via WASAPI loopback and pushes 16kHz mono PCM chunks to a queue."""

    def __init__(
        self,
        device_index: int | None = None,
        silence_threshold: float = 0.004,
        silence_hangover_sec: float = 0.45,
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        self.device_index = device_index
        self.silence_threshold = silence_threshold
        self.silence_hangover_sec = silence_hangover_sec
        self.on_error = on_error

        self.audio_queue: queue.Queue[bytes | None] = queue.Queue(maxsize=100)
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
        try:
            dev = self._resolve_device(p)
            self.active_device_name = dev.get("name", "Unknown Loopback")
            src_rate = int(dev.get("defaultSampleRate", 48000))
            src_channels = max(1, int(dev.get("maxInputChannels", 2)))
            frames_per_buffer = max(256, int(src_rate * CHUNK_DURATION_MS / 1000))

            stream = p.open(
                format=pyaudio.paInt16,
                channels=src_channels,
                rate=src_rate,
                frames_per_buffer=frames_per_buffer,
                input=True,
                input_device_index=dev["index"],
            )

            speaking = False
            last_voice_time = 0.0

            while not self._stop_event.is_set():
                raw = stream.read(frames_per_buffer, exception_on_overflow=False)
                pcm16, rms = _resample_to_16k_mono(raw, src_rate, src_channels)
                if not pcm16:
                    continue

                now = time.monotonic()
                if rms >= self.silence_threshold:
                    speaking = True
                    last_voice_time = now
                    self._put_item(pcm16)
                elif speaking:
                    if now - last_voice_time <= self.silence_hangover_sec:
                        self._put_item(pcm16)
                    else:
                        speaking = False
                        # None signals end-of-speech turn for Hybrid VAD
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
