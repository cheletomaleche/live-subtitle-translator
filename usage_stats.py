"""Token usage accounting (T-019): counts only, never money.

Records input/output token counts and call counts per feature / provider /
model, persisted locally in ``usage_stats.json`` next to the app. There are
deliberately NO price, currency, cost or budget fields anywhere in this
module or the dashboard: estimated money figures were removed as
inaccurate; official quota lives in the provider's own console.

When a provider stream does not return usage metadata, token counts are
estimated from text volume (see ``estimate_tokens``) and the entry is
flagged ``estimated`` so the dashboard can say so.

Pure logic + JSON file I/O, no Qt and no network: unit-testable anywhere.
"""
from __future__ import annotations

import json
import math
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Iterable

# Features that make provider calls. Package 1 (record only) makes none.
FEATURES = ("transcript", "translation", "minutes")

_EMPTY = {"input_tokens": 0, "output_tokens": 0, "calls": 0,
          "estimated_calls": 0, "has_estimated": False}


def estimate_tokens(text: str) -> int:
    """Rough token estimate from text volume.

    CJK characters count ~1 token each; other text ~4 chars per token.
    Empty text is 0; any non-empty text is at least 1. This is an
    estimate only — used when the provider returns no usage metadata.
    """
    if not text:
        return 0
    cjk = 0
    other = 0
    for ch in text:
        o = ord(ch)
        if (
            0x4E00 <= o <= 0x9FFF      # CJK unified
            or 0x3400 <= o <= 0x4DBF   # CJK ext A
            or 0x3040 <= o <= 0x30FF   # hiragana / katakana
            or 0xAC00 <= o <= 0xD7AF   # hangul syllables
            or 0xF900 <= o <= 0xFAFF   # CJK compatibility
        ):
            cjk += 1
        elif not ch.isspace():
            other += 1
    return max(1, cjk + math.ceil(other / 4))


def _bucket() -> dict:
    return dict(_EMPTY)


def _add(bucket: dict, entry: dict) -> None:
    bucket["input_tokens"] += int(entry.get("input_tokens") or 0)
    bucket["output_tokens"] += int(entry.get("output_tokens") or 0)
    bucket["calls"] += int(entry.get("calls") or 0)
    if entry.get("estimated"):
        bucket["estimated_calls"] = bucket.get("estimated_calls", 0) + int(entry.get("calls") or 0)
        bucket["has_estimated"] = True


def aggregate(entries: Iterable[dict], *, session_id: str = "",
              today: str | None = None) -> dict:
    """Aggregate usage entries into dashboard buckets.

    Returns session / today / total buckets plus by_feature and by_model
    breakdowns; each bucket is {input_tokens, output_tokens, calls, estimated_calls,
    has_estimated}.
    ``today`` is an ISO date string (defaults to the local today).
    """
    today = today or date.today().isoformat()
    result = {
        "session": _bucket(),
        "today": _bucket(),
        "total": _bucket(),
        "by_feature": {},
        "by_model": {},
        "estimated_calls": 0,
        "has_estimated": False,
    }
    for entry in entries:
        _add(result["total"], entry)
        if session_id and entry.get("session_id") == session_id:
            _add(result["session"], entry)
        if entry.get("date") == today:
            _add(result["today"], entry)
        feature = entry.get("feature") or "unknown"
        _add(result["by_feature"].setdefault(feature, _bucket()), entry)
        model_key = entry.get("model") or entry.get("provider") or "unknown"
        _add(result["by_model"].setdefault(model_key, _bucket()), entry)
        if entry.get("estimated"):
            result["estimated_calls"] += int(entry.get("calls") or 0)
            result["has_estimated"] = True
    return result


def format_usage_line(bucket: dict, lang: str = "zh-TW") -> str:
    """'Token in 12,480 · out 3,210 · 呼叫 42 次' / '... · 42 calls'."""
    head = (f"Token in {int(bucket.get('input_tokens') or 0):,} · "
            f"out {int(bucket.get('output_tokens') or 0):,} · ")
    calls = int(bucket.get("calls") or 0)
    estimated = bool(bucket.get("has_estimated") or bucket.get("estimated_calls"))
    if lang == "zh-TW":
        return head + f"呼叫 {calls:,} 次" + ("（估算）" if estimated else "")
    return head + f"{calls:,} calls" + (" (estimated)" if estimated else "")


class UsageStats:
    """Append-only usage log persisted as JSON (local file only)."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()
        self.entries: list[dict] = self._load()

    def _load(self) -> list[dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return []
        entries = data.get("entries") if isinstance(data, dict) else None
        return [e for e in entries if isinstance(e, dict)] if entries else []

    def _save_locked(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            tmp.write_text(
                json.dumps({"version": 1, "entries": self.entries},
                           ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
            tmp.replace(self.path)
        except Exception:
            # Usage accounting must never break a live session; the
            # in-memory entries still drive the mini-window bar.
            pass

    def record(self, *, feature: str, provider: str = "", model: str = "",
               input_tokens: int | None = None,
               output_tokens: int | None = None,
               input_text: str = "", output_text: str = "",
               session_id: str = "", calls: int = 1,
               when: datetime | None = None) -> dict:
        """Record one completed provider call (calls=1 per round).

        Pass real token counts when the provider returned usage metadata;
        otherwise pass the texts and counts are estimated + flagged.
        """
        estimated = input_tokens is None or output_tokens is None
        if input_tokens is None:
            input_tokens = estimate_tokens(input_text)
        if output_tokens is None:
            output_tokens = estimate_tokens(output_text)
        now = when or datetime.now()
        entry = {
            "ts": now.isoformat(timespec="seconds"),
            "date": now.date().isoformat(),
            "session_id": session_id,
            "feature": feature,
            "provider": provider,
            "model": model,
            "input_tokens": max(0, int(input_tokens)),
            "output_tokens": max(0, int(output_tokens)),
            "calls": max(0, int(calls)),
            "estimated": bool(estimated),
        }
        with self._lock:
            self.entries.append(entry)
            self._save_locked()
        return entry

    def aggregate(self, *, session_id: str = "",
                  today: str | None = None) -> dict:
        with self._lock:
            entries = list(self.entries)
        return aggregate(entries, session_id=session_id, today=today)

    def session_bucket(self, session_id: str) -> dict:
        return self.aggregate(session_id=session_id)["session"]

    def reset(self) -> None:
        """Clear all locally recorded token usage entries and persist."""
        with self._lock:
            self.entries.clear()
            self._save_locked()
