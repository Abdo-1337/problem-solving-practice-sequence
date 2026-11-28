# Phase 5 — Manual Test Checklist for Interactive Anki Desktop

> **Honest note from the assistant.** I do NOT have an interactive Anki
> Desktop GUI in my environment. I have `anki.collection.Collection`
> (the backend library used by Anki Desktop) and PyQt6 with offscreen
> Qt rendering. I verified everything I could programmatically (281
> tests pass — see `docs/PHASE5_RELEASE_REPORT.md`).
>
> The one remaining gap is the **end-to-end pycmd bridge flow**: a real
> user clicking a real button in the real Anki reviewer, which fires
> `pycmd("pss:move_on")` from card JavaScript, which is intercepted by
> `gui_hooks.webview_did_receive_js_message`, which calls our handler,
> which calls `dispatch_action`, which calls `update_note`. This requires
> an interactive Anki Desktop session. You must run the checklist below
> against a real install on your Ubuntu machine.

## Setup

1. **Use a TEST profile, not your main profile.**
   - Anki Desktop → File → Switch Profile → Add.
   - Name: `ps_test`.

2. **Install the add-on:**
   - Build: `bash scripts/package_addon.sh` → `dist/problem_solving_sequence.ankiaddon`
   - Or use the prebuilt `problem_solving_sequence-phase5.ankiaddon` from the download.
   - Anki → Tools → Add-ons → drag-and-drop the `.ankiaddon` → Restart Anki.
   - Open the `ps_test` profile.

## Checklist

Tick each box. Report any ❌ as a bug.

### A. Add-on loaded

- [ ] Anki starts without errors after installing the add-on.
- [ ] `Tools` menu shows a `Problem Solving` submenu.
- [ ] The submenu contains: New Sequence, Edit Sequence…, Migrate from Practice Queue…, Repair Sequence…, Undo Last Editor Action, About.
- [ ] `Tools → Problem Solving → About` shows version `0.5.0rc1` and a description.

### B. Note type creation

- [ ] `Tools → Manage Note Types` lists `Problem Solving — Practice Sequence`.
- [ ] Clicking Fields shows 17 fields: SequenceState, then 11 legacy names (CurrentProblem, Topic, Difficulty, Platform, ProblemURL, LearningGoal, PracticeDecision, ObsidianURL, NextProblem, ProblemNumber, TotalProblems), then 5 new derived (SequenceTitle, CurrentHints, CurrentNotes, CurrentExpectedComplexity, CurrentProblemTopic).
- [ ] Clicking Cards shows the qfmt (front) and afmt (back) templates with the polished white + sky-blue styling.

### C. New sequence creation

- [ ] `Tools → Problem Solving → New Sequence` opens the Sequence Editor dialog.
- [ ] The dialog shows a blank title, blank topic, one blank problem row, "Total: 1 problem (max 200)" label, + Add Problem button enabled, Save and Cancel buttons.
- [ ] Set title: "Array Rotation", topic: "Arrays".
- [ ] In the first problem row, fill in: Title "Rotate Array", Difficulty "Easy", Platform "LeetCode", URL "https://leetcode.com/problems/rotate-array/", learning goal "Understand reversal algorithm".
- [ ] Click "+ Add Problem" 3 times. The "Total" label updates to "4 problems". Each new row gets a fresh stable ID (visible in the monospace label at the bottom-right of each row).
- [ ] Fill in the other 3 problems with distinct titles.
- [ ] Click "Save". A small toast "Sequence saved" appears. Dialog closes.

### D. Card rendering

- [ ] In Anki's deck list, find your `ps_test` profile's default deck. It should now have 1 card (one card per note in our note type).
- [ ] Click Study. The card front renders:
  - "PROBLEM SOLVING" eyebrow
  - Sequence title: "Array Rotation"
  - Topic: "Arrays"
  - "Problem 1 of 4"
  - Current problem title (large)
  - Difficulty badge: "Easy"
  - Platform badge: "LeetCode"
  - Learning goal text
  - "Open problem ↗" link (clickable, opens the URL in your browser)
  - Instruction: "Attempt the problem independently before flipping the card."
- [ ] Press Space (or click "Show Answer"). The back renders:
  - All the front-side content (via {{FrontSide}})
  - "Self-evaluation" section with 4 questions (static text, not interactive)
  - "Progression (does not grade)" section with three buttons: Repeat, Move on, Mark for later
  - "Next problem" section showing the title of problem 2
  - Anki's native answer buttons (Again / Hard / Good / Easy)

### E. Progression — Move on

- [ ] Click "Move on" in the reviewer.
- [ ] A "Saved. Answer the card to continue." toast appears at the bottom.
- [ ] The progression buttons disable (greyed out).
- [ ] Click "Good" (Anki's answer button). The next card appears.
- [ ] When the same card comes up again (which may be tomorrow or later depending on scheduling), it shows "Problem 2 of 4".

### F. Progression — Repeat

- [ ] Click "Repeat".
- [ ] Toast appears. Buttons disable.
- [ ] Click "Good". The next card appears.
- [ ] When the same card comes up again, it still shows "Problem 1 of 4" (Repeat does not advance).

### G. Progression — Mark for later

- [ ] Click "Mark for later".
- [ ] Toast appears. Buttons disable.
- [ ] Click "Good". The card is answered normally.
- [ ] When the same card comes up again, it still shows "Problem 1 of 4" (Mark for later is metadata-only; does not postpone).
- [ ] Open the Sequence Editor on this note (Tools → Problem Solving → Edit Sequence). The current problem should have a "deferred" indicator. (Note: the indicator UI may not be implemented yet in v1 — verify the SequenceState JSON contains the problem ID in `deferred_problem_ids`.)

### H. Scheduling independence (CRITICAL)

Before doing any progression action:

- [ ] Open the card in Anki's browser (Browse).
- [ ] Right-click → Info (or press `I`).
- [ ] Note: Due, Interval, Ease, Reviews, Lapses.
- [ ] Close Info.

Now in the reviewer:
- [ ] Click "Move on" (do NOT click an answer button yet).
- [ ] Re-open Info. The Due, Interval, Ease, Reviews, Lapses values should be **unchanged** from before the click. (If any changed, that's a bug.)
- [ ] Check the Review Log (the lower half of the Info dialog). No new entry should have been added by clicking "Move on". (A new entry will be added when you click "Good" later.)
- [ ] Click "Good". Now Due/Interval/Reviews update normally (Anki's standard scheduling), and a new Review Log entry appears.

### I. Rapid duplicate clicks

- [ ] In the reviewer, click "Move on" twice as fast as you can (under 500ms).
- [ ] The second click should be suppressed (no second "Saved" toast, no double state advance).
- [ ] Verify by checking the SequenceState JSON: only one history entry should be added.

### J. Card flip during action

- [ ] In the reviewer, click "Move on" and immediately press Space (to flip if front, or to answer if back).
- [ ] No crash. The state should be consistent (valid JSON in SequenceState).

### K. Malformed messages

This requires the reviewer debug console. To open it: in the reviewer, press `Shift + ;` (or whatever you've bound to "View Debug Log").

- [ ] In the Anki debug console, evaluate: `pycmd("pss:blah")`. No crash. The handler swallows the message.
- [ ] Evaluate: `pycmd("other:message")`. No crash. The handler ignores it (returns False, lets other handlers see it).
- [ ] Evaluate: `pycmd("pss:move_on")`. The state advances (same as clicking the button).

### L. Persistence after restart

- [ ] Create a sequence with 5 problems. Apply Move on twice (now at problem 3).
- [ ] Quit Anki completely.
- [ ] Re-open Anki, open the `ps_test` profile.
- [ ] Open the sequence in the editor. The current problem is still problem 3. The completed list contains problems 1 and 2.

### M. Edit Sequence from note editor

- [ ] In Anki, click "Add" to open the note editor.
- [ ] Change the note type to "Problem Solving — Practice Sequence".
- [ ] The "Edit Sequence" button should appear in the editor's button row.
- [ ] Click it. The Sequence Editor opens.
- [ ] Make a change (e.g. add a problem). Save. The editor's note fields should update.

### N. Migration (only if you have legacy notes)

If you have legacy `Problem Solving — Practice Queue` notes:

- [ ] `Tools → Problem Solving → Migrate from Practice Queue`.
- [ ] The dry-run report dialog appears. Verify it lists every legacy note with its original field values.
- [ ] Click "Cancel". No migration happens.
- [ ] Re-run. Click "Proceed with backup + migrate N clean note(s)".
- [ ] A `.colpkg` backup is created at `~/Anki/backups/ps_migration_<timestamp>.colpkg`. Verify it exists.
- [ ] Migration completes with a summary: "Migrated: N, Skipped (ambiguous): M, Skipped (error): K, Errors: 0".
- [ ] Open each migrated note in the browser. Verify:
  - Note type is now `Problem Solving — Practice Sequence`.
  - All 11 legacy field values are unchanged (CurrentProblem, Topic, Difficulty, etc.).
  - SequenceState field contains valid JSON.
  - Review history is intact (Info dialog → Review Log shows all old reviews).
  - Scheduling is intact (Due, Interval, Ease unchanged).

### O. Migration rollback

- [ ] After migration, File → Import → select the `.colpkg` backup.
- [ ] All legacy notes return to their original type with original field values and review history.
- [ ] The new `Problem Solving — Practice Sequence` note type may still exist (that's fine — it doesn't have any notes after rollback).

### P. Repair Sequence

- [ ] Manually corrupt a SequenceState field (use Anki's browser to edit the field, set it to "garbage").
- [ ] `Tools → Problem Solving → Repair Sequence`. Pick the corrupted note.
- [ ] The repair runs. The note's SequenceState is now a valid single-problem sequence reconstructed from the derived fields.
- [ ] Verify by opening the note in the editor — the sequence has 1 problem with the title from the original CurrentProblem field.

### Q. Theme switching

- [ ] In Anki's preferences, toggle between light and dark theme.
- [ ] Review a card. Verify the card renders correctly in both themes (white + sky-blue in light, dark + brightened accent in dark).

## Reporting results

For each failed checkbox, please report:
1. The exact step that failed.
2. What you expected.
3. What you observed (including any error message or weird UI behavior).
4. The Anki version (Help → About).

Send the report back. I will fix issues and ship a v1.0 final.
