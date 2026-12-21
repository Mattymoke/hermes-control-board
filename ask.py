"""Ask the local model a question straight from the control board (POST /api/ask). Free: runs on this machine."""
import json
import time
import urllib.request
import settings

OLLAMA = settings.OLLAMA_URL
DEFAULT_MODEL = settings.LOCAL_MODEL if ":" in settings.LOCAL_MODEL else settings.LOCAL_MODEL + ":latest"


def _installed():
    """Names of the models Ollama has installed, e.g. ["my-model:latest", "other:7b"]."""
    with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=5) as r:
        return [m["name"] for m in json.loads(r.read()).get("models", [])]


def _post(path, payload, timeout=300):
    """POST JSON to Ollama and return the parsed JSON reply."""
    req = urllib.request.Request(f"{OLLAMA}{path}", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def run(data):
    """data: {"prompt": str 1-8000 chars, "model": optional installed model name, "system": optional str 0-2000}.
    Steps:
      1. prompt = (data.get("prompt") or "").strip(); if not 1 <= len(prompt) <= 8000 return {"ok": False, "message": "Prompt must be 1-8000 characters"}
      2. model = data.get("model") or DEFAULT_MODEL; if model not in _installed() return {"ok": False, "message": "Unknown model"}
      3. system = (data.get("system") or "").strip(); if len(system) > 2000 return {"ok": False, "message": "System prompt too long"}
      4. messages = [] ; if system: messages.append({"role": "system", "content": system}); then messages.append({"role": "user", "content": prompt})
      5. start = time.time(); reply = _post("/api/chat", {"model": model, "messages": messages, "stream": False, "think": False, "options": {"num_ctx": 8192}})
         wrap steps 2 and 5 in try/except Exception as exc -> return {"ok": False, "message": f"Local model error: {exc}"}
      6. If reply has "error": return {"ok": False, "message": "Local model error: " + str(reply["error"])}
      7. return {"ok": True, "message": "Answered", "answer": reply["message"]["content"], "model": model,
                "seconds": round(time.time() - start, 1), "tokens": reply.get("eval_count", 0)}"""
    prompt = (data.get("prompt") or "").strip()
    if not (1 <= len(prompt) <= 8000):
        return {"ok": False, "message": "Prompt must be 1-8000 characters"}

    model = data.get("model") or DEFAULT_MODEL
    try:
        if model not in _installed():
            return {"ok": False, "message": "Unknown model"}
    except Exception as exc:
        return {"ok": False, "message": f"Local model error: {exc}"}

    system = (data.get("system") or "").strip()
    if len(system) > 2000:
        return {"ok": False, "message": "System prompt too long"}

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    start = time.time()
    try:
        reply = _post("/api/chat", {"model": model, "messages": messages, "stream": False, "think": False, "options": {"num_ctx": 8192}})
    except Exception as exc:
        return {"ok": False, "message": f"Local model error: {exc}"}

    if "error" in reply:
        return {"ok": False, "message": "Local model error: " + str(reply["error"])}

    return {"ok": True, "message": "Answered", "answer": reply["message"]["content"], "model": model,
            "seconds": round(time.time() - start, 1), "tokens": reply.get("eval_count", 0)}
