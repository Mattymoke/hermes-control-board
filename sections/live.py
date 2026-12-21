"""Live worker feed: the last tool calls of every worker that is running a card right now."""
import json
import os
import sqlite3
import time

from sections.util import esc, fmt_duration, table

TITLE = "Live worker feed"
ANCHOR = "live"
KANBAN_DB = "/home/matty/.hermes/kanban.db"


def parse_tool_calls(text):
    """text is the tool_calls column of a message: JSON text of a list like
        [{"call_id": "...", "function": {"name": "write_file", "arguments": "{\"path\": \"/x\", ...}"}}]
    Return a list of (name, args_dict) tuples, one per call. arguments is itself JSON text: parse it too;
    if it does not parse to a dict, use {}. Return [] for None, "", bad JSON or anything that is not a list.
    Never raise."""
    try:
        if not text or not isinstance(text, str):
            return []
        calls = json.loads(text)
        if not isinstance(calls, list):
            return []
        result = []
        for call in calls:
            if not isinstance(call, dict):
                continue
            func = call.get("function", {})
            if not isinstance(func, dict):
                continue
            name = func.get("name", "")
            args_str = func.get("arguments", "{}")
            try:
                args = json.loads(args_str) if args_str else {}
            except (json.JSONDecodeError, TypeError):
                args = {}
            result.append((name, args))
        return result
    except Exception:
        return []


def summarise_call(name, args):
    """One short line describing a tool call, at most 140 characters (cut with "…").
      terminal                          -> "$ " + args["command"]
      write_file                        -> "write " + args["path"]
      read_file                         -> "read " + args["path"]
      patch                             -> "edit " + args["path"]
      search_files                      -> "search " + args.get("pattern", "")
      kanban_complete                   -> "complete: " + args.get("summary", "")
      anything else                     -> name + " " + json.dumps(args)
    Use args.get(key, "") so a missing key never raises. Newlines become spaces."""
    # Build description based on the rules
    if name == "terminal":
        cmd = args.get("command", "")
        result = "$ " + cmd.replace("\n", " ")
    elif name == "write_file":
        path = args.get("path", "")
        result = f"write {path}"
    elif name == "read_file":
        path = args.get("path", "")
        result = f"read {path}"
    elif name == "patch":
        path = args.get("path", "")
        result = f"edit {path}"
    elif name == "search_files":
        pattern = args.get("pattern", "")
        result = f"search {pattern}"
    elif name == "kanban_complete":
        summary = args.get("summary", "")
        result = f"complete: {summary}"
    else:
        result = f"{name} {json.dumps(args)}"
    # Truncate to 140 chars with ellipsis
    if len(result) > 140:
        result = result[:139] + "…"
    return result


def _running():
    c = sqlite3.connect(f"file:{KANBAN_DB}?mode=ro", uri=True)
    rows = c.execute("SELECT r.profile, r.started_at, t.id, t.title FROM task_runs r JOIN tasks t ON t.id = r.task_id "
                     "WHERE r.status = 'running' ORDER BY r.started_at").fetchall()
    c.close()
    return rows


def _recent_calls(profile, title, limit=8):
    path = os.path.expanduser(f"~/.hermes/profiles/{profile}/state.db")
    if not os.path.exists(path):
        return []
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    s = c.execute("SELECT id FROM sessions WHERE source = 'kanban' AND title = ? ORDER BY started_at DESC LIMIT 1", (title,)).fetchone()
    rows = []
    if s:
        rows = c.execute("SELECT timestamp, tool_calls FROM messages WHERE session_id = ? AND tool_calls IS NOT NULL "
                         "ORDER BY id DESC LIMIT ?", (s[0], limit)).fetchall()
    c.close()
    out = []
    for ts, calls in rows:
        for name, args in parse_tool_calls(calls):
            out.append((ts, summarise_call(name, args)))
    return out[:limit]


def render():
    running = _running()
    if not running:
        return '<p class="muted">All workers idle. When a card is running, its last tool calls show here.</p>'
    now = time.time()
    parts = []
    for profile, started, task_id, title in running:
        calls = _recent_calls(profile, title)
        rows = [[esc(fmt_duration(now - ts) + " ago"), f"<code>{esc(text)}</code>"] for ts, text in calls]
        parts.append(f'<div class="panel live-panel"><h3>{esc(profile)} · {esc(title)} '
                     f'<small>{esc(task_id)} · running {esc(fmt_duration(now - started))}</small></h3>'
                     + table(["When", "Tool call"], rows) + "</div>")
    return "".join(parts)
