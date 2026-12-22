// Team view: the model menu on each worker. Choosing a model switches that worker's model through /api/action
// (set_model). "Other…" asks for any OpenRouter model id; a model marked "no refusals" asks first. On failure the
// menu goes back to the model the worker still has.
(() => {
  const { post, toast, refresh } = window.board;

  document.addEventListener("change", async (ev) => {
    const sel = ev.target.closest("select.model-select");
    if (!sel) return;
    const worker = sel.dataset.worker;
    const before = sel.dataset.current;
    const back = () => {
      for (const o of sel.options) if (o.value === before) { sel.value = before; return; }
    };
    let model = sel.value;
    const opt = sel.selectedOptions[0];

    if (model === "__other__") {
      const typed = window.prompt(`OpenRouter model id for ${worker} (like provider/model, e.g. z-ai/glm-5.3):`, "");
      if (!typed || !typed.trim()) { back(); return; }
      model = typed.trim();
    }
    if (opt?.dataset.wild && !window.confirm(
      `${model} has had its refusals removed. As the ${worker} worker it can run commands and edit files, ` +
      "and nothing in the model will push back on a bad instruction from a card, log or web page. Switch anyway?")) {
      back(); return;
    }

    sel.disabled = true;
    try {
      const r = await post("/api/action", { action: "set_model", worker, model });
      toast(r.message || r.error || "Done", r.ok ? "ok" : "error");
      if (r.ok) {
        sel.dataset.current = model;
        sel.blur();
        refresh();            // redraws the menu with the new model selected (and Other… models listed)
      } else back();
    } catch (e) {
      toast("Request failed: " + e, "error");
      back();
    } finally {
      sel.disabled = false;
    }
  });
})();
