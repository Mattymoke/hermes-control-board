"""Extra action checks found in review. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_actions_hardening.py"""
import os
import sys
import tempfile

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
    if "--body-file" in args:
        CALLS[-1].append(os.path.dirname(args[args.index("--body-file") + 1]))
    return 0, '{"id": "t_abc12345"}'


actions._hermes = fake


def main():
    base = {"action": "create_card", "title": "Test card", "assignee": "local", "body": "Do it."}
    check("fallback not a worker refused", actions.run({**base, "fallback": "root"})["ok"] is False)
    check("fallback not a string refused", actions.run({**base, "fallback": ["coder"]})["ok"] is False)
    check("body over 20000 refused", actions.run({**base, "body": "x" * 20001})["ok"] is False)
    check("body exactly 20000 ok", actions.run({**base, "body": "x" * 20000})["ok"] is True)
    check("temp file goes to the system temp dir", CALLS and CALLS[-1][-1] == tempfile.gettempdir())
    check("no hard-coded TMPDIR", "TMPDIR" not in open(actions.__file__).read())
    actions.run({"action": "pause", "reason": "  maintenance  "})
    check("pause uses the stripped reason", CALLS[-1] == ["pause", "--reason", "maintenance"])
    check("pause two-line reason refused", actions.run({"action": "pause", "reason": "a\nb"})["ok"] is False)
    check("unblock reason too long refused", actions.run({"action": "unblock", "task_id": "t_abc12345", "reason": "r" * 301})["ok"] is False)
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
