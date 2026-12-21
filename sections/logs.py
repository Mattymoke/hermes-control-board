import collections
import os
import re
import settings
from datetime import datetime, timedelta

from sections.util import esc, badge, table

TITLE = "Warnings and errors"
ANCHOR = "logs"
LOG_FILES = [os.path.join(settings.LOGS_DIR, "errors.log"), os.path.join(settings.LOGS_DIR, "gateway.log")]
LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ (WARNING|ERROR|CRITICAL) ([^:]+): (.*)$")


def _entries():
    """Return unique log entries, newest first, as dicts: time, level, source, message, file, count."""
    unique = {}
    for name in LOG_FILES:
        path = os.path.expanduser(name)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = collections.deque(f, maxlen=3000)
        for line in lines:
            m = LINE.match(line.rstrip("\n"))
            if m is None:
                continue
            level, source, message = m.group(2), m.group(3), m.group(4)
            key = (level, source, message)
            entry = {"time": m.group(1), "level": level, "source": source,
                     "message": message, "file": os.path.basename(path)}
            if key in unique:
                unique[key]["count"] += 1
                if m.group(1) > unique[key]["time"]:
                    unique[key]["time"] = m.group(1)
            else:
                unique[key] = entry
                unique[key]["count"] = 1
    return sorted(unique.values(), key=lambda e: e["time"], reverse=True)


def render():
    entries = _entries()
    since = (datetime.now() - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
    errors = sum(e["count"] for e in entries if e["level"] != "WARNING" and e["time"] >= since)
    warnings = sum(e["count"] for e in entries if e["level"] == "WARNING" and e["time"] >= since)
    big = "font-size:2rem;font-weight:700;color:"
    panels = ('<div class="grid">'
              f'<div class="panel"><h3>Errors (24h)</h3><p style="{big}var(--error)">{errors}</p></div>'
              f'<div class="panel"><h3>Warnings (24h)</h3><p style="{big}var(--warning)">{warnings}</p></div>'
              '</div>')
    rows = []
    for e in entries[:25]:
        level = badge(e["level"], "ready" if e["level"] == "WARNING" else "blocked")
        msg = e["message"] if len(e["message"]) <= 250 else e["message"][:250] + "…"
        rows.append([esc(e["time"]), level, f'{esc(e["source"])}<br><small>{esc(e["file"])}</small>',
                     esc(msg), esc(e["count"])])
    return panels + "<h3>Latest</h3>" + table(["Last seen", "Level", "Source", "Message", "Times"], rows)
