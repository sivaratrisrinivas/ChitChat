// Waiter screen: speak (the table comes from the words) → check the chit (it reads itself back) → send.
(() => {
  const { api, esc } = ChitChat;
  const $ = id => document.getElementById(id);

  const state = {
    table: null,
    transcript: "",
    language: "",
    source: "voice",
    lines: [],        // {item_id, heard_as, qty, modifiers, flag?}
    unmatched: [],    // {heard_as, qty, suggestions}
    corrections: [],
    parser: "",
    readBack: false,  // has the current ticket been read back since the last edit?
    autoRead: false,  // has this ticket had its one automatic readback?
    pickingTable: false,
  };
  let menu = { items: [] };
  let menuById = {};
  let keySet = false;
  const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const wait = ms => new Promise(r => setTimeout(r, ms));

  // ---------------------------------------------------------------- tables
  // The table is heard from the order ("Table 4, …"). The 1–12 picker only opens on the chit
  // when no table was heard, or when the waiter taps the table to change it.
  function renderTables() {
    $("tables").innerHTML = Array.from({ length: 12 }, (_, i) => i + 1).map(n =>
      `<button type="button" role="radio" aria-checked="${state.table === n}" data-table="${n}"
        class="table-btn${state.table === n ? " on" : ""}">${n}</button>`).join("");
    const open = !state.table || state.pickingTable;
    $("tables").hidden = !open;
    $("table-chip").setAttribute("aria-expanded", String(open));
    $("table-chip").classList.toggle("missing", !state.table);
    $("ticket-title").textContent = state.table ? `Table ${state.table}` : "Which table?";
  }
  $("table-chip").addEventListener("click", () => {
    if (!state.table) return;
    state.pickingTable = !state.pickingTable;
    renderTables();
  });
  $("tables").addEventListener("click", e => {
    const b = e.target.closest("[data-table]");
    if (!b) return;
    state.table = Number(b.dataset.table);
    state.pickingTable = false;
    state.readBack = false;
    renderTables();
    renderActions();
    maybeAutoReadback();
  });

  // ---------------------------------------------------------------- ticket
  function itemName(id) { return menuById[id] ? menuById[id].name : id; }

  function renderTicket() {
    const has = state.lines.length || state.unmatched.length;
    $("ticket").hidden = !has && !state.transcript;
    $("lines").innerHTML = state.lines.map((l, i) => {
      const item = menuById[l.item_id] || { modifiers: [] };
      const unused = item.modifiers.filter(m => !l.modifiers.includes(m));
      return `<li class="line${l.flag ? " flagged" : ""}" data-i="${i}" style="--i:${i}">
        <div class="line-main">
          <div class="qty" aria-label="Quantity">
            <button type="button" data-act="dec" aria-label="One less">−</button>
            <span class="mono">${l.qty}</span>
            <button type="button" data-act="inc" aria-label="One more">+</button>
          </div>
          <div class="line-name">
            <strong>${esc(itemName(l.item_id))}</strong>
            ${l.heard_as && l.heard_as.toLowerCase() !== itemName(l.item_id).toLowerCase()
              ? `<span class="heard">heard “${esc(l.heard_as)}”${l.fixed ? ` <span class="fixed">fixed by waiter</span>` : ""}</span>` : ""}
          </div>
          <button type="button" class="x" data-act="remove" aria-label="Remove ${esc(itemName(l.item_id))}">✕</button>
        </div>
        <div class="mods">
          ${l.modifiers.map((m, j) => `<button type="button" class="chip" data-act="unmod" data-j="${j}" title="Remove">${esc(m)} ✕</button>`).join("")}
          ${unused.length ? `<select data-act="mod" aria-label="Add a note"><option value="">+ note</option>${unused.map(m => `<option>${esc(m)}</option>`).join("")}</select>` : ""}
        </div>
        ${l.flag ? `<div class="flag">⚠ ${esc(l.flag)}</div>` : ""}
      </li>`;
    }).join("");

    $("unmatched").innerHTML = state.unmatched.map((u, i) => {
      const guess = (u.suggestions || []).find(id => menuById[id]);
      return `
      <li class="line unmatched" data-u="${i}" style="--i:${state.lines.length + i}">
        <div class="line-main">
          <span class="mono qty-static">×${u.qty}</span>
          <button type="button" class="line-name fix" data-act="fix" aria-haspopup="dialog">
            <strong>“${esc(u.heard_as)}”</strong>
            <span class="heard">Not on the menu${guess ? "" : ". Tap to pick the item"}</span>
          </button>
          ${guess ? `<button type="button" class="guess" data-act="guess" data-id="${esc(guess)}">${esc(itemName(guess))}?</button>` : ""}
          <button type="button" class="x" data-act="drop" aria-label="Remove “${esc(u.heard_as)}”">✕</button>
        </div>
      </li>`;
    }).join("");

    $("corrections").innerHTML = state.corrections.map((c, i) => `<li style="--i:${state.lines.length + state.unmatched.length + i}">↺ ${esc(c)}</li>`).join("");
    renderActions();
  }

  $("lines").addEventListener("click", e => {
    const btn = e.target.closest("[data-act]");
    const li = e.target.closest("[data-i]");
    if (!btn || !li || btn.tagName === "SELECT") return;
    const l = state.lines[Number(li.dataset.i)];
    const act = btn.dataset.act;
    if (act === "inc") l.qty = Math.min(20, l.qty + 1);
    if (act === "dec") l.qty = Math.max(1, l.qty - 1);
    if (act === "remove") state.lines.splice(Number(li.dataset.i), 1);
    if (act === "unmod") l.modifiers.splice(Number(btn.dataset.j), 1);
    if (act === "inc" || act === "dec") delete l.flag;
    state.readBack = false;
    renderTicket();
    maybeAutoReadback();
  });
  $("lines").addEventListener("change", e => {
    if (e.target.dataset.act !== "mod" || !e.target.value) return;
    const l = state.lines[Number(e.target.closest("[data-i]").dataset.i)];
    l.modifiers.push(e.target.value);
    state.readBack = false;
    renderTicket();
  });
  $("unmatched").addEventListener("click", e => {
    const li = e.target.closest("[data-u]");
    if (!li) return;
    const i = Number(li.dataset.u);
    if (e.target.closest("[data-act=drop]")) { state.unmatched.splice(i, 1); renderTicket(); maybeAutoReadback(); return; }
    const g = e.target.closest("[data-act=guess]");
    if (g) { window.ChitChatPicker.pickFor(i, g.dataset.id); return; }
    window.ChitChatPicker.open(i);
  });
  $("add-item").addEventListener("click", () => window.ChitChatPicker.open(null));

  function renderActions() {
    const has = state.lines.length > 0;
    $("actions").hidden = !(has || state.unmatched.length);
    let hint = "";
    if (!state.table) hint = "Which table? Tap it on the chit.";
    else if (state.unmatched.length) hint = `Fix or remove ${state.unmatched.length} red line${state.unmatched.length > 1 ? "s" : ""} before sending.`;
    else if (state.lines.some(l => l.flag)) hint = "Check the flagged quantity.";
    const nudge = "";
    $("action-hint").textContent = hint || nudge;
    $("action-hint").className = "small center" + (hint ? " warn" : "");
    $("confirm").disabled = !has || !!hint;
    $("confirm").classList.toggle("ready", !hint && has && state.readBack);
    if (!readingBack) $("readback").disabled = !has;
    if (!state.readBack) $("readback-text").hidden = true;
  }

  // ---------------------------------------------------------------- parse
  async function showTranscript(text, source, label) {
    state.transcript = text;
    state.source = source;
    $("transcript-panel").hidden = false;
    // Words land one after another, as if being heard (capped so long orders don't drag).
    const words = text.split(/(\s+)/);
    const step = Math.min(45, 700 / Math.max(1, words.length / 2));
    let n = 0;
    $("transcript").innerHTML = words.map(w => /^\s+$/.test(w) ? w
      : `<span class="w" style="animation-delay:${Math.round(n++ * step)}ms">${esc(w)}</span>`).join("");
    $("source-tag").hidden = label !== "scripted";
  }

  async function parseTranscript() {
    $("ticket").hidden = false;
    $("lines").innerHTML = `<li class="muted">Reading the order…</li>`;
    try {
      const t = await api("/api/parse", { method: "POST", body: { transcript: state.transcript, table: state.table } });
      if (t.table) state.table = t.table;
      state.lines = t.items.map(i => ({ item_id: i.item_id, heard_as: i.heard_as, qty: i.qty, modifiers: [...i.modifiers], ...(i.flag ? { flag: i.flag } : {}) }));
      state.unmatched = t.unmatched.map(u => ({ ...u }));
      state.corrections = t.corrections;
      state.language = t.language;
      state.parser = t.parser;
      state.readBack = false;
      state.autoRead = false;
      state.pickingTable = false;
      renderTables();
      renderTicket();
      const tk = $("ticket");
      tk.classList.remove("fresh"); void tk.offsetWidth; tk.classList.add("fresh");
      setTimeout(() => tk.classList.remove("fresh"), 1400);
      maybeAutoReadback();
    } catch (e) {
      toast("Couldn't read that order. Speak again, or add items by hand.", true);
      Object.assign(state, { lines: [], unmatched: [], corrections: [], parser: "" });
      renderTicket();
    }
  }

  // ---------------------------------------------------------------- samples
  async function loadSamples() {
    try {
      const samples = await api("/api/samples");
      $("sample").innerHTML = `<option value="">Choose a sample…</option>` + samples.map(s =>
        `<option value="${esc(s.id)}">${esc(s.title)} (${esc(s.label)})</option>`).join("");
    } catch {
      $("sample").innerHTML = `<option value="">No samples found</option>`;
    }
  }

  $("replay").addEventListener("click", async () => {
    const id = $("sample").value;
    if (!id) { toast("Choose a sample first."); return; }
    let s;
    try { s = await api(`/api/samples/${encodeURIComponent(id)}/replay`, { method: "POST" }); }
    catch { toast("Couldn't load that sample.", true); return; }
    hideSent();
    if (s.table) state.table = s.table;
    renderTables();
    const audio = $("sample-audio");
    if (s.audio_url) { audio.src = s.audio_url; audio.hidden = false; audio.play().catch(() => {}); }
    else { audio.hidden = true; audio.removeAttribute("src"); }
    await showTranscript(s.transcript, "sample", s.label);
    await parseTranscript();
  });

  // ---------------------------------------------------------------- readback
  function speakInBrowser(text, lang) {
    if (!("speechSynthesis" in window)) return Promise.resolve();
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang || "en-IN";
    const voice = speechSynthesis.getVoices().find(v => v.lang === u.lang) ||
                  speechSynthesis.getVoices().find(v => v.lang.startsWith("en"));
    if (voice) u.voice = voice;
    u.rate = 0.95;
    return new Promise(done => {
      u.onend = u.onerror = done;
      setTimeout(done, 15000);           // some browsers never fire onend
      speechSynthesis.speak(u);
    });
  }

  let readingBack = false;
  function showReadback(text) {
    $("readback-text").textContent = `“${text}”`;
    $("readback-text").hidden = false;
  }

  // A clean chit reads itself back once, so the waiter only has to listen and send.
  function maybeAutoReadback() {
    const clean = state.table && state.lines.length && !state.unmatched.length && !state.lines.some(l => l.flag);
    if (!clean || state.autoRead || readingBack) return;
    state.autoRead = true;
    setTimeout(() => readBack(), still() ? 0 : 700);   // let the chit land first
  }

  $("readback").addEventListener("click", () => readBack());
  async function readBack() {
    if (readingBack || !state.lines.length) return;
    const order = { table: state.table, items: state.lines, language: state.language };
    readingBack = true;
    $("readback").disabled = true;
    $("readback").classList.add("speaking");
    try {
      const r = await api("/api/readback", { method: "POST", body: { order } });
      state.readBack = true;
      if (r instanceof Blob) {
        showReadback(decodeURIComponent(r.headers.get("X-Readback-Text") || ""));
        const audio = new Audio(URL.createObjectURL(r));
        await new Promise(done => { audio.onended = audio.onerror = done; audio.play().catch(done); });
      } else {
        showReadback(r.text);
        await speakInBrowser(r.text, r.lang);
      }
    } catch (e) {
      toast("Readback failed. Read the ticket aloud instead.", true);
    } finally {
      readingBack = false;
      $("readback").classList.remove("speaking");
      renderActions();
    }
  }

  // ---------------------------------------------------------------- confirm
  $("confirm").addEventListener("click", async () => {
    $("confirm").disabled = true;
    try {
      const order = await api("/api/orders", {
        method: "POST",
        body: { table: state.table, items: state.lines, transcript: state.transcript,
                language: state.language, source: state.source },
      });
      await tearOff();
      reset();
      showSent(order);
    } catch (e) {
      toast((e.data && e.data.detail) || "Couldn't send. Try again.", true);
      renderActions();
    }
  });

  // The chit tears off along its perforation and flies to the kitchen.
  async function tearOff() {
    $("actions").hidden = true;
    if (still()) return;
    const tk = $("ticket");
    tk.classList.add("tearing");
    await wait(260);
    tk.hidden = true;                  // hide first, so the entrance animation can't replay
    tk.classList.remove("tearing");
  }

  function showSent(order) {
    $("sent-title").textContent = `Table ${order.table} · order #${order.id}`;
    $("sent-lines").textContent = order.items.map(i =>
      `${i.name || itemName(i.item_id)} ×${i.qty}${i.modifiers.length ? ` (${i.modifiers.join(", ")})` : ""}`).join(" · ");
    $("sent").hidden = false;
    $("sent").scrollIntoView({ behavior: still() ? "auto" : "smooth", block: "center" });
  }
  function hideSent() { $("sent").hidden = true; }
  $("next-order").addEventListener("click", () => {
    hideSent();
    state.table = null;
    renderTables();
    renderActions();
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  function reset() {
    Object.assign(state, { transcript: "", lines: [], unmatched: [], corrections: [], parser: "", language: "", readBack: false, autoRead: false, pickingTable: false });
    $("transcript-panel").hidden = true;
    $("sample-audio").hidden = true;
    $("sample").value = "";
    renderTicket();
    $("ticket").hidden = true;
  }

  // ---------------------------------------------------------------- toast
  let toastTimer;
  function toast(msg, isError = false) {
    const t = $("toast");
    t.textContent = msg;
    t.className = "toast show" + (isError ? " error" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (t.className = "toast"), 4000);
  }

  // ---------------------------------------------------------------- init
  async function init() {
    const s = await ChitChat.initChrome();
    keySet = s.key_set;
    menu = await api("/api/menu");
    menuById = Object.fromEntries(menu.items.map(i => [i.id, i]));
    $("talk-hint").textContent = keySet ? "Start with the table: “Table 4, do masala dosa…”"
      : "Key not set, so live voice is off. Replay a sample order below.";
    // Demo controls are for judges, not waiters: with a key set they only show with ?demo.
    $("sample-row").hidden = keySet && !new URLSearchParams(location.search).has("demo");
    $("sample-row").open = !keySet;
    renderTables();
    renderTicket();
    loadSamples();
    if ("speechSynthesis" in window) speechSynthesis.getVoices();
  }

  // Exposed for the voice (slice 3) and picker (slice 4) modules.
  window.ChitChatWaiter = { state, renderTicket, maybeAutoReadback, hideSent, showTranscript, parseTranscript, toast, menu: () => menu, menuById: () => menuById, keySet: () => keySet };
  init();
})();
