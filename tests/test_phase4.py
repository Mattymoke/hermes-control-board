"""Live feed + trends tests. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_phase4.py"""
import json
import os
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sections  # noqa: E402
from sections import live, trends  # noqa: E402

FAILS = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def ts(y, m, d, h=12):
    return datetime(y, m, d, h).timestamp()


def main():
    calls = json.dumps([
        {"call_id": "a", "function": {"name": "terminal", "arguments": json.dumps({"command": "ls -la\n/tmp"})}},
        {"call_id": "b", "function": {"name": "write_file", "arguments": json.dumps({"path": "/x/y.py", "content": "..."})}},
        {"call_id": "c", "function": {"name": "odd", "arguments": "not json"}},
    ])
    parsed = live.parse_tool_calls(calls)
    check("parse: three calls", len(parsed) == 3)
    check("parse: names", [p[0] for p in parsed] == ["terminal", "write_file", "odd"])
    check("parse: args parsed to dict", parsed[1][1].get("path") == "/x/y.py")
    check("parse: bad args become {}", parsed[2][1] == {})
    check("parse: None -> []", live.parse_tool_calls(None) == [])
    check("parse: bad JSON -> []", live.parse_tool_calls("{nope") == [])
    check("parse: not a list -> []", live.parse_tool_calls('{"a": 1}') == [])
    check("summary: terminal", live.summarise_call("terminal", {"command": "ls -la\n/tmp"}) == "$ ls -la /tmp")
    check("summary: write_file", live.summarise_call("write_file", {"path": "/x/y.py"}) == "write /x/y.py")
    check("summary: read_file", live.summarise_call("read_file", {"path": "/a"}) == "read /a")
    check("summary: patch", live.summarise_call("patch", {"path": "/a"}) == "edit /a")
    check("summary: search", live.summarise_call("search_files", {"pattern": "foo"}) == "search foo")
    check("summary: complete", live.summarise_call("kanban_complete", {"summary": "done it"}) == "complete: done it")
    check("summary: missing key ok", live.summarise_call("terminal", {}) == "$ ")
    check("summary: other tool", live.summarise_call("foo", {"a": 1}) == 'foo {"a": 1}')
    long = live.summarise_call("terminal", {"command": "x" * 500})
    check("summary: cut to 140 with …", len(long) == 140 and long.endswith("…"))
    check("live renders", isinstance(live.render(), str))

    keys = trends.day_keys(3, date(2026, 12, 21))
    check("day_keys", keys == ["2026-12-19", "2026-12-20", "2026-12-21"])
    check("day_keys across a month", trends.day_keys(2, date(2027, 1, 1)) == ["2026-12-31", "2027-01-01"])
    b = trends.bucket([(ts(2026, 12, 20), 1), (ts(2026, 12, 20, 18), 2), (ts(2026, 12, 1), 5), (None, 9)], keys)
    check("bucket: every key present", set(b) == set(keys))
    check("bucket: sums per day", b["2026-12-20"] == 3 and b["2026-12-19"] == 0 and b["2026-12-21"] == 0)
    html = trends.bars({"2026-12-19": 1, "2026-12-20": 4, "2026-12-21": 0}, keys)
    check("bars: one row per day", html.count('class="bar-row"') == 3)
    check("bars: max is 100%", "width:100%" in html and "width:25%" in html and "width:0%" in html)
    check("bars: MM-DD labels", ">12-19<" in html and ">12-21<" in html)
    check("bars: all zero is fine", trends.bars({k: 0 for k in keys}, keys).count("width:0%") == 3)
    check("bars: custom format", "$0.500" in trends.bars({"2026-12-19": 0.5}, ["2026-12-19"], lambda v: f"${v:.3f}"))
    check("trends renders 3 panels", trends.render().count('class="panel"') == 3)
    check("live and trends in SECTIONS", "live" in sections.SECTIONS and "trends" in sections.SECTIONS)
    check("no TODO left", "TODO" not in open(live.__file__).read() + open(trends.__file__).read())
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
