"""Tests for hybrid smart deck organization, tag normalization, and persistence."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from problem_solving_sequence import (
    analytics as A,
    deck_organization as DO,
    editor as E,
    menu as MN,
    models as M,
    notetype as NT,
    practice_log as PL,
    settings as SET,
    storage as ST,
)


def _anki_available() -> bool:
    try:
        from anki.collection import Collection  # noqa: F401
        return True
    except ImportError:
        return False


def _qt_available() -> bool:
    try:
        from aqt.qt import QApplication  # noqa: F401
        return True
    except ImportError:
        return False


@dataclass(frozen=True)
class _FakeDeckEntry:
    id: int
    name: str


class _FakeDecks:
    """In-memory deck manager simulating Anki's col.decks behavior."""

    def __init__(self, *, fail_create: bool = False, fail_set_deck: bool = False) -> None:
        self._records: Dict[int, Dict[str, Any]] = {
            1: {"id": 1, "name": "Default", "dyn": 0},
        }
        self._next_id = 100
        self.fail_create = fail_create
        self.fail_set_deck = fail_set_deck
        self.moved_calls: List[tuple[List[int], int]] = []

    def all_names_and_ids(self, *, skip_empty_default: bool = False, include_filtered: bool = True):
        out = []
        for did, rec in self._records.items():
            if not include_filtered and rec.get("dyn", 0):
                continue
            out.append(_FakeDeckEntry(id=did, name=rec["name"]))
        return out

    def get(self, did: int, default: bool = True):
        if did in self._records:
            return dict(self._records[did])
        return dict(self._records[1]) if default else None

    def is_filtered(self, did: int) -> bool:
        rec = self._records.get(did)
        return bool(rec and rec.get("dyn", 0))

    def name(self, did: int, default: bool = False) -> str:
        if did in self._records:
            return self._records[did]["name"]
        return "Default" if default else ""

    def id_for_name(self, name: str) -> Optional[int]:
        for did, rec in self._records.items():
            if rec["name"] == name:
                return did
        return None

    def add_normal_deck_with_name(self, name: str):
        if self.fail_create:
            raise RuntimeError("disk error during deck creation")
        existing = self.id_for_name(name)
        if existing is not None:
            return type("OpRes", (), {"id": existing})()
        did = self._next_id
        self._next_id += 1
        self._records[did] = {"id": did, "name": name, "dyn": 0}
        return type("OpRes", (), {"id": did})()

    def add_filtered(self, name: str) -> int:
        did = self._next_id
        self._next_id += 1
        self._records[did] = {"id": did, "name": name, "dyn": 1}
        return did

    def delete(self, did: int) -> None:
        self._records.pop(did, None)

    def set_deck(self, cids: List[int], did: int) -> None:
        if self.fail_set_deck:
            raise RuntimeError("set_deck failed")
        self.moved_calls.append((list(cids), did))


class _FakeCard:
    def __init__(self, cid: int, did: int, odid: int = 0) -> None:
        self.id = cid
        self.did = did
        self.odid = odid
        self.due = 15
        self.ivl = 7
        self.factor = 2500
        self.reps = 4


class _FakeNote:
    def __init__(self, nid: int, did: int, cards: List[_FakeCard]) -> None:
        self.id = nid
        self._did = did
        self._cards = cards
        self.tags: List[str] = []
        self._fields: Dict[str, str] = {
            f: ""
            for f in (
                ST.SEQUENCE_STATE_FIELD,
                "SequenceTitle",
                "Topic",
                "TotalProblems",
                "CompletedProblems",
                "CurrentIndex",
                "CurrentProblem",
                "CurrentDifficulty",
                "CurrentURL",
                "LearningGoal",
                "Hints",
                "Notes",
                "EstimatedComplexity",
                "NextProblem",
                "ProgressSummary",
            )
        }

    def keys(self):
        return list(self._fields.keys())

    def __getitem__(self, key: str) -> str:
        return self._fields[key]

    def __setitem__(self, key: str, value: str) -> None:
        self._fields[key] = value

    def __contains__(self, key: str) -> bool:
        return key in self._fields

    def cards(self) -> List[_FakeCard]:
        return list(self._cards)

    def card_ids(self) -> List[int]:
        return [c.id for c in self._cards]


class _FakeCol:
    def __init__(self, *, fail_create: bool = False, fail_update: bool = False) -> None:
        self.decks = _FakeDecks(fail_create=fail_create)
        self.notes: List[_FakeNote] = []
        self.fail_update = fail_update
        self._next_nid = 10
        self._next_cid = 200
        self.models = type(
            "Models",
            (),
            {"by_name": staticmethod(lambda name: {"name": name} if name == NT.NOTE_TYPE_NAME else None)},
        )()

    def new_note(self, _notetype: Any) -> _FakeNote:
        nid = self._next_nid
        self._next_nid += 1
        return _FakeNote(nid=nid, did=0, cards=[])

    def add_note(self, note: _FakeNote, did: int) -> None:
        cid = self._next_cid
        self._next_cid += 1
        card = _FakeCard(cid=cid, did=did)
        note._cards = [card]
        note._did = did
        self.notes.append(note)

    def update_note(self, note: _FakeNote) -> None:
        if self.fail_update:
            raise RuntimeError("sqlite database locked")


@pytest.fixture(autouse=True)
def _isolated_addon_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    addon_dir = tmp_path / "addon_runtime"
    addon_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(PL, "_addon_dir", lambda: addon_dir)
    return addon_dir


def _sample_sequence(*, title: str = "Sliding Window Basics", topic: str = "Sliding Window") -> M.Sequence:
    p1 = M.make_problem(
        title="Best Time to Buy and Sell Stock",
        difficulty="Easy",
        platform="LeetCode",
        url="https://leetcode.com/problems/best-time-to-buy-and-sell-stock/",
        learning_goal="Track running minimum.",
    )
    p2 = M.make_problem(
        title="Longest Substring Without Repeating Characters",
        difficulty="Medium",
        platform="LeetCode",
        url="https://leetcode.com/problems/longest-substring-without-repeating-characters/",
        learning_goal="Shrink window when duplicate appears.",
    )
    return M.make_sequence(title=title, topic=topic, problems=[p1, p2])


# ---------------------------------------------------------------------------
# 1. Deck creation, normalization, duplicate & filtered handling
# ---------------------------------------------------------------------------

class TestDeckCreationAndResolution:
    def test_ensure_root_deck_creates_and_reuses(self):
        col = _FakeCol()
        root1 = DO.ensure_root_deck(col)
        assert root1.name == "Problem Solving"
        assert root1.deck_id >= 100

        root2 = DO.ensure_root_deck(col)
        assert root2.deck_id == root1.deck_id
        assert len([d for d in DO.list_regular_decks(col) if d.name == "Problem Solving"]) == 1

    def test_topic_and_nested_subdeck_creation_and_duplicate_handling(self):
        col = _FakeCol()
        sub1, created1 = DO.create_subdeck(col, "Arrays")
        assert created1 is True
        assert sub1.name == "Problem Solving::Arrays"

        sub_nested, created_nested = DO.create_subdeck(col, "Arrays::Prefix Sums")
        assert created_nested is True
        assert sub_nested.name == "Problem Solving::Arrays::Prefix Sums"

        sub_prefixed, created_prefixed = DO.create_subdeck(col, "Problem Solving::Arrays")
        assert created_prefixed is False
        assert sub_prefixed.deck_id == sub1.deck_id

        # Case-insensitive duplicate prevention
        sub_dup, created_dup = DO.create_subdeck(col, "arrays")
        assert created_dup is False
        assert sub_dup.deck_id == sub1.deck_id

    @pytest.mark.parametrize("bad_name", ["", "   ", "::", "Arrays::", "::Arrays", "Problem Solving"])
    def test_invalid_subdeck_paths_raise(self, bad_name: str):
        col = _FakeCol()
        with pytest.raises(DO.DeckResolutionError):
            DO.create_subdeck(col, bad_name)

    def test_default_new_sequence_deck_remembers_last_and_falls_back_safely(self):
        col = _FakeCol()
        root = DO.ensure_root_deck(col)

        # First use defaults to Problem Solving
        first = DO.resolve_default_new_sequence_deck(
            col,
            last_selected_deck_id=SET.get_last_selected_deck_id(),
        )
        assert first.deck_id == root.deck_id

        # Create subdeck and remember it
        arrays, _ = DO.create_subdeck(col, "Arrays")
        assert SET.set_last_selected_deck_id(arrays.deck_id) is True
        assert SET.get_last_selected_deck_id() == arrays.deck_id

        second = DO.resolve_default_new_sequence_deck(
            col,
            last_selected_deck_id=SET.get_last_selected_deck_id(),
        )
        assert second.deck_id == arrays.deck_id

        # Deleted saved deck falls back safely to Problem Solving
        col.decks.delete(arrays.deck_id)
        fallback = DO.resolve_default_new_sequence_deck(
            col,
            last_selected_deck_id=SET.get_last_selected_deck_id(),
        )
        assert fallback.deck_id == root.deck_id

        # Filtered saved deck also falls back safely to Problem Solving
        dyn_id = col.decks.add_filtered("Cram Filtered")
        fallback_dyn = DO.resolve_default_new_sequence_deck(col, last_selected_deck_id=dyn_id)
        assert fallback_dyn.deck_id == root.deck_id

    def test_saving_settings_preserves_last_selected_deck_id(self):
        SET.set_last_selected_deck_id(4242)
        cur = SET.load_settings()
        assert cur.last_selected_deck_id == 4242
        saved = SET.save_settings(
            SET.AddOnSettings(
                theme_preference="dark",
                last_selected_deck_id=cur.last_selected_deck_id,
            )
        )
        assert saved.last_selected_deck_id == 4242
        assert SET.get_last_selected_deck_id() == 4242

    def test_filtered_deck_is_rejected_with_clear_error(self):
        col = _FakeCol()
        dyn_id = col.decks.add_filtered("Filtered Study")
        with pytest.raises(DO.DeckResolutionError, match="(?i)filtered"):
            DO.validate_destination_deck(col, dyn_id)


# ---------------------------------------------------------------------------
# 2. Failure scenarios
# ---------------------------------------------------------------------------

class TestDeckFailureScenarios:
    def test_collection_unavailable_raises(self):
        with pytest.raises(DO.DeckResolutionError):
            DO.ensure_root_deck(None)
        with pytest.raises(DO.DeckResolutionError):
            DO.list_regular_decks(None)

    def test_deck_creation_failure_raises_cleanly(self):
        col = _FakeCol(fail_create=True)
        with pytest.raises(DO.DeckResolutionError, match="Failed to create root deck"):
            DO.ensure_root_deck(col)

    def test_missing_destination_deck_never_falls_back_to_default(self):
        col = _FakeCol()
        with pytest.raises(DO.DeckResolutionError):
            DO.validate_destination_deck(col, 99999)

    def test_note_save_failure_rolls_back_fields_and_tags(self):
        col = _FakeCol(fail_update=True)
        orig = _sample_sequence(title="Original Title", topic="Arrays")
        sub, _ = DO.create_subdeck(col, "Arrays")
        nt = col.models.by_name(NT.NOTE_TYPE_NAME)
        note = col.new_note(nt)
        ST.save_sequence(note, orig)
        note.tags = ["user-tag", "problem-solving"]
        col.add_note(note, sub.deck_id)

        edited = _sample_sequence(title="Updated Title", topic="Arrays")
        with pytest.raises(RuntimeError, match="database locked"):
            MN.persist_edited_sequence_with_organization(
                col,
                note,
                edited,
                target_deck_id=sub.deck_id,
                selected_tags=["new-tag"],
            )

        assert ST.load_sequence(note).title == "Original Title"
        assert note.tags == ["user-tag", "problem-solving"]


# ---------------------------------------------------------------------------
# 3. Tags normalization, generation, and preservation
# ---------------------------------------------------------------------------

class TestOrganizationTags:
    def test_generate_and_merge_tags_preserves_unrelated_user_tags(self):
        seq = _sample_sequence(title="Prefix Sum", topic="Arrays & Hashing")
        tags = DO.generate_organization_tags(seq, deck_name="Problem Solving::Arrays::Prefix Sums")
        assert tags[0] == "problem-solving"
        assert "arrays-hashing" in tags
        assert "arrays" in tags
        assert "prefix-sums" in tags
        assert "leetcode" in tags
        assert len(tags) == len({t.lower() for t in tags})

        merged = DO.merge_note_tags(["CustomUserTag", "arrays", "interview-2026"], tags)
        assert merged[:3] == ["CustomUserTag", "arrays", "interview-2026"]
        assert "arrays" in merged
        assert merged.count("arrays") == 1
        assert "problem-solving" in merged


# ---------------------------------------------------------------------------
# 4. My Sequences analytics metadata & hierarchical deck filtering
# ---------------------------------------------------------------------------

class TestMySequencesDeckIntegration:
    def test_build_items_and_filter_hierarchically_by_deck(self):
        s1 = _sample_sequence(title="Prefix Sums", topic="Arrays")
        s2 = _sample_sequence(title="Search Space", topic="Binary Search")
        s3 = _sample_sequence(title="Legacy System Design", topic="Systems")

        items = A.build_sequence_list_items(
            [s1, s2, s3],
            [],
            deck_names=[
                "Problem Solving::Arrays::Prefix Sums",
                "Problem Solving::Binary Search",
                "Custom External Deck",
            ],
        )
        assert items[0].deck_name == "Problem Solving::Arrays::Prefix Sums"

        under_root = A.filter_and_sort_sequences(items, deck_filter="Problem Solving")
        assert [it.title for it in under_root] == ["Prefix Sums", "Search Space"]

        under_arrays = A.filter_and_sort_sequences(items, deck_filter="Problem Solving::Arrays")
        assert [it.title for it in under_arrays] == ["Prefix Sums"]

        external = A.filter_and_sort_sequences(items, deck_filter="Custom External Deck")
        assert [it.title for it in external] == ["Legacy System Design"]

    def test_expand_deck_filter_options_includes_hierarchy_ancestors(self):
        expanded = DO.expand_deck_filter_options([
            "External Coding Prep",
            "Problem Solving::Binary Search",
            "Problem Solving::Arrays::Prefix Sums",
        ])
        assert expanded == [
            "Problem Solving",
            "Problem Solving::Arrays",
            "Problem Solving::Arrays::Prefix Sums",
            "Problem Solving::Binary Search",
            "External Coding Prep",
        ]


# ---------------------------------------------------------------------------
# 5. Real Anki SQLite Collection tests
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not _anki_available(), reason="Anki Collection package unavailable")
class TestAnkiCollectionDeckOrganization:
    def _open_col(self, path: Path):
        from anki.collection import Collection
        return Collection(str(path))

    def test_real_anki_new_sequence_and_edit_move_preserves_identity_and_srs(self, tmp_path: Path):
        col = self._open_col(tmp_path / "collection.anki2")
        try:
            NT.ensure_note_type_exists(col=col)

            # 1. New sequence defaults to Problem Solving
            seq1 = _sample_sequence(title="Two Sum Patterns", topic="Arrays")
            note1, assigned_did = MN.persist_new_sequence_note(col, seq1)
            root = DO.ensure_root_deck(col)
            assert assigned_did == root.deck_id
            assert SET.get_last_selected_deck_id() == root.deck_id
            assert DO.get_note_deck(col, note1).name == "Problem Solving"
            assert "problem-solving" in note1.tags
            assert "arrays" in note1.tags
            assert "leetcode" in note1.tags

            # 2. Create topic + nested subdeck and another unrelated deck
            sub, created = DO.create_subdeck(col, "Arrays::Sliding Window")
            assert created is True
            assert sub.name == "Problem Solving::Arrays::Sliding Window"

            external_did = int(col.decks.add_normal_deck_with_name("Legacy Coding").id)

            # Create an existing sequence inside "Legacy Coding" with progress & custom SRS state & user tags
            seq_ext = _sample_sequence(title="Legacy Sequence", topic="Trees")
            seq_ext = M.Sequence(
                id=seq_ext.id,
                title=seq_ext.title,
                topic=seq_ext.topic,
                problems=seq_ext.problems,
                current_problem_id=seq_ext.problems[1].id,
                completed_problem_ids=[seq_ext.problems[0].id],
                deferred_problem_ids=[],
                created_at=seq_ext.created_at,
                modified_at=seq_ext.modified_at,
            )
            nt = col.models.by_name(NT.NOTE_TYPE_NAME)
            ext_note = col.new_note(nt)
            ST.save_sequence(ext_note, seq_ext)
            ext_note.tags = ["custom-keep", "InterviewPrep"]
            col.add_note(ext_note, external_did)
            orig_nid = int(ext_note.id)
            orig_seq_id = seq_ext.id
            orig_prob_ids = [p.id for p in seq_ext.problems]

            card_before = ext_note.cards()[0]
            card_before.due = 42
            card_before.ivl = 9
            card_before.factor = 2650
            card_before.reps = 5
            col.update_card(card_before)

            nids_before = list(col.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"'))

            # 3. Edit without changing deck -> stays in Legacy Coding (not forced to Problem Solving!)
            updated_same_deck = M.Sequence(
                id=seq_ext.id,
                title="Legacy Sequence Updated",
                topic=seq_ext.topic,
                problems=seq_ext.problems,
                current_problem_id=seq_ext.current_problem_id,
                completed_problem_ids=seq_ext.completed_problem_ids,
                deferred_problem_ids=seq_ext.deferred_problem_ids,
                created_at=seq_ext.created_at,
                modified_at=M.now_iso(),
            )
            moved = MN.persist_edited_sequence_with_organization(
                col,
                ext_note,
                updated_same_deck,
                target_deck_id=external_did,
                selected_tags=["trees"],
            )
            assert moved is False
            reloaded = col.get_note(orig_nid)
            assert DO.get_note_deck(col, reloaded).deck_id == external_did
            assert "custom-keep" in reloaded.tags
            assert "InterviewPrep" in reloaded.tags
            assert "trees" in reloaded.tags
            assert list(col.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"')) == nids_before

            # 4. Intentionally move existing note to subdeck -> moves existing note, 0 duplicates, preserves SRS
            moved_to_sub = MN.persist_edited_sequence_with_organization(
                col,
                reloaded,
                updated_same_deck,
                target_deck_id=sub.deck_id,
                selected_tags=["sliding-window"],
            )
            assert moved_to_sub is True
            assert list(col.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"')) == nids_before

            reloaded_after_move = col.get_note(orig_nid)
            assert int(reloaded_after_move.id) == orig_nid
            assert DO.get_note_deck(col, reloaded_after_move).deck_id == sub.deck_id
            seq_after = ST.load_sequence(reloaded_after_move)
            assert seq_after.id == orig_seq_id
            assert [p.id for p in seq_after.problems] == orig_prob_ids
            assert seq_after.completed_problem_ids == [orig_prob_ids[0]]
            assert seq_after.current_problem_id == orig_prob_ids[1]
            assert "custom-keep" in reloaded_after_move.tags
            assert "InterviewPrep" in reloaded_after_move.tags

            card_after = reloaded_after_move.cards()[0]
            assert card_after.due == 42
            assert card_after.ivl == 9
            assert card_after.factor == 2650
            assert card_after.reps == 5

            # 5. Filtered deck rejected on real Anki collection
            dyn_did = int(col.decks.new_filtered("Real Filtered Deck"))
            with pytest.raises(DO.DeckResolutionError, match="(?i)filtered"):
                MN.persist_edited_sequence_with_organization(
                    col,
                    reloaded_after_move,
                    updated_same_deck,
                    target_deck_id=dyn_did,
                )
        finally:
            col.close()


# ---------------------------------------------------------------------------
# 6. Qt Dialog UI tests
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def deck_qapp():
    if not _qt_available():
        return None
    import sys
    from aqt.qt import QApplication
    return QApplication.instance() or QApplication(sys.argv)


@pytest.mark.qt_required
@pytest.mark.skipif(not _qt_available(), reason="aqt / PyQt6 unavailable")
class TestSequenceEditorDeckOrganizationQt:
    def test_editor_dialog_storage_organization_and_subdeck_creation(self, deck_qapp, monkeypatch):
        from problem_solving_sequence.ui.sequence_editor_dialog import (
            make_sequence_editor_dialog_class,
        )

        col = _FakeCol()
        root = DO.ensure_root_deck(col)
        options = [(d.deck_id, d.name) for d in DO.list_regular_decks(col)]
        DialogClass = make_sequence_editor_dialog_class()

        state = E.new_editor_state()
        dlg = DialogClass(
            state=state,
            deck_options=options,
            selected_deck_id=root.deck_id,
            on_create_subdeck=MN._make_subdeck_creator(col),
            is_new_sequence=True,
        )
        try:
            assert dlg.selected_deck_id() == root.deck_id
            assert dlg._deck_combo is not None
            assert dlg._tags_edit is not None
            assert "problem-solving" in dlg.selected_tags()

            # Topic change auto-updates suggested tags for new sequences
            dlg._topic_edit.setText("Binary Search")
            assert "binary-search" in dlg.selected_tags()

            # Simulate + New Subdeck... via QInputDialog mock
            from aqt.qt import QInputDialog
            monkeypatch.setattr(
                QInputDialog,
                "getText",
                staticmethod(lambda *args, **kwargs: ("Binary Search::Rotated", True)),
            )
            dlg._new_subdeck_btn.click()

            sub_opt = DO._find_deck_by_name(col, "Problem Solving::Binary Search::Rotated")
            assert sub_opt is not None
            assert dlg.selected_deck_id() == sub_opt.deck_id
            assert "rotated" in dlg.selected_tags()
        finally:
            dlg.deleteLater()

    def test_editor_dialog_preserves_existing_deck_and_user_tags(self, deck_qapp):
        from problem_solving_sequence.ui.sequence_editor_dialog import (
            make_sequence_editor_dialog_class,
        )

        DialogClass = make_sequence_editor_dialog_class()
        seq = _sample_sequence(title="Existing Seq", topic="Graphs")
        state = E.editor_state_from_sequence(seq)
        dlg = DialogClass(
            state=state,
            deck_options=[(1, "Default"), (10, "Problem Solving"), (25, "External Deck")],
            selected_deck_id=25,
            initial_tags=["user-custom", "graphs"],
            is_new_sequence=False,
        )
        try:
            assert dlg.selected_deck_id() == 25
            assert dlg.selected_tags() == ["user-custom", "graphs"]
            dlg._topic_edit.setText("Changed Topic")
            # User's existing tags were NOT auto-overwritten
            assert dlg.selected_tags() == ["user-custom", "graphs"]
            # Suggest merges without losing user tags
            dlg._suggest_tags_btn.click()
            assert "user-custom" in dlg.selected_tags()
            assert "changed-topic" in dlg.selected_tags()
        finally:
            dlg.deleteLater()

    def test_insights_hub_my_sequences_deck_filter_with_real_collection(self, deck_qapp, tmp_path: Path):
        from anki.collection import Collection
        from problem_solving_sequence.ui.insights_dialog import make_insights_hub_dialog_class

        col = Collection(str(tmp_path / "hub_decks.anki2"))
        try:
            NT.ensure_note_type_exists(col=col)
            sub_arr, _ = DO.create_subdeck(col, "Arrays")
            sub_tree, _ = DO.create_subdeck(col, "Trees")
            MN.persist_new_sequence_note(col, _sample_sequence(title="Prefix Patterns", topic="Arrays"), deck_id=sub_arr.deck_id)
            MN.persist_new_sequence_note(col, _sample_sequence(title="DFS Patterns", topic="Trees"), deck_id=sub_tree.deck_id)

            mw_stub = type("MW", (), {"col": col, "pm": None, "state": "deckBrowser"})()
            HubClass = make_insights_hub_dialog_class()
            hub = HubClass(mw_stub)
            try:
                assert hub._deck_combo.count() >= 4  # All decks, Problem Solving ancestor, subdecks
                assert hub._deck_combo.findData("Problem Solving") >= 0
                idx = hub._deck_combo.findData("Problem Solving::Arrays")
                assert idx >= 0
                hub._deck_combo.setCurrentIndex(idx)
                assert hub._seq_table.rowCount() == 1
                assert hub._seq_table.item(0, 0).text() == "Prefix Patterns"
                assert "Deck: Problem Solving::Arrays" in hub._study_plan_sub.text()
                # Regression check: shrinking table rows detaches & deletes old State cell widgets
                viewport_pills = [
                    ch for ch in hub._seq_table.viewport().children()
                    if ch.isWidgetType() and getattr(ch, "layout", lambda: None)() is not None
                ]
                assert len(viewport_pills) == 1
            finally:
                hub._cleanup_webview()
                hub.deleteLater()
        finally:
            col.close()
