"""Simulated AnkiWeb two-profile synchronization acceptance suite (Stage B / Phase 12.2).

IMPORTANT SCOPE DISCLOSURE:
These tests use TWO real, separate Anki `Collection` SQLite databases (Computer A and
Computer B) and two separate local add-on storage directories to simulate AnkiWeb
per-note synchronization cleanly offline. They verify our collection-backed note schema,
card suspension, CRDT merging, anti-farming across devices, sharding, corruption recovery,
migration from v0.7.0, and version-mismatch guards — NOT live AnkiWeb server transport.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict

import pytest

from problem_solving_sequence import (
    gamification as G,
    models as M,
    notetype as NT,
    practice_log as PL,
    progression as P,
    reviewer as R,
    storage as S,
    sync_store as SS,
)


def _anki_available() -> bool:
    try:
        from anki.collection import Collection  # noqa: F401
        return True
    except ImportError:
        return False


pytestmark = pytest.mark.skipif(
    not _anki_available(),
    reason="Anki Collection package not installed; simulated sync suite requires anki",
)


def _sync_notes_bidirectional(col_a, col_b) -> None:
    """Simulate AnkiWeb note sync between Collection A and Collection B cleanly.

    Simulates per-note synchronization (matched by Note GUID / RecordKey / Sequence ID):
    - Ensures both User Sequence and PSS Internal Data notetypes exist on destination.
    - Replicates notes present on A to B and B to A using last-UpdatedAt / last-modified LWW
      per individual note (mirroring how AnkiWeb syncs independent notes without overwriting
      separate devices' shard/meta notes, while LWW-resolving shared notes edited offline).
    """
    NT.ensure_note_type_exists(col=col_a)
    NT.ensure_note_type_exists(col=col_b)
    SS.ensure_internal_notetype(col_a)
    SS.ensure_internal_notetype(col_b)

    def _snapshot(col) -> Dict[str, tuple]:
        out: Dict[str, tuple] = {}
        # Internal sync notes keyed by RecordKey (separate per device_id unless duplicate)
        for nid in col.find_notes(f'"note:{SS.INTERNAL_NOTE_TYPE_NAME}"'):
            note = col.get_note(nid)
            rkey = note["RecordKey"]
            out[f"int:{rkey}"] = (
                "internal",
                {k: note[k] for k in SS.INTERNAL_FIELD_NAMES},
                note["UpdatedAt"] or "",
                list(note.tags),
            )
        # Sequence notes keyed by Sequence UUID
        for nid in col.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"'):
            note = col.get_note(nid)
            try:
                seq = S.load_sequence(note)
                key = f"seq:{seq.id}"
                ts = seq.modified_at or ""
            except Exception:
                key = f"seq_nid:{nid}"
                ts = ""
            out[key] = (
                "seq",
                {f["name"]: note[f["name"]] for f in note.note_type()["flds"]},
                ts,
                list(note.tags),
            )
        return out

    snap_a = _snapshot(col_a)
    snap_b = _snapshot(col_b)
    merged: Dict[str, tuple] = {}
    for k in set(snap_a.keys()) | set(snap_b.keys()):
        va = snap_a.get(k)
        vb = snap_b.get(k)
        if va is None:
            merged[k] = vb
        elif vb is None:
            merged[k] = va
        else:
            merged[k] = va if va[2] >= vb[2] else vb

    def _apply(col, snap_existing, target_snap):
        for k, (kind, fields, _ts, tags) in target_snap.items():
            if kind == "internal":
                rkey = fields["RecordKey"]
                existing_nids = col.find_notes(f'"note:{SS.INTERNAL_NOTE_TYPE_NAME}" "RecordKey:{rkey}"')
                nt = col.models.by_name(SS.INTERNAL_NOTE_TYPE_NAME)
                if existing_nids:
                    note = col.get_note(existing_nids[0])
                    if all(note[fn] == fields[fn] for fn in SS.INTERNAL_FIELD_NAMES):
                        continue
                    for fn, fv in fields.items():
                        note[fn] = fv
                    col.update_note(note)
                else:
                    note = col.new_note(nt)
                    for fn, fv in fields.items():
                        note[fn] = fv
                    note.tags = list(tags)
                    col.add_note(note, col.decks.id("Default"))
                SS._suspend_note_cards(col, note)
            else:
                seq_uuid = k.replace("seq:", "")
                nt = col.models.by_name(NT.NOTE_TYPE_NAME)
                matched = None
                for nid in col.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"'):
                    cand = col.get_note(nid)
                    try:
                        if S.load_sequence(cand).id == seq_uuid:
                            matched = cand
                            break
                    except Exception:
                        continue
                if matched is not None:
                    if all(matched[fn] == fv for fn, fv in fields.items()):
                        continue
                    for fn, fv in fields.items():
                        matched[fn] = fv
                    col.update_note(matched)
                else:
                    note = col.new_note(nt)
                    for fn, fv in fields.items():
                        note[fn] = fv
                    note.tags = list(tags)
                    col.add_note(note, col.decks.id("Default"))

    _apply(col_a, snap_a, merged)
    _apply(col_b, snap_b, merged)
    SS.invalidate_sync_cache()


class TestTwoProfileSyncSimulation:
    def _open_col(self, path: Path):
        from anki.collection import Collection
        path.mkdir(parents=True, exist_ok=True)
        return Collection(str(path / "col.anki2"))

    def test_end_to_end_A_to_B_and_B_to_A_including_concurrent_offline_edits(self, tmp_path, monkeypatch):
        dir_a = tmp_path / "addon_A"
        dir_b = tmp_path / "addon_B"
        col_a = self._open_col(tmp_path / "prof_A")
        col_b = self._open_col(tmp_path / "prof_B")
        try:
            nt_a = NT.ensure_note_type_exists(col=col_a)
            p1 = M.make_problem("Two Sum", "Easy", "LeetCode", "Hash complement")
            p2 = M.make_problem("3Sum", "Medium", "LeetCode", "Sorted two pointers")
            p3 = M.make_problem("Trapping Rain Water", "Hard", "LeetCode", "Monotonic stack / two pointers")
            seq = M.make_sequence("Arrays Mastery", "Arrays", [p1, p2, p3])
            note_a = col_a.new_note(nt_a)
            S.save_sequence(note_a, seq)
            col_a.add_note(note_a, col_a.decks.id("Default"))

            # Computer A runs Reviewer Move on for p1 independently + 2 criteria
            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_a)
            SS.invalidate_sync_cache()
            card_a = note_a.cards()[0]
            res1 = R.execute_reviewer_progression(
                "move_on",
                context=type("Ctx", (), {"card": card_a, "web": None, "mw": type("MW", (), {"col": col_a})()})(),
                mw_obj=type("MW", (), {"col": col_a})(),
                payload=json.dumps({
                    "outcome": "solved_independently",
                    "criteria": ["explain_approach", "time_complexity"],
                }),
                now_ms=1_000_000,
            )
            assert res1 is not None and res1.success

            rec_a1 = SS.reconcile_collection_state(col_a, [S.load_sequence(col_a.get_note(note_a.id))], persist=True)
            xp_after_a1 = rec_a1.state.xp_total
            assert xp_after_a1 > 0

            # Verify PSS Internal Data card(s) in Default are suspended and due counts remain 0
            int_nids = col_a.find_notes(f'"note:{SS.INTERNAL_NOTE_TYPE_NAME}"')
            assert len(int_nids) >= 2  # evlog + gamif_meta
            for inid in int_nids:
                for c in col_a.get_note(inid).cards():
                    assert c.queue == -1
            due_tree = col_a.sched.deck_due_tree()
            # Only the 1 user Sequence note's card is due/new; PSS Internal Data cards add 0!
            assert (due_tree.new_count, due_tree.learn_count, due_tree.review_count) == (1, 0, 0)
            _, integrity_ok = col_a.fix_integrity()
            assert integrity_ok is True

            # Sync A -> fresh empty Computer B (no prior local JSON on B!)
            _sync_notes_bidirectional(col_a, col_b)
            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_b)
            SS.invalidate_sync_cache()
            b_seqs = [S.load_sequence(col_b.get_note(nid)) for nid in col_b.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"')]
            rec_b1 = SS.reconcile_collection_state(col_b, b_seqs, persist=True)
            assert rec_b1.state.xp_total == xp_after_a1
            assert len(rec_b1.events) == len(rec_a1.events)
            assert {a.achievement_id for a in rec_b1.state.achievements} == {a.achievement_id for a in rec_a1.state.achievements}

            # Repeated reconcile on B produces 0 duplicate XP and 0 note writes
            rec_b_rep = SS.reconcile_collection_state(col_b, b_seqs, persist=True)
            assert rec_b_rep.state.xp_total == xp_after_a1
            assert rec_b_rep.wrote_collection_notes == 0

            # NOW CONCURRENT OFFLINE EDITS:
            # Computer A offline completes another NEW sequence Problem P_A (assisted)
            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_a)
            SS.invalidate_sync_cache()
            p_a = M.make_problem("Valid Parentheses", "Easy", "LeetCode", "Stack matching")
            seq_a = M.make_sequence("Stacks Offline A", "Stacks", [p_a])
            n_sa = col_a.new_note(NT.ensure_note_type_exists(col=col_a))
            S.save_sequence(n_sa, seq_a)
            col_a.add_note(n_sa, col_a.decks.id("Default"))
            R.execute_reviewer_progression(
                "move_on",
                context=type("Ctx", (), {"card": n_sa.cards()[0], "web": None, "mw": type("MW", (), {"col": col_a})()})(),
                mw_obj=type("MW", (), {"col": col_a})(),
                payload=json.dumps({"outcome": "solved_with_hints", "criteria": []}),
            )

            # Computer B offline completes P2 (Medium) independently on the shared seq
            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_b)
            SS.invalidate_sync_cache()
            b_note = col_b.get_note(col_b.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"')[0])
            res_b2 = R.execute_reviewer_progression(
                "move_on",
                context=type("Ctx", (), {"card": b_note.cards()[0], "web": None, "mw": type("MW", (), {"col": col_b})()})(),
                mw_obj=type("MW", (), {"col": col_b})(),
                payload=json.dumps({"outcome": "solved_independently", "criteria": ["tested_edge_cases"]}),
                now_ms=2_000_000,
            )
            assert res_b2 is not None and res_b2.success

            # Bidirectional sync & reconcile BOTH A and B -> must match identically with ZERO lost offline work!
            _sync_notes_bidirectional(col_a, col_b)

            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_a)
            SS.invalidate_sync_cache()
            seqs_final_a = [S.load_sequence(col_a.get_note(nid)) for nid in col_a.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"')]
            final_a = SS.reconcile_collection_state(col_a, seqs_final_a, persist=True)

            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_b)
            SS.invalidate_sync_cache()
            seqs_final_b = [S.load_sequence(col_b.get_note(nid)) for nid in col_b.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"')]
            final_b = SS.reconcile_collection_state(col_b, seqs_final_b, persist=True)

            assert final_a.state.xp_total == final_b.state.xp_total
            assert len(final_a.events) == len(final_b.events)
            # Notice offline P_A on Stacks AND offline P2 (Medium) on Arrays BOTH survived!
            solved_pids = set(final_a.state.problem_completion_tiers.keys())
            assert {p1.id, p2.id, p_a.id}.issubset(solved_pids)
            assert "Medium" in final_a.state.difficulty_milestones_unlocked
            assert final_a.state.xp_total > xp_after_a1
        finally:
            col_a.close()
            col_b.close()

    def test_concurrent_same_problem_prevents_double_xp_and_quest_duplication(self, tmp_path, monkeypatch):
        dir_a = tmp_path / "a2"
        dir_b = tmp_path / "b2"
        col_a = self._open_col(tmp_path / "p_a2")
        col_b = self._open_col(tmp_path / "p_b2")
        try:
            nt_a = NT.ensure_note_type_exists(col=col_a)
            p1 = M.make_problem("Shared Problem", "Easy", "LeetCode", "Goal")
            seq = M.make_sequence("Shared Seq", "Arrays", [p1])
            n_a = col_a.new_note(nt_a)
            S.save_sequence(n_a, seq)
            col_a.add_note(n_a, col_a.decks.id("Default"))
            _sync_notes_bidirectional(col_a, col_b)

            # Both offline A & B independently solve the exact same p1 at different timestamps
            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_a)
            R.execute_reviewer_progression(
                "move_on",
                context=type("Ctx", (), {"card": col_a.get_note(n_a.id).cards()[0], "web": None, "mw": type("MW", (), {"col": col_a})()})(),
                mw_obj=type("MW", (), {"col": col_a})(),
                payload=json.dumps({"outcome": "solved_independently", "criteria": ["explain_approach"]}),
            )

            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_b)
            n_b_id = col_b.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"')[0]
            R.execute_reviewer_progression(
                "move_on",
                context=type("Ctx", (), {"card": col_b.get_note(n_b_id).cards()[0], "web": None, "mw": type("MW", (), {"col": col_b})()})(),
                mw_obj=type("MW", (), {"col": col_b})(),
                payload=json.dumps({"outcome": "solved_independently", "criteria": ["explain_approach"]}),
            )

            _sync_notes_bidirectional(col_a, col_b)
            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_a)
            SS.invalidate_sync_cache()
            res_a = SS.reconcile_collection_state(col_a, [S.load_sequence(col_a.get_note(n_a.id))], persist=True)
            # p1 completion XP (+25) and criterion (+5) paid strictly ONCE despite 2 distinct events!
            comp_txs = [t for t in res_a.state.transactions if t.reason_code == "complete_independent"]
            crit_txs = [t for t in res_a.state.transactions if t.reason_code == "criterion_explain_approach"]
            assert len(comp_txs) == 1
            assert len(crit_txs) == 1
        finally:
            col_a.close()
            col_b.close()

    def test_v07_migration_corrupt_recovery_reinstall_version_mismatch_and_sharding(self, tmp_path, monkeypatch):
        col = self._open_col(tmp_path / "prof_mig")
        addon_dir = tmp_path / "addon_mig"
        try:
            monkeypatch.setattr(PL, "_addon_dir", lambda: addon_dir)
            nt = NT.ensure_note_type_exists(col=col)
            p1 = M.make_problem("Mig Prob", "Medium", "LeetCode", "Goal")
            seq = P.move_on(M.make_sequence("Mig Seq", "Trees", [p1]))
            note = col.new_note(nt)
            S.save_sequence(note, seq)
            col.add_note(note, col.decks.id("Default"))

            # Pre-existing v0.7.0 local JSON state + JSONL event log
            ev1 = PL.PracticeEvent(
                event_id="v07-ev-1",
                sequence_id=seq.id,
                sequence_title=seq.title,
                sequence_topic=seq.topic,
                problem_id=p1.id,
                problem_title=p1.title,
                difficulty="Medium",
                topic="Trees",
                action="move_on",
                at="2026-11-27T10:00:00Z",
                self_evaluation="solved_independently",
                evaluation_criteria=("explain_approach",),
            )
            PL.append_events([ev1])
            st_v07, _ = G.initialize_or_migrate_from_history([seq], [ev1])

            # Migrate to synced collection
            res = SS.reconcile_collection_state(col, [seq], persist=True)
            assert res.migrated_from_v07 is True
            assert res.wrote_collection_notes >= 2
            assert res.state.xp_total == st_v07.xp_total

            # Simulate add-on reinstall / wipe local files -> must reconstruct 100% from collection
            for fname in ("gamification_state.json", "gamification_state.json.bak", "practice_events.jsonl"):
                fp = addon_dir / fname
                if fp.exists():
                    fp.unlink()
            SS.invalidate_sync_cache()
            rebuilt = SS.reconcile_collection_state(col, [seq], persist=True)
            assert rebuilt.state.xp_total == st_v07.xp_total
            assert len(rebuilt.events) >= 1

            # Inject future schema v99 note -> older version must preserve & never overwrite!
            nt_int = SS.ensure_internal_notetype(col)
            fut_note = col.new_note(nt_int)
            fut_payload = json.dumps({
                "achievements": [{
                    "achievement_id": "future_honor_99",
                    "title": "Future Honor",
                    "category": "Future",
                    "description": "From v2.0",
                    "unlock_reason": "Future sync",
                    "unlocked_at": "2026-11-28T00:00:00Z",
                }]
            })
            fut_note["RecordKey"] = "gamif_meta:foreign_future_pc"
            fut_note["RecordKind"] = "gamification_meta"
            fut_note["SchemaVersion"] = "99"
            fut_note["DeviceId"] = "foreign_future_pc"
            fut_note["Checksum"] = SS.compute_payload_checksum(fut_payload)
            fut_note["PayloadJSON"] = fut_payload
            col.add_note(fut_note, col.decks.id("Default"))
            SS._suspend_note_cards(col, fut_note)

            # Also test corrupt shard checksum handling without crashing
            bad_note = col.new_note(nt_int)
            bad_note["RecordKey"] = "evlog:corrupt_pc:0000"
            bad_note["RecordKind"] = "event_shard"
            bad_note["SchemaVersion"] = "1"
            bad_note["DeviceId"] = "corrupt_pc"
            bad_note["Checksum"] = "deadbeef0000"
            bad_note["PayloadJSON"] = "{broken"
            col.add_note(bad_note, col.decks.id("Default"))

            SS.invalidate_sync_cache()
            # Before reconcile repairs suspension, integrity check spots BOTH corrupt JSON & unsuspended card!
            pre_report = SS.verify_collection_sync_integrity(col)
            assert pre_report.healthy is False
            assert pre_report.unsuspended_cards == 1
            assert "evlog:corrupt_pc:0000" in pre_report.corrupt_record_keys

            # Reconcile automatically repairs unsuspended card while preserving future schema & valid data!
            rec_v = SS.reconcile_collection_state(col, [seq], persist=True)
            assert 99 in rec_v.newer_schema_versions
            assert "evlog:corrupt_pc:0000" in rec_v.corrupt_records
            assert any(a.achievement_id == "future_honor_99" for a in rec_v.state.achievements)
            # Future note untouched!
            assert col.get_note(fut_note.id)["SchemaVersion"] == "99"
            assert SS.verify_collection_sync_integrity(col).unsuspended_cards == 0

            # Test shard rollover across > MAX_EVENTS_PER_SHARD events (350 events -> 2 shards!)
            bulk_dir = tmp_path / "bulk_dev"
            monkeypatch.setattr(PL, "_addon_dir", lambda: bulk_dir)
            SS.invalidate_sync_cache()
            many_evs = [
                PL.PracticeEvent(
                    event_id=f"bulk-{i}",
                    sequence_id=seq.id,
                    sequence_title=seq.title,
                    sequence_topic=seq.topic,
                    problem_id=p1.id,
                    problem_title=p1.title,
                    difficulty="Easy",
                    topic="Trees",
                    action="repeat",
                    at=f"2026-11-28T10:{i // 60:02d}:{i % 60:02d}Z",
                )
                for i in range(350)
            ]
            written = SS.record_events_to_collection(col, many_evs, device_id="bulk_dev")
            assert written >= 2  # rolled over across 2 shards (300 + 50)!
            b_final = SS.load_collection_internal_records(col)
            assert len(b_final.device_shards.get("bulk_dev", [])) == 2
        finally:
            col.close()

    def test_duplicate_internal_records_settings_lww_backup_restore_and_reset_sync(self, tmp_path, monkeypatch):
        import shutil
        dir_a = tmp_path / "addon_dup_a"
        dir_b = tmp_path / "addon_dup_b"
        col_a = self._open_col(tmp_path / "prof_dup_a")
        col_b = self._open_col(tmp_path / "prof_dup_b")
        try:
            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_a)
            nt_a = NT.ensure_note_type_exists(col=col_a)
            p1 = M.make_problem("Binary Search", "Easy", "LeetCode", "Monotonic check")
            seq = M.make_sequence("BS Seq", "Binary Search", [p1])
            na = col_a.new_note(nt_a)
            S.save_sequence(na, seq)
            col_a.add_note(na, col_a.decks.id("Default"))
            R.execute_reviewer_progression(
                "move_on",
                context=type("Ctx", (), {"card": na.cards()[0], "web": None, "mw": type("MW", (), {"col": col_a})()})(),
                mw_obj=type("MW", (), {"col": col_a})(),
                payload=json.dumps({"outcome": "solved_independently", "criteria": ["explain_approach"]}),
            )
            assert SS.write_synced_settings_to_collection(
                col_a, {"enable_animations": False, "enable_quest_notifications": True}, device_id="devA"
            )
            xp_before_dup = SS.reconcile_collection_state(
                col_a, [S.load_sequence(col_a.get_note(na.id))], persist=True
            ).state.xp_total
            # Deterministic daily quest rotation yields 130 (day%3==1), 140 (day%3==2), or 155 (day%3==0) XP.
            assert xp_before_dup in (130, 140, 155)

            # Take an Anki database backup snapshot before adding a corrupt duplicate record
            backup_col_file = tmp_path / "backup_col.anki2"
            col_a.close()
            shutil.copy2(tmp_path / "prof_dup_a" / "col.anki2", backup_col_file)
            col_a = self._open_col(tmp_path / "prof_dup_a")

            # Artificially add a duplicate internal shard note sharing RecordKey
            nt_int = SS.ensure_internal_notetype(col_a)
            first_nid = col_a.find_notes(f'"note:{SS.INTERNAL_NOTE_TYPE_NAME}" "RecordKind:event_shard"')[0]
            first_n = col_a.get_note(first_nid)
            dup_n = col_a.new_note(nt_int)
            for fn in SS.INTERNAL_FIELD_NAMES:
                dup_n[fn] = first_n[fn]
            col_a.add_note(dup_n, col_a.decks.id("Default"))
            SS._suspend_note_cards(col_a, dup_n)

            SS.invalidate_sync_cache()
            rep_dup = SS.verify_collection_sync_integrity(col_a)
            assert rep_dup.duplicate_record_keys  # detected cleanly
            rec_dup = SS.reconcile_collection_state(col_a, [S.load_sequence(col_a.get_note(na.id))], persist=True)
            assert rec_dup.state.xp_total == xp_before_dup  # no duplicate XP across shards!

            # Simulate restoring the clean backup snapshot onto Computer B -> XP & portable settings preserved!
            col_b.close()
            shutil.copy2(backup_col_file, tmp_path / "prof_dup_b" / "col.anki2")
            col_b = self._open_col(tmp_path / "prof_dup_b")
            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_b)
            SS.invalidate_sync_cache()
            seqs_b = [S.load_sequence(col_b.get_note(nid)) for nid in col_b.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"')]
            rec_restored = SS.reconcile_collection_state(col_b, seqs_b, persist=True)
            assert rec_restored.state.xp_total == xp_before_dup
            assert rec_restored.portable_settings.get("enable_animations") is False

            # Explicit reset on A syncs tombstone -> B cleanly resets pre-reset XP/achievements
            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_a)
            SS.invalidate_sync_cache()
            SS.reset_synced_gamification_progress(col_a)
            _sync_notes_bidirectional(col_a, col_b)
            monkeypatch.setattr(PL, "_addon_dir", lambda: dir_b)
            SS.invalidate_sync_cache()
            seqs_b2 = [S.load_sequence(col_b.get_note(nid)) for nid in col_b.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"')]
            rec_reset_b = SS.reconcile_collection_state(col_b, seqs_b2, persist=True)
            assert rec_reset_b.state.xp_total == 0
            assert rec_reset_b.state.achievements == ()
        finally:
            try:
                col_a.close()
            except Exception:
                pass
            try:
                col_b.close()
            except Exception:
                pass
