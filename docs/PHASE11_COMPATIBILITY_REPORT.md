# Phase 11 Compatibility Report (`0.7.0`)

Explicit scope separation between **locally executed verification** and **API-targeted compatibility**.

---

## 1. Runtime & Platform Matrix

| Target Environment | Status | Evidence & Technical Basis |
|---|---|---|
| **Anki Desktop `26.05` (Linux / Qt6 / PyQt6)** | **Verified (Live Executed + `420` automated tests)** | Cold startup on isolated `/tmp/anki_pss_test`, live Reviewer DOM interaction + SQLite note saves, 5-tab `InsightsHubDialog` (`AnkiWebView` + native `QTreeWidget`), Light & Dark Rawdah themes, `0.6.0 → 0.7.0` template + historical backfill migration. |
| **Anki Desktop `24.06` – `25.09` (Qt6)** | **Targeted by API Contract (`min_point_version: 240600`) — Not Locally Executed** | Relies exclusively on stable Qt6/Anki APIs (`aqt.gui_hooks.profile_did_open`, `reviewer_did_receive_webview_message`, `reviewer_will_answer_card`, `editor_did_init_buttons`, `col.update_note`, `QTreeWidget`, `QHeaderView.ResizeMode` with Qt5/Qt6 enum lookup). No local 24.x/25.x binary installed. |
| **macOS / Windows Desktop (`>= 24.06`)** | **Targeted Cross-Platform APIs — Not Locally Executed** | Uses `pathlib.Path`, UTF-8 atomic `os.replace()`, pure Python `zoneinfo`/`datetime` (via `astimezone()`), system-UI CSS font stacks, and standard Qt6 widgets without OS-specific paths or fonts. |
| **Anki `< 24.06` / Qt5** | **Unsupported** | Gated via `min_point_version: 240600` in [`manifest.json`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/manifest.json). |
| **AnkiMobile / AnkiDroid / AnkiWeb** | **Unsupported for Progression & Gamification** | Desktop add-on Python hooks (`pycmd()`), `gamification_state.json`, Skill Tree, Quests, and Insights Hub require Anki Desktop. Sequence notes sync normally and display current problem cards cleanly as static HTML. |

---

## 2. Backward Compatibility with Prior Releases

1. **Preserved `Tools → Problem Solving` Menu Contract:** Exact `8` menu items (`MENU_ITEMS`) preserved (`New Sequence`, `Edit Sequence…`, `My Sequences`, `Insights Dashboard`, `Migrate from Practice Queue…`, `Repair Sequence…`, `Undo Last Editor Action`, `About`); **My Journey**, **Skill Tree**, and **Achievements & Records** integrate cleanly as tabs `2`, `3`, and `4` of the Hub without disturbing tabs `0` (`Insights Dashboard`) and `1` (`My Sequences`).
2. **Note-Type Upgrade Safety ([`notetype.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/notetype.py#L64-L170)):** Unmodified Phase 5, 7, 8, 9, and 10 templates auto-upgrade safely on boot (`up_to_date`), while custom user templates are detected and preserved (`user_customized`).
3. **Python Versions Verified:** Executed automated tests cleanly under both **Python `3.10.12`** (`.venv` offline suite: `369 passed, 51 skipped`) and **Python `3.13`** (Anki `26.05` runtime: `420 passed, 0 failed`).
