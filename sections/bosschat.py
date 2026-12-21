"""Boss chat section: talk to a cloud boss model that hands work to the local worker as kanban cards."""
import settings
from sections import util
from sections.util import esc

TITLE = "Boss chat"
ANCHOR = "boss"
KEEP = True             # live refresh leaves this section alone, so the chat is never wiped
POSITION = "top"        # the first view (layout.VIEWS puts it in "chat")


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

    3. Otherwise the chat form (Boss wrote the markup below): the log, then a composer box with the message
       textarea, a New chat button, the spend line, the model picker and a round Send button. Tests rely on the ids
       (boss-form, boss-log, boss-new), the textarea's name/maxlength/required, and one <option> per model with the
       first selected.
    """
    if not getattr(util, "CONTEXT", {}).get("live"):
        return "<p class=\"muted\">Open the live board (build_dashboard.py --serve) to chat with the boss.</p>"
    
    if not settings.cloud_key_present():
        return "<p class=\"muted\">Boss chat needs an OpenRouter key: add OPENROUTER_API_KEY to the Hermes .env file, then restart the board.</p>"
    
    options = ""
    for model in settings.BOSS_MODELS:
        selected = 'selected' if model == settings.BOSS_MODELS[0] else ''
        options += f'<option value="{esc(model)}" {selected}>{esc(model)}</option>\n'
    
    import layout
    return f"""\
<form id="boss-form" class="boss-form">
  <div id="boss-log" class="boss-log" aria-live="polite"></div>
  <div class="composer">
    <textarea name="message" required maxlength="4000" rows="2" aria-label="Message the boss"
      placeholder="Message the boss… e.g. Have local summarise today's gateway log"></textarea>
    <div class="composer-bar">
      <button class="icon-btn" type="button" id="boss-new" title="New chat">{layout.icon("plus")}<span class="sr-only">New chat</span></button>
      <span class="boss-meta">Paid · OpenRouter · {esc(_spend_text())}</span>
      <label class="model-pick"><span class="sr-only">Boss model</span><select name="model">{options}</select></label>
      <button class="send-btn" type="submit" title="Send (Enter)">{layout.icon("send")}<span class="sr-only">Send</span></button>
    </div>
  </div>
  <p class="composer-note">The boss can run commands and edit files; local does the bulk of the work. Enter sends, Shift+Enter for a new line.</p>
</form>"""
