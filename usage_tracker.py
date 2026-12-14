"""Persistent per-model API token & request usage tracker."""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path


def format_token_count(count: int) -> str:
    """Format token count compactly (e.g., 850, 1.2K, 1.25M)."""
    n = max(0, int(count))
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        val = n / 1_000
        return f"{val:.1f}K" if val < 100 else f"{val:.0f}K"
    return str(n)


class UsageTracker:
    """Thread-safe JSON-backed cumulative token & request tracker grouped by provider/model."""

    def __init__(self, storage_path: Path) -> None:
        self.storage_path = storage_path
        self._lock = threading.Lock()
        self._models: dict[str, dict] = {}
        self.load()

    def load(self) -> None:
        with self._lock:
            if not self.storage_path.exists():
                self._models = {}
                return
            try:
                raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
                models = raw.get("models", {})
                if isinstance(models, dict):
                    self._models = models
                else:
                    self._models = {}
            except Exception:
                self._models = {}

    def _save_locked(self) -> None:
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"models": self._models}
            self.storage_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def record(
        self,
        provider: str,
        model: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        requests: int = 1,
    ) -> None:
        in_tok = max(0, int(input_tokens))
        out_tok = max(0, int(output_tokens))
        reqs = max(0, int(requests))
        if in_tok == 0 and out_tok == 0 and reqs == 0:
            return

        key = f"{provider}::{model}"
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            entry = self._models.get(key)
            if entry is None:
                entry = {
                    "provider": provider,
                    "model": model,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "requests": 0,
                    "last_used": now_str,
                }
                self._models[key] = entry
            entry["input_tokens"] = int(entry.get("input_tokens", 0)) + in_tok
            entry["output_tokens"] = int(entry.get("output_tokens", 0)) + out_tok
            entry["requests"] = int(entry.get("requests", 0)) + reqs
            entry["last_used"] = now_str
            self._save_locked()

    def get_all(self) -> list[dict]:
        with self._lock:
            rows = []
            for entry in self._models.values():
                in_tok = int(entry.get("input_tokens", 0))
                out_tok = int(entry.get("output_tokens", 0))
                rows.append(
                    {
                        "provider": str(entry.get("provider", "")),
                        "model": str(entry.get("model", "")),
                        "input_tokens": in_tok,
                        "output_tokens": out_tok,
                        "total_tokens": in_tok + out_tok,
                        "requests": int(entry.get("requests", 0)),
                        "last_used": str(entry.get("last_used", "")),
                    }
                )
            rows.sort(key=lambda r: (r["total_tokens"], r["requests"]), reverse=True)
            return rows

    def get_totals(self) -> dict:
        rows = self.get_all()
        in_sum = sum(r["input_tokens"] for r in rows)
        out_sum = sum(r["output_tokens"] for r in rows)
        req_sum = sum(r["requests"] for r in rows)
        return {
            "input_tokens": in_sum,
            "output_tokens": out_sum,
            "total_tokens": in_sum + out_sum,
            "requests": req_sum,
        }

    def reset(self) -> None:
        with self._lock:
            self._models = {}
            self._save_locked()
