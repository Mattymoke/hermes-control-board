import collections
import json
import os
import shutil
import urllib.request

from sections.util import esc, kv, bar, badge, fmt_duration, fmt_bytes, run_cmd
import settings

TITLE = "System health"
ANCHOR = "system"


def _gateway_panel():
    state = (run_cmd(["systemctl", "--user", "is-active", "hermes-gateway"]) or "").strip()
    status = badge("running", "done") if state == "active" else badge(state or "down", "blocked")
    pid = (run_cmd(["systemctl", "--user", "show", "hermes-gateway", "-p", "MainPID", "--value"]) or "").strip()
    uptime = "—"
    if pid.isdigit() and int(pid) > 0:
        secs = (run_cmd(["ps", "-o", "etimes=", "-p", pid]) or "").strip()
        if secs.isdigit():
            uptime = fmt_duration(int(secs))
    tick = "—"
    log = os.path.join(settings.LOGS_DIR, "gateway.log")
    if os.path.exists(log):
        with open(log, encoding="utf-8", errors="replace") as f:
            for line in collections.deque(f, maxlen=500):
                if "kanban dispatcher" in line:
                    tick = line[:19]
    return kv([("Status", status), ("Uptime", esc(uptime)), ("Last dispatcher tick", esc(tick))])


def _machine_panel():
    l1, l5, l15 = os.getloadavg()
    load = f"1m {l1:.2f} · 5m {l5:.2f} · 15m {l15:.2f} ({os.cpu_count()} cores)"
    mem = {}
    with open("/proc/meminfo") as f:
        for line in f:
            key, value = line.split(":", 1)
            mem[key] = int(value.split()[0])   # kB
    total = mem["MemTotal"] * 1024
    used = total - mem["MemAvailable"] * 1024
    with open("/proc/uptime") as f:
        up = float(f.read().split()[0])
    disk = shutil.disk_usage(os.path.expanduser("~"))
    return (kv([("Load", esc(load)), ("Uptime", esc(fmt_duration(up)))])
            + bar(100 * used / total, f"RAM {fmt_bytes(used)} / {fmt_bytes(total)}")
            + bar(100 * disk.used / disk.total, f"Disk {fmt_bytes(disk.used)} / {fmt_bytes(disk.total)} used"))


def _ollama_panel():
    try:
        with urllib.request.urlopen(settings.OLLAMA_URL + "/api/version", timeout=3) as r:
            version = json.loads(r.read()).get("version", "?")
        with urllib.request.urlopen(settings.OLLAMA_URL + "/api/ps", timeout=3) as r:
            models = json.loads(r.read()).get("models", [])
    except Exception:
        return badge("down", "blocked") + f"<p>Ollama not reachable at {esc(settings.OLLAMA_URL)}.</p>"
    parts = [kv([("Ollama", badge("running", "done")), ("Version", esc(version))])]
    if not models:
        parts.append("<p>No model loaded right now (it loads on the next local card).</p>")
    for m in models:
        d = m.get("details", {})
        expires = (m.get("expires_at") or "")[:19].replace("T", " ") or "—"
        parts.append(kv([
            ("Model", f"<b>{esc(m.get('name'))}</b>"),
            ("Size", esc(f"{d.get('parameter_size', '?')} · {d.get('quantization_level', '?')}")),
            ("In VRAM", esc(fmt_bytes(m.get("size_vram")))),
            ("Context", esc(f"{m.get('context_length', 0):,} tokens")),
            ("Unloads at", esc(expires)),
        ]))
    return "".join(parts)


def _gpu_panel():
    out = run_cmd(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,power.limit",
                   "--format=csv,noheader,nounits"])
    if not out:
        return "<p>nvidia-smi unavailable.</p>"
    name, util, mem_used, mem_total, temp, power, limit = [x.strip() for x in out.strip().splitlines()[0].split(",")]
    util, mem_used, mem_total = float(util), float(mem_used), float(mem_total)
    return (f"<p><b>{esc(name)}</b></p>"
            + bar(util, f"GPU load {util:.0f}%")
            + bar(100 * mem_used / mem_total, f"VRAM {mem_used:.0f} / {mem_total:.0f} MiB")
            + kv([("Temperature", esc(f"{temp} °C")), ("Power", esc(f"{power} W of {limit} W"))]))


def render():
    panels = [("Hermes gateway", _gateway_panel), ("Local model (Ollama)", _ollama_panel),
              ("GPU", _gpu_panel), ("Machine", _machine_panel)]
    out = ['<div class="grid">']
    for title, fn in panels:
        try:
            body = fn()
        except Exception as exc:
            body = f'<p class="section-error">Unavailable: {esc(exc)}</p>'
        out.append(f'<div class="panel"><h3>{esc(title)}</h3>{body}</div>')
    out.append("</div>")
    return "".join(out)

