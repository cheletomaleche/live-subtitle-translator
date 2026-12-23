"""Offline tests for T-016 packages + T-017 minutes (no Qt/Windows/network)."""
import wave
from pathlib import Path
import tempfile

from session_packages import (
    PACKAGES, DualTrackRecorder, build_summary, copy_selected_outputs,
    finalize_session, get_package,
)

def test_packages():
    assert [ (p.record,p.transcript,p.translation) for p in PACKAGES.values()] == [
        (True,False,False),(True,True,False),(True,True,True),
        (False,True,False),(False,True,True)]
    assert [p.needs_privacy_reminder for p in PACKAGES.values()] == [True,True,True,False,False]
    try:
        get_package(6); assert False
    except ValueError: pass

def test_recorder_alignment_and_wavs():
    with tempfile.TemporaryDirectory() as d:
        r=DualTrackRecorder(); r.start(now=100.0)
        r.feed("remote", b"\x01\x00"*16000, now=100.0)      # 1s remote
        r.feed("mic", b"\x02\x00"*16000, now=102.0)          # mic starts 2s late -> padded
        r.stop(now=103.0)
        paths=r.write_wavs(Path(d))
        for k in ("remote","mic","mixed"):
            with wave.open(str(paths[k])) as wf:
                assert wf.getframerate()==16000 and wf.getnchannels()==1
                assert abs(wf.getnframes()/16000-3.0)<0.01, (k,wf.getnframes())

def test_finalize_no_audio_for_4_5_and_translation_gating():
    entries=[{"time_str":"10:00:00","original":"hello world this is a test","translated":"你好世界這是測試內容"}]
    with tempfile.TemporaryDirectory() as d:
        for pid in (4,5):
            out=finalize_session(get_package(pid), Path(d)/f"p{pid}", entries, None)
            assert out.audio_paths is None and out.text_path.exists() and out.summary_path.exists()
            assert out.summary_path.name == "session_minutes.md"
            assert out.minutes_source == "local"  # no generator -> labelled local
            assert "NOT AI meeting minutes" in out.summary_path.read_text(encoding="utf-8")
            text=out.text_path.read_text(encoding="utf-8")
            assert ("Translation:" in text) == (pid==5)
        r=DualTrackRecorder(); r.start(now=0.0); r.feed("remote",b"\x00\x00"*1600,now=0.0); r.stop(now=0.1)
        out=finalize_session(get_package(1), Path(d)/"p1", entries, r)
        assert out.text_path is None and out.summary_path is None and out.audio_paths["mixed"].exists()
        copied=copy_selected_outputs(out, Path(d)/"dest", want_text=True, want_audio=True, want_summary=True)
        assert len(copied)==3  # audio only, text/summary unavailable

def test_ai_minutes_and_package1_none():
    from meeting_minutes import MinutesResult
    entries=[{"time_str":"10:00:00","original":"hello world this is a test"}]
    gen=lambda ents: MinutesResult(text="## Key points\n- hi", source="ai",
                                   provider="openai", model="gpt-4o-mini")
    with tempfile.TemporaryDirectory() as d:
        out=finalize_session(get_package(5), Path(d)/"p5", entries, None,
                             minutes_generator=gen)
        assert out.minutes_source == "ai"
        body=out.summary_path.read_text(encoding="utf-8")
        assert "AI Meeting Minutes" in body and "Key points" in body
        r=DualTrackRecorder(); r.start(now=0.0); r.feed("remote",b"\x00\x00"*1600,now=0.0); r.stop(now=0.1)
        out=finalize_session(get_package(1), Path(d)/"p1", entries, r,
                             minutes_generator=gen)
        assert out.summary_path is None  # package 1: no transcript, no minutes

def test_summary():
    assert build_summary([])==""
    s=build_summary([{"original":"short"},{"original":"a much longer utterance about the shipment schedule"}])
    assert "shipment" in s

if __name__=="__main__":
    test_packages(); test_recorder_alignment_and_wavs()
    test_finalize_no_audio_for_4_5_and_translation_gating(); test_summary()
    test_ai_minutes_and_package1_none()
    print("all tests passed")
