"""Safe, bounded diagnostic logging for Anki runtime troubleshooting.

Writes concise diagnostic entries ONLY when:
- an error or unexpected runtime condition occurs (e.g. hook registration
  failure, card resolution failure, note persistence error, redraw error), OR
- explicit debug tracing is enabled via config (`debug_logging=True`) or env
  (`PSS_DEBUG=1`).

During normal error-free Anki usage, no noisy logs are written. File size is
capped (rotating to a single backup or truncating older lines beyond
``MAX_LOG_BYTES``) so disk usage remains negligible.
"""

from __future__ import annotations

import os
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional


DIAGNOSTIC_LOG_FILENAME: str = "diagnostic.log"
MAX_LOG_BYTES: int = 128 * 1024  # 128 KiB cap


def _addon_dir() -> Path:
    """Return the add-on storage directory (patchable in unit tests)."""
    return Path(__file__).resolve().parent


def diagnostic_log_path() -> Path:
    """Return the path to the add-on's diagnostic log file."""
    return _addon_dir() / DIAGNOSTIC_LOG_FILENAME


def is_debug_enabled() -> bool:
    """Return True when verbose debug tracing is explicitly requested."""
    if os.environ.get("PSS_DEBUG", "").strip() in {"1", "true", "TRUE", "yes"}:
        return True
    try:
        from .config import get_config
        cfg = get_config()
        return bool(cfg.get("debug_logging", False))
    except Exception:
        return False


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_line(level: str, component: str, message: str, exc: Optional[BaseException] = None) -> None:
    """Append a bounded diagnostic record (best-effort, never raises)."""
    try:
        path = diagnostic_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > MAX_LOG_BYTES:
            # Keep tail half when capped so recent diagnostics are preserved
            raw = path.read_text(encoding="utf-8", errors="replace")
            tail = raw[-(MAX_LOG_BYTES // 2):]
            nl = tail.find("\n")
            if nl != -1:
                tail = tail[nl + 1:]
            path.write_text(tail, encoding="utf-8")

        lines = [f"[{_utc_stamp()}] [{level}] [{component}] {message}"]
        if exc is not None:
            tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
            if tb:
                lines.append(tb)
        with path.open("a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except Exception:
        pass


def log_error(component: str, message: str, exc: Optional[BaseException] = None) -> None:
    """Record an error diagnostic entry safely."""
    _write_line("ERROR", component, message, exc=exc)


def log_warning(component: str, message: str) -> None:
    """Record a warning diagnostic entry safely."""
    _write_line("WARN", component, message)


def log_debug(component: str, message: str) -> None:
    """Record a debug trace entry ONLY when explicit debug tracing is enabled."""
    if is_debug_enabled():
        _write_line("DEBUG", component, message)


def read_recent_diagnostics(max_lines: int = 40) -> List[str]:
    """Return the most recent diagnostic log lines (empty list if none)."""
    try:
        path = diagnostic_log_path()
        if not path.exists():
            return []
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return lines[-max_lines:]
    except Exception:
        return []
