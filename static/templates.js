// Fill the new-card form from a template when one is picked.
(() => {
  document.addEventListener("change", (ev) => {
    const sel = ev.target.closest("select.template-picker");
    if (!sel || !sel.value) return;
    const data = JSON.parse(document.getElementById("card-templates")?.textContent || "{}")[sel.value];
    const form = sel.closest("form");
    if (!data || !form) return;
    for (const k of ["title", "assignee", "fallback", "body"]) {
      const el = form.elements[k];
      if (el) el.value = data[k];
    }
    form.elements.title?.focus();
    form.elements.title?.select();
  });
})();
