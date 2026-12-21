"""Models: every model Ollama has installed, which are loaded in VRAM, and an Unload button."""
import json
import urllib.request

from sections import util
from sections.util import esc, fmt_bytes, badge, table
import settings

TITLE = "Local models"
ANCHOR = "models"
OLLAMA = settings.OLLAMA_URL


def _get(path):
    with urllib.request.urlopen(f"{OLLAMA}{path}", timeout=3) as r:
        return json.loads(r.read())


def _rows(tags, ps, live):
    """Build table rows.
    tags = the dict from /api/tags  ({"models": [{"name", "size", "modified_at", "details": {"family", "parameter_size", "quantization_level"}}]})
    ps   = the dict from /api/ps    ({"models": [{"name", "size_vram", "context_length", "expires_at"}]})
    live = True when the page is served live (only then show buttons).
    For each installed model (sorted by name) return a row of 7 safe-HTML cells:
      1. <b>name</b>
      2. family                                  (from details; "—" if missing)
      3. f"{parameter_size} · {quantization_level}"
      4. fmt_bytes(size)                         (disk size)
      5. if loaded: badge("loaded", "done") + " " + fmt_bytes(size_vram) + " VRAM"; else badge("idle", "muted")
      6. if loaded: context_length formatted with thousands separators + " ctx"; else "—"
      7. if loaded and live:
            <button class="btn small" data-action="unload_model" data-model="{name}" data-confirm="Unload {name} from VRAM? It reloads on next use.">Unload</button>
         else ""
    Every value goes through esc()."""
    # Build a dict of models that are currently running for quick lookup
    ps_models = {m["name"]: m for m in ps.get("models", [])}
    
    rows = []
    for model in sorted(tags.get("models", []), key=lambda x: x.get("name", "")):
        name = model.get("name", "")
        details = model.get("details", {})
        
        # Cell 1: name (bold)
        cell1 = f'<b>{esc(name)}</b>'
        
        # Cell 2: family (from details; "—" if missing)
        family = details.get("family", "") or "—\n"
        cell2 = esc(family)
        
        # Cell 3: parameter_size · quantization_level  
        param_size_str = details.get("parameter_size", 0)
        if isinstance(param_size_str, (int, float)):
            param_size = param_size_str  # treat as GB already
        else:
            # Parse string like "7B" or "9.0B" - extract numeric part and treat as bytes for consistency with size field
            import re
            m = re.match(r'^([\d.]+)', str(param_size_str))
            if m:
                param_size = float(m.group(1)) / 1e9  # convert to GB for display
            else:
                param_size = 0
        quant_level = details.get("quantization_level", "") or "—"
        cell3 = f"{esc(fmt_bytes(param_size))} · {esc(quant_level)}"
        
        # Cell 4: disk size (fmt_bytes(size))
        cell4 = esc(fmt_bytes(model.get("size", 0)))
        
        # Cell 5: loaded state
        if name in ps_models:
            vram = ps_models[name].get("size_vram", 0)
            cell5 = f'{badge("loaded", "done")} {esc(fmt_bytes(vram))} VRAM'
        else:
            cell5 = badge("idle", "muted")
        
        # Cell 6: context length if loaded (with thousands separators)
        if name in ps_models:
            ctx = ps_models[name].get("context_length", 0)
            cell6 = esc(f"{ctx:,}") + " ctx"
        else:
            cell6 = "—"
        
        # Cell 7: unload button if loaded and live
        if name in ps_models and live:
            btn = f'<button class="btn small" data-action="unload_model" data-model="{esc(name)}" data-confirm="Unload {esc(name)} from VRAM? It reloads on next use.">Unload</button>'
            cell7 = btn
        else:
            cell7 = ""
        
        rows.append([cell1, cell2, cell3, cell4, cell5, cell6, cell7])
    
    return rows


def render():
    try:
        tags, ps = _get("/api/tags"), _get("/api/ps")
    except Exception:
        return "<p>Ollama is not reachable.</p>"
    live = bool(getattr(util, "CONTEXT", {}).get("live"))
    total = sum(m.get("size", 0) for m in tags.get("models", []))
    head = f'<p class="muted">{len(tags.get("models", []))} models installed · {esc(fmt_bytes(total))} on disk</p>'
    return head + table(["Model", "Family", "Size", "On disk", "State", "Context", ""], _rows(tags, ps, live))
