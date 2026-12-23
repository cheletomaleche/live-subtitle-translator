"""Offline tests for the T-017 cross-platform capture layer."""
import sys

import platform_audio as pa


def test_capabilities_honest():
    assert set(pa.CAPABILITIES) == {"windows", "linux", "macos"}
    assert "UNVERIFIED" in pa.CAPABILITIES["macos"].verified
    assert "not offered" in pa.CAPABILITIES["linux"].per_app_capture


def test_windows_only_modules_import_anywhere():
    import audio_capture
    import process_loopback
    if sys.platform != "win32":
        assert audio_capture.list_loopback_devices() == []
        assert process_loopback.list_audio_target_apps() == []
        errors = []
        cap = process_loopback.ProcessLoopbackCapturer(on_error=errors.append)
        cap.start(); cap.stop()
        assert errors and "Windows-only" in errors[0]


def test_subprocess_capturer_gating_and_raw_tap():
    # Feed PCM from a tiny python subprocess: loud chunk, then silence.
    code = (
        "import sys;"
        "sys.stdout.buffer.write(b'\\x00\\x40' * 960 * 3);"
        "sys.stdout.buffer.write(b'\\x00\\x00' * 960 * 3);"
        "sys.stdout.buffer.flush()"
    )
    raw = []
    cap = pa.SubprocessPcmCapturer(
        [sys.executable, "-c", code], "fake", raw_tap=raw.append)
    cap.start()
    cap._thread.join(timeout=5)
    assert b"".join(raw)  # raw tap saw everything, incl. silence
    queued = []
    while not cap.audio_queue.empty():
        queued.append(cap.audio_queue.get())
    assert any(q for q in queued)  # loud audio reached the queue


def test_unavailable_capturer_reports():
    errors = []
    cap = pa.UnavailableCapturer("nope", on_error=errors.append)
    cap.start(); cap.stop()
    assert errors == ["nope"]


if __name__ == "__main__":
    test_capabilities_honest(); test_windows_only_modules_import_anywhere()
    test_subprocess_capturer_gating_and_raw_tap()
    test_unavailable_capturer_reports()
    print("all tests passed")


def test_preferred_app_prefers_active_audio_session():
    from platform_audio import preferred_process_app
    class App:
        def __init__(self, pid, exe, session=False):
            self.pid, self.exe_name, self.has_audio_session = pid, exe, session
    apps = [App(1, "Muse.Root.exe"), App(2, "Muse.Root.exe", True),
            App(3, "brave.exe", True)]
    assert preferred_process_app(apps).pid == 2
