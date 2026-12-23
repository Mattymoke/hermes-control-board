"""Plain chat tests, against a fake Ollama and the real board server. Run: cd team-dashboard && python3 tests/test_chat.py"""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chat  # noqa: E402
import server  # noqa: E402
import settings  # noqa: E402
from sections import plainchat, util  # noqa: E402

FAILS, SENT = [], []
MODE = {"chat": "ok"}
STOPPED = threading.Event()
MODELS = {"small:latest": {"capabilities": ["completion"], "parameters": "num_ctx    65536\ntop_k 20"},
          "big<b>:35b": {"capabilities": ["completion", "tools"], "parameters": "top_k 20"},
          "embedder:latest": {"capabilities": ["embedding"]}}


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


class FakeOllama(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _start(self, code=200):
        self.send_response(code)
        self.end_headers()

    def _line(self, obj):
        self.wfile.write(json.dumps(obj).encode() + b"\n")
        self.wfile.flush()

    def do_GET(self):
        self._start()
        self._line({"models": [{"name": n, "size": 6.6e9} for n in MODELS]})

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            self._start()
            return self._line(MODELS[data["model"]])
        SENT.append(data)
        if MODE["chat"] == "http":
            self._start(500)
            return self._line({"error": "out of memory"})
        self._start()
        if MODE["chat"] == "endless":
            try:
                for _ in range(1000):
                    self._line({"message": {"content": "la "}})
                    time.sleep(0.01)
            except OSError:
                STOPPED.set()
            return
        self._line({"message": {"content": "Hel"}})
        self._line({"message": {"content": "lo é"}})
        if MODE["chat"] == "error":
            return self._line({"error": "boom"})
        if MODE["chat"] == "ok":
            self._line({"message": {"content": ""}, "done": True, "eval_count": 50, "eval_duration": 10**9})


def listen(handler):
    s = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def main():
    fake = listen(FakeOllama)
    settings.OLLAMA_URL = f"http://127.0.0.1:{fake.server_address[1]}"
    settings.LOCAL_MODEL = "small"
    user = {"role": "user", "content": "hi"}
    ask = lambda **k: chat.start({"model": "small:latest", "messages": [user], **k})  # noqa: E731

    names = [m["name"] for m in chat.models()]
    check("lists chat models, not embedding models", names == ["small:latest", "big<b>:35b"])
    check("default is the local worker's model", chat.default_model(names) == "small:latest")
    check("default falls back to the first", chat.default_model(["x:1"]) == "x:1" and chat.default_model([]) == "")

    events = list(ask())
    check("reply comes in pieces", [e["text"] for e in events[:-1]] == ["Hel", "lo é"])
    check("end has model, tokens and speed", events[-1]["done"] and events[-1]["model"] == "small:latest"
          and events[-1]["tokens"] == 50 and events[-1]["speed"] == 50.0)
    check("only your messages are sent: no system prompt, no tools",
          SENT[-1]["messages"] == [user] and "tools" not in SENT[-1])
    check("a model with its own context size keeps it", "options" not in SENT[-1])
    talk = [user, {"role": "assistant", "content": "yo"}, {"role": "user", "content": "and?"}]
    list(ask(model="big<b>:35b", messages=talk))
    check("chosen model gets the whole conversation", SENT[-1]["model"] == "big<b>:35b" and SENT[-1]["messages"] == talk)
    check("other models get a sensible context size", SENT[-1]["options"] == {"num_ctx": chat.NUM_CTX})

    n = len(SENT)
    bad = [{"messages": []}, {"messages": "hi"}, {"messages": [{"role": "user", "content": "  "}]},
           {"messages": [{"role": "system", "content": "x"}, user]}, {"messages": [user, talk[1]]},
           {"messages": [{"role": "user", "content": "x" * (chat.MAX_MESSAGE + 1)}]}, {"messages": [{"role": "user"}]},
           {"model": "nope"}, {"model": None}, {"model": "embedder:latest"}]
    check("bad input refused", all(isinstance(r := ask(**b), dict) and r["ok"] is False for b in bad))
    check("refused input never reaches the model", len(SENT) == n)

    long = [{"role": r, "content": "x" * 7000} for r in ("user", "assistant") * 5] + [user]
    kept, dropped = chat.trim(long)
    check("long chats drop the oldest first", kept[-1] == user and dropped > 0 and len(kept) + dropped == len(long))
    check("what is kept fits and starts with you", sum(len(m["content"]) for m in kept) <= chat.MAX_HISTORY and kept[0]["role"] == "user")

    MODE["chat"] = "error"
    check("error part-way is reported", "boom" in list(ask())[-1]["error"])
    MODE["chat"] = "http"
    check("Ollama's own error text is shown", "out of memory" in list(ask())[-1]["error"])
    MODE["chat"] = "cut"
    check("a reply that just ends is an error", "error" in list(ask())[-1])
    MODE["chat"] = "ok"

    board = listen(server.Handler)
    url = f"http://127.0.0.1:{board.server_address[1]}/api/chat"

    def post(data, token=server.CSRF_TOKEN):
        return urllib.request.urlopen(urllib.request.Request(url, json.dumps(data).encode(), {
            "Content-Type": "application/json", "X-CSRF-Token": token}), timeout=10)

    def status(*a):
        try:
            return post(*a).status
        except urllib.error.HTTPError as exc:
            return exc.code
    good = {"model": "small:latest", "messages": [user]}
    lines = [json.loads(x) for x in post(good).read().splitlines()]
    check("server streams the events as JSON lines", [x.get("text") for x in lines[:2]] == ["Hel", "lo é"] and lines[-1]["done"])
    check("no token, no chat", status(good, "wrong") == 403)
    check("bad input is a 400", status({"messages": []}) == 400)
    MODE["chat"] = "endless"
    r = post(good)
    r.readline()
    r.close()
    check("closing the page stops the model", STOPPED.wait(5))

    util.CONTEXT = {"live": True}
    page = plainchat.render()
    check("section has the form and Stop", 'id="chat-form"' in page and 'id="chat-stop"' in page)
    check("model names are escaped", "big&lt;b&gt;:35b" in page and "<b>" not in page)
    check("embedding model not offered", "embedder" not in page)
    fake.shutdown()
    fake.server_close()
    check("Ollama down: says so", "not reachable" in plainchat.render())
    check("Ollama down: chat refused", "not reachable" in ask()["message"])
    util.CONTEXT = {}
    check("snapshot has no form", "<form" not in plainchat.render())
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
