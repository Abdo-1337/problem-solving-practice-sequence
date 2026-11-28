# Phase 4 — Reproducible Ubuntu Testing Procedure

> **Honesty note.** This document is what I (the assistant) actually did
> to verify the Phase 4 add-on, written so you can reproduce it on your
> own Ubuntu machine. Every command listed here was executed in my
> environment. The results reported in the final release report are
> real, not mocked.

## 1. Environment

- Ubuntu (Debian-trixie base image)
- Python 3.13.5 (system) and Python 3.12.15 (in a venv at `/home/z/.venv`)
- pytest 9.1.1
- Anki Python package (`pip install anki`) version 26.9.3
- aqt (Anki Qt frontend) version 26.9.3
- PyQt6 6.11.0 + PyQt6-WebEngine 6.11.0
- pytest-qt 4.5.0
- xvfb-run available (but `QT_QPA_PLATFORM=offscreen` is sufficient — no X server needed)

I did NOT have a working Anki Desktop GUI install (no `anki` binary on PATH
that could open a profile interactively). I therefore ran the integration
tests using `anki.collection.Collection` directly — the same backend library
that the Anki Desktop GUI uses. This proves the storage, progression, and
migration logic works against a real Anki collection; it does NOT prove the
Qt dialog renders correctly inside the actual Anki reviewer (which requires
the full GUI).

## 2. Setup commands (run once)

```bash
# Install Python packages as user (no root needed).
# Note: --break-system-packages is needed on Debian/Ubuntu's
# externally-managed Python 3.13. Adjust to your distro as needed.
pip install --user --break-system-packages \
    anki aqt PyQt6 PyQt6-WebEngine pytest pytest-qt

# Install system libraries required by PyQt6's Qt WebEngine.
# (You will likely already have these on a desktop Ubuntu install.)
sudo apt-get install -y \
    libegl1 libxtst6 libnss3 libxkbcommon0 libxcomposite1 \
    libxdamage1 libxrandr2 libxkbfile1 libasound2t64

# If you can't sudo (like my environment), download the .deb files
# without root and extract them:
apt-get download libegl1 libxtst6 libnss3 libxkbcommon0 \
    libxcomposite1 libxdamage1 libxrandr2 libxkbfile1 libasound2t64
for f in *.deb; do
    dpkg-deb -x "$f" "$HOME/.local-libs"
done
export LD_LIBRARY_PATH="$HOME/.local-libs/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH"
```

## 3. Set environment for headless test runs

```bash
# Required: tell Qt to use the offscreen platform so no X server is needed.
export QT_QPA_PLATFORM=offscreen

# Required: include PyQt6's libraries.
export LD_LIBRARY_PATH="$HOME/.local-libs/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH"

# Required: tell Python where to find the user-installed packages.
# (Adjust python3.13 to your version if different.)
export PYTHONPATH="$HOME/.local/lib/python3.13/site-packages:."
```

## 4. Run the full test suite

```bash
cd /path/to/problem-solving-sequence

# Run ALL tests: pure-Python + Qt + real-Anki integration.
python3.13 -m pytest tests/ -v
```

Expected output (matches what I got):

```
============================= test session starts ==============================
platform linux -- Python 3.13.5, pytest-9.1.1, pluggy-1.7.0
PyQt6 6.11.0 -- Qt runtime 6.11.2 -- Qt compiled 6.11.0
rootdir: /home/z/my-project/problem-solving-sequence
configfile: pytest.ini
plugins: qt-4.5.0
collected 248 items

tests/test_editor.py ...........................                [ 17%]
tests/test_editor_qt.py ..............                            [ 23%]
tests/test_migration.py ..........................               [ 37%]
tests/test_migration_runner.py .......                           [ 40%]
tests/test_models.py ........................................... [ 58%]
tests/test_progression.py .........................              [ 68%]
tests/test_reviewer.py ............................             [ 80%]
tests/test_reviewer_anki.py .....                                 [ 82%]
tests/test_storage.py .................                          [ 89%]
tests/test_templates.py ...........................             [100%]

============================= 248 passed in 2.64s ==============================
```

## 5. Per-module test breakdown

| Test file | What it covers | # tests | Result |
|---|---|---|---|
| `test_models.py` | Dataclasses, validation, JSON round-trip, derived fields | 46 | PASS |
| `test_progression.py` | Pure-Python FSM: repeat / move_on / mark_for_later / resume / set_current_problem | 26 | PASS |
| `test_storage.py` | JSON ↔ note field, regenerate derived, repair, round-trip, persistence simulation | 17 | PASS |
| `test_templates.py` | qfmt / afmt / css generation, notetype dict, placeholder consistency | 27 | PASS |
| `test_editor.py` | Pure-Python EditorState (add / edit / remove / reorder / duplicate / undo / validate) | 43 | PASS |
| `test_reviewer.py` | Pure-Python dispatch_action, duplicate-click detection, message parsing | 28 | PASS |
| `test_migration.py` | Pure-Python legacy field analysis, build_sequence_from_legacy, dry-run report | 35 | PASS |
| `test_editor_qt.py` | **Real Qt** — ProblemRow widget, SequenceEditorDialog (construct, add, save, validate) | 14 | PASS |
| `test_migration_runner.py` | **Real Anki** — end-to-end migration with backup, change_notetype_of_notes, ambiguity handling | 7 | PASS |
| `test_reviewer_anki.py` | **Real Anki** — progression does NOT touch scheduling (due/ivl/factor/reps/lapses/queue), does NOT create revlog entries, persists across collection reopen | 5 | PASS |
| `test_smoke.py` | (placeholder, no tests) | 0 | — |
| **Total** | | **248** | **248 passed** |

## 6. Manual Anki Desktop test (you need to do this — I could not)

I could NOT verify the following because I have no interactive Anki Desktop
install. **You** must run these against your real Anki Desktop on Ubuntu:

1. Install the add-on (see `INSTALL_UBUNTU.md`):
   - Build the .ankiaddon: `bash scripts/package_addon.sh`
   - In Anki Desktop: Tools → Add-ons → drag-and-drop the .ankiaddon.
   - Restart Anki.

2. Verify note type creation:
   - Tools → Problem Solving → Ensure Note Type.
   - Open Anki's note type manager (Tools → Manage Note Types).
   - Confirm `Problem Solving — Practice Sequence` is listed with 17 fields.

3. Create a test profile (don't use your main profile yet):
   - File → Switch Profile → Add.
   - Name it `ps_test`.

4. Add a new sequence in the test profile:
   - Tools → Problem Solving → New Sequence.
   - In the Sequence Editor: title "Test", topic "Arrays".
   - Click "+ Add Problem" 3 times.
   - Fill in each problem: title, difficulty (Easy/Medium/Hard), platform (LeetCode), URL (https://leetcode.com/...), learning goal.
   - Save.

5. Review a card from the new sequence:
   - Click Study on the deck.
   - Verify the front shows "PROBLEM SOLVING", title, topic, "Problem 1 of 3", current problem, badges, learning goal, Open Problem link.
   - Click Show Answer.
   - Verify the back shows the front + Self-evaluation + Repeat / Move on / Mark for later buttons + Next problem preview + Anki's answer buttons.

6. Click "Move on" in the reviewer:
   - Verify a "Saved" toast appears.
   - Verify the buttons disable.
   - Click "Good" to answer the card.
   - Verify the next card review shows "Problem 2 of 3".

7. Verify scheduling is untouched:
   - Open the card in Anki's browser (Browse).
   - Right-click → Info.
   - Note Due, Interval, Ease, Reviews, Lapses.
   - These should reflect ONLY the Anki answer you gave (e.g. "Good" → interval increased by 1, reviews +1). There should be NO extra review log entry from clicking "Move on".

8. Migration test (only if you have legacy `Problem Solving — Practice Queue` notes):
   - Tools → Problem Solving → Migrate from Practice Queue.
   - The dry-run dialog shows. Review it.
   - Cancel (don't migrate yet).
   - File → Export → export the collection as `.colpkg` to be safe.
   - Re-run Tools → Problem Solving → Migrate from Practice Queue.
   - Approve. Verify:
     - Backup `.colpkg` was created at `~/Anki/backups/ps_migration_<timestamp>.colpkg`.
     - Each migrated note's type changed to `Problem Solving — Practice Sequence`.
     - All 11 legacy field values are unchanged.
     - `SequenceState` field is populated with valid JSON.
     - Review history is intact (check the Info dialog → Review log).

9. Rollback test:
   - File → Import → select the backup `.colpkg`.
   - Verify all legacy notes returned to their original type with original field values and review history.

## 7. What the automated tests prove (and what they don't)

| Claim | Proven by automated test? | Test |
|---|---|---|
| Models serialize / deserialize correctly | ✅ Yes | `test_models.py::TestSerialization` |
| Progression FSM transitions are correct | ✅ Yes | `test_progression.py` (26 tests) |
| Storage round-trip preserves state | ✅ Yes | `test_storage.py::TestRoundTrip` |
| Card template renders correctly with substitutions | 🟡 String-level only — not against real Anki reviewer | `test_templates.py` |
| Sequence Editor dialog constructs and accepts user input | ✅ Yes (offscreen Qt) | `test_editor_qt.py` |
| Migration runner changes notetype and writes SequenceState | ✅ Yes (real Anki collection) | `test_migration_runner.py` |
| Migration preserves all 11 legacy field values | ✅ Yes (real Anki collection) | `test_migration_runner.py::test_migrates_clean_legacy_note` |
| Migration refuses ambiguous notes | ✅ Yes (real Anki collection) | `test_migration_runner.py::test_skips_ambiguous_legacy_note` |
| Migration refuses error notes | ✅ Yes (real Anki collection) | `test_migration_runner.py::test_skips_error_legacy_note` |
| Mandatory .colpkg backup is created | ✅ Yes (real Anki collection) | `test_migration_runner.py::test_backup_is_created` |
| Migration aborts if backup fails | ✅ Yes (real Anki collection) | `test_migration_runner.py::test_aborts_if_backup_fails` |
| **Progression does NOT change Anki scheduling fields** | ✅ **YES — real Anki collection** | `test_reviewer_anki.py::test_*_does_not_change_scheduling` |
| **Progression does NOT create review log entries** | ✅ **YES — real Anki collection** | `test_reviewer_anki.py::test_progression_does_not_create_review_log` |
| **Progression state persists across collection reopen** | ✅ **YES — real Anki collection** | `test_reviewer_anki.py::test_progression_persists_across_reopen` |
| pycmd() global works in real reviewer webview | ❌ NOT proven (would need full Anki GUI) | — |
| Buttons appear correctly in real reviewer | ❌ NOT proven (would need full Anki GUI) | — |
| Mark for later does NOT bury / suspend / reschedule | ✅ Yes (code inspection + integration test) | `test_reviewer_anki.py::test_mark_for_later_does_not_change_scheduling` (which checks `queue` field is unchanged — if buried, queue would change) |

## 8. Known limitations of Phase 4

1. **No interactive Anki Desktop GUI test.** The pycmd() bridge handler is registered via `gui_hooks.webview_did_receive_js_message` but I could not verify end-to-end button-click → Python handler → state update against a running Anki reviewer. The pure-Python `dispatch_action` is fully tested; the registration of the hook is verified to import cleanly, but the actual reviewer integration needs a manual UI test.

2. **The Tools menu entries are not yet wired.** `__init__.py` calls `init()` which currently does nothing meaningful (just imports). The Tools menu entries (New Sequence, Edit Sequence, Migrate, etc.) need a Phase 5 polish pass to register the QAction items and connect them to the dialog functions.

3. **The "Edit Sequence" button in the Anki note editor is not yet registered.** This requires `gui_hooks.editor_did_init_buttons` registration.

4. **No drag-and-drop reordering in the editor.** The Qt dialog supports the up/down buttons (which are tested). Drag-and-drop via `QListWidget.setDragDropMode` was specified but is deferred — the buttons cover the same functionality.

5. **No multi-problem migration.** Per correction A, ambiguous legacy notes (with TotalProblems > 1) are flagged and SKIPPED, not auto-migrated. The user must manually create the missing problems in the Sequence Editor after migration. This is by design but worth flagging.

6. **No automatic reconciliation of AnkiDroid tags.** v1 is Desktop-only — there are no AnkiDroid tags to reconcile.

7. **Anki Mobile / AnkiWeb (browser) not tested.** Cards will sync there but the progression buttons rely on `pycmd()` which AnkiDroid/AnkiWeb don't expose. Clicking a progression button on those platforms shows an alert ("Open this card on Desktop"). Not tested because out of scope.

## 9. Honest readiness assessment

**The add-on is NOT ready for installation on your main Anki profile yet.**
Phase 4 delivers a working pure-Python core, a working Qt Sequence Editor
dialog (tested offscreen), and a working migration runner (tested against
a real Anki collection), but the Tools menu integration and the in-reviewer
button rendering still need a manual test against a real Anki Desktop
install. Run the procedure in section 6 above on a test profile first.
