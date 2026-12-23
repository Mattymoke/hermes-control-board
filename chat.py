"""Plain chat (POST /api/chat): you and one local model, nothing in between. No boss, no Hermes, no tools, no cards,
no hidden instructions: the messages go straight to Ollama and the reply streams back as it is written. Free.

start(data) checks the input and opens the reply; the server then sends each event as one JSON line:
  {"text": "..."}                                                    a piece of the reply
  {"done": true, "model", "seconds", "tokens", "speed", "dropped", "cut"}   the end
  {"error": "..."}                                                   it broke part-way
"""
import json
import re
import time
import urllib.error
import urllib.request

import modelswitch
import settings

MAX_MESSAGE = 8000          # characters in one message
MAX_HISTORY = 40000         # characters of conversation sent to the model; the oldest messages are left out first
NUM_CTX = 16384             # context for models that do not set their own
TIMEOUT = 600               # seconds without a word from Ollama (a big model can take a while to load)

_info = {}                  # model name -> {"chat": bool, "ctx": bool}, so page refreshes do not ask Ollama each time


class Invalid(Exception):
    pass


def _open(path, payload=None, timeout=5):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(settings.OLLAMA_URL + path, data=data, headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def _show(name):
    """Can this model chat (embedding models cannot), and does it set its own context size?"""
    if name not in _info:
        with _open("/api/show", {"model": name}) as r:
            d = json.load(r)
        _info[name] = {"chat": "completion" in (d.get("capabilities") or ["completion"]),
                       "ctx": bool(re.search(r"^num_ctx\s", d.get("parameters") or "", re.MULTILINE))}
    return _info[name]


def models():
    """Installed models that can chat, as [{"name", "size"}]. Raises OSError when Ollama is not reachable."""
    with _open("/api/tags") as r:
        tags = json.load(r).get("models", [])
    return [{"name": t["name"], "size": t.get("size", 0)} for t in tags if _show(t["name"])["chat"]]


def default_model(names):
    """The local worker's model if it is installed, else the first one."""
    mine = modelswitch._norm(settings.LOCAL_MODEL) if settings.LOCAL_MODEL else ""
    return mine if mine in names else (names[0] if names else "")


def trim(messages):
    """Drop the oldest messages until the rest fits MAX_HISTORY. Returns (kept, how many were dropped).
    The newest message always stays, and what is kept starts with a user message."""
    kept, size = [], 0
    for m in reversed(messages):
        size += len(m["content"])
        if kept and size > MAX_HISTORY:
            break
        kept.insert(0, m)
    while kept[0]["role"] != "user":
        kept.pop(0)
    return kept, len(messages) - len(kept)


def _check(data):
    raw = data.get("messages")
    if not isinstance(raw, list) or not raw:
        raise Invalid("Type a message first")
    messages = []
    for m in raw:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant") or not isinstance(m.get("content"), str):
            raise Invalid("Bad conversation")
        messages.append({"role": m["role"], "content": m["content"]})
    last = messages[-1]
    if last["role"] != "user" or not last["content"].strip():
        raise Invalid("Type a message first")
    if len(last["content"]) > MAX_MESSAGE:
        raise Invalid(f"Message too long (max {MAX_MESSAGE} characters)")
    model = data.get("model")
    try:
        if not isinstance(model, str) or model not in [m["name"] for m in models()]:
            raise Invalid("That model is not installed in Ollama")
    except (OSError, ValueError) as exc:
        raise Invalid(f"Ollama is not reachable: {exc}")
    return messages, model


def _ollama_error(exc):
    try:
        return json.load(exc).get("error") or str(exc)
    except (ValueError, AttributeError):
        return str(exc)


def start(data):
    """Returns {"ok": False, "message"} when refused, else a generator of events (see the top of this file)."""
    try:
        messages, model = _check(data)
    except Invalid as exc:
        return {"ok": False, "message": str(exc)}
    messages, dropped = trim(messages)
    payload = {"model": model, "messages": messages, "stream": True, "think": False}
    if not _show(model)["ctx"]:          # a model with its own size keeps it, so it is not reloaded between chat and cards
        payload["options"] = {"num_ctx": NUM_CTX}
    return _reply(payload, dropped)


def _reply(payload, dropped):
    t0 = time.time()
    try:
        # Closing this connection (the Stop button closes the browser's side) makes Ollama stop writing.
        with _open("/api/chat", payload, TIMEOUT) as r:
            for line in r:
                d = json.loads(line)
                if d.get("error"):
                    yield {"error": f"Model error: {d['error']}"}
                    return
                text = (d.get("message") or {}).get("content")
                if text:
                    yield {"text": text}
                if d.get("done"):
                    tokens, ns = d.get("eval_count") or 0, d.get("eval_duration") or 0
                    yield {"done": True, "model": payload["model"], "seconds": round(time.time() - t0, 1),
                           "tokens": tokens, "speed": round(tokens / (ns / 1e9), 1) if ns else 0,
                           "dropped": dropped, "cut": d.get("done_reason") == "length"}
                    return
        yield {"error": "The model stopped before finishing"}
    except urllib.error.HTTPError as exc:
        yield {"error": f"Model error: {_ollama_error(exc)}"}
    except (OSError, ValueError) as exc:
        yield {"error": f"Lost contact with Ollama: {exc}"}
