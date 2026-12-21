"""Template tests. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_templates.py"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import settings  # noqa: E402
import templates  # noqa: E402
from sections import command, util  # noqa: E402

FAILS = []
WORKERS = {"local", "sysadmin", "coder", "researcher", "writer"}  # template assignees are fixed names


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def main():
    T = templates.TEMPLATES
    check("six templates", len(T) == 6)
    check("expected keys", set(T) == {"summarise-file", "log-check", "extract-csv", "research", "write-up", "script"})
    for k, t in T.items():
        check(f"{k}: has all fields", set(t) == {"label", "title", "assignee", "fallback", "body"})
        check(f"{k}: assignee is a worker", t.get("assignee") in WORKERS)
        check(f"{k}: fallback empty or non-local worker", t.get("fallback") == "" or (t.get("fallback") in WORKERS and t.get("fallback") != "local"))
        b = t.get("body", "")
        check(f"{k}: body has Goal/Steps/Definition of done", all(w in b for w in ("Goal:", "Steps:", "Definition of done:")))
        check(f"{k}: body names an output path under WORK_ROOT", settings.WORK_ROOT + "/" in b)
        check(f"{k}: body has no home path baked in", "/home/matty" not in b or settings.WORK_ROOT.startswith("/home/matty"))
        check(f"{k}: body never uses ~", "~" not in b)
        check(f"{k}: body under 1200 chars", len(b) < 1200)
        check(f"{k}: title 3-120 chars, one line", 3 <= len(t.get("title", "")) <= 120 and "\n" not in t.get("title", ""))
    check("research goes to researcher", T.get("research", {}).get("assignee") == "researcher")
    check("write-up goes to writer", T.get("write-up", {}).get("assignee") == "writer")
    check("json_data parses", isinstance(json.loads(templates.json_data()), dict))
    check("options_html has 7 options", templates.options_html(util.esc).count("<option") == 7)

    util.CONTEXT = {"live": True}
    command._paused = lambda: False
    html = command.render()
    check("command form has the template picker", 'class="template-picker"' in html)
    check("command embeds template JSON", 'id="card-templates"' in html and 'type="application/json"' in html)
    check("no TODO left in templates.py", "TODO" not in open(templates.__file__).read())
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
