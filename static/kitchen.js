// Kitchen board: live tickets over WebSocket, newest first, mark done.
(() => {
  const { api, esc } = ChitChat;
  const $ = id => document.getElementById(id);
  const open = new Map();   // id -> order
  let done = [];            // recent done orders, newest first
  let ws, retry = 0, pingTimer;
  const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function minutesSince(iso) {
    return Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60000));
  }
  function ago(iso) {
    const m = minutesSince(iso);
    return m < 1 ? "just now" : m < 60 ? `${m} min ago` : `${Math.floor(m / 60)}h ${m % 60}m ago`;
  }
  function clock(iso) {
    return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }
  function age(iso) {
    const m = minutesSince(iso);
    return m >= 20 ? "late" : m >= 10 ? "waiting" : "fresh";
  }

  function card(o, isNew) {
    return `<article class="chit card age-${age(o.created_at)}${isNew ? " pop" : ""}" data-id="${o.id}">
      <header>
        <h2>Table ${o.table}</h2>
        <span class="meta mono"><span class="ago" data-ts="${o.created_at}" title="#${o.id} · ${clock(o.created_at)}">${ago(o.created_at)}</span></span>
      </header>
      <ul class="card-items">
        ${o.items.map(i => `<li><span class="mono q">${i.qty}×</span> <span>${esc(i.name)}${
          i.modifiers.length ? `<em>${i.modifiers.map(esc).join(", ")}</em>` : ""}</span></li>`).join("")}
      </ul>
      <button type="button" class="btn block done-btn" data-done="${o.id}">Done</button>
    </article>`;
  }

  function render(newId) {
    const orders = [...open.values()].sort((a, b) => b.id - a.id);
    // FLIP: remember where each card was, re-render, then glide the survivors to their new spots.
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
    $("open-count").textContent = orders.length ? `${orders.length} open` : "All clear";
    $("done-count").textContent = done.length;
    $("done-list").innerHTML = done.map(o => `<li>
      <span><strong>Table ${o.table}</strong> · #${o.id} · ${o.items.map(i => `${i.qty}× ${esc(i.name)}`).join(", ")}</span>
      <button type="button" class="btn secondary small" data-undo="${o.id}">Undo</button></li>`).join("");
  }

  function apply(msg) {
    if (msg.type === "snapshot") {
      open.clear();
      msg.open.forEach(o => open.set(o.id, o));
      done = msg.done || [];
      render();
    } else if (msg.type === "order_created") {
      open.set(msg.order.id, msg.order);
      render(msg.order.id);
      chime();
    } else if (msg.type === "order_updated") {
      const o = msg.order;
      if (o.status === "open") { open.set(o.id, o); done = done.filter(d => d.id !== o.id); }
      else { open.delete(o.id); done = [o, ...done.filter(d => d.id !== o.id)].slice(0, 10); }
      render();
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
    // The whole card is the Done target; the button stays for anyone looking for it.
    const d = e.target.closest("[data-done]") || (e.target.closest("#board .card") && e.target.closest("#board .card").querySelector("[data-done]"));
    const u = e.target.closest("[data-undo]");
    const id = d ? d.dataset.done : u ? u.dataset.undo : null;
    if (!id) return;
    (d || u).disabled = true;
    const cardEl = d && d.closest(".card");
    if (cardEl) {                       // let the card leave before the board re-renders without it
      cardEl.classList.add("leaving");
      await new Promise(r => setTimeout(r, 160));
    }
    try { await api(`/api/orders/${id}`, { method: "PATCH", body: { status: d ? "done" : "open" } }); }
    catch { (d || u).disabled = false; if (cardEl) cardEl.classList.remove("leaving"); }
  });

  // A soft two-note chime for new tickets (no audio files needed). Browsers keep audio locked
  // until the first touch, so the first tap anywhere on the board unlocks it.
  let actx;
  document.addEventListener("pointerdown", () => {
    try { actx = actx || new (window.AudioContext || window.webkitAudioContext)(); actx.resume(); } catch {}
  }, { once: true });
  function chime() {
    try {
      actx = actx || new (window.AudioContext || window.webkitAudioContext)();
      [660, 880].forEach((f, i) => {
        const o = actx.createOscillator(), g = actx.createGain();
        o.frequency.value = f; o.connect(g); g.connect(actx.destination);
        const t = actx.currentTime + i * 0.15;
        g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.15, t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, t + 0.3);
        o.start(t); o.stop(t + 0.32);
      });
    } catch {}
  }

  // Keep "x min ago" and the age colours fresh.
  setInterval(() => {
    document.querySelectorAll(".ago").forEach(el => (el.textContent = ago(el.dataset.ts)));
    document.querySelectorAll(".card").forEach(c => {
      const o = open.get(Number(c.dataset.id));
      if (o) c.className = c.className.replace(/age-\w+/, `age-${age(o.created_at)}`).replace(" pop", "");
    });
  }, 30000);

  ChitChat.initChrome();
  connect();
})();
