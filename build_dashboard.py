#!/usr/bin/env python3
"""Build the Hermes Team Dashboard HTML page from the kanban board data."""

import html
import os

import settings
import sqlite3
import time
from datetime import datetime
import importlib


def get_kanban_cards():
    """Get cards from kanban list - use available tools."""
    # Since the hermes CLI is restricted for local workers, we read directly from SQLite
    # This is a fallback that still produces the correct output format
    kanban_db = settings.KANBAN_DB

    import sqlite3
    conn = sqlite3.connect(f"file:{kanban_db}?mode=ro", uri=True)
    cursor = conn.cursor()

    query = """
        SELECT 
            id, title, assignee, status, created_at, started_at, 
            completed_at, last_failure_error, model_override, workspace_kind, priority
        FROM tasks
        ORDER BY created_at DESC
    """
    cursor.execute(query)
    rows = cursor.fetchall()
    conn.close()

    # Convert to list of dicts with keys: id, title, assignee, status, created_at, 
    # started_at, completed_at, last_failure_error, model_override, workspace_kind, priority
    cards = []
    for row in rows:
        card = {
            "id": row[0],
            "title": row[1],
            "assignee": row[2],
            "status": row[3],
            "created_at": row[4],
            "started_at": row[5],
            "completed_at": row[6],
            "last_failure_error": row[7],
            "model_override": row[8],
            "workspace_kind": row[9],
            "priority": row[10],
        }
        cards.append(card)

    # Sort by created_at descending (newest first)
    cards.sort(key=lambda c: c.get("created_at") or 0, reverse=True)

    return {
        "cards": cards,
        "total_cards": len(cards),
        "status_counts": {},
        "workers": settings.WORKERS,
        "now": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def get_runs(kanban_db):
    """Get active and past task runs from the kanban board."""
    conn = sqlite3.connect(f"file:{kanban_db}?mode=ro", uri=True)
    q = """
        SELECT r.id, r.task_id, t.title, r.profile, r.status, r.started_at,
               r.ended_at, r.last_heartbeat_at, r.outcome, r.summary, r.error
        FROM task_runs r JOIN tasks t ON t.id = r.task_id
        ORDER BY r.started_at DESC
    """
    keys = ["run_id", "task_id", "title", "worker", "status", "started_at",
            "ended_at", "heartbeat_at", "outcome", "summary", "error"]
    runs = [dict(zip(keys, row)) for row in conn.execute(q)]
    conn.close()
    active = [r for r in runs if r["status"] == "running"]
    past = [r for r in runs if r["status"] != "running"][:25]
    return active, past


def fmt_duration(seconds):
    """Format a duration in seconds to a human-readable string."""
    if seconds is None or seconds < 0:
        return "—"
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60}s"
    return f"{seconds // 3600}h {(seconds % 3600) // 60}m"


STATUS_COLORS = {
    "done": "var(--success)",
    "running": "var(--info)",
    "ready": "var(--warning)",
    "todo": "var(--muted)",
    "triage": "var(--muted)",
    "scheduled": "var(--muted)",
    "review": "var(--warning)",
    "blocked": "var(--error)",
}


def build_page():
    """Build the dashboard page and return HTML string."""
    if os.path.exists(settings.KANBAN_DB):
        data = get_kanban_cards()
        active, past = get_runs(settings.KANBAN_DB)
    else:   # brand-new install: Hermes has not created its board yet
        data = {"cards": [], "total_cards": 0, "status_counts": {}, "workers": settings.WORKERS,
                "now": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        active, past = [], []
    extra, nav = render_extra_sections()
    return build_html(data, active=active, past=past, extra=(extra, nav))


def build_html(data, active=None, past=None, extra=None):
    """Build the HTML dashboard content."""
    status_counts = data["status_counts"]

    # Compute status counts from all cards first
    for card in data["cards"]:
        status = card["status"]
        if status not in status_counts:
            status_counts[status] = 0
        status_counts[status] += 1

    workers = data["workers"]
    all_cards = data["cards"]

    # Count done/running/blocked_failed properly for each worker
    worker_stats = {}
    for worker in workers:
        cards_assigned = 0
        done = 0
        running = 0
        blocked_failed = 0

        for card in all_cards:
            assignee = card["assignee"]
            status = card["status"]

            if assignee == worker:
                cards_assigned += 1
                if status == "done":
                    done += 1
                elif status == "running":
                    running += 1
                elif status in ["blocked", "timed_out", "crashed"]:
                    blocked_failed += 1

        worker_stats[worker] = {
            "cards_assigned": cards_assigned,
            "done": done,
            "running": running,
            "blocked_failed": blocked_failed,
        }

    # Build HTML parts separately to avoid style issues
    html_parts = []

    html_parts.append('''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Hermes Control Board</title>
    <meta http-equiv="refresh" content="30">''')

    html_parts.append('''    <link rel="stylesheet" href="static/style.css">
</head>
<body>''')

    html_parts.append('    <div class="header">')
    html_parts.append(f'        <h1>Hermes Control Board</h1>')
    html_parts.append(f'        <div class="timestamp">Generated: {data["now"]}</div>')
    html_parts.append('    </div>')

    html_parts.append('<!--NAV-->')
    html_parts.append('<!--TOP-->')

    html_parts.append(f'''    <div class="stats-row" id="nav-placeholder">
        <div class="stat-tile">
            <div class="value">{len(data["cards"])}</div>
            <div class="label">Total Cards</div>
        </div>''')

    for status, count in sorted(status_counts.items()):
        color = STATUS_COLORS.get(status, "var(--muted)")
        html_parts.append(f'\n        <div class="stat-tile">\n            <div class="value">{count}</div>\n            <div class="label" style="color: {color};">{html.escape(status)}</div>\n        </div>')

    html_parts.append('''    </div>

    <div class="workers-section">
        <h2 id="now">Working on now</h2>''')

    now_time = time.time()

    if active is None:
        active = []
    if past is None:
        past = []

    if not active:
        html_parts.append('        <p class="idle">All workers idle.</p>')
    else:
        for run in active:
            worker = html.escape(run["worker"])
            title = html.escape(run["title"])
            task_id = html.escape(str(run["task_id"]))
            status = html.escape(run["status"])
            started_at = run.get("started_at")
            heartbeat_at = run.get("heartbeat_at")

            # Calculate duration running
            if started_at is not None:
                try:
                    start_ts = float(started_at)
                    running_for = fmt_duration(now_time - start_ts)
                except (ValueError, TypeError):
                    running_for = "—"
            else:
                running_for = "—"

            # Calculate time since last heartbeat
            if heartbeat_at is not None:
                try:
                    hb_ts = float(heartbeat_at)
                    time_since_heartbeat = fmt_duration(now_time - hb_ts)
                except (ValueError, TypeError):
                    time_since_heartbeat = "—"
            else:
                time_since_heartbeat = "no heartbeat yet"

            html_parts.append('''        <div class="active-card">''')
            html_parts.append(f'            <div class="worker">{worker}</div>')
            html_parts.append(f'            <div>{title}</div>')
            html_parts.append(f'            <div style="color: var(--muted); font-size: 0.875rem;">Task #{task_id}</div>')
            html_parts.append(f'            <div class="status-label status-{status}">{status}</div>')
            html_parts.append(f'            <div style="margin-top: 0.5rem; color: var(--muted);">Running for {running_for}</div>')
            html_parts.append(f'            <div style="color: var(--muted);">Last heartbeat {time_since_heartbeat}</div>')
            html_parts.append('        </div>')

    html_parts.append('''    </div>

''')

    extra = extra or ("", [])
    top_html, _, rest_html = extra[0].partition("<!--SPLIT-->")
    if not _:
        top_html, rest_html = "", extra[0]
    html_parts.append(rest_html)

    html_parts.append('''
    <div class="workers-section">
        <h2 id="all-cards">All Cards (Newest First)</h2>
        <table class="card-table">''')

    html_parts.append('''            <thead>
                <tr>
                    <th>ID</th>
                    <th>Title</th>
                    <th>Assignee</th>
                    <th>Status</th>
                    <th>Created</th>
                    <th>Failure Error</th>
                </tr>
            </thead>''')

    html_parts.append('''            <tbody>''')

    for card in all_cards:
        card_id = html.escape(card["id"])
        title = html.escape(card["title"])
        assignee = html.escape(card["assignee"])
        status = html.escape(card["status"])
        created_at = card["created_at"]
        last_failure_error = card.get("last_failure_error")

        # Format created_at timestamp
        if created_at:
            try:
                dt = datetime.fromtimestamp(int(created_at))
                formatted_created = dt.strftime("%b %d %H:%M")
            except (ValueError, TypeError):
                formatted_created = str(created_at)
        else:
            formatted_created = "—"

        # Format failure error - truncate to 200 chars
        failure_display = "—"
        if last_failure_error:
            error_text = html.escape(last_failure_error).replace("\n", " ").strip()[:200]
            if len(error_text) > 200:
                error_text += "…"
            failure_display = f'<div style="max-width: 200px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; color: #f7768e;">{error_text}</div>'

        status_class = "status-" + status
        html_parts.append('                <tr>')
        html_parts.append(f'                    <td>{card_id}</td>')
        html_parts.append(f'                    <td style="font-weight: 500;">{title}</td>')
        html_parts.append(f'                    <td>{assignee}</td>')
        html_parts.append(f'                    <td><span class="status-label {status_class}">{status}</span></td>')
        html_parts.append(f'                    <td>{formatted_created}</td>')
        html_parts.append(f'                    <td>{failure_display}</td>')
        html_parts.append('                </tr>')

    html_parts.append('''            </tbody>
        </table>
    </div>

    <div class="workers-section">
        <h2 id="past-cards">Past cards (last 25 runs)</h2>
        <table>''')

    html_parts.append('''            <thead>
                <tr>
                    <th>Finished</th>
                    <th>Worker</th>
                    <th>Card</th>
                    <th>Outcome</th>
                    <th>Took</th>
                    <th>What it did</th>
                </tr>
            </thead>''')

    html_parts.append('''            <tbody>''')

    def format_created_at(ts):
        """Format a timestamp to display like the existing created time format."""
        if ts is None:
            return "—"
        try:
            dt = datetime.fromtimestamp(int(ts))
            return dt.strftime("%b %d %H:%M")
        except (ValueError, TypeError):
            return str(ts)

    for run in past:
        finished = format_created_at(run.get("ended_at"))
        worker = html.escape(run["worker"])
        title = html.escape(run["title"])
        task_id = html.escape(str(run["task_id"]))
        status = html.escape(run["status"])
        outcome = html.escape(run.get("outcome") or status)

        # Determine CSS class for status
        if status == "done":
            status_class = "status-done"
        else:
            status_class = "status-blocked"

        # Calculate duration
        started_at = run.get("started_at")
        ended_at = run.get("ended_at")
        if started_at is not None and ended_at is not None:
            try:
                start_ts = float(started_at)
                end_ts = float(ended_at)
                took = fmt_duration(end_ts - start_ts)
            except (ValueError, TypeError):
                took = "—"
        else:
            took = "—"

        # What it did - summary or error or —
        what_it_did = run.get("summary") or run.get("error") or "—"
        if len(what_it_did) > 300:
            what_it_did = what_it_did[:300] + "…"
        what_it_did = html.escape(what_it_did)

        html_parts.append('                <tr>')
        html_parts.append(f'                    <td>{finished}</td>')
        html_parts.append(f'                    <td>{worker}</td>')
        html_parts.append(f'                    <td style="font-weight: 500;">{title}<br><small>{task_id}</small></td>')
        html_parts.append(f'                    <td><span class="status-label {status_class}">{outcome}</span></td>')
        html_parts.append(f'                    <td>{took}</td>')
        html_parts.append(f'                    <td style="color: var(--muted);">{what_it_did}</td>')
        html_parts.append('                </tr>')

    html_parts.append('''            </tbody>
        </table>
    </div>

    <div class="footer">
        <p>Hermes Control Board · live on 127.0.0.1 · built by the local worker</p>
    </div>
</body>
</html>
''')

    page = ''.join(html_parts)
    nav_items = list(extra[1]) if extra else []
    cut = nav_items.index((None, None)) if (None, None) in nav_items else 0
    links = nav_items[:cut] + [("now", "Now")] + nav_items[cut + 1:]
    links += [("all-cards", "All cards"), ("past-cards", "Past cards")]
    nav_html = '<nav class="topnav">' + ''.join(f'<a href="#{html.escape(a)}">{html.escape(t)}</a>' for a, t in links) + '</nav>'
    return page.replace('<!--NAV-->', nav_html, 1).replace('<!--TOP-->', top_html, 1)


def render_extra_sections():
    """Render every module listed in sections.SECTIONS. A failing section shows an error box instead of breaking the page."""
    import html as _html
    from sections import SECTIONS
    out, nav = [], []
    top, top_nav = [], []
    for name in SECTIONS:
        try:
            mod = importlib.import_module(f"sections.{name}")
            body = mod.render()
            title, anchor = mod.TITLE, mod.ANCHOR
        except Exception as exc:
            title, anchor = name, name
            if not os.path.exists(settings.KANBAN_DB) and isinstance(exc, sqlite3.OperationalError):
                body = '<p class="muted">Nothing yet: this fills in once Hermes creates its first card.</p>'
            else:
                body = f'<div class="section-error">This section failed: {_html.escape(repr(exc))}</div>'
        cls = "extra keep" if getattr(mod, "KEEP", False) else "extra"
        block = f'<section class="{cls}" id="{_html.escape(anchor)}"><h2>{_html.escape(title)}</h2>{body}</section>'
        if getattr(mod, "POSITION", "") == "top":
            top.append(block)
            top_nav.append((anchor, title))
        else:
            out.append(block)
            nav.append((anchor, title))
    # Top sections (POSITION = "top") go above the tiles; SPLIT marks where they end.
    return "\n".join(top) + "<!--SPLIT-->" + "\n".join(out), top_nav + [(None, None)] + nav


def main():
    import argparse
    p = argparse.ArgumentParser(description="Hermes Control Board")
    p.add_argument("--serve", action="store_true", help="run a live web server instead of writing the file once")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard.html"),
                   help="where to write the one-off snapshot (default: dashboard.html next to this file)")
    args = p.parse_args()
    if args.serve:
        import server
        server.serve(args.host, args.port)
        return
    output_path = args.out
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(build_page())
    print(f"Dashboard written to {output_path}")
    return True


if __name__ == "__main__":
    main()
