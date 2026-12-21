"""Boss chat (POST /api/boss): you talk to a cloud boss model on OpenRouter, which plans the work and hands it
to the local worker as kanban cards. It runs through Hermes's own boss profile (`hermes chat`), so it uses the boss's
personality and Hermes's tools. It has the same reach as Claude Code (shell, files, web, browser, the board);
Hermes auto-denies commands its safety check marks dangerous. Every turn is logged under the boss in Spend."""
import ast
import json
import os
import re
import sqlite3
import subprocess
import threading
import time
from datetime import datetime

import settings

MAX_MESSAGE = 4000
MAX_TURNS = 40          # tool steps per chat turn
# Same reach as Claude Code: shell, files, code, web and browser, plus the board. Hermes runs this headless, so any
# command its safety check calls dangerous is auto-denied (the same safety net Claude Code has).
TOOLSETS = "kanban,terminal,file,code_execution,web,browser,todo,memory,session_search,skills"
TIMEOUT = 600           # seconds per chat turn (40 real steps can take a while)
SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
_BUSY = threading.Lock()   # one boss turn at a time (a double click must not start two paid turns)

PREAMBLE = """[Control board] The owner is talking to you from the Hermes Control Board.
You are the Boss. Hand work to the local worker first by creating kanban cards (assignee "local").
Every card body must stand alone: a one-line Goal, Inputs with full paths (never "~"), numbered Steps,
a Definition of done, and an output path under {work_root}/boss-jobs/ (never inside {work_root}/team-dashboard).
Tell local, in every card, to put the key result (the answer, or a short summary of it) in its kanban_complete summary.
You can run commands, read and edit files and search the web yourself: use that to check local's work, and do quick
jobs directly when a card would be overkill. Ask the owner before anything that deletes data, installs or removes software,
changes system settings, or spends money. Keep each card small (one file or one function);
split bigger jobs into several cards chained with parents. End each body with
"Fallback worker if this is too much for local: <worker>".
Never create cards that delete, purge or reinstall anything unless the owner says yes in this chat.
Reply briefly: say which cards you created (with their ids) or what you need from the owner.

The owner says:
"""


class Invalid(Exception):
    pass


# ---------------- pure helpers (local writes these) ----------------

def build_args(hermes_bin, model, session_id):
    """The argument list for one boss turn. Exactly, in this order:
        [hermes_bin, "chat", "--query-file", "-", "--format", "stream-json",
         "-m", model, "--provider", "openrouter", "-t", TOOLSETS, "--max-turns", str(MAX_TURNS)]
    and, only when session_id is a non-empty string, add "--resume", session_id at the end."""
    parts = [hermes_bin, "chat", "--query-file", "-", "--format", "stream-json",
              "-m", model, "--provider", "openrouter", "-t", TOOLSETS, "--max-turns", str(MAX_TURNS)]
    if session_id and isinstance(session_id, str):
        parts.extend(["--resume", session_id])
    return parts


def _maybe_dict(value):
    """Hermes may send a field as a dict or as text. Text that looks like a dict is parsed (json first, then
    ast.literal_eval). Anything that does not become a dict gives {}. (Boss wrote this; use it.)"""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        for parse in (json.loads, ast.literal_eval):
            try:
                out = parse(value)
                if isinstance(out, dict):
                    return out
            except (ValueError, SyntaxError):
                pass
    return {}


def parse_events(text):
    """text = Hermes's stream-json output: one JSON object per line. Skip blank lines and lines that are not JSON.
    Event types:
      {"type": "text", "text": "..."}                         pieces of the reply
      {"type": "tool_use", "name": "kanban_create", "input": {...} or "{...}"}
      {"type": "result", "session_id": "...", "text": "...", "tokens": {...} or "{...}", "error": "..."}
    Return a dict:
      "reply":      the result event's "text" if it is non-empty, else all "text" pieces joined, then .strip()
      "session_id": the result event's session_id ("" if none)
      "tools":      list of (name, input_dict) for each tool_use in order; use _maybe_dict(event.get("input"))
      "tokens":     {"input": int, "output": int} from _maybe_dict(result["tokens"]); missing -> 0
      "error":      the result event's "error" if non-empty, else ""
    With no result event: session_id "", tokens zeros, error "no result from Hermes". Never raise."""
    pieces, tools, res, seen, created = [], [], None, set(), []
    for line in (text or "").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        kind = e.get("type")
        if kind == "text":
            pieces.append(str(e.get("text") or ""))
        elif kind == "tool_use":
            call_id = e.get("tool_call_id")
            if call_id and call_id in seen:      # Hermes can report the same call twice
                continue
            seen.add(call_id)
            tools.append((e.get("name") or "", _maybe_dict(e.get("input"))))
        elif kind == "tool_result" and e.get("name") == "kanban_create":
            out = _maybe_dict(e.get("output"))          # {"ok": true, "task_id": "t_..."}
            tid = out.get("task_id")
            if out.get("ok") and isinstance(tid, str) and tid not in created:
                created.append(tid)
        elif kind == "result":
            res = e
    if res is None:
        return {"reply": "".join(pieces).strip(), "session_id": "", "tools": tools, "created": created,
                "tokens": {"input": 0, "output": 0}, "error": "no result from Hermes"}
    tok = _maybe_dict(res.get("tokens"))

    def num(key):
        try:
            return int(tok.get(key) or 0)
        except (TypeError, ValueError):
            return 0

    return {"reply": (res.get("text") or "".join(pieces)).strip(), "session_id": res.get("session_id") or "",
            "tools": tools, "created": created, "tokens": {"input": num("input"), "output": num("output")},
            "error": res.get("error") or ""}


def action_line(name, args):
    """One plain-English line for a boss tool call, for the owner to read. args is a dict (may be empty).
      kanban_create  -> f'created "{title}" for {assignee}'          (title/assignee from args; assignee "" -> "unassigned")
      kanban_comment -> f"commented on {task_id}"
      kanban_show    -> f"read card {task_id}"
      kanban_list    -> f"checked the board ({status})"  when args has "status", else "checked the board"
      kanban_block   -> f"blocked {task_id}"
      kanban_unblock -> f"unblocked {task_id}"
      kanban_link    -> "linked cards"
      anything else  -> name with "kanban_" removed and "_" turned into spaces, e.g. "kanban_attach_url" -> "attach url"
    Use args.get(key, "") so a missing key never raises."""
    if name == "kanban_create":
        title = args.get("title", "")
        assignee = args.get("assignee") or ""
        if assignee == "":
            return 'created "{}" for unassigned'.format(title)
        return 'created "{}" for {}'.format(title, assignee)
    if name == "kanban_comment":
        task_id = args.get("task_id", "")
        return "commented on {}".format(task_id)
    if name == "kanban_show":
        task_id = args.get("task_id", "")
        return "read card {}".format(task_id)
    if name == "kanban_list":
        status = args.get("status")
        if status is not None:
            return "checked the board ({})".format(status)
        return "checked the board"
    if name == "kanban_block":
        task_id = args.get("task_id", "")
        return "blocked {}".format(task_id)
    if name == "kanban_unblock":
        task_id = args.get("task_id", "")
        return "unblocked {}".format(task_id)
    if name == "kanban_link":
        return "linked cards"
    # Boss's other tools (it has the full Hermes toolsets): say what was run or touched, on one short line.
    def short(value, limit=140):
        text = " ".join(str(value or "").split())
        return text if len(text) <= limit else text[:limit - 1] + "…"

    if name == "terminal":
        return "ran: " + short(args.get("command", ""))
    if name == "read_file":
        return "read " + short(args.get("path", ""))
    if name == "write_file":
        return "wrote " + short(args.get("path", ""))
    if name == "patch":
        return "edited " + short(args.get("path", ""))
    if name == "search_files":
        return "searched files for " + short(args.get("pattern", ""))
    if name == "execute_code":
        return "ran code: " + short(args.get("code", ""), 100)
    if name == "web_search":
        return "searched the web: " + short(args.get("query", ""))
    if name == "web_extract":
        urls = args.get("urls") or []
        return "read web page " + short(", ".join(urls) if isinstance(urls, list) else urls)
    if name.startswith("browser_"):
        target = args.get("url") or args.get("command") or ""
        return "used the browser" + (": " + short(target) if target else "")
    # anything else: remove "kanban_" prefix and replace "_" with spaces
    base_name = name[7:] if name.startswith("kanban_") else name
    return base_name.replace("_", " ")


# ---------------- money (Boss wrote these) ----------------

def month_spend():
    """Team spend so far this month in US dollars (same numbers as the Spend section)."""
    from sections import costs
    return sum(r["cost"] for r in costs._usage())


def session_cost(session_id):
    """Dollars spent so far in one boss session (0.0 if unknown)."""
    path = settings.state_db("boss")
    if not session_id or not os.path.exists(path):
        return 0.0
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    row = c.execute("SELECT SUM(CASE WHEN COALESCE(actual_cost_usd, 0) > 0 THEN actual_cost_usd "
                    "ELSE COALESCE(estimated_cost_usd, 0) END) FROM session_model_usage WHERE session_id = ?",
                    (session_id,)).fetchone()
    c.close()
    return float(row[0] or 0.0)


# ---------------- the endpoint (Boss wrote this) ----------------

def _check(data):
    message = data.get("message")
    if not isinstance(message, str) or not message.strip():
        raise Invalid("Type a message first")
    message = message.strip()
    if len(message) > MAX_MESSAGE:
        raise Invalid(f"Message too long (max {MAX_MESSAGE} characters)")
    model = data.get("model") or settings.BOSS_MODELS[0]
    if model not in settings.BOSS_MODELS:
        raise Invalid("Unknown model")
    session_id = data.get("session_id") or ""
    if not isinstance(session_id, str) or (session_id and not SESSION_RE.match(session_id)):
        raise Invalid("Bad session id")
    return message, model, session_id


def run(data):
    if not _BUSY.acquire(blocking=False):
        return {"ok": False, "message": "The boss is still answering the last message"}
    try:
        return _run(data)
    finally:
        _BUSY.release()


def _run(data):
    try:
        message, model, session_id = _check(data)
    except Invalid as exc:
        return {"ok": False, "message": str(exc)}
    if not settings.cloud_key_present():
        return {"ok": False, "message": "No OpenRouter key: add OPENROUTER_API_KEY to the Hermes .env to use the Boss chat"}
    spent = month_spend()
    if spent >= settings.BUDGET_USD:
        return {"ok": False, "message": f"Monthly budget reached (${spent:.2f} of ${settings.BUDGET_USD:.0f}): Boss chat is off until next month"}
    prompt = (PREAMBLE.format(work_root=settings.WORK_ROOT) if not session_id else "") + message
    before = session_cost(session_id)
    env = dict(os.environ, HERMES_HOME=settings.HERMES_HOME)     # the boss is Hermes's default profile
    cwd = settings.WORK_ROOT if os.path.isdir(settings.WORK_ROOT) else settings.HOME
    t0 = time.time()
    try:
        proc = subprocess.run(build_args(settings.HERMES_BIN, model, session_id), input=prompt,
                              capture_output=True, text=True, timeout=TIMEOUT, env=env, cwd=cwd)
    except subprocess.TimeoutExpired:
        return {"ok": False, "message": f"The boss took longer than {TIMEOUT}s; check the board for anything it started"}
    except OSError as exc:
        return {"ok": False, "message": f"Could not start hermes: {exc}"}
    out = parse_events(proc.stdout)
    if out["error"] or not out["reply"]:
        detail = out["error"] or (proc.stderr.strip().splitlines() or ["no reply"])[-1]
        return {"ok": False, "message": f"Boss error: {detail[:300]}", "session_id": out["session_id"] or session_id}
    sid = out["session_id"] or session_id
    return {
        "ok": True,
        "reply": out["reply"],
        "session_id": sid,
        "actions": [action_line(n, a) for n, a in out["tools"]],
        "created": out.get("created", []),       # ids of cards the boss made: the chat watches them
        "model": model,
        "seconds": round(time.time() - t0, 1),
        "tokens": out["tokens"],
        "cost": round(max(session_cost(sid) - before, 0.0), 4),
        "at": datetime.now().strftime("%H:%M"),
    }
