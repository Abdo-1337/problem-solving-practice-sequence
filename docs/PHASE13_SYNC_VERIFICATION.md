# Phase 13 — AnkiWeb Synchronization Audit & Two-Computer Verification Protocol

## 1. Honest Verification Status

| Sync Layer | Current Status | Verification Basis |
|---|---|---|
| **Local Multi-Profile SQLite `Collection` Sync Simulation** | **Verified (Automated & Passing)** | [`tests/test_sync_ankiweb_sim.py`](../tests/test_sync_ankiweb_sim.py) runs across two isolated Anki `26.05` `Collection` databases and separate add-on directories inside the `437 passed` suite. Covers `PSS Internal Data` (`queue == -1`), sharded `event_shard` rollover (`300/shard`), CRDT metadata convergence, LWW `settings_sync`, offline merge, backup restore, future `SchemaVersion` write protection, and `reset_epoch_at` tombstones. |
| **Live Production AnkiWeb Cloud Server Sync (`sync.ankiweb.net`)** | **Pending Manual Two-Computer Test** | **Not executed here** because no private AnkiWeb test credentials or second live desktop instance with cloud sync login are present in this sandbox. Live cloud transport must be confirmed using the manual checklist below. |

---

## 2. Two-Computer Manual AnkiWeb Test Protocol

> **Safety Rule:** Back up your collection (`File → Export → Anki Collection Package .colpkg`) or use a dedicated disposable test AnkiWeb profile before testing.

### Step 1 — Computer A (Initial Practice & Upload)
1. Install `dist/problem_solving_sequence.ankiaddon` (`v0.9.0rc1`) on Computer A (`Tools → Add-ons → Install from file…`) and restart Anki.
2. Open a disposable test deck/profile, create a 2-problem Sequence (`Tools → Problem Solving → New Sequence`), e.g. Problem 1 (`Easy`), Problem 2 (`Medium`).
3. Flip Card 1 in Anki Reviewer, check `"I can explain why my solution works"`, select `Solved independently`, click **→ Move on**, and record the XP + Quest + Achievement toast.
4. Open **Settings… → Sync & Data** and note the XP & event count (`Healthy: ... synced event(s)`). Switch to **General** and toggle one local preference (e.g., Dark appearance) and one portable preference in **Gamification & Quests** (e.g., Daily Quest Cap = `1`), then click **Save Settings**.
5. Click **Sync** in Anki's top bar to upload to AnkiWeb (use *"Upload to AnkiWeb"* if prompted on a new disposable profile).

### Step 2 — Computer B (First Download & Convergence Check)
1. Install the exact same `v0.9.0rc1` `.ankiaddon` on Computer B and restart Anki.
2. Log into the **same test AnkiWeb account** and click **Sync** (*"Download from AnkiWeb"* if empty).
3. Verify on Computer B:
   - [ ] `My Sequences` shows Problem 1 completed (`1/2`) and Problem 2 as Current Focus.
   - [ ] `My Journey` matches exact XP (`0` missing, `0` duplicated), rank, completed quest(s), and unlocked achievement(s).
   - [ ] DeckBrowser Widget reflects converged Rank & XP.
   - [ ] `Settings → Gamification & Quests` shows the portable Daily Quest Cap (`1`), whereas `General → Appearance` remained Computer B's own local setting.

### Step 3 — Reverse Direction (`Computer B → AnkiWeb → Computer A`)
1. On Computer B, practice Problem 2 in Reviewer, check `"I tested important edge cases"`, select `Solved independently`, click **→ Move on** (completing the sequence), then click **Sync**.
2. Back on Computer A, click **Sync**, then open `My Journey` and `Insights`.
3. Verify convergence on Computer A:
   - [ ] Sequence shows `Completed (2/2)`.
   - [ ] Both Computer A (`Problem 1`) and Computer B (`Problem 2`) XP transactions appear cleanly without doubling Problem 1 XP or quest rewards.
   - [ ] Clicking **Settings → Sync & Data → Verify & Repair Sync Records** reports `Healthy` with zero duplicate `RecordKey` warnings and zero unsuspended `PSS Internal Data` cards in any deck due count.
