// The board: the cook's phone propped near the tawa. Oldest order first, biggest number
// readable from 1.5 m. Cards move queued -> ready -> done over the websocket.
(() => {
  const { api, esc } = ChitChat;
  const $ = id => document.getElementById(id);
  const active = new Map();   // id -> order
  let done = [];              // finished today, newest first
  let ws, retry = 0, pingTimer;
  const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function minutesSince(iso) {
    return Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60000));
  }
  function waiting(iso) {
    const m = minutesSince(iso);
    return m < 1 ? "just now" : `${m} min`;
  }
  function age(iso) {
    const m = minutesSince(iso);
    return m >= 20 ? "late" : m >= 10 ? "waiting" : "fresh";
  }

  function card(o, isNew) {
    const ready = o.status === "ready";
    return `<article class="chit card qcard age-${age(o.created_at)}${ready ? " is-ready" : ""}${
      isNew ? " pop" : ""}${o.flash ? " flash" : ""}" data-id="${o.id}">
      <header>
        <span class="order-no">${o.order_no != null ? esc(o.order_no) : "–"}</span>
        <span class="qmeta">
          ${o.table ? `<span class="qtable">Table ${esc(o.table)}</span>` : ""}
          <span class="ago" data-ts="${o.created_at}">${waiting(o.created_at)}</span>
        </span>
      </header>
      ${ready ? `<p class="ready-flag">Ready</p>` : ""}
      <ul class="card-items">
        ${o.items.map(i => `<li><span class="q">${i.qty}</span> <span>${esc((i.name || i.item_id).split(" (")[0])}${
          i.modifiers.length ? `<em class="notes">${i.modifiers.map(esc).join(", ")}</em>` : ""}</span></li>`).join("")}
      </ul>
      <div class="card-actions">
        ${ready
          ? `<button type="button" class="btn block done-btn" data-done="${o.id}">Done</button>`
          : `<button type="button" class="btn block ready-btn" data-ready="${o.id}">Ready</button>`}
      </div>
    </article>`;
  }

  function render(newId) {
    const orders = [...active.values()].sort((a, b) =>
      (a.order_no ?? 0) - (b.order_no ?? 0) || a.id - b.id);
    const before = new Map();
    if (!still()) document.querySelectorAll("#board .card").forEach(c => before.set(c.dataset.id, c.getBoundingClientRect()));
    $("board").innerHTML = orders.map(o => card(o, o.id === newId)).join("");
    before.size && document.querySelectorAll("#board .card").forEach(c => {
      const r0 = before.get(c.dataset.id);
      if (!r0) return;
      const r1 = c.getBoundingClientRect();
      const dx = r0.left - r1.left, dy = r0.top - r1.top;
      if (dx || dy) c.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: "none" }],
        { duration: 360, easing: "cubic-bezier(0.32, 0.72, 0, 1)" });
    });
    $("empty").hidden = orders.length > 0;
    const queued = orders.filter(o => o.status !== "ready").length;
    $("open-count").textContent = orders.length
      ? `${queued} to cook${orders.length - queued ? ` · ${orders.length - queued} ready` : ""}`
      : "All clear";
    $("done-count").textContent = done.length;
    $("done-list").innerHTML = done.map(o => `<li>
      <span><strong>#${o.order_no != null ? esc(o.order_no) : o.id}</strong> · ${o.items.map(i => `${i.qty}× ${esc((i.name || i.item_id).split(" (")[0])}`).join(", ")}</span>
      <button type="button" class="btn secondary small" data-undo="${o.id}">Undo</button></li>`).join("");
  }

  function flash(id) {
    const o = active.get(id);
    if (!o) return;
    o.flash = true;
    render();
    setTimeout(() => { const c = active.get(id); if (c) { delete c.flash; render(); } }, 2600);
  }

  // The board is the phone propped by the tawa: when an order is called, this phone
  // speaks it, so the customer is called even if the cook's hands are full of batter.
  let speaking = false;
  function speakInBrowser(text, lang) {
    if (!("speechSynthesis" in window)) return Promise.resolve();
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang || "en-IN";
    const voices = speechSynthesis.getVoices();
    const voice = voices.find(v => v.lang === u.lang) || voices.find(v => v.lang.startsWith("en"));
    if (voice) u.voice = voice;
    u.rate = 0.95;
    return new Promise(done => {
      u.onend = u.onerror = done;
      setTimeout(done, 15000);           // some browsers never fire onend
      speechSynthesis.speak(u);
    });
  }

  async function callCustomer(text) {
    if (!text || speaking) return;
    speaking = true;
    try {
      const r = await api("/api/speak", { method: "POST", body: { text } });
      if (r instanceof Blob) {
        const audio = new Audio(URL.createObjectURL(r));
        await new Promise(done => { audio.onended = audio.onerror = done; audio.play().catch(done); });
      } else {
        await speakInBrowser(r.text || text, r.lang);
      }
    } catch {
      // Sarvam slow or down: the browser's own voice still calls the customer.
      await speakInBrowser(text);
    } finally {
      speaking = false;
    }
  }

  // "Number fourteen: One masala dosa, less oil. Two idli. Ready."
  // The server sends these words with the update; this is the fallback for a board
  // that missed the message, so it reads the same.
  function readyText(o) {
    const items = o.items.map(i => {
      const name = (i.name || i.item_id).split(" (")[0].toLowerCase();
      const notes = (i.modifiers || []).length ? ", " + i.modifiers.join(", ") : "";
      return `${i.qty} ${name}${notes}`;
    });
    const head = `Number ${o.order_no}`;
    return items.length ? `${head}: ${items.join(". ")}. Ready.` : `${head}. Ready.`;
  }

  // Orders this board itself called: it speaks those itself, so the broadcast must not
// speak them a second time.
let selfCalled = new Set();

function apply(msg) {
    if (msg.type === "snapshot") {
      active.clear();
      (msg.active || msg.open || []).forEach(o => active.set(o.id, o));
      done = msg.done || [];
      render();
    } else if (msg.type === "order_created") {
      active.set(msg.order.id, msg.order);
      render(msg.order.id);
      chime(msg.order.status === "ready");     // a ready call gets its own two-note ring
    } else if (msg.type === "order_updated") {
      const o = msg.order;
      if (o.status === "queued" || o.status === "open") { active.set(o.id, o); done = done.filter(d => d.id !== o.id); }
      else if (o.status === "ready") { active.set(o.id, o); }
      else { active.delete(o.id); done = [o, ...done.filter(d => d.id !== o.id)].slice(0, 20); }
      render();
      if (o.status === "ready") {
        flash(o.id); chime(true);
        // A voice command or a tap on another phone: this board calls the customer.
        // The words come from the server, so every phone says the same thing.
        if (!selfCalled.has(o.id)) callCustomer(msg.say || readyText(o));
        selfCalled.delete(o.id);
      }
    }
  }

  function connect() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws/board`);
    ws.onopen = () => {
      retry = 0;
      $("conn").innerHTML = `<span class="sr">live</span>`; $("conn").className = "conn on";
      clearInterval(pingTimer);
      pingTimer = setInterval(() => ws.readyState === 1 && ws.send("ping"), 25000);
    };
    ws.onmessage = e => apply(JSON.parse(e.data));
    ws.onclose = () => {
      $("conn").textContent = "reconnecting…"; $("conn").className = "conn off";
      clearInterval(pingTimer);
      setTimeout(connect, Math.min(10000, 500 * 2 ** retry++));
    };
  }

  document.addEventListener("click", async e => {
    const cardEl = e.target.closest("#board .card");
    const r = e.target.closest("[data-ready]");
    const d = e.target.closest("[data-done]");
    const u = e.target.closest("[data-undo]");
    // The whole card is a target too: a queued card marks ready, a ready card marks done.
    const cardTarget = cardEl && !d && !u;
    let id = null, status = null;
    if (r) { id = r.dataset.ready; status = "ready"; }
    else if (d) { id = d.dataset.done; status = "done"; }
    else if (u) { id = u.dataset.undo; status = "queued"; }
    else if (cardTarget) {
      const o = active.get(Number(cardEl.dataset.id));
      if (!o) return;
      id = o.id; status = o.status === "ready" ? "done" : "ready";
    }
    if (!id) return;
    const btn = (r || d || u);
    if (btn) btn.disabled = true;
    // This board started the call, so this board speaks it: if two phones are open on
    // the same queue, only one of them calls the customer.
    const mine = status === "ready" ? id : null;
    try {
      const order = await api(`/api/orders/${id}`, { method: "PATCH", body: { status } });
      if (mine && order && order.status === "ready") {
        selfCalled.add(order.id);
        flash(order.id); chime(true);
        // The server sends the words it would say, so this phone and the other one
        // say exactly the same thing.
        callCustomer(order.say || readyText(order));
      }
    }
    catch { if (btn) btn.disabled = false; }
  });

  // A soft two-note chime for new tickets; three rising notes when an order is called.
  // Browsers keep audio locked until the first touch, so the first tap unlocks it.
  let actx;
  document.addEventListener("pointerdown", () => {
    try { actx = actx || new (window.AudioContext || window.webkitAudioContext)(); actx.resume(); } catch {}
  }, { once: true });
  function chime(isReady) {
    try {
      actx = actx || new (window.AudioContext || window.webkitAudioContext)();
      const freqs = isReady ? [660, 880, 1180] : [660, 880];
      freqs.forEach((f, i) => {
        const o = actx.createOscillator(), g = actx.createGain();
        o.frequency.value = f; o.connect(g); g.connect(actx.destination);
        const t = actx.currentTime + i * 0.15;
        g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.15, t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, t + 0.3);
        o.start(t); o.stop(t + 0.32);
      });
    } catch {}
  }

  setInterval(() => {
    document.querySelectorAll(".ago").forEach(el => (el.textContent = waiting(el.dataset.ts)));
    document.querySelectorAll(".card").forEach(c => {
      const o = active.get(Number(c.dataset.id));
      if (o) c.className = c.className.replace(/age-\w+/, `age-${age(o.created_at)}`);
    });
  }, 30000);

  ChitChat.initChrome();
  connect();
})();
