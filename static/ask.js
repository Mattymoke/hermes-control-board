// Ask local: send the question to /api/ask and show the answer as plain text.
(() => {
  const { post, toast } = window.board;
  document.addEventListener("submit", async (ev) => {
    const form = ev.target.closest("#ask-form");
    if (!form) return;
    ev.preventDefault();
    const out = document.getElementById("ask-answer");
    const btn = form.querySelector("button[type=submit]");
    const data = Object.fromEntries(new FormData(form).entries());
    btn.disabled = true;
    out.classList.remove("hidden");
    out.textContent = "Thinking… (the local model may be busy with a card first)";
    const t0 = Date.now();
    const tick = setInterval(() => { out.textContent = `Thinking… ${Math.round((Date.now() - t0) / 1000)}s`; }, 1000);
    try {
      const r = await post("/api/ask", data);
      clearInterval(tick);
      if (r.ok) {
        out.textContent = r.answer;
        const meta = document.createElement("div");
        meta.className = "ask-meta";
        meta.textContent = `${r.model} · ${r.seconds}s · ${r.tokens} tokens · free`;
        out.appendChild(meta);
      } else {
        out.textContent = "";
        toast(r.message || r.error || "Failed", "error");
        out.classList.add("hidden");
      }
    } catch (e) {
      clearInterval(tick);
      toast("Request failed: " + e, "error");
    } finally {
      btn.disabled = false;
    }
  });
})();
