# Installation Guide — Problem Solving — Practice Sequence

## Requirements

- **Anki Desktop `24.06` or newer** (`min_point_version: 240600`, Qt6)
- Verified live on **Anki Desktop `26.05` (Linux, Qt6)**; targeted via documented Anki Desktop APIs on **Windows** and **macOS**
- Companion mobile/browser review supported safely on **AnkiDroid**, **AnkiMobile (iOS/iPadOS)**, and **AnkiWeb** (Desktop required for creating/editing sequences and updating `SequenceState`)

---

## Method 1: Install from `.ankiaddon` Release Package (Recommended)

1. Download [`dist/problem_solving_sequence.ankiaddon`](../dist/problem_solving_sequence.ankiaddon) (or from the GitHub Releases page).
2. Open **Anki Desktop**.
3. Navigate to **Tools → Add-ons → Install from file…** and select `problem_solving_sequence.ankiaddon`.
4. Restart Anki Desktop.
5. Open **Tools → Problem Solving → My Sequences** or **New Sequence** to begin.

---

## Method 2: Install from Source (Developers)

1. Clone the repository:
   ```bash
   git clone git@github.com:Abdo-1337/problem-solving-practice-sequence.git
   cd problem-solving-practice-sequence
   ```
2. Build and verify the `.ankiaddon` package cleanly:
   ```bash
   bash scripts/package_addon.sh
   python3 scripts/verify_ankiaddon.py dist/problem_solving_sequence.ankiaddon
   ```
3. Install `dist/problem_solving_sequence.ankiaddon` via **Tools → Add-ons → Install from file…** and restart Anki Desktop.

---

## Upgrading from Previous Versions (`0.6.0` – `0.9.0rc3`)

- Unmodified legacy templates (`Phase 5`–`Phase 15`) upgrade safely in place on startup while user-customized templates remain untouched (`notetype.py`).
- Historical `0.6.0` / `0.7.0` records automatically migrate into sharded `PSS Internal Data` sync notes (`sync_store.py`) without duplicating XP or touching Anki SRS card scheduling (`due`, `ivl`, `factor`, `reps`).
