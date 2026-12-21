"""Card page tests. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_cardview.py
Uses real cards on the board (read-only)."""
import os
import sqlite3
import sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cardview  # noqa: E402

FAILS = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def pick(sql):
    c = sqlite3.connect(f"file:{cardview.KANBAN_DB}?mode=ro", uri=True)
    row = c.execute(sql).fetchone()
    c.close()
    return row[0] if row else None


def main():
    check("unknown card gives None", cardview.render_page("t_00000000", "tok") is None)

    done_id = pick("SELECT id FROM tasks WHERE status='done' AND id IN (SELECT task_id FROM task_runs) ORDER BY created_at LIMIT 1")
    d = cardview._load(done_id)
    check("_load returns a dict with all keys", isinstance(d, dict) and set(d) == {"task", "runs", "events", "comments", "parents", "children"})
    check("_load rows are plain dicts", isinstance(d["task"], dict) and all(isinstance(r, dict) for r in d["runs"]))
    check("_load has at least one run", len(d["runs"]) >= 1)
    check("_load events skip heartbeats", all(e["kind"] != "heartbeat" for e in d["events"]))

    page = cardview.render_page(done_id, "tok123")
    check("page is a full HTML document", page.startswith("<!DOCTYPE html>") and page.rstrip().endswith("</html>"))
    check("page carries the CSRF token", '<meta name="csrf" content="tok123">' in page)
    check("page has comment and reassign forms", 'data-action="comment"' in page and 'data-action="reassign"' in page)
    check("done card has no Unblock button", 'data-action="unblock"' not in page)
    check("done card has an Archive button with confirm", 'data-action="archive"' in page and "data-confirm=" in page)
    check("forms carry the task id", f'data-task-id="{done_id}"' in page)
    HTMLParser().feed(page)

    blocked_id = pick("SELECT id FROM tasks WHERE status='blocked' LIMIT 1")
    if blocked_id:
        check("blocked card has an Unblock button", 'data-action="unblock"' in cardview.render_page(blocked_id, "t"))

    lt_id = pick("SELECT id FROM tasks WHERE body LIKE '%<form class=%' LIMIT 1")
    if lt_id:
        p = cardview.render_page(lt_id, "t")
        check("card body is escaped", "&lt;form class=" in p)

    child = pick("SELECT child_id FROM task_links LIMIT 1")
    if child:
        check("linked cards section shows parents", "Waits on" in cardview.render_page(child, "t"))

    assignee = d["task"]["assignee"]
    check("current worker is pre-selected", f'value="{assignee}" selected' in page)
    check("no TODO left in cardview.py", "TODO" not in open(cardview.__file__).read())
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
