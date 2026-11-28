// Tap-to-fix picker: turn a red "not on the menu" line into a real menu item,
// or add an item the speech missed. Opens as a bottom sheet over the ticket.
(() => {
  const { esc } = ChitChat;
  const $ = id => document.getElementById(id);
  const sheet = $("picker");
  const search = $("picker-search");
  const CAT_LABELS = {
    dosa: "Dosa", idli_vada: "Idli & vada", bath: "Bath", rice: "Rice",
    meals: "Meals", beverages: "Drinks", sweets_snacks: "Sweets & snacks",
  };

  let target = null;      // index into state.unmatched, or null when adding a new item
  let category = "";      // "" = all

  const W = () => window.ChitChatWaiter;
  const items = () => W().menu().items;

  // Same normalisation on both sides, so "masal dose" finds "Masala Dosa" through sounds_like.
  const norm = s => String(s || "").toLowerCase().normalize("NFKD").replace(/[^\p{L}\p{N} ]/gu, " ").replace(/\s+/g, " ").trim();
  const haystack = it => norm([it.name, it.id.replace(/_/g, " "), ...(it.sounds_like || [])].join(" "));

  function matches(it, q) {
    if (category && it.category !== category) return false;
    if (!q) return true;
    const h = haystack(it);
    return q.split(" ").every(word => h.includes(word));
  }

  function renderCats() {
    const cats = [...new Set(items().map(i => i.category))];
    $("picker-cats").innerHTML = ["", ...cats].map(c =>
      `<button type="button" class="cat${c === category ? " on" : ""}" data-cat="${esc(c)}"
        aria-pressed="${c === category}">${esc(c ? (CAT_LABELS[c] || c) : "All")}</button>`).join("");
  }

  function itemButton(it) {
    return `<li><button type="button" class="pick" data-id="${esc(it.id)}">
      <span>${esc(it.name)}</span><span class="mono muted">₹${it.price}</span></button></li>`;
  }

  function renderList() {
    const q = norm(search.value);
    const found = items().filter(it => matches(it, q));
    $("picker-list").innerHTML = found.length
      ? found.map(itemButton).join("")
      : `<li class="empty small">No menu item matches “${esc(search.value)}”.</li>`;
  }

  function renderSuggestions(u) {
    const byId = W().menuById();
    const ids = (u && u.suggestions || []).filter(id => byId[id]);
    $("picker-suggest").hidden = !ids.length;
    $("picker-suggest-list").innerHTML = ids.map(id => itemButton(byId[id])).join("");
  }

  function open(i) {
    const u = i == null ? null : W().state.unmatched[i];
    target = u ? i : null;
    category = "";
    search.value = "";
    $("picker-title").innerHTML = u
      ? `Heard <strong>“${esc(u.heard_as)}”</strong> ×${u.qty}. Which item is it?`
      : "Add an item";
    renderSuggestions(u);
    renderCats();
    renderList();
    sheet.showModal();
    // Don't pop the phone keyboard over the suggestions; focus search only on wide screens.
    if (matchMedia("(min-width: 700px)").matches) search.focus();
  }

  function pick(itemId) {
    const { state, renderTicket, toast, menuById } = W();
    const u = target == null ? null : state.unmatched[target];
    const qty = u ? u.qty : 1;
    // Same item already on the ticket with no notes: add to it instead of a second line.
    const same = state.lines.find(l => l.item_id === itemId && !l.modifiers.length && !l.flag);
    if (same) same.qty = Math.min(20, same.qty + qty);
    else state.lines.push({ item_id: itemId, heard_as: u ? u.heard_as : "", qty, modifiers: [], fixed: true });
    if (u) state.unmatched.splice(target, 1);
    state.readBack = false;
    sheet.close();
    renderTicket();
    W().maybeAutoReadback();
    const name = menuById()[itemId].name;
    toast(u ? `“${u.heard_as}” is now ${name} ×${qty}` : `Added ${name}`);
  }

  $("picker-cats").addEventListener("click", e => {
    const b = e.target.closest("[data-cat]");
    if (!b) return;
    category = b.dataset.cat;
    renderCats();
    renderList();
  });
  search.addEventListener("input", renderList);
  sheet.addEventListener("click", e => {
    const b = e.target.closest("[data-id]");
    if (b) { pick(b.dataset.id); return; }
    if (e.target.closest("[data-close]") || e.target === sheet) sheet.close();   // backdrop tap closes
  });
  search.addEventListener("keydown", e => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    const first = $("picker-list").querySelector("[data-id]");
    if (first) pick(first.dataset.id);
  });

  // One-tap fix from the red line itself: take the best guess without opening the sheet.
  function pickFor(i, itemId) { target = i; pick(itemId); }
  window.ChitChatPicker = { open, pickFor };
})();
