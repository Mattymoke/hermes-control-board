"""Ask: interface to local models for answering questions."""
from sections.util import esc

TITLE = "Ask"
ANCHOR = "ask"


def render():
    return '''
<div class="ask-section" data-action="ask">
    <form action="/api/ask" method="post">
        <div style="margin-bottom: 0.5em;">
            <label for="ask-model">Model</label>
            <select name="model" id="ask-model">
                <option value="qwen3.5-9b-64k:latest">qwen3.5-9b-64k:latest</option>
            </select>
        </div>
        <div style="display:flex; gap:0.5em;">
            <input type="text" name="prompt" placeholder="Ask a question..." style="flex:1;">
            <button type="submit" class="btn">Ask</button>
        </div>
    </form>
    <div id="ask-result"></div>
</div>
'''
