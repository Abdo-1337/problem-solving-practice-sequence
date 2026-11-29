# Compatibility Matrix — Problem Solving Practice Sequence (`0.9.0rc4`)

## Anki Desktop Versions

| Anki Version | Point Version | Status | Evidence & Notes |
|---|---|---|---|
| **Anki 26.05 (Qt6 / Linux)** | `260500` | **Verified (Live Executed)** | Full offscreen test suite + packaged `.ankiaddon` (`0.9.0rc3`) live execution across DeckBrowser Light/Dark widgets, Single-Row Platform Shell down to `985x780`, distinct State color pills, Directory & interactive `AnkiWebView` Problem Workspace (`Repeat`/`Move on` keeping SRS untouched), Split Reviewer Front/Back (`1160x820`, `680x820`, Dark), Multi-Year `L1`–`L12+` Journey Profile & LeetCode Yearly/Monthly Activity Calendar, Interactive Pan/Zoom Skill Dependency Graph & synchronized List view, Stratified SVG Achievements, Settings, Sequence Editor + Console Preview, Empty State onboarding, Long-Text elision, and `PSS Internal Data` sync health. |
| **Anki 25.09 / 25.02 / 25.07 (Qt6)** | `250200`–`250900` | **Targeted by API Contract** | Uses standard `aqt.gui_hooks` (`profile_did_open`, `deck_browser_will_render_content`, `reviewer_did_receive_webview_message`, `reviewer_will_answer_card`, `editor_did_init_buttons`), `mw.col`, `mw.addonManager`, and `PyQt6` APIs introduced in 24.x. Not locally executed. |
| **Anki 24.06 – 24.11 (Qt6)** | `240600`–`241100` | **Minimum Supported Target (`min_point_version: 240600`)** | Declared minimum in `manifest.json`. Uses Anki 24.06+ `reviewer_will_answer_card` / `update_note` APIs cleanly with fallbacks (`browser_will_show` not required). Not locally executed on 24.06 binary. |
| **Anki < 24.06 / Qt5** | `< 240600` | **Not Supported** | Blocked cleanly by `min_point_version: 240600` in `manifest.json`. |
| **AnkiMobile / AnkiDroid / AnkiWeb** | N/A | **Desktop Progression Only (`PSS Internal Data` Syncs Through AnkiWeb)** | Sequence notes and suspended `PSS Internal Data` records (`queue == -1`) sync transparently through AnkiWeb between desktop clients. Sequence editor, DeckBrowser widget, and interactive `pycmd()` controls require Anki Desktop. |

## Operating Systems

| OS | Status | Notes |
|---|---|---|
| **Linux (X11 / Wayland)** | **Verified** | Verified on Linux (`DISPLAY=:0` X11 + `QT_QPA_PLATFORM=offscreen`). |
| **macOS / Windows** | **Targeted (Cross-Platform API)** | Pure-Python path handling (`pathlib`), atomic `os.replace()`, standard Qt6 layouts (`QDialog`, `AnkiWebView`, `QTreeWidget`), and cross-platform CSS font stacks; not locally executed on macOS/Windows. |

## Note Type Upgrade, Sync & Gamification Migration Compatibility

| Existing Generation | Upgrade Behavior |
|---|---|
| Unmodified Phase 5, 7, 8, 9, 10, 11, 12, and 13 (`0.9.0rc1`) default templates | Safely upgraded in place to Phase 14 (`0.9.0rc2`) Split Workspace Rawdah templates (`data-pss-layout="14"`) on startup/ensure. |
| User-modified / customized templates | Preserved untouched (`inspect_notetype_compatibility` returns `"user_customized"`). |
| `0.6.0` / `0.7.0` history (`Sequence` notes + `practice_events.jsonl` + `gamification_state.json`) | Automatically reconciled once into sharded suspended `PSS Internal Data` notes (`model["id"] == 0` for Rust compatibility) with SHA-256 integrity checks and zero duplicate XP. |
