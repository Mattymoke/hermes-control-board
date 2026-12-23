// One view at a time. Each section carries data-view; the URL hash names a section anchor (e.g. #boss, #all-cards),
// and the view holding that anchor is shown. Back/forward and links inside the page (alerts → #all-cards) just work.
// Also: the mobile menu and the light/dark switch. Without this script every view shows, one under another.
(() => {
  const root = document.documentElement;
  const DEFAULT = "boss";
  root.classList.add("views-on");

  const links = () => [...document.querySelectorAll(".side-link")];
  const viewOf = (el) => el?.closest("[data-view]")?.dataset.view;

  function show(hash, scroll) {
    const id = decodeURIComponent((hash || "").replace(/^#/, "")) || DEFAULT;
    const target = document.getElementById(id);
    const view = viewOf(target) || viewOf(document.getElementById(DEFAULT));
    if (!view) return;
    for (const el of document.querySelectorAll("main [data-view]")) el.hidden = el.dataset.view !== view;
    root.dataset.view = view;
    let label = "Hermes";
    for (const a of links()) {
      const on = a.dataset.view === view;
      a.classList.toggle("active", on);
      if (on) { a.setAttribute("aria-current", "page"); label = a.querySelector("span")?.textContent || label; }
      else a.removeAttribute("aria-current");
    }
    const title = document.getElementById("view-title");
    if (title) title.textContent = label;
    document.title = `${label} · Hermes`;
    if (!scroll) return;
    const first = document.querySelector(`main [data-view="${view}"]`);
    if (target && target !== first && !target.hidden) target.scrollIntoView({ block: "start" });
    else window.scrollTo(0, 0);
    if (view === "talk") document.querySelector("#chat-form textarea")?.focus({ preventScroll: true });
    if (view === "chat") document.querySelector("#boss-form textarea")?.focus({ preventScroll: true });
  }

  window.addEventListener("hashchange", () => { show(location.hash, true); closeMenu(); });
  document.addEventListener("board:refreshed", () => show(location.hash, false));   // the sidebar was redrawn
  show(location.hash, true);

  // Mobile: the sidebar slides in over the page.
  const menuBtn = document.getElementById("menu-toggle");
  function closeMenu() { root.classList.remove("side-open"); menuBtn?.setAttribute("aria-expanded", "false"); }
  menuBtn?.addEventListener("click", () => {
    const open = root.classList.toggle("side-open");
    menuBtn.setAttribute("aria-expanded", String(open));
  });
  document.addEventListener("click", (ev) => {
    if (root.classList.contains("side-open") && !ev.target.closest("#sidebar, #menu-toggle")) closeMenu();
  });
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") closeMenu(); });

  // Light/dark (theme.js applied the saved choice before the page drew).
  document.addEventListener("click", (ev) => {
    if (!ev.target.closest("#theme-toggle")) return;
    const light = root.classList.toggle("light");
    try { localStorage.setItem("board-theme", light ? "light" : "dark"); } catch { /* private mode */ }
  });
})();
