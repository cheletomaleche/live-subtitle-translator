"""PortAudio hub: lifecycle calls serialize on one owner thread.

Regression test for the 2026-12-22 Windows access-violation crash:
dual-track start initialized pyaudiowpatch from two threads at once.
The merged fix (v1.5.1) routes every lifecycle call (create /
enumerate / open / start / stop / close / terminate) through
audio_capture._PortAudioHub -- one dedicated thread, a shared
refcounted PyAudio instance, and a timeout so a wedged native call
cannot hang the caller. Capture itself is callback-mode; no blocking
stream.read() ever enters the hub.

Covers: concurrent lifecycle calls never overlap and all run on the
hub thread; shared-instance refcounting; acquire failure propagates
(so capturers can report via on_error instead of dying silently);
timeout raises TimeoutError, cancels still-queued calls, and the hub
recovers; MicCapturer opens in callback mode and reports acquire
failure via on_error. Fake module only -- no real audio device.
"""
import threading
import time

import audio_capture
from audio_capture import _PortAudioHub

state = {"inside": 0, "max_inside": 0, "threads": set(), "constructed": 0,
         "terminated": 0}
state_lock = threading.Lock()


def _enter():
    with state_lock:
        state["inside"] += 1
        state["max_inside"] = max(state["max_inside"], state["inside"])
        state["threads"].add(threading.get_ident())
    time.sleep(0.005)  # widen the race window
    with state_lock:
        state["inside"] -= 1


class FakeStream:
    def __init__(self, kwargs):
        self.kwargs = kwargs

    def start_stream(self):
        _enter()

    def stop_stream(self):
        _enter()

    def close(self):
        _enter()

    def read(self, *a, **k):  # must never be used in callback mode
        raise AssertionError("blocking stream.read() used")


class FakePyAudio:
    def open(self, **kwargs):
        _enter()
        return FakeStream(kwargs)

    def terminate(self):
        _enter()
        with state_lock:
            state["terminated"] += 1


class FakeModule:
    paInt16 = 8
    paContinue = 0
    paComplete = 1
    paWASAPI = 13
    fail_construct = False
    last_stream = None

    @staticmethod
    def PyAudio():
        _enter()
        if FakeModule.fail_construct:
            raise RuntimeError("fake Pa_Initialize failure")
        with state_lock:
            state["constructed"] += 1
        return FakePyAudio()


real_pyaudio = audio_capture.pyaudio
audio_capture.pyaudio = FakeModule
try:
    hub = _PortAudioHub()
    caller_ids = set()

    def worker(results, idx):
        caller_ids.add(threading.get_ident())
        for _ in range(5):
            pa = hub.acquire()
            stream = hub.call(lambda: pa.open(input=True))
            hub.call(stream.start_stream)
            hub.call(stream.stop_stream)
            hub.call(stream.close)
            hub.release()
            results[idx] = pa

    results = [None] * 8
    threads = [threading.Thread(target=worker, args=(results, i))
               for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert not any(t.is_alive() for t in threads), "hub workers hung"
    assert state["max_inside"] == 1, f"lifecycle calls overlapped: {state}"
    assert len(state["threads"]) == 1, f"not one owner thread: {state}"
    assert not (state["threads"] & caller_ids), "ran on a caller thread"
    assert len({id(pa) for pa in results}) == 1, "instance not shared"
    assert state["constructed"] == 1, state
    assert state["terminated"] == 1, state  # last release terminates

    # Re-entrant call from the hub thread runs inline (no self-deadlock).
    assert hub.call(lambda: hub.call(lambda: 42)) == 42

    # Exceptions propagate to the caller.
    try:
        hub.call(lambda: (_ for _ in ()).throw(ValueError("boom")))
        raise AssertionError("exception not propagated")
    except ValueError:
        pass

    # Acquire failure propagates and does not leak a reference:
    # the next acquire retries construction instead of returning a
    # half-initialized shared instance.
    FakeModule.fail_construct = True
    try:
        hub.acquire()
        raise AssertionError("acquire failure not propagated")
    except RuntimeError:
        pass
    FakeModule.fail_construct = False
    pa = hub.acquire()
    hub.release()
    assert state["constructed"] == 2, state
    assert state["terminated"] == 2, state

    # Timeout: a wedged native call must not hang callers; a call still
    # queued behind it is cancelled and never runs; hub then recovers.
    wedge = threading.Event()
    entered = threading.Event()

    def _wedged():
        entered.set()
        wedge.wait(timeout=5)
        return "wedged-done"

    wedged_result = []
    wt = threading.Thread(
        target=lambda: wedged_result.append(hub.call(_wedged, timeout=5)))
    wt.start()
    assert entered.wait(timeout=2)
    queued_ran = []
    t0 = time.monotonic()
    try:
        hub.call(lambda: queued_ran.append(True), timeout=0.2)
        raise AssertionError("timeout not raised")
    except TimeoutError as exc:
        assert "timed out" in str(exc)
    assert time.monotonic() - t0 < 2, "caller blocked past timeout"
    wedge.set()
    wt.join(timeout=5)
    assert wedged_result == ["wedged-done"]
    assert hub.call(lambda: "recovered", timeout=2) == "recovered"
    assert queued_ran == [], "cancelled queued call still ran"

    # MicCapturer: callback mode (no blocking read), chunk delivery,
    # and acquire failure reported via on_error (not silent death).
    import session_packages

    chunks, errors = [], []
    mic = session_packages.MicCapturer(on_chunk=chunks.append,
                                       on_error=errors.append)
    orig_open = FakePyAudio.open

    def capturing_open(self, **kwargs):
        FakeModule.last_stream = orig_open(self, **kwargs)
        return FakeModule.last_stream

    FakePyAudio.open = capturing_open
    try:
        mic.start()
        deadline = time.monotonic() + 3
        while FakeModule.last_stream is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert FakeModule.last_stream is not None, "mic stream never opened"
        cb = FakeModule.last_stream.kwargs.get("stream_callback")
        assert cb is not None, "mic not opened in callback mode"
        assert cb(b"\x01\x00" * 10, 10, None, 0)[1] == FakeModule.paContinue
        assert chunks == [b"\x01\x00" * 10]
        mic.stop()
        assert errors == [], errors

        FakeModule.fail_construct = True
        FakeModule.last_stream = None
        mic2 = session_packages.MicCapturer(on_chunk=chunks.append,
                                            on_error=errors.append)
        mic2.start()
        mic2.stop()
        assert errors and "Microphone unavailable" in errors[-1], errors
        FakeModule.fail_construct = False

        # WasapiLoopbackCapturer acquire failure also reports on_error.
        errors.clear()
        FakeModule.fail_construct = True
        cap = audio_capture.WasapiLoopbackCapturer(on_error=errors.append)
        cap.start()
        cap.stop()
        assert errors and "Audio capture error" in errors[-1], errors
        FakeModule.fail_construct = False
    finally:
        FakePyAudio.open = orig_open
finally:
    audio_capture.pyaudio = real_pyaudio

print("test_portaudio_hub ok")
