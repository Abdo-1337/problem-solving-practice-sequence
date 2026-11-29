"""Problem-Solving Journey & Gamification Engine (pure Python, local-only)."""

from __future__ import annotations

from .achievements import ACHIEVEMENT_CATALOG, CATALOG_BY_ID, evaluate_achievements
from .engine import (
    build_journey_snapshot,
    initialize_or_migrate_from_history,
    process_practice_events,
)
from .levels import LEVEL_TIERS, career_bracket_for_level, detect_level_transition, level_for_xp, validate_level_tiers
from .models import (
    AchievementDefinition,
    CompletedQuestRecord,
    GAMIFICATION_SCHEMA_VERSION,
    GamificationRewardSummary,
    GamificationState,
    JourneySnapshot,
    LevelInfo,
    LevelTransition,
    PersonalRecord,
    QuestInstance,
    SkillEdge,
    SkillNode,
    SkillProgress,
    UnlockedAchievement,
    XPTransaction,
)
from .quests import daily_period_key, event_local_date, generate_and_evaluate_quests, local_today, weekly_period_key
from .records import compute_personal_records
from .skills import (
    CANONICAL_SKILLS,
    EVIDENCE_STATE_LABELS,
    compute_skill_tree,
    detect_skill_cycles,
    resolve_topic_to_skill,
)
from .storage import GAMIFICATION_STATE_FILENAME, load_gamification_state, save_gamification_state
from .xp import REWARDABLE_CRITERIA, XP_VALUES, award_quest_xp, evaluate_practice_event, evaluate_practice_events_batch

__all__ = [
    "ACHIEVEMENT_CATALOG",
    "CANONICAL_SKILLS",
    "CATALOG_BY_ID",
    "EVIDENCE_STATE_LABELS",
    "GAMIFICATION_SCHEMA_VERSION",
    "GAMIFICATION_STATE_FILENAME",
    "LEVEL_TIERS",
    "REWARDABLE_CRITERIA",
    "XP_VALUES",
    "AchievementDefinition",
    "CompletedQuestRecord",
    "GamificationRewardSummary",
    "GamificationState",
    "JourneySnapshot",
    "LevelInfo",
    "LevelTransition",
    "PersonalRecord",
    "QuestInstance",
    "SkillEdge",
    "SkillNode",
    "SkillProgress",
    "UnlockedAchievement",
    "XPTransaction",
    "award_quest_xp",
    "build_journey_snapshot",
    "compute_personal_records",
    "compute_skill_tree",
    "daily_period_key",
    "detect_level_transition",
    "detect_skill_cycles",
    "evaluate_achievements",
    "evaluate_practice_event",
    "evaluate_practice_events_batch",
    "event_local_date",
    "generate_and_evaluate_quests",
    "initialize_or_migrate_from_history",
    "level_for_xp",
    "load_gamification_state",
    "local_today",
    "process_practice_events",
    "resolve_topic_to_skill",
    "save_gamification_state",
    "validate_level_tiers",
    "weekly_period_key",
]
