// Waiter screen: pick table → speak (or replay a sample) → edit ticket → read back → confirm.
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
  };
  let menu = { items: [] };
  let menuById = {};
  let keySet = false;

  // ---------------------------------------------------------------- tables
  function renderTables() {
    $("tables").innerHTML = Array.from({ length: 12 }, (_, i) => i + 1).map(n =>
      `<button type="button" role="radio" aria-checked="${state.table === n}" data-table="${n}"
        class="table-btn${state.table === n ? " on" : ""}">${n}</button>`).join("");
    $("table-label").textContent = state.table ? `Table ${state.table}` : "Pick one";
    $("ticket-title").textContent = state.table ? `Table ${state.table}` : "Table –";
  }
  $("tables").addEventListener("click", e => {
    const b = e.target.closest("[data-table]");
    if (!b) return;
    state.table = Number(b.dataset.table);
    renderTables();
    renderActions();
  });

  // ---------------------------------------------------------------- ticket
  function itemName(id) { return menuById[id] ? menuById[id].name : id; }
  function price(id) { return menuById[id] ? menuById[id].price : 0; }
  function total() { return state.lines.reduce((s, l) => s + price(l.item_id) * l.qty, 0); }

  function renderTicket() {
    const has = state.lines.length || state.unmatched.length;
    $("ticket").hidden = !has && !state.transcript;
    $("lines").innerHTML = state.lines.map((l, i) => {
      const item = menuById[l.item_id] || { modifiers: [] };
      const unused = item.modifiers.filter(m => !l.modifiers.includes(m));
      return `<li class="line${l.flag ? " flagged" : ""}" data-i="${i}">
        <div class="line-main">
          <div class="qty" aria-label="Quantity">
            <button type="button" data-act="dec" aria-label="One less">−</button>
            <span class="mono">${l.qty}</span>
            <button type="button" data-act="inc" aria-label="One more">+</button>
          </div>
          <div class="line-name">
            <strong>${esc(itemName(l.item_id))}</strong>
            ${l.heard_as && l.heard_as.toLowerCase() !== itemName(l.item_id).toLowerCase()
              ? `<span class="heard">heard “${esc(l.heard_as)}”</span>` : ""}
          </div>
          <span class="mono line-total">₹${price(l.item_id) * l.qty}</span>
          <button type="button" class="x" data-act="remove" aria-label="Remove ${esc(itemName(l.item_id))}">✕</button>
        </div>
        <div class="mods">
          ${l.modifiers.map((m, j) => `<button type="button" class="chip" data-act="unmod" data-j="${j}" title="Remove">${esc(m)} ✕</button>`).join("")}
          ${unused.length ? `<select data-act="mod" aria-label="Add a note"><option value="">+ note</option>${unused.map(m => `<option>${esc(m)}</option>`).join("")}</select>` : ""}
        </div>
        ${l.flag ? `<div class="flag">⚠ ${esc(l.flag)}</div>` : ""}
      </li>`;
    }).join("");

    $("unmatched").innerHTML = state.unmatched.map((u, i) => `
      <li class="line unmatched" data-u="${i}">
        <div class="line-main">
          <span class="mono qty-static">×${u.qty}</span>
          <div class="line-name">
            <strong>“${esc(u.heard_as)}”</strong>
            <span class="heard">not on the menu. Tap to pick the right item</span>
          </div>
          <button type="button" class="x" data-act="drop" aria-label="Remove">✕</button>
        </div>
      </li>`).join("");

    $("corrections").innerHTML = state.corrections.map(c => `<li>↺ ${esc(c)}</li>`).join("");
    $("total").textContent = `₹${total()}`;
    $("ticket-parser").textContent = state.parser ? `parsed by ${state.parser === "rules" ? "rules (no AI)" : state.parser}` : "";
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
    renderTicket();
  });
  $("lines").addEventListener("change", e => {
    if (e.target.dataset.act !== "mod" || !e.target.value) return;
    const l = state.lines[Number(e.target.closest("[data-i]").dataset.i)];
    l.modifiers.push(e.target.value);
    renderTicket();
  });
  $("unmatched").addEventListener("click", e => {
    const li = e.target.closest("[data-u]");
    if (!li) return;
    const i = Number(li.dataset.u);
    if (e.target.closest("[data-act=drop]")) { state.unmatched.splice(i, 1); renderTicket(); return; }
    if (window.ChitChatPicker) window.ChitChatPicker.open(i);
  });

  function renderActions() {
    const has = state.lines.length > 0;
    $("actions").hidden = !(has || state.unmatched.length);
    let hint = "";
    if (!state.table) hint = "Pick a table first.";
    else if (state.unmatched.length) hint = `Fix or remove ${state.unmatched.length} red line${state.unmatched.length > 1 ? "s" : ""} before sending.`;
    else if (state.lines.some(l => l.flag)) hint = "Check the flagged quantity.";
    $("action-hint").textContent = hint;
    $("action-hint").className = "small center" + (hint ? " warn" : "");
    $("confirm").disabled = !has || !!hint;
    $("readback").disabled = !has;
  }

  // ---------------------------------------------------------------- parse
  async function showTranscript(text, source, label) {
    state.transcript = text;
    state.source = source;
    $("transcript-panel").hidden = false;
    $("transcript").textContent = text;
    $("source-tag").textContent = label;
    $("source-tag").className = "tag " + (label === "scripted" ? "tag-scripted" : "tag-live");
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
      renderTables();
      renderTicket();
    } catch (e) {
      toast("Couldn't read that order. Try again.", true);
      state.lines = [];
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
    const s = await api(`/api/samples/${encodeURIComponent(id)}/replay`, { method: "POST" });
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
    if (!("speechSynthesis" in window)) { toast(text); return; }
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang || "en-IN";
    const voice = speechSynthesis.getVoices().find(v => v.lang === u.lang) ||
                  speechSynthesis.getVoices().find(v => v.lang.startsWith("en"));
    if (voice) u.voice = voice;
    u.rate = 0.95;
    speechSynthesis.speak(u);
  }

  $("readback").addEventListener("click", async () => {
    const order = { table: state.table, items: state.lines, language: state.language };
    $("readback").disabled = true;
    try {
      const r = await api("/api/readback", { method: "POST", body: { order } });
      if (r instanceof Blob) {
        toast("Reading back…");
        const audio = new Audio(URL.createObjectURL(r));
        await audio.play();
      } else {
        speakInBrowser(r.text, r.lang);
        toast(`Reading back: ${r.text}`);
      }
    } catch (e) {
      toast("Readback failed.", true);
    } finally {
      $("readback").disabled = false;
    }
  });

  // ---------------------------------------------------------------- confirm
  $("confirm").addEventListener("click", async () => {
    $("confirm").disabled = true;
    try {
      const order = await api("/api/orders", {
        method: "POST",
        body: { table: state.table, items: state.lines, transcript: state.transcript,
                language: state.language, source: state.source },
      });
      toast(`Sent to kitchen: Table ${order.table}, order #${order.id}`);
      reset();
    } catch (e) {
      toast((e.data && e.data.detail) || "Couldn't send. Try again.", true);
      renderActions();
    }
  });

  function reset() {
    Object.assign(state, { transcript: "", lines: [], unmatched: [], corrections: [], parser: "", language: "" });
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
    $("talk-hint").textContent = keySet
      ? "Hold the button, speak the order, let go."
      : "Live voice needs a key. Replay a sample order below.";
    renderTables();
    renderTicket();
    loadSamples();
    if ("speechSynthesis" in window) speechSynthesis.getVoices();
  }

  // Exposed for the voice (slice 3) and picker (slice 4) modules.
  window.ChitChatWaiter = { state, renderTicket, showTranscript, parseTranscript, toast, menu: () => menu, menuById: () => menuById, keySet: () => keySet };
  init();
})();
