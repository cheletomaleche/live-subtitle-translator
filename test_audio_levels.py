"""Offline tests for v1.5.2 mute-proof capture: adaptive gate + AGC,
long-silence warning, auto process-loopback preference + fallback."""
import array
import math
import queue
import time

import platform_audio as pa
from audio_levels import SpeechGate, apply_gain, pcm_rms_peak


def _tone(rms_target: float, frames: int = 960, freq: int = 220) -> bytes:
    amp = rms_target * math.sqrt(2) * 32767
    samples = array.array("h", [
        int(amp * math.sin(2 * math.pi * freq * i / 16000))
        for i in range(frames)])
    return samples.tobytes()


SILENCE = b"\x00\x00" * 960


def test_low_level_speech_detected_and_normalised():
    gate = SpeechGate()
    quiet = _tone(0.0008)  # below old fixed 0.0015 gate
    items, raw = gate.process(quiet, now=100.0)
    assert items and items[0], "low-level speech must not be discarded"
    rms, peak = pcm_rms_peak(items[0])
    assert rms > 0.01, f"AGC should lift level, got rms={rms}"
    assert peak <= 1.0
    assert raw == items[0]


def test_pure_silence_never_queued_or_amplified():
    gate = SpeechGate()
    for i in range(50):
        items, raw = gate.process(SILENCE, now=100.0 + i * 0.06)
        assert items == []
        assert raw == SILENCE
    assert gate.gain == 1.0


def test_steady_noise_floor_not_sent():
    gate = SpeechGate()
    noise = _tone(0.00012, freq=50)  # faint hum, below speech minimum
    for i in range(30):
        items, _ = gate.process(noise, now=200.0 + i * 0.06)
        assert items == []


def test_loud_speech_not_overamplified():
    gate = SpeechGate()
    loud = _tone(0.25)
    items, _ = gate.process(loud, now=300.0)
    rms, peak = pcm_rms_peak(items[0])
    assert rms < 0.3 and peak <= 1.0


def test_turn_end_after_hangover():
    gate = SpeechGate(silence_hangover_sec=0.45)
    gate.process(_tone(0.05), now=400.0)
    items, _ = gate.process(SILENCE, now=400.2)
    assert items and items[0] is not None  # hangover keeps chunk
    items, _ = gate.process(SILENCE, now=401.0)
    assert items == [None]


def test_long_silence_warning_once_then_reset():
    warnings = []
    gate = SpeechGate(silence_warning_sec=12.0,
                      on_silence_warning=lambda: warnings.append(1))
    gate.process(SILENCE, now=500.0)
    gate.process(SILENCE, now=511.0)
    assert warnings == []
    gate.process(SILENCE, now=512.5)
    assert warnings == [1]
    gate.process(SILENCE, now=530.0)
    assert warnings == [1]  # once per silent episode
    gate.process(_tone(0.05), now=531.0)  # speech resets
    gate.process(SILENCE, now=544.0)
    assert warnings == [1, 1]


def test_poll_watchdog_warns_without_frames():
    warnings = []
    gate = SpeechGate(silence_warning_sec=5.0,
                      on_silence_warning=lambda: warnings.append(1))
    gate.poll(now=600.0)
    gate.poll(now=606.0)
    assert warnings == [1]


def test_apply_gain_limits_peak():
    out = apply_gain(_tone(0.5), 10.0)
    _, peak = pcm_rms_peak(out)
    assert peak <= 1.0


class _App:
    def __init__(self, pid, exe):
        self.pid, self.exe_name = pid, exe


def test_preferred_process_app_priority():
    apps = [_App(1, "chrome.exe"), _App(2, "telegram.exe"),
            _App(3, "LINE.EXE"), _App(4, "notepad.exe")]
    assert pa.preferred_process_app(apps).pid == 3  # LINE before Telegram/Chrome
    apps.append(_App(5, "muse.exe"))
    assert pa.preferred_process_app(apps).pid == 5  # Muse first
    assert pa.preferred_process_app([_App(9, "notepad.exe")]) is None
    assert pa.preferred_process_app([]) is None


def test_preferred_process_app_root_exe_names():
    # Real-device evidence: Muse / WhatsApp run as *.Root.exe.
    apps = [_App(1, "brave.exe"), _App(2, "chrome.exe"),
            _App(3, "WhatsApp.Root.exe")]
    assert pa.preferred_process_app(apps).pid == 3  # WhatsApp before browsers
    apps.append(_App(4, "Muse.Root.exe"))
    assert pa.preferred_process_app(apps).pid == 4  # Muse before WhatsApp/browsers
    # Root process beats a plain-named sibling of the same brand.
    apps.append(_App(5, "muse.exe"))
    assert pa.preferred_process_app(apps).pid == 4
    # *.Root.exe pattern generalises to other known brands...
    assert pa.preferred_process_app(
        [_App(6, "brave.exe"), _App(7, "Telegram.Root.exe")]).pid == 7
    # ...but an unknown brand's .Root.exe is not captured.
    assert pa.preferred_process_app([_App(8, "something.root.exe")]) is None
    assert pa.normalize_process_exe_name("Muse.Root.exe") == "muse.exe"
    assert pa.normalize_process_exe_name("WhatsApp.Root.exe") == "whatsapp.exe"
    assert pa.normalize_process_exe_name("LINE.EXE") == "line.exe"


class _FakeCapturer:
    def __init__(self, name, mode):
        self.active_device_name = name
        self.capture_mode = mode
        self.volume_independent = mode == "process"
        self.audio_queue = queue.Queue()
        self.started = False
        self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


def test_fallback_capturer_switches_on_primary_error():
    primary = _FakeCapturer("App: muse.exe", "process")
    fallback = _FakeCapturer("Speakers [System]", "system")
    notices, errors = [], []
    wrapper = pa.FallbackCapturer(
        primary, lambda: fallback,
        on_error=errors.append, on_notice=notices.append)
    wrapper.start()
    assert wrapper.capture_mode == "process"
    assert wrapper.volume_independent is True
    wrapper.handle_primary_error("activation failed")
    assert primary.stopped and fallback.started
    assert wrapper.capture_mode == "system"
    assert wrapper.volume_independent is False
    assert notices and "fell back" in notices[0]
    assert errors == []
    # Second error is reported, not another fallback.
    wrapper.handle_primary_error("system also bad")
    assert errors == ["system also bad"]
    wrapper.stop()


def test_fallback_not_used_after_audio_received():
    primary = _FakeCapturer("App: line.exe", "process")
    errors = []
    wrapper = pa.FallbackCapturer(
        primary, lambda: _FakeCapturer("x", "system"),
        on_error=errors.append)
    wrapper.start()
    primary.audio_queue.put(b"\x01\x00" * 100)
    deadline = time.monotonic() + 2
    while wrapper.audio_queue.empty() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert not wrapper.audio_queue.empty()
    wrapper.handle_primary_error("mid-call glitch")
    assert errors == ["mid-call glitch"]
    assert wrapper.capture_mode == "process"
    wrapper.stop()


if __name__ == "__main__":
    test_low_level_speech_detected_and_normalised()
    test_pure_silence_never_queued_or_amplified()
    test_steady_noise_floor_not_sent()
    test_loud_speech_not_overamplified()
    test_turn_end_after_hangover()
    test_long_silence_warning_once_then_reset()
    test_poll_watchdog_warns_without_frames()
    test_apply_gain_limits_peak()
    test_preferred_process_app_priority()
    test_preferred_process_app_root_exe_names()
    test_fallback_capturer_switches_on_primary_error()
    test_fallback_not_used_after_audio_received()
    print("all tests passed")


def test_pcm_converter_native_formats():
    import math, struct
    from audio_levels import PcmConverter, level_bar, pcm_rms_peak
    # 48 kHz stereo float32 sine -> 16 kHz mono, level preserved
    raw = b"".join(
        struct.pack("<ff", 0.5 * math.sin(2 * math.pi * 440 * i / 48000),
                    0.5 * math.sin(2 * math.pi * 440 * i / 48000))
        for i in range(4800))
    out = PcmConverter(48000, 2, 32, True).convert(raw)
    assert abs(len(out) // 2 - 1600) <= 2
    rms, peak = pcm_rms_peak(out)
    assert 0.30 < rms < 0.40 and peak <= 0.51
    # 44.1 kHz stereo PCM16, one silent channel -> half level
    raw = b"".join(struct.pack("<hh", 16384, 0) for _ in range(4410))
    out = PcmConverter(44100, 2, 16, False).convert(raw)
    rms, _ = pcm_rms_peak(out)
    assert 0.20 < rms < 0.30
    # silence stays silence; level bar reads -inf
    out = PcmConverter(48000, 2, 32, True).convert(b"\x00" * 4800 * 8)
    assert pcm_rms_peak(out)[0] == 0.0
    assert "-inf" in level_bar(0.0) and "dB" in level_bar(0.1)
