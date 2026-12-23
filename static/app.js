// Hermes control board: live refresh + actions. Plain JS, no libraries.
(() => {
  let token = document.querySelector('meta[name="csrf"]')?.content || "";   // changes when the board restarts
  const LIVE = ".side-nav, .stats-row, .workers-section, section.extra";
  const EVERY_MS = 10000;

  // POST JSON to the server with the CSRF token. Returns the parsed reply.
  async function freshToken() {
    const r = await fetch("/", { cache: "no-store" });
    const doc = new DOMParser().parseFromString(await r.text(), "text/html");
    token = doc.querySelector('meta[name="csrf"]')?.content || token;
  }

  const send = (url, data, signal) => fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
    body: JSON.stringify(data),
    signal,
  });

  // Like post, but returns the raw response so the caller can read it as it arrives.
  async function stream(url, data, signal) {
    const r = await send(url, data, signal);
    if (r.status !== 403) return r;
    await freshToken();              // most likely the board restarted since this page loaded
    return send(url, data, signal);
  }

  async function post(url, data, retried) {
    const r = await send(url, data);
    let body;
    try { body = await r.json(); } catch { body = { ok: false, error: "HTTP " + r.status }; }
    if (r.status === 403 && /CSRF/.test(body.error || "") && !retried) {   // the board restarted since this page loaded
      await freshToken();
      return post(url, data, true);
    }
    return body;
  }

  // Small message in the corner. kind: "ok" or "error".
  function toast(text, kind) {
    let box = document.getElementById("toast");
    if (!box) {
      box = document.createElement("div");
      box.id = "toast";
      document.body.appendChild(box);
    }
    box.textContent = text;
    box.className = "toast " + (kind || "ok");
    clearTimeout(box._t);
    box._t = setTimeout(() => { box.className = "toast hidden"; }, 5000);
  }

  async function refresh() {
    try {
      const r = await fetch("/", { cache: "no-store" });
      if (!r.ok) return;
      const doc = new DOMParser().parseFromString(await r.text(), "text/html");
      const now = document.querySelectorAll(LIVE), fresh = doc.querySelectorAll(LIVE);
      if (now.length !== fresh.length) { location.reload(); return; }
      for (let i = 0; i < now.length; i++) {
        if (now[i].classList.contains("keep") || now[i].contains(document.activeElement)) continue;
        now[i].innerHTML = fresh[i].innerHTML;
      }
      token = doc.querySelector('meta[name="csrf"]')?.content || token;
      const ts = doc.querySelector(".timestamp");
      if (ts) document.querySelector(".timestamp").textContent = ts.textContent;
      document.dispatchEvent(new Event("board:refreshed"));
    } catch (e) { /* ignore; next tick retries */ }
  }

  window.board = { post, stream, toast, refresh };
  setInterval(refresh, EVERY_MS);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
})();
