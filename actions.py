"""Control-board actions. The ONLY way the web page can change anything.

Every action validates its input and then runs one fixed hermes command through _hermes(),
with arguments as a list (never a shell string). Anything not in ACTIONS is refused.
Each action function takes the request dict and returns {"ok": bool, "message": str, ...}.
"""
import json
import os
import re
import subprocess
import tempfile
import urllib.request
import settings

HERMES = settings.HERMES_BIN
WORKERS = settings.WORKERS
TASK_ID = re.compile(r"^t_[0-9a-f]{6,16}$")


class Invalid(ValueError):
    """Raised for bad input; run() turns it into {"ok": False, "message": ...}."""


def _hermes(args, timeout=30):
    """Run hermes with a list of arguments. Returns (exit_code, output_text)."""
    try:
        p = subprocess.run([HERMES] + list(args), capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, f"could not run hermes: {exc}"


def _text(data, key, min_len, max_len, one_line=False):
    """Get data[key] as a stripped string and check its length. Raise Invalid if it is wrong."""
    value = data.get(key)
    if not isinstance(value, str):
        raise Invalid(f"{key} is required")
    value = value.strip()
    if not (min_len <= len(value) <= max_len):
        raise Invalid(f"{key} must be {min_len}-{max_len} characters")
    if one_line and ("\n" in value or "\r" in value):
        raise Invalid(f"{key} must be one line")
    return value


def _task_id(data):
    value = data.get("task_id")
    if not isinstance(value, str) or not TASK_ID.match(value):
        raise Invalid("task_id must look like t_1a2b3c4d")
    return value


def _worker(data, key="assignee"):
    value = data.get(key)
    if value not in WORKERS:
        raise Invalid(f"{key} must be one of {', '.join(WORKERS)}")
    return value


def _result(code, output, ok_message):
    if code == 0:
        return {"ok": True, "message": ok_message, "output": output[-2000:]}
    return {"ok": False, "message": "hermes refused: " + output[-500:]}


# ---------------- action implementations ----------------

def noop(data):
    return {"ok": True, "message": "noop"}


def create_card(data):
    """Fields: title (3-120, one line), assignee (a worker), body (1-20000), fallback (" or a worker other than local).
    Command: hermes kanban create <title> --assignee <assignee> --max-retries 1 --body-file <tmpfile> --created-by control-board --json
    If fallback is set, append to the body: "\n\nFallback worker if this is too much for local: <fallback>"
    Write the body to a NamedTemporaryFile (mode "w", suffix ".md", delete=False), run, then os.unlink it in a finally block.
    On success parse the JSON output and return {"ok": True, "message": f"Created {id}", "task_id": id}."""
    title = _text(data, "title", 3, 120, one_line=True)
    assignee = _worker(data, "assignee")
    fallback = ""
    if "fallback" in data:
        raw = data.get("fallback")
        if raw is None or (isinstance(raw, str) and raw.strip() == ""):
            pass  # empty fallback: no fallback line
        else:
            fallback = _text(data, "fallback", 1, 64)
            if fallback not in WORKERS or fallback == "local":
                raise Invalid("fallback must be a worker other than local")
    
    body = _text(data, "body", 1, 20000)
    if fallback:
        body += f"\n\nFallback worker if this is too much for local: {fallback}"
    
    fd, tmpfile = tempfile.mkstemp(suffix=".md")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(body)
        cmd = ["kanban", "create", title, "--assignee", assignee, "--max-retries", "1",
                "--body-file", tmpfile, "--created-by", "control-board", "--json"]
        code, out = _hermes(cmd)
    finally:
        try:
            os.unlink(tmpfile)
        except OSError:
            pass
    
    if code == 0:
        result = json.loads(out)
        return {"ok": True, "message": f"Created {result['id']}", "task_id": result["id"]}
    return _result(code, out, "")


def comment(data):
    """Fields: task_id, text (1-4000). Command: hermes kanban comment <task_id> <text> --author control-board
    Success message: f"Comment added to {task_id}."""
    task_id = _task_id(data)
    text = _text(data, "text", 1, 4000)
    cmd = ["kanban", "comment", task_id, text, "--author", "control-board"]
    code, out = _hermes(cmd)
    return _result(code, out, f"Comment added to {task_id}")


def unblock(data):
    """Fields: task_id, reason (optional, 0-300, one line). Command: hermes kanban unblock <task_id>
    and, only if reason is not empty, add: --reason <reason>.  Success message: f"Unblocked {task_id}."""
    task_id = _task_id(data)
    
    cmd = ["kanban", "unblock", task_id]
    if "reason" in data:
        raw = data.get("reason")
        if raw is None or (isinstance(raw, str) and raw.strip() == ""):
            # empty reason: add no --reason flag
            pass
        else:
            reason_validated = _text(data, "reason", 0, 300, one_line=True)
            cmd.extend(["--reason", reason_validated])
    
    code, out = _hermes(cmd)
    return _result(code, out, f"Unblocked {task_id}")


def reassign(data):
    """Fields: task_id, assignee (a worker). Command:
    hermes kanban reassign <task_id> <assignee> --reclaim --reason "reassigned from control board"
    Success message: f"{task_id} reassigned to {assignee}."""
    task_id = _task_id(data)
    assignee = _worker(data, "assignee")
    cmd = ["kanban", "reassign", task_id, assignee, "--reclaim", "--reason", "reassigned from control board"]
    code, out = _hermes(cmd)
    return _result(code, out, f"{task_id} reassigned to {assignee}")


def archive(data):
    """Fields: task_id. Command: hermes kanban archive <task_id>  (NEVER use --rm).
    Success message: f"Archived {task_id}."""
    task_id = _task_id(data)
    cmd = ["kanban", "archive", task_id]
    code, out = _hermes(cmd)
    return _result(code, out, f"Archived {task_id}")


def pause(data):
    """Fields: reason (optional, 0-200, one line; default "paused from control board").
    Command: hermes pause --reason <reason>.  Success message: "Hermes paused: no new work will start"."""
    # _text strips and validates; empty/missing uses default, multi-line propagates Invalid
    reason = data.get("reason")
    try:
        raw = data.get("reason")
        if raw is None or (isinstance(raw, str) and raw.strip() == ""):
            reason = "paused from control board"
        else:
            reason = _text(data, "reason", 0, 200, one_line=True)
    except Invalid:
        raise
    
    cmd = ["pause"]
    if reason != "":
        cmd.extend(["--reason", reason])
    
    code, out = _hermes(cmd)
    return _result(code, out, "Hermes paused: no new work will start")


def resume(data):
    """No fields. Command: hermes resume.  Success message: "Hermes resumed."""
    cmd = ["resume"]
    code, out = _hermes(cmd)
    return _result(code, out, "Hermes resumed")


def unload_model(data):
    """Fields: model (must be currently loaded in Ollama). Frees its VRAM; it reloads on next use."""
    model = data.get("model")
    with urllib.request.urlopen(settings.OLLAMA_URL + "/api/ps", timeout=3) as r:
        loaded = [m.get("name") for m in json.loads(r.read()).get("models", [])]
    if model not in loaded:
        raise Invalid("model is not loaded")
    req = urllib.request.Request(settings.OLLAMA_URL + "/api/generate",
                                 data=json.dumps({"model": model, "keep_alive": 0}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()
    return {"ok": True, "message": f"Unloaded {model}"}


def set_model(data):
    """Fields: worker (a Hermes profile, boss included), model. Switches that worker's model (see modelswitch.py)."""
    import modelswitch
    worker = data.get("worker")
    if worker not in settings.PROFILES:
        raise Invalid("worker must be one of " + ", ".join(settings.PROFILES))
    model = _text(data, "model", 1, 160, one_line=True)
    try:
        return {"ok": True, "message": modelswitch.switch(worker, model)}
    except modelswitch.Refused as exc:
        return {"ok": False, "message": str(exc)}


ACTIONS = {
    "noop": noop, "create_card": create_card, "comment": comment, "unblock": unblock,
    "reassign": reassign, "archive": archive, "pause": pause, "resume": resume,
    "unload_model": unload_model, "set_model": set_model,
}


def run(data):
    """Entry point used by server.py."""
    fn = ACTIONS.get(data.get("action"))
    if fn is None:
        return {"ok": False, "message": "unknown action"}
    try:
        return fn(data)
    except Invalid as exc:
        return {"ok": False, "message": str(exc)}
