"""Boss chat section: talk to a cloud boss model that hands work to the local worker as kanban cards."""
import settings
from sections import util
from sections.util import esc

TITLE = "Boss chat"
ANCHOR = "boss"
KEEP = True             # live refresh leaves this section alone, so the chat is never wiped
POSITION = "top"        # shown above the tiles


def _spend_text():
    """Boss wrote this: e.g. "$0.04 of $25 this month"."""
    try:
        import boss
        return f"${boss.month_spend():.2f} of ${settings.BUDGET_USD:.0f} this month"
    except Exception:
        return f"budget ${settings.BUDGET_USD:.0f} a month"


def render():
    """Return the section HTML. Three cases, checked in this order:

    1. Not live (util.CONTEXT.get("live") is falsy): return exactly
           <p class="muted">Open the live board (build_dashboard.py --serve) to chat with the boss.</p>

    2. No OpenRouter key (settings.cloud_key_present() is False): return exactly
           <p class="muted">Boss chat needs an OpenRouter key: add OPENROUTER_API_KEY to the Hermes .env file, then restart the board.</p>

    3. Otherwise return this form (one string; esc() every value you insert):
        <form id="boss-form" class="panel boss-form">
          <div id="boss-log" class="boss-log" aria-live="polite"></div>
          <textarea name="message" required maxlength="4000" rows="3"
            placeholder="Tell the boss what you need, e.g. Have local summarise today's gateway log"></textarea>
          <div class="row">
            <label>Boss model <select name="model">...one <option> per model in settings.BOSS_MODELS, value and text = the model name; the FIRST one has the selected attribute...</select></label>
            <button class="btn primary" type="submit">Send</button>
            <button class="btn" type="button" id="boss-new">New chat</button>
          </div>
          <span class="boss-meta muted">Paid · OpenRouter · {_spend_text()} · the boss can run commands and edit files; local does the bulk of the work</span>
        </form>
    """
    if not getattr(util, "CONTEXT", {}).get("live"):
        return "<p class=\"muted\">Open the live board (build_dashboard.py --serve) to chat with the boss.</p>"
    
    if not settings.cloud_key_present():
        return "<p class=\"muted\">Boss chat needs an OpenRouter key: add OPENROUTER_API_KEY to the Hermes .env file, then restart the board.</p>"
    
    options = ""
    for model in settings.BOSS_MODELS:
        selected = 'selected' if model == settings.BOSS_MODELS[0] else ''
        options += f'<option value="{esc(model)}" {selected}>{esc(model)}</option>\n'
    
    return f"""\
<form id="boss-form" class="panel boss-form">
  <div id="boss-log" class="boss-log" aria-live="polite"></div>
  <textarea name="message" required maxlength="4000" rows="3"
    placeholder="Tell the boss what you need, e.g. Have local summarise today's gateway log"></textarea>
  <div class="row">
    <label>Boss model <select name="model">{options}</select></label>
    <button class="btn primary" type="submit">Send</button>
    <button class="btn" type="button" id="boss-new">New chat</button>
  </div>
  <span class="boss-meta muted">Paid · OpenRouter · {esc(_spend_text())} · the boss can run commands and edit files; local does the bulk of the work</span>
</form>"""
