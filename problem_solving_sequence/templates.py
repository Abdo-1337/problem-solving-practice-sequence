"""Card template generation (qfmt / afmt / css).

These functions return strings. They are pure Python — no Anki imports.

The card templates use only Anki {{field}} substitution so they render
identically in the Anki Desktop reviewer, previewer, card layout editor,
and (if synced) AnkiDroid / AnkiWeb. The progression buttons on the back
(afmt) use the global `pycmd()` function exposed by Anki's reviewer.

Per docs/REVIEWER_DESIGN.md:
- Front (qfmt) shows: PROBLEM SOLVING eyebrow, sequence title + topic,
  Problem {{ProblemNumber}} of {{TotalProblems}}, current problem title,
  difficulty badge, platform badge, learning goal, Open Problem link
  from {{ProblemURL}}, instruction to attempt independently.
- Back (afmt) shows: {{FrontSide}} + Self-evaluation block + Progression
  buttons (Repeat / Move on / Mark for later, with onclick handlers
  calling pycmd) + Next problem preview + Optional resources.
- CSS uses white background and sky-blue accent (#0EA5E9 / #0369A1),
  supports light + dark themes via :root and .night_mode selectors.
"""

from __future__ import annotations

import html as _html
import re as _re
from typing import Dict, Optional, Tuple

from .models import SELF_EVALUATION_CRITERIA, Sequence, derive_index_fields
from .theme import card_css_variables, difficulty_pill_colors, get_tokens
from .storage import (
    ALL_DERIVED_FIELD_NAMES,
    ALL_FIELD_NAMES,
    DERIVED_FIELD_NAMES,
    EXTRA_DERIVED_FIELD_NAMES,
    SEQUENCE_STATE_FIELD,
)


# ---------------------------------------------------------------------------
# Public constants
# ---------------------------------------------------------------------------

NOTE_TYPE_NAME: str = "Problem Solving — Practice Sequence"

#: A stable Anki notetype id derived from a hash of the name. Using a
#: fixed id means the add-on finds the same notetype across installs and
#: profile resets, instead of creating duplicates.
NOTE_TYPE_ID: int = 1100000001

#: Card template name (only one card per note in v1).
CARD_TEMPLATE_NAME: str = "Practice"

# ALL_FIELD_NAMES is imported from storage.py (now 17 fields:
# SequenceState + 11 legacy derived + 5 new derived for optional Problem
# fields like Hints, Notes, etc.).


# ---------------------------------------------------------------------------
# qfmt (front of the card)
# ---------------------------------------------------------------------------

QFMT_TEMPLATE: str = """<div class="pss-card" data-pss-layout="14">
  <div class="pss-topbar">
    <div class="pss-seq-meta">
      <div class="pss-breadcrumb">
        <span class="pss-eyebrow">PROBLEM SOLVING</span>
        <span class="pss-crumb-sep">&rsaquo;</span>
        <span class="pss-sequence-title">{{SequenceTitle}}</span>
        <span class="pss-crumb-sep">&middot;</span>
        <span class="pss-sequence-topic">{{Topic}}</span>
      </div>
    </div>
    <div class="pss-progress">
      Problem <span class="pss-num">{{ProblemNumber}}</span> / <span class="pss-total">{{TotalProblems}}</span>
    </div>
  </div>

  <div class="pss-hero">
    <div class="pss-title-row">
      <h2 class="pss-problem-title">{{CurrentProblem}}</h2>
      {{#ProblemURL}}<a class="pss-open-link tappable" href="{{ProblemURL}}" target="_blank" rel="noopener noreferrer">Open problem &#8599;</a>{{/ProblemURL}}
    </div>
    <div class="pss-meta-row">
      <div class="pss-badges">
        <span class="pss-badge pss-difficulty" data-diff="{{Difficulty}}">{{Difficulty}}</span>
        <span class="pss-badge pss-platform">{{Platform}}</span>
        {{#CurrentProblemTopic}}<span class="pss-badge pss-subtopic">{{CurrentProblemTopic}}</span>{{/CurrentProblemTopic}}
      </div>
    </div>
  </div>

  <div class="pss-goal">
    <div class="pss-goal-label">Learning Objective</div>
    <div class="pss-goal-text">{{LearningGoal}}</div>
  </div>

  <div class="pss-instruction">
    Attempt the problem independently before flipping the card.
  </div>
</div>
"""


# ---------------------------------------------------------------------------
# afmt (back of the card)
# ---------------------------------------------------------------------------

def _render_checklist_html() -> str:
    """Build accessible interactive checkbox rows from SELF_EVALUATION_CRITERIA."""
    items = []
    for cid, label in SELF_EVALUATION_CRITERIA:
        esc_id = _html.escape(cid, quote=True)
        esc_lbl = _html.escape(label)
        items.append(
            f'      <label class="pss-check-item tappable" data-criterion="{esc_id}">\n'
            f'        <input type="checkbox" class="pss-crit-checkbox" value="{esc_id}" '
            f'data-criterion="{esc_id}" aria-label="{_html.escape(label, quote=True)}">\n'
            f'        <span class="pss-check-box" aria-hidden="true"></span>\n'
            f'        <span class="pss-check-label">{esc_lbl}</span>\n'
            f'      </label>'
        )
    return "\n".join(items)


Afmt_TEMPLATE: str = """{{FrontSide}}

<hr id="pss-answer-divider">

<div class="pss-back" data-pss-layout="14" data-pss-crossdev="16">
  <div class="pss-workspace-grid">
    <div class="pss-ws-tools pss-panel">
      <div class="pss-ref-tabs" role="tablist" aria-label="Problem reference">
        <button type="button" class="pss-ref-tab tappable pss-ref-active" data-ref="overview" onclick="window.pssRefTab('overview', this)">Context &amp; Up Next</button>
        {{#CurrentHints}}<button type="button" class="pss-ref-tab tappable" data-ref="hints" onclick="window.pssRefTab('hints', this)">Hints</button>{{/CurrentHints}}
        {{#CurrentNotes}}<button type="button" class="pss-ref-tab tappable" data-ref="notes" onclick="window.pssRefTab('notes', this)">Notes</button>{{/CurrentNotes}}
      </div>

      <div id="pss-ref-overview" class="pss-ref-pane pss-ref-pane-active">
        <div class="pss-next pss-subbox">
          <div class="pss-section-title">Up Next In Sequence</div>
          {{#NextProblem}}<div class="pss-next-title">{{NextProblem}}</div>{{/NextProblem}}
          {{^NextProblem}}
          <div class="pss-completion">Sequence complete.</div>
          <div class="pss-completion-guide">All current problems are completed. Open <strong>Tools → Problem Solving → Edit Sequence…</strong> (or <strong>My Sequences</strong>) to add follow-up variations.</div>
          {{/NextProblem}}
        </div>

        {{#CurrentExpectedComplexity}}
        <div class="pss-resource pss-subbox">
          <div class="pss-section-title">Expected Complexity</div>
          <div class="pss-section-code">{{CurrentExpectedComplexity}}</div>
        </div>
        {{/CurrentExpectedComplexity}}

        {{#ObsidianURL}}
        <div class="pss-resource pss-subbox">
          <div class="pss-section-title">Obsidian Reference</div>
          <a class="pss-obsidian-link" href="obsidian://open?vault={{ObsidianURL}}">{{ObsidianURL}}</a>
        </div>
        {{/ObsidianURL}}
      </div>

      {{#CurrentHints}}
      <div id="pss-ref-hints" class="pss-ref-pane">
        <div class="pss-resource pss-subbox">
          <div class="pss-section-title">Hints</div>
          <div class="pss-section-text">{{CurrentHints}}</div>
        </div>
      </div>
      {{/CurrentHints}}

      {{#CurrentNotes}}
      <div id="pss-ref-notes" class="pss-ref-pane">
        <div class="pss-resource pss-subbox">
          <div class="pss-section-title">Notes &amp; Approach</div>
          <div class="pss-section-text">{{CurrentNotes}}</div>
        </div>
      </div>
      {{/CurrentNotes}}
    </div>

    <div class="pss-ws-actions pss-panel">
      <div class="pss-eval-panel">
        <div class="pss-panel-header">
          <div>
            <div class="pss-section-title">Self-Evaluation &amp; Progression</div>
            <div class="pss-section-subtitle">Optional criteria &amp; outcome save cleanly with your sequence choice.</div>
          </div>
          <span class="pss-eval-counter" id="pss-eval-counter">0 / 6 selected</span>
        </div>

        <div class="pss-checklist-grid" role="group" aria-label="Self-evaluation criteria">
""" + _render_checklist_html() + """
        </div>

        <div class="pss-outcome-block">
          <div class="pss-outcome-label">Overall attempt outcome</div>
          <div class="pss-eval-buttons" role="group" aria-label="Overall outcome">
            <button type="button" class="pss-eval-btn tappable" data-eval="solved_independently" aria-pressed="false" onclick="window.pssSelectEval('solved_independently', this)">Solved independently</button>
            <button type="button" class="pss-eval-btn tappable" data-eval="solved_with_hints" aria-pressed="false" onclick="window.pssSelectEval('solved_with_hints', this)">Solved with hints</button>
            <button type="button" class="pss-eval-btn tappable" data-eval="struggled" aria-pressed="false" onclick="window.pssSelectEval('struggled', this)">Struggled / could not solve</button>
          </div>
        </div>

        <div class="pss-eval-saved" id="pss-eval-saved-banner" hidden></div>
      </div>

      <div class="pss-progression">
        <div class="pss-buttons">
          <button type="button" class="pss-btn pss-repeat tappable" title="Stay on this problem and record another attempt" onclick="window.pssAction('repeat')">
            <span class="pss-btn-title">↻ Repeat</span>
            <span class="pss-btn-hint">Stay on problem</span>
          </button>
          <button type="button" class="pss-btn pss-move-on tappable" title="Mark this problem completed and advance to the next incomplete problem" onclick="window.pssAction('move_on')">
            <span class="pss-btn-title">→ Move on</span>
            <span class="pss-btn-hint">Complete &amp; advance</span>
          </button>
          <button type="button" class="pss-btn pss-mark-for-later tappable" title="Defer this problem inside the sequence without rescheduling the Anki card" onclick="window.pssAction('mark_for_later')">
            <span class="pss-btn-title"><svg width="11" height="11" viewBox="0 0 16 16" fill="currentColor" style="vertical-align:-1px;margin-right:4px;" aria-hidden="true"><rect x="3" y="2" width="3.5" height="12" rx="1"/><rect x="9.5" y="2" width="3.5" height="12" rx="1"/></svg>Mark for later</span>
            <span class="pss-btn-hint">Defer in sequence</span>
          </button>
        </div>
        <div class="pss-progression-note" id="pss-progression-status">
          Sequence state updates independently of Anki SRS grading (Again / Hard / Good / Easy).
        </div>
        <div class="pss-mobile-companion" id="pss-mobile-companion" hidden>
          <div class="pss-mobile-text" id="pss-mobile-text"></div>
          <button type="button" class="pss-mobile-copy-btn tappable" id="pss-mobile-copy-btn" onclick="window.pssCopyStudyNote()">Copy Study Summary</button>
        </div>
      </div>
    </div>
  </div>
</div>

<script>
(function() {
  var selectedEval = null;
  var pendingTimer = null;
  var renderMarker = document.querySelector('.pss-back');
  var OUTCOME_LABELS = {
    solved_independently: 'Solved independently',
    solved_with_hints: 'Solved with hints',
    struggled: 'Struggled / could not solve'
  };
  var ACTION_LABELS = {
    repeat: 'Repeat',
    move_on: 'Move on',
    mark_for_later: 'Mark for later'
  };

  function pssRefTab(name, btn) {
    document.querySelectorAll('.pss-ref-tab').forEach(function(b) {
      b.classList.toggle('pss-ref-active', b === btn);
    });
    document.querySelectorAll('.pss-ref-pane').forEach(function(p) {
      p.classList.remove('pss-ref-pane-active');
    });
    var target = document.getElementById('pss-ref-' + name);
    if (target) target.classList.add('pss-ref-pane-active');
    if (btn && typeof btn.blur === 'function') btn.blur();
  }
  window.pssRefTab = pssRefTab;

  function clearPendingTimer() {
    if (pendingTimer !== null) {
      clearTimeout(pendingTimer);
      pendingTimer = null;
    }
  }

  function getSelectedCriteria() {
    var out = [];
    document.querySelectorAll('.pss-crit-checkbox').forEach(function(cb) {
      if (cb.checked && cb.value) {
        out.push(cb.value);
      }
    });
    return out;
  }

  function updateEvalCounter() {
    var allBoxes = document.querySelectorAll('.pss-crit-checkbox');
    var checkedCount = 0;
    allBoxes.forEach(function(cb) {
      var item = cb.closest ? cb.closest('.pss-check-item') : cb.parentNode;
      if (cb.checked) {
        checkedCount += 1;
        if (item) item.classList.add('pss-checked');
      } else {
        if (item) item.classList.remove('pss-checked');
      }
    });
    var counterEl = document.getElementById('pss-eval-counter');
    if (counterEl) {
      var text = checkedCount + ' / ' + allBoxes.length + ' selected';
      if (selectedEval && OUTCOME_LABELS[selectedEval]) {
        text += ' · Outcome set';
      }
      counterEl.textContent = text;
      counterEl.classList.toggle('pss-counter-active', checkedCount > 0 || !!selectedEval);
    }
  }

  function _storageKey() {
    var seqEl = document.querySelector('.pss-sequence-title');
    var probEl = document.querySelector('.pss-problem-title');
    var seqTxt = seqEl ? seqEl.textContent : '';
    var probTxt = probEl ? probEl.textContent : '';
    return 'pss_mobile_draft:' + seqTxt + '::' + probTxt;
  }

  function _saveLocalDraft(lastAction) {
    if (typeof pycmd === 'function') return;
    try {
      var payload = {
        outcome: selectedEval,
        criteria: getSelectedCriteria(),
        action: lastAction || null,
        at: new Date().toISOString()
      };
      if (window.localStorage) {
        window.localStorage.setItem(_storageKey(), JSON.stringify(payload));
      }
    } catch (_e) {}
  }

  function _restoreLocalDraft() {
    if (typeof pycmd === 'function') return;
    try {
      if (!window.localStorage) return;
      var raw = window.localStorage.getItem(_storageKey());
      if (!raw) return;
      var parsed = JSON.parse(raw);
      if (parsed && Array.isArray(parsed.criteria)) {
        document.querySelectorAll('.pss-crit-checkbox').forEach(function(cb) {
          cb.checked = parsed.criteria.indexOf(cb.value) !== -1;
        });
      }
      if (parsed && parsed.outcome) {
        selectedEval = parsed.outcome;
        document.querySelectorAll('.pss-eval-btn').forEach(function(b) {
          var active = b.getAttribute('data-eval') === selectedEval;
          b.classList.toggle('pss-eval-active', active);
          b.setAttribute('aria-pressed', active ? 'true' : 'false');
        });
      }
      updateEvalCounter();
    } catch (_e) {}
  }

  function _initMobileCompanion() {
    var box = document.getElementById('pss-mobile-companion');
    var txt = document.getElementById('pss-mobile-text');
    if (!box || !txt) return;
    if (typeof pycmd === 'function') {
      box.hidden = true;
      return;
    }
    var envLabel = 'Mobile / Web Reviewer';
    if (typeof window.AnkiDroidJS !== 'undefined' || typeof window.ankiGetNewCardCount === 'function') {
      envLabel = 'AnkiDroid';
    } else if (/iPhone|iPad|iPod/i.test(navigator.userAgent || '')) {
      envLabel = 'AnkiMobile';
    } else if (typeof window.location !== 'undefined' && /ankiweb\\.net/i.test(window.location.hostname || '')) {
      envLabel = 'AnkiWeb';
    }
    txt.textContent = envLabel + ': Hints, Notes, and reflection drafts work here cleanly. Sequence advancement saves when opened in Anki Desktop.';
    box.hidden = false;
    _restoreLocalDraft();
  }

  function pssCopyStudyNote() {
    var seqEl = document.querySelector('.pss-sequence-title');
    var probEl = document.querySelector('.pss-problem-title');
    var lines = [
      'Sequence: ' + (seqEl ? seqEl.textContent : ''),
      'Problem: ' + (probEl ? probEl.textContent : ''),
      'Outcome: ' + (selectedEval ? (OUTCOME_LABELS[selectedEval] || selectedEval) : 'Not set'),
      'Criteria (' + getSelectedCriteria().length + '/6): ' + (getSelectedCriteria().join(', ') || 'None')
    ];
    var summary = lines.join('\\n');
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      navigator.clipboard.writeText(summary).then(function() {
        pssShowFeedback('Study summary copied to clipboard.');
      }).catch(function() {
        pssShowFeedback('Reflection saved on this device.', false);
      });
    } else {
      pssShowFeedback('Reflection saved locally on this device.', false);
    }
  }
  window.pssCopyStudyNote = pssCopyStudyNote;

  function bindChecklistListeners() {
    document.querySelectorAll('.pss-crit-checkbox').forEach(function(cb) {
      if (cb.getAttribute('data-pss-bound') === '1') return;
      cb.setAttribute('data-pss-bound', '1');
      cb.addEventListener('change', function() {
        updateEvalCounter();
        _saveLocalDraft(null);
        // Release keyboard focus so Anki shortcuts (Space, 1-4) keep working naturally
        if (typeof cb.blur === 'function') cb.blur();
      });
    });
    updateEvalCounter();
    _initMobileCompanion();
  }

  function pssSelectEval(val, btn) {
    if (selectedEval === val) {
      selectedEval = null;
    } else {
      selectedEval = val;
    }
    document.querySelectorAll('.pss-eval-btn').forEach(function(b) {
      var active = b.getAttribute('data-eval') === selectedEval;
      b.classList.toggle('pss-eval-active', active);
      b.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    if (btn && typeof btn.blur === 'function') btn.blur();
    updateEvalCounter();
    _saveLocalDraft(null);
  }

  function pssGetEvaluationState() {
    return {
      outcome: selectedEval,
      criteria: getSelectedCriteria()
    };
  }

  function pssClearPendingEvaluation() {
    selectedEval = null;
    document.querySelectorAll('.pss-eval-btn').forEach(function(b) {
      b.classList.remove('pss-eval-active');
      b.setAttribute('aria-pressed', 'false');
    });
    document.querySelectorAll('.pss-crit-checkbox').forEach(function(cb) {
      cb.checked = false;
    });
    updateEvalCounter();
  }

  function pssMarkEvaluationSaved(info) {
    if (!info) return;
    var banner = document.getElementById('pss-eval-saved-banner');
    var actLbl = ACTION_LABELS[info.action] || info.action || 'Saved';
    var parts = ['✓ Saved with ' + actLbl];
    if (info.outcome) {
      parts.push('Outcome: ' + (OUTCOME_LABELS[info.outcome] || info.outcome));
    }
    var critCount = Array.isArray(info.criteria) ? info.criteria.length : 0;
    if (critCount > 0) {
      parts.push(critCount + '/6 criteria recorded');
    } else if (!info.outcome) {
      parts.push('no optional evaluation tags');
    }
    if (info.milestone) {
      parts.push(info.milestone);
    }
    if (info.xp_summary) {
      parts.push(info.xp_summary);
    }
    if (info.level_up) {
      parts.push(info.level_up);
    }
    if (Array.isArray(info.achievements) && info.achievements.length > 0) {
      parts.push('Unlocked: ' + info.achievements.join(', '));
    }
    if (banner) {
      banner.textContent = parts.join(' · ');
      banner.hidden = false;
    }
    pssClearPendingEvaluation();
  }

  function pssShowFeedback(message, isError) {
    clearPendingTimer();
    var existing = document.querySelectorAll('.pss-toast');
    existing.forEach(function(t) {
      if (t.parentNode) t.parentNode.removeChild(t);
    });
    var toast = document.createElement('div');
    toast.className = 'pss-toast';
    if (isError) toast.style.background = '#B91C1C';
    toast.textContent = message;
    document.body.appendChild(toast);
    var statusEl = document.getElementById('pss-progression-status');
    if (statusEl) {
      statusEl.textContent = message;
      statusEl.classList.toggle('pss-status-error', !!isError);
    }
    setTimeout(function() {
      if (toast.parentNode) toast.parentNode.removeChild(toast);
    }, 3200);
  }

  function pssEnableButtons() {
    clearPendingTimer();
    document.querySelectorAll('.pss-btn').forEach(function(b) {
      b.disabled = false;
    });
  }

  function pssAction(action) {
    var btns = document.querySelectorAll('.pss-btn');
    btns.forEach(function(b) { b.disabled = true; });

    if (typeof pycmd !== 'function') {
      _saveLocalDraft(action);
      var banner = document.getElementById('pss-eval-saved-banner');
      var actLbl = ACTION_LABELS[action] || action || 'Action';
      if (banner) {
        banner.textContent = 'Draft saved locally for "' + actLbl + '". Advance SequenceState on Anki Desktop (use Anki SRS rating buttons normally here).';
        banner.hidden = false;
      }
      pssShowFeedback('Draft noted locally — sequence progression runs on Anki Desktop.', false);
      pssEnableButtons();
      return;
    }

    clearPendingTimer();
    var localMarker = renderMarker;
    pendingTimer = setTimeout(function() {
      pendingTimer = null;
      if (localMarker && !document.body.contains(localMarker)) return;
      pssEnableButtons();
      pssShowFeedback(
        'No response from Problem Solving add-on. Check Tools -> Problem Solving -> About.',
        true
      );
    }, 4500);

    var criteria = getSelectedCriteria();
    var cmd = 'pss:' + action;
    if (selectedEval || criteria.length > 0) {
      cmd += ':' + JSON.stringify({
        outcome: selectedEval,
        criteria: criteria
      });
    }
    pycmd(cmd);
  }

  bindChecklistListeners();

  window.pssSelectEval = pssSelectEval;
  window.pssGetEvaluationState = pssGetEvaluationState;
  window.pssMarkEvaluationSaved = pssMarkEvaluationSaved;
  window.pssShowFeedback = pssShowFeedback;
  window.pssEnableButtons = pssEnableButtons;
  window.pssAction = pssAction;

  // Fallback DOM updater when card is rendered without Reviewer._showQuestion()
  window.pssApplyProgressionState = function(state) {
    if (!state) return;
    var numEl = document.querySelector('.pss-num');
    var totalEl = document.querySelector('.pss-total');
    var titleEl = document.querySelector('.pss-problem-title');
    var diffEl = document.querySelector('.pss-difficulty');
    var platEl = document.querySelector('.pss-platform');
    var goalEl = document.querySelector('.pss-goal-text');
    var nextWrap = document.querySelector('.pss-next');
    if (numEl && state.ProblemNumber !== undefined) numEl.textContent = state.ProblemNumber;
    if (totalEl && state.TotalProblems !== undefined) totalEl.textContent = state.TotalProblems;
    if (titleEl && state.CurrentProblem !== undefined) titleEl.textContent = state.CurrentProblem;
    if (diffEl && state.Difficulty !== undefined) {
      diffEl.textContent = state.Difficulty;
      diffEl.setAttribute('data-diff', state.Difficulty);
    }
    if (platEl && state.Platform !== undefined) platEl.textContent = state.Platform;
    if (goalEl && state.LearningGoal !== undefined) goalEl.textContent = state.LearningGoal;
    if (nextWrap) {
      var nextHtml = state.NextProblem
        ? '<div class="pss-section-title">Up Next</div><div class="pss-next-title"></div>'
        : '<div class="pss-section-title">Up Next</div><div class="pss-completion">Sequence complete.</div><div class="pss-completion-guide">All current problems are completed. Open Tools → Problem Solving → Edit Sequence… (or My Sequences) to add follow-up problems.</div>';
      nextWrap.innerHTML = nextHtml;
      if (state.NextProblem) {
        var nextTitleEl = nextWrap.querySelector('.pss-next-title');
        if (nextTitleEl) nextTitleEl.textContent = state.NextProblem;
      }
    }
    pssClearPendingEvaluation();
    pssEnableButtons();
  };

  window.pssRefresh = window.pssApplyProgressionState;
})();
</script>
"""


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------

CSS_TEMPLATE: str = """:root {
""" + card_css_variables(dark_mode=False) + """
}

.night_mode, :root.night_mode {
""" + card_css_variables(dark_mode=True) + """
}

.pss-card, .pss-back {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto,
    "Helvetica Neue", Arial, sans-serif;
  max-width: 980px;
  margin: 0.25rem auto;
  padding: 0.68rem 1rem;
  background: var(--pss-bg);
  color: var(--pss-fg);
  border: 1px solid var(--pss-border);
  border-radius: 7px;
  line-height: 1.4;
  text-align: left;
  box-sizing: border-box;
}

.pss-card:has(~ .pss-back) .pss-instruction {
  display: none;
}

.pss-topbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.65rem;
  padding-bottom: 0.4rem;
  border-bottom: 1px solid var(--pss-border-subtle);
}

.pss-breadcrumb {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.42rem;
}

.pss-eyebrow {
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.1em;
  color: var(--pss-accent-text);
  text-transform: uppercase;
}

.pss-crumb-sep {
  color: var(--pss-muted);
  font-size: 0.82rem;
}

.pss-sequence-title {
  font-size: 0.92rem;
  font-weight: 600;
  color: var(--pss-fg);
}

.pss-sequence-topic {
  font-size: 0.84rem;
  color: var(--pss-muted);
}

.pss-progress {
  font-size: 0.8rem;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: var(--pss-fg-secondary);
  padding: 0.25rem 0.68rem;
  background: var(--pss-panel);
  border: 1px solid var(--pss-border);
  border-radius: 6px;
  white-space: nowrap;
}

.pss-num, .pss-total {
  font-weight: 700;
  color: var(--pss-accent-text);
}

.pss-hero {
  margin: 0.42rem 0 0.38rem 0;
}

.pss-title-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.65rem;
  flex-wrap: wrap;
  margin-bottom: 0.28rem;
}

.pss-problem-title {
  font-size: 1.18rem;
  font-weight: 700;
  margin: 0;
  color: var(--pss-fg);
  letter-spacing: -0.015em;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.pss-sequence-title,
.pss-sequence-topic,
.pss-goal-text,
.pss-section-text,
.pss-section-code,
.pss-obsidian-link,
.pss-next-title,
.pss-completion-guide,
.pss-check-label {
  overflow-wrap: anywhere;
  word-break: break-word;
}

.tappable {
  cursor: pointer;
  touch-action: manipulation;
  -webkit-tap-highlight-color: transparent;
}

.pss-meta-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.pss-badges {
  display: flex;
  gap: 0.42rem;
  flex-wrap: wrap;
}

.pss-badge {
  display: inline-block;
  padding: 0.18rem 0.62rem;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 600;
  border: 1px solid var(--pss-border);
  background: var(--pss-panel);
  color: var(--pss-fg-secondary);
}

.pss-difficulty {
  border-color: var(--pss-accent-text);
  background: var(--pss-soft);
  color: var(--pss-accent-text);
}

.pss-difficulty[data-diff="Easy"],
.pss-difficulty[data-diff="easy"] {
  border-color: var(--pss-success);
  background: var(--pss-success-soft);
  color: var(--pss-success);
}

.pss-difficulty[data-diff="Medium"],
.pss-difficulty[data-diff="medium"] {
  border-color: var(--pss-warn);
  background: var(--pss-warn-soft);
  color: var(--pss-warn);
}

.pss-difficulty[data-diff="Hard"],
.pss-difficulty[data-diff="hard"] {
  border-color: var(--pss-error);
  background: var(--pss-error-soft);
  color: var(--pss-error);
}

.pss-goal {
  margin: 0.45rem 0 0 0;
  padding: 0.48rem 0.78rem;
  background: var(--pss-panel);
  border: 1px solid var(--pss-border-subtle);
  border-radius: 6px;
}

.pss-goal-label {
  font-size: 0.66rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--pss-accent-text);
  text-transform: uppercase;
  margin-bottom: 0.08rem;
}

.pss-goal-text {
  color: var(--pss-fg);
  font-size: 0.88rem;
}

.pss-open-link {
  display: inline-block;
  padding: 0.24rem 0.68rem;
  background: var(--pss-accent);
  color: #FFFFFF !important;
  text-decoration: none;
  border-radius: 5px;
  font-weight: 600;
  font-size: 0.76rem;
  white-space: nowrap;
}

.pss-open-link:hover {
  background: var(--pss-accent-deep);
}

.pss-instruction {
  margin-top: 0.38rem;
  font-size: 0.78rem;
  color: var(--pss-muted);
}

#pss-answer-divider {
  border: 0;
  border-top: 1px solid var(--pss-border);
  margin: 0.32rem auto;
  max-width: 980px;
}

.pss-workspace-grid {
  display: grid;
  grid-template-columns: minmax(0, 0.86fr) minmax(0, 1.14fr);
  gap: 0.65rem;
  align-items: start;
}

.pss-ws-tools,
.pss-ws-actions {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.pss-panel {
  background: var(--pss-panel);
  border: 1px solid var(--pss-border-subtle);
  border-radius: 6px;
  padding: 0.62rem 0.78rem;
  margin-bottom: 0;
}

.pss-ref-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem;
  border-bottom: 1px solid var(--pss-border);
  margin-bottom: 0.5rem;
}

.pss-ref-tab {
  background: transparent;
  border: none;
  border-bottom: 2px solid transparent;
  color: var(--pss-muted);
  padding: 0.28rem 0.55rem 0.42rem 0.55rem;
  font-size: 0.76rem;
  font-weight: 600;
  cursor: pointer;
}

.pss-ref-tab:hover {
  color: var(--pss-fg);
}

.pss-ref-tab.pss-ref-active {
  color: var(--pss-accent-text);
  border-bottom-color: var(--pss-accent-text);
}

.pss-ref-pane {
  display: none;
}

.pss-ref-pane.pss-ref-pane-active {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}

.pss-subbox {
  background: var(--pss-bg);
  border: 1px solid var(--pss-border-subtle);
  border-radius: 5px;
  padding: 0.48rem 0.65rem;
}

.pss-section-code {
  margin-top: 0.35rem;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.84rem;
  padding: 0.4rem 0.6rem;
  background: var(--pss-bg);
  border: 1px solid var(--pss-border);
  border-radius: 5px;
  color: var(--pss-fg);
  white-space: pre-wrap;
}

.pss-panel-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 0.65rem;
  margin-bottom: 0.48rem;
}

.pss-section-title {
  font-size: 0.78rem;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--pss-fg);
  text-transform: uppercase;
}

.pss-section-subtitle {
  font-size: 0.74rem;
  color: var(--pss-muted);
  margin-top: 0.08rem;
}

.pss-eval-counter {
  font-size: 0.74rem;
  font-weight: 600;
  color: var(--pss-muted);
  padding: 0.16rem 0.55rem;
  border-radius: 999px;
  border: 1px solid var(--pss-border);
  background: var(--pss-bg);
  white-space: nowrap;
}

.pss-eval-counter.pss-counter-active {
  border-color: var(--pss-accent-text);
  background: var(--pss-soft);
  color: var(--pss-accent-text);
}

.pss-checklist-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.28rem;
}

.pss-check-item {
  display: flex;
  align-items: flex-start;
  gap: 0.4rem;
  padding: 0.28rem 0.46rem;
  border: 1px solid var(--pss-border-subtle);
  border-radius: 5px;
  background: var(--pss-bg);
  cursor: pointer;
  font-size: 0.77rem;
  color: var(--pss-fg);
  transition: border-color 0.12s ease, background 0.12s ease;
  user-select: none;
}

.pss-check-item:hover {
  border-color: var(--pss-accent-text);
}

.pss-check-item.pss-checked {
  border-color: var(--pss-accent);
  background: var(--pss-soft);
}

.pss-crit-checkbox {
  position: absolute;
  opacity: 0;
  width: 1px;
  height: 1px;
  margin: 0;
}

.pss-check-box {
  flex: 0 0 16px;
  width: 16px;
  height: 16px;
  margin-top: 2px;
  border-radius: 4px;
  border: 1.5px solid var(--pss-muted);
  background: var(--pss-bg);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  transition: background 0.12s ease, border-color 0.12s ease;
}

.pss-crit-checkbox:focus-visible + .pss-check-box {
  outline: 2px solid var(--pss-accent-text);
  outline-offset: 2px;
}

.pss-crit-checkbox:checked + .pss-check-box {
  background: var(--pss-accent);
  border-color: var(--pss-accent);
}

.pss-crit-checkbox:checked + .pss-check-box::after {
  content: "";
  width: 4px;
  height: 8px;
  border: solid #FFFFFF;
  border-width: 0 2px 2px 0;
  transform: rotate(45deg);
  margin-bottom: 2px;
}

.pss-check-label {
  flex: 1;
  line-height: 1.35;
}

.pss-outcome-block {
  margin-top: 0.42rem;
  padding-top: 0.4rem;
  border-top: 1px solid var(--pss-border-subtle);
}

.pss-outcome-label {
  font-size: 0.67rem;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--pss-muted);
  margin-bottom: 0.26rem;
}

.pss-eval-buttons {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border: 1px solid var(--pss-border);
  border-radius: 6px;
  overflow: hidden;
  background: var(--pss-bg);
}

.pss-eval-btn {
  padding: 0.26rem 0.4rem;
  border: none;
  border-right: 1px solid var(--pss-border);
  background: var(--pss-bg);
  color: var(--pss-fg-secondary);
  font-size: 0.74rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.12s ease, color 0.12s ease;
}

.pss-eval-btn:last-child {
  border-right: none;
}

.pss-eval-btn:hover {
  background: var(--pss-soft);
  color: var(--pss-fg);
}

.pss-eval-btn:focus-visible, .pss-btn:focus-visible, .pss-ref-tab:focus-visible {
  outline: 2px solid var(--pss-accent-text);
  outline-offset: -2px;
}

.pss-eval-btn.pss-eval-active {
  background: var(--pss-accent);
  color: #FFFFFF;
  font-weight: 600;
}

.pss-eval-saved {
  margin-top: 0.36rem;
  padding: 0.3rem 0.56rem;
  border-radius: 5px;
  background: var(--pss-success-soft);
  border: 1px solid var(--pss-success);
  color: var(--pss-fg);
  font-size: 0.75rem;
  font-weight: 500;
}

.pss-progression {
  padding-top: 0.42rem;
  border-top: 1px solid var(--pss-border-subtle);
}

.pss-buttons {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.42rem;
}

.pss-btn {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.04rem;
  padding: 0.38rem 0.62rem;
  border: 1px solid var(--pss-border);
  background: var(--pss-bg);
  color: var(--pss-fg);
  border-radius: 6px;
  cursor: pointer;
  text-align: left;
  transition: border-color 0.14s ease, background 0.14s ease;
}

.pss-btn-title {
  font-size: 0.86rem;
  font-weight: 600;
}

.pss-btn-hint {
  font-size: 0.71rem;
  color: var(--pss-muted);
}

.pss-repeat:hover:not(:disabled) {
  border-color: var(--pss-accent-text);
  background: var(--pss-soft);
}

.pss-move-on {
  background: var(--pss-accent);
  border-color: var(--pss-accent);
  color: #FFFFFF;
}

.pss-move-on .pss-btn-hint {
  color: rgba(255, 255, 255, 0.9);
}

.pss-move-on:hover:not(:disabled) {
  background: var(--pss-accent-deep);
  border-color: var(--pss-accent-deep);
}

.pss-mark-for-later:hover:not(:disabled) {
  border-color: var(--pss-warn);
  background: var(--pss-warn-soft);
}

.pss-btn:disabled {
  background: var(--pss-disabled-bg);
  color: var(--pss-disabled-fg);
  border-color: var(--pss-border-subtle);
  cursor: not-allowed;
}

.pss-progression-note {
  font-size: 0.74rem;
  color: var(--pss-muted);
  margin-top: 0.38rem;
}

.pss-progression-note.pss-status-error {
  color: var(--pss-error);
  font-weight: 600;
}

.pss-mobile-companion {
  margin-top: 0.45rem;
  padding: 0.45rem 0.62rem;
  background: var(--pss-bg);
  border: 1px solid var(--pss-border);
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.pss-mobile-companion[hidden] {
  display: none;
}

.pss-mobile-text {
  font-size: 0.74rem;
  color: var(--pss-muted);
  flex: 1 1 200px;
}

.pss-mobile-copy-btn {
  padding: 0.34rem 0.68rem;
  font-size: 0.74rem;
  font-weight: 600;
  border-radius: 5px;
  border: 1px solid var(--pss-border);
  background: var(--pss-panel);
  color: var(--pss-fg);
}

.pss-next-title {
  font-weight: 600;
  color: var(--pss-fg);
  margin-top: 0.3rem;
}

.pss-completion {
  color: var(--pss-success);
  font-weight: 700;
  font-size: 1rem;
  margin-top: 0.3rem;
}

.pss-completion-guide {
  font-size: 0.84rem;
  color: var(--pss-muted);
  margin-top: 0.25rem;
}

.pss-section-text {
  color: var(--pss-fg);
  white-space: pre-wrap;
  margin-top: 0.35rem;
  font-size: 0.92rem;
}

.pss-obsidian-link {
  display: inline-block;
  margin-top: 0.3rem;
  color: var(--pss-accent-text);
  text-decoration: underline;
}

.pss-toast {
  position: fixed;
  top: 6px;
  left: 50%;
  transform: translateX(-50%);
  max-width: 420px;
  padding: 0.44rem 0.9rem;
  background: var(--pss-accent);
  color: #FFFFFF;
  border-radius: 7px;
  font-size: 0.78rem;
  font-weight: 600;
  line-height: 1.35;
  overflow-wrap: break-word;
  z-index: 9999;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25);
}

@media (prefers-reduced-motion: reduce) {
  .pss-btn,
  .pss-chip,
  .pss-check-item,
  .pss-toast,
  .pss-progress-fill {
    transition: none !important;
    animation: none !important;
  }
}

@media (max-width: 760px) {
  .pss-workspace-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 600px) {
  .pss-card, .pss-back {
    padding: 0.78rem;
  }
  .pss-topbar {
    flex-direction: column;
    align-items: flex-start;
  }
  .pss-problem-title {
    font-size: 1.15rem;
  }
  .pss-panel-header {
    flex-wrap: wrap;
  }
  .pss-checklist-grid {
    grid-template-columns: 1fr;
  }
  .pss-eval-buttons {
    grid-template-columns: 1fr;
  }
  .pss-eval-btn {
    border-right: none;
    border-bottom: 1px solid var(--pss-border);
    min-height: 44px;
    padding: 0.5rem 0.65rem;
    text-align: left;
  }
  .pss-eval-btn:last-child {
    border-bottom: none;
  }
  .pss-check-item {
    min-height: 44px;
    padding: 0.5rem 0.62rem;
    align-items: center;
  }
  .pss-ref-tab,
  .pss-open-link,
  .pss-mobile-copy-btn {
    min-height: 40px;
    display: inline-flex;
    align-items: center;
  }
  .pss-buttons {
    grid-template-columns: 1fr;
  }
  .pss-btn {
    width: 100%;
    min-height: 46px;
    padding: 0.52rem 0.72rem;
  }
}

@media (max-width: 480px) {
  .pss-card, .pss-back {
    padding: 0.58rem 0.65rem;
  }
  .pss-panel {
    padding: 0.52rem 0.58rem;
  }
  .pss-problem-title {
    font-size: 1.06rem;
  }
  .pss-toast {
    max-width: calc(100vw - 24px);
    font-size: 0.74rem;
  }
}
"""


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------

def generate_qfmt() -> str:
    """Return the qfmt (front-of-card) HTML for the note type.

    The string contains Anki {{field}} placeholders. Anki substitutes
    field values at render time.
    """
    return QFMT_TEMPLATE


def generate_afmt() -> str:
    """Return the afmt (back-of-card) HTML for the note type.

    Includes {{FrontSide}} at the top so the front content is repeated,
    then adds the self-evaluation, progression buttons, next-problem
    preview, and optional resources sections.
    """
    return Afmt_TEMPLATE


def generate_css() -> str:
    """Return the CSS for the note type.

    Rawdah palette supporting light + dark themes via :root and .night_mode.
    Responsive scaling for narrow viewports.
    """
    return CSS_TEMPLATE


_SCRIPT_BLOCK_RE = _re.compile(r"<script\b[^>]*>.*?</script>", _re.DOTALL | _re.IGNORECASE)
_MUSTACHE_SECTION_RE = _re.compile(r"\{\{([#^])([A-Za-z0-9_]+)\}\}(.*?)\{\{/\2\}\}", _re.DOTALL)
_MUSTACHE_VAR_RE = _re.compile(r"\{\{([A-Za-z0-9_]+)\}\}")


def _eval_mustache_template(template_html: str, fields: Dict[str, str]) -> str:
    """Render an Anki card template with single-pass HTML-escaped field substitution."""
    out = _SCRIPT_BLOCK_RE.sub("", template_html or "")

    def _section_repl(match: _re.Match[str]) -> str:
        kind, key, body = match.group(1), match.group(2), match.group(3)
        truthy = bool((fields.get(key) or "").strip())
        if (kind == "#" and truthy) or (kind == "^" and not truthy):
            return body
        return ""

    # Resolve nested or flat Mustache conditional blocks iteratively cleanly.
    for _ in range(8):
        updated = _MUSTACHE_SECTION_RE.sub(_section_repl, out)
        if updated == out:
            break
        out = updated

    return _MUSTACHE_VAR_RE.sub(
        lambda m: _html.escape(fields.get(m.group(1), ""), quote=True),
        out,
    )


def render_template_preview_parts(seq: Sequence) -> Tuple[str, str]:
    """Render ``(front_html, back_html)`` cleanly from a Sequence snapshot."""
    derived = derive_index_fields(seq)
    front_html = _eval_mustache_template(generate_qfmt(), derived)
    afmt_without_front = generate_afmt().replace("{{FrontSide}}", "", 1)
    back_html = _eval_mustache_template(afmt_without_front, derived)
    return (front_html, back_html)


def render_sequence_preview_html(
    seq: Sequence,
    *,
    dark_mode: bool = False,
    qtextbrowser_safe: bool = False,
) -> str:
    """Render self-contained Rawdah Light/Dark HTML for WebView or QTextBrowser card previews."""
    t = get_tokens(dark_mode)
    derived = derive_index_fields(seq)

    def _val(key: str, fallback: str = "") -> str:
        raw = (derived.get(key) or "").strip()
        if not raw and fallback:
            return f'<span style="color:{t.text_muted};font-style:italic;">{_html.escape(fallback)}</span>'
        return _html.escape(raw, quote=True)

    seq_title = _val("SequenceTitle", "(Untitled sequence)")
    topic = _val("Topic", "No topic")
    prob_title = _val("CurrentProblem", "(No problem title yet)")
    difficulty = _val("Difficulty", "Medium")
    platform = _val("Platform", "Custom")
    subtopic = (derived.get("CurrentProblemTopic") or "").strip()
    url = (derived.get("ProblemURL") or "").strip()
    goal_raw = (derived.get("LearningGoal") or "").strip()
    goal_html = (
        _html.escape(goal_raw, quote=True).replace("\n", "<br>")
        if goal_raw
        else f'<span style="color:{t.text_muted};font-style:italic;">(No learning goal yet)</span>'
    )
    prob_num = _html.escape(derived.get("ProblemNumber") or "1")
    total_probs = _html.escape(derived.get("TotalProblems") or "1")
    next_prob = (derived.get("NextProblem") or "").strip()
    d_bg, d_bd, d_fg = difficulty_pill_colors(derived.get("Difficulty") or "Medium", dark_mode=dark_mode)

    subtopic_badge = (
        f' &nbsp;<span style="background:{t.bg_secondary};color:{t.text_secondary};'
        f'border:1px solid {t.border};padding:2px 8px;border-radius:4px;font-size:11px;">'
        f'{_html.escape(subtopic, quote=True)}</span>'
        if subtopic
        else ""
    )
    url_row = (
        f'<div style="margin-top:8px;font-size:12px;">'
        f'<a href="{_html.escape(url, quote=True)}" style="color:{t.primary_accent_text};font-weight:600;text-decoration:none;">Open problem &#8599;</a>'
        f' <span style="color:{t.text_muted};">({_html.escape(url, quote=True)})</span></div>'
        if url
        else ""
    )

    if qtextbrowser_safe:
        def _qt_box(title_txt: str, val_html: str) -> str:
            return (
                f'<table width="100%" cellspacing="0" cellpadding="8" '
                f'style="margin-top:8px;background-color:{t.bg_primary};border:1px solid {t.border};">'
                f'<tr><td><div style="font-size:10px;font-weight:700;color:{t.primary_accent_text};">{title_txt}</div>'
                f'<div style="margin-top:3px;color:{t.text_primary};">{val_html}</div></td></tr></table>'
            )

        opt_tables = []
        for label, field_key in (
            ("EXPECTED COMPLEXITY", "CurrentExpectedComplexity"),
            ("HINTS", "CurrentHints"),
            ("NOTES", "CurrentNotes"),
        ):
            f_val = (derived.get(field_key) or "").strip()
            if f_val:
                esc_val = _html.escape(f_val, quote=True).replace("\n", "<br>")
                opt_tables.append(_qt_box(label, esc_val))
        obs_val = (derived.get("ObsidianURL") or "").strip()
        if obs_val:
            opt_tables.append(
                _qt_box(
                    "OBSIDIAN REFERENCE",
                    f'<a href="obsidian://open?vault={_html.escape(obs_val, quote=True)}" style="color:{t.primary_accent_text};">{_html.escape(obs_val, quote=True)}</a>',
                )
            )
        up_next_qt = (
            f'<b>{_html.escape(next_prob, quote=True)}</b>'
            if next_prob
            else f'<span style="color:{t.success};font-weight:700;">Sequence complete — all problems finished.</span>'
        )
        return f"""<html><body style="margin:12px;background-color:{t.bg_primary};color:{t.text_primary};font-family:sans-serif;font-size:12.5px;">
          <div style="font-size:10.5px;font-weight:700;color:{t.primary_accent_text};margin-bottom:4px;">CARD FRONT PREVIEW</div>
          <table width="100%" cellspacing="0" cellpadding="12" style="background-color:{t.surface_elevated};border:1px solid {t.border};">
            <tr><td>
              <table width="100%" cellspacing="0" cellpadding="0"><tr>
                <td><span style="font-size:10px;font-weight:700;color:{t.primary_accent_text};">PROBLEM SOLVING &rsaquo;</span> <b>{seq_title}</b> <span style="color:{t.text_muted};">&middot; {topic}</span></td>
                <td align="right"><span style="font-size:11.5px;color:{t.text_secondary};">Problem <b>{prob_num}</b> / <b>{total_probs}</b></span></td>
              </tr></table>
              <h2 style="margin:8px 0 4px 0;font-size:17px;">{prob_title}</h2>
              <div>
                <span style="background-color:{d_bg};color:{d_fg};font-size:11px;font-weight:600;padding:2px 7px;">{difficulty}</span>
                &nbsp;<span style="background-color:{t.bg_secondary};color:{t.text_secondary};font-size:11px;padding:2px 7px;">{platform}</span>
              </div>
              {url_row}
              {_qt_box("LEARNING OBJECTIVE", goal_html)}
            </td></tr>
          </table>
          <div style="font-size:10.5px;font-weight:700;color:{t.primary_accent_text};margin:12px 0 4px 0;">CARD BACK PREVIEW</div>
          <table width="100%" cellspacing="0" cellpadding="12" style="background-color:{t.surface_elevated};border:1px solid {t.border};">
            <tr><td>
              {_qt_box("UP NEXT IN SEQUENCE", up_next_qt)}
              {"".join(opt_tables)}
              <div style="margin-top:10px;font-size:11.5px;color:{t.text_muted};">
                In Anki Desktop Reviewer, this side includes interactive 6-item self-evaluation checkboxes, 3 outcomes, and <b>Repeat / Move on / Mark for later</b>.
              </div>
            </td></tr>
          </table>
        </body></html>"""

    # Chromium WebView rich editorial preview mirroring the live Reviewer card
    optional_sections = []
    for label, field_key in (
        ("Expected Complexity", "CurrentExpectedComplexity"),
        ("Hints", "CurrentHints"),
        ("Notes", "CurrentNotes"),
    ):
        f_val = (derived.get(field_key) or "").strip()
        if f_val:
            esc_val = _html.escape(f_val, quote=True).replace("\n", "<br>")
            is_cpx = "Complexity" in label
            val_style = (
                f"font-family:ui-monospace,Menlo,monospace;font-size:11.5px;background:{t.bg_primary};"
                f"border:1px solid {t.border_subtle};border-radius:5px;padding:5px 8px;display:inline-block;"
                if is_cpx
                else "font-size:12px;"
            )
            optional_sections.append(
                f'<div style="padding:8px 0;border-bottom:1px solid {t.border_subtle};">'
                f'<div style="font-size:10px;font-weight:700;letter-spacing:0.06em;color:{t.text_muted};text-transform:uppercase;margin-bottom:3px;">{label}</div>'
                f'<div style="color:{t.text_primary};white-space:pre-wrap;{val_style}">{esc_val}</div></div>'
            )

    obs_val = (derived.get("ObsidianURL") or "").strip()
    if obs_val:
        optional_sections.append(
            f'<div style="padding:8px 0;border-bottom:1px solid {t.border_subtle};">'
            f'<div style="font-size:10px;font-weight:700;letter-spacing:0.06em;color:{t.text_muted};text-transform:uppercase;margin-bottom:3px;">Obsidian Reference</div>'
            f'<div><a href="obsidian://open?vault={_html.escape(obs_val, quote=True)}" '
            f'style="color:{t.primary_accent_text};font-size:12px;">{_html.escape(obs_val, quote=True)}</a></div></div>'
        )

    up_next_html = (
        f'<div style="font-weight:600;font-size:12.5px;color:{t.text_primary};">{_html.escape(next_prob, quote=True)}</div>'
        if next_prob
        else f'<div style="font-weight:600;font-size:12px;color:{t.success};">Sequence complete — all problems finished.</div>'
    )

    crit_preview_rows = "".join(
        f'<div style="display:flex;align-items:center;gap:6px;padding:4px 7px;border:1px solid {t.border_subtle};'
        f'border-radius:4px;background:{t.surface_elevated};font-size:11px;color:{t.text_secondary};margin-bottom:4px;">'
        f'<span style="width:11px;height:11px;border:1px solid {t.border};border-radius:3px;display:inline-block;flex-shrink:0;"></span>'
        f'<span>{_html.escape(label, quote=True)}</span></div>'
        for _cid, label in SELF_EVALUATION_CRITERIA
    )

    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="background:{t.bg_primary};color:{t.text_primary};font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;font-size:13px;line-height:1.45;margin:14px;">
  <div style="font-size:10px;font-weight:700;letter-spacing:0.08em;color:{t.text_muted};text-transform:uppercase;margin-bottom:6px;">Card Front Preview</div>
  <div style="background:{t.surface_elevated};border:1px solid {t.border};border-radius:8px;padding:14px 16px;">
    <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid {t.border_subtle};padding-bottom:8px;">
      <div>
        <span style="font-size:10px;font-weight:700;letter-spacing:0.08em;color:{t.primary_accent_text};text-transform:uppercase;">PROBLEM SOLVING</span>
        <span style="color:{t.text_muted};">&nbsp;&rsaquo;&nbsp;</span>
        <span style="font-weight:600;color:{t.text_primary};">{seq_title}</span>
        <span style="color:{t.text_muted};">&nbsp;&middot;&nbsp;{topic}</span>
      </div>
      <span style="background:{t.bg_primary};border:1px solid {t.border};padding:2px 8px;border-radius:5px;font-size:11px;color:{t.text_secondary};font-variant-numeric:tabular-nums;">
        Problem <b style="color:{t.primary_accent_text};">{prob_num}</b> / <b>{total_probs}</b>
      </span>
    </div>
    <div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;gap:10px;">
      <div style="font-size:17px;font-weight:700;color:{t.text_primary};">{prob_title}</div>
      {f'<a href="{_html.escape(url, quote=True)}" style="background:{t.primary};color:#fff;padding:4px 10px;border-radius:5px;font-size:11px;font-weight:600;text-decoration:none;white-space:nowrap;">Open problem &#8599;</a>' if url else ''}
    </div>
    <div style="margin-top:6px;">
      <span style="background:{d_bg};color:{d_fg};border:1px solid {d_bd};padding:1.5px 8px;border-radius:999px;font-size:11px;font-weight:600;">{difficulty}</span>
      &nbsp;<span style="background:{t.bg_secondary};color:{t.text_secondary};border:1px solid {t.border};padding:1.5px 8px;border-radius:999px;font-size:11px;">{platform}</span>
      {subtopic_badge}
    </div>
    <div style="margin-top:11px;padding-top:9px;border-top:1px solid {t.border_subtle};">
      <div style="font-size:10px;font-weight:700;letter-spacing:0.06em;color:{t.text_muted};text-transform:uppercase;margin-bottom:2px;">Learning Objective</div>
      <div style="color:{t.text_primary};font-size:13px;">{goal_html}</div>
    </div>
    <div style="margin-top:8px;font-size:11px;color:{t.text_muted};">Attempt the problem independently before flipping the card.</div>
  </div>

  <div style="font-size:10px;font-weight:700;letter-spacing:0.08em;color:{t.text_muted};text-transform:uppercase;margin:14px 0 6px 0;">Card Back Preview</div>
  <div style="background:{t.surface_elevated};border:1px solid {t.border};border-radius:8px;padding:14px 16px;">
    <div style="display:grid;grid-template-columns:1.02fr 0.98fr;gap:16px;align-items:start;">
      <div>
        <div style="padding-bottom:8px;border-bottom:1px solid {t.border_subtle};">
          <div style="font-size:10px;font-weight:700;letter-spacing:0.06em;color:{t.text_muted};text-transform:uppercase;margin-bottom:3px;">Up Next In Sequence</div>
          {up_next_html}
        </div>
        {"".join(optional_sections)}
      </div>
      <div style="padding:10px 11px;background:{t.bg_primary};border:1px solid {t.border_subtle};border-radius:6px;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
          <span style="font-size:10px;font-weight:700;letter-spacing:0.05em;color:{t.text_primary};text-transform:uppercase;">Interactive Reviewer Console</span>
          <span style="font-size:10px;color:{t.text_muted};">0 / 6</span>
        </div>
        {crit_preview_rows}
        <div style="display:grid;grid-template-columns:repeat(3,1fr);border:1px solid {t.border};border-radius:5px;overflow:hidden;margin:6px 0;font-size:10px;text-align:center;color:{t.text_secondary};background:{t.surface_elevated};">
          <span style="padding:4px 2px;border-right:1px solid {t.border};">Solved solo</span>
          <span style="padding:4px 2px;border-right:1px solid {t.border};">With hints</span>
          <span style="padding:4px 2px;">Struggled</span>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1.15fr 1fr;gap:5px;font-size:10.5px;font-weight:600;text-align:center;">
          <span style="padding:5px 4px;border:1px solid {t.border};border-radius:5px;background:{t.surface_elevated};color:{t.text_primary};">&#8635; Repeat</span>
          <span style="padding:5px 4px;border:1px solid {t.primary};border-radius:5px;background:{t.primary};color:#fff;">&#8594; Move on</span>
          <span style="padding:5px 4px;border:1px solid {t.border};border-radius:5px;background:{t.surface_elevated};color:{t.text_primary};">Mark later</span>
        </div>
      </div>
    </div>
  </div>
</body>
</html>"""


LEGACY_COMPAT_SCRIPT: str = """<script data-pss-compat="1">
(function() {
  if (typeof window.pssShowFeedback !== 'function') {
    window.pssShowFeedback = function(message, isError) {
      var existing = document.querySelectorAll('.pss-toast');
      existing.forEach(function(t) { if (t.parentNode) t.parentNode.removeChild(t); });
      var toast = document.createElement('div');
      toast.className = 'pss-toast';
      if (isError) toast.style.background = '#B91C1C';
      toast.textContent = message;
      document.body.appendChild(toast);
      var statusEl = document.getElementById('pss-progression-status') || document.querySelector('.pss-progression-note');
      if (statusEl) statusEl.textContent = message;
      setTimeout(function() { if (toast.parentNode) toast.parentNode.removeChild(toast); }, 3200);
    };
  }
  if (typeof window.pssEnableButtons !== 'function') {
    window.pssEnableButtons = function() {
      document.querySelectorAll('.pss-btn').forEach(function(b) { b.disabled = false; });
    };
  }
  if (typeof window.pssApplyProgressionState !== 'function') {
    window.pssApplyProgressionState = function(state) {
      if (!state) { window.pssEnableButtons(); return; }
      var map = [
        ['.pss-num', 'ProblemNumber'],
        ['.pss-total', 'TotalProblems'],
        ['.pss-problem-title', 'CurrentProblem'],
        ['.pss-difficulty', 'Difficulty'],
        ['.pss-platform', 'Platform'],
        ['.pss-goal-text', 'LearningGoal']
      ];
      map.forEach(function(pair) {
        var el = document.querySelector(pair[0]);
        if (el && state[pair[1]] !== undefined) el.textContent = state[pair[1]];
      });
      var nextWrap = document.querySelector('.pss-next');
      if (nextWrap) {
        nextWrap.innerHTML = state.NextProblem
          ? '<div class="pss-section-title">Next problem</div><div class="pss-next-title"></div>'
          : '<div class="pss-section-title">Next problem</div><div class="pss-completion">Sequence complete.</div>';
        if (state.NextProblem) {
          var nt = nextWrap.querySelector('.pss-next-title');
          if (nt) nt.textContent = state.NextProblem;
        }
      }
      window.pssEnableButtons();
    };
    window.pssRefresh = window.pssApplyProgressionState;
  }
  // Replace premature optimistic legacy pssAction if legacy template was active
  if (typeof window.pssAction === 'function') {
    window.pssAction = function(action) {
      document.querySelectorAll('.pss-btn').forEach(function(b) { b.disabled = true; });
      if (typeof pycmd !== 'function') {
        alert('Progression actions require Anki Desktop.');
        window.pssEnableButtons();
        return;
      }
      pycmd('pss:' + action);
    };
  }
  window.pssEnableButtons();
})();
</script>"""


def field_definitions() -> list:
    """Return the list of field-definition dicts suitable for
    `notetype.set_fields(...)`.

    Order matters: SequenceState comes first (canonical), then the 11
    derived index fields in legacy Practice Queue order so migration
    preserves values.
    """
    return [{"name": name} for name in ALL_FIELD_NAMES]


def template_definitions() -> list:
    """Return the list of card-template-definition dicts suitable for
    `notetype.set_templates(...)`. v1 has exactly one card template.
    """
    return [
        {
            "name": CARD_TEMPLATE_NAME,
            "qfmt": generate_qfmt(),
            "afmt": generate_afmt(),
        }
    ]


# ---------------------------------------------------------------------------
# Note type construction (deferred to notetype.py; here for completeness)
# ---------------------------------------------------------------------------

def build_notetype_dict() -> dict:
    """Return a notetype dict suitable for `mw.col.models.new(...)`.

    This is the canonical shape of the note type. The `notetype.py`
    module uses this to create the notetype if it doesn't exist.
    """
    return {
        "id": NOTE_TYPE_ID,
        "name": NOTE_TYPE_NAME,
        "type": 0,  # 0 = standard (non-cloze)
        "req": [[0, "all", [0]]],  # require the first field
        "flds": [
            {"name": name, "ord": i, "sticky": False, "rtl": False,
             "font": "Arial", "size": 20, "media": []}
            for i, name in enumerate(ALL_FIELD_NAMES)
        ],
        "tmpls": [
            {
                "name": CARD_TEMPLATE_NAME,
                "ord": 0,
                "qfmt": generate_qfmt(),
                "afmt": generate_afmt(),
                "bqfmt": "",
                "bafmt": "",
                "did": None,
                "bfont": "",
                "bsize": 0,
            }
        ],
        "css": generate_css(),
        "vers": [],
        "sortf": 0,
    }
