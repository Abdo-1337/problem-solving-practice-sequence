# Phase 12.4 — Compact Anki Main Screen (DeckBrowser) Status Widget

**Module:** [`problem_solving_sequence/dashboard_widget.py`](../problem_solving_sequence/dashboard_widget.py)  
**Hook Wiring:** [`problem_solving_sequence/__init__.py`](../problem_solving_sequence/__init__.py), [`problem_solving_sequence/reviewer.py`](../problem_solving_sequence/reviewer.py), [`problem_solving_sequence/menu.py`](../problem_solving_sequence/menu.py)

## 1. Design & Anki Integration Contract

- Renders a compact, scoped `#pss-main-dashboard-widget` horizontal status strip cleanly inside Anki's DeckBrowser screen below the deck statistics via Anki's supported `gui_hooks.deck_browser_will_render_content` (`content.stats += widget_html`).
- Routes quick actions (`My Journey`, `My Sequences`, `Insights`, `Settings`) safely through `gui_hooks.webview_did_receive_js_message` using the `pss_dash:` command prefix (`_open_insights_hub`, `on_settings`).
- Strictly guards against duplicate injection by checking `f'id="{WIDGET_DOM_ID}"' in stats_html`.
- Non-fatal fallback (`try/except` logged to `diagnostics.py`) guarantees Anki's native DeckBrowser table and SRS scheduler can never be broken or delayed.

## 2. Content & Adaptive Modes

- **Standard Mode:** Displays current Level & title (`Lv 2 · Apprentice`), total XP + remaining XP to next level, thin progress track, Daily Quests (`done/total`), `Completed` problem fraction, top explored `Skill Focus`, next recommended problem (`Next: ...`), today's session count + last practiced topic, and 4 quick-open links.
- **Quiet Study Mode (`enable_gamification_feedback = False`):** Hides XP, level, and quest counters (`"Quiet study mode"`) while preserving `Completed`, `Skill Focus`, `Next`, and navigation links — never pausing background XP/achievement accounting.
- **Hidden Mode (`show_dashboard_widget = False`):** Injects nothing (`""`).
- **Live Refresh:** Automatically calls `refresh_main_dashboard_widget(mw)` when startup finishes, when Reviewer progression updates a sequence, after post-sync/undo reconciliation, or when settings change.

## 3. Live Visual Evidence

- **Light Mode DeckBrowser:** [`docs/evidence/phase12/01_deck_browser_light.png`](evidence/phase12/01_deck_browser_light.png)
- **Dark Mode DeckBrowser:** [`docs/evidence/phase12/02_deck_browser_dark.png`](evidence/phase12/02_deck_browser_dark.png)
- **Live Post-Review Update:** [`docs/evidence/phase12/13_deck_browser_post_review.png`](evidence/phase12/13_deck_browser_post_review.png)
