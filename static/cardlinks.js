// Turn every bare card id (t_1a2b3c4d) in table cells into a link to its card page.
(() => {
  const ID = /^t_[0-9a-f]{6,16}$/;
  function link() {
    document.querySelectorAll("td, small").forEach((el) => {
      if (el.children.length || !ID.test(el.textContent.trim())) return;
      const id = el.textContent.trim();
      const a = document.createElement("a");
      a.href = "/card/" + id;
      a.textContent = id;
      a.className = "card-link";
      el.textContent = "";
      el.appendChild(a);
    });
  }
  link();
  new MutationObserver(link).observe(document.body, { childList: true, subtree: true });
})();
