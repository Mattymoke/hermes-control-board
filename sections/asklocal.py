"""Ask local: a chat box to the free local model."""
from sections import util
from sections.util import esc
import settings

TITLE = "Ask local"
ANCHOR = "ask"
KEEP = True


def render():
    if not getattr(util, "CONTEXT", {}).get("live"):
        return "<p>Works in the live board (python3 build_dashboard.py --serve).</p>"
    try:
        import ask
        models = ask._installed()
    except Exception:
        return "<p>Ollama is not reachable, so the local model cannot answer right now.</p>"
    opts = "".join(f'<option value="{esc(m)}"{" selected" if m == ask.DEFAULT_MODEL else ""}>{esc(m)}</option>' for m in models)
    return f"""<form id="ask-form" class="panel card-form">
<label>Question <textarea name="prompt" required rows="4" maxlength="8000" placeholder="Explain this error, draft a message, summarise some text…"></textarea></label>
<div class="row"><label>Model <select name="model">{opts}</select></label>
<label>System prompt (optional) <input name="system" maxlength="2000" placeholder="You are a concise Linux expert."></label></div>
<button class="btn primary" type="submit">Ask</button> <span class="ask-meta muted">Free · {esc(settings.runs_on())} · waits if a worker is using the model</span>
</form>
<div id="ask-answer" class="panel ask-answer hidden"></div>"""
