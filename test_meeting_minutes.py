"""Offline tests for T-017 AI meeting minutes (fake HTTP, no network)."""
from meeting_minutes import (
    chunk_text, generate_meeting_minutes, resolve_minutes_model,
)

ENTRIES = [
    {"time_str": "10:00:00", "original": "We decided to ship on Friday.",
     "translated": "我們決定週五出貨。"},
    {"time_str": "10:01:00", "original": "Ana will send the invoice tomorrow.",
     "translated": "Ana 明天寄發票。"},
]


class FakeResp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.text = str(payload)

    def json(self):
        return self._payload


def test_chunking():
    assert chunk_text("") == []
    assert chunk_text("abc") == ["abc"]
    chunks = chunk_text("\n".join("x" * 100 for _ in range(50)), max_chars=1000)
    assert all(len(c) <= 1000 for c in chunks) and len(chunks) > 1
    assert all(len(c) <= 500 for c in chunk_text("y" * 2000, max_chars=500))


def test_model_resolution():
    assert resolve_minutes_model("gemini", "gemini-3.8-live") == "gemini-3.5-flash-lite"
    assert resolve_minutes_model("openai", "gpt-4o") == "gpt-4o"
    assert resolve_minutes_model("anthropic", "") == "claude-3-5-haiku-latest"


def test_ai_minutes_each_provider():
    calls = []

    def post(url, headers, payload, timeout):
        calls.append((url, payload))
        if "openai" in url:
            return FakeResp({"choices": [{"message": {"content": "## Key points\n- ship"}}]})
        if "anthropic" in url:
            return FakeResp({"content": [{"type": "text", "text": "## Key points\n- ship"}]})
        return FakeResp({"candidates": [{"content": {"parts": [{"text": "## Key points\n- ship"}]}}]})

    for provider, model in (("openai", "gpt-4o-mini"),
                            ("anthropic", "claude-3-5-haiku-latest"),
                            ("gemini", "gemini-3.8-live")):
        r = generate_meeting_minutes(
            ENTRIES, provider=provider, api_key="k", selected_model=model,
            local_fallback=lambda: "LOCAL", post=post)
        assert r.source == "ai" and "Key points" in r.text, (provider, r)
    # Gemini minutes must not call the Live model.
    assert "gemini-3.5-flash-lite:generateContent" in calls[-1][0]


def test_fallbacks_are_local():
    boom = lambda *a: (_ for _ in ()).throw(RuntimeError("offline"))
    r = generate_meeting_minutes(ENTRIES, provider="openai", api_key="k",
                                 local_fallback=lambda: "LOCAL", post=boom)
    assert r.source == "local" and r.text == "LOCAL" and "offline" in r.error
    r = generate_meeting_minutes(ENTRIES, provider="openai", api_key="",
                                 local_fallback=lambda: "LOCAL", post=boom)
    assert r.source == "local" and r.error == "no API key"
    r = generate_meeting_minutes([], provider="openai", api_key="k",
                                 local_fallback=lambda: "", post=boom)
    assert r.source == "local"


def test_long_transcript_chunk_and_merge():
    entries = [{"time_str": "10:00:00", "original": "word " * 4000}]
    seen = []

    def post(url, headers, payload, timeout):
        seen.append(payload["messages"][1]["content"][:40])
        return FakeResp({"choices": [{"message": {"content": "## Key points\n- x"}}]})

    r = generate_meeting_minutes(entries, provider="openai", api_key="k",
                                 local_fallback=lambda: "LOCAL", post=post)
    assert r.source == "ai"
    assert len(seen) >= 3  # >=2 chunks + 1 merge call


if __name__ == "__main__":
    test_chunking(); test_model_resolution(); test_ai_minutes_each_provider()
    test_fallbacks_are_local(); test_long_transcript_chunk_and_merge()
    print("all tests passed")
