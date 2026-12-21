"""Server tests. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_server.py
Starts the server on a spare port in a background thread and checks its routes and security."""
import http.client
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402
from sections import util  # noqa: E402

PORT = 8798
FAILS = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def req(method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)
    h = {"Host": f"127.0.0.1:{PORT}"}
    h.update(headers or {})
    c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    data = r.read().decode("utf-8", "replace")
    c.close()
    return r.status, data


def main():
    util.CONTEXT = {"live": True, "csrf": server.CSRF_TOKEN, "port": PORT}
    srv = server.ThreadingHTTPServer(("127.0.0.1", PORT), server.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    time.sleep(0.3)
    tok = server.CSRF_TOKEN
    js = {"Content-Type": "application/json", "X-CSRF-Token": tok}

    s, body = req("GET", "/")
    check("GET / is 200", s == 200)
    check("page has the CSRF meta tag", f'<meta name="csrf" content="{tok}">' in body)
    check("page loads app.js", '/static/app.js' in body)
    check("page has no meta refresh", 'http-equiv="refresh"' not in body)
    check("GET /health is ok", req("GET", "/health") == (200, "ok"))
    s, body = req("GET", "/api/state")
    check("GET /api/state has paused", s == 200 and "paused" in json.loads(body))
    check("GET /static/app.js is 200", req("GET", "/static/app.js")[0] == 200)
    check("GET /static/favicon.svg is 200", req("GET", "/static/favicon.svg")[0] == 200)
    check("static path traversal is 404", req("GET", "/static/../server.py")[0] == 404)
    check("unknown path is 404", req("GET", "/nope")[0] == 404)
    check("bad Host header is 403", req("GET", "/", headers={"Host": "evil.example:80"})[0] == 403)
    payload = json.dumps({"action": "noop"})
    check("POST without token is 403", req("POST", "/api/action", payload, {"Content-Type": "application/json"})[0] == 403)
    check("POST with wrong token is 403", req("POST", "/api/action", payload, {**js, "X-CSRF-Token": "x"})[0] == 403)
    check("POST from another origin is 403",
          req("POST", "/api/action", payload, {**js, "Origin": "http://evil.example"})[0] == 403)
    check("POST non-JSON is 415", req("POST", "/api/action", payload, {"X-CSRF-Token": tok, "Content-Type": "text/plain"})[0] == 415)
    s, body = req("POST", "/api/action", payload, js)
    check("POST with token reaches the action layer (not 403)", s != 403)
    check("POST to unknown endpoint is 404", req("POST", "/api/nope", payload, js)[0] == 404)
    srv.shutdown()
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
