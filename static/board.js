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
          ${o.tag ? `<span class="qtag">${esc(o.tag)}</span>` : ""}
          ${o.table ? `<span class="qtable">Table ${esc(o.table)}</span>` : ""}
          <span class="ago" data-ts="${o.created_at}">${waiting(o.created_at)}</span>
        </span>
      </header>
      ${ready ? `<p class="ready-flag">Ready</p>` : ""}
      <ul class="card-items">
        ${o.items.map(i => `<li><span class="q">${i.qty}</span> <span>${esc((i.name || i.item_id).split(" (")[0])}${
          i.modifiers.length ? `<em>${i.modifiers.map(esc).join(", ")}</em>` : ""}</span></li>`).join("")}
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
      <span><strong>#${o.order_no != null ? esc(o.order_no) : o.id}</strong>${
        o.tag ? ` ${esc(o.tag)}` : ""} · ${o.items.map(i => `${i.qty}× ${esc((i.name || i.item_id).split(" (")[0])}`).join(", ")}</span>
      <button type="button" class="btn secondary small" data-undo="${o.id}">Undo</button></li>`).join("");
  }

  function flash(id) {
    const o = active.get(id);
    if (!o) return;
    o.flash = true;
    render();
    setTimeout(() => { const c = active.get(id); if (c) { delete c.flash; render(); } }, 2600);
  }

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
      if (o.status === "ready") { flash(o.id); chime(true); }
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
    try { await api(`/api/orders/${id}`, { method: "PATCH", body: { status } }); }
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
