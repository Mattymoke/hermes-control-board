"""Command center: pause/resume Hermes and create new cards from the browser."""
import os

from sections import util
from sections.util import esc, badge
import templates

TITLE = "Command center"
ANCHOR = "command"
POSITION = "top"     # shown above the tiles
KEEP = True          # live refresh must not wipe a half-typed form
WORKERS = ["local", "sysadmin", "coder", "researcher", "writer"]
FALLBACKS = ["coder", "researcher", "writer", "sysadmin"]


def _paused():
    return os.path.exists(os.path.expanduser("~/.hermes/ESTOP"))


def _options(values, selected):
    """Return <option> tags for each value; the one equal to selected gets the selected attribute."""
    parts = []
    for v in values:
        sel = ' selected' if esc(v) == selected else ''
        parts.append(f'<option value="{esc(v)}"{sel}>{esc(v)}</option>')
    return ''.join(parts)


def _status_panel():
    """Panel showing whether Hermes is running or paused, with the matching button.
    Running: badge("running", "done") and a button:
        <button class="btn danger" data-action="pause" data-confirm="Pause Hermes? No new cards will start until you resume.">Pause Hermes</button>
    Paused: badge("paused", "blocked") and a button:
        <button class="btn" data-action="resume">Resume Hermes</button>
    Wrap it as: <div class="panel"><h3>Hermes</h3><p>{badge}</p>{button}</div>"""
    paused = _paused()
    badge_html = badge("running", "done") if not paused else badge("paused", "blocked")
    button_html = '<button class="btn danger" data-action="pause" data-confirm="Pause Hermes? No new cards will start until you resume.">Pause Hermes</button>' if not paused else '<button class="btn" data-action="resume">Resume Hermes</button>'
    return f'<div class="panel"><h3>Hermes</h3><p>{badge_html}</p>{button_html}</div>'


def _new_card_form():
    """The new-card form. Must be exactly this structure (the browser script relies on the names):
    <form class="panel card-form" data-action="create_card">
      <h3>New card</h3>
      <label>Template <select class="template-picker" aria-label="Card template">{templates.options_html(esc)}</select></label>
      <label>Title <input name="title" required minlength="3" maxlength="120" placeholder="Summarise the gateway log"></label>
      <div class="row">
        <label>Worker <select name="assignee">{_options(WORKERS, "local")}</select></label>
        <label>Fallback <select name="fallback"><option value="">none</option>{_options(FALLBACKS, "coder")}</select></label>
      </div>
      <label>Instructions <textarea name="body" required rows="6" maxlength="20000" placeholder="Goal, inputs, steps, definition of done, output path"></textarea></label>
      <button class="btn primary" type="submit">Create card</button>
    </form>"""
    return f'<form class="panel card-form" data-action="create_card">\n  <h3>New card</h3>\n  <label>Template <select class="template-picker" aria-label="Card template">{templates.options_html(esc)}</select></label>\n  <label>Title <input name="title" required minlength="3" maxlength="120" placeholder="Summarise the gateway log"></label>\n  <div class="row">\n    <label>Worker <select name="assignee">{_options(WORKERS, "local")}</select></label>\n    <label>Fallback <select name="fallback"><option value="">none</option>{_options(FALLBACKS, "coder")}</select></label>\n  </div>\n  <label>Instructions <textarea name="body" required rows="6" maxlength="20000" placeholder="Goal, inputs, steps, definition of done, output path"></textarea></label>\n  <button class="btn primary" type="submit">Create card</button>\n  <script type="application/json" id="card-templates">{templates.json_data()}</script>\n</form>'


def render():
    if not getattr(util, "CONTEXT", {}).get("live"):
        return "<p>Controls work in the live board: run <code>python3 build_dashboard.py --serve</code> and open http://127.0.0.1:8787/</p>"
    return f'<div class="grid command-grid">{_status_panel()}{_new_card_form()}</div>'
