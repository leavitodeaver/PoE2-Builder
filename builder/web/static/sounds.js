"use strict";

// (UI3; THE USER 10 Dec: "add in some UI sounds for hovering and selecting. doesn't need to be anything fancy, just
// something simple to let me know the page is responsive and a click actually registered") Quiet sounds made here with
// the browser's WebAudio synth: no sound files, nothing from the game. A soft tick when the pointer reaches something
// you can click, a wooden tap when you click it (THE USER's pick, 10 Dec, from the manager's sound board), a deeper
// tap when a switch turns to Ban or something is refused. The speaker button (bottom of the side bar) mutes them; the choice is kept in this browser.

const Sounds = (() => {
  const KEY = "ui-sounds";
  const CLICKABLE = "button, a[href], select, summary, input[type=checkbox], input[type=radio], .picker-row, .class-card, .asc-pill label, label.check";
  let ctx = null;
  let lastHover = null;
  let lastHoverAt = 0;
  let muted = (() => { try { return localStorage.getItem(KEY) === "off"; } catch { return false; } })();

  function audio() {
    if (!ctx) {
      const AC = globalThis.AudioContext || globalThis.webkitAudioContext;
      if (!AC) return null;
      ctx = new AC();
    }
    if (ctx.state === "suspended") ctx.resume().catch(() => {});
    return ctx;
  }

  /** One soft note: a sine (or triangle) with a quick attack and an exponential fade, at a low volume. */
  function note(freq, start, length, volume, type = "sine") {
    const a = ctx;
    const osc = a.createOscillator();
    const gain = a.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, a.currentTime + start);
    gain.gain.setValueAtTime(0.0001, a.currentTime + start);
    gain.gain.exponentialRampToValueAtTime(volume, a.currentTime + start + 0.006);
    gain.gain.exponentialRampToValueAtTime(0.0001, a.currentTime + start + length);
    osc.connect(gain).connect(a.destination);
    osc.start(a.currentTime + start);
    osc.stop(a.currentTime + start + length + 0.02);
  }

  /** (UI7) A sine whose pitch falls (an exponential sweep): the body of a wooden tap. */
  function sweep(from, to, length, volume) {
    const a = ctx;
    const t = a.currentTime;
    const osc = a.createOscillator();
    const gain = a.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(from, t);
    osc.frequency.exponentialRampToValueAtTime(to, t + length);
    gain.gain.setValueAtTime(0.0001, t);
    gain.gain.exponentialRampToValueAtTime(volume, t + 0.004);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + length);
    osc.connect(gain).connect(a.destination);
    osc.start(t);
    osc.stop(t + length + 0.02);
  }

  let noiseBuffer = null; // (UI7) one short white-noise buffer, made once and reused by every tap
  /** (UI7) A short band-passed noise burst: the click of a wooden tap. */
  function burst(centre, length, volume) {
    const a = ctx;
    const t = a.currentTime;
    if (!noiseBuffer) {
      noiseBuffer = a.createBuffer(1, Math.ceil(a.sampleRate * 0.03), a.sampleRate);
      const data = noiseBuffer.getChannelData(0);
      for (let i = 0; i < data.length; i += 1) data[i] = Math.random() * 2 - 1;
    }
    const source = a.createBufferSource();
    source.buffer = noiseBuffer;
    const band = a.createBiquadFilter();
    band.type = "bandpass";
    band.frequency.setValueAtTime(centre, t);
    band.Q.setValueAtTime(1.2, t);
    const gain = a.createGain();
    gain.gain.setValueAtTime(volume, t);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + length);
    source.connect(band).connect(gain).connect(a.destination);
    source.start(t);
    source.stop(t + length + 0.01);
  }

  const SHAPES = {
    hover: () => note(1320, 0, 0.035, 0.012),
    // (UI7; THE USER: "wooden tap") 420 -> 180 Hz over 70 ms + a 15 ms noise click at 1800 Hz; Ban: the same, deeper
    select: () => { sweep(420, 180, 0.07, 0.05); burst(1800, 0.015, 0.012); },
    ban: () => { sweep(300, 120, 0.09, 0.05); burst(1100, 0.015, 0.010); },
  };

  /** Play a sound; true when one played. */
  function play(kind) {
    if (muted || !SHAPES[kind]) return false;
    // (a page may only start sound after the user's first click or key: before it, hovers are silent)
    if (!ctx && kind === "hover") return false;
    if (!audio()) return false;
    try { SHAPES[kind](); return true; } catch { return false; /* no sound: never break the page */ }
  }

  function onHover(event) {
    const target = event.target?.closest?.(CLICKABLE);
    if (!target || target === lastHover || target.disabled) return;
    lastHover = target;
    const now = Date.now();
    if (now - lastHoverAt < 45) return; // (sweeping across a list: not a buzz)
    if (play("hover")) lastHoverAt = now;
  }

  function onClick(event) {
    const target = event.target?.closest?.(CLICKABLE);
    if (!target || target.disabled || target.id === "sound-toggle") return;
    // (UI8; UIBREAK1 F17) Optimize plays its own one tap once it knows (app.js optimize: select to start, ban refused)
    if (target.id === "optimize") return;
    // a Require / Ban switch about to turn to Ban, or the refused Optimize: the lower blip
    const toBan = target.classList?.contains("rb-toggle") && target.classList.contains("require");
    play(toBan ? "ban" : "select");
  }

  function setMuted(value) {
    muted = value;
    try { localStorage.setItem(KEY, value ? "off" : "on"); } catch { /* private mode */ }
    draw();
    if (!value) play("select");
  }

  function draw() {
    const value = muted;
    const button = document.getElementById("sound-toggle");
    if (button) {
      button.setAttribute("aria-pressed", value ? "true" : "false");
      const icon = button.querySelector(".rail-icon");
      const label = button.querySelector(".rail-label");
      if (icon) icon.textContent = value ? "🔇" : "🔊";
      if (label) label.textContent = value ? "Sounds off" : "Sounds on";
      button.title = value ? "UI sounds are off: click to turn them on" : "UI sounds are on: click to mute them";
    }
  }

  document.addEventListener("pointerover", onHover, true);
  document.addEventListener("click", onClick, true);
  document.getElementById("sound-toggle")?.addEventListener("click", () => setMuted(!muted));
  draw();
  return { play, setMuted, get muted() { return muted; } };
})();
globalThis.Sounds = Sounds; // (a top-level const is not a property of globalThis: app.js reads globalThis.Sounds)
