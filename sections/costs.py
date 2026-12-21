import os
import sqlite3
from datetime import datetime

from sections.util import esc, fmt_time, bar, table

TITLE = "Spend and tokens"
ANCHOR = "costs"
BUDGET_USD = 25.0
WORKERS = ["boss", "local", "sysadmin", "coder", "researcher", "writer"]


def _db_path(name):
    if name == "boss":
        return os.path.expanduser("~/.hermes/state.db")
    return os.path.expanduser(f"~/.hermes/profiles/{name}/state.db")


def _usage():
    """Return a list of dicts, one per (worker, model) used this month."""
    month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
    rows = []
    for name in WORKERS:
        path = _db_path(name)
        if not os.path.exists(path):
            continue
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        found = conn.execute(
            "SELECT model, billing_provider, SUM(api_call_count), SUM(input_tokens), SUM(output_tokens), "
            "SUM(cache_read_tokens), SUM(COALESCE(actual_cost_usd, 0)), SUM(COALESCE(estimated_cost_usd, 0)), MAX(last_seen) "
            "FROM session_model_usage WHERE last_seen >= ? GROUP BY model, billing_provider", (month_start,)).fetchall()
        conn.close()
        # for each tuple (model, provider, calls, tin, tout, tcache, actual, estimated, last) in found:
        #   turn every None number into 0
        #   cost = actual if actual > 0 else estimated
        #   rows.append({"worker": name, "model": model, "provider": provider, "calls": calls,
        #                "in": tin, "out": tout, "cache": tcache, "cost": cost, "last": last})
        for model, provider, calls, tin, tout, tcache, actual, estimated, last in found:
            calls = 0 if calls is None else calls
            tin = 0 if tin is None else tin
            tout = 0 if tout is None else tout
            tcache = 0 if tcache is None else tcache
            actual = 0.0 if actual is None else actual
            estimated = 0.0 if estimated is None else estimated
            cost = actual if actual > 0 else estimated
            rows.append({"worker": name, "model": model, "provider": provider, "calls": calls,
                         "in": tin, "out": tout, "cache": tcache, "cost": cost, "last": last})
    rows.sort(key=lambda r: r["cost"], reverse=True)
    return rows


def render():
    rows = _usage()
    total = sum(r["cost"] for r in rows)
    tin = sum(r["in"] for r in rows)
    tout = sum(r["out"] for r in rows)
    pct = 100 * total / BUDGET_USD
    top = rows[0] if rows else None
    panels = (
        '<div class="grid">'
        f'<div class="panel"><h3>This month</h3><p style="font-size:2rem;font-weight:700">${total:.4f}</p>'
        + bar(pct, f"{pct:.1f}% of ${BUDGET_USD:.0f} budget") + '</div>'
        f'<div class="panel"><h3>Tokens this month</h3><p>{tin:,} in · {tout:,} out</p></div>'
        f'<div class="panel"><h3>Most expensive</h3><p>'
        + (f'{esc(top["worker"])} on {esc(top["model"])}: ${top["cost"]:.4f}' if top else "Nothing spent yet.") + '</p></div>'
        '</div>')
    cells = [[f'<b>{esc(r["worker"])}</b>', esc(r["model"]), esc(r["provider"]), esc(f'{r["calls"]:,}'),
              esc(f'{r["in"]:,}'), esc(f'{r["out"]:,}'), esc(f'{r["cache"]:,}'), esc(f'${r["cost"]:.4f}'), esc(fmt_time(r["last"]))]
             for r in rows]
    note = ('<p style="color: var(--muted)">Local runs on the RTX 5070 and costs nothing; any cost on a local row comes from '
            'paid helper models (titles, summaries). Claude Code is billed separately and not shown.</p>')
    return panels + "<h3>By worker and model</h3>" + table(
        ["Worker", "Model", "Provider", "Calls", "Input tokens", "Output tokens", "Cache read", "Cost (USD)", "Last used"], cells) + note
