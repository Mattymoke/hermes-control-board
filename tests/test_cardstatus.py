"""Card status tests. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_cardstatus.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cardstatus  # noqa: E402

FAILS = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def card(**kw):
    base = {"id": "t_4166aba6", "title": "Test", "status": "running", "outcome": None, "summary": None, "error": None, "seconds": None}
    base.update(kw)
    return base


def main():
    p = cardstatus.parse_ids
    check("ids: split and strip", p(" t_4166aba6 , t_d38f0bbe") == ["t_4166aba6", "t_d38f0bbe"])
    check("ids: empty and None", p("") == [] and p(None) == [])
    check("ids: bad ones dropped", p("t_4166aba6,../etc,T_ABCDEF12,t_12,t_zzzzzzzz,t_abcdef12") == ["t_4166aba6", "t_abcdef12"])
    check("ids: repeats dropped, order kept", p("t_bbbbbbbb,t_aaaaaaaa,t_bbbbbbbb") == ["t_bbbbbbbb", "t_aaaaaaaa"])
    many = ",".join(f"t_{i:08x}" for i in range(80))
    check("ids: at most 50", len(p(many)) == 50 and p(many)[0] == "t_00000000")

    n = cardstatus.notice
    d = n(card(status="done", summary="Wrote hello.txt\n\n  and checked it.", seconds=19))
    check("done: final, kind, text", d["final"] is True and d["kind"] == "done" and d["text"] == "✓ t_4166aba6 done (19s): Wrote hello.txt and checked it.")
    check("done: keeps id and title", d["id"] == "t_4166aba6" and d["title"] == "Test")
    check("done: no seconds", n(card(status="done", summary="ok"))["text"] == "✓ t_4166aba6 done: ok")
    check("done: no summary", n(card(status="done", seconds=5))["text"] == "✓ t_4166aba6 done (5s): finished with no summary")
    b = n(card(status="blocked", summary="needs a path", error="other"))
    check("blocked: summary first", b["final"] and b["kind"] == "blocked" and b["text"] == "⚠ t_4166aba6 blocked: needs a path")
    check("blocked: falls back to error", n(card(status="blocked", error="boom"))["text"] == "⚠ t_4166aba6 blocked: boom")
    check("blocked: no reason", n(card(status="blocked"))["text"] == "⚠ t_4166aba6 blocked: no reason given")
    f = n(card(status="blocked", outcome="gave_up", error="Iteration budget exhausted"))
    check("blocked status wins over failed outcome", f["kind"] == "blocked")
    g = n(card(status="ready", outcome="gave_up", error="Iteration budget exhausted (60/60)", summary="partial"))
    check("failed: by outcome, error first", g["final"] and g["kind"] == "failed" and g["text"] == "✗ t_4166aba6 failed: Iteration budget exhausted (60/60)")
    check("failed: crashed or timed-out run", n(card(status="ready", outcome="crashed"))["kind"] == "failed" and n(card(status="ready", outcome="timed_out"))["kind"] == "failed")
    check("failed: by status", n(card(status="crashed"))["text"] == "✗ t_4166aba6 failed: no reason given")
    a = n(card(status="archived"))
    check("archived", a["final"] and a["kind"] == "archived" and a["text"] == "– t_4166aba6 archived")
    for st in ("todo", "ready", "running"):
        w = n(card(status=st))
        check(f"waiting: {st}", w["final"] is False and w["kind"] == "waiting" and w["text"] == f"… t_4166aba6 {st}")
    long = n(card(status="done", summary="x" * 1000, seconds=1))["text"]
    check("long summary cut to 400 with …", long.endswith("…") and len(long.split(": ", 1)[1]) == 400)

    real = cardstatus.run("t_4166aba6,bad")
    check("run: reads the real board", real["ok"] is True and isinstance(real["cards"], list))
    check("no TODO left", "TODO" not in open(cardstatus.__file__).read())
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
