"""Permanent XP level progression system (pure Python, centralized multi-year curve)."""

from __future__ import annotations

from typing import Iterable, List, Optional, Tuple

from .models import LevelInfo, LevelTransition


# Centralized multi-year level progression thresholds.
# L1-L7 preserve original foundation/core thresholds for backward compatibility;
# L8-L12+ extend the horizon across 1-3+ years of consistent deliberate practice.
LEVEL_TIERS: Tuple[Tuple[int, str, int], ...] = (
    (1, "Beginner", 0),
    (2, "Apprentice", 100),
    (3, "Problem Solver", 300),
    (4, "Pattern Explorer", 650),
    (5, "Strategist", 1200),
    (6, "Advanced Solver", 2000),
    (7, "Mastermind", 3200),
    (8, "Senior Architect", 5000),
    (9, "Staff Solver", 7500),
    (10, "Principal Engineer", 11000),
    (11, "Grandmaster", 16000),
    (12, "Fellow", 24000),
)

FELLOW_STEP_XP: int = 10000
FELLOW_BASE_LEVEL: int = 12
FELLOW_BASE_XP: int = 24000


def _roman_suffix(n: int) -> str:
    """Return Roman numeral string cleanly for small positive integers."""
    if n <= 1:
        return ""
    numerals = (
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
        (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
        (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    )
    out: List[str] = []
    rem = int(n)
    for val, sym in numerals:
        while rem >= val:
            out.append(sym)
            rem -= val
    return "".join(out)


def career_bracket_for_level(level_number: int) -> str:
    """Return career bracket label spanning early foundations through multi-year mastery."""
    n = int(level_number)
    if n <= 3:
        return "Foundation"
    if n <= 6:
        return "Practitioner"
    if n <= 9:
        return "Specialist"
    if n <= 12:
        return "Distinguished"
    return "Veteran Mastery"


def _veteran_level_spec(level_number: int) -> Tuple[int, str, int]:
    """Return deterministic tier spec for continuous post-L12 Fellow ranks."""
    extra = max(0, int(level_number) - FELLOW_BASE_LEVEL)
    roman = _roman_suffix(extra + 1)
    title = f"Fellow {roman}".strip() if extra > 0 else "Fellow"
    return (FELLOW_BASE_LEVEL + extra, title, FELLOW_BASE_XP + extra * FELLOW_STEP_XP)


def validate_level_tiers(tiers: Iterable[Tuple[int, str, int]]) -> Tuple[Tuple[int, str, int], ...]:
    """Validate strictly ascending positive thresholds starting at 0."""
    tier_list = list(tiers)
    if not tier_list:
        raise ValueError("level tiers must not be empty")
    prev_num = 0
    prev_xp = -1
    for num, title, min_xp in tier_list:
        if not isinstance(num, int) or num <= prev_num:
            raise ValueError(f"level numbers must be strictly increasing integers: got {num!r}")
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"level title must be non-empty: got {title!r}")
        if not isinstance(min_xp, int) or isinstance(min_xp, bool) or min_xp < 0:
            raise ValueError(f"level threshold must be non-negative int: got {min_xp!r}")
        if prev_xp < 0 and min_xp != 0:
            raise ValueError(f"first level must start at 0 XP: got {min_xp}")
        if min_xp <= prev_xp:
            raise ValueError(f"level thresholds must be strictly ascending: {min_xp} <= {prev_xp}")
        prev_num = num
        prev_xp = min_xp
    return tuple((num, title.strip(), xp) for num, title, xp in tier_list)


def level_for_xp(
    total_xp: int,
    *,
    tiers: Optional[Iterable[Tuple[int, str, int]]] = None,
) -> LevelInfo:
    """Compute permanent LevelInfo from cumulative *total_xp*.

    Levels never reset; default multi-year progression continues indefinitely
    beyond Fellow (`24,000 XP`) in `+10,000 XP` Veteran tiers. Custom *tiers*
    passed explicitly retain a bounded cap (`is_max_level=True` on top tier).
    """
    custom_bounded = tiers is not None
    validated = validate_level_tiers(tiers) if custom_bounded else LEVEL_TIERS
    safe_xp = max(0, int(total_xp)) if isinstance(total_xp, int) and not isinstance(total_xp, bool) else 0

    if not custom_bounded and safe_xp >= FELLOW_BASE_XP:
        extra_tiers = (safe_xp - FELLOW_BASE_XP) // FELLOW_STEP_XP
        lvl_num, title, min_xp = _veteran_level_spec(FELLOW_BASE_LEVEL + extra_tiers)
        next_xp = min_xp + FELLOW_STEP_XP
        xp_in_level = safe_xp - min_xp
        xp_for_next = max(0, next_xp - safe_xp)
        pct = min(100.0, max(0.0, (xp_in_level / FELLOW_STEP_XP) * 100.0))
        return LevelInfo(
            level_number=lvl_num,
            title=title,
            min_xp=min_xp,
            next_level_xp=next_xp,
            current_xp=safe_xp,
            xp_in_level=xp_in_level,
            xp_for_next=xp_for_next,
            progress_pct=pct,
            is_max_level=False,
        )

    idx = 0
    for i, (_num, _title, threshold) in enumerate(validated):
        if safe_xp >= threshold:
            idx = i
        else:
            break

    lvl_num, title, min_xp = validated[idx]
    is_top_named = idx == len(validated) - 1
    if is_top_named and custom_bounded:
        next_xp: Optional[int] = None
        xp_in_level = safe_xp - min_xp
        xp_for_next = 0
        pct = 100.0
        is_max = True
    elif not custom_bounded and is_top_named:
        next_xp = FELLOW_BASE_XP + FELLOW_STEP_XP
        span = FELLOW_STEP_XP
        xp_in_level = safe_xp - min_xp
        xp_for_next = max(0, next_xp - safe_xp)
        pct = min(100.0, max(0.0, (xp_in_level / span) * 100.0))
        is_max = False
    else:
        next_xp = validated[idx + 1][2]
        span = max(1, next_xp - min_xp)
        xp_in_level = safe_xp - min_xp
        xp_for_next = max(0, next_xp - safe_xp)
        pct = min(100.0, max(0.0, (xp_in_level / span) * 100.0))
        is_max = False

    return LevelInfo(
        level_number=lvl_num,
        title=title,
        min_xp=min_xp,
        next_level_xp=next_xp,
        current_xp=safe_xp,
        xp_in_level=xp_in_level,
        xp_for_next=xp_for_next,
        progress_pct=pct,
        is_max_level=is_max,
    )


def detect_level_transition(
    xp_before: int,
    xp_after: int,
    *,
    tiers: Optional[Iterable[Tuple[int, str, int]]] = None,
) -> LevelTransition:
    """Compute LevelTransition including every threshold crossed between *xp_before* and *xp_after*."""
    custom_bounded = tiers is not None
    validated = validate_level_tiers(tiers) if custom_bounded else LEVEL_TIERS
    safe_before = max(0, int(xp_before)) if isinstance(xp_before, int) and not isinstance(xp_before, bool) else 0
    safe_after = max(safe_before, int(xp_after)) if isinstance(xp_after, int) and not isinstance(xp_after, bool) else safe_before

    old_info = level_for_xp(safe_before, tiers=tiers)
    new_info = level_for_xp(safe_after, tiers=tiers)

    crossed: List[LevelInfo] = []
    if new_info.level_number > old_info.level_number:
        for num in range(old_info.level_number + 1, new_info.level_number + 1):
            if custom_bounded or num <= len(validated):
                threshold = next((th for lv, _t, th in validated if lv == num), None)
                if threshold is not None:
                    crossed.append(level_for_xp(threshold, tiers=tiers))
            else:
                _vnum, _vt, threshold = _veteran_level_spec(num)
                crossed.append(level_for_xp(threshold))

    return LevelTransition(
        xp_before=safe_before,
        xp_after=safe_after,
        old_level=old_info,
        new_level=new_info,
        crossed_levels=tuple(crossed),
    )
