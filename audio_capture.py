"""Windows WASAPI Loopback audio capture and 16kHz mono PCM resampling (zero-numpy, callback mode)."""

from __future__ import annotations

import array
import concurrent.futures
import math
import queue
import threading
import time
from dataclasses import dataclass
from typing import Callable, TypeVar

from audio_levels import SpeechGate

try:
    import audioop
except ImportError:
    audioop = None  # Python 3.13+ fallback uses stdlib array

try:
    import pyaudiowpatch as pyaudio  # Windows-only wheel
except ImportError:
    try:
        import pyaudio  # macOS fallback: plain PortAudio bindings
    except ImportError:
        pyaudio = None


_T = TypeVar("_T")


class _PortAudioHub:
    """Single-thread owner for all PortAudio lifecycle calls.

    PortAudio is not thread-safe (concurrent Pa_Initialize / Pa_OpenStream /
    Pa_Terminate across threads causes native access violations 0xc0000005),
    and Windows WASAPI binds COM STA affinity to the initializing thread.
    Routing every lifecycle call through one dedicated daemon thread avoids
    both races and COM CO_E_NOTINITIALIZED (-9999) errors when mic recording
    and WASAPI loopback run together.

    HARD RULE (supervisor, 2026-12-22): the hub handles lifecycle calls
    ONLY (create / enumerate / open / start / stop / close / terminate).
    Never route a blocking ``stream.read()`` through it -- one blocking
    read would wedge this single thread and freeze system-audio capture
    and device enumeration with it. Capture runs in non-blocking
    ``stream_callback`` mode (mic and loopback alike); any blocking read
    stays on its own caller thread (see verify_t014_audio.py).
    """

    DEFAULT_TIMEOUT = 10.0  # seconds; lifecycle calls only, never reads

    def __init__(self) -> None:
        self._init_lock = threading.Lock()
        self._q: queue.Queue[tuple[Callable[[], object], concurrent.futures.Future]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._pa = None
        self._refs = 0

    def _ensure_thread(self) -> threading.Thread:
        t = self._thread
        if t is not None and t.is_alive():
            return t
        with self._init_lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._loop, name="PortAudioHub", daemon=True
                )
                self._thread.start()
            return self._thread

    def _loop(self) -> None:
        while True:
            fn, fut = self._q.get()
            if not fut.set_running_or_notify_cancel():
                continue  # caller timed out and cancelled before we started
            try:
                fut.set_result(fn())
            except BaseException as exc:  # noqa: BLE001
                fut.set_exception(exc)

    def call(self, fn: Callable[[], _T],
             timeout: float | None = DEFAULT_TIMEOUT) -> _T:
        """Run ``fn`` on the hub thread; raise TimeoutError on timeout.

        A wedged native call must not wedge the caller too: after
        ``timeout`` seconds the caller gets a TimeoutError it can report
        (on_error / UI) instead of hanging forever. A call still queued
        at timeout is cancelled and never runs; a call already running
        inside native code cannot be interrupted and may still complete
        in the background, but its result is discarded.
        ``timeout=None`` waits forever (avoid in UI paths).
        """
        t = self._ensure_thread()
        if threading.current_thread() is t:
            return fn()
        fut: concurrent.futures.Future = concurrent.futures.Future()
        self._q.put((fn, fut))
        try:
            return fut.result(timeout=timeout)
        except concurrent.futures.TimeoutError:
            fut.cancel()  # no-op if already running; skips it if queued
            raise TimeoutError(
                f"PortAudio hub call timed out after {timeout}s "
                "(native audio call wedged; caller not blocked further)"
            ) from None

    def acquire(self, timeout: float | None = DEFAULT_TIMEOUT):
        if pyaudio is None:
            raise RuntimeError("PortAudio (pyaudiowpatch / pyaudio) is not installed")

        def _do():
            if self._pa is None:
                self._pa = pyaudio.PyAudio()
            self._refs += 1
            return self._pa

        return self.call(_do, timeout=timeout)

    def release(self, timeout: float | None = DEFAULT_TIMEOUT) -> None:
        def _do() -> None:
            self._refs = max(0, self._refs - 1)
            if self._refs == 0 and self._pa is not None:
                try:
                    self._pa.terminate()
                finally:
                    self._pa = None

        self.call(_do, timeout=timeout)


_PA_HUB = _PortAudioHub()


def portaudio_acquire(timeout: float | None = _PortAudioHub.DEFAULT_TIMEOUT):
    """Acquire the shared (refcounted) PortAudio instance via the hub.

    Raises on failure/timeout -- callers must report it (on_error),
    never let it kill a capture thread silently.
    """
    return _PA_HUB.acquire(timeout=timeout)


def portaudio_call(fn: Callable[[], _T],
                   timeout: float | None = _PortAudioHub.DEFAULT_TIMEOUT) -> _T:
    """Execute a PortAudio lifecycle call on the hub owner thread.

    Lifecycle only -- never a blocking stream.read() (see hub docstring).
    Raises TimeoutError after ``timeout`` seconds instead of hanging.
    """
    return _PA_HUB.call(fn, timeout=timeout)


def portaudio_release(timeout: float | None = _PortAudioHub.DEFAULT_TIMEOUT) -> None:
    """Release one reference; last release terminates PortAudio on the hub."""
    _PA_HUB.release(timeout=timeout)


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
    """Return available Windows WASAPI loopback devices ([] elsewhere)."""
    devices: list[LoopbackDevice] = []
    if pyaudio is None or not hasattr(pyaudio, "paWASAPI"):
        return devices
    p = portaudio_acquire()
    try:
        def _enumerate() -> list[LoopbackDevice]:
            found: list[LoopbackDevice] = []
            try:
                wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
            except OSError:
                return found

            default_out_idx = wasapi_info.get("defaultOutputDevice", -1)
            default_out_name = ""
            if default_out_idx >= 0:
                default_out_name = p.get_device_info_by_index(default_out_idx).get("name", "")

            for i in range(p.get_device_count()):
                info = p.get_device_info_by_index(i)
                if info.get("hostApi") == wasapi_info["index"] and info.get("isLoopbackDevice", False):
                    name = info.get("name", f"Device {i}")
                    found.append(
                        LoopbackDevice(
                            index=i,
                            name=name,
                            sample_rate=int(info.get("defaultSampleRate", 48000)),
                            channels=max(1, int(info.get("maxInputChannels", 2))),
                            is_default=bool(default_out_name and default_out_name in name),
                        )
                    )
            return found

        devices = portaudio_call(_enumerate)
    finally:
        portaudio_release()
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
        max_utterance_sec: float = 4.5,
        on_error: Callable[[str], None] | None = None,
        raw_tap: Callable[[bytes], None] | None = None,
        on_silence_warning: Callable[[], None] | None = None,
    ) -> None:
        # raw_tap receives EVERY chunk (incl. silence) for recording;
        # the queue keeps its silence gating for translation.
        # NOTE: system loopback is POST-volume -- muted output is
        # digital silence here. Process loopback (platform_audio auto
        # mode) is the mute-proof path; this is the fallback.
        self.raw_tap = raw_tap
        self.device_index = device_index
        self.silence_threshold = silence_threshold
        self.silence_hangover_sec = silence_hangover_sec
        self.max_utterance_sec = max_utterance_sec
        self.on_error = on_error
        self.on_silence_warning = on_silence_warning
        self.capture_mode = "system"
        self.volume_independent = False
        self._gate = SpeechGate(
            silence_hangover_sec=silence_hangover_sec,
            max_utterance_sec=max_utterance_sec,
            on_silence_warning=on_silence_warning,
        )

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

    def _resolve_device(self, p) -> dict:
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
        if pyaudio is None or not hasattr(pyaudio, "paWASAPI"):
            if self.on_error:
                self.on_error(
                    "WASAPI loopback is Windows-only; use the platform "
                    "capture layer (platform_audio) on this OS.")
            return
        try:
            p = portaudio_acquire()
        except Exception as exc:  # noqa: BLE001 - report, never die silently
            if self.on_error:
                self.on_error(f"Audio capture error: {exc}")
            return
        stream = None
        lock = threading.Lock()
        state = {"ratecv_state": None}

        try:
            dev = portaudio_call(lambda: self._resolve_device(p))
            self.active_device_name = (
                dev.get("name", "Unknown Loopback")
                + " [System loopback · volume-dependent]")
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
                    # Adaptive gate + AGC: low-level speech is lifted
                    # instead of discarded; pure silence (muted output)
                    # is never amplified or queued.
                    items, raw = self._gate.process(pcm16)
                    if self.raw_tap:
                        self.raw_tap(raw)
                    for item in items:
                        self._put_item(item)

                return (None, pyaudio.paContinue)

            def _open_stream():
                st = p.open(
                    format=pyaudio.paInt16,
                    channels=src_channels,
                    rate=src_rate,
                    frames_per_buffer=frames_per_buffer,
                    input=True,
                    input_device_index=dev["index"],
                    stream_callback=_callback,
                )
                st.start_stream()
                return st

            stream = portaudio_call(_open_stream)

            # Watchdog loop: triggers turn-end even when WASAPI stops delivering frames on silence
            while not self._stop_event.is_set():
                time.sleep(0.08)
                with lock:
                    for item in self._gate.poll():
                        self._put_item(item)

        except Exception as exc:
            if self.on_error:
                self.on_error(f"Audio capture error: {exc}")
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
                if self.on_error:
                    self.on_error(f"Audio capture close error: {exc}")
            finally:
                try:
                    portaudio_release()
                except Exception as exc:  # noqa: BLE001
                    if self.on_error:
                        self.on_error(f"Audio capture release error: {exc}")
