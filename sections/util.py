"""Shared helpers for dashboard sections. Every value from outside goes through esc()."""
import html
import subprocess
from datetime import datetime


def esc(value):
    if value is None:
        return "—"
    return html.escape(str(value))


def fmt_time(ts):
    if ts is None:
        return "—"
    try:
        return datetime.fromtimestamp(float(ts)).strftime("%b %d %H:%M")
    except (ValueError, TypeError, OSError):
        return esc(ts)


def fmt_duration(seconds):
    if seconds is None or seconds < 0:
        return "—"
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60}s"
    if seconds < 86400:
        return f"{seconds // 3600}h {(seconds % 3600) // 60}m"
    return f"{seconds // 86400}d {(seconds % 86400) // 3600}h"


def fmt_bytes(n):
    if n is None:
        return "—"
    n = float(n)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def run_cmd(args, timeout=5):
    """Run a command, return its stdout as text, or None if it fails."""
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        if out.returncode != 0:
            return None
        return out.stdout
    except (OSError, subprocess.SubprocessError):
        return None


def badge(text, kind="muted"):
    """kind is one of: done, running, ready, blocked, muted."""
    return f'<span class="status-label status-{kind}">{esc(text)}</span>'


def bar(percent, label=""):
    """A horizontal meter. percent is 0-100."""
    try:
        p = max(0.0, min(100.0, float(percent)))
    except (ValueError, TypeError):
        p = 0.0
    color = "var(--success)" if p < 70 else ("var(--warning)" if p < 90 else "var(--error)")
    return (f'<div class="meter"><div class="meter-fill" style="width:{p:.0f}%;background:{color}"></div></div>'
            f'<div class="meter-label">{esc(label)}</div>')


def table(headers, rows):
    """headers: list of plain strings. rows: list of lists of cells that are ALREADY safe HTML."""
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    if not rows:
        body = f'<tr><td colspan="{len(headers)}" class="empty">Nothing here yet.</td></tr>'
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def kv(pairs):
    """pairs: list of (label, safe_html_value). Shows a two-column grid of facts."""
    items = "".join(f'<div class="kv-k">{esc(k)}</div><div class="kv-v">{v}</div>' for k, v in pairs)
    return f'<div class="kv">{items}</div>'
