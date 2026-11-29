"""Phase 16: Cross-Device Responsive Template, Upgrade & Mobile Experience Tests."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from problem_solving_sequence import models as M
from problem_solving_sequence import notetype as NT
from problem_solving_sequence import templates as T


class TestPhase16CrossDeviceTemplatesAndUpgrade:
    """Verify cross-device mobile/tablet/AnkiWeb card markup, CSS safety, and upgrades."""

    def test_template_scripts_parse_cleanly_in_javascript(self) -> None:
        node = shutil.which("node")
        script_blocks = re.findall(r"<script\b[^>]*>(.*?)</script>", T.generate_afmt() + "\n" + T.LEGACY_COMPAT_SCRIPT, re.DOTALL | re.IGNORECASE)
        assert script_blocks, "Expected embedded JavaScript blocks in templates.py"
        if node:
            with tempfile.TemporaryDirectory() as td:
                for i, js_src in enumerate(script_blocks):
                    js_file = Path(td) / f"tmpl_{i}.js"
                    js_file.write_text(js_src, encoding="utf-8")
                    proc = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True)
                    assert proc.returncode == 0, f"JS syntax error in block {i}: {proc.stderr}"

    def test_cross_device_markup_tappable_and_non_alert_fallback(self) -> None:
        qfmt = T.generate_qfmt()
        afmt = T.generate_afmt()
        css = T.generate_css()

        # Preserves Phase 14 structure while flagging Phase 16 cross-device layer
        assert 'data-pss-layout="14"' in qfmt and 'data-pss-layout="14"' in afmt
        assert 'data-pss-crossdev="16"' in afmt

        # AnkiMobile WebKit .tappable classes present on all controls
        assert "pss-check-item tappable" in afmt
        assert "pss-eval-btn tappable" in afmt
        assert "pss-btn pss-move-on tappable" in afmt
        assert "pss-open-link tappable" in qfmt

        # Graceful non-blocking mobile/web companion (no blocking browser alert!)
        assert "alert(" not in afmt
        assert 'id="pss-mobile-companion"' in afmt
        assert "pssCopyStudyNote" in afmt
        assert "localStorage" in afmt
        assert "AnkiDroid" in afmt and "AnkiMobile" in afmt and "AnkiWeb" in afmt

        # Responsive overflow-wrap and stacked mobile controls in CSS
        assert "overflow-wrap: anywhere;" in css
        assert ".pss-mobile-companion" in css
        assert "@media (max-width: 480px)" in css
        assert "min-height: 44px;" in css

    def test_phase14_default_upgrades_safely_while_preserving_custom_templates(self) -> None:
        old_rc3_afmt = """{{FrontSide}}
<div class="pss-back" data-pss-layout="14">
  <button class="pss-ref-tab" onclick="window.pssRefTab('overview', this)">Context</button>
  <button class="pss-eval-btn" onclick="window.pssSelectEval('solved_independently', this)">Solo</button>
  <script>window.pssApplyProgressionState = function(){};</script>
</div>"""
        old_qfmt = T.generate_qfmt()
        old_model = {
            "flds": [{"name": f} for f in T.ALL_FIELD_NAMES],
            "tmpls": [{"name": T.CARD_TEMPLATE_NAME, "qfmt": old_qfmt, "afmt": old_rc3_afmt}],
            "css": "--pss-accent-text: #064E3B; .pss-crit-checkbox {} .pss-eval-btn {} .pss-workspace-grid {}",
        }
        rep = NT.inspect_notetype_compatibility(old_model)
        assert rep.status == "legacy_default"
        assert rep.template_needs_upgrade is True

        custom_model = {
            "flds": [{"name": f} for f in T.ALL_FIELD_NAMES],
            "tmpls": [
                {
                    "name": T.CARD_TEMPLATE_NAME,
                    "qfmt": "<div>Custom Front {{CurrentProblem}}</div>",
                    "afmt": "{{FrontSide}}<div>My Custom Card Layout</div>",
                }
            ],
            "css": ".card { color: navy; }",
        }
        rep_custom = NT.inspect_notetype_compatibility(custom_model)
        assert rep_custom.status == "user_customized"
        assert rep_custom.template_needs_upgrade is False
