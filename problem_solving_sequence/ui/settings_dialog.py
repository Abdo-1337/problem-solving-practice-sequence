"""Professional Add-on Settings & Data Management Dialog (Phase 12.7)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Optional

from ..settings import (
    AddOnSettings,
    export_all_user_data,
    import_user_data_bundle,
    load_settings,
    save_settings,
)
from ..sync_store import (
    ensure_internal_cards_suspended,
    has_collection_sync_api,
    reconcile_collection_state,
    reset_synced_gamification_progress,
    verify_collection_sync_integrity,
)
from ..theme import detect_anki_dark_mode, get_tokens, qt_dialog_stylesheet


def _import_qt():
    try:
        from aqt.qt import (
            QCheckBox,
            QComboBox,
            QDialog,
            QFileDialog,
            QFormLayout,
            QFrame,
            QHBoxLayout,
            QLabel,
            QMessageBox,
            QPushButton,
            QTabWidget,
            QVBoxLayout,
            QWidget,
        )
        from aqt.utils import showInfo, tooltip
        import aqt as _aqt

        def _safe_tooltip(msg: str) -> None:
            if getattr(_aqt, "mw", None) is not None:
                tooltip(msg)

        def _safe_info(msg: str, parent_widget: Any = None) -> None:
            if getattr(_aqt, "mw", None) is not None:
                showInfo(msg)
            elif parent_widget is not None:
                QMessageBox.information(parent_widget, "Problem Solving", msg)

        return True, dict(locals())
    except ImportError as e:
        return False, str(e)


def make_settings_dialog_class():
    """Construct and return SettingsDialog (requires aqt.qt)."""
    can_import, qt_or_err = _import_qt()
    if not can_import:
        raise RuntimeError(f"make_settings_dialog_class requires aqt.qt: {qt_or_err}")

    QCheckBox = qt_or_err["QCheckBox"]
    QComboBox = qt_or_err["QComboBox"]
    QDialog = qt_or_err["QDialog"]
    QFileDialog = qt_or_err["QFileDialog"]
    QFormLayout = qt_or_err["QFormLayout"]
    QFrame = qt_or_err["QFrame"]
    QHBoxLayout = qt_or_err["QHBoxLayout"]
    QLabel = qt_or_err["QLabel"]
    QMessageBox = qt_or_err["QMessageBox"]
    QPushButton = qt_or_err["QPushButton"]
    QTabWidget = qt_or_err["QTabWidget"]
    QVBoxLayout = qt_or_err["QVBoxLayout"]
    QWidget = qt_or_err["QWidget"]
    showInfo = qt_or_err["_safe_info"]
    tooltip = qt_or_err["_safe_tooltip"]

    class SettingsDialog(QDialog):
        """Organized 4-tab Settings, AnkiWeb Sync Inspection, Backup & Reset Dialog."""

        def __init__(
            self,
            mw: Any,
            parent: Any = None,
            on_changed: Optional[Callable[[], None]] = None,
        ):
            qt_parent = parent if isinstance(parent, QWidget) else (mw if isinstance(mw, QWidget) else None)
            super().__init__(qt_parent)
            self._mw = mw
            self._col = getattr(mw, "col", None) if mw is not None else None
            self._on_changed = on_changed
            self._settings = load_settings(col=self._col)
            self._dark_mode = detect_anki_dark_mode()
            self.setWindowTitle("Problem Solving — Settings & Data")
            self.resize(660, 480)
            self.setStyleSheet(qt_dialog_stylesheet(self._dark_mode))
            self._build_ui()
            self._populate_from_settings()
            self._refresh_sync_status()

        def _build_ui(self) -> None:
            t = get_tokens(self._dark_mode)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 10)
            layout.setSpacing(8)

            head_frame = QFrame()
            head_frame.setObjectName("pssSubBar")
            head_lay = QHBoxLayout(head_frame)
            head_lay.setContentsMargins(14, 10, 14, 10)
            head_lay.setSpacing(10)

            badge = QLabel("PSS")
            badge.setStyleSheet(
                f"background:{t.primary};color:{t.primary_text};font-weight:800;"
                f"font-size:10.5px;padding:3px 7px;border-radius:4px;"
            )
            head_lay.addWidget(badge)

            title = QLabel("Settings & Synchronization")
            title.setStyleSheet(f"font-size: 14px; font-weight: 700; color: {t.text_primary};")
            head_lay.addWidget(title)

            sub = QLabel("· Local appearance vs synced collection data")
            sub.setStyleSheet(f"color: {t.text_muted}; font-size: 11.5px;")
            head_lay.addWidget(sub, stretch=1)
            layout.addWidget(head_frame)

            self._tabs = QTabWidget(self)
            self._tabs.setDocumentMode(True)
            layout.addWidget(self._tabs, stretch=1)

            # --- Tab 0: General (Local Machine) ---
            gen_tab = QWidget()
            gen_lay = QVBoxLayout(gen_tab)
            gen_lay.setContentsMargins(14, 12, 14, 10)
            gen_lay.setSpacing(10)

            gen_card = QFrame()
            gen_card.setObjectName("pssSectionCard")
            gc_lay = QVBoxLayout(gen_card)
            gc_lay.setContentsMargins(14, 12, 14, 12)
            gc_lay.setSpacing(8)
            gc_hdr = QLabel("LOCAL COMPUTER PREFERENCES (NOT SYNCED TO ANKIWEB)")
            gc_hdr.setStyleSheet(f"font-size: 10px; font-weight: 700; letter-spacing: 0.06em; color: {t.primary_accent_text};")
            gc_lay.addWidget(gc_hdr)

            gen_form = QFormLayout()
            gen_form.setSpacing(8)
            self._theme_combo = QComboBox()
            self._theme_combo.addItem("Follow Anki Theme (Auto)", "auto")
            self._theme_combo.addItem("Rawdah Light", "light")
            self._theme_combo.addItem("Rawdah Dark", "dark")
            gen_form.addRow("Appearance:", self._theme_combo)

            self._dash_widget_cb = QCheckBox("Show compact status bar on Anki main deck screen")
            gen_form.addRow("Main Screen:", self._dash_widget_cb)

            self._compact_cb = QCheckBox("Use compact dialog spacing where available")
            gen_form.addRow("Layout Density:", self._compact_cb)

            self._def_window_combo = QComboBox()
            self._def_window_combo.addItem("All Time", None)
            self._def_window_combo.addItem("Last 30 Days", 30)
            self._def_window_combo.addItem("Last 7 Days", 7)
            gen_form.addRow("Default Insights Window:", self._def_window_combo)
            gc_lay.addLayout(gen_form)
            gen_lay.addWidget(gen_card)

            gen_note = QLabel(
                "Note: Theme override, main screen widget visibility, and window preferences remain strictly on this machine."
            )
            gen_note.setWordWrap(True)
            gen_note.setStyleSheet(f"color: {t.text_muted}; font-size: 11px;")
            gen_lay.addWidget(gen_note)
            gen_lay.addStretch(1)
            self._tabs.addTab(gen_tab, "General")

            # --- Tab 1: Gamification & Quests (Portable / Synced) ---
            gam_tab = QWidget()
            gam_lay = QVBoxLayout(gam_tab)
            gam_lay.setContentsMargins(14, 12, 14, 10)
            gam_lay.setSpacing(10)

            gam_card = QFrame()
            gam_card.setObjectName("pssSectionCard")
            gmc_lay = QVBoxLayout(gam_card)
            gmc_lay.setContentsMargins(14, 12, 14, 12)
            gmc_lay.setSpacing(7)
            gmc_hdr = QLabel("FEEDBACK & QUEST LIMITS (SYNCED VIA ANKIWEB)")
            gmc_hdr.setStyleSheet(f"font-size: 10px; font-weight: 700; letter-spacing: 0.06em; color: {t.primary_accent_text};")
            gmc_lay.addWidget(gmc_hdr)

            self._feedback_cb = QCheckBox("Show Reviewer XP, Level-Up & Achievement confirmation notices")
            self._anim_cb = QCheckBox("Enable subtle progress bar animations (uncheck for reduced motion)")
            self._lvl_notif_cb = QCheckBox("Highlight Level-Up milestones in Reviewer feedback")
            self._quest_notif_cb = QCheckBox("Highlight completed Daily/Weekly quest rewards in Reviewer feedback")
            gmc_lay.addWidget(self._feedback_cb)
            gmc_lay.addWidget(self._anim_cb)
            gmc_lay.addWidget(self._lvl_notif_cb)
            gmc_lay.addWidget(self._quest_notif_cb)

            q_form = QFormLayout()
            q_form.setSpacing(8)
            self._daily_lim_combo = QComboBox()
            self._daily_lim_combo.addItem("1 Daily Quest", 1)
            self._daily_lim_combo.addItem("2 Daily Quests (Default)", 2)
            q_form.addRow("Daily Quest Cap:", self._daily_lim_combo)

            self._weekly_lim_combo = QComboBox()
            self._weekly_lim_combo.addItem("1 Weekly Quest", 1)
            self._weekly_lim_combo.addItem("2 Weekly Quests (Default)", 2)
            q_form.addRow("Weekly Quest Cap:", self._weekly_lim_combo)
            gmc_lay.addLayout(q_form)
            gam_lay.addWidget(gam_card)

            quiet_note = QLabel(
                "Integrity guarantee: Turning off Reviewer feedback notices NEVER pauses XP, "
                "skill evidence, or achievement recording."
            )
            quiet_note.setWordWrap(True)
            quiet_note.setStyleSheet(f"color: {t.text_muted}; font-size: 11px;")
            gam_lay.addWidget(quiet_note)
            gam_lay.addStretch(1)
            self._tabs.addTab(gam_tab, "Gamification && Quests")

            # --- Tab 2: Sync & Backup (AnkiWeb + Full JSON) ---
            sync_tab = QWidget()
            sync_lay = QVBoxLayout(sync_tab)
            sync_lay.setContentsMargins(14, 12, 14, 10)
            sync_lay.setSpacing(10)

            status_box = QFrame()
            status_box.setObjectName("pssSectionCard")
            sb_lay = QVBoxLayout(status_box)
            sb_lay.setContentsMargins(14, 11, 14, 11)
            sb_lay.setSpacing(5)
            sb_hdr = QLabel("ANKIWEB COLLECTION SYNC HEALTH")
            sb_hdr.setStyleSheet(f"font-size: 10px; font-weight: 700; letter-spacing: 0.06em; color: {t.primary_accent_text};")
            sb_lay.addWidget(sb_hdr)
            self._sync_status_lbl = QLabel("Checking collection sync records…")
            self._sync_status_lbl.setWordWrap(True)
            self._sync_status_lbl.setStyleSheet(f"font-size: 12.5px; font-weight: 600; color: {t.text_primary};")
            sb_lay.addWidget(self._sync_status_lbl)

            sync_explain = QLabel(
                "Synced via AnkiWeb: Sequence notes plus hidden suspended 'PSS Internal Data' notes "
                "(event shards, quests, achievements, custom topics, portable preferences)."
            )
            sync_explain.setWordWrap(True)
            sync_explain.setStyleSheet(f"color: {t.text_muted}; font-size: 11px;")
            sb_lay.addWidget(sync_explain)
            sync_lay.addWidget(status_box)

            tools_card = QFrame()
            tools_card.setObjectName("pssSectionCard")
            tc_lay = QVBoxLayout(tools_card)
            tc_lay.setContentsMargins(14, 11, 14, 11)
            tc_lay.setSpacing(8)
            tc_hdr = QLabel("VERIFICATION & FULL JSON BACKUPS")
            tc_hdr.setStyleSheet(f"font-size: 10px; font-weight: 700; letter-spacing: 0.06em; color: {t.primary_accent_text};")
            tc_lay.addWidget(tc_hdr)

            data_btns = QHBoxLayout()
            self._verify_btn = QPushButton("Verify && Repair Sync Records")
            self._verify_btn.clicked.connect(self._on_verify_integrity)
            data_btns.addWidget(self._verify_btn)

            self._export_btn = QPushButton("Export Full Backup…")
            self._export_btn.clicked.connect(self._on_export)
            data_btns.addWidget(self._export_btn)

            self._import_btn = QPushButton("Import Backup…")
            self._import_btn.clicked.connect(self._on_import)
            data_btns.addWidget(self._import_btn)
            tc_lay.addLayout(data_btns)
            sync_lay.addWidget(tools_card)
            sync_lay.addStretch(1)
            self._tabs.addTab(sync_tab, "Sync && Data")

            # --- Tab 3: Reset (Explicit Safety) ---
            reset_tab = QWidget()
            reset_lay = QVBoxLayout(reset_tab)
            reset_lay.setContentsMargins(14, 12, 14, 10)
            reset_lay.setSpacing(10)

            reset_card = QFrame()
            reset_card.setObjectName("pssSectionCard")
            rc_card_lay = QVBoxLayout(reset_card)
            rc_card_lay.setContentsMargins(14, 12, 14, 12)
            rc_card_lay.setSpacing(8)
            rc_hdr = QLabel("RESET GAMIFICATION PROGRESS")
            rc_hdr.setStyleSheet(f"font-size: 10px; font-weight: 700; letter-spacing: 0.06em; color: {t.error};")
            rc_card_lay.addWidget(rc_hdr)

            warn_lbl = QLabel(
                "Resetting gamification clears XP, lifetime XP ledger, level rank, quest completions, "
                "and achievements from both this machine and synced internal notes (via a reset timestamp).\n\n"
                "Your Anki Sequence notes, problem statements, and SRS card intervals remain untouched."
            )
            warn_lbl.setWordWrap(True)
            warn_lbl.setStyleSheet(f"color: {t.text_secondary}; font-size: 12px;")
            rc_card_lay.addWidget(warn_lbl)

            self._reset_btn = QPushButton("Reset Gamification Progress…")
            self._reset_btn.setStyleSheet(
                f"color: {t.error}; border: 1px solid {t.error}; font-weight: 600;"
            )
            self._reset_btn.clicked.connect(self._on_reset_progress)
            rc_card_lay.addWidget(self._reset_btn)
            reset_lay.addWidget(reset_card)
            reset_lay.addStretch(1)
            self._tabs.addTab(reset_tab, "Reset")

            # Footer Save / Cancel
            footer = QHBoxLayout()
            footer.setContentsMargins(14, 0, 14, 0)
            footer.addStretch(1)
            cancel_btn = QPushButton("Cancel")
            cancel_btn.clicked.connect(self.reject)
            footer.addWidget(cancel_btn)

            save_btn = QPushButton("Save Settings")
            save_btn.setObjectName("pssPrimaryBtn")
            save_btn.clicked.connect(self._on_save)
            footer.addWidget(save_btn)
            layout.addLayout(footer)

        def _populate_from_settings(self) -> None:
            s = self._settings
            idx = self._theme_combo.findData(s.theme_preference)
            self._theme_combo.setCurrentIndex(idx if idx >= 0 else 0)
            self._dash_widget_cb.setChecked(s.show_dashboard_widget)
            self._compact_cb.setChecked(s.compact_density)

            w_idx = self._def_window_combo.findData(s.default_insights_window_days)
            self._def_window_combo.setCurrentIndex(w_idx if w_idx >= 0 else 0)

            self._feedback_cb.setChecked(s.enable_gamification_feedback)
            self._anim_cb.setChecked(s.enable_animations)
            self._lvl_notif_cb.setChecked(s.enable_level_up_notifications)
            self._quest_notif_cb.setChecked(s.enable_quest_notifications)

            d_idx = self._daily_lim_combo.findData(s.daily_quest_limit)
            self._daily_lim_combo.setCurrentIndex(d_idx if d_idx >= 0 else 1)
            wk_idx = self._weekly_lim_combo.findData(s.weekly_quest_limit)
            self._weekly_lim_combo.setCurrentIndex(wk_idx if wk_idx >= 0 else 1)

        def _refresh_sync_status(self) -> None:
            rep = verify_collection_sync_integrity(self._col)
            prefix = "Healthy" if rep.healthy else "Attention needed"
            self._sync_status_lbl.setText(f"{prefix}: {rep.summary}")

        def current_settings(self) -> AddOnSettings:
            return AddOnSettings(
                theme_preference=str(self._theme_combo.currentData() or "auto"),
                show_dashboard_widget=self._dash_widget_cb.isChecked(),
                compact_density=self._compact_cb.isChecked(),
                last_selected_deck_id=self._settings.last_selected_deck_id,
                enable_gamification_feedback=self._feedback_cb.isChecked(),
                enable_animations=self._anim_cb.isChecked(),
                enable_level_up_notifications=self._lvl_notif_cb.isChecked(),
                enable_quest_notifications=self._quest_notif_cb.isChecked(),
                daily_quest_limit=int(self._daily_lim_combo.currentData() or 2),
                weekly_quest_limit=int(self._weekly_lim_combo.currentData() or 2),
                default_insights_window_days=self._def_window_combo.currentData(),
            )

        def _on_verify_integrity(self) -> None:
            if has_collection_sync_api(self._col):
                from .insights_dialog import load_collection_sequences
                ensure_internal_cards_suspended(self._col)
                pairs, _mal = load_collection_sequences(self._col)
                reconcile_collection_state(self._col, [s for _, s in pairs], persist=True)
            self._refresh_sync_status()
            tooltip("Collection sync integrity verified")

        def _on_export(self) -> None:
            path_str, _ = QFileDialog.getSaveFileName(
                self,
                "Export Problem Solving Full Backup",
                "problem_solving_backup.json",
                "JSON Files (*.json)",
            )
            if not path_str:
                return
            from .insights_dialog import load_collection_sequences
            from ..practice_log import load_events

            pairs, _mal = load_collection_sequences(self._col)
            seqs = [s for _, s in pairs]
            bundle = export_all_user_data(
                col=self._col,
                sequences=seqs,
                events=load_events(),
                settings=self.current_settings(),
            )
            Path(path_str).write_text(json.dumps(bundle, indent=2, ensure_ascii=False), encoding="utf-8")
            showInfo(f"Exported complete backup ({len(seqs)} sequence(s)) to:\n{path_str}")

        def _on_import(self) -> None:
            path_str, _ = QFileDialog.getOpenFileName(
                self,
                "Import Problem Solving Backup",
                "",
                "JSON Files (*.json)",
            )
            if not path_str:
                return
            try:
                raw = json.loads(Path(path_str).read_text(encoding="utf-8"))
                summary = import_user_data_bundle(raw, col=self._col)
            except Exception as exc:
                showInfo(f"Failed to import backup: {exc}")
                return
            self._settings = load_settings(col=self._col)
            self._populate_from_settings()
            self._refresh_sync_status()
            if self._on_changed is not None:
                self._on_changed()
            showInfo(
                f"Backup imported:\n"
                f"- Sequences merged/updated: {summary['sequences_imported']}\n"
                f"- Practice events merged: {summary['events_merged']}\n"
                f"- Quest records merged: {summary['quests_merged']}\n"
                f"- Achievements merged: {summary['achievements_merged']}"
            )

        def _on_reset_progress(self) -> None:
            std = getattr(QMessageBox, "StandardButton", QMessageBox)
            ans = QMessageBox.warning(
                self,
                "Confirm Gamification Reset",
                (
                    "This will reset XP, permanent level rank, completed quests, "
                    "and achievements back to Level 1 (0 XP), and propagate the reset across AnkiWeb sync.\n\n"
                    "Your Anki sequence flashcards and problem definitions will NOT be deleted.\n\n"
                    "Proceed with reset?"
                ),
                std.Yes | std.No,
                std.No,
            )
            if ans != std.Yes:
                return
            reset_synced_gamification_progress(self._col)
            self._refresh_sync_status()
            if self._on_changed is not None:
                self._on_changed()
            tooltip("Gamification progress reset to Level 1 (0 XP)")

        def _on_save(self) -> None:
            saved = save_settings(self.current_settings(), col=self._col)
            self._settings = saved
            if self._on_changed is not None:
                self._on_changed()
            tooltip("Settings saved")
            self.accept()

    return SettingsDialog
