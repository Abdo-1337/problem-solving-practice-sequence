# Troubleshooting

| Symptom | Cause & Resolution |
|---|---|
| **`Tools → Problem Solving` missing** | Confirm add-on is enabled in **Tools → Add-ons**, restart Anki, and inspect **Show / Repair Diagnostics & About** (`diagnostic.log`). |
| **Custom template styles differ from default Rawdah UI** | Customized templates (`user_customized` in `notetype.py`) are preserved untouched intentionally so user edits are never overwritten. |
| **Sequence skipped in `My Sequences`** | Malformed JSON inside `SequenceState`. Run **Tools → Problem Solving → Repair Sequence…** on that note. |
| **Tapping Repeat / Move on on Phone or AnkiWeb saves locally only** | By design: AnkiDroid, AnkiMobile, and AnkiWeb cannot run desktop Python `pycmd()` note updates safely across platforms. Review Hints/Notes & local reflection drafts on mobile/web normally, then open on Anki Desktop to advance `SequenceState`. |
| **Restoring backup after an earlier Progress Reset** | Ensure both machines sync (`Tools → Problem Solving → Settings → Sync & Data → Verify & Repair Sync Records`). Explicit backups (`v0.9.0rc4+`) write a monotonic `restore_epoch_at` superseding earlier reset tombstones cleanly. |
| **`PSS Internal Data` note appears during review** | Open **Settings → Sync & Data → Verify & Repair Sync Records** to re-suspend any unsuspended internal placeholder cards (`queue == -1`). |
