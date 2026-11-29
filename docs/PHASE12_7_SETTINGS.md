# Phase 12.7 — Settings Dialog, Backup Export/Import & Safe Reset (`0.8.0`)

**Modules:**
- [`problem_solving_sequence/settings.py`](../problem_solving_sequence/settings.py)
- [`problem_solving_sequence/ui/settings_dialog.py`](../problem_solving_sequence/ui/settings_dialog.py)
- [`problem_solving_sequence/menu.py`](../problem_solving_sequence/menu.py) (`on_settings`)

## 1. Separation of Machine-Local vs Synced Settings

| Category | Storage Location | Keys |
|---|---|---|
| **Local Machine Preferences** | `<addon_dir>/local_prefs.json` (excluded from sync) | `theme_preference` (`"auto" \| "light" \| "dark"`), `show_dashboard_widget`, `compact_density` |
| **Portable User Preferences** | `PSS Internal Data` (`settings_sync:<device_id>`) notes synced via AnkiWeb + offline cache `<addon_dir>/portable_settings_cache.json` | `enable_gamification_feedback`, `enable_animations`, `enable_level_up_notifications`, `enable_quest_notifications`, `daily_quest_limit` (`1–2`), `weekly_quest_limit` (`1–2`), `default_insights_window_days` (`None \| 30 \| 7`) |

## 2. Organized 4-Tab Dialog Controls

1. **General:** Configure Appearance (`Follow Anki Theme`, `Rawdah Light`, `Rawdah Dark`), Main Screen Status Widget visibility, Layout Density, and Default Insights Window.
2. **Gamification & Quests:** Toggle Reviewer XP/milestone confirmations, animation / reduced-motion preference, Level-Up highlights, Quest highlights, Daily cap (`1` or `2`), and Weekly cap (`1` or `2`). Explicitly documents that hiding feedback never halts XP, Skill Tree evidence, or Achievement recording.
3. **Sync & Data:** Displays live collection sync integrity (`Healthy: ...`), provides **Verify & Repair Sync Records**, **Export Full Backup…** (`export_all_user_data`: sequences, practice events, gamification state, portable & local settings, integrity summary), and **Import Backup…** (`import_user_data_bundle`: non-destructive merge across sequences, deduplicated events, quests, achievements & settings).
4. **Reset:** Explicit destructive confirmation (`QMessageBox.warning` defaulting to `No`) to clear XP, level rank, completed quests, and achievements via synchronized `reset_epoch_at` tombstone while leaving Anki sequence notes and SRS scheduling untouched.

**Live Evidence:** [`08_settings_dialog_general.png`](evidence/phase12/08_settings_dialog_general.png), [`09_settings_dialog_sync.png`](evidence/phase12/09_settings_dialog_sync.png)
