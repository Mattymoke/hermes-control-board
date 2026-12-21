// Buttons and forms that call /api/action. Loaded after app.js (uses window.board).
(() => {
  const { post, toast, refresh } = window.board;

  // Any element with data-action="name" is a button for that action.
  // Extra fields come from data-* attributes: data-task-id -> task_id, data-model -> model, etc.
  document.addEventListener("click", async (ev) => {
    const btn = ev.target.closest("button[data-action]");
    if (!btn || btn.closest("form")) return;
    ev.preventDefault();
    if (btn.dataset.confirm && !window.confirm(btn.dataset.confirm)) return;
    const data = { action: btn.dataset.action };
    for (const [k, v] of Object.entries(btn.dataset)) {
      if (k !== "action" && k !== "confirm") data[k.replace(/[A-Z]/g, (c) => "_" + c.toLowerCase())] = v;
    }
    btn.disabled = true;
    try {
      const r = await post("/api/action", data);
      toast(r.message || r.error || "Done", r.ok ? "ok" : "error");
      if (r.ok && (data.action === "pause" || data.action === "resume")) setTimeout(() => location.reload(), 600);
      else if (r.ok) refresh();
    } finally { btn.disabled = false; }
  });

  // Any <form data-action="name"> posts its named fields to that action.
  document.addEventListener("submit", async (ev) => {
    const form = ev.target.closest("form[data-action]");
    if (!form) return;
    ev.preventDefault();
    const data = Object.fromEntries(new FormData(form).entries());
    data.action = form.dataset.action;
    for (const [k, v] of Object.entries(form.dataset)) {
      if (k !== "action") data[k.replace(/[A-Z]/g, (c) => "_" + c.toLowerCase())] = v;
    }
    const btn = form.querySelector("button[type=submit]");
    if (btn) btn.disabled = true;
    try {
      const r = await post("/api/action", data);
      toast(r.message || r.error || "Done", r.ok ? "ok" : "error");
      if (r.ok) { form.reset(); refresh(); }
    } finally { if (btn) btn.disabled = false; }
  });
})();
