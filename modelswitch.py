"""Switch a worker's model from the Team view (Boss wrote this).

Each Hermes profile has a model block in its config.yaml (default, provider, base_url). A worker on Ollama
(the local worker) can switch to any installed Ollama model that can call tools; a worker on OpenRouter can switch
to any model OpenRouter lists. Changes go through Hermes's own `hermes config set`, which edits only that line and
keeps a backup in <profile>/backups/config. A running card keeps its model; the next card uses the new one.
"""
import json
import os
import re
import subprocess
import threading
import time
import urllib.request

import settings

OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"   # public catalogue; no key is sent
CLOUD_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,60}/[A-Za-z0-9][A-Za-z0-9._:-]{0,100}$")
LOCAL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,100}(:[A-Za-z0-9._-]{1,60})?$")
# Background helpers in a local profile. When local switches model, the ones that used the old model move too,
# so Ollama keeps one model loaded instead of swapping two in and out of the GPU.
HELPERS = ["vision", "compression", "background_review", "kanban_decomposer", "web_extract",
           "title_generation", "session_search"]

_catalogue = {"at": 0.0, "models": {}}      # id -> {"in": $/M, "out": $/M, "tools": bool}
_fetching = threading.Lock()


class Refused(ValueError):
    pass


# ---------------- reading ----------------

def model_block(name):
    """{"default", "provider", "base_url"} from the profile's config.yaml model: block ("" when missing)."""
    try:
        text = open(settings.config_path(name), encoding="utf-8", errors="replace").read()
    except OSError:
        return {"default": "", "provider": "", "base_url": ""}
    m = re.search(r"^model:\n((?:[ \t]+.*\n|[ \t]*\n)*)", text, re.MULTILINE)
    block = m.group(1) if m else ""

    def get(key):
        k = re.search(r'^  ' + key + r':\s*"?([^"\n#]*?)"?\s*$', block, re.MULTILINE)
        return k.group(1).strip() if k else ""
    return {"default": get("default"), "provider": get("provider"), "base_url": get("base_url")}


def kind(name):
    """"local" for an Ollama/loopback worker, "cloud" for OpenRouter, "" for anything else (not switchable here)."""
    b = model_block(name)
    if b["provider"] == "openrouter" or "openrouter.ai" in b["base_url"]:
        return "cloud"
    if any(h in b["base_url"] for h in ("127.0.0.1", "localhost", "[::1]")) or b["provider"] == "ollama":
        return "local"
    return ""


def _norm(model):
    """Ollama treats "x" and "x:latest" as the same model."""
    return model if ":" in model.split("/")[-1] else model + ":latest"


def ollama_models():
    """Installed Ollama models as [{"name", "size", "tools", "vision"}]; [] when Ollama is not reachable."""
    try:
        with urllib.request.urlopen(settings.OLLAMA_URL + "/api/tags", timeout=4) as r:
            tags = json.load(r).get("models", [])
    except (OSError, ValueError):
        return []
    out = []
    for t in tags:
        caps = _capabilities(t.get("name", ""))
        out.append({"name": t.get("name", ""), "size": t.get("size", 0),
                    "tools": "tools" in caps, "vision": "vision" in caps})
    return out


def _capabilities(model):
    req = urllib.request.Request(settings.OLLAMA_URL + "/api/show", data=json.dumps({"model": model}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=4) as r:
            return json.load(r).get("capabilities") or []
    except (OSError, ValueError):
        return []


def cloud_choices(current=""):
    """The OpenRouter models offered in the menu: settings.CLOUD_MODELS, plus the worker's current one."""
    out = list(dict.fromkeys(list(settings.CLOUD_MODELS) + ([current] if current else [])))
    return out


def openrouter_catalogue(max_age=6 * 3600):
    """OpenRouter's public model list as {id: {"in", "out", "tools"}} (prices in $ per million tokens),
    cached for 6 hours. Raises Refused if it cannot be fetched."""
    if _catalogue["models"] and time.time() - _catalogue["at"] < max_age:
        return _catalogue["models"]
    req = urllib.request.Request(OPENROUTER_MODELS_URL, headers={"User-Agent": "hermes-control-board"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.load(r).get("data", [])
    except (OSError, ValueError) as exc:
        raise Refused(f"could not check the model against OpenRouter's list ({exc.__class__.__name__}); try again")
    models = {}
    for m in data:
        if not m.get("id"):
            continue
        price = m.get("pricing") or {}
        try:
            pin, pout = float(price.get("prompt", 0)) * 1e6, float(price.get("completion", 0)) * 1e6
        except (TypeError, ValueError):
            pin = pout = None
        models[m["id"]] = {"in": pin, "out": pout, "tools": "tools" in (m.get("supported_parameters") or [])}
    if not models:
        raise Refused("OpenRouter's model list came back empty; try again")
    _catalogue.update(at=time.time(), models=models)
    return models


def cached_prices():
    """Whatever catalogue is cached now (maybe {}); starts a background refresh when it is missing or old,
    so building the page never waits on the network."""
    if not _catalogue["models"] or time.time() - _catalogue["at"] > 6 * 3600:
        def refresh():
            if _fetching.acquire(blocking=False):
                try:
                    openrouter_catalogue()
                except Refused:
                    pass
                finally:
                    _fetching.release()
        threading.Thread(target=refresh, daemon=True).start()
    return _catalogue["models"]


# ---------------- changing ----------------

def _config_set(name, key, value):
    env = dict(os.environ, HERMES_HOME=settings.profile_dir(name))
    try:
        p = subprocess.run([settings.HERMES_BIN, "config", "set", key, value], capture_output=True, text=True,
                           timeout=60, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refused(f"could not run hermes: {exc}")
    if p.returncode != 0:
        raise Refused("hermes refused: " + (p.stdout + p.stderr).strip()[-400:])


def _helpers_on(name, model):
    """Helper names in this profile whose model is `model`."""
    try:
        text = open(settings.config_path(name), encoding="utf-8", errors="replace").read()
    except OSError:
        return []
    m = re.search(r"^auxiliary:\n((?:[ \t]+.*\n|[ \t]*\n)*)", text, re.MULTILINE)
    if not m:
        return []
    found, current = [], None
    for line in m.group(1).splitlines():
        h = re.match(r"^  ([a-z_]+):\s*$", line)
        if h:
            current = h.group(1)
            continue
        v = re.match(r'^    model:\s*"?([^"\n#]*?)"?\s*$', line)
        if v and current in HELPERS and _norm(v.group(1).strip()) == _norm(model):
            found.append(current)
    return found


def switch(name, model):
    """Validate, then set the worker's model. Returns a short message for the toast. Raises Refused."""
    if name not in settings.PROFILES:
        raise Refused("unknown worker")
    if not isinstance(model, str) or not model.strip():
        raise Refused("pick a model")
    model = model.strip()
    k = kind(name)
    old = model_block(name)["default"]
    if k == "local":
        if not LOCAL_ID.match(model):
            raise Refused("that does not look like an Ollama model name")
        installed = {_norm(m["name"]): m for m in ollama_models()}
        if not installed:
            raise Refused("Ollama is not answering, so the model cannot be checked")
        info = installed.get(_norm(model))
        if not info:
            raise Refused(f"{model} is not installed in Ollama (ollama pull {model})")
        if not info["tools"]:
            raise Refused(f"{model} cannot call tools, and Hermes workers need tools")
    elif k == "cloud":
        if not CLOUD_ID.match(model):
            raise Refused("an OpenRouter model id looks like provider/model, e.g. z-ai/glm-5.3")
        if model not in settings.CLOUD_MODELS:
            found = openrouter_catalogue().get(model)
            if not found:
                raise Refused(f"OpenRouter has no model called {model}")
            if not found["tools"]:
                raise Refused(f"{model} cannot call tools on OpenRouter, and Hermes workers need tools")
    else:
        raise Refused(f"{name} is not on Ollama or OpenRouter, so it cannot be switched here")
    same = _norm(model) == _norm(old) if k == "local" else model == old
    if same:
        return f"{name} already uses {model}"

    helpers = _helpers_on(name, old) if k == "local" else []
    if k == "local" and "vision" in helpers and not info["vision"]:
        helpers.remove("vision")          # the new model cannot read images: leave image reading on the old one
    _config_set(name, "model.default", model)
    for h in helpers:
        _config_set(name, f"auxiliary.{h}.model", model)
    msg = f"{name} now uses {model} (was {old or 'unset'}); the next card picks it up"
    if helpers:
        msg += f"; {len(helpers)} helper job(s) moved with it"
    return msg
