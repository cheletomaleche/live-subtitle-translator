"""Persistent per-model API token & request usage tracker."""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path


USD_TO_TWD = 32.5
USD_TO_EUR = 0.92

SUPPORTED_CURRENCIES: list[tuple[str, str]] = [
    ("TWD", "TWD (NT$)"),
    ("USD", "USD ($)"),
    ("EUR", "EUR (€)"),
]
VALID_CURRENCIES: set[str] = {code for code, _ in SUPPORTED_CURRENCIES}
CURRENCY_SYMBOLS: dict[str, str] = {
    "TWD": "NT$",
    "USD": "$",
    "EUR": "€",
}

# Estimated pricing in USD per 1M tokens: (input_usd_per_1m, output_usd_per_1m)
# Live models use native audio input/output rates; batch Flash models use audio input + text output rates.
MODEL_PRICING_USD_PER_1M: dict[str, tuple[float, float]] = {
    # Gemini Live (native audio)
    "gemini-4-live": (3.00, 12.00),
    "gemini-4-live-translate": (3.00, 12.00),
    "gemini-3.8-live": (3.00, 12.00),
    "gemini-3.5-live-translate-preview": (3.00, 12.00),
    "gemini-3.1-flash-live-preview": (1.50, 6.00),
    "gemini-2.5-flash-native-audio-latest": (1.00, 4.00),
    # Gemini Budget Batch (audio input + text JSON output)
    "gemini-3.5-flash-lite": (0.50, 0.40),
    "gemini-3.5-flash": (1.00, 2.50),
    # OpenAI GPT (text translation tokens)
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1": (2.00, 8.00),
    # Anthropic Claude
    "claude-3-5-haiku-latest": (0.80, 4.00),
    "claude-sonnet-4-20250514": (3.00, 15.00),
    "claude-3-7-sonnet-latest": (3.00, 15.00),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate API cost in USD based on per-1M token pricing."""
    in_rate, out_rate = MODEL_PRICING_USD_PER_1M.get(model, (1.00, 3.00))
    return (max(0, input_tokens) / 1_000_000.0) * in_rate + (max(0, output_tokens) / 1_000_000.0) * out_rate


def estimate_cost_twd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate API cost in TWD based on per-1M token pricing."""
    return estimate_cost_usd(model, input_tokens, output_tokens) * USD_TO_TWD


def estimate_cost_eur(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate API cost in EUR based on per-1M token pricing."""
    return estimate_cost_usd(model, input_tokens, output_tokens) * USD_TO_EUR


def format_currency(amount: float, currency: str = "TWD") -> str:
    """Format estimated cost cleanly in TWD, USD, or EUR."""
    code = currency.upper() if currency else "TWD"
    prefix = CURRENCY_SYMBOLS.get(code, "NT$")
    if amount <= 0:
        return f"{prefix}0.00"
    if amount < 0.01:
        return f"{prefix}{amount:.4f}"
    return f"{prefix}{amount:.2f}"


def format_twd(amount: float) -> str:
    """Format estimated TWD cost cleanly."""
    return format_currency(amount, "TWD")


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
                model_id = str(entry.get("model", ""))
                cost_usd = estimate_cost_usd(model_id, in_tok, out_tok)
                cost_twd = cost_usd * USD_TO_TWD
                cost_eur = cost_usd * USD_TO_EUR
                rows.append(
                    {
                        "provider": str(entry.get("provider", "")),
                        "model": model_id,
                        "input_tokens": in_tok,
                        "output_tokens": out_tok,
                        "total_tokens": in_tok + out_tok,
                        "requests": int(entry.get("requests", 0)),
                        "est_cost_usd": cost_usd,
                        "est_cost_twd": cost_twd,
                        "est_cost_eur": cost_eur,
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
        cost_usd_sum = sum(r["est_cost_usd"] for r in rows)
        cost_twd_sum = sum(r["est_cost_twd"] for r in rows)
        cost_eur_sum = sum(r["est_cost_eur"] for r in rows)
        return {
            "input_tokens": in_sum,
            "output_tokens": out_sum,
            "total_tokens": in_sum + out_sum,
            "requests": req_sum,
            "est_cost_usd": cost_usd_sum,
            "est_cost_twd": cost_twd_sum,
            "est_cost_eur": cost_eur_sum,
        }

    def reset(self) -> None:
        with self._lock:
            self._models = {}
            self._save_locked()
