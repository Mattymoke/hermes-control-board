"""README checks. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_readme.py"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILS = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def main():
    r = open(os.path.join(ROOT, "README.md")).read()
    heads = re.findall(r"^## (.+)$", r, re.M)
    check("starts with the title", r.startswith("# Hermes Control Board"))
    check("one 'Start it' section", heads.count("Start it") == 1)
    check("install section present", "Install on any machine (your PC or a server)" in heads)
    check("local-only section present", "Local-only or cloud models" in heads)
    check("old login section gone", "Start it at login (optional)" not in heads)
    check("install section comes right after Start it", heads.index("Install on any machine (your PC or a server)") == heads.index("Start it") + 1)
    check("board section still there", "What is on the board" in heads)
    for want in ("./install.sh --enable", "ssh -L 8787:127.0.0.1:8787", "BOARD_HERMES_HOME", "model-mode.py", "enable-linger"):
        check(f"mentions {want}", want in r)
    check("no leftover instruction text", "Mention --port" not in r and "cp .../hermes-dashboard.service" not in r)
    check("no copy of the old service file", "cp /home/matty/agent-work/team-dashboard/hermes-dashboard.service" not in r)
    check("Files lists install.sh and settings.py", "install.sh" in r.split("## Files")[1] and "settings.py" in r.split("## Files")[1])
    check("Files no longer lists hermes-dashboard.service", "hermes-dashboard.service" not in r.split("## Files")[1].split("## Credits")[0])
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
