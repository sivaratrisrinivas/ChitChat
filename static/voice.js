// Hold-to-talk: record with MediaRecorder while the button is held, upload, then parse.
(() => {
  const $ = id => document.getElementById(id);
  const btn = $("talk"), label = $("talk-label"), hint = $("talk-hint");
  const MAX_MS = 28000, MIN_MS = 500;   // Sarvam's sync limit is 30 s per clip
  let rec = null, chunks = [], stream = null, startedAt = 0, tick = null, stopTimer = null, busy = false;

  // A ring behind the button breathes with the waiter's voice: proof it is hearing them.
  const ring = btn.querySelector(".level");
  let actx = null, analyser = null, raf = 0, smooth = 0;
  function meter() {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    try {
      actx = actx || new (window.AudioContext || window.webkitAudioContext)();
      if (!analyser) {
        analyser = actx.createAnalyser();
        analyser.fftSize = 512;
        actx.createMediaStreamSource(stream).connect(analyser);
      }
      actx.resume();
    } catch { return; }
    const buf = new Uint8Array(analyser.fftSize);
    const loop = () => {
      analyser.getByteTimeDomainData(buf);
      let sum = 0;
      for (const v of buf) sum += (v - 128) * (v - 128);
      const rms = Math.min(1, Math.sqrt(sum / buf.length) / 40);
      smooth += (rms - smooth) * (rms > smooth ? 0.5 : 0.12);   // fast attack, slow release
      ring.style.transform = `scale(${1.04 + smooth * 0.42})`;
      ring.style.opacity = String(0.25 + smooth * 0.6);
      raf = requestAnimationFrame(loop);
    };
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(loop);
  }
  function unmeter() {
    cancelAnimationFrame(raf);
    smooth = 0;
    ring.style.transform = "";
    ring.style.opacity = "";
  }

  function pickType() {
    const types = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];
    return types.find(t => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || "";
  }
  const ext = t => t.includes("mp4") ? "m4a" : t.includes("ogg") ? "ogg" : "webm";

  function setIdle(text = "Hold to talk") {
    btn.classList.remove("recording", "busy");
    label.textContent = text;
  }

  async function start(e) {
    e.preventDefault();
    if (busy || rec || btn.disabled) return;
    const W = window.ChitChatWaiter;
    if (!W.state.table) { W.toast("Pick a table first."); return; }
    try {
      stream = stream || await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (err) {
      W.toast("Microphone blocked. Allow mic access (and use localhost or https).", true);
      return;
    }
    const type = pickType();
    rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
    chunks = [];
    rec.ondataavailable = ev => ev.data.size && chunks.push(ev.data);
    rec.onstop = upload;
    rec.start();
    if (navigator.vibrate) navigator.vibrate(12);   // a tick under the thumb: recording started
    startedAt = Date.now();
    btn.classList.add("recording");
    meter();
    label.textContent = "Listening… 0s";
    tick = setInterval(() => (label.textContent = `Listening… ${Math.floor((Date.now() - startedAt) / 1000)}s`), 250);
    stopTimer = setTimeout(stop, MAX_MS);
  }

  function stop() {
    if (!rec || rec.state === "inactive") return;
    clearInterval(tick); clearTimeout(stopTimer);
    unmeter();
    if (navigator.vibrate) navigator.vibrate(8);
    rec.stop();
  }

  async function upload() {
    const W = window.ChitChatWaiter;
    const held = Date.now() - startedAt;
    const type = rec.mimeType || "audio/webm";
    rec = null;
    if (held < MIN_MS) { setIdle(); W.toast("Hold the button while you speak."); return; }
    busy = true;
    btn.classList.remove("recording"); btn.classList.add("busy");
    label.textContent = "Reading…";
    const form = new FormData();
    form.append("audio", new Blob(chunks, { type }), `order.${ext(type)}`);
    try {
      const r = await ChitChat.api("/api/transcribe", { method: "POST", body: form });
      // Parse the raw words (not Dictate's cleaned text) so self-corrections stay visible.
      await W.showTranscript(r.transcript, "voice", r.engine || "live");
      await W.parseTranscript();
    } catch (err) {
      W.toast((err.data && err.data.detail) || "Couldn't hear that. Try again.", true);
    } finally {
      busy = false;
      setIdle();
    }
  }

  btn.addEventListener("pointerdown", start);
  ["pointerup", "pointercancel", "pointerleave"].forEach(ev => btn.addEventListener(ev, stop));
  btn.addEventListener("contextmenu", e => e.preventDefault());
  btn.addEventListener("keydown", e => { if ((e.key === " " || e.key === "Enter") && !e.repeat) start(e); });
  btn.addEventListener("keyup", e => { if (e.key === " " || e.key === "Enter") stop(); });

  ChitChat.status().then(s => {
    const ok = s.key_set && navigator.mediaDevices && window.MediaRecorder;
    btn.disabled = !ok;
    if (!s.key_set) label.textContent = "Live voice off";
    if (s.key_set && !ok) hint.textContent = "This browser can't record audio here. Open over https or localhost.";
  });
})();
