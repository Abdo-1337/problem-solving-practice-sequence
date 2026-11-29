# Phase 14 — Manual Testing Guide & Observed Verification (`v0.9.0rc2`)

## 1. Automated Live Desktop Harness Coverage

The repository's real-Anki harness executed these checks on Anki Desktop `26.05` (`DISPLAY=:0`) using the built `0.9.0rc2` package:

1. **Empty Collection Onboarding (`/tmp/anki_pss_phase14_empty`):** Verified `My Sequences` empty banner (`Welcome to Problem Solving — Practice Sequence`, `+ Create First Sequence`) and disabled `Open Problem Workspace ->` state (`diagnostic_lines == []`).
2. **Unified Platform Shell & Navigation:** Verified single-row top strip (`PSS`, 5 exact tabs, `+ New`, `Lv N · XP`, `Settings`, `↻`), contextual `Window:` selector inside `Insights Dashboard`, and footer ticker.
3. **Sequence Directory -> Problem Workspace IDE:** Opened `Arrays & Hashing Core`, verified `Repeat` (saved banner, `Attempts (1)`, `+120 XP`, `Lv 2 -> Lv 3`), verified `Move on` advancement, verified long-title elision (`19_long_text_workspace_light.png` stays `1180x840`), and confirmed Anki SRS (`ivl`, `reps`, `lapses`) remained unchanged.
4. **Reviewer Split Card & Preview (`1160x820` & `680x820`):** Verified Front card, Back two-column split fitting cleanly above `Again / Hard / Good / Easy`, top-centered `.pss-toast` on `Repeat`, Light & Dark modes, and live `AnkiWebView` `Card Preview`.
5. **Journey Profile, Skill Tree, Achievements & Settings:** Verified non-truncated 7-tier Rank Path + Solved Donut + 84-day Heatmap, scrollbar-free Strong Evidence Checklist + Connected Pathway, SVG Achievement medallions & Stratified Filter tabs, clean SVG checkboxes/chevrons inside `Settings` and `Sequence Editor`, and Light/Dark DeckBrowser widgets.

---

## 2. Optional Human Sign-Off Checklist (Real AnkiWeb Account Only)

Because automated verification cannot authenticate personal AnkiWeb accounts:

- [ ] Install `dist/problem_solving_sequence.ankiaddon` via **Tools → Add-ons → Install from file…** on Desktop A and restart Anki.
- [ ] Practice one sequence problem in `Problem Workspace` or Reviewer and press **Sync**.
- [ ] On Desktop B signed into the same AnkiWeb account, press **Sync** and verify sequence state, `PracticeEvent` shards, XP, and achievements synchronize cleanly via `PSS Internal Data`.
