# Phase 16 Mobile & Cross-Device Experience Report

**Evidence Directory:** [`docs/evidence/phase16/`](evidence/phase16) (`responsive_audit.json` + `6` captured PNGs)  
**Test Module:** [`tests/test_phase16_cross_device.py`](../tests/test_phase16_cross_device.py)

---

## 1. Platform Technical Findings (Why Pure Add-on Code Cannot Run on Mobile)

- **Anki Desktop:** Runs full CPython + PyQt6 + `pycmd()` WebView bridge allowing safe immediate rewrites of `SequenceState` JSON + derived fields and sharded `PSS Internal Data` SQLite writes.
- **AnkiDroid (Android):** Exposes `AnkiDroidJS` for card metadata, tags, flags, and SRS review actions, **but does not provide a cross-platform field-write bridge** to safely mutate arbitrary JSON inside `SequenceState` + 16 derived fields without risking sync conflicts or scheduler side effects.
- **AnkiMobile (iOS `WKWebView`):** Runs standard ES/DOM JavaScript inside WebKit; requires explicit `.tappable` class semantics so taps pass cleanly to custom labels/buttons, with no Python backend or note-field write API.
- **AnkiWeb (Browser):** Executes sandboxed HTML/CSS/JS inside the browser reviewer with no add-on backend API.

---

## 2. Mobile & Cross-Device Enhancements Shipped (`data-pss-crossdev="16"`)

1. **Eliminated Blocking `alert()` Modal:** Replaced `alert(...)` when `typeof pycmd !== 'function'` with a non-blocking inline **`#pss-mobile-companion`** banner detecting `AnkiDroid`, `AnkiMobile`, `AnkiWeb`, or generic Mobile/Web Reviewer honestly.
2. **Local Reflection Scratchpad & One-Tap Copy:** Checked reflection criteria and attempt outcomes save in `localStorage` per card (`try/catch` guarded for strict privacy contexts), accompanied by a **`Copy Study Summary`** button (`navigator.clipboard.writeText`).
3. **Zero-Overflow Responsive CSS & `.tappable` Touch Targets:**
   - Added `.tappable` (`touch-action: manipulation`, `-webkit-tap-highlight-color: transparent`) across all checkboxes, outcome segments, progression buttons, reference tabs, and problem links.
   - Added `overflow-wrap: anywhere; word-break: break-word;` across headings, goals, code/complexity blocks, and URIs.
   - Added `@media (max-width: 600px)` and `@media (max-width: 480px)` rules stacking `.pss-eval-buttons` vertically and enforcing **`>= 44px`** minimum interactive target heights on mobile viewports.
4. **JavaScript Regression Bug Caught & Fixed During Real Chromium Test:**
   - Real `QtWebEngine` DOM audit initially caught an unescaped literal newline inside `lines.join('\n')` (`templates.py`) breaking template JS. Fixed to `lines.join('\\n')` and added automated `node --check` parsing inside `tests/test_phase16_cross_device.py`.

---

## 3. Headless Chromium Responsive Verification Results

| Screenshot | Viewport | Theme | Overflow (`scrollWidth - innerWidth`) | Min Interactive Height | Companion Active? |
|---|---|---|---|---:|---|
| [`mobile_320_phone_light.png`](evidence/phase16/mobile_320_phone_light.png) | `320×760` | Light | **`0 px`** | `44 px` | `True` |
| [`mobile_375_phone_dark.png`](evidence/phase16/mobile_375_phone_dark.png) | `375×840` | Dark | **`0 px`** | `44 px` | `True` |
| [`mobile_430_longtext_light.png`](evidence/phase16/mobile_430_longtext_light.png) | `430×880` | Light | **`0 px`** | `44 px` | `True` |
| [`tablet_768_portrait_light.png`](evidence/phase16/tablet_768_portrait_light.png) | `768×960` | Light | **`0 px`** | `36 px` | `True` |
| [`tablet_1024_landscape_dark.png`](evidence/phase16/tablet_1024_landscape_dark.png) | `1024×760` | Dark | **`0 px`** | `22 px` | `True` |
| [`desktop_1160_reviewer_light.png`](evidence/phase16/desktop_1160_reviewer_light.png) | `1160×820` | Light | **`0 px`** | `22 px` | `True` (sim) |

*(Note: Verified in headless Chromium `QtWebEngine` with long unbroken identifier + long URL stress; physical iOS AnkiMobile and Android AnkiDroid devices were not attached to this workstation.)*
