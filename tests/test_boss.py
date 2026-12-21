"""Boss chat backend tests (Hermes is mocked: no paid calls). Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_boss.py"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import boss  # noqa: E402
import settings  # noqa: E402

FAILS = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def jl(*events):
    return "\n".join(json.dumps(e) for e in events) + "\n"


SAMPLE = jl(
    {"type": "system", "subtype": "init", "model": "m", "session_id": ""},
    {"type": "tool_use", "name": "kanban_create", "input": {"title": "Summarise log", "assignee": "local"}},
    {"type": "tool_result", "name": "kanban_create", "output": "{}"},
    {"type": "tool_use", "name": "kanban_list", "input": "{'status': 'ready'}"},
    {"type": "text", "text": "Created "},
    {"type": "text", "text": "t_abc12345."},
    {"type": "result", "session_id": "sess-123456789", "text": "", "tokens": "{'input': 120, 'output': 30, 'total': 150}", "error": ""},
)


def main():
    a = boss.build_args("/usr/bin/hermes", "deepseek/deepseek-v4.1-flash", "")
    check("args: exact list, new chat", a == ["/usr/bin/hermes", "chat", "--query-file", "-", "--format", "stream-json",
                                               "-m", "deepseek/deepseek-v4.1-flash", "--provider", "openrouter",
                                               "-t", boss.TOOLSETS, "--max-turns", str(boss.MAX_TURNS)])
    a2 = boss.build_args("h", "m", "sess-123456789")
    check("args: resume added at the end", a2[-2:] == ["--resume", "sess-123456789"] and len(a2) == len(a) + 2)
    check("args: full toolsets incl. terminal and kanban", {"kanban", "terminal", "file", "web"} <= set(a[a.index("-t") + 1].split(",")))

    p = boss.parse_events(SAMPLE)
    check("parse: reply joined from text pieces when result text empty", p["reply"] == "Created t_abc12345.")
    check("parse: session id", p["session_id"] == "sess-123456789")
    check("parse: tools in order with dict inputs", p["tools"] == [("kanban_create", {"title": "Summarise log", "assignee": "local"}),
                                                                   ("kanban_list", {"status": "ready"})])
    check("parse: tokens from text dict", p["tokens"] == {"input": 120, "output": 30})
    check("parse: no error", p["error"] == "")
    p2 = boss.parse_events(jl({"type": "text", "text": "x"}, {"type": "result", "session_id": "s", "text": "  Final answer  ", "tokens": {"input": 1}}))
    check("parse: result text wins and is stripped", p2["reply"] == "Final answer")
    check("parse: missing output tokens -> 0", p2["tokens"] == {"input": 1, "output": 0})
    p3 = boss.parse_events("not json\n\n" + jl({"type": "result", "session_id": "", "text": "", "error": "Gateway down"}))
    check("parse: junk lines skipped, error kept", p3["error"] == "Gateway down")
    p4 = boss.parse_events("")
    check("parse: no result -> error", p4["error"] == "no result from Hermes" and p4["session_id"] == "" and p4["tokens"] == {"input": 0, "output": 0})
    dup = jl({"type": "tool_use", "tool_call_id": "c1", "name": "kanban_create", "input": {"title": "A"}},
             {"type": "tool_use", "tool_call_id": "c1", "name": "kanban_create", "input": {"title": "A"}},
             {"type": "tool_use", "tool_call_id": "c2", "name": "kanban_create", "input": {"title": "B"}},
             {"type": "result", "session_id": "s", "text": "ok"})
    check("parse: same call id reported twice counts once", [t[1].get("title") for t in boss.parse_events(dup)["tools"]] == ["A", "B"])
    made = jl({"type": "tool_result", "name": "kanban_create", "output": '{"ok": true, "task_id": "t_aaa11111", "status": "ready"}'},
              {"type": "tool_result", "name": "kanban_create", "output": '{"ok": true, "task_id": "t_aaa11111"}'},
              {"type": "tool_result", "name": "kanban_create", "output": '{"ok": false, "error": "x"}'},
              {"type": "tool_result", "name": "kanban_list", "output": '{"ok": true, "task_id": "t_bbb22222"}'},
              {"type": "result", "session_id": "s", "text": "ok"})
    check("parse: created card ids from kanban_create results, once each", boss.parse_events(made)["created"] == ["t_aaa11111"])
    check("parse: created is a list even with no result", boss.parse_events("")["created"] == [])
    check("parse: never raises on odd events", isinstance(boss.parse_events(jl({"type": "tool_use"}, {"type": "result", "tokens": 5})), dict))

    al = boss.action_line
    check("action: create", al("kanban_create", {"title": "Summarise log", "assignee": "local"}) == 'created "Summarise log" for local')
    check("action: create unassigned", al("kanban_create", {"title": "X"}) == 'created "X" for unassigned')
    check("action: comment", al("kanban_comment", {"task_id": "t_1"}) == "commented on t_1")
    check("action: show", al("kanban_show", {"task_id": "t_1"}) == "read card t_1")
    check("action: list with status", al("kanban_list", {"status": "ready"}) == "checked the board (ready)")
    check("action: list plain", al("kanban_list", {}) == "checked the board")
    check("action: block/unblock", al("kanban_block", {"task_id": "t_2"}) == "blocked t_2" and al("kanban_unblock", {"task_id": "t_2"}) == "unblocked t_2")
    check("action: link", al("kanban_link", {}) == "linked cards")
    check("action: other", al("kanban_attach_url", {}) == "attach url")
    check("action: command", al("terminal", {"command": "uptime\n -p"}) == "ran: uptime -p")
    check("action: long command cut", len(al("terminal", {"command": "x" * 500})) == len("ran: ") + 140 and al("terminal", {"command": "x" * 500}).endswith("…"))
    check("action: file read/write/edit", al("read_file", {"path": "/a"}) == "read /a" and al("write_file", {"path": "/b"}) == "wrote /b" and al("patch", {"path": "/c"}) == "edited /c")
    check("action: search and code", al("search_files", {"pattern": "TODO"}) == "searched files for TODO" and al("execute_code", {"code": "print(1)"}) == "ran code: print(1)")
    check("action: web", al("web_search", {"query": "ollama"}) == "searched the web: ollama" and al("web_extract", {"urls": ["https://a", "https://b"]}) == "read web page https://a, https://b")
    check("action: browser", al("browser_cdp", {"url": "https://x"}) == "used the browser: https://x" and al("browser_exec", {}) == "used the browser")
    check("action: missing keys ok", al("kanban_comment", {}) == "commented on ")

    # run() with Hermes mocked
    calls = []

    class P:
        def __init__(self, out, err=""):
            self.stdout, self.stderr, self.returncode = out, err, 0

    def fake_run(args, **kw):
        calls.append((args, kw))
        return P(SAMPLE)

    real = subprocess.run
    boss.subprocess.run = fake_run
    boss.month_spend = lambda: 1.0
    boss.session_cost = lambda sid: 0.002 if sid else 0.0
    settings.cloud_key_present = lambda: True
    try:
        r = boss.run({"message": "  Have local summarise the log  ", "model": settings.BOSS_MODELS[0]})
        check("run: ok", r.get("ok") is True)
        check("run: reply and session", r.get("reply") == "Created t_abc12345." and r.get("session_id") == "sess-123456789")
        check("run: actions in plain words", r.get("actions") == ['created "Summarise log" for local', "checked the board (ready)"])
        check("run: preamble on a new chat", calls[-1][1]["input"].startswith("[Control board]") and calls[-1][1]["input"].endswith("Have local summarise the log"))
        check("run: boss profile home", calls[-1][1]["env"]["HERMES_HOME"] == settings.HERMES_HOME)
        check("run: cost reported", r.get("cost") == 0.002)
        boss.run({"message": "and another", "session_id": "sess-123456789"})
        check("run: no preamble when resuming", calls[-1][1]["input"] == "and another" and "--resume" in calls[-1][0])
        n = len(calls)
        check("run: empty message refused", boss.run({"message": "   "})["ok"] is False)
        check("run: long message refused", boss.run({"message": "x" * (boss.MAX_MESSAGE + 1)})["ok"] is False)
        check("run: unknown model refused", boss.run({"message": "hi", "model": "evil/model"})["ok"] is False)
        check("run: bad session refused", boss.run({"message": "hi", "session_id": "../../etc"})["ok"] is False)
        boss.month_spend = lambda: settings.BUDGET_USD
        check("run: over budget refused", boss.run({"message": "hi"})["ok"] is False)
        settings.cloud_key_present = lambda: False
        boss.month_spend = lambda: 0.0
        check("run: no key refused", boss.run({"message": "hi"})["ok"] is False)
        check("run: refusals never call hermes", len(calls) == n)
        settings.cloud_key_present = lambda: True
        boss.subprocess.run = lambda args, **kw: P(jl({"type": "result", "session_id": "", "text": "", "error": "Gateway down"}))
        r = boss.run({"message": "hi"})
        check("run: hermes error shown", r["ok"] is False and "Gateway down" in r["message"])
    finally:
        boss.subprocess.run = real
    check("no TODO left", "TODO" not in open(boss.__file__).read())
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
