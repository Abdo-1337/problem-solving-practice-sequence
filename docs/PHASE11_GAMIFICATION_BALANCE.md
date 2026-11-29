# Phase 11 Gamification Design & Balance Rationale (`0.7.0`)

This document explains the reward economy, anti-farming safeguards, permanent level curve, and honest Skill Tree calibration implemented in `problem_solving_sequence/gamification/`.

---

## 1. Core Educational Principles

1. **Reward Deliberate Mastery Over Click Volume:** Simply flipping cards or clicking `Repeat` / `Mark for later` repeatedly awards **`0` completion XP**. Meaningful XP rewards come from verified `Move on` completions, honest self-evaluation reflection, overcoming earlier struggle (`Comeback`), exploring harder tiers (`Medium` / `Hard`), and completing realistic practice goals.
2. **Never Punish Breaks or Force Artificial Streaks:** Breaking a daily stretch never deducts XP, never lowers a level, never wipes personal bests, and never locks features behind "streak repair" mechanics.
3. **Never Alter Anki SRS Intervals:** XP, quests, skills, and achievements are read-only reflections layered above practice progression; spaced-repetition scheduling (`Again` / `Hard` / `Good` / `Easy`) belongs strictly to the user and Anki.
4. **Soft Guidance Over Content Locks:** Prerequisites in the Skill Tree highlight connected concepts and natural follow-up sequences without ever blocking the user from creating or studying any topic.

---

## 2. XP Reward Table ([`xp.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/gamification/xp.py#L35-L60))

| Action / Milestone | XP | Anti-Farming Cap / Rule |
|---|---|---|
| **Complete problem independently (`move_on` + `solved_independently`)** | **`+25 XP`** | Once per distinct `problem_id` |
| **Complete problem assisted / standard (`move_on` without independent)** | **`+10 XP`** | Once per distinct `problem_id`; eligible for one comeback upgrade later |
| **Independent Comeback (`comeback_independent`)** | **`+20 XP`** | Awarded at most once when a previously repeated, deferred, hinted, or struggled problem is completed independently (`+10` prior + `+20` comeback = `30 XP`, never double-paying full `+25`) |
| **Deliberate Reflection Criteria (`explain_approach`, `tested_edge_cases`, `time_complexity`, `space_complexity`, `pattern_recognition`)** | **`+5 XP` each** (max `+25 XP` per problem) | Awarded at most once per `(problem_id, criterion_id)` pair; valid on real practice events (`move_on`, `repeat`, `mark_for_later`), never on re-clicks |
| **Difficulty Tier Milestones (`Medium`, `Hard`)** | **`+15 XP` each** | Once globally when completing your first problem in `Medium` or `Hard` |
| **Daily Quests (max 2 active / day)** | **`+15 XP` to `+30 XP`** | Awarded once per local calendar day (`YYYY-MM-DD`) and quest ID |
| **Weekly Quests (max 2 active / week)** | **`+35 XP` to `+55 XP`** | Awarded once per ISO week (`YYYY-Www`) and quest ID; volume target scales as `min(5, available + week_done)` |
| **Special Topic Challenges (max 2 active)** | **`+50 XP`** | Awarded once per focus topic milestone; target scales as `min(3, available + topic_done)` |
| **Bare `repeat` or `mark_for_later` without new criteria** | **`0 XP`** | Marks problem in `difficult_problem_ids` for future Comeback bonus instead |

---

## 3. Permanent Level Progression Curve ([`levels.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/gamification/levels.py#L12-L20))

Calibrated around ~`25–50 XP` per deliberately solved and evaluated problem plus periodic quest completions:

| Level | Title | Minimum XP | Typical Learning Pace |
|---|---|---|---|
| **1** | `Beginner` | `0 XP` | Starting out |
| **2** | `Apprentice` | `100 XP` | ~2–4 evaluated problems / first quests |
| **3** | `Problem Solver` | `300 XP` | ~6–10 problems across initial sequences |
| **4** | `Pattern Explorer` | `650 XP` | Multi-topic exploration + Medium/Hard growth |
| **5** | `Strategist` | `1,200 XP` | Broad independent mastery + consistent reflection |
| **6** | `Advanced Solver` | `2,000 XP` | Sustained multi-week sequences & hard synthesis |
| **7** | `Mastermind` | `3,200 XP` | Deep cross-topic fluency (permanent ceiling tier, XP continues counting transparently) |

---

## 4. Honest Conservative Skill Evidence Calibration ([`skills.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/gamification/skills.py#L154-L225))

Evidence stages prevent overclaiming "mastery" from one or two Easy problems:

| Stage | Requirements | Max Evidence % Weights |
|---|---|---|
| `Not explored` (`0%`) | `0` completed and `0` practice sessions | — |
| `Exploring` | At least `1` session or `1` completion (fewer than 2 completions and fewer than 3 sessions) | `40%` completions (`5 × 8%`) |
| `Practising` | `completed >= 2` or `sessions >= 3` | + `30%` solo solves (`3 × 10%`) |
| `Developing` | `completed >= 3` AND (`independent >= 2` or includes `Medium`/`Hard`) | + `15%` Medium/Hard tier bonus |
| `Strong evidence` | `completed >= 5` AND `evaluated >= 4` AND solo rate `>= 70%` AND includes `Medium`/`Hard` AND `criteria_hits >= 2` | + `15%` evaluation depth criteria (`3 × 5%`) |
