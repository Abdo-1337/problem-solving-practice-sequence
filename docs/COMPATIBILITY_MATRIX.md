# Compatibility Matrix (Revised — Desktop-only v1)

> Android is out of scope for v1. This matrix now reflects what v1 actually
> targets. AnkiDroid columns are kept only as "not in v1" so future readers
> understand the boundary.

| Capability                                              | Anki Desktop (Ubuntu)        | AnkiDroid / AnkiWeb mobile |
|---------------------------------------------------------|------------------------------|-----------------------------|
| Install add-on                                          | ✅ `.ankiaddon`               | ❌ Not in v1                 |
| Sequence Editor (create / edit / reorder / duplicate)  | ✅ Full                       | ❌ Not in v1                 |
| Read sequence state in card template                    | ✅ Full                       | ⚠️ Cards will render if synced, but no progression UI |
| Repeat / Move on / Review later (write)                 | ✅ `pycmd()` bridge           | ❌ Not in v1                 |
| Persist progression across Anki restarts                | ✅ In note field              | ❌ Not in v1                 |
| Sync via AnkiWeb                                         | ✅ Standard Anki sync         | ⚠️ Cards sync, but add-on does not run |
| Migration from `Problem Solving — Practice Queue`        | ✅ Desktop-only               | ❌ Not in v1                 |
| Backup / export                                         | ✅ `.colpkg` + JSON export    | ❌ Not in v1                 |
| Light + dark theme                                      | ✅ Both                       | ⚠️ Renders if synced, untested |

Legend: ✅ Works · ⚠️ Partial / untested · ❌ Not in v1
