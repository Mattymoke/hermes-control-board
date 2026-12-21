"""Layout tests: every section belongs to exactly one view, and the page has the sidebar shell.
Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_layout.py"""
import importlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build_dashboard  # noqa: E402
import layout  # noqa: E402
import sections  # noqa: E402

FAILS = []
STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def main():
    anchors = [importlib.import_module(f"sections.{n}").ANCHOR for n in sections.SECTIONS]
    core = ["now", "all-cards", "past-cards"]
    missing = [a for a in anchors + core if a not in layout.VIEW_OF]
    check("every section anchor is in a view", not missing)
    listed = [a for _, _, _, anchors_ in layout.VIEWS for a in anchors_]
    check("no anchor listed twice", len(listed) == len(set(listed)))
    stale = [a for a in listed if a not in anchors + core]
    check("no view lists a section that does not exist", not stale)
    ids = [v[0] for v in layout.VIEWS]
    check("groups name every view once", sorted(i for _, g in layout.GROUPS for i in g) == sorted(ids))
    check("boss chat is the first view", layout.VIEWS[0][3] == ["boss"])

    page = build_dashboard.build_page()
    check("sidebar and main shell", '<aside class="sidebar" id="sidebar">' in page and '<main class="main" id="main">' in page)
    check("one link per view", len(re.findall(r'class="side-link"', page)) == len(layout.VIEWS))
    tagged = dict(re.findall(r'id="([a-z-]+)"[^>]*data-view="([a-z]+)"', page))
    check("every section on the page carries its view", all(tagged.get(a) == layout.VIEW_OF[a] for a in anchors + core))
    check("old link wall gone", 'class="topnav"' not in page)
    check("timestamp kept for live refresh", 'class="timestamp"' in page)
    check("no hard-coded old colours left", "#f7768e" not in page and "Total Cards" not in page)
    check("badge counts are numbers", all(b.isdigit() for b in re.findall(r'class="badge badge-\w+">([^<]*)<', page)))

    for name in ("views.js", "theme.js"):
        check(f"static/{name} exists", os.path.isfile(os.path.join(STATIC, name)))
    import server
    check("server loads views.js", "views.js" in server.SCRIPTS)
    css = open(os.path.join(STATIC, "style.css")).read()
    check("light theme defined", ":root.light" in css)
    check("old colour names kept for inline styles", all(f"--{n}:" in css for n in ("muted", "info", "success", "warning", "error")))
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
