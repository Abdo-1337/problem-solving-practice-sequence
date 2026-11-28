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

QFMT_TEMPLATE: str = """<div class="pss-card">
  <div class="pss-eyebrow">PROBLEM SOLVING</div>

  <div class="pss-header">
    <div class="pss-sequence-title">{{SequenceTitle}}</div>
    <div class="pss-sequence-topic">{{Topic}}</div>
  </div>

  <div class="pss-progress">
    Problem <span class="pss-num">{{ProblemNumber}}</span> of
    <span class="pss-total">{{TotalProblems}}</span>
  </div>

  <h2 class="pss-problem-title">{{CurrentProblem}}</h2>

  <div class="pss-badges">
    <span class="pss-badge pss-difficulty">{{Difficulty}}</span>
    <span class="pss-badge pss-platform">{{Platform}}</span>
  </div>

  <div class="pss-goal">
    <div class="pss-goal-label">Goal</div>
    <div class="pss-goal-text">{{LearningGoal}}</div>
  </div>

  {{#ProblemURL}}<div class="pss-link-row">
    <a class="pss-open-link" href="{{ProblemURL}}" target="_blank" rel="noopener noreferrer">
      Open problem ↗
    </a>
  </div>{{/ProblemURL}}

  <div class="pss-instruction">
    Attempt the problem independently before flipping the card.
  </div>
</div>
"""


# ---------------------------------------------------------------------------
# afmt (back of the card)
# ---------------------------------------------------------------------------

Afmt_TEMPLATE: str = """{{FrontSide}}

<hr id="pss-answer-divider">

<div class="pss-back">
  <div class="pss-section">
    <div class="pss-section-title">Self-evaluation</div>
    <ul class="pss-checklist">
      <li>Did I solve it independently?</li>
      <li>Can I explain my approach in my own words?</li>
      <li>Did I test edge cases?</li>
      <li>Can I explain time and space complexity when relevant?</li>
    </ul>
  </div>

  <div class="pss-section pss-progression">
    <div class="pss-section-title">Progression <span class="pss-progress-hint">(does not grade the card)</span></div>
    <div class="pss-buttons">
      <button class="pss-btn pss-repeat" onclick="window.pssAction('repeat')">Repeat</button>
      <button class="pss-btn pss-move-on" onclick="window.pssAction('move_on')">Move on</button>
      <button class="pss-btn pss-mark-for-later" onclick="window.pssAction('mark_for_later')">Mark for later</button>
    </div>
    <div class="pss-progression-note">
      Repeat keeps the current problem. Move on advances to the next.
      Mark for later records a deferral but does NOT postpone the card.
    </div>
  </div>

  <div class="pss-section pss-next">
    <div class="pss-section-title">Next problem</div>
    {{#NextProblem}}<div class="pss-next-title">{{NextProblem}}</div>{{/NextProblem}}
    {{^NextProblem}}<div class="pss-completion">Sequence complete.</div>{{/NextProblem}}
  </div>

  {{#CurrentHints}}
  <div class="pss-section">
    <div class="pss-section-title">Hints</div>
    <div class="pss-section-text">{{CurrentHints}}</div>
  </div>
  {{/CurrentHints}}

  {{#CurrentNotes}}
  <div class="pss-section">
    <div class="pss-section-title">Notes</div>
    <div class="pss-section-text">{{CurrentNotes}}</div>
  </div>
  {{/CurrentNotes}}

  {{#CurrentExpectedComplexity}}
  <div class="pss-section">
    <div class="pss-section-title">Expected complexity</div>
    <div class="pss-section-text">{{CurrentExpectedComplexity}}</div>
  </div>
  {{/CurrentExpectedComplexity}}

  {{#ObsidianURL}}
  <div class="pss-section">
    <div class="pss-section-title">Obsidian</div>
    <a class="pss-obsidian-link" href="obsidian://open?vault={{ObsidianURL}}">{{ObsidianURL}}</a>
  </div>
  {{/ObsidianURL}}
</div>

<script>
(function() {
  // Bridge to Python via pycmd. Anki Desktop exposes window.pycmd().
  // On platforms without pycmd (AnkiDroid card JS has no Python bridge),
  // the action fails safely and tells the user to use Desktop.
  function pssAction(action) {
    // Disable all progression buttons immediately to prevent
    // duplicate-click. Re-enable on error so the user can retry.
    var btns = document.querySelectorAll('.pss-btn');
    btns.forEach(function(b) { b.disabled = true; });

    if (typeof pycmd !== 'function') {
      // No Python bridge available.
      alert('Progression actions require Anki Desktop. ' +
            'Open this card on Desktop to advance the sequence.');
      btns.forEach(function(b) { b.disabled = false; });
      return;
    }

    pycmd('pss:' + action);

    // Show a "Saved" toast. The actual state refresh happens when
    // Python calls back via webview.eval() (if refresh is enabled).
    var toast = document.createElement('div');
    toast.className = 'pss-toast';
    toast.textContent = 'Saved. Answer the card to continue.';
    document.body.appendChild(toast);
    setTimeout(function() {
      if (toast.parentNode) toast.parentNode.removeChild(toast);
    }, 3000);
  }

  window.pssAction = pssAction;

  // Optional refresh hook called by Python after a progression action
  // (when config.refresh_card_after_progression is true).
  window.pssRefresh = function() {
    // Re-read the rendered card's progress indicator. The actual values
    // are already in the DOM (they were written when the card was shown);
    // a refresh would re-fetch them. For v1 we keep this as a no-op
    // because the user typically answers the card and the next review
    // shows the new state.
  };
})();
</script>
"""


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------

CSS_TEMPLATE: str = """:root {
  --pss-bg: #FFFFFF;
  --pss-fg: #0F172A;
  --pss-muted: #64748B;
  --pss-accent: #0EA5E9;
  --pss-accent-deep: #0369A1;
  --pss-soft: #EFF6FF;
  --pss-border: #CBD5E1;
  --pss-success: #10B981;
}

.night_mode, :root.night_mode {
  --pss-bg: #0F172A;
  --pss-fg: #F1F5F9;
  --pss-muted: #94A3B8;
  --pss-accent: #38BDF8;
  --pss-accent-deep: #7DD3FC;
  --pss-soft: #1E293B;
  --pss-border: #334155;
  --pss-success: #34D399;
}

.pss-card, .pss-back {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto,
    "Helvetica Neue", Arial, sans-serif;
  max-width: 720px;
  margin: 0 auto;
  padding: 1.5rem;
  background: var(--pss-bg);
  color: var(--pss-fg);
  line-height: 1.55;
}

.pss-eyebrow {
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.12em;
  color: var(--pss-accent-deep);
  text-transform: uppercase;
  margin-bottom: 0.5rem;
}

.pss-header {
  margin-bottom: 1rem;
}

.pss-sequence-title {
  font-size: 1.5rem;
  font-weight: 700;
  color: var(--pss-fg);
}

.pss-sequence-topic {
  font-size: 0.95rem;
  color: var(--pss-muted);
}

.pss-progress {
  font-size: 1rem;
  color: var(--pss-muted);
  margin-bottom: 1rem;
  padding: 0.5rem 0.75rem;
  background: var(--pss-soft);
  border-radius: 6px;
  display: inline-block;
}

.pss-num, .pss-total {
  font-weight: 700;
  color: var(--pss-accent-deep);
}

.pss-problem-title {
  font-size: 1.5rem;
  font-weight: 600;
  margin: 1rem 0;
  color: var(--pss-fg);
}

.pss-badges {
  display: flex;
  gap: 0.5rem;
  margin-bottom: 1rem;
  flex-wrap: wrap;
}

.pss-badge {
  display: inline-block;
  padding: 0.25rem 0.75rem;
  border-radius: 12px;
  font-size: 0.85rem;
  font-weight: 500;
  border: 1px solid var(--pss-border);
  background: var(--pss-soft);
  color: var(--pss-fg);
}

.pss-difficulty {
  border-color: var(--pss-accent);
  color: var(--pss-accent-deep);
}

.pss-goal {
  margin: 1rem 0;
  padding: 0.75rem 1rem;
  background: var(--pss-soft);
  border-left: 3px solid var(--pss-accent);
  border-radius: 4px;
}

.pss-goal-label {
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.08em;
  color: var(--pss-accent-deep);
  text-transform: uppercase;
  margin-bottom: 0.25rem;
}

.pss-goal-text {
  color: var(--pss-fg);
}

.pss-link-row {
  margin: 1rem 0;
}

.pss-open-link {
  display: inline-block;
  padding: 0.6rem 1.2rem;
  background: var(--pss-accent);
  color: white !important;
  text-decoration: none;
  border-radius: 6px;
  font-weight: 600;
  font-size: 0.95rem;
}

.pss-open-link:hover {
  background: var(--pss-accent-deep);
}

.pss-instruction {
  margin-top: 1rem;
  font-size: 0.9rem;
  color: var(--pss-muted);
  font-style: italic;
}

#pss-answer-divider {
  border: 0;
  border-top: 1px solid var(--pss-border);
  margin: 1.5rem 0;
}

.pss-section {
  margin: 1rem 0;
}

.pss-section-title {
  font-size: 0.85rem;
  font-weight: 600;
  letter-spacing: 0.08em;
  color: var(--pss-muted);
  text-transform: uppercase;
  margin-bottom: 0.5rem;
}

.pss-checklist {
  list-style: disc;
  padding-left: 1.5rem;
  color: var(--pss-fg);
  margin: 0;
}

.pss-checklist li {
  margin: 0.25rem 0;
}

.pss-buttons {
  display: flex;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.pss-btn {
  padding: 0.5rem 1rem;
  border: 1px solid var(--pss-accent);
  background: var(--pss-bg);
  color: var(--pss-accent-deep);
  border-radius: 6px;
  font-weight: 500;
  cursor: pointer;
  font-size: 0.95rem;
  transition: background 0.15s ease, color 0.15s ease;
}

.pss-btn:hover:not(:disabled) {
  background: var(--pss-accent);
  color: white;
}

.pss-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.pss-move-on {
  background: var(--pss-accent);
  color: white;
}

.pss-move-on:hover:not(:disabled) {
  background: var(--pss-accent-deep);
}

.pss-progress-hint {
  font-weight: 400;
  color: var(--pss-muted);
  text-transform: none;
  letter-spacing: normal;
  font-size: 0.8rem;
}

.pss-progression-note {
  font-size: 0.8rem;
  color: var(--pss-muted);
  margin-top: 0.5rem;
  font-style: italic;
}

.pss-next-title {
  font-weight: 600;
  color: var(--pss-fg);
}

.pss-completion {
  color: var(--pss-success);
  font-weight: 600;
}

.pss-section-text {
  color: var(--pss-fg);
  white-space: pre-wrap;
}

.pss-obsidian-link {
  color: var(--pss-accent-deep);
  text-decoration: underline;
}

.pss-toast {
  position: fixed;
  bottom: 1rem;
  left: 50%;
  transform: translateX(-50%);
  padding: 0.6rem 1.2rem;
  background: var(--pss-accent-deep);
  color: white;
  border-radius: 6px;
  font-size: 0.9rem;
  z-index: 9999;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
}

@media (max-width: 600px) {
  .pss-card, .pss-back {
    padding: 1rem;
  }
  .pss-problem-title {
    font-size: 1.25rem;
  }
  .pss-buttons {
    flex-direction: column;
  }
  .pss-btn {
    width: 100%;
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

    White background, sky-blue accent. Supports light + dark themes via
    .night_mode selector. Responsive scaling for narrow viewports.
    """
    return CSS_TEMPLATE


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
