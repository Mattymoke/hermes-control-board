"""Run every test file in tests/ and print one summary. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/run_all.py"""
import glob
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
failed = []
for path in sorted(glob.glob(os.path.join(HERE, "tests", "test_*.py"))):
    name = os.path.basename(path)
    p = subprocess.run([sys.executable, path], cwd=HERE, capture_output=True, text=True, timeout=300)
    last = (p.stdout.strip().splitlines() or ["(no output)"])[-1]
    print(f"{'ok  ' if p.returncode == 0 else 'FAIL'} {name}: {last}")
    if p.returncode != 0:
        failed.append(name)
        print("\n".join("     " + l for l in (p.stdout + p.stderr).splitlines() if "FAIL" in l or "Error" in l)[:2000])
print()
print("ALL PASS" if not failed else f"FAILED: {', '.join(failed)}")
sys.exit(1 if failed else 0)
