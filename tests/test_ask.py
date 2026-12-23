"""Ask-local tests. Run: cd team-dashboard && python3 tests/test_ask.py
The model is NOT really called: _post and _installed are replaced by fakes."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ask  # noqa: E402
from sections import util  # noqa: E402

FAILS = []
SENT = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def main():
    ask._installed = lambda: [ask.DEFAULT_MODEL, "qwen3.5:9b"]     # whatever local is set to on this machine

    def fake_post(path, payload, timeout=300):
        SENT.append((path, payload))
        return {"message": {"role": "assistant", "content": "Hello there!"}, "eval_count": 4}
    ask._post = fake_post

    r = ask.run({"prompt": "Say hi"})
    check("answer returned", r.get("ok") is True and r.get("answer") == "Hello there!")
    check("default model used", r.get("model") == ask.DEFAULT_MODEL)
    check("tokens and seconds reported", r.get("tokens") == 4 and isinstance(r.get("seconds"), (int, float)))
    path, payload = SENT[-1]
    check("calls /api/chat", path == "/api/chat")
    check("no streaming, no thinking", payload.get("stream") is False and payload.get("think") is False)
    check("context set to 8192", payload.get("options", {}).get("num_ctx") == 8192)
    check("single user message", payload["messages"] == [{"role": "user", "content": "Say hi"}])

    ask.run({"prompt": "Q", "system": "Be brief.", "model": "qwen3.5:9b"})
    path, payload = SENT[-1]
    check("system message first", payload["messages"][0] == {"role": "system", "content": "Be brief."})
    check("chosen model used", payload["model"] == "qwen3.5:9b")

    n = len(SENT)
    check("empty prompt refused", ask.run({"prompt": "   "})["ok"] is False)
    check("huge prompt refused", ask.run({"prompt": "x" * 8001})["ok"] is False)
    check("unknown model refused", ask.run({"prompt": "hi", "model": "gpt-9"})["ok"] is False)
    check("long system refused", ask.run({"prompt": "hi", "system": "s" * 2001})["ok"] is False)
    check("refused input never calls the model", len(SENT) == n)

    ask._post = lambda *a, **k: {"error": "model busy"}
    r = ask.run({"prompt": "hi"})
    check("model error reported", r["ok"] is False and "model busy" in r["message"])

    def boom(*a, **k):
        raise OSError("connection refused")
    ask._post = boom
    r = ask.run({"prompt": "hi"})
    check("connection error reported", r["ok"] is False and "connection refused" in r["message"])

    util.CONTEXT = {"live": True}
    from sections import asklocal
    html = asklocal.render()
    check("ask section has the form", 'id="ask-form"' in html and 'name="prompt"' in html)
    check("ask section lists models", 'value="qwen3.5:9b"' in html)
    check("ask is in SECTIONS", "asklocal" in __import__("sections").SECTIONS)
    check("no TODO left in ask.py", "TODO" not in open(ask.__file__).read())
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
