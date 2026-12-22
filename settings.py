"""Everything machine-specific about the control board lives here, so the board runs on any Linux box.

Defaults work out of the box for a normal Hermes install. Override any of them with environment variables
(handy for systemd) or a board.json file next to this one, e.g. {"WORK_ROOT": "/srv/agent-work"}.

  BOARD_HERMES_HOME Hermes data folder                       default ~/.hermes
                    (not HERMES_HOME: Hermes points that at a profile folder inside workers)
  HERMES_BIN        the hermes command                       default: found on PATH, else ~/.local/bin/hermes
  BOARD_WORK_ROOT   where workers write their output         default ~/agent-work
  BOARD_OLLAMA_URL  Ollama address                           default from OLLAMA_HOST, else http://127.0.0.1:11434
"""
import json
import os
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")


def _overrides():
    path = os.path.join(HERE, "board.json")
    try:
        with open(path) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


_FILE = _overrides()


def _get(name, env, default):
    return os.environ.get(env) or _FILE.get(name) or default


def ollama_url(env):
    """The Ollama base URL (no trailing slash) from an environment dict `env`.
    Rules, first match wins:
      1. env["BOARD_OLLAMA_URL"] if set and not empty -> use it as is (just strip a trailing "/").
      2. env["OLLAMA_HOST"] if set and not empty (this is Ollama's own setting, e.g. "0.0.0.0:11434",
         "192.168.1.5", "http://gpu-box:11434", ":11434"):
           - if it has no "://", put "http://" in front
           - if the host part is "0.0.0.0" or empty, use "127.0.0.1" instead (0.0.0.0 means "listen on all", not an address to call)
           - if there is no port, add ":11434"
           - strip a trailing "/"
      3. otherwise "http://127.0.0.1:11434"
    Examples: {"OLLAMA_HOST": "0.0.0.0:11434"} -> "http://127.0.0.1:11434"
              {"OLLAMA_HOST": "gpu-box"} -> "http://gpu-box:11434"
              {"OLLAMA_HOST": "https://ai.lan:8443/"} -> "https://ai.lan:8443"
    Never raise."""
    # First check BOARD_OLLAMA_URL (if set and not empty)
    board_url = env.get("BOARD_OLLAMA_URL")
    if board_url is not None and board_url.strip():
        return board_url.rstrip("/") or "http://127.0.0.1:11434"
    
    # Then check OLLAMA_HOST (if set and not empty)
    ollama_host = env.get("OLLAMA_HOST")
    if ollama_host is not None and ollama_host.strip():
        host_port = ollama_host.strip()

        # If it already has a scheme, handle trailing slash and add default port if needed
        if "://" in host_port:
            base_url = host_port.rstrip("/")
            after_scheme = host_port[host_port.find("://") + 3:]
            colon_pos = after_scheme.find(":")
            # If there's a : at position > 0, it's a port (not the one in ://)
            if colon_pos != -1 and colon_pos > 0:
                return base_url
            else:
                return f"{base_url}:11434"

        # No scheme - need to construct http://host:port
        # Handle :port format like ":11500" (starts with :)
        if host_port.startswith(":"):
            return f"http://127.0.0.1{host_port}"

        # Split on the rightmost colon for host:port cases (but not port-like)
        parts = host_port.rsplit(":", 1)
        host_part = parts[0]
        port_part = parts[1] if len(parts) > 1 else "11434"

        # Handle empty or 0.0.0.0 cases (0.0.0.0 means "listen on all", use localhost to call)
        if not host_part or host_part == "0.0.0.0":
            base_host = "127.0.0.1"
        else:
            base_host = host_part

        return f"http://{base_host}:{port_part}"
    
    return "http://127.0.0.1:11434"


def discover_workers(hermes_home):
    """Worker names = the folder names inside <hermes_home>/profiles that contain a config.yaml.
    Order: "local" first if present, then the rest sorted A-Z. Return [] if the profiles folder is missing.
    Never raise."""
    profiles_path = os.path.join(hermes_home, "profiles")
    try:
        entries = os.listdir(profiles_path)
    except OSError:
        return []
    
    # Filter to only directories that contain config.yaml (skip stray files like stray.txt)
    workers = []
    for name in entries:
        full_path = os.path.join(profiles_path, name)
        if os.path.isdir(full_path):
            cfg_path = os.path.join(full_path, "config.yaml")
            if os.path.isfile(cfg_path):
                workers.append(name)
    
    # Return local first if present, then sorted others
    if "local" in workers:
        return ["local"] + sorted([d for d in workers if d != "local"])
    else:
        return sorted(workers)


def model_default(config_text):
    """The main model name from a Hermes config.yaml text, WITHOUT using a yaml library.
    Find the top-level line "model:" (no indentation). In the indented lines after it (until the next line that is
    not indented and not blank), find the first line whose stripped text starts with "default:". Return the value
    after "default:", stripped, with surrounding single or double quotes removed. Ignore comment lines (stripped text
    starts with "#"). Return "" if not found.
    Example: 'model:\\n  # pick one\\n  default: "qwen3.5-9b-64k"\\n  provider: custom\\n' -> "qwen3.5-9b-64k" """
    import sys
    in_block = False
    for line in config_text.splitlines():
        if not in_block:
            if line.rstrip() == "model:":
                in_block = True
                continue
            continue
        if line.strip() == "":
            continue
        if not line[0].isspace():
            break
        s = line.strip()
        if s.startswith("#"):
            continue
        if s.startswith("default:"):
            value = s[len("default:"):].strip()
            # Strip quotes - handle both single and double quotes
            if len(value) >= 2 and (value[0] == value[-1] and value[0] in ('"', "'")):
                result = value[1:-1]
            else:
                result = value
            return result
    # If we get here, either the text was empty or no model block found
    return ""


# BOARD_HERMES_HOME, not HERMES_HOME: Hermes sets HERMES_HOME to a profile folder inside every worker.
HERMES_HOME = _get("HERMES_HOME", "BOARD_HERMES_HOME", os.path.join(HOME, ".hermes"))
HERMES_BIN = _get("HERMES_BIN", "HERMES_BIN", shutil.which("hermes") or os.path.join(HOME, ".local", "bin", "hermes"))
WORK_ROOT = _get("WORK_ROOT", "BOARD_WORK_ROOT", os.path.join(HOME, "agent-work"))
OLLAMA_URL = _FILE.get("OLLAMA_URL") if _FILE.get("OLLAMA_URL") and not os.environ.get("BOARD_OLLAMA_URL") else ollama_url(os.environ)
KANBAN_DB = os.path.join(HERMES_HOME, "kanban.db")
ESTOP = os.path.join(HERMES_HOME, "ESTOP")
LOGS_DIR = os.path.join(HERMES_HOME, "logs")


def profile_dir(name):
    """The boss is Hermes's default profile (HERMES_HOME itself); every worker has its own folder."""
    return HERMES_HOME if name == "boss" else os.path.join(HERMES_HOME, "profiles", name)


def config_path(name):
    return os.path.join(profile_dir(name), "config.yaml")


def state_db(name):
    return os.path.join(profile_dir(name), "state.db")


WORKERS = discover_workers(HERMES_HOME) or ["local"]
FALLBACKS = [w for w in WORKERS if w != "local"]
HAS_BOSS = os.path.exists(config_path("boss"))
PROFILES = (["boss"] if HAS_BOSS else []) + WORKERS


def _read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""


LOCAL_MODEL = model_default(_read(config_path("local")))

_gpu = None


def gpu_name():
    """Name of the first NVIDIA GPU, or "" when there is none (cached)."""
    global _gpu
    if _gpu is None:
        _gpu = ""
        if shutil.which("nvidia-smi"):
            try:
                out = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                                     capture_output=True, text=True, timeout=5).stdout
                _gpu = out.strip().splitlines()[0].replace("NVIDIA GeForce ", "").strip() if out.strip() else ""
            except (OSError, subprocess.SubprocessError, IndexError):
                _gpu = ""
    return _gpu


def runs_on():
    """Short phrase for UI text, e.g. "runs on the RTX 5070" or "runs on this machine"."""
    g = gpu_name()
    return f"runs on the {g}" if g else "runs on this machine"


# ---------------- Boss chat (cloud boss model that hands work to the local worker) ----------------
# Models offered in the Boss chat; the first is the default. Override with board.json {"BOSS_MODELS": [...]}.
BOSS_MODELS = _FILE.get("BOSS_MODELS") or [
    "deepseek/deepseek-v4.1-flash",
    "z-ai/glm-5.3",
    "anthropic/claude-haiku-5.5",
    "anthropic/claude-sonnet-5.5",
]
# OpenRouter models offered in each cloud worker's menu on the Team view (any other OpenRouter model can be typed in
# with "Other…"). Cheapest first, roughly. Override with board.json {"CLOUD_MODELS": [...]}.
CLOUD_MODELS = _FILE.get("CLOUD_MODELS") or [
    "qwen/qwen4-35b-a3b",
    "mistralai/mistral-5-flash",
    "z-ai/glm-5.3",
    "anthropic/claude-haiku-5.5",
    "deepseek/deepseek-v4.1-flash",
    "minimax/minimax-m3",
    "deepseek/deepseek-v4-pro-0813",
    "moonshotai/kimi-k2.6",
    "x-ai/grok-4.3",
    "z-ai/glm-5.4",
    "qwen/qwen4-max",
    "google/gemini-4-hydrogen",
    "anthropic/claude-sonnet-5.5",
    "anthropic/claude-sonnet-5.6",
    "openai/gpt-6.2-sol",
    "anthropic/claude-opus-5.6",
]
# Monthly team budget in US dollars: the Boss chat refuses new turns once this month's spend reaches it.
BUDGET_USD = float(_get("BUDGET_USD", "BOARD_BUDGET_USD", 25.0))


def cloud_key_present():
    """True if an OpenRouter key is set (environment or Hermes .env). Only checks that one exists; never returns it."""
    if os.environ.get("OPENROUTER_API_KEY"):
        return True
    for line in _read(os.path.join(HERMES_HOME, ".env")).splitlines():
        name, _, value = line.partition("=")
        if name.strip() == "OPENROUTER_API_KEY" and value.strip().strip("'\""):
            return True
    return False
