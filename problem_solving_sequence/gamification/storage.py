"""Atomic local JSON persistence & corruption recovery for GamificationState."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Tuple

from .models import GamificationState


GAMIFICATION_STATE_FILENAME: str = "gamification_state.json"


def _addon_dir() -> Path:
    """Return the add-on's persistent local storage directory (delegates to practice_log._addon_dir)."""
    from .. import practice_log as _pl
    return _pl._addon_dir()


def state_path() -> Path:
    return _addon_dir() / GAMIFICATION_STATE_FILENAME


def _backup_path() -> Path:
    return _addon_dir() / f"{GAMIFICATION_STATE_FILENAME}.bak"


def save_gamification_state(state: GamificationState) -> bool:
    """Persist *state* atomically via temp file + backup rotation + os.replace."""
    target = state_path()
    tmp_path = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    bak_path = _backup_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(state.to_dict(), indent=2, ensure_ascii=False)
        with tmp_path.open("w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        if target.exists():
            try:
                old_data = target.read_bytes()
                # Preserve backup only if it parses cleanly
                json.loads(old_data.decode("utf-8"))
                bak_path.write_bytes(old_data)
            except Exception:
                pass
        os.replace(tmp_path, target)
        return True
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        return False


def load_gamification_state() -> Tuple[GamificationState, bool]:
    """Load local GamificationState safely.

    Returns ``(state, file_existed_and_valid)``.
    If primary JSON is corrupted, backs up the corrupted bytes, tries `.bak`,
    or returns an empty state annotated for deterministic reconstruction.
    """
    target = state_path()
    bak_path = _backup_path()

    if target.exists():
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return (GamificationState.from_dict(raw), True)
            raise ValueError("gamification_state root must be a JSON object")
        except Exception as exc:
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            corrupt_copy = target.with_name(f"gamification_state.corrupt.{ts}.json")
            try:
                corrupt_copy.write_bytes(target.read_bytes())
            except Exception:
                pass
            if bak_path.exists():
                try:
                    raw_bak = json.loads(bak_path.read_text(encoding="utf-8"))
                    if isinstance(raw_bak, dict):
                        st = GamificationState.from_dict(raw_bak)
                        note = f"Recovered from backup after primary parse failure ({exc})"
                        return (
                            st.with_changes(
                                corruption_recovery_notes=st.corruption_recovery_notes + (note,)
                            ),
                            True,
                        )
                except Exception:
                    pass
            return (
                GamificationState(
                    corruption_recovery_notes=(
                        f"Primary gamification_state.json corrupted ({exc}); backed up and queued rebuild",
                    )
                ),
                False,
            )

    if bak_path.exists():
        try:
            raw_bak = json.loads(bak_path.read_text(encoding="utf-8"))
            if isinstance(raw_bak, dict):
                st = GamificationState.from_dict(raw_bak)
                return (
                    st.with_changes(
                        corruption_recovery_notes=st.corruption_recovery_notes
                        + ("Restored gamification_state from .bak file",)
                    ),
                    True,
                )
        except Exception:
            pass

    return (GamificationState(), False)
