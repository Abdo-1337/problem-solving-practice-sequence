"""Compact Anki Main Screen (DeckBrowser) Status Widget (Phase 12.4).

Uses Anki's supported ``gui_hooks.deck_browser_will_render_content`` hook
(`content.stats += ...`) and ``gui_hooks.webview_did_receive_js_message`` cleanly,
avoiding fragile monkey-patching or interference with Anki's deck table.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import date
from typing import Any, List, Optional, Tuple

from .diagnostics import log_error
from .gamification.engine import build_journey_snapshot
from .gamification.models import GamificationState
from .gamification.quests import event_local_date, local_today
from .models import Sequence, difficulty_bucket
from .practice_log import PracticeEvent, load_events
from .settings import AddOnSettings, load_settings
from .theme import detect_anki_dark_mode, difficulty_pill_colors, get_tokens


WIDGET_DOM_ID: str = "pss-main-dashboard-widget"
WIDGET_CMD_PREFIX: str = "pss_dash:"


@dataclass(frozen=True)
class DashboardWidgetSummary:
    """Compact status projection rendered inside Anki's main DeckBrowser screen."""

    visible: bool
    has_sequences: bool
    gamification_visuals_enabled: bool
    level_number: int
    level_title: str
    current_xp: int
    xp_to_next: int
    level_progress_pct: float
    is_max_level: bool
    daily_quests_done: int
    daily_quests_total: int
    completed_problems: int
    total_problems: int
    sessions_today: int
    recent_activity_label: str
    focus_label: str
    top_skill_label: str
    easy_done: int = 0
    easy_total: int = 0
    med_done: int = 0
    med_total: int = 0
    hard_done: int = 0
    hard_total: int = 0


def build_dashboard_widget_summary(
    sequences: List[Sequence],
    events: List[PracticeEvent],
    *,
    state: Optional[GamificationState] = None,
    settings: Optional[AddOnSettings] = None,
    today: Optional[date] = None,
    auto_migrate: bool = False,
) -> DashboardWidgetSummary:
    """Build compact summary safely (pure Python, O(N + E), never raises on missing data)."""
    cfg = settings or load_settings()
    if not cfg.show_dashboard_widget:
        return DashboardWidgetSummary(
            visible=False,
            has_sequences=bool(sequences),
            gamification_visuals_enabled=cfg.enable_gamification_feedback,
            level_number=1,
            level_title="Beginner",
            current_xp=0,
            xp_to_next=100,
            level_progress_pct=0.0,
            is_max_level=False,
            daily_quests_done=0,
            daily_quests_total=0,
            completed_problems=0,
            total_problems=0,
            sessions_today=0,
            recent_activity_label="Hidden",
            focus_label="",
            top_skill_label="",
        )

    ref_day = today or local_today()
    snap = build_journey_snapshot(
        sequences,
        events=events,
        state=state,
        today=ref_day,
        auto_migrate=auto_migrate,
    )
    lvl = snap.level

    total_probs = sum(len(s.problems) for s in sequences)
    comp_probs = sum(len(set(s.completed_problem_ids)) for s in sequences)

    practice_evs = [
        ev for ev in events
        if (ev.action or "").strip().lower() in ("repeat", "move_on", "mark_for_later")
    ]
    today_sessions = sum(
        1 for ev in practice_evs if event_local_date(ev.at) == ref_day
    )
    last_ev = practice_evs[-1] if practice_evs else None
    if today_sessions > 0:
        recent_lbl = f"{today_sessions} session{'s' if today_sessions != 1 else ''} today"
        if last_ev and last_ev.problem_title:
            recent_lbl += f" · Last: {last_ev.problem_title}"
    elif last_ev:
        ld = event_local_date(last_ev.at)
        day_txt = ld.isoformat() if ld else "earlier"
        recent_lbl = f"Last: {last_ev.problem_title or last_ev.action} ({day_txt})"
    else:
        recent_lbl = "Ready for first practice session"

    focus_lbl = ""
    for s in sequences:
        if s.status != "completed":
            try:
                cp = s.current_problem()
                focus_lbl = f"{cp.title} ({s.topic})"
            except Exception:
                focus_lbl = f"{s.title} ({s.topic})"
            break
    if not focus_lbl and sequences:
        focus_lbl = "All sequences complete — expand when ready"
    elif not focus_lbl:
        focus_lbl = "Create a sequence to start"

    active_skills = [sp for sp in snap.skills if sp.completed_count > 0 or sp.sessions_count > 0]
    active_skills.sort(key=lambda sp: (sp.evidence_pct, sp.completed_count), reverse=True)
    top_skill_lbl = (
        f"{active_skills[0].node.name} · {active_skills[0].evidence_label}"
        if active_skills
        else "No skills explored yet"
    )

    d_done = sum(1 for q in snap.daily_quests if q.completed)
    d_total = len(snap.daily_quests)

    tier_done = {"Easy": 0, "Medium": 0, "Hard": 0}
    tier_total = {"Easy": 0, "Medium": 0, "Hard": 0}
    for s in sequences:
        done_ids = set(s.completed_problem_ids)
        for p in s.problems:
            b = difficulty_bucket(p.difficulty)
            if b in tier_total:
                tier_total[b] += 1
                if p.id in done_ids:
                    tier_done[b] += 1

    return DashboardWidgetSummary(
        visible=True,
        has_sequences=bool(sequences),
        gamification_visuals_enabled=cfg.enable_gamification_feedback,
        level_number=lvl.level_number,
        level_title=lvl.title,
        current_xp=lvl.current_xp,
        xp_to_next=lvl.xp_for_next,
        level_progress_pct=lvl.progress_pct,
        is_max_level=lvl.is_max_level,
        daily_quests_done=d_done,
        daily_quests_total=d_total,
        completed_problems=comp_probs,
        total_problems=total_probs,
        sessions_today=today_sessions,
        recent_activity_label=recent_lbl,
        focus_label=focus_lbl,
        top_skill_label=top_skill_lbl,
        easy_done=tier_done["Easy"],
        easy_total=tier_total["Easy"],
        med_done=tier_done["Medium"],
        med_total=tier_total["Medium"],
        hard_done=tier_done["Hard"],
        hard_total=tier_total["Hard"],
    )


def render_dashboard_widget_html(
    summary: DashboardWidgetSummary,
    *,
    dark_mode: bool = False,
) -> str:
    """Render compact, native-feeling Rawdah status bar for Anki's DeckBrowser screen."""
    if not summary.visible:
        return ""

    t = get_tokens(dark_mode)
    esc = lambda v: html.escape(str(v), quote=True)

    if summary.gamification_visuals_enabled:
        xp_right = (
            "Career mastery horizon"
            if summary.is_max_level
            else f"{summary.xp_to_next} XP to Lv {summary.level_number + 1}"
        )
        rank_block = (
            f'<div class="pssw-rank-row">'
            f'  <span class="pssw-monogram">PSS</span>'
            f'  <span class="pssw-rank">Lv {summary.level_number} &middot; {esc(summary.level_title)}</span>'
            f'  <span class="pssw-xp">{summary.current_xp:,} XP</span>'
            f'  <span class="pssw-muted">({esc(xp_right)})</span>'
            f'</div>'
            f'<div class="pssw-bar-track"><div class="pssw-bar-fill" style="width:{summary.level_progress_pct:.1f}%;"></div></div>'
        )
        quest_val = (
            f"{summary.daily_quests_done}/{summary.daily_quests_total}"
            if summary.daily_quests_total > 0
            else "0/0"
        )
        quest_stat = (
            f'<span class="pssw-chip"><span class="pssw-clbl">Quests</span> '
            f'<b>{esc(quest_val)}</b></span>'
        )
    else:
        rank_block = (
            f'<div class="pssw-rank-row">'
            f'  <span class="pssw-monogram">PSS</span>'
            f'  <span class="pssw-rank">Problem Solving</span>'
            f'  <span class="pssw-muted">Quiet study mode</span>'
            f'</div>'
        )
        quest_stat = ""

    diff_chips: List[str] = []
    for short_lbl, tier_name, d_cnt, t_cnt in (
        ("E", "Easy", summary.easy_done, summary.easy_total),
        ("M", "Medium", summary.med_done, summary.med_total),
        ("H", "Hard", summary.hard_done, summary.hard_total),
    ):
        db, dbd, dfg = difficulty_pill_colors(tier_name, dark_mode)
        diff_chips.append(
            f'<span style="background:{db};border:1px solid {dbd};color:{dfg};'
            f'border-radius:4px;padding:0 5px;font-size:10px;font-weight:700;'
            f'font-variant-numeric:tabular-nums;">{short_lbl} {d_cnt}/{t_cnt}</span>'
        )
    diff_strip_html = " ".join(diff_chips)

    return f"""
<div id="{WIDGET_DOM_ID}">
<style>
  #{WIDGET_DOM_ID} {{
    max-width: 780px;
    margin: 14px auto 6px auto;
    padding: 11px 15px;
    background: {t.surface_elevated};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 8px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 12px;
    line-height: 1.45;
    text-align: left;
    box-sizing: border-box;
  }}
  #{WIDGET_DOM_ID} .pssw-top {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
  }}
  #{WIDGET_DOM_ID} .pssw-rank-wrap {{ flex: 1; min-width: 260px; }}
  #{WIDGET_DOM_ID} .pssw-rank-row {{
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 6px;
  }}
  #{WIDGET_DOM_ID} .pssw-monogram {{
    background: {t.primary};
    color: {t.primary_text};
    border-radius: 4px;
    padding: 1px 6px;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.06em;
  }}
  #{WIDGET_DOM_ID} .pssw-rank {{ font-size: 12.5px; font-weight: 700; color: {t.text_primary}; white-space: nowrap; }}
  #{WIDGET_DOM_ID} .pssw-xp {{ font-size: 11.5px; font-weight: 700; color: {t.achievement}; white-space: nowrap; font-variant-numeric: tabular-nums; }}
  #{WIDGET_DOM_ID} .pssw-muted {{ color: {t.text_muted}; font-weight: 400; font-size: 11px; white-space: nowrap; }}
  #{WIDGET_DOM_ID} .pssw-bar-track {{
    height: 4px;
    background: {t.progress_track};
    border-radius: 999px;
    overflow: hidden;
  }}
  #{WIDGET_DOM_ID} .pssw-bar-fill {{
    height: 100%;
    background: {t.primary};
    border-radius: 999px;
  }}
  #{WIDGET_DOM_ID} .pssw-metrics {{
    display: flex;
    gap: 7px;
    align-items: center;
    flex-wrap: wrap;
  }}
  #{WIDGET_DOM_ID} .pssw-chip {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    background: {t.bg_primary};
    border: 1px solid {t.border_subtle};
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 11.5px;
    color: {t.text_primary};
    font-variant-numeric: tabular-nums;
  }}
  #{WIDGET_DOM_ID} .pssw-clbl {{
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: {t.text_muted};
    font-weight: 600;
  }}
  #{WIDGET_DOM_ID} .pssw-bottom {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 9px;
    padding-top: 8px;
    border-top: 1px solid {t.border_subtle};
    font-size: 11.5px;
    color: {t.text_secondary};
  }}
  #{WIDGET_DOM_ID} .pssw-links {{
    display: flex;
    gap: 4px;
    flex-wrap: wrap;
  }}
  #{WIDGET_DOM_ID} a.pssw-link {{
    color: {t.primary_accent_text};
    background: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 600;
    text-decoration: none;
    cursor: pointer;
  }}
  #{WIDGET_DOM_ID} a.pssw-link:hover {{
    border-color: {t.border};
    background: {t.bg_primary};
  }}
</style>
  <div class="pssw-top">
    <div class="pssw-rank-wrap">
      {rank_block}
    </div>
    <div class="pssw-metrics">
      <span class="pssw-chip"><span class="pssw-clbl">Solved</span> <b>{summary.completed_problems}/{summary.total_problems}</b> {diff_strip_html}</span>
      {quest_stat}
      <span class="pssw-chip"><span class="pssw-clbl">Focus</span> <b>{esc(summary.top_skill_label)}</b></span>
    </div>
  </div>
  <div class="pssw-bottom">
    <div>
      <span><b>Up Next:</b> {esc(summary.focus_label)}</span>
      &nbsp;&middot;&nbsp;
      <span class="pssw-muted">{esc(summary.recent_activity_label)}</span>
    </div>
    <div class="pssw-links">
      <a class="pssw-link" href="#" onclick="pycmd('{WIDGET_CMD_PREFIX}open_journey'); return false;">My Journey</a>
      <a class="pssw-link" href="#" onclick="pycmd('{WIDGET_CMD_PREFIX}open_sequences'); return false;">My Sequences</a>
      <a class="pssw-link" href="#" onclick="pycmd('{WIDGET_CMD_PREFIX}open_insights'); return false;">Insights</a>
      <a class="pssw-link" href="#" onclick="pycmd('{WIDGET_CMD_PREFIX}open_settings'); return false;">Settings</a>
    </div>
  </div>
</div>
"""


def on_deck_browser_will_render_content(deck_browser: Any, content: Any) -> None:
    """Append the compact Problem Solving status widget cleanly once per DeckBrowser render."""
    try:
        stats_html = getattr(content, "stats", None)
        if not isinstance(stats_html, str):
            return
        if f'id="{WIDGET_DOM_ID}"' in stats_html:
            return  # Guard strictly against duplicate injection

        mw_obj = getattr(deck_browser, "mw", None)
        if mw_obj is None:
            try:
                from aqt import mw as _mw
                mw_obj = _mw
            except ImportError:
                return
        col = getattr(mw_obj, "col", None)
        if col is None:
            return

        from .sync_store import has_collection_sync_api, reconcile_collection_state
        from .ui.insights_dialog import load_collection_sequences

        pairs, _mal = load_collection_sequences(col)
        sequences = [seq for _, seq in pairs]

        if has_collection_sync_api(col):
            rec = reconcile_collection_state(col, sequences, persist=False)
            events = list(rec.events)
            state = rec.state
            settings = load_settings(col=col, portable_override=rec.portable_settings)
        else:
            events = load_events()
            state = None
            settings = load_settings(col=col)

        if not settings.show_dashboard_widget:
            return

        summary = build_dashboard_widget_summary(
            sequences,
            events,
            state=state,
            settings=settings,
            auto_migrate=False,
        )
        widget_html = render_dashboard_widget_html(summary, dark_mode=detect_anki_dark_mode())
        if widget_html:
            content.stats = stats_html + "\n" + widget_html
    except Exception as exc:
        log_error("dashboard_widget.render", "Non-fatal error rendering DeckBrowser widget", exc)


def on_dashboard_js_message(
    handled: Tuple[bool, Any],
    message: str,
    _context: Any,
) -> Tuple[bool, Any]:
    """Handle compact DeckBrowser widget quick-navigation pycmd links."""
    if not isinstance(message, str) or not message.startswith(WIDGET_CMD_PREFIX):
        return handled

    cmd = message[len(WIDGET_CMD_PREFIX):].strip()
    try:
        from aqt import mw as _mw
        from .menu import _open_insights_hub, on_settings

        if cmd == "open_journey":
            _open_insights_hub(_mw, initial_tab=2)
        elif cmd == "open_sequences":
            _open_insights_hub(_mw, initial_tab=1)
        elif cmd == "open_insights":
            _open_insights_hub(_mw, initial_tab=0)
        elif cmd == "open_settings":
            on_settings(_mw)
        return (True, None)
    except Exception as exc:
        log_error("dashboard_widget.cmd", f"Failed dashboard action {cmd!r}", exc)
        return (True, None)


def refresh_main_dashboard_widget(mw: Any = None) -> None:
    """Safely trigger DeckBrowser redraw if on main deck list without forcing state changes."""
    try:
        if mw is None:
            from aqt import mw as _mw
            mw = _mw
        if mw is None or getattr(mw, "col", None) is None:
            return
        if getattr(mw, "state", None) == "deckBrowser":
            db = getattr(mw, "deckBrowser", None)
            if db is not None and callable(getattr(db, "refresh", None)):
                db.refresh()
    except Exception:
        pass
