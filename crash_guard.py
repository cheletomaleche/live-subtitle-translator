"""Crash logging + secret masking (v1.5.0 Windows test fix).

The window vanished during the supervisor's Windows test with no
traceback visible. Without that traceback the root cause is unproven,
so this module adds defence in depth:

- ``sanitize`` masks API keys (and key-shaped strings) out of any
  error text before it reaches the UI or a log file. A multi-line
  paste into the key field was echoed verbatim by a provider error;
  that must never happen again.
- ``install_crash_guard`` writes uncaught exceptions (main thread,
  worker threads, Qt slots via sys.excepthook) and native crashes
  (faulthandler) to ``crash.log`` next to the project, so the next
  disappearance leaves evidence.
"""

from __future__ import annotations

import faulthandler
import re
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path
from typing import Callable

CRASH_LOG = Path(__file__).resolve().parent / "crash.log"
_FAULT_FH = None  # Keep faulthandler stream open for process lifetime.

# Key-shaped strings: long tokens, Bearer values, x-goog-api-key values.
_PATTERNS = [
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]+"),
    re.compile(r"(?i)(x-goog-api-key|x-api-key|authorization|api[_-]?key)"
               r"(\s*[:=]\s*|\s+)([^\s'\"]+)"),
    re.compile(r"\b(?:sk|AIza)[A-Za-z0-9._\-]{8,}"),
    re.compile(r"\bAQ\.[A-Za-z0-9._\-]{8,}"),
]


def sanitize(text: object, secrets: object = ()) -> str:
    """Return str(text) with secrets and key-shaped strings masked."""
    out = str(text)
    if isinstance(secrets, str):
        secrets = (secrets,)
    for secret in secrets or ():
        secret = str(secret or "")
        # Mask the whole secret and each line of a multi-line paste.
        for piece in [secret, *secret.splitlines()]:
            piece = piece.strip()
            if len(piece) >= 4:
                out = out.replace(piece, "***")
    for pat in _PATTERNS:
        out = pat.sub(lambda m: (m.group(1) + m.group(2) + "***")
                      if m.lastindex and m.lastindex >= 3 else "***", out)
    return out


def valid_api_key(key: str) -> bool:
    """A real key is one line with no whitespace. A multi-line paste
    (e.g. shell commands) is rejected before it reaches a header."""
    key = (key or "").strip()
    return bool(key) and not any(c.isspace() for c in key)


def log_crash(kind: str, exc: BaseException | None = None,
              secrets: object = ()) -> None:
    try:
        lines = [f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] {kind}"]
        if exc is not None:
            lines.append("".join(traceback.format_exception(
                type(exc), exc, exc.__traceback__)))
        with CRASH_LOG.open("a", encoding="utf-8") as fh:
            fh.write(sanitize("\n".join(lines), secrets) + "\n")
    except Exception:
        pass  # logging must never crash the app


def install_crash_guard(
    secrets: object = (),
    on_error: Callable[[str], None] | None = None,
) -> None:
    """Log uncaught exceptions instead of dying silently.

    Qt slots: PySide6 routes unhandled slot exceptions to
    sys.excepthook and may abort the process if it propagates; a
    logging hook that returns normally keeps the window alive.
    When ``on_error`` is supplied, sanitized error summaries are also
    forwarded to the UI so every unexpected failure shows a warning.
    """
    global _FAULT_FH
    if _FAULT_FH is None:
        try:
            _FAULT_FH = CRASH_LOG.open("a", encoding="utf-8")
            faulthandler.enable(file=_FAULT_FH)  # native (audio/COM) crashes
        except Exception:
            pass

    def _notify(prefix: str, exc: BaseException | None) -> None:
        if on_error is None or exc is None:
            return
        try:
            msg = sanitize(f"{prefix}: {type(exc).__name__}: {exc}", secrets)
            on_error(msg)
        except Exception:
            pass

    def _hook(exc_type, exc, tb):
        log_crash("uncaught (main/Qt)", exc, secrets)
        print(sanitize(f"Error logged to crash.log: {exc}", secrets),
              file=sys.stderr)
        _notify("Unexpected error", exc)

    def _thread_hook(args):
        log_crash(f"uncaught (thread {args.thread.name})",
                  args.exc_value, secrets)
        _notify(f"Background error ({args.thread.name})", args.exc_value)

    sys.excepthook = _hook
    threading.excepthook = _thread_hook
