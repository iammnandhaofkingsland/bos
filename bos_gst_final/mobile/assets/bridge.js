/* BOS phone-app bridge. Injected by the Flutter shell (lib/shell/web_shell.dart) into the BOS web app.
 *
 * The web app is written for a browser: it listens with the Web Speech API and speaks with speechSynthesis.
 * Android's WebView has neither, so this file provides both on top of the phone's own recogniser and voice
 * (speech_to_text and flutter_tts on the Dart side). It also exposes window.BOSNative, which the Payments
 * screen uses to switch on reading of UPI SMS and merchant-app alerts (Android only).
 * Messages go to Dart through the BOSNativeChannel JavaScript channel; Dart answers by calling the __bos* hooks. */
(function () {
  if (window.__bosBridge) return;
  window.__bosBridge = true;
  const post = (m) => { try { BOSNativeChannel.postMessage(JSON.stringify(m)); } catch (e) { console.error("BOS bridge", e); } };
  let seq = 1;
  const waiting = new Map();
  const ask = (m) => new Promise((resolve) => { const id = seq++; waiting.set(id, resolve); post({ ...m, id }); });
  window.__bosReply = (id, value) => { const f = waiting.get(id); if (f) { waiting.delete(id); f(value); } };

  /* ---------------- state from the phone ---------------- */
  let state = { platform: "unknown", capture: false };
  window.__bosState = (s) => { state = s || state; window.dispatchEvent(new Event("bosnative")); };
  window.BOSNative = {
    capabilities: () => JSON.stringify(state),
    link: (url) => ask({ t: "pay.link", url }).then((s) => (state = s || state)),
    setCapture: (kind, on, words) => ask({ t: "pay.capture", kind, on: !!on, words: words || {} }).then((s) => (state = s || state)),
    unlink: () => ask({ t: "pay.unlink" }).then((s) => (state = s || state)),
    open: (url) => post({ t: "open", url }),
  };

  /* ---------------- links that should leave the app (WhatsApp, maps, the API docs) ---------------- */
  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest("a[href]");
    if (!a) return;
    const external = a.target === "_blank" || !a.href.startsWith(location.origin);
    if (external) { e.preventDefault(); post({ t: "open", url: a.href }); }
  }, true);

  /* ---------------- speech in: a SpeechRecognition the web app already knows how to use ---------------- */
  const live = new Map();
  class NativeRecognition {
    constructor() { this.lang = "en-IN"; this.continuous = false; this.interimResults = true; this.maxAlternatives = 1; this._id = 0; this._ended = false; }
    start() { this._id = seq++; live.set(this._id, this); post({ t: "stt.start", sid: this._id, lang: this.lang }); }
    stop() { post({ t: "stt.stop", sid: this._id }); }
    abort() { post({ t: "stt.abort", sid: this._id }); }
  }
  window.__bosSR = (sid, ev) => {
    const r = live.get(sid);
    if (!r) return;
    if (ev.type === "result") {
      const alt = { transcript: ev.text || "", confidence: ev.confidence ?? 0.9 };
      const res = [alt]; res.isFinal = !!ev.final;
      r.onresult && r.onresult({ results: [res], resultIndex: 0 });
    } else if (ev.type === "error") {
      r.onerror && r.onerror({ error: ev.error || "aborted" });
    } else if (ev.type === "end" && !r._ended) {
      r._ended = true; live.delete(sid);
      r.onend && r.onend();
    }
  };
  window.SpeechRecognition = NativeRecognition;
  window.webkitSpeechRecognition = NativeRecognition;

  /* ---------------- speech out: speechSynthesis on top of the phone's voice ---------------- */
  let voices = [];
  window.__bosVoices = (list) => {
    voices = (list || []).map((l) => ({ name: "Phone voice " + l, lang: l, localService: true, default: false, voiceURI: "bos:" + l }));
    const s = window.speechSynthesis; s.onvoiceschanged && s.onvoiceschanged();
  };
  class Utterance {
    constructor(text) { this.text = text || ""; this.lang = "en-IN"; this.voice = null; this.rate = 1; this.pitch = 1; this.volume = 1; }
    addEventListener(type, fn) { this["on" + type] = fn; }
  }
  const spoken = new Map(), queue = [];
  let current = null;
  const next = () => {
    if (current || !queue.length) return;
    current = queue.shift();
    const id = seq++; spoken.set(id, current);
    synth.speaking = true;
    post({ t: "tts.speak", tid: id, text: current.text, lang: (current.voice && current.voice.lang) || current.lang, rate: current.rate || 1 });
  };
  window.__bosTTS = (tid, type) => {
    const u = spoken.get(tid);
    if (!u) return;
    if (type === "start") { u.onstart && u.onstart({}); return; }
    spoken.delete(tid);
    if (u === current) current = null;
    synth.speaking = !!current || queue.length > 0;
    (type === "error" ? u.onerror : u.onend)?.call(u, { error: "synthesis-failed" });
    next();
  };
  const synth = {
    speaking: false, pending: false, paused: false, onvoiceschanged: null,
    getVoices: () => voices,
    speak: (u) => { queue.push(u); next(); },
    cancel: () => { queue.length = 0; if (current) post({ t: "tts.stop" }); },
    pause: () => {}, resume: () => {},
    addEventListener: (type, fn) => { if (type === "voiceschanged") synth.onvoiceschanged = fn; },
  };
  try { Object.defineProperty(window, "speechSynthesis", { value: synth, configurable: true }); } catch (e) { window.speechSynthesis = synth; }
  window.SpeechSynthesisUtterance = Utterance;

  post({ t: "ready" });
})();
