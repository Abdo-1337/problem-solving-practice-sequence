# Deliverable 5 — Reviewer Interaction Design (incl. `Mark for later`)

> 🟡 PROPOSED for the interaction flow and HTML/CSS/JS structure.
> 🔴 NEEDS-INTEGRATION-TEST for: button click → pycmd → Python handler →
> state update → note save → user-visible refresh. The integration test
> is in `tests/test_reviewer.py` and the manual reviewer checklist in
> `TEST_PLAN.md`.
> 🔴 NEEDS-INTEGRATION-TEST specifically for the claim that progression
> actions **never** answer the card or change its scheduling. The test
> `test_progression_does_not_touch_scheduling` reads the card's
> scheduling fields before/after and asserts they are unchanged.

## 1. Overview

The reviewer integration has three responsibilities:

1. **Inject the progression UI into the card's back side** via
   `gui_hooks.card_will_show`.
2. **Receive button clicks** from card JS via the `pycmd` bridge and the
   `gui_hooks.webview_did_receive_js_message` hook.
3. **Update the visible state** after a click without answering or
   rescheduling the card.

The progression UI lives on the **back** of the card only (after the user
has flipped). It is separate from Anki's answer buttons
(Again/Hard/Good/Easy). Clicking a progression button does NOT answer
the card. The user must still click an answer button to dismiss the
review.

---

## 2. The honest answer about "Review later" (correction B)

> **Investigation result.** In Anki's reviewer model, every card shown
> must be answered (Again/Hard/Good/Easy), or buried/suspended, to leave
> the review queue. There is no supported "skip without answering" mode
> that does not also affect scheduling.

Anki's reviewer maintains a session queue of card IDs. When the user
answers a card, Anki removes it from the queue and shows the next one.
There is no public API to "skip to the next card without answering." The
internal `mw.reviewer.nextCard()` method exists but calling it directly
leaves the current card in a half-answered state, which Anki may
misinterpret on the next sync.

The only built-in mechanisms for "make this card go away without
answering it normally" are:

- **Bury** (`mw.col.sched.bury_cards`) — hides the card until the next
  Anki day. Affects scheduling.
- **Suspend** (`mw.col.sched.suspend_cards`) — hides indefinitely.
  Affects scheduling.
- **Set due date in the past/future** (`mw.col.sched.set_due_date`) —
  reschedules. Affects scheduling.
- **Filtered deck** — temporary deck that can pull cards on demand.
  Affects scheduling.

**None of these are appropriate for v1's progression state** because
they all touch Anki's scheduling, which the user explicitly forbade.

### v1 decision

Rename the action from `Review later` to **`Mark for later`**. The
behavior is honestly documented:

> "Mark for later" records that you want to revisit this problem. It
> does NOT postpone the card, does NOT bury it, does NOT reschedule it.
> The card stays in Anki's review queue; you must still answer it with
> Again/Hard/Good/Easy. The mark is stored in the sequence state so
> you can see which problems you flagged, in the Sequence Editor's
> "Deferred" list.

If the user genuinely wants the card to disappear for a day, they can
combine `Mark for later` with Anki's native `Bury card` shortcut (`=`).
That's their explicit choice and does not affect our progression state.

### What "Mark for later" does, concretely

1. JS: `pycmd("pss:mark_for_later")`.
2. Python: loads Sequence from note, calls `progression.mark_for_later(seq)`.
3. Python: saves Sequence back to note via `update_note`.
4. JS: shows a toast "Marked. Answer the card to continue."
5. The progression buttons disable themselves (to prevent
   duplicate-click).
6. The Anki answer buttons remain enabled. The user clicks one to
   answer the card.
7. Next review: same problem is shown (because `current_problem_id`
   hasn't changed). The `Mark for later` flag is recorded but does not
   change the visible card.

### Why this is honest

We do not promise postponement. We promise: "I'll remember you marked
this." That's it. The user gets a visible record (the deferred list in
the Sequence Editor) of which problems they wanted to revisit, and they
can resume them via the editor's "Resume" button.

A future v2 could investigate filtered decks as a workaround for genuine
in-session deferral. That is out of scope for v1.

---

## 3. Reviewer card structure

### 3.1 Front (question side)

The card front shows the problem to attempt. It does NOT show
progression buttons (the user hasn't tried the problem yet).

```
┌───────────────────────────────────────────────────────────────┐
│  PROBLEM SOLVING                                              │
│                                                               │
│  Array Rotation — Fundamentals   ·   Arrays / Rotation        │
│                                                               │
│  Problem 3 of 11                                              │
│                                                               │
│  Check if Array Is Sorted and Rotated                        │
│                                                               │
│  [ Easy ]    [ LeetCode ]                                     │
│                                                               │
│  Goal: Practice the count-of-drops heuristic.                │
│                                                               │
│  [ Open problem ↗ ]                                          │
│                                                               │
│  Attempt the problem independently before flipping the card. │
└───────────────────────────────────────────────────────────────┘
```

### 3.2 Back (answer side)

The back includes everything on the front (via `{{FrontSide}}`), plus:

- Self-evaluation checklist (static text, no fake interactive checkboxes).
- Progression buttons.
- Next-problem preview.
- Optional resources.

```
┌───────────────────────────────────────────────────────────────┐
│  (front content repeated via {{FrontSide}})                  │
│                                                               │
│  ── Self-evaluation ──────────────────────────────────        │
│  • Did I solve it independently?                              │
│  • Can I explain my approach in my own words?                 │
│  • Did I test edge cases?                                     │
│  • Can I explain time and space complexity?                   │
│                                                               │
│  ── Progression ──────────────────────────────────────        │
│  [ Repeat ]  [ Move on ]  [ Mark for later ]                  │
│   (disabled after click; "Saved" toast appears)               │
│                                                               │
│  ── Next problem ─────────────────────────────────────         │
│  Next: Find Minimum in Rotated Sorted Array                   │
│  (or "Sequence complete" if at the end)                       │
│                                                               │
│  ── Optional resources ──────────────────────────────         │
│  Hints: count how many times nums[i] > nums[i+1]              │
│  Notes: don't forget the wrap-around comparison               │
│  Complexity target: Time O(n), Space O(1)                     │
│  Obsidian: [vault/arrays/check-sorted-rotated]                 │
│                                                               │
│  ── Answer ──────────────────────────────────────────         │
│  (Anki's native Again / Hard / Good / Easy buttons)           │
└───────────────────────────────────────────────────────────────┘
```

The progression buttons are visually distinct from Anki's answer buttons
(sky-blue vs Anki's default gray), positioned above the answer buttons,
and labeled with a small "Progression (does not grade)" header to make
the separation obvious.

---

## 4. The pycmd bridge (correction C verification)

### 4.1 JS side

The card template's afmt ends with a `<script>` block:

```javascript
(function() {
  function pssAction(action) {
    // Disable all progression buttons immediately to prevent
    // duplicate-click.
    document.querySelectorAll('.pss-btn').forEach(b => b.disabled = true);

    // Call into Python. pycmd is a global injected by Anki's reviewer.
    if (typeof pycmd === 'function') {
      pycmd('pss:' + action);
    } else {
      // AnkiDroid / AnkiWeb — no pycmd. In v1 (Desktop-only), this
      // branch should never run; if it does, we show a clear error.
      alert('Progression actions require Anki Desktop. ' +
            'Open this card on Desktop to advance the sequence.');
      document.querySelectorAll('.pss-btn').forEach(b => b.disabled = false);
      return;
    }

    // Show a "Saved" toast. The actual state refresh (if enabled)
    // happens when Python calls back via webview.eval().
    var toast = document.createElement('div');
    toast.className = 'pss-toast';
    toast.textContent = 'Saved. Answer the card to continue.';
    document.body.appendChild(toast);
    setTimeout(function() { toast.remove(); }, 3000);
  }

  // Expose for the onclick handlers.
  window.pssAction = pssAction;
})();
```

The button HTML:

```html
<div class="pss-buttons">
  <button class="pss-btn pss-repeat"
          onclick="window.pssAction('repeat')">Repeat</button>
  <button class="pss-btn pss-move-on"
          onclick="window.pssAction('move_on')">Move on</button>
  <button class="pss-btn pss-mark-for-later"
          onclick="window.pssAction('mark_for_later')">Mark for later</button>
</div>
```

### 4.2 Python side

```python
def on_js_message(handled: tuple[bool, Any], message: str, context: Any) -> tuple[bool, Any]:
    if not message.startswith("pss:"):
        return handled   # not ours; let other handlers see it

    action = message[4:]
    valid = {"repeat", "move_on", "mark_for_later"}
    if action not in valid:
        return (True, None)   # swallow unknown pss: messages

    card = mw.reviewer.card
    if card is None:
        return (True, None)

    note = card.note()
    try:
        sequence = storage.load_sequence(note)
        if action == "repeat":
            new_seq = progression.repeat(sequence)
        elif action == "move_on":
            new_seq = progression.move_on(sequence)
        elif action == "mark_for_later":
            new_seq = progression.mark_for_later(sequence)
        storage.save_sequence(note, new_seq)
        # Re-inject the updated progression UI into the current card.
        # (Optional; controlled by config.refresh_card_after_progression.)
        if get_config().refresh_card_after_progression:
            mw.reviewer.web.eval("window.pssRefresh && window.pssRefresh();")
    except progression.CurrentProblemMissingError as e:
        # Show the "pick a replacement" dialog.
        show_pick_replacement_dialog(note, e.missing_id, e.candidate_ids)
    except Exception as e:
        # Generic error. Re-enable the buttons so the user can retry.
        showInfo(f"Progression action failed: {e}")
        mw.reviewer.web.eval(
            "document.querySelectorAll('.pss-btn').forEach(b => b.disabled = false);"
        )

    return (True, None)   # swallow the message
```

### 4.3 Duplicate-click protection (correction C)

Three layers, all in JS:

1. **Immediate disable on click.** The `pssAction` function disables all
   `.pss-btn` buttons synchronously before calling `pycmd`. The user
   cannot click a second time before Python has processed the first.
2. **Server-side dedup.** Python records `last_action_at` on the
   Sequence. If a second action arrives within 500ms with the same
   `action` value and `problem_id`, it's logged as a duplicate in the
   history (with `note="duplicate-click suppressed"`) and ignored.
3. **Re-enable on error.** If the Python handler fails, JS re-enables
   the buttons via `webview.eval(...)` so the user can retry.

The 500ms window is a documented constant in `reviewer.py` named
`DUPLICATE_CLICK_WINDOW_MS = 500`. Configurable in the add-on config.

---

## 5. Verified behavior vs. proposed behavior vs. needs-test

| Behavior                                              | Status                           |
|-------------------------------------------------------|----------------------------------|
| `pycmd()` global exists in Anki Desktop reviewer JS  | ✅ Verified (docs)               |
| `webview_did_receive_js_message` receives pycmd calls | ✅ Verified (genhooks_gui.py)   |
| `card_will_show(text, card, kind)` fires for both front and back | ✅ Verified |
| `col.update_note(note)` creates one undo entry         | ✅ Verified (forum, porting notes) |
| Progression click does NOT answer the card             | 🟡 Proposed (no Anki API call to answer in our code path; needs runtime verification) |
| Progression click does NOT change scheduling           | 🔴 Needs integration test — must read `card.due/ivl/factor/reps/lapses/queue` before/after |
| `card_will_show` injection survives card flip          | 🟡 Proposed — the hook fires once per side; needs runtime check that injected HTML on the back is preserved through user clicks |
| `webview.eval("...")` runs after `update_note` returns | 🟡 Proposed — Qt event loop ordering; needs runtime check |
| Duplicate-click protection (3 layers) works             | 🔴 Needs integration test — rapid double-click must not produce 2 history entries |
| `Mark for later` does NOT bury or reschedule           | ✅ Verified by code inspection (no `sched.*` calls in the handler); needs runtime confirmation |
| Error handling shows user-readable message             | 🟡 Proposed — needs runtime test with malformed SequenceState |

Every 🟡 and 🔴 item maps to a specific test in `TEST_PLAN.md`.

---

## 6. The "Edit Sequence" reviewer entry point

During review, the user can press a keyboard shortcut (default `Ctrl+Shift+E`)
or click a small "Edit" link in the card's bottom-right corner. This opens
the Sequence Editor on the current note (modal). After the editor closes,
the reviewer's current card is refreshed via `mw.reviewer.show()` so the
new state is reflected.

This is the in-review escape hatch for: "I need to add a hint to this
problem before I forget it" or "let me reorder the next 3 problems."

---

## 7. What we will NOT do in the reviewer

- We will NOT inject custom answer buttons. The 4 Anki buttons stay.
- We will NOT auto-answer after a progression click. The user must answer.
- We will NOT bury, suspend, or reschedule from a progression click.
- We will NOT modify the card's flags or tags from a progression click.
- We will NOT call `mw.reviewer.nextCard()` directly. Anki's normal
  answer flow handles that.
- We will NOT show fake checkboxes or interactive elements that don't
  persist. Every clickable element either calls `pycmd` (and persists
  via `update_note`) or is clearly labeled as non-persistent.
