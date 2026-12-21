"""Portability tests: the board must not be tied to one PC.
Run: cd team-dashboard && python3 tests/test_portable.py

1. Static: no machine-specific values outside settings.py.
2. Fake machine: build the whole board against a tiny fake Hermes install (one worker, a different model,
   no GPU, no Ollama, no logs) and check every section still renders."""
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILS = []

FORBIDDEN = [
    (re.escape(os.path.expanduser("~")), "a path in this user's home folder"),
    (r"11434", "the Ollama port (use settings.OLLAMA_URL)"),
    (r"RTX 5070", "the GPU name (use settings.runs_on())"),
    (r"CachyOS", "this PC's OS name"),
    (r"\.hermes", "a ~/.hermes path (use settings.HERMES_HOME / state_db / config_path)"),
    (r"\.local/bin", "the hermes path (use settings.HERMES_BIN)"),
    (r"[\"']local[\"'],\s*[\"']sysadmin[\"']", "a hard-coded worker list (use settings.WORKERS)"),
    (r"[\"']boss[\"'],\s*[\"']local[\"']", "a hard-coded profile list (use settings.PROFILES)"),
    (r"qwen", "a model name (use settings.LOCAL_MODEL or the installed list)"),
]
SKIP_DIRS = {"tests", "_staging", "tools", ".git", "__pycache__"}
SKIP_FILES = {"settings.py"}


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def code_files():
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            if (f.endswith(".py") or f.endswith(".js")) and f not in SKIP_FILES:
                yield os.path.join(d, f)


def static_checks():
    for path in sorted(code_files()):
        rel = os.path.relpath(path, ROOT)
        for n, line in enumerate(open(path), 1):
            for pat, what in FORBIDDEN:
                if re.search(pat, line):
                    check(f"{rel}:{n} has {what}", False)
    check("static scan finished", True)


def fake_machine():
    tmp = tempfile.mkdtemp(prefix="board-fake-")
    try:
        home = os.path.join(tmp, "hermes")
        os.makedirs(os.path.join(home, "profiles", "local"))
        with open(os.path.join(home, "profiles", "local", "config.yaml"), "w") as f:
            f.write('model:\n  default: "tiny-test-model"\n  provider: custom\n')
        src = sqlite3.connect("file:" + os.path.expanduser("~/.hermes/kanban.db") + "?mode=ro", uri=True)
        dst = sqlite3.connect(os.path.join(home, "kanban.db"))
        src.backup(dst)
        src.close()
        for (table,) in dst.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
            dst.execute(f'DELETE FROM "{table}"')   # same tables, no rows: a brand-new install
        dst.commit()
        dst.close()
        work = os.path.join(tmp, "work")
        os.makedirs(work)
        bindir = os.path.join(tmp, "bin")        # PATH with python only: no nvidia-smi, no hermes
        os.makedirs(bindir)
        os.symlink(sys.executable, os.path.join(bindir, "python3"))
        out = os.path.join(tmp, "page.html")
        env = {"HOME": tmp, "PATH": bindir, "BOARD_HERMES_HOME": home, "BOARD_WORK_ROOT": work,
               "BOARD_OLLAMA_URL": "http://127.0.0.1:9", "LANG": "C.UTF-8"}
        r = subprocess.run([sys.executable, os.path.join(ROOT, "build_dashboard.py"), "--out", out],
                           env=env, capture_output=True, text=True, timeout=120, cwd=tmp)
        check("fake machine: build exits 0", r.returncode == 0)
        if r.returncode != 0:
            print(r.stderr[-1500:])
            return
        page = open(out).read()
        errors = re.findall(r'id="([a-z-]+)"><h2>[^<]*</h2><div class="section-error">([^<]*)', page)
        for sid, msg in errors:
            check(f"fake machine: section {sid} renders ({msg[:120]})", False)
        check("fake machine: no section failed", not errors)
        check("fake machine: shows the fake model", "tiny-test-model" in page)
        check("fake machine: no other workers invented", ">sysadmin<" not in page and ">writer<" not in page)
        menu = subprocess.run([sys.executable, "-c", "import templates; print(templates.options_html(lambda s: s))"],
                              env=env, capture_output=True, text=True, timeout=60, cwd=ROOT).stdout
        check("fake machine: templates for missing workers hidden", "Research a question" not in menu and "Summarise a file" in menu)
        check("fake machine: no real paths leak", os.path.expanduser("~/.hermes") not in page)
        os.remove(os.path.join(home, "kanban.db"))          # brand-new install: no board yet
        r = subprocess.run([sys.executable, os.path.join(ROOT, "build_dashboard.py"), "--out", out],
                           env=env, capture_output=True, text=True, timeout=120, cwd=tmp)
        check("new install (no kanban.db): build exits 0", r.returncode == 0)
        check("new install: no section errors", r.returncode == 0 and "section-error" not in open(out).read())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    static_checks()
    fake_machine()
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS[:12]}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
