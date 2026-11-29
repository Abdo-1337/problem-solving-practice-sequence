"""Add-on configuration reader with safe pure-Python fallback defaults."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


DEFAULT_CONFIG: Dict[str, Any] = {
    "target_deck_name": "",
    "max_problems_per_sequence": 200,
    "confirm_destructive_actions": True,
    "debug_logging": False,
}


def get_config() -> Dict[str, Any]:
    """Return merged user configuration from Anki AddonManager or local JSON defaults."""
    merged = dict(DEFAULT_CONFIG)
    cfg_path = Path(__file__).resolve().parent / "config.json"
    if cfg_path.exists():
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged.update(raw)
        except Exception:
            pass
    try:
        from aqt import mw
        addon_mgr = getattr(mw, "addonManager", None)
        get_cfg = getattr(addon_mgr, "getConfig", None)
        if callable(get_cfg):
            pkg = __package__ or "problem_solving_sequence"
            user_cfg = get_cfg(pkg)
            if isinstance(user_cfg, dict):
                merged.update(user_cfg)
    except Exception:
        pass
    return merged
