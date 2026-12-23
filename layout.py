"""App layout for the control board (Boss wrote this): a sidebar of views on the left, one view at a time on the right.

Every section on the page belongs to one view (data-view="..."). static/views.js shows one view at a time and
keeps the URL hash in step; without JavaScript (the one-off snapshot) every view shows, one under another, and the
sidebar links still jump to them.
"""
import html

# (view id, sidebar label, icon, section anchors in the order they show). The first anchor is the view's own link.
VIEWS = [
    ("chat", "Boss", "chat", ["boss"]),
    ("talk", "Chat", "talk", ["chat"]),
    ("overview", "Overview", "grid", ["alerts", "now", "live"]),
    ("command", "Command", "terminal", ["command", "ask"]),
    ("cards", "Cards", "cards", ["all-cards", "past-cards"]),
    ("team", "Team", "users", ["roster"]),
    ("models", "Models", "cpu", ["models"]),
    ("system", "System", "pulse", ["system"]),
    ("spend", "Spend", "coins", ["costs", "trends"]),
    ("activity", "Activity", "list", ["activity", "logs"]),
    ("output", "Output", "folder", ["files"]),
]
GROUPS = [("", ["chat", "talk", "overview", "command", "cards"]), ("Team", ["team", "models", "system"]),
          ("Records", ["spend", "activity", "output"])]

VIEW_OF = {anchor: vid for vid, _, _, anchors in VIEWS for anchor in anchors}

# Small line icons (24x24, stroke = currentColor), drawn for this board.
_PATHS = {
    "chat": '<path d="M4 5h16v11H9l-5 4z"/>',
    "talk": '<path d="M3 4h13v9H8l-5 4z"/><path d="M19 9h2v11l-4-3h-6"/>',
    "stop": '<rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor"/>',
    "grid": '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/>'
            '<rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
    "terminal": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9l3 3-3 3M12 15h5"/>',
    "cards": '<rect x="3" y="6" width="14" height="14" rx="2"/><path d="M7 3h12a2 2 0 0 1 2 2v12"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6.5 6.5 0 0 1 3.5 6"/>',
    "cpu": '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5"/>'
           '<path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    "pulse": '<path d="M3 12h4l2.5-6 5 12 2.5-6h4"/>',
    "coins": '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/>',
    "list": '<path d="M9 6h12M9 12h12M9 18h12"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "theme": '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 0 0 16z" fill="currentColor" stroke="none"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "send": '<path d="M12 19V5M6 11l6-6 6 6"/>',
}
MARK = ('<svg class="mark" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 18 12 4l8 14-8-4z" fill="currentColor"/>'
        '<path d="M12 14v6" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>')


def icon(name, cls="ico"):
    return (f'<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{_PATHS[name]}</svg>')


def view_attr(anchor):
    """data-view attribute for a section with this anchor ("" if it is not in any view: it then always shows)."""
    vid = VIEW_OF.get(anchor)
    return f' data-view="{vid}"' if vid else ""


def sidebar(badges=None, mode="", stamp=""):
    """badges: {view id: (count, kind)} shown next to a link; kind is "warn" or "info"."""
    badges = badges or {}
    by_id = {vid: (label, ico, anchors) for vid, label, ico, anchors in VIEWS}
    out = ['<aside class="sidebar" id="sidebar">',
           f'<a class="brand" href="#boss">{MARK}<span>Hermes</span></a>',
           '<nav class="side-nav" aria-label="Views">']
    for heading, ids in GROUPS:
        if heading:
            out.append(f'<div class="side-group">{html.escape(heading)}</div>')
        for vid in ids:
            label, ico, anchors = by_id[vid]
            count, kind = badges.get(vid, (0, ""))
            badge = f'<span class="badge badge-{html.escape(kind)}">{int(count)}</span>' if count else ""
            out.append(f'<a class="side-link" href="#{html.escape(anchors[0])}" data-view="{vid}">'
                       f'{icon(ico)}<span>{html.escape(label)}</span>{badge}</a>')
    out.append('</nav>')
    out.append('<div class="side-foot">'
               f'<span class="pill-mode">{html.escape(mode)}</span>'
               f'<span class="timestamp">{html.escape(stamp)}</span>'
               f'<button class="icon-btn" type="button" id="theme-toggle" title="Light or dark">{icon("theme")}'
               '<span class="sr-only">Switch light or dark</span></button>'
               '</div></aside>')
    return "".join(out)


def topbar():
    return ('<header class="topbar"><button class="icon-btn menu-btn" type="button" id="menu-toggle" '
            f'aria-controls="sidebar" aria-expanded="false">{icon("menu")}<span class="sr-only">Menu</span></button>'
            '<h1 class="view-title" id="view-title">Hermes</h1>'
            '<span class="live-dot" title="Refreshes every 10 seconds"></span></header>')
