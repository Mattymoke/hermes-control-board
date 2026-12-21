// Hermes control board: live refresh + actions. Plain JS, no libraries.
(() => {
  const TOKEN = document.querySelector('meta[name="csrf"]')?.content || "";
  const LIVE = ".stats-row, .workers-section, section.extra";
  const EVERY_MS = 15000;

  // POST JSON to the server with the CSRF token. Returns the parsed reply.
  async function post(url, data) {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": TOKEN },
      body: JSON.stringify(data),
    });
    let body;
    try { body = await r.json(); } catch { body = { ok: false, error: "HTTP " + r.status }; }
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

  // Fetch the page again and swap in fresh copies of the live blocks.
  async function refresh() {
    // TODO (local): implement.
    //  1. const r = await fetch("/", {cache: "no-store"}); if (!r.ok) return;
    //  2. const doc = new DOMParser().parseFromString(await r.text(), "text/html");
    //  3. const now = document.querySelectorAll(LIVE), fresh = doc.querySelectorAll(LIVE);
    //     if (now.length !== fresh.length) { location.reload(); return; }
    //  4. For each index i: skip now[i] if now[i].classList.contains("keep")
    //     or now[i].contains(document.activeElement); otherwise set now[i].innerHTML = fresh[i].innerHTML.
    //  5. Update the "Generated: ..." timestamp: copy textContent of ".timestamp" from doc to the page.
    //  Wrap everything in try/catch and ignore errors (the next tick tries again).
  }

  window.board = { post, toast, refresh };
  setInterval(refresh, EVERY_MS);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
})();
