"""Chat section: a normal chat with one local model. No boss, no tools, no cards (see chat.py)."""
import settings
from sections import util
from sections.util import esc

TITLE = "Chat"
ANCHOR = "chat"
KEEP = True             # live refresh leaves this section alone, so the chat is never wiped


def render():
    if not getattr(util, "CONTEXT", {}).get("live"):
        return '<p class="muted">Open the live board (build_dashboard.py --serve) to chat.</p>'
    import chat
    try:
        models = chat.models()
    except (OSError, ValueError):
        return '<p class="muted">Ollama is not reachable. Start it, then reload this page.</p>'
    if not models:
        return '<p class="muted">No chat models installed yet: run "ollama pull" with a model name, then reload this page.</p>'
    default = chat.default_model([m["name"] for m in models])
    options = "".join(f'<option value="{esc(m["name"])}"{" selected" if m["name"] == default else ""}>'
                      f'{esc(m["name"])} · {m["size"] / 1e9:.1f} GB</option>' for m in models)
    import layout
    return f"""\
<form id="chat-form" class="boss-form">
  <div id="chat-log" class="boss-log" aria-live="off"></div>
  <div class="composer">
    <textarea name="message" required maxlength="{chat.MAX_MESSAGE}" rows="2" aria-label="Message the model" placeholder="Message the model…"></textarea>
    <div class="composer-bar">
      <button class="icon-btn" type="button" id="chat-new" title="New chat">{layout.icon("plus")}<span class="sr-only">New chat</span></button>
      <span class="boss-meta">Free · {esc(settings.runs_on())}</span>
      <label class="model-pick"><span class="sr-only">Model</span><select name="model">{options}</select></label>
      <button class="send-btn stop-btn" type="button" id="chat-stop" title="Stop" hidden>{layout.icon("stop")}<span class="sr-only">Stop</span></button>
      <button class="send-btn" type="submit" title="Send (Enter)">{layout.icon("send")}<span class="sr-only">Send</span></button>
    </div>
  </div>
  <p class="composer-note">Straight to the model: no boss, no tools, no cards. Enter sends, Shift+Enter for a new line.</p>
</form>"""
