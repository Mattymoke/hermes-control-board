"""Card detail page: /card/<task_id> on the live server. Everything about one card, plus its controls."""
import json
import sqlite3

from sections.util import esc, fmt_time, fmt_duration, badge, table
import settings

KANBAN_DB = settings.KANBAN_DB
WORKERS = settings.WORKERS
STATUS_KIND = {"done": "done", "running": "running", "ready": "ready", "todo": "muted",
               "blocked": "blocked", "archived": "muted", "review": "ready", "triage": "muted"}


def _load(task_id):
    """Return a dict with keys task, runs, events, comments, parents, children; or None if no such card.
    Open the DB read-only: sqlite3.connect(f"file:{KANBAN_DB}?mode=ro", uri=True), set conn.row_factory = sqlite3.Row.
      task:     SELECT * FROM tasks WHERE id = ?                         (one row; return None if missing)
      runs:     SELECT id, profile, status, started_at, ended_at, outcome, summary, error
                FROM task_runs WHERE task_id = ? ORDER BY id DESC
      events:   SELECT created_at, run_id, kind, payload FROM task_events
                WHERE task_id = ? AND kind != 'heartbeat' ORDER BY id DESC LIMIT 60
      comments: SELECT created_at, author, body FROM task_comments WHERE task_id = ? ORDER BY id
      parents:  SELECT l.parent_id AS id, t.title, t.status FROM task_links l JOIN tasks t ON t.id = l.parent_id WHERE l.child_id = ?
      children: SELECT l.child_id AS id, t.title, t.status FROM task_links l JOIN tasks t ON t.id = l.child_id WHERE l.parent_id = ?
    Convert every row to a plain dict (dict(row)). Close the connection before returning."""
    conn = sqlite3.connect(f"file:{KANBAN_DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        task_row = cur.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if task_row is None:
            return None
        d = {"task": dict(task_row)}
        # runs and events - fetch limited rows
        for key in ("runs", "events"):
            if key == "runs":
                cur.execute("SELECT id, profile, status, started_at, ended_at, outcome, summary, error FROM task_runs WHERE task_id = ? ORDER BY id DESC", (task_id,))
            else:
                cur.execute("SELECT created_at, run_id, kind, payload FROM task_events WHERE task_id = ? AND kind != 'heartbeat' ORDER BY id DESC LIMIT 60", (task_id,))
            d[key] = [dict(r) for r in cur.fetchall()]
        # comments, parents, children - fetch all with task_id parameter
        for key, query_template in (
            ("comments", "SELECT created_at, author, body FROM task_comments WHERE task_id = ? ORDER BY id"),
            ("parents", "SELECT l.parent_id AS id, t.title, t.status FROM task_links l JOIN tasks t ON t.id = l.parent_id WHERE l.child_id = ?"),
            ("children", "SELECT l.child_id AS id, t.title, t.status FROM task_links l JOIN tasks t ON t.id = l.child_id WHERE l.parent_id = ?"),
        ):
            if key == "comments":
                cur.execute(query_template, (task_id,))
            else:
                cur.execute(query_template, (task_id,))
            d[key] = [dict(r) for r in cur.fetchall()]
        return d
    finally:
        conn.close()


def _event_detail(payload):
    """Short text for an event payload (JSON text or None): summary, else error, else assignee, else "".
    Cut to 200 characters with "…". Never raise."""
    try:
        d = json.loads(payload) if payload else {}
    except ValueError:
        return ""
    if not isinstance(d, dict):
        return ""
    text = str(d.get("summary") or d.get("error") or d.get("assignee") or "")
    return text if len(text) <= 200 else text[:200] + "…"


def _controls(task):
    """Action controls for this card. task_id = esc(task["id"]).
      - Always: a comment form
            <form class="inline-form" data-action="comment" data-task-id="{task_id}">
              <input name="text" required maxlength="4000" placeholder="Add a comment"> <button class="btn small" type="submit">Comment</button>
            </form>
      - Always: a reassign form
            <form class="inline-form" data-action="reassign" data-task-id="{task_id}">
              <select name="assignee">one <option> per worker in WORKERS, the current assignee selected</select> <button class="btn small" type="submit">Reassign</button>
            </form>
      - Only if task["status"] == "blocked": <button class="btn small" data-action="unblock" data-task-id="{task_id}">Unblock</button>
      - Only if task["status"] != "archived": <button class="btn small danger" data-action="archive" data-task-id="{task_id}" data-confirm="Archive this card?">Archive</button>
    Return them inside <div class="controls"> ... </div>."""
    task_id = esc(task["id"])
    parts = []
    # comment form (always)
    parts.append(f'<form class="inline-form" data-action="comment" data-task-id="{task_id}"><input name="text" required maxlength="4000" placeholder="Add a comment"> <button class="btn small" type="submit">Comment</button></form>')
    # reassign form (always)
    assignee = esc(task["assignee"]) if task.get("assignee") else "local"
    options = " ".join(f'<option value="{esc(w)}"{f' selected' if w == assignee else ''}>{esc(w)}</option>' for w in WORKERS)
    parts.append(f'<form class="inline-form" data-action="reassign" data-task-id="{task_id}"><select name="assignee">{options}</select> <button class="btn small" type="submit">Reassign</button></form>')
    # unblock button (only if blocked)
    if task.get("status") == "blocked":
        parts.append(f'<button class="btn small" data-action="unblock" data-task-id="{task_id}">Unblock</button>')
    # archive button (only if not archived)
    if task.get("status") != "archived":
        parts.append(f'<button class="btn small danger" data-action="archive" data-task-id="{task_id}" data-confirm="Archive this card?">Archive</button>')
    return f"<div class=\"controls\">{' '.join(parts)}</div>"


def render_page(task_id, csrf):
    """Full HTML page for one card, or None if the card does not exist."""
    d = _load(task_id)
    if d is None:
        return None
    t = d["task"]
    facts = [
        ("Status", badge(t["status"], STATUS_KIND.get(t["status"], "muted"))),
        ("Worker", esc(t["assignee"])),
        ("Created", esc(fmt_time(t["created_at"])) + " by " + esc(t["created_by"])),
        ("Started", esc(fmt_time(t["started_at"]))),
        ("Finished", esc(fmt_time(t["completed_at"]))),
        ("Model override", esc(t["model_override"] or "none")),
        ("Max retries", esc(t["max_retries"])),
    ]
    facts_html = "".join(f'<div class="kv-k">{esc(k)}</div><div class="kv-v">{v}</div>' for k, v in facts)
    link = lambda x: f'<a href="/card/{esc(x["id"])}">{esc(x["title"])}</a> {badge(x["status"], STATUS_KIND.get(x["status"], "muted"))}'
    family = ""
    if d["parents"] or d["children"]:
        family = ("<h2>Linked cards</h2><div class=\"kv\">"
                  + (f'<div class="kv-k">Waits on</div><div class="kv-v">{ "<br>".join(link(p) for p in d["parents"]) }</div>' if d["parents"] else "")
                  + (f'<div class="kv-k">Unlocks</div><div class="kv-v">{ "<br>".join(link(c) for c in d["children"]) }</div>' if d["children"] else "")
                  + "</div>")
    runs = [[esc(r["id"]), esc(r["profile"]), badge(r["status"], STATUS_KIND.get(r["status"], "blocked")),
             esc(fmt_time(r["started_at"])) if r["started_at"] else "-",
             esc(fmt_duration(r["ended_at"] - r["started_at"]) if r["ended_at"] and r["started_at"] else "-"),
             esc(r["summary"] or r["error"] or "-")] for r in d["runs"]]
    events = [[esc(fmt_time(e["created_at"])), esc(e["run_id"]), esc(e["kind"]), esc(_event_detail(e["payload"]))] for e in d["events"]]
    comments = "".join(f'<div class="comment"><div class="comment-head">{esc(c["author"])} · {esc(fmt_time(c["created_at"]))}</div>'
                       f'<div class="comment-body">{esc(c["body"])}</div></div>' for c in d["comments"]) or '<p class="empty">No comments yet.</p>'
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(t["id"])} · {esc(t["title"])}</title>
<meta name="csrf" content="{esc(csrf)}">
<link rel="stylesheet" href="/static/style.css"><link rel="icon" href="/static/favicon.svg">
<script src="/static/theme.js"></script><script src="/static/app.js" defer></script><script src="/static/actions.js" defer></script>
</head><body class="card-page">
<nav class="topnav"><a href="/#all-cards">← Cards</a></nav>
<h1>{esc(t["title"])}</h1><p class="timestamp">{esc(t["id"])}</p>
{_controls(t)}
<div class="kv">{facts_html}</div>
{family}
<h2>Instructions</h2><pre class="card-body">{esc(t["body"] or "")}</pre>
<h2>Runs</h2>{table(["Run", "Worker", "Status", "Started", "Took", "Result"], runs)}
<h2>Comments</h2>{comments}
<h2>Events</h2>{table(["Time", "Run", "Event", "Detail"], events)}
</body></html>"""
