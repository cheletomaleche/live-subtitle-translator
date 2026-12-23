"""Cross-platform audio capture layer (T-017 phase 2).

One factory, three very different operating systems:

- Windows: WASAPI loopback (system) + Process Loopback (per app), the
  existing ``audio_capture`` / ``process_loopback`` modules. This is the
  only path with per-app capture.
- Linux: PipeWire/PulseAudio via ``parec`` (part of pulseaudio-utils /
  pipewire-pulse). System audio = the default sink's monitor source;
  microphone = the default source. Per-app capture is NOT offered:
  picking an app falls back to the system monitor with a warning.
  Depends on the distribution/desktop shipping parec and a monitor
  source; verified only where actually tested (see
  VERIFICATION_MATRIX.md).
- macOS: no capture implementation yet. Real per-app/system capture
  needs ScreenCaptureKit (macOS 13+, screen-recording permission) via a
  native helper, or a virtual audio device (e.g. BlackHole) picked as
  the input. Until a Mac is available to test on, macOS capture is
  reported as unverified and starting capture fails with that message
  instead of pretending to work. The UI, packages, transcript /
  translation, AI minutes and export layers are portable Python/Qt.

Every capturer exposes the same shape: ``start()``, ``stop()``,
``audio_queue`` (16 kHz mono PCM16 chunks, ``None`` = turn end, silence
gated), ``active_device_name``, and a ``raw_tap`` callback that receives
every chunk including silence (for recording).
"""
from __future__ import annotations

import array
import math
import queue
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Callable

from audio_levels import SpeechGate

TARGET_SAMPLE_RATE = 16000


def current_os() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


@dataclass
class CaptureCapability:
    os_name: str
    system_capture: str      # how, or why not
    per_app_capture: str
    microphone: str
    verified: str            # honest verification status


CAPABILITIES: dict[str, CaptureCapability] = {
    "windows": CaptureCapability(
        "windows",
        "WASAPI loopback (pyaudiowpatch, post-volume fallback)",
        "Process Loopback (ctypes COM, pre-volume/mute-proof, auto-preferred), incl. Muse/LINE/WhatsApp/Telegram candidates",
        "pyaudiowpatch default input",
        "pending supervisor's Windows test (T-016/T-017)",
    ),
    "linux": CaptureCapability(
        "linux",
        "PipeWire/PulseAudio monitor via parec --device=@DEFAULT_MONITOR@",
        "not offered; falls back to system monitor with a warning",
        "parec default source",
        "offline logic tested; live capture depends on distro/desktop, "
        "not yet verified on a real desktop session",
    ),
    "macos": CaptureCapability(
        "macos",
        "not implemented (needs ScreenCaptureKit helper, macOS 13+, "
        "screen-recording permission, or a virtual audio device)",
        "not implemented",
        "PyAudio if installed, else unavailable",
        "UNVERIFIED: no Mac available to test on",
    ),
}


def _rms(pcm: bytes) -> float:
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples)) / 32768.0


class _GatedQueueMixin:
    """Adaptive speech gate + AGC (audio_levels.SpeechGate).

    Low-level speech is gain-normalised instead of discarded by a
    fixed threshold; pure silence is never amplified or queued.
    """

    silence_threshold = 0.0015  # legacy attribute; gate is adaptive now
    silence_hangover_sec = 0.45
    max_utterance_sec = 4.5

    def _gate_init(self, on_silence_warning=None) -> None:
        self._gate = SpeechGate(
            silence_hangover_sec=self.silence_hangover_sec,
            max_utterance_sec=self.max_utterance_sec,
            on_silence_warning=on_silence_warning,
        )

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

    def _gate_feed(self, pcm: bytes) -> bytes:
        """Feed one chunk; returns raw PCM for recording tap."""
        items, raw = self._gate.process(pcm)
        for item in items:
            self._put_item(item)
        return raw


class SubprocessPcmCapturer(_GatedQueueMixin):
    """Reads 16 kHz mono PCM16 from a subprocess (Linux parec)."""

    def __init__(self, command: list[str], device_label: str,
                 on_error: Callable[[str], None] | None = None,
                 raw_tap: Callable[[bytes], None] | None = None,
                 on_silence_warning: Callable[[], None] | None = None) -> None:
        self.command = command
        self.active_device_name = device_label
        self.on_error = on_error
        self.raw_tap = raw_tap
        self.on_silence_warning = on_silence_warning
        self.capture_mode = "system"
        self.volume_independent = False
        self.audio_queue: queue.Queue[bytes | None] = queue.Queue(maxsize=150)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._proc: subprocess.Popen | None = None
        self._gate_init(on_silence_warning)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _run(self) -> None:
        try:
            self._proc = subprocess.Popen(
                self.command, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL)
        except Exception as exc:  # noqa: BLE001
            if self.on_error:
                self.on_error(f"Audio capture unavailable: {exc}")
            return
        assert self._proc.stdout is not None
        chunk_bytes = TARGET_SAMPLE_RATE * 2 * 60 // 1000  # 60 ms
        try:
            while not self._stop_event.is_set():
                pcm = self._proc.stdout.read(chunk_bytes)
                if not pcm:
                    break
                raw = self._gate_feed(pcm)
                if self.raw_tap:
                    self.raw_tap(raw)
        except Exception as exc:  # noqa: BLE001
            if self.on_error and not self._stop_event.is_set():
                self.on_error(f"Audio capture error: {exc}")
        finally:
            if self._proc.poll() is None:
                self._proc.terminate()


class UnavailableCapturer:
    """Honest dead end (macOS today): reports why, captures nothing."""

    def __init__(self, reason: str,
                 on_error: Callable[[str], None] | None = None,
                 raw_tap: Callable[[bytes], None] | None = None,
                 on_silence_warning: Callable[[], None] | None = None) -> None:
        self.reason = reason
        self.on_error = on_error
        self.raw_tap = raw_tap
        self.on_silence_warning = on_silence_warning
        self.capture_mode = "unavailable"
        self.volume_independent = False
        self.audio_queue: queue.Queue[bytes | None] = queue.Queue(maxsize=150)
        self.active_device_name = ""

    def start(self) -> None:
        if self.on_error:
            self.on_error(self.reason)

    def stop(self) -> None:
        pass


# Auto mode (v1.5.2): prefer per-app Process Loopback, which taps the
# app's audio BEFORE the Windows master volume, so capture works while
# the speakers are muted. System loopback is post-volume (muted output
# = digital silence) and is only the fallback. Priority is meeting /
# call apps first; browsers last (they are usually the call host only
# when no dedicated app is running). Real-device evidence (v1.5.3):
# the Muse and WhatsApp Windows apps run as Muse.Root.exe /
# WhatsApp.Root.exe, so matching normalises a trailing ".Root" away
# for known brands instead of requiring the plain exe name.
PREFERRED_PROCESS_APPS: tuple[str, ...] = (
    "muse.root.exe",
    "muse.exe",
    "line.exe",
    "whatsapp.root.exe",
    "whatsapp.exe",
    "telegram.exe",
    "zoom.exe",
    "ms-teams.exe",
    "teams.exe",
    "discord.exe",
    "slack.exe",
    "chrome.exe",
    "brave.exe",
    "msedge.exe",
    "firefox.exe",
)


def normalize_process_exe_name(exe_name: str) -> str:
    """Canonical exe name for known-brand matching.

    ``Muse.Root.exe`` -> ``muse.exe`` and ``WhatsApp.Root.exe`` ->
    ``whatsapp.exe`` (likewise any known brand's ``*.Root.exe`` form).
    Unknown names are only lower-cased / de-pathed, so an unknown
    ``something.root.exe`` still matches nothing.
    """
    name = str(exe_name or "").strip().replace("\\", "/").rsplit("/", 1)[-1]
    name = name.lower()
    if name.endswith(".exe"):
        name = name[:-4]
    if name.endswith(".root") and len(name) > len(".root"):
        name = name[:-len(".root")]
    return f"{name}.exe" if name else ""


def preferred_process_app(apps):
    """Pick the auto-mode process-loopback target from running apps.

    ``apps`` items expose ``exe_name``/``pid`` (TargetApp) or are
    (pid, exe_name) pairs. Returns the item or None.
    """
    def raw_exe_of(app) -> str:
        exe = getattr(app, "exe_name", None)
        if exe is None and isinstance(app, (tuple, list)) and len(app) > 1:
            exe = app[1]
        return str(exe or "").strip().replace("\\", "/").rsplit("/", 1)[-1].lower()

    apps = list(apps or [])

    def _pick_by_brand(pool):
        seen_brands: set[str] = set()
        for wanted in PREFERRED_PROCESS_APPS:
            brand = normalize_process_exe_name(wanted)
            if brand in seen_brands:
                continue
            seen_brands.add(brand)
            variants = [w for w in PREFERRED_PROCESS_APPS
                        if normalize_process_exe_name(w) == brand]
            ordered = sorted(
                pool, key=lambda a: 0 if getattr(a, "has_audio_session", False) else 1)
            for variant in variants:
                for app in ordered:
                    if raw_exe_of(app) == variant:
                        return app
            for app in ordered:
                if normalize_process_exe_name(raw_exe_of(app)) == brand:
                    return app
        return None

    # Prefer ANY app that is actively playing audio right now over an idle
    # higher-ranked brand (e.g. active Brave YouTube beats idle background Muse).
    active_apps = [a for a in apps if getattr(a, "has_audio_session", False)]
    if active_apps:
        picked = _pick_by_brand(active_apps)
        return picked if picked is not None else active_apps[0]

    return _pick_by_brand(apps)


class FallbackCapturer:
    """Auto mode: process loopback first, system loopback on failure.

    If the primary (per-app) capturer reports an error before delivering
    any speech, the fallback (system loopback) is started instead and a
    notice is emitted. Explicit per-app selection does NOT use this
    wrapper: silently widening an explicit app pick to whole-system
    capture would break the isolation the user asked for.
    """

    def __init__(self, primary, fallback_factory, *,
                 on_error=None, on_notice=None) -> None:
        self._primary = primary
        self._fallback_factory = fallback_factory
        self._on_error = on_error
        self._on_notice = on_notice
        self._active = primary
        self._fell_back = False
        self._got_audio = False
        self._stop_event = threading.Event()
        self._forward_thread: threading.Thread | None = None
        self.audio_queue: queue.Queue[bytes | None] = queue.Queue(maxsize=150)

    @property
    def active_device_name(self) -> str:
        return getattr(self._active, "active_device_name", "") or ""

    @property
    def capture_mode(self) -> str:
        return getattr(self._active, "capture_mode", "process")

    @property
    def volume_independent(self) -> bool:
        return bool(getattr(self._active, "volume_independent", False))

    def start(self) -> None:
        self._stop_event.clear()
        self._active.start()
        self._forward_thread = threading.Thread(
            target=self._forward, daemon=True)
        self._forward_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        try:
            self._active.stop()
        except Exception:
            pass

    def _forward(self) -> None:
        while not self._stop_event.is_set():
            active = self._active
            try:
                item = active.audio_queue.get(timeout=0.25)
            except queue.Empty:
                continue
            if item:
                self._got_audio = True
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

    def handle_primary_error(self, msg: str) -> None:
        """Primary error hook: fall back once, else report."""
        if self._fell_back or self._got_audio or self._stop_event.is_set():
            if self._on_error:
                self._on_error(msg)
            return
        self._fell_back = True
        try:
            self._primary.stop()
        except Exception:
            pass
        self._active = self._fallback_factory()
        self._active.start()
        notice = (
            "Per-app capture failed; fell back to system loopback "
            "(affected by system volume / mute). "
            f"Original error: {msg}")
        if self._on_notice:
            self._on_notice(notice)
        elif self._on_error:
            self._on_error(notice)


def _parec_command(device: str | None) -> list[str] | None:
    parec = shutil.which("parec")
    if not parec:
        return None
    cmd = [parec, "--format=s16le", f"--rate={TARGET_SAMPLE_RATE}",
           "--channels=1", "--latency-msec=60"]
    if device:
        cmd.append(f"--device={device}")
    return cmd


def create_system_capturer(
    *,
    device_index: int | None = None,
    device_name: str = "",
    target_pid: int | None = None,
    target_app_name: str = "",
    on_error: Callable[[str], None] | None = None,
    raw_tap: Callable[[bytes], None] | None = None,
    on_silence_warning: Callable[[], None] | None = None,
    on_notice: Callable[[str], None] | None = None,
    on_level=None,
    max_utterance_sec: float | None = None,
    silence_hangover_sec: float | None = None,
):
    """System/per-app audio capturer for the current OS (see module doc).

    Windows auto mode (nothing explicitly selected): prefer Process
    Loopback on a running call app (Muse / LINE / WhatsApp / Telegram /
    ...) because it taps pre-volume audio and works while muted; fall
    back to system WASAPI loopback (post-volume) when no known app is
    running or per-app activation fails. An explicit device pick stays
    system loopback; an explicit app pick stays per-app only.
    """
    os_name = current_os()
    if os_name == "windows":
        from audio_capture import WasapiLoopbackCapturer

        extra_gate_kwargs = {}
        if max_utterance_sec is not None:
            extra_gate_kwargs["max_utterance_sec"] = max_utterance_sec
        if silence_hangover_sec is not None:
            extra_gate_kwargs["silence_hangover_sec"] = silence_hangover_sec

        def _system(error_cb=on_error):
            return WasapiLoopbackCapturer(
                device_index=device_index, on_error=error_cb,
                raw_tap=raw_tap,
                on_silence_warning=on_silence_warning,
                **extra_gate_kwargs)

        if target_pid is not None:
            from process_loopback import ProcessLoopbackCapturer
            return ProcessLoopbackCapturer(
                target_pid=target_pid, target_app_name=target_app_name,
                on_error=on_error, raw_tap=raw_tap,
                on_silence_warning=on_silence_warning, on_level=on_level,
                **extra_gate_kwargs)
        if device_index is None and not device_name:
            # Auto: mute-proof per-app capture first.
            try:
                from process_loopback import (
                    ProcessLoopbackCapturer,
                    list_audio_target_apps,
                )
                app = preferred_process_app(list_audio_target_apps())
            except Exception:
                app = None
            if app is not None:
                holder: dict = {}

                def _primary_error(msg: str) -> None:
                    wrapper = holder.get("wrapper")
                    if wrapper is not None:
                        wrapper.handle_primary_error(msg)
                    elif on_error:
                        on_error(msg)

                primary = ProcessLoopbackCapturer(
                    target_pid=app.pid, target_app_name=app.exe_name,
                    on_error=_primary_error, raw_tap=raw_tap,
                    on_silence_warning=on_silence_warning,
                    on_level=on_level,
                    **extra_gate_kwargs)
                wrapper = FallbackCapturer(
                    primary, lambda: _system(),
                    on_error=on_error, on_notice=on_notice)
                holder["wrapper"] = wrapper
                return wrapper
        return _system()
    if os_name == "linux":
        if target_pid is not None and on_error:
            on_error(
                "Note: per-app capture is Windows-only; on Linux the "
                "system monitor is captured instead.")
        device = device_name or "@DEFAULT_MONITOR@"
        cmd = _parec_command(device)
        if cmd is None:
            return UnavailableCapturer(
                "Linux capture needs parec (pulseaudio-utils / "
                "pipewire-pulse); it was not found on PATH.",
                on_error=on_error, raw_tap=raw_tap,
                on_silence_warning=on_silence_warning)
        return SubprocessPcmCapturer(
            cmd, device, on_error=on_error, raw_tap=raw_tap,
            on_silence_warning=on_silence_warning)
    return UnavailableCapturer(
        "macOS system/per-app capture is not implemented yet and is "
        "UNVERIFIED (needs a ScreenCaptureKit helper with screen-"
        "recording permission, or a virtual audio device). "
        "UI/packages/minutes/export are portable; capture is not.",
        on_error=on_error, raw_tap=raw_tap,
        on_silence_warning=on_silence_warning)


def create_mic_capturer(
    *,
    on_chunk: Callable[[bytes], None],
    on_error: Callable[[str], None] | None = None,
):
    """Microphone capturer: parec on Linux, PortAudio elsewhere.

    Returns an object with start()/stop(). On Windows this is the
    existing session_packages.MicCapturer (pyaudiowpatch).
    """
    os_name = current_os()
    if os_name == "linux":
        cmd = _parec_command(None)  # default source = microphone
        if cmd is None:
            return UnavailableCapturer(
                "Linux microphone capture needs parec (pulseaudio-utils / "
                "pipewire-pulse); it was not found on PATH.",
                on_error=on_error)

        class _MicAdapter:
            def __init__(self) -> None:
                self._inner = SubprocessPcmCapturer(
                    cmd, "default source", on_error=on_error,
                    raw_tap=on_chunk)

            def start(self) -> None:
                self._inner.start()

            def stop(self) -> None:
                self._inner.stop()

        return _MicAdapter()
    from session_packages import MicCapturer
    return MicCapturer(on_chunk=on_chunk, on_error=on_error)


def list_system_sources() -> list[tuple[str, int | None, str]]:
    """Selectable sources as (mode, device_index, device_name).

    Windows: per-app targets first, then WASAPI loopback devices (the
    caller adds labels). Linux: the default monitor only (named sources
    need pactl parsing per distro; not promised). macOS: none.
    """
    os_name = current_os()
    if os_name == "linux":
        return [("device", None, "@DEFAULT_MONITOR@")] if shutil.which("parec") else []
    return []
