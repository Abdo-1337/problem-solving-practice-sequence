"""Rawdah Developer Profile & Stratified Achievements/Records Renderers."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
import html
import json
from typing import Dict, List, Tuple

from ..analytics import render_solved_donut_svg
from ..theme import difficulty_pill_colors, get_tokens, lifecycle_pill_colors
from .levels import LEVEL_TIERS, career_bracket_for_level, _veteran_level_spec
from .models import AchievementDefinition, JourneySnapshot, QuestInstance, UnlockedAchievement


_RANK_STAGE_MEANING: Dict[int, str] = {
    1: "Orienting around structured problem sequences and building steady habits.",
    2: "Establishing foundational pattern fluency across your opening topics.",
    3: "Solving core Easy & Medium problems with clearer independent reasoning.",
    4: "Connecting recurring patterns and verifying edge cases deliberately.",
    5: "Sustaining analytical depth across multi-tier topic tracks.",
    6: "Handling harder variants systematically with strong solo accuracy.",
    7: "Strong independent execution across core Easy → Hard topic tracks.",
    8: "Designing clean multi-pattern solutions across diverse structures.",
    9: "Sustaining multi-month analytical fluency across complex problem suites.",
    10: "Applying high-rigor algorithmic trade-offs over extended study horizons.",
    11: "Deep, durable problem-solving mastery forged across many practice cycles.",
    12: "Long-horizon mastery — advancing into continuous Fellow veteran honors.",
}


def _esc(val: object) -> str:
    return html.escape(str(val))


def _skill_pill_colors(state: str, dark_mode: bool) -> Tuple[str, str, str]:
    t = get_tokens(dark_mode)
    if state == "strong_evidence":
        return (t.success_bg, t.success, t.success)
    if state == "developing":
        return (t.surface_subtle, t.primary_accent_text, t.primary_accent_text)
    if state == "practising":
        return (t.info_bg, t.info, t.info)
    if state == "exploring":
        return (t.achievement_bg, t.achievement, t.achievement)
    return (t.secondary_bg, t.border, t.text_muted)


def _render_rank_crest_svg(level_num: int, bracket: str, dark_mode: bool) -> str:
    """Clean Rawdah emblem crest colored smoothly by Career Bracket."""
    t = get_tokens(dark_mode)
    if level_num >= 10:
        bd, bg, fg = t.achievement, t.achievement_bg, t.achievement
    elif level_num >= 7:
        bd, bg, fg = t.primary, t.surface_subtle, t.primary_accent_text
    elif level_num >= 4:
        bd, bg, fg = t.info, t.info_bg, t.info
    else:
        bd, bg, fg = t.primary_accent_text, t.surface_subtle, t.primary_accent_text
    lbl = f"L{level_num}"
    fs = "11" if level_num >= 10 else "12.5"
    return (
        f'<svg width="44" height="44" viewBox="0 0 44 44" aria-label="{_esc(bracket)} Crest" style="flex:0 0 44px;">'
        f'  <path d="M22 3 L38 9 V22 C38 31.5 31 38 22 41 C13 38 6 31.5 6 22 V9 Z" '
        f'        fill="{bg}" stroke="{bd}" stroke-width="1.6"/>'
        f'  <text x="22" y="26" text-anchor="middle" fill="{fg}" '
        f'        font-family="system-ui, sans-serif" font-size="{fs}" font-weight="800">{lbl}</text>'
        f'</svg>'
    )


def _achievement_svg_icon(category: str, unlocked: bool, dark_mode: bool) -> str:
    """Return a clean inline Rawdah SVG medallion matching category & state."""
    t = get_tokens(dark_mode)
    if not unlocked:
        fg, bg, bd = t.text_muted, t.bg_secondary, t.border
    elif category in ("Difficulty", "Persistence"):
        fg, bg, bd = t.achievement, t.achievement_bg, t.achievement
    elif category in ("Skill Development", "Exploration"):
        fg, bg, bd = t.primary_accent_text, t.surface_subtle, t.primary
    else:
        fg, bg, bd = t.success, t.success_bg, t.success

    cat_l = (category or "").lower()
    if "difficulty" in cat_l:
        glyph = f'<path d="M12 4l6 4v5c0 3.8-2.6 6.7-6 7.8-3.4-1.1-6-4-6-7.8V8l6-4z" fill="none" stroke="{fg}" stroke-width="1.8"/><path d="M9.5 12.2l1.8 1.8 3.5-3.8" fill="none" stroke="{fg}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    elif "persistence" in cat_l:
        glyph = f'<path d="M12 4v4l3 2M12 4a8 8 0 1 0 7.7 10" fill="none" stroke="{fg}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    elif "exploration" in cat_l or "skill" in cat_l:
        glyph = f'<circle cx="12" cy="12" r="3" fill="none" stroke="{fg}" stroke-width="1.8"/><path d="M12 4v3M12 17v3M4 12h3M17 12h3M6.5 6.5l2 2M15.5 15.5l2 2M17.5 6.5l-2 2M8.5 15.5l-2 2" stroke="{fg}" stroke-width="1.6" stroke-linecap="round"/>'
    elif "consistency" in cat_l:
        glyph = f'<rect x="5" y="6" width="14" height="12" rx="2" fill="none" stroke="{fg}" stroke-width="1.8"/><path d="M8 10h2M12 10h4M8 14h4M14 14h2" stroke="{fg}" stroke-width="1.8" stroke-linecap="round"/>'
    else:
        glyph = f'<polygon points="12,4 14.3,9 19.6,9.7 15.7,13.4 16.7,18.8 12,16.1 7.3,18.8 8.3,13.4 4.4,9.7 9.7,9" fill="none" stroke="{fg}" stroke-width="1.7" stroke-linejoin="round"/>'

    return (
        f'<svg width="32" height="32" viewBox="0 0 24 24" aria-hidden="true" '
        f'style="flex:0 0 32px;background:{bg};border:1px solid {bd};border-radius:7px;padding:3px;">'
        f'{glyph}</svg>'
    )


def _render_quest_ledger_rows(
    quests: Tuple[QuestInstance, ...],
    empty_msg: str,
    dark_mode: bool,
) -> str:
    t = get_tokens(dark_mode)
    if not quests:
        return f'<div class="empty-note">{_esc(empty_msg)}</div>'

    rows: List[str] = []
    for q in quests:
        done = q.completed
        status_bg, status_bd, status_fg = lifecycle_pill_colors(
            "completed" if done else "active",
            dark_mode,
        )
        status_lbl = f"✓ +{q.reward_xp} XP" if done else f"+{q.reward_xp} XP"
        bar_col = t.success if done else t.progress
        pct = q.progress_pct
        rows.append(
            f'<div class="quest-row">'
            f'  <div class="quest-top">'
            f'    <span class="quest-title">{_esc(q.title)}</span>'
            f'    <span class="pill" style="background:{status_bg};border-color:{status_bd};color:{status_fg};">{_esc(status_lbl)}</span>'
            f'  </div>'
            f'  <div class="quest-desc">{_esc(q.description)}</div>'
            f'  <div class="quest-prog-row">'
            f'    <div class="bar-track" style="flex:1;height:5px;"><div class="bar-fill" style="width:{pct:.1f}%;background:{bar_col};"></div></div>'
            f'    <span class="mono">{q.current_count}/{q.target_count}</span>'
            f'  </div>'
            f'</div>'
        )
    return "".join(rows)


def _render_level_ladder_rail(current_level_num: int, dark_mode: bool) -> str:
    """Clean multi-year rank ladder grouped by Career Bracket without stripe borders."""
    t = get_tokens(dark_mode)
    rows: List[str] = []
    tiers_to_show: List[Tuple[int, str, int]] = list(LEVEL_TIERS)
    if current_level_num >= 12:
        nxt_num, nxt_title, nxt_xp = _veteran_level_spec(max(13, current_level_num + 1))
        if current_level_num > 12:
            cur_vnum, cur_vt, cur_vxp = _veteran_level_spec(current_level_num)
            tiers_to_show.append((cur_vnum, cur_vt, cur_vxp))
        tiers_to_show.append((nxt_num, nxt_title, nxt_xp))

    last_bracket = ""
    for num, title, min_xp in tiers_to_show:
        bracket = career_bracket_for_level(num)
        if bracket != last_bracket:
            last_bracket = bracket
            rows.append(f'<div class="bracket-sep">{_esc(bracket)}</div>')
        is_current = num == current_level_num
        is_reached = num < current_level_num
        if is_current:
            row_cls = "rank-row is-active"
            badge_bg, badge_fg, badge_bd = t.primary, t.primary_text, t.primary
            right_tag = f'<span class="rank-state" style="color:{t.primary_accent_text};">NOW</span>'
        elif is_reached:
            row_cls = "rank-row is-done"
            badge_bg, badge_fg, badge_bd = t.success_bg, t.success, t.success
            right_tag = f'<span class="rank-state" style="color:{t.success};">✓</span>'
        else:
            row_cls = "rank-row"
            badge_bg, badge_fg, badge_bd = t.bg_primary, t.text_muted, t.border
            right_tag = ""
        rows.append(
            f'<div class="{row_cls}">'
            f'  <div class="rank-left">'
            f'    <span class="rank-dot" style="background:{badge_bg};color:{badge_fg};border-color:{badge_bd};">{num}</span>'
            f'    <span class="rank-title">{_esc(title)}</span>'
            f'  </div>'
            f'  <div class="rank-right">{right_tag}<span class="mono">{min_xp:,} XP</span></div>'
            f'</div>'
        )
    rows.append(
        f'<div style="font-size:10.5px;color:{t.text_muted};padding:6px 4px 1px 4px;">'
        f'Fellow honors continue every +10,000 XP beyond L12 across years.'
        f'</div>'
    )
    return f'<div class="rank-list">{"".join(rows)}</div>'


def _render_solved_and_telemetry_row(snapshot: JourneySnapshot, dark_mode: bool) -> str:
    t = get_tokens(dark_mode)
    diff_map = {lbl: (done, tot) for lbl, done, tot in snapshot.difficulties_summary}
    e_done, e_tot = diff_map.get("Easy", (0, 0))
    m_done, m_tot = diff_map.get("Medium", (0, 0))
    h_done, h_tot = diff_map.get("Hard", (0, 0))
    donut_svg = render_solved_donut_svg(
        e_done, e_tot, m_done, m_tot, h_done, h_tot,
        dark_mode=dark_mode, size=106,
    )

    tier_bars: List[str] = []
    for lbl, done, tot, bar_col in (
        ("Easy", e_done, e_tot, t.success),
        ("Medium", m_done, m_tot, t.warning),
        ("Hard", h_done, h_tot, t.error),
    ):
        pct = (done / tot * 100.0) if tot > 0 else 0.0
        _db, _dbd, dfg = difficulty_pill_colors(lbl, dark_mode)
        tier_bars.append(
            f'<div class="tier-row">'
            f'  <div class="tier-top">'
            f'    <span class="tier-lbl" style="color:{dfg};">{lbl}</span>'
            f'    <span class="mono">{done} / {tot}</span>'
            f'  </div>'
            f'  <div class="bar-track" style="height:6px;background:{t.progress_track};">'
            f'    <div class="bar-fill" style="width:{pct:.1f}%;background:{bar_col};"></div>'
            f'  </div>'
            f'</div>'
        )

    solo_rate_txt = (
        f"{(snapshot.independent_solves_count / snapshot.evaluated_sessions_count * 100.0):.0f}%"
        if snapshot.evaluated_sessions_count > 0
        else "—"
    )
    best_streak_rec = next((r for r in snapshot.personal_records if "Stretch" in r.title or "Day" in r.title), None)
    best_disp = best_streak_rec.value_display if best_streak_rec else f"{snapshot.longest_streak_days}d"

    solved_card = (
        f'<div class="section" style="margin-bottom:0;display:flex;flex-direction:column;justify-content:space-between;">'
        f'  <div class="section-head" style="margin-bottom:8px;">'
        f'    <div class="section-title">Solved Problems</div>'
        f'    <span class="mono">{snapshot.topics_explored_count} topics explored</span>'
        f'  </div>'
        f'  <div class="donut-body">'
        f'    <div class="donut-ring">{donut_svg}</div>'
        f'    <div class="donut-tiers">{"".join(tier_bars)}</div>'
        f'  </div>'
        f'</div>'
    )

    stats_card = (
        f'<div class="section" style="margin-bottom:0;display:flex;flex-direction:column;justify-content:space-between;">'
        f'  <div class="section-head" style="margin-bottom:8px;">'
        f'    <div class="section-title">Practice Snapshot</div>'
        f'    <span class="section-sub">Lifetime verified counts</span>'
        f'  </div>'
        f'  <div class="snap-grid">'
        f'    <div class="snap-cell"><div class="snap-k">Sessions</div><div class="snap-v">{snapshot.total_sessions_count}</div></div>'
        f'    <div class="snap-cell"><div class="snap-k">Active Days</div><div class="snap-v">{snapshot.active_days_count}</div></div>'
        f'    <div class="snap-cell"><div class="snap-k">Solo Rate</div><div class="snap-v">{solo_rate_txt}</div></div>'
        f'    <div class="snap-cell"><div class="snap-k">Best Stretch</div><div class="snap-v">{_esc(best_disp)}</div></div>'
        f'  </div>'
        f'</div>'
    )
    return f'<div class="canvas-top-split">{solved_card}{stats_card}</div>'


def _build_initial_yearly_heatmap_html(
    daily_map: Dict[str, Tuple[int, int]],
    target_year: int,
    t: object,
) -> Tuple[str, int, int]:
    """Build static server-rendered 12-month LeetCode Yearly calendar grid cleanly."""
    jan1 = date(target_year, 1, 1)
    dec31 = date(target_year, 12, 31)
    year_total = 0
    year_active = 0

    month_blocks: List[str] = []
    for month_num in range(1, 13):
        days_in_m = calendar.monthrange(target_year, month_num)[1]
        m_start = date(target_year, month_num, 1)
        # Group into Sunday-start columns for this calendar month (matches LeetCode month blocks cleanly)
        first_wd = (m_start.weekday() + 1) % 7  # Sun=0..Sat=6
        total_slots = first_wd + days_in_m
        num_weeks = (total_slots + 6) // 7
        wk_cols: List[str] = []
        for w in range(num_weeks):
            cells: List[str] = []
            for r in range(7):
                day_idx = w * 7 + r - first_wd + 1
                if 1 <= day_idx <= days_in_m:
                    d_obj = date(target_year, month_num, day_idx)
                    d_str = d_obj.isoformat()
                    sess, comp = daily_map.get(d_str, (0, 0))
                    if sess > 0:
                        year_total += sess
                        year_active += 1
                    lvl = 0 if sess <= 0 else (1 if sess == 1 else (2 if sess <= 3 else (3 if sess <= 5 else 4)))
                    col = t.heat_colors[lvl]  # type: ignore[attr-defined]
                    cells.append(
                        f'<div class="heat-cell" style="background:{col};" '
                        f'title="{d_str}: {sess} session(s), {comp} solved"></div>'
                    )
                else:
                    cells.append('<div class="heat-pad"></div>')
            wk_cols.append(f'<div class="heat-col">{"".join(cells)}</div>')
        month_lbl = calendar.month_abbr[month_num]
        month_blocks.append(
            f'<div class="heat-month">'
            f'  <div class="heat-month-cols">{"".join(wk_cols)}</div>'
            f'  <div class="heat-month-lbl">{month_lbl}</div>'
            f'</div>'
        )
    _ = (jan1, dec31)
    return (f'<div class="heatmap-year-grid">{"".join(month_blocks)}</div>', year_total, year_active)


def _render_profile_heatmap(snapshot: JourneySnapshot, dark_mode: bool) -> str:
    """LeetCode-style Submission Calendar supporting instant Yearly / Monthly toggle & navigation."""
    t = get_tokens(dark_mode)
    daily_map: Dict[str, Tuple[int, int]] = dict(getattr(snapshot, "activity_by_date", {}) or {})
    if not daily_map and snapshot.heatmap_days:
        for ds, _lvl, sess, comp in snapshot.heatmap_days:
            if sess > 0 or comp > 0:
                daily_map[ds] = (int(sess), int(comp))

    # Anchor year/month cleanly on latest heatmap date or today
    if snapshot.heatmap_days:
        anchor_str = snapshot.heatmap_days[-1][0]
    elif daily_map:
        anchor_str = max(daily_map.keys())
    else:
        anchor_str = date.today().isoformat()
    try:
        anchor_date = date.fromisoformat(anchor_str[:10])
    except ValueError:
        anchor_date = date.today()

    year_grid_html, year_total, year_active = _build_initial_yearly_heatmap_html(daily_map, anchor_date.year, t)

    legend_cells_html = "".join(
        f'<span class="heat-cell" style="display:inline-block;background:{c};"></span>'
        for c in t.heat_colors
    )
    heat_json = json.dumps(daily_map, separators=(",", ":"))
    colors_json = json.dumps(list(t.heat_colors))

    return (
        f'<div class="section" style="margin-bottom:0;" aria-label="Practice Activity Calendar">'
        f'  <div class="heat-head">'
        f'    <div>'
        f'      <span class="section-title">Practice Activity</span>'
        f'      <span id="pss-heat-summary" class="section-sub" style="margin-left:8px;">'
        f'        <b>{year_total}</b> session(s) in <b>{anchor_date.year}</b> &middot; {year_active} active day(s)'
        f'      </span>'
        f'    </div>'
        f'    <div class="heat-controls">'
        f'      <div class="heat-nav">'
        f'        <button type="button" class="heat-nav-btn" onclick="window.pssHeatStep(-1)" title="Previous period">&#8249;</button>'
        f'        <span id="pss-heat-period" class="heat-period-lbl">{anchor_date.year}</span>'
        f'        <button type="button" class="heat-nav-btn" onclick="window.pssHeatStep(1)" title="Next period">&#8250;</button>'
        f'      </div>'
        f'      <div class="heat-seg">'
        f'        <button type="button" id="pss-hm-yearly" class="heat-seg-btn active" onclick="window.pssHeatMode(\'yearly\')">Yearly</button>'
        f'        <button type="button" id="pss-hm-monthly" class="heat-seg-btn" onclick="window.pssHeatMode(\'monthly\')">Monthly</button>'
        f'      </div>'
        f'    </div>'
        f'  </div>'
        f'  <div id="pss-heat-mount">{year_grid_html}</div>'
        f'  <div class="heat-footer">'
        f'    <span class="section-sub">Zero missed-day streak penalty &middot; Streak: {snapshot.longest_streak_days}d max</span>'
        f'    <div class="heat-legend"><span>Less</span>{legend_cells_html}<span>More</span></div>'
        f'  </div>'
        f'  <script>'
        f'  (function(){{'
        f'    var data = {heat_json};'
        f'    var colors = {colors_json};'
        f'    var mode = "yearly";'
        f'    var curYear = {anchor_date.year};'
        f'    var curMonth = {anchor_date.month};'
        f'    var mNames = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];'
        f'    var mFull = ["January","February","March","April","May","June","July","August","September","October","November","December"];'
        f'    var wNames = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"];'
        f'    function pad(n){{ return n < 10 ? "0" + n : "" + n; }}'
        f'    function hLvl(s){{ return s <= 0 ? 0 : (s === 1 ? 1 : (s <= 3 ? 2 : (s <= 5 ? 3 : 4))); }}'
        f'    function daysInM(y, m){{ return new Date(y, m, 0).getDate(); }}'
        f'    function render(){{'
        f'      var mount = document.getElementById("pss-heat-mount");'
        f'      var per = document.getElementById("pss-heat-period");'
        f'      var sum = document.getElementById("pss-heat-summary");'
        f'      if (!mount) return;'
        f'      if (mode === "yearly") {{'
        f'        var yTot = 0, yAct = 0, html = "<div class=\\"heatmap-year-grid\\">";'
        f'        for (var m = 1; m <= 12; m++) {{'
        f'          var dim = daysInM(curYear, m);'
        f'          var firstWd = new Date(curYear, m - 1, 1).getDay();'
        f'          var numW = Math.ceil((firstWd + dim) / 7);'
        f'          html += "<div class=\\"heat-month\\"><div class=\\"heat-month-cols\\">";'
        f'          for (var w = 0; w < numW; w++) {{'
        f'            html += "<div class=\\"heat-col\\">";'
        f'            for (var r = 0; r < 7; r++) {{'
        f'              var d = w * 7 + r - firstWd + 1;'
        f'              if (d >= 1 && d <= dim) {{'
        f'                var ds = curYear + "-" + pad(m) + "-" + pad(d);'
        f'                var rec = data[ds] || [0, 0];'
        f'                var s = rec[0] || 0, c = rec[1] || 0;'
        f'                if (s > 0) {{ yTot += s; yAct += 1; }}'
        f'                html += "<div class=\\"heat-cell\\" style=\\"background:" + colors[hLvl(s)] + ";\\" title=\\"" + ds + ": " + s + " session(s), " + c + " solved\\"></div>";'
        f'              }} else {{ html += "<div class=\\"heat-pad\\"></div>"; }}'
        f'            }}'
        f'            html += "</div>";'
        f'          }}'
        f'          html += "</div><div class=\\"heat-month-lbl\\">" + mNames[m - 1] + "</div></div>";'
        f'        }}'
        f'        html += "</div>";'
        f'        mount.innerHTML = html;'
        f'        if (per) per.textContent = "" + curYear;'
        f'        if (sum) sum.innerHTML = "<b>" + yTot + "</b> session(s) in <b>" + curYear + "</b> &middot; " + yAct + " active day(s)";'
        f'      }} else {{'
        f'        var dim = daysInM(curYear, curMonth);'
        f'        var firstWd = new Date(curYear, curMonth - 1, 1).getDay();'
        f'        var mTot = 0, mSol = 0, mAct = 0;'
        f'        var html = "<div class=\\"cal-head-row\\">";'
        f'        for (var i = 0; i < 7; i++) html += "<div class=\\"cal-dow\\">" + wNames[i] + "</div>";'
        f'        html += "</div><div class=\\"cal-grid\\">";'
        f'        for (var e = 0; e < firstWd; e++) html += "<div class=\\"cal-cell empty\\"></div>";'
        f'        for (var d = 1; d <= dim; d++) {{'
        f'          var ds = curYear + "-" + pad(curMonth) + "-" + pad(d);'
        f'          var rec = data[ds] || [0, 0];'
        f'          var s = rec[0] || 0, c = rec[1] || 0;'
        f'          if (s > 0) {{ mTot += s; mSol += c; mAct += 1; }}'
        f'          var lvl = hLvl(s);'
        f'          var cntTag = s > 0 ? ("<span class=\\"cal-cnt\\">" + s + "x</span>") : "";'
        f'          var txtStyle = lvl >= 3 ? "color:#FFFFFF;" : "";'
        f'          html += "<div class=\\"cal-cell\\" style=\\"background:" + colors[lvl] + ";" + txtStyle + "\\" title=\\"" + ds + ": " + s + " session(s), " + c + " solved\\">" +'
        f'                  "<span class=\\"cal-day\\">" + d + "</span>" + cntTag + "</div>";'
        f'        }}'
        f'        html += "</div>";'
        f'        mount.innerHTML = html;'
        f'        var mTitle = mFull[curMonth - 1] + " " + curYear;'
        f'        if (per) per.textContent = mNames[curMonth - 1] + " " + curYear;'
        f'        if (sum) sum.innerHTML = "<b>" + mTot + "</b> session(s) in <b>" + mTitle + "</b> &middot; " + mAct + " active day(s) &middot; " + mSol + " solved";'
        f'      }}'
        f'    }}'
        f'    window.pssHeatMode = function(m) {{'
        f'      mode = (m === "monthly") ? "monthly" : "yearly";'
        f'      var by = document.getElementById("pss-hm-yearly");'
        f'      var bm = document.getElementById("pss-hm-monthly");'
        f'      if (by) by.classList.toggle("active", mode === "yearly");'
        f'      if (bm) bm.classList.toggle("active", mode === "monthly");'
        f'      render();'
        f'    }};'
        f'    window.pssHeatStep = function(delta) {{'
        f'      if (mode === "yearly") {{ curYear += delta; }}'
        f'      else {{'
        f'        curMonth += delta;'
        f'        if (curMonth < 1) {{ curMonth = 12; curYear -= 1; }}'
        f'        if (curMonth > 12) {{ curMonth = 1; curYear += 1; }}'
        f'      }}'
        f'      render();'
        f'    }};'
        f'  }})();'
        f'  </script>'
        f'</div>'
    )


def _base_css(dark_mode: bool, *, reduced_motion: bool = False) -> str:
    t = get_tokens(dark_mode)
    motion_css = "transition: none !important; animation: none !important;" if reduced_motion else ""
    return f"""
  * {{ box-sizing: border-box; {motion_css} }}
  body {{
    margin: 0;
    padding: 12px 16px 20px 16px;
    background: {t.bg_primary};
    color: {t.text_primary};
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    line-height: 1.46;
    font-size: 12.8px;
  }}
  .slim-top {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 10px;
    padding-bottom: 6px;
    border-bottom: 1px solid {t.border};
  }}
  .slim-title {{ font-size: 15px; font-weight: 700; color: {t.text_primary}; margin: 0; }}
  .slim-sub {{ font-size: 11.5px; color: {t.text_muted}; }}
  .eyebrow {{
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: {t.primary_accent_text};
    margin-bottom: 4px;
  }}
  .profile-layout {{
    display: grid;
    grid-template-columns: 300px minmax(0, 1fr);
    gap: 12px;
    align-items: start;
  }}
  .rail-col, .canvas-col {{
    display: flex;
    flex-direction: column;
    gap: 12px;
  }}
  .identity-card {{
    background: {t.surface_elevated};
    border: 1px solid {t.border};
    border-radius: 7px;
    padding: 13px 14px;
  }}
  .id-row {{ display: flex; align-items: center; gap: 11px; margin-bottom: 8px; }}
  .bracket-tag {{
    display: inline-block; padding: 1px 7px; border-radius: 999px;
    background: {t.surface_subtle}; color: {t.primary_accent_text};
    font-size: 10px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase;
    margin-bottom: 3px;
  }}
  .level-name {{ font-size: 15px; font-weight: 700; color: {t.text_primary}; line-height: 1.2; }}
  .rank-sub {{ font-size: 11.3px; color: {t.text_secondary}; margin-top: 2px; }}
  .xp-readout {{
    display: inline-block; margin-top: 2px;
    font-size: 12px; font-weight: 700; color: {t.achievement};
    font-variant-numeric: tabular-nums;
  }}
  .bar-track {{
    height: 6px;
    background: {t.progress_track};
    border-radius: 999px;
    overflow: hidden;
  }}
  .bar-fill {{ height: 100%; border-radius: 999px; }}
  .level-meta {{
    display: flex; justify-content: space-between; gap: 8px;
    font-size: 11px; color: {t.text_muted}; margin-top: 5px;
  }}
  .rank-list {{ display: flex; flex-direction: column; gap: 2px; margin-top: 2px; }}
  .bracket-sep {{
    font-size: 9.5px; font-weight: 700; letter-spacing: 0.07em; text-transform: uppercase;
    color: {t.text_muted}; padding: 5px 4px 2px 4px;
  }}
  .rank-row {{
    display: flex; justify-content: space-between; align-items: center; gap: 8px;
    padding: 4px 7px; border-radius: 5px; font-size: 11.5px;
    border: 1px solid transparent;
  }}
  .rank-row.is-active {{
    background: {t.surface_subtle};
    border-color: {t.border};
  }}
  .rank-dot {{
    width: 20px; height: 20px; border-radius: 999px; border: 1px solid;
    display: inline-flex; align-items: center; justify-content: center;
    font-size: 9.5px; font-weight: 800; flex: 0 0 20px;
  }}
  .rank-left {{ display: flex; align-items: center; gap: 7px; min-width: 0; }}
  .rank-title {{ font-weight: 600; color: {t.text_primary}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .rank-right {{ display: flex; align-items: center; gap: 5px; white-space: nowrap; }}
  .rank-state {{ font-size: 9.5px; font-weight: 700; }}
  .canvas-top-split {{
    display: grid;
    grid-template-columns: minmax(250px, 1.15fr) minmax(220px, 0.85fr);
    gap: 12px;
    align-items: stretch;
  }}
  .snap-grid {{
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px;
  }}
  .snap-cell {{
    background: {t.bg_primary}; border: 1px solid {t.border_subtle}; border-radius: 5px;
    padding: 7px 9px;
  }}
  .snap-k {{ font-size: 10px; font-weight: 700; text-transform: uppercase; color: {t.text_muted}; letter-spacing: 0.04em; }}
  .snap-v {{ font-size: 16px; font-weight: 700; color: {t.text_primary}; font-variant-numeric: tabular-nums; margin-top: 1px; }}
  .donut-body {{
    display: flex; align-items: center; gap: 14px; padding: 2px 0;
  }}
  .donut-ring {{ flex: 0 0 auto; }}
  .donut-tiers {{ flex: 1; display: flex; flex-direction: column; gap: 8px; }}
  .tier-top {{ display: flex; justify-content: space-between; font-size: 11.5px; margin-bottom: 3px; }}
  .tier-lbl {{ font-weight: 700; }}
  .section {{
    background: {t.surface_elevated};
    border: 1px solid {t.border};
    border-radius: 7px;
    padding: 11px 14px;
    margin-bottom: 12px;
  }}
  .section-head {{
    display: flex; justify-content: space-between; align-items: baseline; gap: 10px;
    margin-bottom: 9px; padding-bottom: 6px; border-bottom: 1px solid {t.border};
  }}
  .section-title {{ font-size: 13px; font-weight: 700; color: {t.text_primary}; margin: 0; }}
  .section-sub {{ font-size: 11px; color: {t.text_muted}; }}
  .heat-head {{
    display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap;
    margin-bottom: 10px; padding-bottom: 7px; border-bottom: 1px solid {t.border_subtle};
  }}
  .heat-controls {{ display: flex; align-items: center; gap: 8px; }}
  .heat-nav {{
    display: inline-flex; align-items: center; gap: 3px;
    border: 1px solid {t.border}; border-radius: 5px; background: {t.bg_primary}; padding: 1px 4px;
  }}
  .heat-nav-btn {{
    border: none; background: transparent; color: {t.text_secondary};
    font-size: 14px; line-height: 1; padding: 2px 5px; cursor: pointer;
  }}
  .heat-nav-btn:hover {{ color: {t.primary_accent_text}; }}
  .heat-period-lbl {{
    font-size: 11px; font-weight: 700; color: {t.text_primary};
    min-width: 44px; text-align: center; font-variant-numeric: tabular-nums;
  }}
  .heat-seg {{
    display: inline-flex; border: 1px solid {t.border}; border-radius: 5px; overflow: hidden;
  }}
  .heat-seg-btn {{
    border: none; background: {t.bg_primary}; color: {t.text_secondary};
    font-size: 11px; font-weight: 600; padding: 3px 9px; cursor: pointer;
  }}
  .heat-seg-btn.active {{
    background: {t.primary}; color: {t.primary_text};
  }}
  .heatmap-year-grid {{
    display: flex; justify-content: space-between; align-items: flex-start; gap: 6px; overflow-x: auto; padding: 2px 0;
  }}
  .heat-month {{ display: flex; flex-direction: column; align-items: center; gap: 5px; }}
  .heat-month-cols {{ display: flex; gap: 2px; }}
  .heat-month-lbl {{ font-size: 10px; color: {t.text_muted}; }}
  .heat-col {{ display: flex; flex-direction: column; gap: 2px; }}
  .heat-cell {{
    width: 9.5px; height: 9.5px; border-radius: 2px; border: 1px solid {t.heat_cell_border};
  }}
  .heat-pad {{ width: 9.5px; height: 9.5px; }}
  .cal-head-row {{
    display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; margin-bottom: 4px;
  }}
  .cal-dow {{ font-size: 10px; font-weight: 700; color: {t.text_muted}; text-align: center; text-transform: uppercase; }}
  .cal-grid {{
    display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px;
  }}
  .cal-cell {{
    height: 34px; border-radius: 5px; border: 1px solid {t.heat_cell_border};
    padding: 3px 6px; display: flex; justify-content: space-between; align-items: flex-start;
    font-size: 11px; font-variant-numeric: tabular-nums;
  }}
  .cal-cell.empty {{ background: transparent; border-color: transparent; }}
  .cal-day {{ font-weight: 600; }}
  .cal-cnt {{ font-size: 9.5px; font-weight: 700; opacity: 0.9; }}
  .heat-footer {{
    display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-top: 8px;
  }}
  .heat-legend {{ display: flex; align-items: center; gap: 3px; font-size: 10.5px; color: {t.text_muted}; }}
  .quest-board {{
    display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
    border: 1px solid {t.border}; border-radius: 7px;
    background: {t.surface_elevated}; overflow: hidden;
  }}
  .quest-col {{ padding: 10px 12px; border-right: 1px solid {t.border}; }}
  .quest-col:last-child {{ border-right: none; }}
  .quest-col-head {{
    font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em;
    color: {t.primary_accent_text}; padding-bottom: 6px; margin-bottom: 6px;
    border-bottom: 1px solid {t.border}; display: flex; justify-content: space-between;
  }}
  .quest-row {{ padding: 6px 0; border-bottom: 1px solid {t.border_subtle}; }}
  .quest-row:last-child {{ border-bottom: none; padding-bottom: 0; }}
  .quest-top {{ display: flex; justify-content: space-between; align-items: baseline; gap: 6px; margin-bottom: 2px; }}
  .quest-title {{ font-size: 12px; font-weight: 700; color: {t.text_primary}; }}
  .quest-desc {{ font-size: 11.2px; color: {t.text_secondary}; margin-bottom: 5px; }}
  .quest-prog-row {{ display: flex; align-items: center; gap: 8px; }}
  .two-col {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }}
  .pill {{
    display: inline-block; padding: 1px 7px; border: 1px solid; border-radius: 999px;
    font-size: 10.5px; font-weight: 600; white-space: nowrap;
  }}
  .mono {{ font-variant-numeric: tabular-nums; color: {t.text_muted}; font-size: 11px; font-weight: 600; }}
  .ledger-row {{
    display: flex; justify-content: space-between; align-items: center; gap: 10px;
    padding: 5.5px 0; border-bottom: 1px solid {t.border_subtle}; font-size: 11.8px;
  }}
  .ledger-row:last-child {{ border-bottom: none; }}
  .tx-amt {{ font-weight: 700; color: {t.primary_accent_text}; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  .strip-block {{
    background: {t.surface_elevated}; border: 1px solid {t.border}; border-radius: 7px;
    overflow: hidden; margin-bottom: 12px;
  }}
  .strip-head {{
    display: flex; justify-content: space-between; align-items: baseline; gap: 12px;
    padding: 8px 14px; border-bottom: 1px solid {t.border}; background: {t.bg_secondary};
  }}
  .strip-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  .metric-cell {{ padding: 9px 12px; border-right: 1px solid {t.border}; border-bottom: 1px solid {t.border}; }}
  .metric-cell:nth-child(3n) {{ border-right: none; }}
  .strip-grid .metric-cell:nth-child(n+4) {{ border-bottom: none; }}
  .record-lbl {{ font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: {t.text_muted}; }}
  .record-val {{ font-size: 15.5px; font-weight: 700; color: {t.text_primary}; margin: 2px 0; font-variant-numeric: tabular-nums; }}
  .record-sub {{ font-size: 11px; color: {t.text_muted}; }}
  .filter-bar {{ display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 12px; }}
  .ach-fbtn {{
    padding: 5px 11px; border-radius: 999px; border: 1px solid {t.border};
    background: {t.surface_elevated}; color: {t.text_secondary}; font-size: 11.5px; font-weight: 600; cursor: pointer;
  }}
  .ach-fbtn:hover {{ border-color: {t.primary_accent_text}; color: {t.text_primary}; }}
  .ach-fbtn.active {{ background: {t.primary}; border-color: {t.primary}; color: {t.primary_text}; }}
  .ach-grid {{
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); border-top: 1px solid {t.border};
  }}
  .ach-card {{
    display: flex; gap: 11px; align-items: flex-start;
    padding: 10px 12px; border-bottom: 1px solid {t.border}; border-right: 1px solid {t.border};
  }}
  .ach-card:nth-child(2n) {{ border-right: none; }}
  .ach-locked {{ opacity: 0.85; }}
  .empty-note {{ color: {t.text_muted}; font-size: 12px; padding: 6px 0; }}
  @media (prefers-reduced-motion: reduce) {{ * {{ transition: none !important; animation: none !important; }} }}
  @media (max-width: 920px) {{
    .profile-layout, .canvas-top-split, .quest-board, .two-col, .strip-grid, .ach-grid {{ grid-template-columns: 1fr; }}
    .quest-col, .metric-cell, .ach-card {{ border-right: none; }}
  }}
"""


def render_journey_html(
    snapshot: JourneySnapshot,
    *,
    dark_mode: bool = False,
    reduced_motion: bool = False,
) -> str:
    """Render Developer Player Profile HTML (Crest + Multi-Year Rank Path + Yearly/Monthly Heatmap)."""
    t = get_tokens(dark_mode)
    lvl = snapshot.level
    bracket = career_bracket_for_level(lvl.level_number)
    rank_meaning = _RANK_STAGE_MEANING.get(
        lvl.level_number,
        "Long-horizon Fellow engineering fluency with continuous multi-year progression.",
    )
    lvl_right = "Career mastery" if lvl.is_max_level else f"{lvl.xp_for_next:,} XP to Lv {lvl.level_number + 1}"
    crest_svg = _render_rank_crest_svg(lvl.level_number, bracket, dark_mode)

    active_skills = [sp for sp in snapshot.skills if sp.completed_count > 0 or sp.sessions_count > 0]
    active_skills.sort(key=lambda sp: (sp.evidence_pct, sp.completed_count, sp.sessions_count), reverse=True)
    if active_skills:
        skills_html = "".join(
            f'<div style="margin-bottom:7px;">'
            f'  <div style="display:flex;justify-content:space-between;font-size:11.5px;margin-bottom:2px;">'
            f'    <b>{_esc(sp.node.name)}</b>'
            f'    <span style="color:{_skill_pill_colors(sp.evidence_state, dark_mode)[2]};font-weight:600;">{_esc(sp.evidence_label)} ({sp.evidence_pct}%)</span>'
            f'  </div>'
            f'  <div class="bar-track" style="height:5px;"><div class="bar-fill" style="width:{sp.evidence_pct}%;background:{_skill_pill_colors(sp.evidence_state, dark_mode)[2]};"></div></div>'
            f'</div>'
            for sp in active_skills[:5]
        )
    else:
        skills_html = '<div class="empty-note">Complete or practice a problem to start building Skill Tree evidence.</div>'

    if snapshot.recent_transactions:
        hist_tag = f" <span class='pill' style='font-size:9.5px;padding:0 5px;color:{t.text_muted};border-color:{t.border};'>Historical</span>"
        tx_html = "".join(
            f'<div class="ledger-row">'
            f'  <div>{_esc(tx.label)}{hist_tag if tx.is_historical else ""}'
            f'    <div style="font-size:10.5px;color:{t.text_muted};">{_esc(tx.awarded_at[:10]) if tx.awarded_at else ""}</div>'
            f'  </div>'
            f'  <span class="tx-amt">+{tx.amount} XP</span>'
            f'</div>'
            for tx in snapshot.recent_transactions[:7]
        )
    else:
        tx_html = '<div class="empty-note">No XP earned yet. Every reward explains what learning action earned it.</div>'

    if snapshot.unlocked_achievements:
        recent_achs = list(reversed(snapshot.unlocked_achievements[-4:]))
        ach_html = "".join(
            f'<div class="ledger-row">'
            f'  <div><strong>{_esc(a.title)}</strong> <span style="color:{t.text_muted};">— {_esc(a.unlock_reason)}</span></div>'
            f'  <span class="pill" style="background:{t.achievement_bg};border-color:{t.achievement};color:{t.achievement};">{_esc((a.unlocked_at or "")[:10] or a.category)}</span>'
            f'</div>'
            for a in recent_achs
        )
    else:
        ach_html = '<div class="empty-note">Complete sequence milestones to unlock permanent achievements.</div>'

    daily_html = _render_quest_ledger_rows(snapshot.daily_quests, "Add or expand an incomplete sequence to unlock today's quests.", dark_mode)
    weekly_html = _render_quest_ledger_rows(snapshot.weekly_quests, "Weekly challenges appear automatically whenever incomplete problems remain.", dark_mode)
    special_html = _render_quest_ledger_rows(snapshot.special_challenges, "Create multi-problem topic sequences to unlock pattern challenges.", dark_mode)

    mig_note = ""
    if snapshot.state.migrated_from_version:
        hist_cnt = len([tx for tx in snapshot.state.transactions if tx.is_historical])
        mig_note = f'<div style="font-size:10.5px;color:{t.text_muted};margin-top:6px;">Migrated v{_esc(snapshot.state.migrated_from_version)} · {hist_cnt} historical credit(s)</div>'

    ladder_html = _render_level_ladder_rail(lvl.level_number, dark_mode)
    top_stats_html = _render_solved_and_telemetry_row(snapshot, dark_mode)
    heatmap_html = _render_profile_heatmap(snapshot, dark_mode)

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>{_base_css(dark_mode, reduced_motion=reduced_motion)}</style>
</head>
<body>
  <div class="slim-top">
    <h1 class="slim-title">My Problem-Solving Journey</h1>
    <div class="slim-sub">Multi-year Career Progression · Anti-farming XP · SRS intervals remain 100% independent</div>
  </div>

  <div class="profile-layout">
    <div class="rail-col">
      <div class="identity-card">
        <div class="id-row">
          {crest_svg}
          <div>
            <span class="bracket-tag">{_esc(bracket)}</span>
            <div class="level-name">Level {lvl.level_number} · {_esc(lvl.title)}</div>
            <div class="xp-readout">{lvl.current_xp:,} XP</div>
          </div>
        </div>
        <div class="rank-sub" style="margin-bottom:8px;">{_esc(rank_meaning)}</div>
        <div class="bar-track"><div class="bar-fill" style="width:{lvl.progress_pct:.1f}%;background:{t.primary};"></div></div>
        <div class="level-meta">
          <span>{lvl.progress_pct:.0f}% to next</span>
          <span>{_esc(lvl_right)}</span>
        </div>
        {mig_note}
      </div>

      <div class="section" style="margin-bottom:0;">
        <div class="section-head" style="margin-bottom:4px;">
          <div class="section-title">Permanent Rank Path</div>
          <span class="mono">L1–L12+ Horizon</span>
        </div>
        {ladder_html}
      </div>

      <div class="section" style="margin-bottom:0;">
        <div class="section-head" style="margin-bottom:8px;">
          <div class="section-title">Top Skills</div>
          <span class="mono">{len(active_skills)} active</span>
        </div>
        {skills_html}
      </div>
    </div>

    <div class="canvas-col">
      {top_stats_html}
      {heatmap_html}

      <div class="quest-board">
        <div class="quest-col">
          <div class="quest-col-head"><span>Daily Quests</span><span>{len(snapshot.daily_quests)}</span></div>
          {daily_html}
        </div>
        <div class="quest-col">
          <div class="quest-col-head"><span>Weekly Focus</span><span>{len(snapshot.weekly_quests)}</span></div>
          {weekly_html}
        </div>
        <div class="quest-col">
          <div class="quest-col-head"><span>Pattern Challenges</span><span>{len(snapshot.special_challenges)}</span></div>
          {special_html}
        </div>
      </div>

      <div class="two-col">
        <div class="section" style="margin-bottom:0;">
          <div class="section-head">
            <div class="section-title">Why XP Was Earned (XP Chronicle)</div>
            <div class="section-sub">{len(snapshot.state.transactions)} entries</div>
          </div>
          {tx_html}
        </div>
        <div class="section" style="margin-bottom:0;">
          <div class="section-head">
            <div class="section-title">Recent Milestones</div>
            <div class="section-sub">{len(snapshot.unlocked_achievements)} unlocked · {len(snapshot.completed_quests)} quests</div>
          </div>
          {ach_html}
        </div>
      </div>
    </div>
  </div>
</body>
</html>"""


def _render_unlocked_card(a: UnlockedAchievement, dark_mode: bool) -> str:
    t = get_tokens(dark_mode)
    date_str = (a.unlocked_at or "")[:10]
    date_pill = f"Unlocked {date_str}" if date_str else "Unlocked"
    hist_pill = (
        f' <span class="pill" style="background:{t.bg_secondary};border-color:{t.border};color:{t.text_muted};font-size:9.5px;">Historical</span>'
        if a.is_historical
        else ""
    )
    icon_svg = _achievement_svg_icon(a.category, True, dark_mode)
    return (
        f'<div class="ach-card ach-unlocked" data-group="unlocked">'
        f'  {icon_svg}'
        f'  <div style="flex:1;min-width:0;">'
        f'    <div style="display:flex;justify-content:space-between;align-items:baseline;gap:6px;margin-bottom:2px;">'
        f'      <strong style="font-size:12.8px;">{_esc(a.title)}</strong>'
        f'      <span class="pill" style="background:{t.achievement_bg};border-color:{t.achievement};color:{t.achievement};">{_esc(a.category)}</span>'
        f'    </div>'
        f'    <div style="font-size:11.6px;color:{t.text_secondary};margin-bottom:3px;">{_esc(a.description)}</div>'
        f'    <div style="font-size:10.8px;color:{t.text_muted};"><b style="color:{t.success};">{_esc(date_pill)}</b> · {_esc(a.unlock_reason)}{hist_pill}</div>'
        f'  </div>'
        f'</div>'
    )


def _render_locked_card(
    a: AchievementDefinition,
    prog_entry: object,
    dark_mode: bool,
    *,
    group_tag: str,
) -> str:
    t = get_tokens(dark_mode)
    prog_html = ""
    if prog_entry is not None:
        cur_val, tgt_val, prog_lbl = prog_entry  # type: ignore[misc]
        tgt_safe = max(1, int(tgt_val))
        pct = min(100.0, max(0.0, (int(cur_val) / tgt_safe) * 100.0))
        bar_col = t.primary if group_tag == "in_progress" else t.border
        prog_html = (
            f'<div style="display:flex;align-items:center;gap:8px;margin-top:5px;">'
            f'  <div class="bar-track" style="flex:1;height:5px;"><div class="bar-fill" style="width:{pct:.1f}%;background:{bar_col};"></div></div>'
            f'  <span class="mono">{_esc(prog_lbl or f"{cur_val}/{tgt_safe}")}</span>'
            f'</div>'
        )
    icon_svg = _achievement_svg_icon(a.category, False, dark_mode)
    cls_extra = "ach-prog" if group_tag == "in_progress" else "ach-locked"
    return (
        f'<div class="ach-card {cls_extra}" data-group="{group_tag}">'
        f'  {icon_svg}'
        f'  <div style="flex:1;min-width:0;">'
        f'    <div style="display:flex;justify-content:space-between;align-items:baseline;gap:6px;margin-bottom:2px;">'
        f'      <strong style="font-size:12.5px;">{_esc(a.title)}</strong>'
        f'      <span class="pill" style="background:{t.secondary_bg};border-color:{t.border};color:{t.text_muted};">{_esc(a.category)}</span>'
        f'    </div>'
        f'    <div style="font-size:11.6px;color:{t.text_muted};">{_esc(a.description)}</div>'
        f'    {prog_html}'
        f'  </div>'
        f'</div>'
    )


def render_achievements_and_records_html(
    snapshot: JourneySnapshot,
    *,
    dark_mode: bool = False,
    reduced_motion: bool = False,
) -> str:
    """Render Stratified Achievements (Unlocked, In Progress, Locked) + Personal Records."""
    rec_cells = "".join(
        f'<div class="metric-cell">'
        f'  <div class="record-lbl">{_esc(r.title)}</div>'
        f'  <div class="record-val">{_esc(r.value_display)}</div>'
        f'  <div class="record-sub">{_esc(r.detail)}</div>'
        f'</div>'
        for r in snapshot.personal_records
    )

    unlocked_list = list(reversed(snapshot.unlocked_achievements))
    prog_map = getattr(snapshot, "locked_achievement_progress", {}) or {}
    in_prog_pairs: List[Tuple[float, AchievementDefinition, object]] = []
    locked_only: List[Tuple[AchievementDefinition, object]] = []
    for a in snapshot.locked_achievements:
        entry = prog_map.get(a.achievement_id)
        if entry is not None and int(entry[0]) > 0:
            pct = float(entry[0]) / max(1, int(entry[1]))
            in_prog_pairs.append((pct, a, entry))
        else:
            locked_only.append((a, entry))
    in_prog_pairs.sort(key=lambda x: x[0], reverse=True)

    unlocked_body = (
        f'<div class="ach-grid">{"".join(_render_unlocked_card(a, dark_mode) for a in unlocked_list)}</div>'
        if unlocked_list
        else '<div class="empty-note" style="padding:10px 0;">No achievements unlocked yet. Practice sequences steadily to unlock your first milestones.</div>'
    )
    in_prog_section = ""
    if in_prog_pairs:
        ip_cards = "".join(_render_locked_card(a, e, dark_mode, group_tag="in_progress") for _, a, e in in_prog_pairs)
        in_prog_section = (
            f'<div id="ach-sec-progress" class="section" style="padding-bottom:2px;">'
            f'  <div class="section-head" style="margin-bottom:0;">'
            f'    <div class="section-title">In Progress — Closest Milestones ({len(in_prog_pairs)})</div>'
            f'    <div class="section-sub">Active progress underway</div>'
            f'  </div>'
            f'  <div class="ach-grid">{ip_cards}</div>'
            f'</div>'
        )

    locked_cards = "".join(_render_locked_card(a, e, dark_mode, group_tag="locked") for a, e in locked_only)
    locked_body = (
        f'<div class="ach-grid">{locked_cards}</div>'
        if locked_only
        else '<div class="empty-note" style="padding:10px 0;">Every milestone has either been unlocked or is already in progress above.</div>'
    )

    total_count = len(unlocked_list) + len(snapshot.locked_achievements)

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>{_base_css(dark_mode, reduced_motion=reduced_motion)}</style>
</head>
<body>
  <div class="slim-top">
    <h1 class="slim-title">Achievements &amp; Personal Records</h1>
    <div class="slim-sub">Permanent self-benchmarked milestones ({len(unlocked_list)} / {total_count} unlocked) — zero fake rarity or leaderboards</div>
  </div>

  <div class="strip-block">
    <div class="strip-head">
      <div class="section-title">Personal Records</div>
      <div class="section-sub">Verified collection &amp; practice benchmarks</div>
    </div>
    <div class="strip-grid">{rec_cells}</div>
  </div>

  <div class="filter-bar">
    <button type="button" class="ach-fbtn active" onclick="window.pssAchFilter('all', this)">All ({total_count})</button>
    <button type="button" class="ach-fbtn" onclick="window.pssAchFilter('unlocked', this)">Unlocked ({len(unlocked_list)})</button>
    <button type="button" class="ach-fbtn" onclick="window.pssAchFilter('in_progress', this)">In Progress ({len(in_prog_pairs)})</button>
    <button type="button" class="ach-fbtn" onclick="window.pssAchFilter('locked', this)">Milestones Ahead ({len(locked_only)})</button>
  </div>

  <div id="ach-sec-unlocked" class="section" style="padding-bottom:2px;">
    <div class="section-head" style="margin-bottom:0;">
      <div class="section-title">Unlocked Achievements ({len(unlocked_list)})</div>
      <div class="section-sub">Permanent once earned</div>
    </div>
    {unlocked_body}
  </div>

  {in_prog_section}

  <div id="ach-sec-locked" class="section" style="padding-bottom:2px;">
    <div class="section-head" style="margin-bottom:0;">
      <div class="section-title">Milestones Ahead ({len(locked_only)})</div>
      <div class="section-sub">Soft guidance — never locks any sequence</div>
    </div>
    {locked_body}
  </div>

  <script>
  window.pssAchFilter = function(mode, btn) {{
    document.querySelectorAll('.ach-fbtn').forEach(function(b) {{ b.classList.remove('active'); }});
    if (btn) btn.classList.add('active');
    var su = document.getElementById('ach-sec-unlocked');
    var sp = document.getElementById('ach-sec-progress');
    var sl = document.getElementById('ach-sec-locked');
    if (su) su.style.display = (mode === 'all' || mode === 'unlocked') ? 'block' : 'none';
    if (sp) sp.style.display = (mode === 'all' || mode === 'in_progress') ? 'block' : 'none';
    if (sl) sl.style.display = (mode === 'all' || mode === 'locked') ? 'block' : 'none';
  }};
  </script>
</body>
</html>"""
