// Boss chat: send a message to /api/boss, show the reply, what the boss did on the board, and what it cost.
// The conversation (session id + messages) is kept in this browser's localStorage so it survives a reload.
(() => {
  const { post, toast } = window.board;
  const KEY = "boss-chat-v1";
  const MAX_SAVED = 60;
  const fresh = () => ({ session: "", log: [], watch: [] });
  const load = () => {
    try { return { ...fresh(), ...(JSON.parse(localStorage.getItem(KEY)) || {}) }; } catch { return fresh(); }
  };
  const save = (s) => { s.log = s.log.slice(-MAX_SAVED); localStorage.setItem(KEY, JSON.stringify(s)); };
  let state = load();
  const WATCH_MS = 10000;     // how often to check the cards the boss created (free: reads the board, no model)

  function bubble(entry) {
    const log = document.getElementById("boss-log");
    if (!log) return null;
    const div = document.createElement("div");
    div.className = `boss-msg boss-${entry.who}`;
    const text = document.createElement("div");
    text.className = "boss-text";
    text.textContent = entry.text;          // plain text only: model output is never treated as HTML
    div.appendChild(text);
    if (entry.who === "note") {             // card notice: kind sets the colour, the card id links to its page
      div.classList.add(`note-${entry.kind || "done"}`);
      if (entry.card) {
        const a = document.createElement("a");
        a.href = `/card/${encodeURIComponent(entry.card)}`;
        a.className = "card-link";
        a.textContent = "open card";
        div.appendChild(a);
      }
    }
    if (entry.actions && entry.actions.length) {
      const ul = document.createElement("ul");
      ul.className = "boss-actions";
      for (const a of entry.actions) {
        const li = document.createElement("li");
        li.textContent = a;
        ul.appendChild(li);
      }
      div.appendChild(ul);
    }
    if (entry.meta) {
      const m = document.createElement("div");
      m.className = "ask-meta";
      m.textContent = entry.meta;
      div.appendChild(m);
    }
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
    return div;
  }

  // Empty chat: a quiet welcome and a few starting points (clicking one fills the box, it does not send).
  const SUGGESTIONS = [
    "Have local summarise today's gateway log",
    "What's blocked on the board, and why?",
    "Check disk, RAM and GPU health",
  ];
  function hero() {
    const box = document.createElement("div");
    box.className = "boss-hero";
    const mark = document.querySelector(".brand .mark");
    if (mark) box.appendChild(mark.cloneNode(true));
    const h = document.createElement("div");
    h.className = "hero-title";
    h.textContent = "Hermes";
    const sub = document.createElement("div");
    sub.className = "hero-sub";
    sub.textContent = "Tell the boss what you need. Local does the work.";
    const chips = document.createElement("div");
    chips.className = "hero-chips";
    for (const s of SUGGESTIONS) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "chip";
      b.textContent = s;
      b.addEventListener("click", () => {
        const ta = document.querySelector("#boss-form textarea");
        ta.value = s; ta.focus();
      });
      chips.appendChild(b);
    }
    box.append(h, sub, chips);
    return box;
  }

  function redraw() {
    const log = document.getElementById("boss-log");
    if (!log) return;
    log.replaceChildren();
    log.classList.toggle("empty-chat", !state.log.length);
    if (!state.log.length) { log.appendChild(hero()); return; }
    state.log.forEach(bubble);
  }

  function giveBack(form, text) {          // a failed send: drop the message from the log and put it back in the box
    form.elements.message.value = text;
    state.log.pop();
    save(state);
    redraw();
  }

  async function send(form) {
    const box = form.elements.message;
    const text = box.value.trim();
    if (!text) return;
    const btn = form.querySelector("button[type=submit]");
    btn.disabled = true;
    const mine = { who: "me", text };
    state.log.push(mine); save(state); redraw();
    box.value = "";
    box.style.height = "";
    const t0 = Date.now();
    const wait = bubble({ who: "boss", text: "Thinking…" });
    wait?.classList.add("thinking");
    const tick = setInterval(() => { if (wait) wait.firstChild.textContent = `Thinking… ${Math.round((Date.now() - t0) / 1000)}s`; }, 1000);
    try {
      const r = await post("/api/boss", { message: text, model: form.elements.model.value, session_id: state.session });
      clearInterval(tick);
      if (wait) wait.hidden = true;
      if (r.session_id) state.session = r.session_id;
      if (r.ok) {
        redraw();
        const entry = { who: "boss", text: r.reply, actions: r.actions,
                        meta: `${r.model} · ${r.seconds}s · $${Number(r.cost).toFixed(4)} · ${r.at}` };
        state.log.push(entry);
        for (const id of r.created || []) if (!state.watch.includes(id)) state.watch.push(id);
        save(state); bubble(entry);
        if (r.created?.length) setTimeout(checkCards, 3000);
        if (r.actions?.some((a) => a.startsWith("created") || a.startsWith("commented") || a.includes("blocked"))) {
          window.board.refresh?.();      // show new cards straight away
        }
      } else {
        toast(r.message || r.error || "Boss chat failed", "error");
        giveBack(form, text);
      }
    } catch (e) {
      clearInterval(tick);
      toast("Request failed: " + e, "error");
      giveBack(form, text);
    } finally {
      btn.disabled = false;
      box.focus();
    }
  }

  document.addEventListener("submit", (ev) => {
    const form = ev.target.closest("#boss-form");
    if (!form) return;
    ev.preventDefault();
    send(form);
  });
  document.addEventListener("input", (ev) => {     // the box grows with what you type (up to the CSS max-height)
    const ta = ev.target.closest?.("#boss-form textarea");
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = `${ta.scrollHeight}px`;
  });
  document.addEventListener("keydown", (ev) => {   // Enter sends, Shift+Enter makes a new line
    if (ev.key === "Enter" && !ev.shiftKey && ev.target.closest?.("#boss-form textarea")) {
      ev.preventDefault();
      ev.target.form.requestSubmit();
    }
  });
  document.addEventListener("click", (ev) => {
    if (!ev.target.closest?.("#boss-new")) return;
    if (state.log.length && !confirm("Start a new chat? The boss forgets this conversation.")) return;
    state = fresh(); save(state); redraw();
  });

  // Watch the cards the boss created and post a notice in the chat when each one finishes, blocks or fails.
  let checking = false;
  async function checkCards() {
    if (checking || !state.watch.length || !document.getElementById("boss-log")) return;
    checking = true;
    try {
      const r = await fetch(`/api/cards?ids=${encodeURIComponent(state.watch.join(","))}`, { cache: "no-store" });
      if (!r.ok) return;
      const body = await r.json();
      const known = new Set();
      for (const c of body.cards || []) {
        known.add(c.id);
        if (!c.final) continue;
        state.watch = state.watch.filter((id) => id !== c.id);
        const note = { who: "note", kind: c.kind, card: c.id, text: c.text };
        state.log.push(note); bubble(note);
        if (c.kind !== "done") toast(c.text.slice(0, 120), "error");
      }
      state.watch = state.watch.filter((id) => known.has(id));   // forget ids the board no longer has
      save(state);
    } catch { /* board restarting: try again next time */ }
    finally { checking = false; }
  }
  setInterval(checkCards, WATCH_MS);
  redraw();
  checkCards();
})();
