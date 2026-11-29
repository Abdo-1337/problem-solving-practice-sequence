"""Gamification domain models (pure Python, versioned, JSON-safe)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional, Tuple


GAMIFICATION_SCHEMA_VERSION: int = 1
MAX_TRANSACTIONS_RETAINED: int = 5000


def _safe_int(val: Any, default: int = 0) -> int:
    try:
        if isinstance(val, bool):
            return default
        return int(val)
    except (TypeError, ValueError):
        return default


def _nonneg_int(val: Any, default: int = 0) -> int:
    return max(0, _safe_int(val, default))


@dataclass(frozen=True)
class XPTransaction:
    """Audit record explaining one deterministic XP reward."""

    tx_id: str
    event_id: str
    reason_code: str
    label: str
    amount: int
    awarded_at: str
    sequence_id: str = ""
    problem_id: str = ""
    is_historical: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tx_id": self.tx_id,
            "event_id": self.event_id,
            "reason_code": self.reason_code,
            "label": self.label,
            "amount": self.amount,
            "awarded_at": self.awarded_at,
            "sequence_id": self.sequence_id,
            "problem_id": self.problem_id,
            "is_historical": self.is_historical,
        }

    @classmethod
    def from_dict(cls, d: Any) -> Optional["XPTransaction"]:
        if not isinstance(d, dict):
            return None
        tx_id = str(d.get("tx_id") or "").strip()
        event_id = str(d.get("event_id") or "").strip()
        reason_code = str(d.get("reason_code") or "").strip()
        amount = _safe_int(d.get("amount"), 0)
        if not tx_id or not reason_code or amount <= 0:
            return None
        return cls(
            tx_id=tx_id,
            event_id=event_id,
            reason_code=reason_code,
            label=str(d.get("label") or reason_code),
            amount=amount,
            awarded_at=str(d.get("awarded_at") or ""),
            sequence_id=str(d.get("sequence_id") or ""),
            problem_id=str(d.get("problem_id") or ""),
            is_historical=bool(d.get("is_historical", False)),
        )


@dataclass(frozen=True)
class LevelInfo:
    """Immutable snapshot of a user's permanent journey level."""

    level_number: int
    title: str
    min_xp: int
    next_level_xp: Optional[int]
    current_xp: int
    xp_in_level: int
    xp_for_next: int
    progress_pct: float
    is_max_level: bool


@dataclass(frozen=True)
class LevelTransition:
    """Describes crossing one or more level thresholds from one transaction batch."""

    xp_before: int
    xp_after: int
    old_level: LevelInfo
    new_level: LevelInfo
    crossed_levels: Tuple[LevelInfo, ...] = ()

    @property
    def leveled_up(self) -> bool:
        return self.new_level.level_number > self.old_level.level_number


@dataclass(frozen=True)
class QuestInstance:
    """One active or completed quest in daily, weekly, or special categories."""

    quest_id: str
    category: str  # "daily" | "weekly" | "special"
    title: str
    description: str
    reason: str
    target_count: int
    current_count: int
    reward_xp: int
    period_key: str
    completed: bool = False
    completed_at: Optional[str] = None
    topic: Optional[str] = None
    difficulty: Optional[str] = None
    sequence_id: Optional[str] = None
    problem_id: Optional[str] = None
    rule_kind: str = "complete_any"
    criterion_id: Optional[str] = None

    @property
    def quest_key(self) -> str:
        return f"{self.period_key}:{self.quest_id}"

    @property
    def progress_pct(self) -> float:
        if self.target_count <= 0:
            return 100.0 if self.completed else 0.0
        return min(100.0, (self.current_count / self.target_count) * 100.0)


@dataclass(frozen=True)
class CompletedQuestRecord:
    """Persistent immutable history entry when a quest completes and pays XP."""

    quest_key: str
    quest_id: str
    category: str
    title: str
    period_key: str
    reward_xp: int
    completed_at: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "quest_key": self.quest_key,
            "quest_id": self.quest_id,
            "category": self.category,
            "title": self.title,
            "period_key": self.period_key,
            "reward_xp": self.reward_xp,
            "completed_at": self.completed_at,
        }

    @classmethod
    def from_dict(cls, d: Any) -> Optional["CompletedQuestRecord"]:
        if not isinstance(d, dict):
            return None
        qkey = str(d.get("quest_key") or "").strip()
        qid = str(d.get("quest_id") or "").strip()
        if not qkey or not qid:
            return None
        return cls(
            quest_key=qkey,
            quest_id=qid,
            category=str(d.get("category") or "daily"),
            title=str(d.get("title") or qid),
            period_key=str(d.get("period_key") or ""),
            reward_xp=_nonneg_int(d.get("reward_xp"), 0),
            completed_at=str(d.get("completed_at") or ""),
        )


@dataclass(frozen=True)
class SkillNode:
    """Static or user-discovered concept/pattern node in the Skill Tree."""

    skill_id: str
    name: str
    category: str  # "Data Structures" | "Algorithms" | "Problem-Solving Patterns" | "Advanced Techniques" | "Custom Topics"
    description: str
    prerequisites: Tuple[str, ...] = ()
    aliases: Tuple[str, ...] = ()
    is_custom: bool = False


@dataclass(frozen=True)
class SkillEdge:
    """Directed conceptual relationship (prerequisite / next step) between skills."""

    source_id: str
    target_id: str


@dataclass(frozen=True)
class SkillProgress:
    """Evidence-based proficiency state for one SkillNode."""

    node: SkillNode
    evidence_state: str  # "not_explored" | "exploring" | "practising" | "developing" | "strong_evidence"
    evidence_label: str
    evidence_pct: int  # Explicitly labeled: share toward strong-evidence criteria (not an exam score)
    evidence_summary: str
    completed_count: int
    independent_count: int
    hints_count: int
    struggle_count: int
    sessions_count: int
    criteria_hits: int
    difficulties_completed: Tuple[str, ...]
    sequence_ids: Tuple[str, ...]
    next_available_problem: Optional[str] = None
    next_available_sequence_title: Optional[str] = None
    unlocks_next: Tuple[str, ...] = ()


@dataclass(frozen=True)
class AchievementDefinition:
    """Definition of one meaningful permanent milestone achievement."""

    achievement_id: str
    title: str
    category: str  # "First Steps" | "Persistence" | "Exploration" | "Difficulty" | "Consistency" | "Skill Development"
    description: str
    badge_code: str


@dataclass(frozen=True)
class UnlockedAchievement:
    """Permanent record of an unlocked achievement (resilient to unknown future IDs)."""

    achievement_id: str
    title: str
    category: str
    description: str
    unlock_reason: str
    unlocked_at: str
    trigger_event_id: str = ""
    is_historical: bool = False
    is_unknown_legacy: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "achievement_id": self.achievement_id,
            "title": self.title,
            "category": self.category,
            "description": self.description,
            "unlock_reason": self.unlock_reason,
            "unlocked_at": self.unlocked_at,
            "trigger_event_id": self.trigger_event_id,
            "is_historical": self.is_historical,
        }

    @classmethod
    def from_dict(cls, d: Any) -> Optional["UnlockedAchievement"]:
        if not isinstance(d, dict):
            return None
        aid = str(d.get("achievement_id") or "").strip()
        if not aid:
            return None
        return cls(
            achievement_id=aid,
            title=str(d.get("title") or aid.replace("_", " ").title()),
            category=str(d.get("category") or "Milestone"),
            description=str(d.get("description") or "Unlocked milestone achievement."),
            unlock_reason=str(d.get("unlock_reason") or "Recorded milestone achievement."),
            unlocked_at=str(d.get("unlocked_at") or ""),
            trigger_event_id=str(d.get("trigger_event_id") or ""),
            is_historical=bool(d.get("is_historical", False)),
        )


@dataclass(frozen=True)
class PersonalRecord:
    """Self-benchmarked personal milestone computed from verified history."""

    record_id: str
    title: str
    value_display: str
    detail: str
    achieved_at: Optional[str] = None


@dataclass(frozen=True)
class GamificationState:
    """Persistent versioned state stored locally in `gamification_state.json`."""

    schema_version: int = GAMIFICATION_SCHEMA_VERSION
    xp_total: int = 0
    transactions: Tuple[XPTransaction, ...] = ()
    processed_event_ids: Tuple[str, ...] = ()
    problem_completion_tiers: Dict[str, str] = field(default_factory=dict)  # pid -> "assisted"|"independent"
    difficult_problem_ids: Tuple[str, ...] = ()
    rewarded_criteria_by_problem: Dict[str, Tuple[str, ...]] = field(default_factory=dict)
    difficulty_milestones_unlocked: Tuple[str, ...] = ()
    completed_quest_records: Tuple[CompletedQuestRecord, ...] = ()
    achievements: Tuple[UnlockedAchievement, ...] = ()
    custom_topics: Tuple[str, ...] = ()
    topic_aliases: Dict[str, str] = field(default_factory=dict)
    migrated_from_version: Optional[str] = None
    historical_backfill_done: bool = False
    quests_after_at: Optional[str] = None
    last_reconciled_at: str = ""
    corruption_recovery_notes: Tuple[str, ...] = ()

    def with_changes(self, **kwargs: Any) -> "GamificationState":
        return replace(self, **kwargs)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "xp_total": self.xp_total,
            "transactions": [t.to_dict() for t in self.transactions],
            "processed_event_ids": list(self.processed_event_ids),
            "problem_completion_tiers": dict(self.problem_completion_tiers),
            "difficult_problem_ids": list(self.difficult_problem_ids),
            "rewarded_criteria_by_problem": {
                k: list(v) for k, v in self.rewarded_criteria_by_problem.items()
            },
            "difficulty_milestones_unlocked": list(self.difficulty_milestones_unlocked),
            "completed_quest_records": [q.to_dict() for q in self.completed_quest_records],
            "achievements": [a.to_dict() for a in self.achievements],
            "custom_topics": list(self.custom_topics),
            "topic_aliases": dict(self.topic_aliases),
            "migrated_from_version": self.migrated_from_version,
            "historical_backfill_done": self.historical_backfill_done,
            "quests_after_at": self.quests_after_at,
            "last_reconciled_at": self.last_reconciled_at,
            "corruption_recovery_notes": list(self.corruption_recovery_notes),
        }

    @classmethod
    def from_dict(cls, d: Any) -> "GamificationState":
        if not isinstance(d, dict):
            return cls()

        txs: List[XPTransaction] = []
        seen_tx: set[str] = set()
        for raw_tx in d.get("transactions") or ():
            tx = XPTransaction.from_dict(raw_tx)
            if tx is not None and tx.tx_id not in seen_tx:
                seen_tx.add(tx.tx_id)
                txs.append(tx)

        tx_sum = sum(t.amount for t in txs)
        raw_xp = _nonneg_int(d.get("xp_total"), tx_sum)
        # Never allow negative or corrupted XP below sum of valid retained transactions
        safe_xp = max(0, raw_xp, tx_sum) if txs else raw_xp

        processed: List[str] = []
        seen_ev: set[str] = set()
        for raw_ev in d.get("processed_event_ids") or ():
            eid = str(raw_ev or "").strip()
            if eid and eid not in seen_ev:
                seen_ev.add(eid)
                processed.append(eid)

        tiers: Dict[str, str] = {}
        raw_tiers = d.get("problem_completion_tiers") or {}
        if isinstance(raw_tiers, dict):
            for pid, tier in raw_tiers.items():
                p_clean = str(pid or "").strip()
                t_clean = str(tier or "").strip().lower()
                if p_clean and t_clean in ("assisted", "independent"):
                    tiers[p_clean] = t_clean

        diff_pids: List[str] = []
        seen_dp: set[str] = set()
        for raw_pid in d.get("difficult_problem_ids") or ():
            p = str(raw_pid or "").strip()
            if p and p not in seen_dp:
                seen_dp.add(p)
                diff_pids.append(p)

        crit_map: Dict[str, Tuple[str, ...]] = {}
        raw_crit = d.get("rewarded_criteria_by_problem") or {}
        if isinstance(raw_crit, dict):
            for pid, clist in raw_crit.items():
                p = str(pid or "").strip()
                if p and isinstance(clist, (list, tuple)):
                    cleaned = tuple(dict.fromkeys(str(c).strip().lower() for c in clist if str(c or "").strip()))
                    if cleaned:
                        crit_map[p] = cleaned

        diff_milestones: List[str] = []
        for m in d.get("difficulty_milestones_unlocked") or ():
            ms = str(m or "").strip()
            if ms and ms not in diff_milestones:
                diff_milestones.append(ms)

        quest_recs: List[CompletedQuestRecord] = []
        seen_qk: set[str] = set()
        for raw_q in d.get("completed_quest_records") or ():
            qr = CompletedQuestRecord.from_dict(raw_q)
            if qr is not None and qr.quest_key not in seen_qk:
                seen_qk.add(qr.quest_key)
                quest_recs.append(qr)

        achs: List[UnlockedAchievement] = []
        seen_aid: set[str] = set()
        for raw_a in d.get("achievements") or ():
            ach = UnlockedAchievement.from_dict(raw_a)
            if ach is not None and ach.achievement_id not in seen_aid:
                seen_aid.add(ach.achievement_id)
                achs.append(ach)

        custom_topics = tuple(
            dict.fromkeys(str(t).strip() for t in (d.get("custom_topics") or ()) if str(t or "").strip())
        )
        aliases: Dict[str, str] = {}
        if isinstance(d.get("topic_aliases"), dict):
            for k, v in d["topic_aliases"].items():
                ks, vs = str(k or "").strip(), str(v or "").strip()
                if ks and vs:
                    aliases[ks] = vs

        notes = tuple(str(n) for n in (d.get("corruption_recovery_notes") or ()) if str(n or "").strip())

        return cls(
            schema_version=max(1, _safe_int(d.get("schema_version"), GAMIFICATION_SCHEMA_VERSION)),
            xp_total=safe_xp,
            transactions=tuple(txs[-MAX_TRANSACTIONS_RETAINED:]),
            processed_event_ids=tuple(processed),
            problem_completion_tiers=tiers,
            difficult_problem_ids=tuple(diff_pids),
            rewarded_criteria_by_problem=crit_map,
            difficulty_milestones_unlocked=tuple(diff_milestones),
            completed_quest_records=tuple(quest_recs),
            achievements=tuple(achs),
            custom_topics=custom_topics,
            topic_aliases=aliases,
            migrated_from_version=(
                str(d["migrated_from_version"]) if d.get("migrated_from_version") else None
            ),
            historical_backfill_done=bool(d.get("historical_backfill_done", False)),
            quests_after_at=(
                str(d["quests_after_at"]) if d.get("quests_after_at") else None
            ),
            last_reconciled_at=str(d.get("last_reconciled_at") or ""),
            corruption_recovery_notes=notes,
        )


@dataclass(frozen=True)
class GamificationRewardSummary:
    """Result emitted right after verified practice events finish gamification processing."""

    xp_delta: int
    reasons: Tuple[str, ...]
    new_total_xp: int
    level_transition: LevelTransition
    newly_unlocked_achievements: Tuple[UnlockedAchievement, ...] = ()
    newly_completed_quests: Tuple[QuestInstance, ...] = ()

    @property
    def has_visible_reward(self) -> bool:
        return (
            self.xp_delta > 0
            or self.level_transition.leveled_up
            or bool(self.newly_unlocked_achievements)
            or bool(self.newly_completed_quests)
        )


@dataclass(frozen=True)
class JourneySnapshot:
    """Complete read-only projection rendered by My Journey, Skill Tree & Achievements tabs."""

    state: GamificationState
    level: LevelInfo
    daily_quests: Tuple[QuestInstance, ...]
    weekly_quests: Tuple[QuestInstance, ...]
    special_challenges: Tuple[QuestInstance, ...]
    completed_quests: Tuple[CompletedQuestRecord, ...]
    skills: Tuple[SkillProgress, ...]
    skill_edges: Tuple[SkillEdge, ...]
    skill_recommendations: Tuple[str, ...]
    unlocked_achievements: Tuple[UnlockedAchievement, ...]
    locked_achievements: Tuple[AchievementDefinition, ...]
    personal_records: Tuple[PersonalRecord, ...]
    recent_transactions: Tuple[XPTransaction, ...]
    next_challenge_headline: str
    next_challenge_reason: str
    total_events_considered: int = 0
    locked_achievement_progress: Dict[str, Tuple[int, int, str]] = field(default_factory=dict)
    difficulties_summary: Tuple[Tuple[str, int, int], ...] = ()
    heatmap_days: Tuple[Tuple[str, int, int, int], ...] = ()
    active_days_count: int = 0
    total_sessions_count: int = 0
    topics_explored_count: int = 0
    independent_solves_count: int = 0
    evaluated_sessions_count: int = 0
    activity_by_date: Dict[str, Tuple[int, int]] = field(default_factory=dict)
    longest_streak_days: int = 0
