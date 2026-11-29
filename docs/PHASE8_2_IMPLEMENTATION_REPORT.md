# Phase 8.2 — Real Anki Desktop Regression Investigation & Fix Implementation Report

**Version:** `0.5.0rc2`  
**Target Environment Tested Live:** Anki Desktop `26.05` (`/media/aghafir/Cluster/Applications/anki-linux`) on an isolated temporary profile (`/tmp/anki_pss_test`, profile `User 1`).  
**User Safety:** Zero files in the user's real Anki profile (`~/.local/share/Anki2`) or installed add-ons were modified; a pre-Phase-8.2 snapshot of `/tmp/anki_pss_test` was preserved at `/tmp/anki_pss_test_pre82_backup`.

---

## 1. Root Cause Analysis in Live Anki `26.05`

### Failure A: `Tools → Problem Solving` menu disappeared after Phase 8.1

In real Anki `26.05`, `aqt.gui_hooks.*Hook` objects (such as `gui_hooks._ProfileDidOpenHook`, `gui_hooks.editor_did_init_buttons`, `gui_hooks.card_will_show`, `gui_hooks.webview_did_receive_js_message`, etc.) expose an internal `_hooks: list` and `append()` / `remove()` / `count()` methods, **but do not implement `__iter__` or `__contains__`**.

Phase 8.1 introduced membership guards such as:
```python
if _on_profile_did_open not in gui_hooks.profile_did_open:
    gui_hooks.profile_did_open.append(_on_profile_did_open)
```
Inside unit tests where `gui_hooks` was mocked using Python `list`s, `not in` succeeded. Inside real Anki Desktop `26.05`, evaluating `callback not in hook` raised:
```text
TypeError: argument of type '_ProfileDidOpenHook' is not iterable
```
Because `__init__.py` caught exceptions around `profile_did_open` hook registration, startup hook setup never attached `_run_startup_setup(mw)` cleanly on profile open, so `register_tools_menu(mw)` was never called and the `Tools → Problem Solving` menu disappeared completely.

### Failure B: Reviewer `Move on` & `Repeat` did not work and buttons stayed disabled

1. **Primary cause (same Hook `TypeError`):** [`register_hooks()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L1010-L1049) also used `callback not in gui_hooks.*` and `callback not in anki.hooks.*`. Raising `TypeError` aborted hook registration before `webview_did_receive_js_message` (`on_js_message`), `card_will_show`, `editor_did_unfocus_field`, `add_cards_will_add_note`, `note_will_flush`, and `note_will_be_added` were registered. Clicking `Repeat`, `Move on`, or `Mark for later` executed card JS (disabling `.pss-btn` controls while awaiting Python's response), while `pycmd("pss:...")` was silently dropped because no PSS JS handler was registered.
2. **Legacy template / reload / dedup hardening (Phase 8.1 + 8.2 combined):**
   - [`resolve_reviewer_target()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L649-L686) now falls back to `mw.reviewer` whenever `context` lacks `.card`.
   - [`is_duplicate_click()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L112-L140) enforces `-window_ms <= (now_ms - last_ms) < window_ms`.
   - [`execute_reviewer_progression()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L818-L988) reloads the card cache (`card.load()` and `card.note(reload=True)` when supported), triggers `_showQuestion()` / `_redraw_current_card()` / `render_card()` as appropriate, and guarantees `.pss-btn` re-enablement on all non-advancing paths.
   - [`upgrade_notetype_safely()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/notetype.py#L149-L221) upgrades unmodified pre-Phase-8 templates automatically (verified live on `/tmp/anki_pss_test`, upgrading from `legacy_default` to `up_to_date` while preserving note/sequence/problem IDs).

---

## 2. Changes Implemented

1. **Idempotent Anki Hook Registration Helper ([`_append_hook_once`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/__init__.py#L43-L64), [`_append_hook_once`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L991-L1007)):**
   - Checks `getattr(hook, "_hooks", None)` first so real Anki Hook objects check membership against their internal `list` without raising `TypeError`.
   - Falls back to `isinstance(hook, list)` for list mocks, or `hook.remove(callback)` + `hook.append(callback)` for any custom hook stub.
   - Applied across [`init()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/__init__.py#L67-L106) (`profile_did_open`, `editor_did_init_buttons`) and [`register_hooks()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L1010-L1049) (`card_will_show`, `webview_did_receive_js_message`, `editor_did_unfocus_field`, `add_cards_will_add_note`, `note_will_flush`, `note_will_be_added`).
2. **Release Version Metadata ([`manifest.json`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/manifest.json), [`__init__.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/__init__.py)):**
   - Bumped version from `0.5.0rc1` to `0.5.0rc2` (`Phase 8.2 release candidate (Desktop-only)`).
3. **Diagnostic & Test Coverage ([`diagnostics.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/diagnostics.py), [`tests/test_reviewer.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_reviewer.py), [`tests/test_menu.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_menu.py), [`tests/test_templates.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_templates.py), [`tests/test_analytics.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_analytics.py)):**
   - Added regression tests covering non-iterable Anki-like Hook objects (`_hooks` list, `__iter__`/`__contains__` absent) to ensure hook registration never silently fails again.
   - Bounded runtime diagnostics (`<addon_dir>/diagnostic.log`, `128 KiB` cap) confirmed `0` `[ERROR]` entries during live Anki execution.

---

## 3. Live Anki `26.05` Verification & Evidence Summary

Installed `dist/problem_solving_sequence.ankiaddon` (`0.5.0rc2`, `94452` bytes, SHA-256 `bc8e7d8a3404eb578adb5d644925874a3e0171ddcfd8156f95cdce2d10a7ea2b`) into `/tmp/anki_pss_test/addons21/problem_solving_sequence/` and executed live Anki Desktop verification (`full` + `restart_check` across cold restart):

- **Menu restored:** `Tools → Problem Solving` appeared with all 8 items (`01_tools_menu_full.png`, `01_tools_menu_restart_check.png`).
- **Existing profile preserved & upgraded:** Legacy note type auto-upgraded (`compat=up_to_date`); existing note `1795867940071` (`Array Practice — Beginner to Intermediate`), sequence ID `07fc9814-...`, and problem IDs (`db4c7629-...`, `e189689c-...`) remained intact.
- **Reviewer `Repeat`:** Real DOM click (`Struggled` + `.pss-repeat` -> `pycmd`) saved history, kept Problem 1 active, displayed feedback toast, and immediately re-enabled all 3 `.pss-btn` buttons (`[False, False, False]`) (`03_after_repeat_reenabled.png`).
- **Reviewer `Move on`:** Real DOM click (`Solved solo` + `.pss-move-on` -> `pycmd`) immediately persisted completion of Problem 1 and transitioned Reviewer to the Question side of **Problem 2 of 2: Second Largest Element** (`04_after_move_on_p2_shown.png`). Clicking `Move on` on Problem 2 marked the sequence `completed` (`Sequence complete.`).
- **Expand, `Mark for later`, `Resume`, & `New Sequence`:** Expanded completed sequence to 3 problems (`lifecycle=expanded`), deferred via live DOM `.pss-mark-for-later` click (buttons re-enabled `[False, False, False]`), resumed via `EditorState.resume_problem()`, and saved a new sequence (`Live Test Stack Seq`) through `SequenceEditorDialog` (`_on_save()`).
- **Actionable Insights & Restart Persistence:** `InsightsHubDialog` displayed live recorded counts (`2` sequences, `2 / 5` problems completed, `Your Next Step`, `Areas Needing Attention`, `Topic & Pattern Progress`, `36` events in `practice_events.jsonl`) both immediately (`05_insights_dashboard_live.png`) and after full Anki shutdown and restart (`06_insights_after_restart.png`), with `0` `[ERROR]` lines in `diagnostic.log`.

Full test breakdown and explicit separation of live vs. Anki-Qt automated vs. mock-based tests are documented in [`docs/PHASE8_2_VERIFICATION_REPORT.md`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/PHASE8_2_VERIFICATION_REPORT.md).
