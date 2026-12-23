"""Per-app (Process Loopback) capture: Windows implementation, stubs elsewhere.

The real implementation lives in ``process_loopback_windows.py`` and uses
ctypes.windll, so it can only be imported on Windows. On macOS/Linux this
module provides the same names with honest "not available" behaviour so
the portable layers (UI, packages, minutes, export) import cleanly.
"""
from __future__ import annotations

import queue
import sys
from dataclasses import dataclass
from typing import Callable

if sys.platform == "win32":
    from process_loopback_windows import (  # noqa: F401
        ProcessLoopbackCapturer,
        TargetApp,
        list_audio_target_apps,
    )
else:

    @dataclass
    class TargetApp:
        pid: int
        exe_name: str
        window_title: str

        @property
        def display_label(self) -> str:
            return f"{self.exe_name} (PID {self.pid})"

    def list_audio_target_apps() -> list[TargetApp]:
        """Per-app capture targets exist only on Windows."""
        return []

    class ProcessLoopbackCapturer:
        """Stub: per-app capture is Windows-only (see platform_audio)."""

        def __init__(self, target_pid=None, target_app_name="",
                     on_error: Callable[[str], None] | None = None,
                     raw_tap: Callable[[bytes], None] | None = None,
                     on_silence_warning: Callable[[], None] | None = None,
                     **_kwargs) -> None:
            self.target_pid = target_pid
            self.target_app_name = target_app_name
            self.on_error = on_error
            self.raw_tap = raw_tap
            self.on_silence_warning = on_silence_warning
            self.capture_mode = "process"
            self.volume_independent = True
            self.audio_queue: queue.Queue[bytes | None] = queue.Queue(maxsize=150)
            self.active_device_name = ""

        def start(self) -> None:
            if self.on_error:
                self.on_error(
                    "Per-app capture (Process Loopback) is Windows-only; "
                    "it is not available on this OS.")

        def stop(self) -> None:
            pass
