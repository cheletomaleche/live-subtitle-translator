"""Offline tests for T-019 usage_stats (counts only, never money)."""
import json
import tempfile
from datetime import datetime
from pathlib import Path

from usage_stats import UsageStats, aggregate, estimate_tokens, format_usage_line


def test_estimate_tokens():
    assert estimate_tokens("") == 0
    assert estimate_tokens("hello world, this is a test") >= 5
    assert estimate_tokens("我們先確認出貨日期") == 9  # CJK ~1 token/char
    assert estimate_tokens("a") == 1
    # Longer text estimates more than shorter text.
    assert estimate_tokens("word " * 100) > estimate_tokens("word " * 10)


def test_record_and_persist():
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "usage_stats.json"
        stats = UsageStats(path)
        # Real provider metadata: not estimated.
        e = stats.record(feature="minutes", provider="openai",
                         model="gpt-4o-mini", input_tokens=100,
                         output_tokens=40, session_id="s1",
                         when=datetime(2026, 12, 22, 10, 0))
        assert e["estimated"] is False and e["calls"] == 1
        # No metadata: estimated from text volume and flagged.
        e2 = stats.record(feature="translation", provider="gemini",
                          model="gemini-3.8-live",
                          input_text="Let's confirm the ship date first.",
                          output_text="我們先確認出貨日期。",
                          session_id="s1",
                          when=datetime(2026, 12, 22, 10, 1))
        assert e2["estimated"] is True
        assert e2["input_tokens"] > 0 and e2["output_tokens"] > 0
        # Persisted locally and reloadable.
        data = json.loads(path.read_text(encoding="utf-8"))
        assert len(data["entries"]) == 2
        reloaded = UsageStats(path)
        assert len(reloaded.entries) == 2


def test_aggregate_buckets():
    entries = [
        {"date": "2026-12-22", "session_id": "s1", "feature": "translation",
         "provider": "gemini", "model": "m1", "input_tokens": 100,
         "output_tokens": 50, "calls": 2, "estimated": True},
        {"date": "2026-12-22", "session_id": "s1", "feature": "minutes",
         "provider": "gemini", "model": "m2", "input_tokens": 1000,
         "output_tokens": 200, "calls": 1, "estimated": False},
        {"date": "2026-12-21", "session_id": "s0", "feature": "transcript",
         "provider": "openai", "model": "m3", "input_tokens": 80,
         "output_tokens": 80, "calls": 4, "estimated": True},
    ]
    agg = aggregate(entries, session_id="s1", today="2026-12-22")
    assert agg["session"]["input_tokens"] == 1100
    assert agg["session"]["output_tokens"] == 250
    assert agg["session"]["calls"] == 3
    assert agg["session"]["has_estimated"] is True
    assert agg["session"]["estimated_calls"] == 2
    assert agg["today"]["calls"] == 3
    assert agg["total"]["input_tokens"] == 1180
    assert agg["total"]["output_tokens"] == 330
    assert agg["total"]["calls"] == 7
    assert agg["total"]["has_estimated"] is True
    assert agg["by_feature"]["minutes"]["input_tokens"] == 1000
    assert agg["by_feature"]["transcript"]["calls"] == 4
    assert agg["by_model"]["m1"]["output_tokens"] == 50
    assert agg["has_estimated"] is True and agg["estimated_calls"] == 6


def test_format_usage_line():
    bucket = {"input_tokens": 12480, "output_tokens": 3210, "calls": 42}
    assert format_usage_line(bucket, "zh-TW") == \
        "Token in 12,480 · out 3,210 · 呼叫 42 次"
    assert format_usage_line(bucket, "en") == \
        "Token in 12,480 · out 3,210 · 42 calls"
    assert format_usage_line({}, "en") == "Token in 0 · out 0 · 0 calls"
    est = dict(bucket, has_estimated=True, estimated_calls=42)
    assert format_usage_line(est, "zh-TW").endswith("次（估算）")
    assert format_usage_line(est, "en").endswith("calls (estimated)")


def test_no_money_fields_anywhere():
    with tempfile.TemporaryDirectory() as d:
        stats = UsageStats(Path(d) / "usage_stats.json")
        stats.record(feature="translation", provider="gemini", model="m",
                     input_text="hello", output_text="你好", session_id="s")
        blob = json.dumps(stats.entries).lower()
        for banned in ("price", "cost", "currency", "budget", "usd", "twd",
                       "$", "nt$"):
            assert banned not in blob, banned


def test_corrupt_file_is_tolerated():
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "usage_stats.json"
        path.write_text("{not json", encoding="utf-8")
        stats = UsageStats(path)
        assert stats.entries == []
        stats.record(feature="transcript", input_text="hi",
                     output_text="hi", session_id="s")
        assert len(UsageStats(path).entries) == 1


def test_minutes_usage_callback():
    """AI minutes calls record usage (feature=minutes), real or estimated."""
    from meeting_minutes import generate_meeting_minutes

    class FakeResp:
        status_code = 200
        text = ""

        def __init__(self, payload):
            self._payload = payload

        def json(self):
            return self._payload

    entries = [{"time_str": "10:00:00", "original": "We ship Friday."}]
    events = []

    def post_with_usage(url, headers, payload, timeout):
        return FakeResp({
            "choices": [{"message": {"content": "## Key points\n- ship"}}],
            "usage": {"prompt_tokens": 321, "completion_tokens": 45},
        })

    r = generate_meeting_minutes(
        entries, provider="openai", api_key="k",
        selected_model="gpt-4o-mini", local_fallback=lambda: "LOCAL",
        post=post_with_usage, on_usage=events.append)
    assert r.source == "ai"
    assert len(events) == 1
    assert events[0]["feature"] == "minutes"
    assert events[0]["input_tokens"] == 321
    assert events[0]["output_tokens"] == 45

    events.clear()

    def post_no_usage(url, headers, payload, timeout):
        return FakeResp({"candidates": [
            {"content": {"parts": [{"text": "## Key points\n- ship"}]}}]})

    r = generate_meeting_minutes(
        entries, provider="gemini", api_key="k",
        selected_model="gemini-3.8-live", local_fallback=lambda: "LOCAL",
        post=post_no_usage, on_usage=events.append)
    assert r.source == "ai" and len(events) == 1
    assert "input_tokens" not in events[0]  # -> estimated by usage_stats
    assert events[0]["input_text"] and events[0]["output_text"]


def test_reset_clears_and_persists():
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "usage_stats.json"
        stats = UsageStats(path)
        stats.record(feature="translation", provider="gemini", model="m1",
                     input_tokens=500, output_tokens=200, session_id="s1")
        assert stats.aggregate(session_id="s1")["total"]["calls"] == 1
        stats.reset()
        assert stats.entries == []
        agg = stats.aggregate(session_id="s1")
        assert agg["total"]["calls"] == 0
        assert agg["total"]["input_tokens"] == 0
        assert agg["by_model"] == {}
        assert UsageStats(path).entries == []


if __name__ == "__main__":
    test_estimate_tokens()
    test_record_and_persist()
    test_aggregate_buckets()
    test_format_usage_line()
    test_no_money_fields_anywhere()
    test_corrupt_file_is_tolerated()
    test_minutes_usage_callback()
    test_reset_clears_and_persists()
    print("all tests passed")
