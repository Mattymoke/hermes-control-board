// Runs before the page draws (no defer) so a saved light theme does not flash dark first.
try {
  const saved = localStorage.getItem("board-theme");
  if (saved === "light" || (!saved && matchMedia("(prefers-color-scheme: light)").matches)) {
    document.documentElement.classList.add("light");
  }
} catch { /* no storage: stay dark */ }
