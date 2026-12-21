// Search box + status chips for the "All cards" table. Survives live refresh.
(() => {
  const heading = document.getElementById("all-cards");
  if (!heading) return;
  const block = heading.closest(".workers-section");
  let query = "", status = "all";

  const bar = document.createElement("div");
  bar.className = "filter-bar";
  bar.innerHTML = '<input type="search" placeholder="Search cards: title, id, worker…" aria-label="Search cards">';
  ["all", "ready", "running", "blocked", "done", "archived"].forEach((s) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "chip" + (s === "all" ? " on" : "");
    b.textContent = s;
    b.dataset.status = s;
    bar.appendChild(b);
  });
  const count = document.createElement("span");
  count.className = "muted filter-count";
  bar.appendChild(count);
  if (block.dataset.view) bar.dataset.view = block.dataset.view;   // shows and hides with the Cards view
  block.parentNode.insertBefore(bar, block);

  function apply() {
    const table = block.querySelector("table");
    if (!table) return;
    let shown = 0, total = 0;
    table.querySelectorAll("tbody tr").forEach((tr) => {
      total++;
      const text = tr.textContent.toLowerCase();
      const st = (tr.querySelector(".status-label")?.textContent || "").trim().toLowerCase();
      const ok = (!query || text.includes(query)) && (status === "all" || st === status);
      tr.style.display = ok ? "" : "none";
      if (ok) shown++;
    });
    count.textContent = `${shown} of ${total}`;
  }

  bar.querySelector("input").addEventListener("input", (e) => { query = e.target.value.trim().toLowerCase(); apply(); });
  bar.addEventListener("click", (e) => {
    const b = e.target.closest(".chip");
    if (!b) return;
    status = b.dataset.status;
    bar.querySelectorAll(".chip").forEach((c) => c.classList.toggle("on", c === b));
    apply();
  });
  new MutationObserver(apply).observe(block, { childList: true, subtree: true });
  apply();
})();
