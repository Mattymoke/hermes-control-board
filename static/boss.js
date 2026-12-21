// Boss chat: send a message to /api/boss, show the reply, what the boss did on the board, and what it cost.
// The conversation (session id + messages) is kept in this browser's localStorage so it survives a reload.
(() => {
  const { post, toast } = window.board;
  const KEY = "boss-chat-v1";
  const MAX_SAVED = 60;
  const load = () => { try { return JSON.parse(localStorage.getItem(KEY)) || { session: "", log: [] }; } catch { return { session: "", log: [] }; } };
  const save = (s) => { s.log = s.log.slice(-MAX_SAVED); localStorage.setItem(KEY, JSON.stringify(s)); };
  let state = load();

  function bubble(entry) {
    const log = document.getElementById("boss-log");
    if (!log) return null;
    const div = document.createElement("div");
    div.className = `boss-msg boss-${entry.who}`;
    const text = document.createElement("div");
    text.className = "boss-text";
    text.textContent = entry.text;          // plain text only: model output is never treated as HTML
    div.appendChild(text);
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

  function redraw() {
    const log = document.getElementById("boss-log");
    if (!log) return;
    log.replaceChildren();
    if (!state.log.length) {
      bubble({ who: "boss", text: "Hi Matty. Tell me what you need and I'll turn it into cards for the local worker." });
    }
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
    state.log.push(mine); save(state); bubble(mine);
    box.value = "";
    const t0 = Date.now();
    const wait = bubble({ who: "boss", text: "Thinking…" });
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
        state.log.push(entry); save(state); bubble(entry);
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
  document.addEventListener("keydown", (ev) => {   // Enter sends, Shift+Enter makes a new line
    if (ev.key === "Enter" && !ev.shiftKey && ev.target.closest?.("#boss-form textarea")) {
      ev.preventDefault();
      ev.target.form.requestSubmit();
    }
  });
  document.addEventListener("click", (ev) => {
    if (!ev.target.closest?.("#boss-new")) return;
    if (state.log.length && !confirm("Start a new chat? The boss forgets this conversation.")) return;
    state = { session: "", log: [] }; save(state); redraw();
  });
  redraw();
})();
