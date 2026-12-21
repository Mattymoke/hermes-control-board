import json
import sqlite3
import time

import settings

from sections.util import esc, fmt_time, badge, table

TITLE = "Activity feed"
ANCHOR = "activity"
KANBAN_DB = settings.KANBAN_DB


def _kind_colour(kind):
    # return "done" for completed; "running" for claimed, spawned, worker_bound, owner_admitted;
    #       "ready" for created; "blocked" if kind contains any of: block, crash, fail, timed, error, gave_up;
    #       otherwise "muted".
    if kind == "completed":
        return "done"
    if kind in ("claimed", "spawned", "worker_bound", "owner_admitted"):
        return "running"
    if kind == "created":
        return "ready"
    for keyword in ["block", "crash", "fail", "timed", "error", "gave_up"]:
        if keyword.lower() in kind.lower():
            return "blocked"
    return "muted"


def _detail(payload):
    # payload is JSON text or None. Parse it with json.loads inside try/except (return "" on any error,
    #       or if it is not a dict). If it has "summary" use that; elif "error" use that; elif "assignee" use
    #       "assigned to " + assignee; else "". Cut the result to 160 characters and add "…" if it was longer.
    if payload is None:
        return ""
    try:
        data = json.loads(payload)
    except (json.JSONDecodeError, ValueError):
        return ""
    if not isinstance(data, dict):
        return ""
    if "summary" in data:
        text = data["summary"]
    elif "error" in data:
        text = data["error"]
    elif "assignee" in data:
        text = f"assigned to {data['assignee']}"
    else:
        return ""
    if len(text) > 160:
        text = text[:160] + "…"
    return text


def render():
    conn = sqlite3.connect(f"file:{KANBAN_DB}?mode=ro", uri=True)
    events = conn.execute(
        "SELECT e.created_at, e.task_id, t.title, t.assignee, e.kind, e.payload "
        "FROM task_events e LEFT JOIN tasks t ON t.id = e.task_id "
        "WHERE e.kind != 'heartbeat' ORDER BY e.id DESC LIMIT 40").fetchall()
    beats = conn.execute("SELECT COUNT(*) FROM task_events WHERE kind = 'heartbeat' AND created_at >= ?",
                         (time.time() - 3600,)).fetchone()[0]
    comments = conn.execute(
        "SELECT c.created_at, c.task_id, t.title, c.author, c.body FROM task_comments c "
        "LEFT JOIN tasks t ON t.id = c.task_id ORDER BY c.id DESC LIMIT 15").fetchall()
    conn.close()
    ev_rows = [[esc(fmt_time(ts)), f"{esc(title)}<br><small>{esc(tid)}</small>", esc(who),
                badge(kind, _kind_colour(kind)), esc(_detail(payload))]
               for ts, tid, title, who, kind, payload in events]
    cm_rows = [[esc(fmt_time(ts)), f"{esc(title)}<br><small>{esc(tid)}</small>", esc(author),
                esc(body if len(body) <= 300 else body[:300] + "…")]
               for ts, tid, title, author, body in comments]
    return (f'<p style="color: var(--muted)">{beats} heartbeats in the last hour (hidden below).</p>'
            + table(["Time", "Card", "Worker", "Event", "Detail"], ev_rows)
            + "<h3>Comments</h3>" + table(["Time", "Card", "Author", "Comment"], cm_rows))
