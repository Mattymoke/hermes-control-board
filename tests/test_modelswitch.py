"""Model switching tests. Runs the real `hermes config set` against COPIES of the profile configs in a temp folder:
the real configs are never touched. Ollama and OpenRouter answers are faked.
Run: cd team-dashboard && python3 tests/test_modelswitch.py"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import settings  # noqa: E402
import actions  # noqa: E402
import modelswitch  # noqa: E402
from sections import roster, util  # noqa: E402

FAILS = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


LOCAL = """model:
  default: "small-9b"

  provider: "custom"

  base_url: "http://127.0.0.1:11434/v1"
  context_length: 65536

auxiliary:
  vision:
    provider: custom
    model: small-9b
  compression:
    provider: custom
    model: small-9b
  title_generation:
    provider: custom
    model: something-else
"""
CLOUD = """model:
  default: "z-ai/glm-5.3"

  provider: "openrouter"

  base_url: "https://openrouter.ai/api/v1"
"""


def main():
    real_home = settings.HERMES_HOME
    tmp = tempfile.mkdtemp(prefix="board-modelswitch-")
    try:
        for name, text in (("local", LOCAL), ("coder", CLOUD)):
            os.makedirs(os.path.join(tmp, "profiles", name))
            open(os.path.join(tmp, "profiles", name, "config.yaml"), "w").write(text)
        settings.HERMES_HOME = tmp
        check("test uses a temp folder, not the real Hermes home", settings.config_path("local").startswith(tmp))

        modelswitch.ollama_models = lambda: [
            {"name": "small-9b:latest", "size": 6.6e9, "tools": True, "vision": True},
            {"name": "big-35b:q4", "size": 21e9, "tools": True, "vision": False},
            {"name": "embedder:latest", "size": 1e9, "tools": False, "vision": False},
            {"name": "x/qwen-abliterated:35b", "size": 21e9, "tools": True, "vision": True}]
        catalogue = {"z-ai/glm-5.3": {"in": 0.08, "out": 1.55, "tools": True},
                     "acme/new-model": {"in": 1.0, "out": 2.0, "tools": True},
                     "acme/no-tools": {"in": 0.1, "out": 0.1, "tools": False}}
        modelswitch.openrouter_catalogue = lambda max_age=0: catalogue
        modelswitch.cached_prices = lambda: catalogue

        check("kind: local", modelswitch.kind("local") == "local")
        check("kind: cloud", modelswitch.kind("coder") == "cloud")
        check("helpers on the old model found", modelswitch._helpers_on("local", "small-9b") == ["vision", "compression"])

        def act(**kw):
            return actions.run({"action": "set_model", **kw})

        r = act(worker="local", model="nope:1b")
        check("local: not installed is refused", not r["ok"] and "not installed" in r["message"])
        r = act(worker="local", model="embedder")
        check("local: model without tools is refused", not r["ok"] and "tools" in r["message"])
        r = act(worker="local", model="small-9b:latest")
        check("local: same model is a no-op", r["ok"] and "already" in r["message"])
        r = act(worker="local", model="big-35b:q4")
        check("local: switch works", r["ok"] and "big-35b:q4" in r["message"])
        text = open(settings.config_path("local")).read()
        check("local: model.default written", modelswitch.model_block("local")["default"] == "big-35b:q4")
        check("local: compression helper moved with it", modelswitch._helpers_on("local", "big-35b:q4") == ["compression"])
        check("local: vision helper stays (new model cannot read images)", "vision:\n    provider: custom\n    model: small-9b" in text)
        check("local: unrelated helper untouched", "model: something-else" in text)
        check("local: rest of the file kept", "context_length: 65536" in text and 'base_url: "http://127.0.0.1:11434/v1"' in text)
        check("local: hermes kept a backup", os.listdir(os.path.join(tmp, "profiles", "local", "backups", "config")))

        r = act(worker="coder", model="acme/new-model")
        check("cloud: model from OpenRouter's list works", r["ok"] and modelswitch.model_block("coder")["default"] == "acme/new-model")
        r = act(worker="coder", model="acme/missing")
        check("cloud: unknown model refused", not r["ok"] and "no model called" in r["message"])
        r = act(worker="coder", model="acme/no-tools")
        check("cloud: model without tools refused", not r["ok"] and "tools" in r["message"])
        r = act(worker="coder", model="not an id; rm -rf /")
        check("cloud: junk id refused", not r["ok"])
        r = act(worker="coder", model="a/b\nc")
        check("cloud: multi-line refused", not r["ok"])
        r = act(worker="root", model="z-ai/glm-5.3")
        check("unknown worker refused", not r["ok"])
        check("cloud: provider untouched", modelswitch.model_block("coder")["provider"] == "openrouter")

        util.CONTEXT = {"live": True}
        menu = roster.model_menu("local", "big-35b:q4")
        check("menu: local lists tool models only", "big-35b:q4" in menu and "embedder" not in menu)
        check("menu: current one selected", '<option value="big-35b:q4" selected>' in menu)
        check("menu: no-refusals model is flagged", 'data-wild=1>x/qwen-abliterated:35b' in menu and "no refusals" in menu)
        cloud = roster.model_menu("coder", "acme/new-model")
        check("menu: cloud has prices, current, and Other", "$0.08/$1.55" in cloud and 'value="acme/new-model" selected' in cloud and "__other__" in cloud)
        check("menu: values escaped", "<option value=\"<" not in roster.model_menu("coder", '"><b>x'))
        util.CONTEXT = {"live": False}
        check("menu: plain text when not live", roster.model_menu("coder", "z-ai/glm-5.3") == "z-ai/glm-5.3")
    finally:
        settings.HERMES_HOME = real_home
        shutil.rmtree(tmp, ignore_errors=True)
    check("real Hermes home restored", settings.HERMES_HOME == real_home)
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
