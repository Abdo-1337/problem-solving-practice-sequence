# Phase 16 Platform Capability & Compatibility Matrix

**Package Version:** `0.9.0rc4` (`min_point_version: 240600`)  
**Status Legend (Strict):**
- **Verified:** Directly executed and validated in the target environment (`Anki 26.05 Linux`).
- **Partially verified:** Card HTML/CSS/JS behavior, tap targets, `.tappable` classes, and zero-overflow responsive rules tested in real Chromium `QtWebEngine` across target viewports (`320px`, `375px`, `430px`, `768px`, `1024px`); native hardware OS app execution not available in CI.
- **Simulated:** Validated end-to-end against two isolated SQLite Anki `Collection` databases (remote cloud push/pull not run).
- **Targeted but not tested:** Built against documented public APIs without local OS/version runtime execution.
- **Unsupported:** Platform architecture cannot run Python add-on UI or write `SequenceState` JSON directly.

---

| Platform | Card Rendering & Themes | JS & Interactions | Persistence & Sync Behavior | Overall Status |
|---|---|---|---|---|
| **Anki Desktop — Linux (`26.05`, Qt6)** | Light & Dark CSS variables, split workspace, responsive breakpoints (`1160px`, `680px`) | Full Chromium `pycmd()` progression, 6 criteria, 3 outcomes, PyQt6 5-tab Platform Hub, Settings, Sequence Editor, DeckBrowser bar | Reads/writes `SequenceState` JSON, `practice_events.jsonl`, `gamification_state.json`, and `PSS Internal Data` shards (local SQLite sync verified) | **Verified** |
| **Anki Desktop — Linux (`24.06`–`25.x`, Qt6)** | Identical HTML/CSS template layer (`min_point_version: 240600`) | Standard `aqt.gui_hooks` & Qt6 APIs; falls back cleanly across hook API revisions | Identical SQLite & file persistence | **Targeted but not tested** |
| **Anki Desktop — Windows (`24.06+`)** | Cross-platform UI font stacks & SVG assets | Standard PyQt6 + `pathlib` + atomic `os.replace()` | Local paths under Anki `addons21`; AnkiWeb collection sync | **Targeted but not tested** |
| **Anki Desktop — macOS (`24.06+`)** | Cross-platform UI font stacks & SVG assets | Standard PyQt6 + `pathlib` + atomic `os.replace()` | Local paths under Anki `addons21`; AnkiWeb collection sync | **Targeted but not tested** |
| **AnkiDroid (Android Phones & Tablets)** | Verified zero-overflow Chromium layout at `320px`, `375px`, `430px`, `768px`, `1024px` (Light/Dark) | Vanilla JS tabs (`Context`, `Hints`, `Notes`), `AnkiDroidJS` environment detection, `.tappable`, `44px+` touch targets, `localStorage` draft & Copy Summary; `AnkiDroidJS` lacks generic note-field write APIs so `SequenceState` updates stay Desktop-only | Syncs `Sequence` notes & suspended `PSS Internal Data` cards (`queue == -1`) via AnkiWeb without interrupting reviews | **Partially verified** (UI/JS in headless Chromium; native APK not executed) |
| **AnkiMobile (iPhone & iPad `WKWebView`)** | Verified zero-overflow responsive layout (`320px`–`1024px`, Light/Dark) | Vanilla JS tabs, `.tappable` classes for WebKit tap pass-through, `44px+` touch targets, `localStorage` reflection draft & Copy Summary; WebKit sandbox lacks `pycmd` and native field-write bridge | Syncs `Sequence` notes & suspended `PSS Internal Data` cards cleanly | **Partially verified** (WebKit target rules & Chromium responsive verified; iOS hardware not executed) |
| **AnkiWeb (Web Browser)** | Verified responsive card rendering (`320px`–`1160px`, Light/Dark) | Vanilla JS tabs (`Hints`, `Notes`), `AnkiWeb` host detection, non-blocking draft companion, Copy Study Note; sandboxes disallow `pycmd` | Collection notes hosted cleanly; Hub/Editor/Sequence JSON progression Desktop-only (**Unsupported** for Desktop UI) | **Partially verified** (`AnkiWeb` card JS verified in Chromium; Desktop Hub **Unsupported**) |

> Live multi-user remote `sync.ankiweb.net` push/pull remains **Simulated** across isolated SQLite databases.
