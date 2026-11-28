// Shared helpers for every ChitChat page.
const ChitChat = (() => {
  const LOGO = `<svg viewBox="0 0 64 64" aria-hidden="true">
    <path d="M8 6h48a4 4 0 0 1 4 4v30l-4 4-4-4-4 4-4-4-4 4-4-4-4 4-4-4-4 4-4-4-4 4-4-4V10a4 4 0 0 1 4-4Z" fill="#ffffff" stroke="#3b2a20" stroke-width="2.5" stroke-linejoin="round"/>
    <path d="M16 44l-4 14 14-10" fill="#ffffff" stroke="#3b2a20" stroke-width="2.5" stroke-linejoin="round"/>
    <path d="M16 18h32M16 26h24M16 34h14" stroke="#0b6670" stroke-width="3" stroke-linecap="round"/>
  </svg>`;

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      headers: opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {},
      ...opts,
      body: opts.body && !(opts.body instanceof FormData) && typeof opts.body !== "string"
        ? JSON.stringify(opts.body) : opts.body,
    });
    const isJson = (res.headers.get("content-type") || "").includes("application/json");
    const data = isJson ? await res.json() : await res.blob();
    if (data instanceof Blob) data.headers = res.headers;   // e.g. X-Readback-Text on audio
    if (!res.ok) { const err = new Error((data && data.error) || res.statusText); err.data = data; err.status = res.status; throw err; }
    return data;
  }

  let statusCache = null;
  async function status() {
    if (!statusCache) {
      try { statusCache = await api("/api/status"); }
      catch { statusCache = { key_set: false, mode: "sample" }; }
    }
    return statusCache;
  }

  async function initChrome() {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.querySelectorAll("[data-logo]").forEach(el => {
      el.innerHTML = still ? LOGO
        : `<video class="logo-video" src="/static/brand/chitchat-loop.mp4?v=r7" autoplay muted loop playsinline
             aria-hidden="true" disablepictureinpicture></video>`;
      const v = el.querySelector("video");
      if (v) v.addEventListener("error", () => (el.innerHTML = LOGO), { once: true });
    });
    // The hero loop autoplays unless the visitor asked for reduced motion; either way one
    // button plays or pauses it (a loop longer than 5 s needs a pause control, WCAG 2.2.2).
    document.querySelectorAll(".hero-art").forEach(fig => {
      const v = fig.querySelector("video"), b = fig.querySelector(".hero-toggle");
      if (!v || !b) return;
      const sync = () => {
        const playing = !v.paused;
        b.dataset.state = playing ? "playing" : "paused";
        b.setAttribute("aria-label", playing ? "Pause the animation" : "Play the animation");
      };
      v.addEventListener("play", sync); v.addEventListener("pause", sync);
      b.addEventListener("click", () => (v.paused ? v.play().catch(() => {}) : v.pause()));
      if (!still) { v.autoplay = true; v.play().catch(() => {}); }
      sync();
    });
    const s = await status();
    const banner = document.getElementById("key-banner");
    if (banner && !s.key_set) banner.classList.add("show");
    return s;
  }

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  return { api, status, initChrome, esc, LOGO };
})();
