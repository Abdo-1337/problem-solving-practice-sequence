# Known Limitations and Troubleshooting (Revised — Desktop-only v1)

## Hard limitations

1. **v1 is Anki Desktop on Ubuntu only.** AnkiDroid, AnkiMobile, AnkiWeb (in
   a browser) are not supported. If you sync to AnkiDroid, cards will render
   (the note type and templates sync normally), but the progression buttons
   will not advance the sequence on Android. The Desktop add-on remains the
   single source of truth.
2. **Anki note fields have a practical 1 MB size limit.** A sequence with
   200 richly-described problems fits comfortably. `max_problems_per_sequence`
   is a documented safeguard (default 200), not a hardcoded sequence size.
3. **Anki's undo stack gets one entry per progression action.** Each
   `Repeat` / `Move on` / `Review later` click creates one undoable
   `Update Note` entry. If you spam the buttons, your undo history fills
   with progression entries. `Edit → Undo` (or `Ctrl+Z`) reverses the last
   progression action.

## Soft limitations

4. **Progression buttons do not refresh the card mid-review.** After you
   click `Move on`, the displayed problem does not change in-place. You must
   answer the card (`Good` / `Easy` / etc.) and the next time the card comes
   up, it shows the new current problem. This is by design — it keeps
   Anki's review semantics intact.
5. **`Review later` does not bury or reschedule.** It records the deferral
   in the sequence state and does nothing else. If you want the card to
   disappear for a day, use Anki's normal `Bury card` action — that is a
   separate decision the user makes consciously.
6. **Editing a sequence while reviewing it** is allowed but unusual. If
   you open the Sequence Editor from the Tools menu while a card of that
   sequence is in the reviewer, the reviewer's view is stale until you
   answer or refresh. The add-on will show a small warning.

## Troubleshooting

| Symptom                                                | Likely cause                                       | Fix |
|--------------------------------------------------------|----------------------------------------------------|-----|
| Progression buttons do nothing                          | Bridge handler not registered                      | Restart Anki; verify the add-on loaded in Tools → Add-ons |
| `SequenceState` field shows `{"error": "malformed"}`   | JSON schema mismatch, usually after a downgrade     | Tools → Problem Solving → Repair Sequence |
| Sequence Editor does not open                          | Note type missing or renamed                       | Tools → Problem Solving → Ensure Note Type |
| Migration fails on a legacy note                       | A legacy field is empty where required              | Migration report lists the offending note + field |
| Two sequences have the same title                      | Allowed by design — title is not a unique key       | Use the stable Sequence ID shown in the editor footer |
| `Edit → Undo` reverts too much                         | Undo granularity is one note update per action      | Use the Sequence Editor's own Undo button instead, which only undoes the last editor change |

## What to do when Anki updates break the add-on

- The add-on pins `min_point_version` in `manifest.json`. Anki will refuse
  to load it on incompatible versions.
- The verified Desktop APIs in v1 are:
  - `gui_hooks.card_will_show(text, card, kind) -> str`
  - `gui_hooks.webview_did_receive_js_message(handled, message, context) -> (bool, Any)`
  - `gui_hooks.profile_did_open()`
  - `gui_hooks.collection_did_load(col)`
  - `gui_hooks.reviewer_did_show_question(card)`
  - `gui_hooks.reviewer_did_show_answer(card)`
  - `note_will_flush(note)` (filter)
  - `mw.col.update_note(note)` — creates one undo entry per call
  - `mw.col.sched.bury_notes([ids])` — bury until next day (not used by
    progression, but documented for users who want to combine with `Review
    later`)
- All have been stable since Anki 2.1.50 / 23.x. Phase 3 pins
  `anki>=2.1.50, <25.0` to be safe.
