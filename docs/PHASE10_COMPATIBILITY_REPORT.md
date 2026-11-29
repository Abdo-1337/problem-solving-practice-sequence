# Phase 10 Compatibility & Cross-Environment Report (`0.6.0`)

This report documents what has been **directly executed** versus what is **targeted by Anki API contract**, without unverified extrapolations.

---

## 1. Manifest & Add-on Loading Contract

Verified against Anki `26.05` `aqt.addons.AddonManager`:
- **Package ID:** `problem_solving_sequence`
- **Version:** `0.6.0` (`human_version: "0.6.0 (Desktop-only)"`)
- **Minimum Point Version:** `240600` (`aqt.addons.int_version_to_str(240600) == "24.06"`)
- **Maximum Point Version:** `0` (open forward compatibility)
- **Root Layout:** `manifest.json`, `__init__.py`, `config.json`, plus runtime modules and `ui/` submodule directly at the `.ankiaddon` archive root (zero wrapper folder, zero `__pycache__`).

---

## 2. Anki Desktop & Client Matrix

| Environment | Point Version | Verification Status | Technical Contract & Findings |
|---|---|---|---|
| **Anki Desktop `26.05` (Linux / Qt6)** | `260500` | **Verified (Live Executed + `398` PyQt6/Anki tests)** | `_append_hook_once()` safely handles Anki 26.05 non-iterable `Hook` objects (`_hooks`); `reviewer_did_receive_webview_message`, `reviewer_will_answer_card`, `editor_did_init_buttons`, `profile_did_open`, `AnkiWebView`, `col.update_note`, and `theme_manager.night_mode` all verified in live window sessions. |
| **Anki Desktop `25.02` – `25.09` (Qt6)** | `250200`–`250900` | **Targeted by API Contract (Not Executed)** | Relies exclusively on stable Qt6 + `aqt.gui_hooks` signatures documented since 24.06 (`reviewer_did_receive_webview_message`, `profile_did_open`, `col.models`, `col.update_note`). Compatible via API inspection; local 25.x binary not installed. |
| **Anki Desktop `24.06` – `24.11` (Qt6)** | `240600`–`241100` | **Minimum Supported Target (`min_point_version: 240600`, Not Executed)** | Enforces `24.06` floor in `manifest.json`. Uses standard `update_note` and `QDialog.DialogCode.Accepted` (`fallback` for older attributes retained). Local 24.x binary not installed. |
| **Anki `< 24.06` / Qt5** | `< 240600` | **Excluded / Unsupported** | Rejected cleanly by Anki add-on manager version check (`min_point_version: 240600`). |
| **macOS / Windows Desktop** | `>= 24.06` | **Targeted (Cross-Platform Python/Qt6, Not Executed)** | Path logic uses `pathlib.Path`, card JS avoids OS-specific APIs, pause button uses inline `<svg>` instead of platform fonts, font stacks fall back across Apple/Windows/Linux system UI fonts. Not executed on macOS/Windows hardware. |
| **AnkiMobile / AnkiDroid / AnkiWeb** | N/A | **Unsupported for Progression/UI** | Interactive Reviewer `pycmd()`, Sequence Editor dialogs, and local JSONL analytics run on Desktop only. Existing notes sync cleanly and render read-only derived fields cleanly on mobile clients. |

---

## 3. Existing User Data & Template Upgrade Compatibility

1. **Schema (`SCHEMA_VERSION = 1`):** Fully backward-compatible across Phases 6–10 (`self_evaluation`, `evaluation_criteria`, `first_completed_at`, `completion_at`, legacy `PracticeEvent` lines without `evaluation_criteria`).
2. **Legacy Template Detection & Preservation ([`notetype.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/notetype.py#L64-L170)):**
   - Automatically recognizes and upgrades unmodified Phase 5, 7, 8, and 9 templates to Phase 10 Rawdah styling cleanly on profile open.
   - Detects user-edited templates as `status = "user_customized"` and skips overwriting them unless explicitly requested (`allow_overwrite_customized=True`).
3. **Practice Queue Migration ([`migration.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/migration.py)):** Verified across pure-Python dry-run + live SQLite `.colpkg` collection backup tests.
