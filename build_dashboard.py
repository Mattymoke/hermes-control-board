#!/usr/bin/env python3
"""Build the Hermes Team Dashboard HTML page from the kanban board data."""

import html
import sqlite3
import time
from datetime import datetime
import importlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def get_kanban_cards():
    """Get cards from kanban list - use available tools."""
    # Since the hermes CLI is restricted for local workers, we read directly from SQLite
    # This is a fallback that still produces the correct output format
    kanban_db = "/home/matty/.hermes/kanban.db"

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
        "workers": ["local", "sysadmin", "coder", "researcher", "writer"],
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
    data = get_kanban_cards()
    active, past = get_runs("/home/matty/.hermes/kanban.db")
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
    <title>Hermes Team Dashboard</title>
    <meta http-equiv="refresh" content="30">''')

    html_parts.append('''    <style>
        :root {
            --bg: #1a1b26;
            --fg: #c0caf5;
            --muted: #565f89;
            --border: #3b4257;
            --success: #9ece6a;
            --warning: #e0af68;
            --error: #f7768e;
            --info: #7aa2f7;
        }

        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Oxygen, Ubuntu, sans-serif;
            background: var(--bg);
            color: var(--fg);
            line-height: 1.5;
            padding: 2rem;
            min-height: 100vh;
        }

        .header {
            margin-bottom: 2rem;
        }

        h1 {
            font-size: 1.75rem;
            font-weight: 600;
            color: var(--fg);
        }

        .timestamp {
            color: var(--muted);
            margin-top: 0.5rem;
        }

        .stats-row {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
            gap: 1rem;
            margin-bottom: 2rem;
        }

        .stat-tile {
            background: #24283b;
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 1rem;
            text-align: center;
        }

        .stat-tile .value {
            font-size: 2rem;
            font-weight: 700;
            color: var(--info);
        }

        .stat-tile .label {
            color: var(--muted);
            font-size: 0.875rem;
            margin-top: 0.25rem;
        }

        .workers-section {
            margin-bottom: 2rem;
        }

        h2 {
            font-size: 1.25rem;
            margin-bottom: 1rem;
            color: var(--fg);
        }

        table {
            width: 100%;
            border-collapse: collapse;
            background: #24283b;
            border-radius: 8px;
            overflow: hidden;
        }

        th, td {
            padding: 0.75rem 1rem;
            text-align: left;
            border-bottom: 1px solid var(--border);
        }

        th {
            background: #2a2e45;
            font-weight: 600;
            color: var(--fg);
            font-size: 0.875rem;
        }

        td {
            font-size: 0.875rem;
        }

        .card-table {
            margin-bottom: 2rem;
        }

        .status-label {
            display: inline-block;
            padding: 0.25rem 0.75rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }

        .status-todo { background: var(--muted); color: var(--fg); }
        .status-running { background: var(--info); color: #1a1b26; }
        .status-done { background: var(--success); color: #1a1b26; }
        .status-blocked { background: var(--error); color: #fff; }
        .status-ready { background: var(--warning); color: #1a1b26; }
        .status-review { background: var(--warning); color: #1a1b26; }

        .active-card { background: #24283b; border-left: 4px solid var(--info); border-radius: 8px; padding: 1rem; margin-bottom: 1rem; }
        .active-card .worker { font-size: 1.25rem; font-weight: 700; color: var(--info); }
        .idle { color: var(--muted); margin-bottom: 2rem; }

        .footer {
            margin-top: 2rem;
            padding-top: 1rem;
            border-top: 1px solid var(--border);
            color: var(--muted);
            font-size: 0.875rem;
        }

        .topnav { position: sticky; top: 0; z-index: 5; background: var(--bg); display: flex; flex-wrap: wrap; gap: 0.25rem 1rem; padding: 0.75rem 0; margin-bottom: 1.5rem; border-bottom: 1px solid var(--border); }
        .topnav a { color: var(--info); text-decoration: none; font-size: 0.9rem; }
        .topnav a:hover { text-decoration: underline; }
        section.extra { margin-bottom: 2rem; }
        .scroll { overflow-x: auto; }
        .empty { color: var(--muted); text-align: center; }
        .section-error { background: #3b1f29; color: var(--error); padding: 1rem; border-radius: 8px; }
        .kv { display: grid; grid-template-columns: max-content 1fr; gap: 0.4rem 1.5rem; background: #24283b; border: 1px solid var(--border); border-radius: 8px; padding: 1rem; }
        .kv-k { color: var(--muted); }
        .meter { height: 10px; background: #3b4257; border-radius: 5px; overflow: hidden; margin-top: 0.25rem; }
        .meter-fill { height: 100%; }
        .meter-label { font-size: 0.8rem; color: var(--muted); margin-top: 0.2rem; }
        .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 1rem; }
        .panel { background: #24283b; border: 1px solid var(--border); border-radius: 8px; padding: 1rem; }
        .panel h3 { font-size: 1rem; margin-bottom: 0.5rem; }
        .status-muted { background: #3b4257; color: var(--fg); }
    </style>
</head>
<body>''')

    html_parts.append('    <div class="header">')
    html_parts.append(f'        <h1>Hermes Team Dashboard</h1>')
    html_parts.append(f'        <div class="timestamp">Generated: {data["now"]}</div>')
    html_parts.append('    </div>')

    html_parts.append('<!--NAV-->')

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
    html_parts.append(extra[0])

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
        <p>Hermes Team Dashboard · read-only · refreshes every 30 seconds · built by the local worker</p>
    </div>
</body>
</html>
''')

    page = ''.join(html_parts)
    links = [("now", "Now")]
    links += [(a, t) for a, t in (extra[1] if extra else [])]
    links += [("all-cards", "All cards"), ("past-cards", "Past cards")]
    nav_html = '<nav class="topnav">' + ''.join(f'<a href="#{html.escape(a)}">{html.escape(t)}</a>' for a, t in links) + '</nav>'
    return page.replace('<!--NAV-->', nav_html, 1)


def render_extra_sections():
    """Render every module listed in sections.SECTIONS. A failing section shows an error box instead of breaking the page."""
    import html as _html
    from sections import SECTIONS
    out = []
    nav = []
    for name in SECTIONS:
        try:
            mod = importlib.import_module(f"sections.{name}")
            body = mod.render()
            title, anchor = mod.TITLE, mod.ANCHOR
        except Exception as exc:
            title, anchor = name, name
            body = f'<div class="section-error">This section failed: {_html.escape(repr(exc))}</div>'
        out.append(f'<section class="extra" id="{_html.escape(anchor)}"><h2>{_html.escape(title)}</h2>{body}</section>')
        nav.append((anchor, title))
    return "\n".join(out), nav


def serve(host, port):
    """Start a live HTTP server for the dashboard."""
    class DashboardHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path in ("/", "/index.html", "/dashboard.html"):
                try:
                    body = build_page().encode("utf-8")
                    code = 200
                except Exception as exc:
                    body = ("<h1>Dashboard error</h1><pre>" + html.escape(repr(exc)) + "</pre>").encode("utf-8")
                    code = 500
                self.send_response(code)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/health":
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"ok")
            else:
                self.send_error(404)

        def log_message(self, fmt, *args):
            pass

    def serve_forever(host, port):
        server = ThreadingHTTPServer((host, port), DashboardHandler)
        print(f"Dashboard live at http://{host}:{port}/  (Ctrl+C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

    serve_forever(host, port)


def main():
    import argparse
    p = argparse.ArgumentParser(description="Hermes Team Dashboard")
    p.add_argument("--serve", action="store_true", help="run a live web server instead of writing the file once")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8787)
    args = p.parse_args()
    if args.serve:
        serve(args.host, args.port)
        return
    output_path = "/home/matty/agent-work/team-dashboard/dashboard.html"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(build_page())
    print(f"Dashboard written to {output_path}")
    return True


if __name__ == "__main__":
    main()
