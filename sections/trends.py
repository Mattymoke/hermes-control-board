"""Trends: cards created and finished per day, and spend per day, for the last 14 days."""
import os
import sqlite3
import time
from datetime import date, datetime, timedelta

from sections.util import esc

TITLE = "Trends (14 days)"
ANCHOR = "trends"
KANBAN_DB = "/home/matty/.hermes/kanban.db"
WORKERS = ["boss", "local", "sysadmin", "coder", "researcher", "writer"]


def day_keys(days, today):
    """List of the last `days` dates as "YYYY-MM-DD" strings, oldest first, ending with `today` (a datetime.date).
    Example: day_keys(3, date(2026, 12, 21)) == ["2026-12-19", "2026-12-20", "2026-12-21"]"""
    start = today - timedelta(days=days - 1)
    return [(start + timedelta(days=i)).isoformat() for i in range(days)]


def bucket(pairs, keys):
    """pairs: list of (unix_seconds, amount). keys: list from day_keys.
    Return a dict {key: total} with EVERY key present (0 when nothing that day). A pair counts for the day of
    datetime.fromtimestamp(ts).strftime("%Y-%m-%d"); pairs whose day is not in keys are ignored; None timestamps are ignored."""
    result = {key: 0.0 for key in keys}
    for ts, amount in pairs:
        if ts is None:
            continue
        try:
            day = datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
        except (ValueError, OSError, OverflowError):
            continue
        if day in result:
            result[day] += amount
    return result


def bars(series, keys, fmt=str):
    """HTML bar rows: one row per key. series is {key: value}. The widest bar is the largest value (100%).
    Row: <div class="bar-row"><span class="bar-label">MM-DD</span><span class="bar-track"><span class="bar-fill" style="width:P%"></span></span><span class="bar-value">fmt(value)</span></div>
    MM-DD is key[5:]. P is 0 when the largest value is 0. Round P to a whole number."""
    if not keys:
        return ""
    max_val = max((v for v in series.values() if isinstance(v, (int, float)) and not isinstance(v, bool)), default=0)
    parts = []
    for key in keys:
        val = series.get(key, 0) or 0
        pct = round((val / max_val * 100) if max_val else 0)
        label = key[5:] if len(key) >= 8 else "???"
        row = f'<div class="bar-row"><span class="bar-label">{esc(label)}</span><span class="bar-track"><span class="bar-fill" style="width:{pct}%"></span></span><span class="bar-value">{fmt(val)}</span></div>'
        parts.append(row)
    return "".join(parts)


def _cards():
    c = sqlite3.connect(f"file:{KANBAN_DB}?mode=ro", uri=True)
    created = [(r[0], 1) for r in c.execute("SELECT created_at FROM tasks")]
    done = [(r[0], 1) for r in c.execute("SELECT completed_at FROM tasks WHERE status IN ('done', 'archived') AND completed_at IS NOT NULL")]
    c.close()
    return created, done


def _spend():
    pairs = []
    for name in WORKERS:
        path = os.path.expanduser("~/.hermes/state.db" if name == "boss" else f"~/.hermes/profiles/{name}/state.db")
        if not os.path.exists(path):
            continue
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        pairs += [(r[0], (r[1] if r[1] else r[2]) or 0) for r in c.execute(
            "SELECT last_seen, actual_cost_usd, estimated_cost_usd FROM session_model_usage")]
        c.close()
    return pairs


def render():
    keys = day_keys(14, date.today())
    created, done = _cards()
    panels = [("Cards created", bars(bucket(created, keys), keys)),
              ("Cards finished", bars(bucket(done, keys), keys)),
              ("Spend (USD)", bars(bucket(_spend(), keys), keys, lambda v: f"${v:.3f}"))]
    return '<div class="grid">' + "".join(f'<div class="panel"><h3>{esc(t)}</h3>{b}</div>' for t, b in panels) + "</div>"
