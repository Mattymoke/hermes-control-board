"""Card status for the Boss chat (GET /api/cards?ids=t_a,t_b): the chat watches the cards the boss created and
shows a notice when one finishes, gets blocked or fails. Read-only, free: no model is involved."""
import re
import sqlite3

import settings

ID_RE = re.compile(r"^t_[0-9a-f]{6,16}$")
MAX_IDS = 50
FINAL_FAIL = ("gave_up", "crashed", "timed_out", "failed")


def parse_ids(value):
    """value is the ?ids= text from the URL, e.g. "t_4166aba6,t_d38f0bbe" (may be None or "").
    Split on commas, strip spaces, keep only ids that match ID_RE, drop repeats (keep the first), keep at most
    MAX_IDS. Return the list in the original order. Never raise."""
    seen = set()
    out = []
    for raw in str(value).split(","):
        tid = raw.strip()
        if tid and tid not in seen and ID_RE.match(tid):
            seen.add(tid)
            out.append(tid)
        if len(out) >= MAX_IDS:
            break
    return out


def notice(card):
    """card is a dict with keys: id, title, status (the card's status), outcome (its last run's outcome or None),
    summary (last run's summary or None), error (last run's error, else the card's last_failure_error, or None),
    seconds (last run's length in whole seconds, or None).

    Return {"id": card["id"], "title": card["title"], "final": bool, "kind": str, "text": str}:
      status "done"                       -> final True, kind "done",
           text f"✓ {id} done ({seconds}s): {summary}"  (leave out " ({seconds}s)" when seconds is None;
           use "finished with no summary" when summary is empty or None)
      status "blocked"                    -> final True, kind "blocked",
           text f"⚠ {id} blocked: {reason}"  where reason = summary or error or "no reason given"
      status or outcome in FINAL_FAIL     -> final True, kind "failed",
           text f"✗ {id} failed: {reason}"  where reason = error or summary or "no reason given"
      status "archived"                   -> final True, kind "archived", text f"– {id} archived"
      anything else (todo, ready, running) -> final False, kind "waiting", text f"… {id} {status}"
    Check the rules in that order. Cut summary/reason to 400 characters, ending with "…" when cut.
    Turn every run of whitespace (newlines too) in summary/reason into a single space."""
    id_ = card.get("id", "")
    title = card.get("title", "")
    status = card.get("status", "")
    summary = card.get("summary")
    error = card.get("error", "")
    outcome = card.get("outcome")
    seconds = card.get("seconds")

    if status == "done":
        text = f"✓ {id_} done"
        if seconds is not None:
            text += f" ({seconds}s)"
        if summary:
            summary = " ".join(summary.split())
            if len(summary) > 400:
                summary = summary[:399] + "…"
            text += f": {summary}"
        else:
            text += ": finished with no summary"
        return {"id": id_, "title": title, "final": True, "kind": "done", "text": text}

    if status == "blocked":
        reason = summary or error or "no reason given"
        if len(reason) > 400:
            reason = reason[:401] + "…"
        text = f"⚠ {id_} blocked: {reason}"
        return {"id": id_, "title": title, "final": True, "kind": "blocked", "text": text}

    if status in FINAL_FAIL or outcome in FINAL_FAIL:
        reason = error or summary or "no reason given"
        if len(reason) > 400:
            reason = reason[:401] + "…"
        text = f"✗ {id_} failed: {reason}"
        return {"id": id_, "title": title, "final": True, "kind": "failed", "text": text}

    if status == "archived":
        text = f"– {id_} archived"
        return {"id": id_, "title": title, "final": True, "kind": "archived", "text": text}

    # waiting or other statuses
    return {"id": id_, "title": title, "final": False, "kind": "waiting", "text": f"… {id_} {status}"}


# ---------------- reading the board (Boss wrote these) ----------------

def load(ids):
    """One dict per known id (unknown ids are skipped), in the order given."""
    if not ids:
        return []
    c = sqlite3.connect(f"file:{settings.KANBAN_DB}?mode=ro", uri=True)
    try:
        out = []
        for tid in ids:
            t = c.execute("SELECT id, title, status, last_failure_error FROM tasks WHERE id = ?", (tid,)).fetchone()
            if not t:
                continue
            r = c.execute("SELECT outcome, summary, error, started_at, ended_at FROM task_runs WHERE task_id = ? "
                          "ORDER BY id DESC LIMIT 1", (tid,)).fetchone()
            outcome, summary, error, started, ended = r if r else (None, None, None, None, None)
            out.append({"id": t[0], "title": t[1], "status": t[2], "outcome": outcome, "summary": summary,
                        "error": error or t[3],
                        "seconds": int(ended - started) if started and ended else None})
        return out
    finally:
        c.close()


def run(query_ids):
    ids = parse_ids(query_ids)
    return {"ok": True, "cards": [notice(card) for card in load(ids)]}
