"""Models + alerts tests. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_phase3.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sections import alerts, models, util  # noqa: E402
import sections  # noqa: E402

FAILS = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


TAGS = {"models": [
    {"name": "zeta:7b", "size": 4_000_000_000, "details": {"family": "llama", "parameter_size": "7B", "quantization_level": "Q4_0"}},
    {"name": "qwen<x>:9b", "size": 6_550_825_566, "details": {"family": "qwen35", "parameter_size": "9.0B", "quantization_level": "Q4_K_M"}},
]}
PS = {"models": [{"name": "qwen<x>:9b", "size_vram": 6_912_988_937, "context_length": 65536, "expires_at": "2026-12-21T17:00:00"}]}


def main():
    rows = models._rows(TAGS, PS, live=True)
    check("one row per model", len(rows) == 2)
    check("rows have 7 cells", all(len(r) == 7 for r in rows))
    check("sorted by name", "qwen" in rows[0][0] and "zeta" in rows[1][0])
    check("names escaped", "qwen&lt;x&gt;:9b" in rows[0][0] and "<x>" not in rows[0][0])
    check("loaded model marked loaded", "loaded" in rows[0][4] and "VRAM" in rows[0][4])
    check("idle model marked idle", "idle" in rows[1][4])
    check("context with separators", "65,536" in rows[0][5])
    check("unload button only on loaded", 'data-action="unload_model"' in rows[0][6] and rows[1][6] == "")
    check("unload asks to confirm", "data-confirm=" in rows[0][6])
    check("no buttons when not live", all(r[6] == "" for r in models._rows(TAGS, PS, live=False)))

    check("gateway active -> none", alerts.gateway_alerts("active") == [])
    check("gateway down -> error", [a[0] for a in alerts.gateway_alerts("inactive")] == ["error"])
    check("gateway unknown -> error", [a[0] for a in alerts.gateway_alerts(None)] == ["error"])
    check("not paused -> none", alerts.paused_alerts(False) == [])
    check("paused -> warn to #command", alerts.paused_alerts(True) == [("warn", "Hermes is paused: new work will not start", "#command")])
    check("cards fine -> none", alerts.card_alerts(0, 0, 1) == [])
    check("blocked -> warn", [a[0] for a in alerts.card_alerts(2, 0, 1)] == ["warn"] and "2 blocked" in alerts.card_alerts(2, 0, 1)[0][1])
    check("waiting, nobody running -> info", [a[0] for a in alerts.card_alerts(0, 3, 0)] == ["info"])
    check("waiting while running -> none", alerts.card_alerts(0, 3, 1) == [])
    check("both -> warn then info", [a[0] for a in alerts.card_alerts(1, 1, 0)] == ["warn", "info"])
    check("spend low -> none", alerts.spend_alerts(1.0) == [])
    check("spend 80% -> warn", [a[0] for a in alerts.spend_alerts(20.0)] == ["warn"])
    check("spend over -> error only", [a[0] for a in alerts.spend_alerts(30.0)] == ["error"])
    check("spend text", "$30.00 of $25" in alerts.spend_alerts(30.0)[0][1])
    check("machine fine -> none", alerts.machine_alerts(50, 60, 70) == [])
    check("machine all bad", [a[0] for a in alerts.machine_alerts(95, 85, 98)] == ["warn", "warn", "info"])
    check("machine unknowns skipped", alerts.machine_alerts(None, None, None) == [])
    check("logs none", alerts.log_alerts(0) == [])
    check("logs some -> warn to #logs", alerts.log_alerts(3)[0][0] == "warn" and alerts.log_alerts(3)[0][2] == "#logs")
    check("all alerts are 3-tuples", all(len(a) == 3 for a in alerts.card_alerts(1, 1, 0) + alerts.machine_alerts(95, 85, 98)))

    util.CONTEXT = {"live": True}
    html = alerts.render()
    check("alerts render something", 'class="alert alert-' in html)
    check("alerts first in SECTIONS", sections.SECTIONS[0] == "alerts")
    check("models in SECTIONS", "models" in sections.SECTIONS)
    check("no TODO left", "TODO" not in open(alerts.__file__).read() + open(models.__file__).read())
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
