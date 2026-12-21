"""Command center tests. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_command.py"""
import os
import sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build_dashboard  # noqa: E402
from sections import command, util  # noqa: E402

FAILS = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


class Collect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def parse(html):
    p = Collect()
    p.feed(html)
    return p.tags


def main():
    opts = command._options(["a", "b<c"], "a")
    t = parse(opts)
    check("_options makes one option per value", [x[0] for x in t] == ["option", "option"])
    check("_options marks the selected one", "selected" in t[0][1] and "selected" not in t[1][1])
    check("_options escapes values", "b&lt;c" in opts and "b<c" not in opts)

    util.CONTEXT = {"live": False}
    check("not live shows the --serve hint", "--serve" in command.render())

    util.CONTEXT = {"live": True, "csrf": "x"}
    command._paused = lambda: False
    html = command.render()
    tags = parse(html)
    buttons = [a for tag, a in tags if tag == "button"]
    check("running state offers Pause with a confirm", any(b.get("data-action") == "pause" and b.get("data-confirm") for b in buttons))
    check("running state shows 'running'", ">running<" in html)
    forms = [a for tag, a in tags if tag == "form"]
    check("one create_card form", len(forms) == 1 and forms[0].get("data-action") == "create_card")
    names = {a.get("name") for tag, a in tags if tag in ("input", "select", "textarea")}
    check("form fields are title, assignee, fallback, body, template", names == {"title", "assignee", "fallback", "body", "template"})
    sel = [a for tag, a in tags if tag == "option"]
    check("worker list has 5 workers + fallback options (1 none + 4) and template picker (7)", len(sel) == 17)
    check("local selected as worker, coder as fallback",
          'value="local" selected' in html and 'value="coder" selected' in html)
    check("submit button exists", any(b.get("type") == "submit" for b in buttons))

    command._paused = lambda: True
    html = command.render()
    check("paused state offers Resume", 'data-action="resume"' in html and 'data-action="pause"' not in html)
    check("paused state shows 'paused'", ">paused<" in html)

    out, nav = build_dashboard.render_extra_sections()
    check("command is in SECTIONS", "command" in __import__("sections").SECTIONS)
    check("command section carries the keep class", 'class="extra keep" id="command"' in out)
    check("other sections do not keep", 'class="extra" id="system"' in out)
    check("no TODO left in command.py", "TODO" not in open(command.__file__).read())
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
