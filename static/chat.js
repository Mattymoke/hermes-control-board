// Plain chat: you and one local model. The reply streams in from /api/chat as JSON lines (see chat.py).
// The conversation is kept in this browser's localStorage and sent along with each message; the board stores nothing.
(() => {
  const { stream, toast } = window.board;
  const KEY = "plain-chat-v1", MODEL_KEY = "plain-chat-model";
  const MAX_SAVED = 100;
  const MAX_BYTES = 48000;          // the server takes up to 64 KB per request
  const $ = (id) => document.getElementById(id);
  const read = (key) => { try { return localStorage.getItem(key); } catch { return null; } };
  const write = (key, value) => { try { localStorage.setItem(key, value); } catch { /* full or private mode */ } };
  let log = [];                     // [{role: "user" | "assistant", content, model, meta}]
  try { const saved = JSON.parse(read(KEY)); if (Array.isArray(saved)) log = saved; } catch { /* start empty */ }
  let running = null;               // AbortController while a reply is being written

  const save = () => { log = log.slice(-MAX_SAVED); write(KEY, JSON.stringify(log)); };

  function bubble(entry) {
    const div = document.createElement("div");
    div.className = `boss-msg ${entry.role === "user" ? "boss-me" : "chat-ai"}`;
    const text = document.createElement("div");
    text.className = "boss-text";
    text.textContent = entry.content;      // plain text only: model output is never treated as HTML
    const meta = document.createElement("div");
    meta.className = "ask-meta";
    meta.textContent = entry.meta || "";
    meta.hidden = !entry.meta;
    div.append(text, meta);
    if (entry.role !== "user") div.dataset.model = entry.model || "model";
    $("chat-log").appendChild(div);
    return { div, text, meta };
  }

  function redraw() {
    const box = $("chat-log");
    if (!box) return;
    box.replaceChildren();
    box.classList.toggle("empty-chat", !log.length);
    if (log.length) log.forEach(bubble);
    else {
      const hero = document.createElement("div");
      hero.className = "boss-hero";
      const title = document.createElement("div");
      title.className = "hero-title";
      title.textContent = "Chat";
      const sub = document.createElement("div");
      sub.className = "hero-sub";
      sub.textContent = "Just you and one local model. Pick it below.";
      hero.append(title, sub);
      box.appendChild(hero);
    }
    box.scrollTop = box.scrollHeight;
  }

  // The newest messages that fit in one request, oldest first.
  function history() {
    const out = [], size = new TextEncoder();
    let bytes = 0;
    for (let i = log.length - 1; i >= 0; i--) {
      const m = { role: log[i].role, content: log[i].content };
      bytes += size.encode(JSON.stringify(m)).length + 1;
      if (out.length && bytes > MAX_BYTES) break;
      out.unshift(m);
    }
    return out;
  }

  function busy(on) {
    $("chat-form").querySelector("button[type=submit]").hidden = on;
    $("chat-stop").hidden = !on;
    $("chat-new").disabled = on;
    $("chat-form").elements.model.disabled = on;
  }

  async function send(form) {
    const box = form.elements.message, text = box.value.trim(), model = form.elements.model.value;
    if (!text || running) return;
    log.push({ role: "user", content: text });
    save(); redraw();
    box.value = ""; box.style.height = "";
    const sent = history();
    const entry = { role: "assistant", content: "", model, meta: "" };
    const view = bubble(entry);
    const area = $("chat-log");
    area.scrollTop = area.scrollHeight;
    view.div.classList.add("thinking");
    const t0 = Date.now();
    const waiting = () => { view.text.textContent = `Thinking… ${Math.round((Date.now() - t0) / 1000)}s (a big model takes a moment to load)`; };
    waiting();
    const tick = setInterval(waiting, 1000);
    const ctl = running = new AbortController();
    busy(true);
    let error = "", done = null;
    const handle = (line) => {
      if (!line.trim()) return;
      const e = JSON.parse(line);
      if (e.error) error = e.error;
      if (e.done) done = e;
      if (!e.text) return;
      if (!entry.content) { clearInterval(tick); view.div.classList.remove("thinking"); }
      const follow = area.scrollHeight - area.scrollTop - area.clientHeight < 60;   // do not yank a reader back down
      entry.content += e.text;
      view.text.textContent = entry.content;
      if (follow) area.scrollTop = area.scrollHeight;
    };
    try {
      const r = await stream("/api/chat", { model, messages: sent }, ctl.signal);
      if (!r.ok) {
        const b = await r.json().catch(() => ({}));
        error = b.message || b.error || `HTTP ${r.status}`;
      } else {
        const reader = r.body.getReader(), dec = new TextDecoder();
        let buf = "";
        for (;;) {
          const part = await reader.read();
          if (part.done) break;
          buf += dec.decode(part.value, { stream: true });
          const lines = buf.split("\n");
          buf = lines.pop();
          lines.forEach(handle);
        }
        handle(buf);
        if (!done && !error) error = "The connection closed before the reply finished";
      }
    } catch (e) {
      if (!ctl.signal.aborted) error = `Request failed: ${e.message || e}`;
    }
    clearInterval(tick);
    running = null;
    busy(false);
    if (error) toast(error, "error");
    if (entry.content) {
      const older = log.length - sent.length + (done?.dropped || 0);
      const bits = done ? [`${done.seconds}s`, `${done.tokens} tokens`, `${done.speed} tokens/s`] : [error ? "cut off by an error" : "stopped"];
      if (done?.cut) bits.push("cut off: the model ran out of room");
      if (older > 0) bits.push(`${older} oldest messages left out`);
      entry.meta = bits.join(" · ");
      log.push(entry);
    } else {                               // nothing came back: put the message back in the box
      log.pop();
      if (done) toast("The model sent an empty reply; try again", "error");
      if (!box.value) box.value = text;
    }
    save(); redraw();
    if (document.documentElement.dataset.view === "talk") box.focus();
  }

  document.addEventListener("submit", (ev) => {
    const form = ev.target.closest("#chat-form");
    if (!form) return;
    ev.preventDefault();
    send(form);
  });
  document.addEventListener("input", (ev) => {
    const ta = ev.target.closest?.("#chat-form textarea");
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = `${ta.scrollHeight}px`;
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing && ev.target.closest?.("#chat-form textarea")) {
      ev.preventDefault();
      ev.target.form.requestSubmit();
    }
  });
  document.addEventListener("change", (ev) => {
    if (ev.target.matches?.("#chat-form select[name=model]")) write(MODEL_KEY, ev.target.value);
  });
  document.addEventListener("click", (ev) => {
    if (ev.target.closest?.("#chat-stop")) { running?.abort(); return; }
    if (!ev.target.closest?.("#chat-new") || running) return;
    if (log.length && !confirm("Start a new chat? This conversation is deleted.")) return;
    log = []; save(); redraw();
  });

  const pick = $("chat-form")?.elements.model, last = read(MODEL_KEY);
  if (pick && [...pick.options].some((o) => o.value === last)) pick.value = last;
  redraw();
})();
