"""Live web server for the Hermes control board.

Security model (do not weaken):
- Listens on 127.0.0.1 only by default.
- Every request must carry a Host header of 127.0.0.1:<port> or localhost:<port>
  (blocks DNS-rebinding attacks from web pages).
- Every POST must be JSON, carry the per-start CSRF token in X-CSRF-Token, and,
  if the browser sends an Origin header, that Origin must be this server.
- Actions go through actions.py, which only allows a fixed list of hermes commands.
"""
import html
import importlib
import json
import os
import secrets
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import build_dashboard
import settings
from sections import util

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")
CSRF_TOKEN = secrets.token_urlsafe(32)
MAX_BODY = 64 * 1024
# Page scripts, in load order (app.js first: the others use window.board). Missing files are skipped.
SCRIPTS = ["app.js", "actions.js", "cardlinks.js", "ask.js", "filter.js", "templates.js", "boss.js", "chat.js", "views.js", "models.js"]
TYPES = {".js": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".png": "image/png"}


def live_page():
    """Build the page and add what only the live server has: CSRF token and the live script."""
    page = build_dashboard.build_page()
    page = page.replace('<meta http-equiv="refresh" content="30">', "")
    scripts = "".join(f'<script src="/static/{name}" defer></script>' for name in SCRIPTS
                      if os.path.isfile(os.path.join(STATIC, name)))
    head_extra = (f'<meta name="csrf" content="{CSRF_TOKEN}">'
                  '<link rel="icon" href="/static/favicon.svg">'
                  '<script src="/static/theme.js"></script>' + scripts)   # theme first, not deferred: no dark flash
    return page.replace("</head>", head_extra + "</head>", 1)


class Handler(BaseHTTPRequestHandler):
    server_version = "HermesControlBoard/1.0"

    # ---------- helpers ----------
    def _allowed_hosts(self):
        port = self.server.server_address[1]
        return {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj), "application/json; charset=utf-8")

    def _host_ok(self):
        return self.headers.get("Host", "") in self._allowed_hosts()

    def log_message(self, fmt, *args):
        pass

    # ---------- GET ----------
    def do_GET(self):
        if not self._host_ok():
            return self._send(403, "Forbidden host", "text/plain")
        path = self.path.split("?", 1)[0]
        try:
            if path in ("/", "/index.html", "/dashboard.html"):
                return self._send(200, live_page())
            if path == "/health":
                return self._send(200, "ok", "text/plain")
            if path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if path.startswith("/card/"):
                return self._card(path[len("/card/"):])
            if path == "/api/state":
                return self._json(200, self._state())
            if path == "/api/cards":          # read-only status of the cards the Boss chat is watching
                query = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                try:
                    cardstatus = importlib.import_module("cardstatus")
                except ImportError:
                    return self._json(501, {"ok": False, "error": "cardstatus.py is not built yet"})
                return self._json(200, cardstatus.run((query.get("ids") or [""])[0]))
        except Exception as exc:
            return self._send(500, "<h1>Error</h1><pre>" + html.escape(repr(exc)) + "</pre>")
        return self._send(404, "Not found", "text/plain")

    def _static(self, name):
        if "/" in name or "\\" in name or name.startswith("."):
            return self._send(404, "Not found", "text/plain")
        full = os.path.join(STATIC, name)
        ext = os.path.splitext(name)[1]
        if ext not in TYPES or not os.path.isfile(full):
            return self._send(404, "Not found", "text/plain")
        with open(full, "rb") as f:
            return self._send(200, f.read(), TYPES[ext])

    def _card(self, task_id):
        try:
            cardview = importlib.import_module("cardview")
        except ImportError:
            return self._send(404, "Card pages are not built yet.", "text/plain")
        if not task_id.replace("_", "").isalnum() or len(task_id) > 40:
            return self._send(404, "Not found", "text/plain")
        page = cardview.render_page(task_id, CSRF_TOKEN)
        if page is None:
            return self._send(404, "No such card", "text/plain")
        return self._send(200, page)

    def _state(self):
        return {"paused": os.path.exists(settings.ESTOP)}

    # ---------- POST ----------
    def do_POST(self):
        if not self._host_ok():
            return self._json(403, {"ok": False, "error": "forbidden host"})
        origin = self.headers.get("Origin")
        if origin and origin.split("://", 1)[-1] not in self._allowed_hosts():
            return self._json(403, {"ok": False, "error": "forbidden origin"})
        if not secrets.compare_digest(self.headers.get("X-CSRF-Token", ""), CSRF_TOKEN):
            return self._json(403, {"ok": False, "error": "bad or missing CSRF token"})
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self._json(415, {"ok": False, "error": "JSON only"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY:
            return self._json(413, {"ok": False, "error": "empty or too large"})
        try:
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("expected an object")
        except ValueError as exc:
            return self._json(400, {"ok": False, "error": f"bad JSON: {exc}"})

        path = self.path.split("?", 1)[0]
        if path == "/api/action":
            return self._module_call("actions", "run", data)
        if path == "/api/ask":
            return self._module_call("ask", "run", data)
        if path == "/api/boss":
            return self._module_call("boss", "run", data)
        if path == "/api/chat":
            return self._chat(data)
        return self._json(404, {"ok": False, "error": "unknown endpoint"})

    def _chat(self, data):
        """Plain chat: stream the reply as JSON lines. HTTP/1.0, so closing the connection marks the end."""
        import chat
        try:
            events = chat.start(data)
        except Exception as exc:
            return self._json(500, {"ok": False, "error": repr(exc)})
        if isinstance(events, dict):
            return self._json(400, events)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            for event in events:
                self.wfile.write(json.dumps(event).encode() + b"\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass                    # Stop was pressed or the page was closed
        finally:
            events.close()          # closes the Ollama connection too, so the model stops writing

    def _module_call(self, module, func, data):
        try:
            mod = importlib.import_module(module)
        except ImportError:
            return self._json(501, {"ok": False, "error": f"{module}.py is not built yet"})
        try:
            result = getattr(mod, func)(data)
        except Exception as exc:
            return self._json(500, {"ok": False, "error": repr(exc)})
        return self._json(200 if result.get("ok") else 400, result)


LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def serve(host="127.0.0.1", port=8787):
    if host not in LOOPBACK:
        # The board can pause Hermes and create cards, and it has no login. Never expose it on the network.
        raise SystemExit(f"Refusing to listen on {host}: the control board has no login, so it only listens on 127.0.0.1.\n"
                         f"From another computer, use an SSH tunnel:  ssh -L {port}:127.0.0.1:{port} you@this-server\n"
                         f"then open http://127.0.0.1:{port}/ on that computer.")
    util.CONTEXT = {"live": True, "csrf": CSRF_TOKEN, "port": port}
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Control board live at http://{host}:{port}/  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
