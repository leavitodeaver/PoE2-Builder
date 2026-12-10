"use strict";

// (UI3; THE USER 10 Dec: "add in some UI sounds for hovering and selecting. doesn't need to be anything fancy, just
// something simple to let me know the page is responsive and a click actually registered") Quiet sounds made here with
// the browser's WebAudio synth: no sound files, nothing from the game. A soft tick when the pointer reaches something
// you can click, a short two-note blip when you click it, a lower one when a switch turns to Ban or something is
// refused. The speaker button (bottom of the side bar) mutes them; the choice is kept in this browser.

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

  const SHAPES = {
    hover: () => note(1320, 0, 0.035, 0.012),
    select: () => { note(660, 0, 0.06, 0.035, "triangle"); note(990, 0.045, 0.08, 0.03, "triangle"); },
    ban: () => { note(520, 0, 0.06, 0.035, "triangle"); note(350, 0.045, 0.09, 0.03, "triangle"); },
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
