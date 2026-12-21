"""Alerts: one banner at the top with everything that needs attention. Green "All clear" when nothing does."""
import os
import shutil
import sqlite3
import time

from sections.util import esc, run_cmd

TITLE = "Alerts"
ANCHOR = "alerts"
POSITION = "top"     # shown above the tiles
KANBAN_DB = "/home/matty/.hermes/kanban.db"
BUDGET_USD = 25.0

# Every check below is a pure function: it gets numbers in and returns a LIST of alerts.
# An alert is a tuple (level, text, href) where level is "error", "warn" or "info",
# and href is "#anchor" of the section to look at. Return [] when all is fine.


def gateway_alerts(state):
    """state is the output of systemctl is-active (e.g. "active", "inactive", "failed", or None).
    Not "active" -> [("error", "Hermes gateway is not running: no cards will be dispatched", "#system")]."""
    if state != "active":
        return [("error", "Hermes gateway is not running: no cards will be dispatched", "#system")]
    return []


def paused_alerts(paused):
    """paused is True/False. True -> [("warn", "Hermes is paused: new work will not start", "#command")]."""
    if paused:
        return [("warn", "Hermes is paused: new work will not start", "#command")]
    return []


def card_alerts(blocked, waiting, running):
    """blocked = number of blocked cards, waiting = number of ready cards older than 10 minutes, running = number running.
    blocked > 0  -> ("warn", f"{blocked} blocked card(s) need a look", "#all-cards")
    waiting > 0 and running == 0 -> ("info", f"{waiting} card(s) waiting with no worker running", "#all-cards")
    Return all that apply, in that order."""
    alerts = []
    if blocked > 0:
        alerts.append(("warn", f"{blocked} blocked card(s) need a look", "#all-cards"))
    if waiting > 0 and running == 0:
        alerts.append(("info", f"{waiting} card(s) waiting with no worker running", "#all-cards"))
    return alerts


def spend_alerts(spent, budget=BUDGET_USD):
    """spent and budget in US dollars.
    spent >= budget          -> ("error", f"Over budget: ${spent:.2f} of ${budget:.0f}", "#costs")
    spent >= 0.8 * budget    -> ("warn", f"80% of budget used: ${spent:.2f} of ${budget:.0f}", "#costs")
    (only the first that matches)."""
    if spent >= budget:
        return [("error", f"Over budget: ${spent:.2f} of ${budget:.0f}", "#costs")]
    if spent >= 0.8 * budget:
        return [("warn", f"80% of budget used: ${spent:.2f} of ${budget:.0f}", "#costs")]
    return []


def machine_alerts(disk_pct, gpu_temp, vram_pct):
    """Any argument may be None (unknown): skip it.
    disk_pct >= 90  -> ("warn", f"Disk {disk_pct:.0f}% full", "#system")
    gpu_temp >= 83  -> ("warn", f"GPU is hot: {gpu_temp:.0f} °C", "#system")
    vram_pct >= 97  -> ("info", f"VRAM nearly full ({vram_pct:.0f}%)", "#models")
    Return all that apply, in that order."""
    alerts = []
    if disk_pct is not None and disk_pct >= 90:
        alerts.append(("warn", f"Disk {disk_pct:.0f}% full", "#system"))
    if gpu_temp is not None and gpu_temp >= 83:
        alerts.append(("warn", f"GPU is hot: {gpu_temp:.0f} °C", "#system"))
    if vram_pct is not None and vram_pct >= 97:
        alerts.append(("info", f"VRAM nearly full ({vram_pct:.0f}%)", "#models"))
    return alerts


def log_alerts(errors_24h):
    """errors_24h = number of ERROR/CRITICAL log lines in the last 24 hours.
    > 0 -> [("warn", f"{errors_24h} error(s) in the Hermes logs today", "#logs")]."""
    if errors_24h > 0:
        return [("warn", f"{errors_24h} error(s) in the Hermes logs today", "#logs")]
    return []


# ---------------- gathering real numbers (Boss wrote these) ----------------

def _card_counts():
    c = sqlite3.connect(f"file:{KANBAN_DB}?mode=ro", uri=True)
    blocked = c.execute("SELECT COUNT(*) FROM tasks WHERE status='blocked'").fetchone()[0]
    waiting = c.execute("SELECT COUNT(*) FROM tasks WHERE status='ready' AND created_at < ?", (time.time() - 600,)).fetchone()[0]
    running = c.execute("SELECT COUNT(*) FROM tasks WHERE status='running'").fetchone()[0]
    c.close()
    return blocked, waiting, running


def _gpu():
    out = run_cmd(["nvidia-smi", "--query-gpu=temperature.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"])
    if not out:
        return None, None
    t, used, total = [float(x) for x in out.splitlines()[0].split(",")]
    return t, 100 * used / total


def gather():
    """Run every check against the real machine. A check that cannot get its numbers is skipped."""
    alerts = []
    tries = [
        lambda: gateway_alerts((run_cmd(["systemctl", "--user", "is-active", "hermes-gateway"]) or "").strip() or None),
        lambda: paused_alerts(os.path.exists(os.path.expanduser("~/.hermes/ESTOP"))),
        lambda: card_alerts(*_card_counts()),
        lambda: spend_alerts(sum(r["cost"] for r in __import__("sections.costs", fromlist=["_usage"])._usage())),
        lambda: machine_alerts(100 * shutil.disk_usage(os.path.expanduser("~")).used / shutil.disk_usage(os.path.expanduser("~")).total, *_gpu()),
        lambda: log_alerts(_errors_24h()),
    ]
    for t in tries:
        try:
            alerts += t()
        except Exception:
            pass
    order = {"error": 0, "warn": 1, "info": 2}
    return sorted(alerts, key=lambda a: order.get(a[0], 3))


def _errors_24h():
    from sections import logs
    since = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 86400))
    return sum(e["count"] for e in logs._entries() if e["level"] != "WARNING" and e["time"] >= since)


def render():
    alerts = gather()
    if not alerts:
        return '<div class="alert alert-ok">All clear: gateway up, nothing blocked, budget fine, machine healthy.</div>'
    return "".join(f'<a class="alert alert-{esc(level)}" href="{esc(href)}">{esc(text)}</a>' for level, text, href in alerts)
