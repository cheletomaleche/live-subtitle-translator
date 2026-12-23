"""AI meeting minutes (T-017 phase 1).

Packages 2/3/4/5 generate meeting minutes with the provider/API key the
user already selected. The local extractive summary from
``session_packages.build_summary`` is only a fallback (no key, offline, or
the AI call fails) and is always labelled as NOT AI-generated.

Pure logic + one injectable HTTP POST, so this is unit-testable offline
without httpx installed (httpx is imported lazily for the real call).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Iterable

# The model picked for live subtitles is not always usable for a text
# request (Gemini Live models are audio-streaming models), so minutes use
# a text model per provider. Override with the MINUTES_MODEL env var.
DEFAULT_MINUTES_MODEL = {
    "gemini": "gemini-3.5-flash-lite",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-latest",
}

MAX_CHUNK_CHARS = 12000

MINUTES_NOTICE_ZH = (
    "AI 會議紀要：套餐 2/3/4/5 結束時，逐字稿會送到你選的 AI 供應商產生會議紀要，"
    "可能產生 API 費用。套餐 4/5「不存音檔」不代表逐字稿不會送出本機。"
    "套餐 1（只錄音、無逐字稿）不產生紀要。"
)
MINUTES_NOTICE_EN = (
    "AI meeting minutes: for packages 2/3/4/5 the transcript is sent to "
    "your selected AI provider at the end to write the minutes, which may "
    "incur API cost. Packages 4/5 keeping no audio file does not mean the "
    "transcript stays on this device. Package 1 (record only, no "
    "transcript) produces no minutes."
)

LOCAL_FALLBACK_LABEL_ZH = "本機重點節錄（非 AI 會議紀要）"
LOCAL_FALLBACK_LABEL_EN = "Local key-points extract (NOT AI meeting minutes)"

_SYSTEM_PROMPT = (
    "You write meeting minutes from a meeting transcript. "
    "Write in the main language of the transcript. "
    "Use exactly these Markdown sections, translated into that language: "
    "## Key points, ## Decisions, ## Action items, ## Open questions. "
    "Only state what the transcript supports; never invent names, dates, "
    "owners, deadlines or decisions. For action items include the owner "
    "and deadline only when the transcript states them. "
    "If a section has nothing, write a single bullet saying none was "
    "recorded (in the transcript's language). "
    "Output only the minutes, no preamble."
)

_MERGE_PROMPT = (
    "You merge partial meeting minutes from consecutive parts of one "
    "meeting into a single set of minutes. Keep the language of the "
    "partials. Use exactly these Markdown sections, translated into that "
    "language: ## Key points, ## Decisions, ## Action items, "
    "## Open questions. Deduplicate, keep chronological order where it "
    "matters, and never add anything the partials do not support. "
    "Output only the merged minutes, no preamble."
)


@dataclass
class MinutesResult:
    text: str          # Markdown body (without the top title)
    source: str        # "ai" or "local"
    provider: str = ""
    model: str = ""
    error: str = ""    # why AI was not used, when source == "local"


def transcript_text(entries: Iterable[dict]) -> str:
    """Original-language transcript lines (minutes follow the original)."""
    lines = []
    for e in entries:
        text = (e.get("original") or "").strip()
        if not text:
            continue
        stamp = e.get("time_str") or ""
        lines.append(f"[{stamp}] {text}" if stamp else text)
    return "\n".join(lines)


def chunk_text(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """Split on line boundaries into chunks of at most ``max_chars``."""
    if len(text) <= max_chars:
        return [text] if text else []
    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for line in text.splitlines():
        # A single over-long line is hard-split so no chunk exceeds the cap.
        while len(line) > max_chars:
            if current:
                chunks.append("\n".join(current))
                current, size = [], 0
            chunks.append(line[:max_chars])
            line = line[max_chars:]
        if size + len(line) + 1 > max_chars and current:
            chunks.append("\n".join(current))
            current, size = [], 0
        current.append(line)
        size += len(line) + 1
    if current:
        chunks.append("\n".join(current))
    return chunks


def resolve_minutes_model(provider: str, selected_model: str = "") -> str:
    override = os.getenv("MINUTES_MODEL", "").strip()
    if override:
        return override
    model = (selected_model or "").strip()
    # Live/translate/audio models cannot answer a plain text request.
    if model and not any(tag in model for tag in ("live", "translate", "audio")):
        return model
    return DEFAULT_MINUTES_MODEL.get(provider, "")


def _default_post(url: str, headers: dict, payload: dict, timeout: float):
    import httpx  # lazy: keeps this module importable without httpx

    return httpx.post(url, headers=headers, json=payload, timeout=timeout)


def _extract_usage(provider: str, payload: dict) -> tuple[int, int] | None:
    """(input_tokens, output_tokens) from provider usage metadata, if any."""
    try:
        if provider == "openai":
            u = payload.get("usage") or {}
            return int(u["prompt_tokens"]), int(u["completion_tokens"])
        if provider == "anthropic":
            u = payload.get("usage") or {}
            return int(u["input_tokens"]), int(u["output_tokens"])
        if provider == "gemini":
            u = payload.get("usageMetadata") or {}
            return int(u["promptTokenCount"]), int(u["candidatesTokenCount"])
    except (KeyError, TypeError, ValueError):
        return None
    return None


def _report_usage(on_usage, provider, model, system, user, text, payload):
    if on_usage is None:
        return
    usage = _extract_usage(provider, payload)
    event = {"feature": "minutes", "provider": provider, "model": model,
             "input_text": system + "\n" + user, "output_text": text}
    if usage is not None:
        event["input_tokens"], event["output_tokens"] = usage
    try:
        on_usage(event)
    except Exception:
        pass  # usage accounting must never break minutes generation


def _call_provider(provider: str, api_key: str, model: str,
                   system: str, user: str, post: Callable,
                   on_usage: Callable[[dict], None] | None = None) -> str:
    """One text completion from the selected provider; raises on failure.

    On success, ``on_usage`` (if given) receives one usage event for this
    call: real token counts when the provider returned usage metadata,
    otherwise the input/output texts for estimation (T-019). Counts only,
    never money.
    """
    if provider == "openai":
        resp = post(
            "https://api.openai.com/v1/chat/completions",
            {"Authorization": f"Bearer {api_key}",
             "Content-Type": "application/json"},
            {"model": model, "temperature": 0.2,
             "messages": [{"role": "system", "content": system},
                          {"role": "user", "content": user}]},
            120.0,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"OpenAI HTTP {resp.status_code}: {resp.text[:200]}")
        payload = resp.json()
        text = payload["choices"][0]["message"]["content"].strip()
        _report_usage(on_usage, provider, model, system, user, text, payload)
        return text
    if provider == "anthropic":
        resp = post(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": api_key, "anthropic-version": "2023-06-01",
             "content-type": "application/json"},
            {"model": model, "max_tokens": 4096, "temperature": 0.2,
             "system": system,
             "messages": [{"role": "user", "content": user}]},
            120.0,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Anthropic HTTP {resp.status_code}: {resp.text[:200]}")
        payload = resp.json()
        parts = payload.get("content", [])
        text = "".join(p.get("text", "") for p in parts
                       if p.get("type") == "text").strip()
        _report_usage(on_usage, provider, model, system, user, text, payload)
        return text
    if provider == "gemini":
        resp = post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            {"x-goog-api-key": api_key, "Content-Type": "application/json"},
            {"systemInstruction": {"parts": [{"text": system}]},
             "contents": [{"role": "user", "parts": [{"text": user}]}],
             "generationConfig": {"temperature": 0.2}},
            120.0,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini HTTP {resp.status_code}: {resp.text[:200]}")
        payload = resp.json()
        candidates = payload.get("candidates", [])
        parts = candidates[0]["content"]["parts"] if candidates else []
        text = "".join(p.get("text", "") for p in parts).strip()
        _report_usage(on_usage, provider, model, system, user, text, payload)
        return text
    raise RuntimeError(f"unknown provider: {provider!r}")


def generate_meeting_minutes(
    entries: list[dict],
    *,
    provider: str,
    api_key: str,
    selected_model: str = "",
    local_fallback: Callable[[], str],
    post: Callable | None = None,
    on_usage: Callable[[dict], None] | None = None,
) -> MinutesResult:
    """AI minutes by default; labelled local extract only as fallback.

    ``local_fallback`` returns the extractive summary body. Long
    transcripts are minuted per chunk and then merged with one more call;
    if only the merge fails, the per-chunk AI minutes are kept (still AI,
    with the merge failure noted in ``error``).
    """
    text = transcript_text(entries)
    if not text:
        return MinutesResult(text=local_fallback(), source="local",
                             error="no transcript content")
    if not api_key:
        return MinutesResult(text=local_fallback(), source="local",
                             provider=provider, error="no API key")
    model = resolve_minutes_model(provider, selected_model)
    post = post or _default_post
    try:
        chunks = chunk_text(text)
        partials = [
            _call_provider(provider, api_key, model, _SYSTEM_PROMPT,
                           f"Transcript part {i + 1}/{len(chunks)}:\n\n{chunk}",
                           post, on_usage=on_usage)
            for i, chunk in enumerate(chunks)
        ]
        partials = [p for p in partials if p]
        if not partials:
            raise RuntimeError("provider returned empty minutes")
        if len(partials) == 1:
            return MinutesResult(text=partials[0], source="ai",
                                 provider=provider, model=model)
        try:
            merged = _call_provider(
                provider, api_key, model, _MERGE_PROMPT,
                "\n\n---\n\n".join(partials), post, on_usage=on_usage)
            if not merged:
                raise RuntimeError("provider returned empty merged minutes")
            return MinutesResult(text=merged, source="ai",
                                 provider=provider, model=model)
        except Exception as exc:  # noqa: BLE001 - keep the AI partials
            body = "\n\n".join(
                f"### Part {i + 1}\n\n{p}" for i, p in enumerate(partials))
            return MinutesResult(text=body, source="ai", provider=provider,
                                 model=model, error=f"merge failed: {exc}")
    except Exception as exc:  # noqa: BLE001 - any AI failure -> local
        return MinutesResult(text=local_fallback(), source="local",
                             provider=provider, model=model, error=str(exc))
