// Talk screen: one mic button. Say an order and it joins the queue with the next number;
// say a command ("fourteen ready", "next") and the phone does it and says the reply aloud.
(() => {
  const { api, esc } = ChitChat;
  const $ = id => document.getElementById(id);
  const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const state = {
    transcript: "",
    language: "",
    source: "voice",
    lines: [],        // {item_id, heard_as, qty, modifiers}
    unmatched: [],    // {heard_as, qty, suggestions}
    corrections: [],
    parser: "",
    ticket: null,     // the parsed order awaiting a tap-to-fix
  };
  let menu = { items: [] };
  let menuById = {};
  let keySet = false;

  function itemName(id) { return menuById[id] ? menuById[id].name.split(" (")[0] : id; }

  // ---------------------------------------------------------------- spoken replies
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
      setTimeout(done, 15000);
      speechSynthesis.speak(u);
    });
  }

  // Everything the phone says goes through here, so it is one voice at a time and the
  // words are always on screen (a kitchen is loud).
  async function say(text, lang) {
    if (!text) return;
    showSaid(text);
    speaking = true;
    $("talk").classList.add("speaking");
    try {
      const r = await api("/api/speak", { method: "POST", body: { text, lang: lang || "en-IN" } });
      if (r instanceof Blob) {
        const audio = new Audio(URL.createObjectURL(r));
        await new Promise(done => { audio.onended = audio.onerror = done; audio.play().catch(done); });
      } else {
        await speakInBrowser(r.text || text, r.lang);
      }
    } catch {
      // Sarvam slow or down: the browser voice still says it, and the writer is on screen.
      await speakInBrowser(text, lang);
    } finally {
      speaking = false;
      $("talk").classList.remove("speaking");
    }
  }

  function showSaid(text) {
    $("said-text").textContent = text;
    $("said").hidden = false;
    const el = $("said");
    el.classList.remove("fresh"); void el.offsetWidth; el.classList.add("fresh");
    setTimeout(() => el.classList.remove("fresh"), 1400);
  }

  // ---------------------------------------------------------------- ticket (tap-to-fix)
  function renderTicket() {
    const has = state.lines.length || state.unmatched.length;
    $("ticket").hidden = !has;
    if (!has) return;
    $("lines").innerHTML = state.lines.map((l, i) => `
      <li class="line" data-i="${i}" style="--i:${i}">
        <div class="line-main">
          <div class="qty" aria-label="Quantity">
            <button type="button" data-act="dec" aria-label="One less">−</button>
            <span class="mono">${l.qty}</span>
            <button type="button" data-act="inc" aria-label="One more">+</button>
          </div>
          <div class="line-name"><strong>${esc(itemName(l.item_id))}</strong></div>
          <button type="button" class="x" data-act="remove" aria-label="Remove ${esc(itemName(l.item_id))}">✕</button>
        </div>
        <div class="mods">
          ${l.modifiers.map((m, j) => `<button type="button" class="chip" data-act="unmod" data-j="${j}" title="Remove">${esc(m)} ✕</button>`).join("")}
        </div>
      </li>`).join("");

    $("unmatched").innerHTML = state.unmatched.map((u, i) => {
      const guess = (u.suggestions || []).find(id => menuById[id]);
      return `
      <li class="line unmatched" data-u="${i}" style="--i:${state.lines.length + i}">
        <div class="line-main">
          <span class="mono qty-static">×${u.qty}</span>
          <button type="button" class="line-name fix" data-act="fix" aria-haspopup="dialog">
            <strong>“${esc(u.heard_as)}”</strong>
            <span class="heard">Not on the menu. Tap to pick the item</span>
          </button>
          ${guess ? `<button type="button" class="guess" data-act="guess" data-id="${esc(guess)}">${esc(itemName(guess))}?</button>` : ""}
          <button type="button" class="x" data-act="drop" aria-label="Remove “${esc(u.heard_as)}”">✕</button>
        </div>
      </li>`;
    }).join("");

    $("corrections").innerHTML = state.corrections.map(c => `<li>↺ ${esc(c)}</li>`).join("");
    const hint = state.unmatched.length
      ? `Fix or remove ${state.unmatched.length} line${state.unmatched.length > 1 ? "s" : ""} before queueing.`
      : "";
    $("action-hint").textContent = hint;
    $("action-hint").className = "small center" + (hint ? " warn" : "");
    $("confirm").disabled = !state.lines.length || !!hint;
  }

  $("lines").addEventListener("click", e => {
    const btn = e.target.closest("[data-act]");
    const li = e.target.closest("[data-i]");
    if (!btn || !li) return;
    const l = state.lines[Number(li.dataset.i)];
    if (btn.dataset.act === "inc") l.qty = Math.min(20, l.qty + 1);
    if (btn.dataset.act === "dec") l.qty = Math.max(1, l.qty - 1);
    if (btn.dataset.act === "remove") state.lines.splice(Number(li.dataset.i), 1);
    if (btn.dataset.act === "unmod") l.modifiers.splice(Number(btn.dataset.j), 1);
    renderTicket();
  });
  $("unmatched").addEventListener("click", e => {
    const li = e.target.closest("[data-u]");
    if (!li) return;
    const i = Number(li.dataset.u);
    if (e.target.closest("[data-act=drop]")) { state.unmatched.splice(i, 1); renderTicket(); return; }
    const g = e.target.closest("[data-act=guess]");
    if (g) { window.ChitChatPicker.pickFor(i, g.dataset.id); return; }
    window.ChitChatPicker.open(i);
  });
  $("add-item").addEventListener("click", () => window.ChitChatPicker.open(null));

  $("confirm").addEventListener("click", async () => {
    $("confirm").disabled = true;
    try {
      const order = await api("/api/orders", {
        method: "POST",
        body: { items: state.lines, transcript: state.transcript, language: state.language, source: state.source },
      });
      clearTicket();
      await say(`Number ${order.order_no}: ${order.items.map(i =>
        `${i.qty} ${(i.name || i.item_id).split(" (")[0].toLowerCase()}`).join(", ")}.`);
    } catch (e) {
      toast((e.data && e.data.detail) || "Couldn't queue that. Try again.", true);
      $("confirm").disabled = false;
    }
  });

  function clearTicket() {
    state.lines = []; state.unmatched = []; state.corrections = []; state.ticket = null;
    renderTicket();
  }

  // ---------------------------------------------------------------- the spoken line
  async function handle(text, source, label) {
    state.transcript = text;
    state.source = source;
    $("transcript-panel").hidden = false;
    $("transcript").textContent = text;
    $("source-tag").hidden = label !== "scripted";
    try {
      const r = await api("/api/say", { method: "POST", body: { text } });
      await applyResult(r);
    } catch (e) {
      toast((e.data && e.data.detail) || "Didn't hear that. Say again.", true);
    }
  }

  async function applyResult(r) {
    if (r.kind === "order") {
      clearTicket();
      await say(r.say);
    } else if (r.kind === "order_fix") {
      const t = r.ticket;
      state.lines = t.items.map(i => ({ item_id: i.item_id, heard_as: i.heard_as, qty: i.qty, modifiers: [...i.modifiers] }));
      state.unmatched = t.unmatched.map(u => ({ ...u }));
      state.corrections = t.corrections;
      state.language = t.language;
      state.parser = t.parser;
      renderTicket();
      $("ticket").scrollIntoView({ behavior: still() ? "auto" : "smooth", block: "nearest" });
      await say(r.say);
    } else if (r.say) {
      // A command, or a question back ("Which number?", "Nothing waiting.").
      clearTicket();
      await say(r.say);
      if (!r.ok && r.kind === "ask_number") $("talk-hint").textContent = "Say the number: “fourteen ready”.";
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
    const audio = $("sample-audio");
    if (s.audio_url) { audio.src = s.audio_url; audio.hidden = false; audio.play().catch(() => {}); }
    else { audio.hidden = true; audio.removeAttribute("src"); }
    await handle(s.transcript, "sample", s.label);
  });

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
    $("talk-hint").textContent = keySet ? "Say an order, or “fourteen ready”."
      : "Key not set, so live voice is off. Replay a sample order below.";
    $("sample-row").hidden = keySet && !new URLSearchParams(location.search).has("demo");
    $("sample-row").open = !keySet;
    if (!$("sample-row").hidden) await loadSamples();
    if ("speechSynthesis" in window) speechSynthesis.getVoices();
  }

  // Exposed for voice.js and picker.js.
  window.ChitChatTalk = {
    state, renderTicket, toast, say, handle, menuById: () => menuById, keySet: () => keySet,
    queueFixed: async () => { $("confirm").click(); },
  };
  init();
})();
