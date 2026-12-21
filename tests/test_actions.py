"""Action tests. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_actions.py
hermes is NOT really called: _hermes is replaced by a fake that records the arguments."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import actions  # noqa: E402

FAILS = []
CALLS = []
BODIES = []


def fake_hermes(args, timeout=30):
    CALLS.append(list(args))
    if "--body-file" in args:
        with open(args[args.index("--body-file") + 1]) as f:
            BODIES.append(f.read())
    if args[:2] == ["kanban", "create"]:
        return 0, json.dumps({"id": "t_abc12345", "status": "ready"})
    return 0, "ok"


actions._hermes = fake_hermes


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def last():
    return CALLS[-1] if CALLS else None


def main():
    r = actions.run({"action": "nope"})
    check("unknown action refused", r["ok"] is False)

    r = actions.run({"action": "create_card", "title": "Test card", "assignee": "local", "body": "Do it.", "fallback": "coder"})
    check("create_card ok", r.get("ok") is True and r.get("task_id") == "t_abc12345")
    a = last() or []
    check("create_card args start right", a[:3] == ["kanban", "create", "Test card"])
    check("create_card assignee", "--assignee" in a and a[a.index("--assignee") + 1] == "local")
    check("create_card max-retries 1", "--max-retries" in a and a[a.index("--max-retries") + 1] == "1")
    check("create_card created-by", "--created-by" in a and a[a.index("--created-by") + 1] == "control-board")
    check("create_card --json", "--json" in a)
    check("create_card body has fallback line", bool(BODIES) and BODIES[-1].startswith("Do it.")
          and BODIES[-1].rstrip().endswith("Fallback worker if this is too much for local: coder"))
    check("create_card temp file removed", "--body-file" in a and not os.path.exists(a[a.index("--body-file") + 1]))
    n = len(CALLS)
    check("create_card bad assignee refused", actions.run({"action": "create_card", "title": "Test", "assignee": "root", "body": "x"})["ok"] is False)
    check("create_card short title refused", actions.run({"action": "create_card", "title": "ab", "assignee": "local", "body": "x"})["ok"] is False)
    check("create_card two-line title refused", actions.run({"action": "create_card", "title": "a\nb c", "assignee": "local", "body": "x"})["ok"] is False)
    check("create_card fallback local refused", actions.run({"action": "create_card", "title": "Test", "assignee": "local", "body": "x", "fallback": "local"})["ok"] is False)
    check("create_card empty body refused", actions.run({"action": "create_card", "title": "Test", "assignee": "local", "body": "  "})["ok"] is False)
    check("refused input never calls hermes", len(CALLS) == n)
    r = actions.run({"action": "create_card", "title": "No fallback", "assignee": "writer", "body": "Write it."})
    check("create_card without fallback ok", r.get("ok") is True and "Fallback worker" not in BODIES[-1])

    r = actions.run({"action": "comment", "task_id": "t_abc12345", "text": "hello there"})
    check("comment ok", r.get("ok") is True)
    check("comment args", last() == ["kanban", "comment", "t_abc12345", "hello there", "--author", "control-board"])
    check("comment bad id refused", actions.run({"action": "comment", "task_id": "t_ZZ; rm -rf", "text": "x"})["ok"] is False)

    r = actions.run({"action": "unblock", "task_id": "t_abc12345"})
    check("unblock ok", r.get("ok") is True and last() == ["kanban", "unblock", "t_abc12345"])
    actions.run({"action": "unblock", "task_id": "t_abc12345", "reason": "try again"})
    check("unblock with reason", last() == ["kanban", "unblock", "t_abc12345", "--reason", "try again"])

    r = actions.run({"action": "reassign", "task_id": "t_abc12345", "assignee": "coder"})
    check("reassign ok", r.get("ok") is True and last() == ["kanban", "reassign", "t_abc12345", "coder", "--reclaim", "--reason", "reassigned from control board"])
    check("reassign bad worker refused", actions.run({"action": "reassign", "task_id": "t_abc12345", "assignee": "boss"})["ok"] is False)

    r = actions.run({"action": "archive", "task_id": "t_abc12345"})
    check("archive ok", r.get("ok") is True and last() == ["kanban", "archive", "t_abc12345"])
    check("archive never purges", all("--rm" not in c for c in CALLS))

    r = actions.run({"action": "pause"})
    check("pause default reason", r.get("ok") is True and last() == ["pause", "--reason", "paused from control board"])
    actions.run({"action": "pause", "reason": "maintenance"})
    check("pause custom reason", last() == ["pause", "--reason", "maintenance"])
    r = actions.run({"action": "resume"})
    check("resume ok", r.get("ok") is True and last() == ["resume"])

    def failing(args, timeout=30):
        return 2, "boom"
    actions._hermes = failing
    r = actions.run({"action": "archive", "task_id": "t_abc12345"})
    check("hermes failure reported", r.get("ok") is False and "boom" in r.get("message", ""))
    actions._hermes = fake_hermes

    check("no TODO left in actions.py", "TODO" not in open(actions.__file__).read())
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
