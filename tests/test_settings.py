"""settings.py tests. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_settings.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import settings  # noqa: E402

FAILS = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def main():
    u = settings.ollama_url
    check("ollama: default", u({}) == "http://127.0.0.1:11434")
    check("ollama: empty values ignored", u({"BOARD_OLLAMA_URL": "", "OLLAMA_HOST": ""}) == "http://127.0.0.1:11434")
    check("ollama: board url wins", u({"BOARD_OLLAMA_URL": "http://x:1/", "OLLAMA_HOST": "y"}) == "http://x:1")
    check("ollama: 0.0.0.0:11434", u({"OLLAMA_HOST": "0.0.0.0:11434"}) == "http://127.0.0.1:11434")
    check("ollama: bare host", u({"OLLAMA_HOST": "gpu-box"}) == "http://gpu-box:11434")
    check("ollama: host:port", u({"OLLAMA_HOST": "192.168.1.5:9000"}) == "http://192.168.1.5:9000")
    check("ollama: :port", u({"OLLAMA_HOST": ":11500"}) == "http://127.0.0.1:11500")
    check("ollama: https with slash", u({"OLLAMA_HOST": "https://ai.lan:8443/"}) == "https://ai.lan:8443")
    check("ollama: scheme no port", u({"OLLAMA_HOST": "http://box"}) == "http://box:11434")

    with tempfile.TemporaryDirectory() as h:
        check("workers: no profiles folder -> []", settings.discover_workers(h) == [])
        for name, cfg in (("writer", True), ("local", True), ("coder", True), ("junk", False)):
            os.makedirs(os.path.join(h, "profiles", name))
            if cfg:
                open(os.path.join(h, "profiles", name, "config.yaml"), "w").write("model:\n  default: x\n")
        open(os.path.join(h, "profiles", "stray.txt"), "w").write("not a folder")
        check("workers: local first, rest A-Z, only with config", settings.discover_workers(h) == ["local", "coder", "writer"])
    check("workers: missing path never raises", settings.discover_workers("/nonexistent/x") == [])

    m = settings.model_default
    check("model: quoted", m('model:\n  # pick one\n  default: "qwen3.5-9b-64k"\n  provider: custom\n') == "qwen3.5-9b-64k")
    check("model: single quotes", m("model:\n  default: 'a/b'\n") == "a/b")
    check("model: plain", m("x: 1\nmodel:\n  provider: p\n  default: z-ai/glm-5.3\nother:\n  default: nope\n") == "z-ai/glm-5.3")
    check("model: not in other block", m("other:\n  default: nope\nmodel:\n  provider: p\n") == "")
    check("model: commented default skipped", m("model:\n  # default: old\n  default: new\n") == "new")
    check("model: blank lines inside block ok", m("model:\n\n  default: k\n") == "k")
    check("model: empty text", m("") == "")

    check("paths hang off HERMES_HOME", settings.KANBAN_DB.startswith(settings.HERMES_HOME) and settings.state_db("boss").startswith(settings.HERMES_HOME))
    check("this machine finds the local model", settings.LOCAL_MODEL != "")
    check("this machine finds workers", "local" in settings.WORKERS)
    check("runs_on is a phrase", settings.runs_on().startswith("runs on "))
    check("no TODO left", "TODO" not in open(settings.__file__).read())
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
