import os
import re
import sqlite3

from sections.util import esc, fmt_time, fmt_duration, badge, table

TITLE = "Team roster"
ANCHOR = "roster"
KANBAN_DB = "/home/matty/.hermes/kanban.db"
ROLES = {
    "boss": "Plans requests and hands out cards",
    "local": "Summaries, extraction, short scripts, read-only checks",
    "sysadmin": "CachyOS, Docker, networking, home lab",
    "coder": "Multi-file code, debugging, tests",
    "researcher": "Web research, comparisons, docs",
    "writer": "Polished write-ups, emails, reports",
}


def _model_info(name):
    """Return (model, where) read from the worker's config.yaml."""
    if name == "boss":
        path = os.path.expanduser("~/.hermes/config.yaml")
    else:
        path = os.path.expanduser(f"~/.hermes/profiles/{name}/config.yaml")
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
    for name, role in ROLES.items():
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
        rows.append([f"<b>{esc(name)}</b>", esc(role), esc(model), esc(where), now,
                     esc(runs), esc(success), esc(avg), esc(last)])
    return table(["Worker", "Role", "Model", "Where", "Now", "Runs", "Success", "Avg time", "Last active"], rows)
