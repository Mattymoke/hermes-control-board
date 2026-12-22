import os
import re
import sqlite3

import settings

from sections import util
from sections.util import esc, fmt_time, fmt_duration, badge, table

TITLE = "Team roster"
ANCHOR = "roster"
KANBAN_DB = settings.KANBAN_DB
ROLES = {
    "boss": "Plans requests and hands out cards",
    "local": "Summaries, extraction, short scripts, read-only checks",
    "sysadmin": "Linux, Docker, networking, home lab",
    "coder": "Multi-file code, debugging, tests",
    "researcher": "Web research, comparisons, docs",
    "writer": "Polished write-ups, emails, reports",
}


def _model_info(name):
    """Return (model, where) read from the worker's config.yaml."""
    path = settings.config_path(name)
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return "—", "—"
    def first(key):
        m = re.search(r'^  ' + key + r':\s*"?([^"\n]+)"?', text, re.MULTILINE)
        return m.group(1).strip() if m else ""
    model, base_url = first("default"), first("base_url")
    where = "Local GPU (free)" if ("127.0.0.1" in base_url or "localhost" in base_url) else "OpenRouter"
    return model or "—", where


UNCENSORED = ("abliterated", "uncensored", "heretic")


def _gb(n):
    return f"{n / 1e9:.1f} GB" if n else ""


def _price(p):
    if not p or p.get("in") is None:
        return ""
    return f"${p['in']:.2f}/${p['out']:.2f}"


def model_menu(name, current):
    """A <select> to switch this worker's model (Boss wrote this). Plain text when the board is not live or the
    worker is neither on Ollama nor OpenRouter. Options: installed Ollama models (local) or settings.CLOUD_MODELS
    with prices, plus "Other…" (cloud)."""
    import modelswitch
    kind = modelswitch.kind(name)
    if not getattr(util, "CONTEXT", {}).get("live") or not kind:
        return esc(current)
    opts = []
    if kind == "local":
        models = modelswitch.ollama_models()
        if not models:
            return esc(current) + ' <span class="muted small-text">(Ollama not answering)</span>'
        cur = modelswitch._norm(current)
        names = [m["name"] for m in models]
        if cur not in [modelswitch._norm(n) for n in names]:
            opts.append((current, f"{current} (not installed)", True, False))
        for m in models:
            if not m["tools"]:
                continue
            wild = any(w in m["name"].lower() for w in UNCENSORED)
            label = " · ".join(x for x in (m["name"], _gb(m["size"]), "no refusals" if wild else "") if x)
            opts.append((m["name"], label, modelswitch._norm(m["name"]) == cur, wild))
    else:
        prices = modelswitch.cached_prices()
        for mid in modelswitch.cloud_choices(current):
            label = " · ".join(x for x in (mid, _price(prices.get(mid))) if x)
            opts.append((mid, label, mid == current, False))
        opts.append(("__other__", "Other OpenRouter model…", False, False))
    html = "".join(f'<option value="{esc(v)}"{" selected" if sel else ""}{" data-wild=1" if wild else ""}>{esc(t)}</option>'
                   for v, t, sel, wild in opts)
    return (f'<select class="model-select" data-worker="{esc(name)}" data-current="{esc(current)}" '
            f'aria-label="Model for {esc(name)}" title="Prices: $ per million tokens in / out">{html}</select>')


def _run_stats():
    """Return {worker: {"runs", "done", "failed", "durations", "last", "now"}} from task_runs."""
    stats = {}
    conn = sqlite3.connect(f"file:{KANBAN_DB}?mode=ro", uri=True)
    rows = conn.execute(
        "SELECT r.profile, r.status, r.started_at, r.ended_at, t.title "
        "FROM task_runs r JOIN tasks t ON t.id = r.task_id").fetchall()
    conn.close()
    #   s = stats.setdefault(profile, {"runs": 0, "done": 0, "failed": 0, "durations": [], "last": None, "now": None})
    #   runs += 1
    #   done += 1 if status == "done"
    #   failed += 1 if status is one of: blocked, crashed, timed_out, failed, gave_up
    #   if started_at and ended_at: append ended_at - started_at to durations
    #   last = the largest of (ended_at or started_at) seen so far
    #   if status == "running": now = title
    for profile, status, started_at, ended_at, title in rows:
        s = stats.setdefault(profile, {"runs": 0, "done": 0, "failed": 0, "durations": [], "last": None, "now": None})
        s["runs"] += 1
        if status == "done":
            s["done"] += 1
        failed_statuses = ("blocked", "crashed", "timed_out", "failed", "gave_up")
        if status in failed_statuses:
            s["failed"] += 1
        if started_at and ended_at:
            dur = int(ended_at) - int(started_at)
            s["durations"].append(dur)
        ts = max(int(ended_at) if ended_at else int(started_at), 0)
        if s["last"] is None or ts > s["last"]:
            s["last"] = ts
        if status == "running":
            s["now"] = title
    return stats


def render():
    stats = _run_stats()
    rows = []
    for name in settings.PROFILES:
        role = ROLES.get(name, "")
        model, where = _model_info(name)
        s = stats.get(name)
        if name == "boss" or not s:
            now = badge("idle", "muted") if name != "boss" else badge("plans", "muted")
            runs = success = avg = last = "—"
        else:
            now = badge(s["now"], "running") if s["now"] else badge("idle", "muted")
            runs = str(s["runs"])
            success = f'{s["done"]}/{s["runs"]} ({100 * s["done"] // s["runs"]}%)' if s["runs"] else "—"
            avg = fmt_duration(sum(s["durations"]) / len(s["durations"])) if s["durations"] else "—"
            last = fmt_time(s["last"])
        menu = model_menu(name, model)
        if name == "boss" and "<select" in menu:
            menu += '<span class="model-note">Default for Hermes itself; Boss chat has its own picker</span>'
        rows.append([f"<b>{esc(name)}</b>", esc(role), menu, esc(where), now,
                     esc(runs), esc(success), esc(avg), esc(last)])
    return table(["Worker", "Role", "Model", "Where", "Now", "Runs", "Success", "Avg time", "Last active"], rows)
