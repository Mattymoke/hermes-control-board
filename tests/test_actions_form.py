"""What the browser form really sends. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_actions_form.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import actions  # noqa: E402

FAILS = []
CALLS = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def fake(args, timeout=30):
    CALLS.append(list(args))
    return 0, '{"id": "t_abc12345"}'


actions._hermes = fake


def main():
    form = {"action": "create_card", "title": "Test card", "assignee": "local", "body": "Do it.", "fallback": ""}
    r = actions.run(form)
    check("fallback 'none' (empty string) is accepted", r.get("ok") is True)
    check("fallback '   ' is treated as none", actions.run({**form, "fallback": "   "}).get("ok") is True)
    check("fallback coder still accepted", actions.run({**form, "fallback": "coder"}).get("ok") is True)
    check("fallback root still refused", actions.run({**form, "fallback": "root"}).get("ok") is False)
    for reason in ("", "   ", None):
        data = {"action": "pause"} if reason is None else {"action": "pause", "reason": reason}
        actions.run(data)
        check(f"pause reason {reason!r} uses the default", CALLS[-1] == ["pause", "--reason", "paused from control board"])
    actions.run({"action": "unblock", "task_id": "t_abc12345", "reason": "   "})
    check("unblock blank reason adds no --reason", CALLS[-1] == ["kanban", "unblock", "t_abc12345"])
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
