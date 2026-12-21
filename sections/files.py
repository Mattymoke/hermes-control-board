import os

from sections.util import esc, fmt_time, fmt_bytes, table

TITLE = "Worker output"
ANCHOR = "files"
ROOT = os.path.expanduser("~/agent-work")


def _files():
    """Return a list of dicts: rel, full, folder, size, mtime. At most 2000 files."""
    found = []
    for dirpath, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d != "__pycache__" and not d.startswith(".")]
        for name in names:
            if name.startswith("."):
                continue
            full = os.path.join(dirpath, name)
            try:
                st = os.stat(full)
                rel = os.path.relpath(full, ROOT)
                folder = rel.split(os.sep)[0] if os.sep in rel else "(top)"
                found.append({
                    "rel": rel,
                    "full": full,
                    "folder": folder,
                    "size": st.st_size,
                    "mtime": st.st_mtime
                })
            except OSError:
                continue
            if len(found) >= 2000:
                break
    return found


def render():
    if not os.path.isdir(ROOT):
        return "<p>No output folder yet.</p>"
    files = _files()
    folders = {}
    for f in files:
        s = folders.setdefault(f["folder"], {"n": 0, "size": 0, "mtime": 0})
        s["n"] += 1
        s["size"] += f["size"]
        s["mtime"] = max(s["mtime"], f["mtime"])
    # Build folder stats table: Folder name, file count, total size, latest mtime
    frows = []
    for name, s in sorted(folders.items(), key=lambda kv: kv[1]["mtime"], reverse=True):
        cell1 = f"<b>{esc(name)}</b>"
        cell2 = esc(s["n"])
        cell3 = esc(fmt_bytes(s["size"]))
        cell4 = esc(fmt_time(s["mtime"]))
        frows.append([cell1, cell2, cell3, cell4])
    newest = sorted(files, key=lambda f: f["mtime"], reverse=True)[:40]
    nrows = []
    for f in newest:
        cell1 = f'<a href="file://{esc(f["full"])}" style="color: var(--info)">{esc(f["rel"])}</a>'
        cell2 = esc(f["folder"])
        cell3 = esc(fmt_bytes(f["size"]))
        cell4 = esc(fmt_time(f["mtime"]))
        nrows.append([cell1, cell2, cell3, cell4])
    return (table(["Folder", "Files", "Size", "Last change"], frows)
            + "<h3>Newest files</h3>" + table(["File", "Folder", "Size", "Modified"], nrows))
