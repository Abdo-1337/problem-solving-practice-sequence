# AnkiDroid Setup Guide — NOT in v1

> **v1 is Anki Desktop on Ubuntu only. AnkiDroid is out of scope.**
>
> This file is kept as a stub so future readers know the boundary and what
> would be needed if v2 ever targets AnkiDroid.

## What works on AnkiDroid if you sync to it (unsupported, untested)

- The custom note type and its card template will sync via AnkiWeb.
- The card will render the front (problem title, difficulty badge, link)
  and the back (self-evaluation, progression buttons, next-problem preview)
  using the derived index fields.
- The progression buttons will be visible but will not advance the
  sequence — they rely on `pycmd()` which AnkiDroid's card JS does not
  expose as a Python-bridge (AnkiDroid has no Python add-on to receive
  the call).
- The `SequenceState` field will sync normally; the next time you open
  the card on Desktop, you will see whatever state Desktop last wrote.

## What does NOT work on AnkiDroid (in v1)

- Repeat / Move on / Review later do not advance the sequence from
  AnkiDroid. Use Desktop to progress.

## What a v2 AnkiDroid effort would need (not in scope)

- A tag-based or localStorage-based fallback encoding (the approach we
  removed in this revision).
- A reconciliation step on Desktop launch.
- Platform detection in the card JS to swap button handlers.
- AnkiDroid version pinning and localStorage opt-in handling.

If you want this in v2, raise it after v1 ships and is stable on Desktop.
