// UI1 render check (tests/test_ui1.py runs it): art.js, tooltip.js and app.js loaded as a browser loads classic scripts
// (one shared global scope, in the page's order), then renderResult on a fixture result. Prints one JSON line: what
// the rendered result holds (icons, hover-card targets by kind). A minimal fake DOM: no browser, no window.
// Usage: node ui1_render_check.mjs <static dir> <fixture.json>
import * as fs from 'node:fs';
import * as path from 'node:path';
import vm from 'node:vm';

class Node_ {
  constructor() { this.childNodes = []; this.parentNode = null; }
  get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === doc.body || n === doc; }
  _adopt(child) {
    if (child instanceof Frag) { const kids = [...child.childNodes]; kids.forEach((k) => this._adopt(k)); return []; }
    if (child.parentNode) child.parentNode.childNodes.splice(child.parentNode.childNodes.indexOf(child), 1);
    child.parentNode = this; return [child];
  }
  append(...kids) { for (const k of kids) { const c = typeof k === 'string' ? new Text(k) : k; if (c instanceof Frag) { for (const x of [...c.childNodes]) this.append(x); } else { this._adopt(c); this.childNodes.push(c); } } }
  prepend(...kids) { const old = this.childNodes; this.childNodes = []; this.append(...kids); for (const o of old) this.childNodes.push(o); }
  replaceChildren(...kids) { for (const c of this.childNodes) c.parentNode = null; this.childNodes = []; this.append(...kids); }
  replaceWith(...kids) { const p = this.parentNode; if (!p) return; const i = p.childNodes.indexOf(this); const holder = new Frag(); holder.append(...kids); const nodes = [...holder.childNodes]; nodes.forEach((n) => { n.parentNode = p; }); p.childNodes.splice(i, 1, ...nodes); this.parentNode = null; }
  after(...kids) { const p = this.parentNode; const i = p.childNodes.indexOf(this); const holder = new Frag(); holder.append(...kids); const nodes = [...holder.childNodes]; nodes.forEach((n) => { n.parentNode = p; }); p.childNodes.splice(i + 1, 0, ...nodes); }
  remove() { if (this.parentNode) { this.parentNode.childNodes.splice(this.parentNode.childNodes.indexOf(this), 1); this.parentNode = null; } }
  get children() { return this.childNodes.filter((c) => c instanceof El); }
  get textContent() { return this.childNodes.map((c) => c.textContent).join(''); }
  set textContent(v) { this.replaceChildren(String(v)); }
  get parentElement() { return this.parentNode instanceof El ? this.parentNode : null; }
}
class Text extends Node_ { constructor(v) { super(); this.nodeValue = String(v); this.nodeType = 3; } get textContent() { return this.nodeValue; } }
class Frag extends Node_ { constructor() { super(); this.nodeType = 11; } }
function matches(elm, sel) {
  return sel.split(',').map((s) => s.trim()).some((s) => {
    if (s === '*') return true;
    if (s.startsWith('.')) return elm.classList.contains(s.slice(1));
    if (s.startsWith('[')) return elm.hasAttribute(s.slice(1, -1).split('=')[0]);
    if (s.startsWith('#')) return elm.getAttribute('id') === s.slice(1);
    return elm.tagName.toLowerCase() === s.toLowerCase();
  });
}
class El extends Node_ {
  constructor(tag) {
    super(); this.tagName = tag.toUpperCase(); this.nodeType = 1; this.attrs = {}; this.hidden = false; this.style = { setProperty() {} };
    const self = this;
    this.dataset = new Proxy({}, { get: (_, k) => self.attrs[`data-${String(k).replace(/[A-Z]/g, (m) => '-' + m.toLowerCase())}`], set: (_, k, v) => { self.attrs[`data-${String(k).replace(/[A-Z]/g, (m) => '-' + m.toLowerCase())}`] = String(v); return true; } });
    this.classList = { add: (...c) => { const s = new Set(self.className.split(' ').filter(Boolean)); c.forEach((x) => s.add(x)); self.className = [...s].join(' '); },
      remove: (...c) => { self.className = self.className.split(' ').filter((x) => x && !c.includes(x)).join(' '); },
      toggle: (c, on) => { const has = self.classList.contains(c); if (on ?? !has) self.classList.add(c); else self.classList.remove(c); },
      contains: (c) => self.className.split(' ').includes(c) };
  }
  get className() { return this.attrs.class || ''; } set className(v) { this.attrs.class = v; }
  get id() { return this.attrs.id || ''; } set id(v) { this.attrs.id = v; }
  setAttribute(k, v) { this.attrs[k] = String(v); } getAttribute(k) { return this.attrs[k] ?? null; }
  hasAttribute(k) { return k in this.attrs; } removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(type, fn) { (this.on ??= {})[type] = [...(this.on[type] || []), fn]; }
  dispatchEvent(ev) { for (const fn of this.on?.[ev.type] || []) { if (ev.stopped) break; fn(ev); } return true; }
  // (UI2) fire an event at this element and its ancestors, as a browser bubbles it
  fire(type, extra = {}) { const ev = { type, target: this, preventDefault() { this.defaultPrevented = true; }, stopPropagation() { this.stopped = true; }, stopImmediatePropagation() { this.stopped = true; }, ...extra }; for (let n = this; n instanceof El && !ev.stopped; n = n.parentNode) n.dispatchEvent(ev); return ev; }
  blur() { this.blurred = (this.blurred || 0) + 1; }
  scrollIntoView() {} focus() {} getBoundingClientRect() { return { left: 0, right: 0, top: 0, bottom: 0 }; }
  closest(sel) { let n = this; while (n instanceof El) { if (matches(n, sel)) return n; n = n.parentNode; } return null; }
  querySelectorAll(sel) { const out = []; const walk = (n) => { for (const c of n.children) { if (matches(c, sel)) out.push(c); walk(c); } }; walk(this); return out; }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  set value(v) { this._value = v; } get value() { return this._value ?? ''; }
}
const doc = new El('#document');
doc.body = new El('body'); doc.body.parentNode = doc;
const byId = {};
doc.createElement = (t) => new El(t);
doc.createTextNode = (t) => new Text(t);
doc.createDocumentFragment = () => new Frag();
doc.getElementById = (id) => (byId[id] ??= (() => { const e = new El('div'); e.id = id; doc.body.append(e); return e; })());
doc.querySelector = () => new El('main');
const docHandlers = {};
doc.addEventListener = (type, fn) => { (docHandlers[type] ??= []).push(fn); };
doc.dispatchEvent = () => true;
doc.fonts = { add() {} };
doc.documentElement = new El('html');
doc.createTreeWalker = (root, _show, filter) => {
  const nodes = [];
  const walk = (n) => { for (const c of n.childNodes) { if (c instanceof Text) { if (!filter || filter.acceptNode(c) === 1) nodes.push(c); } else walk(c); } };
  walk(root);
  let i = -1;
  return { get currentNode() { return nodes[i]; }, nextNode() { i += 1; return i < nodes.length ? nodes[i] : null; } };
};
const store = () => { const m = {}; return { getItem: (k) => m[k] ?? null, setItem: (k, v) => { m[k] = String(v); } }; };
const [dir, fixtureFile] = process.argv.slice(2);
const fixture = JSON.parse(fs.readFileSync(fixtureFile, 'utf-8'));
const requests = [];
// The server's answers the scripts ask for: the art index (fixture.art) and nothing else
const fetchStub = (url) => {
  requests.push(String(url));
  const body = String(url).startsWith('/api/art') ? fixture.art : String(url) === '/api/lore/keywords' ? fixture.keywords : null;
  return Promise.resolve({ ok: body != null, json: () => Promise.resolve(body ?? {}) });
};
// (UI3) a fake WebAudio: counts the notes sounds.js plays
const audioLog = { notes: 0, contexts: 0, sweeps: [], bands: [], buffers: 0 };
class FakeAudioContext {
  constructor() { audioLog.contexts += 1; this.state = 'running'; this.currentTime = 0; this.destination = {}; }
  resume() { return Promise.resolve(); }
  createOscillator() {
    let from = null;
    return { type: '', frequency: { setValueAtTime(v) { from = v; }, exponentialRampToValueAtTime(v) { audioLog.sweeps.push([from, v]); } },
      connect: (g) => g, start() { audioLog.notes += 1; }, stop() {} };
  }
  createGain() { return { gain: { setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect: (d) => d }; }
  // (UI7) the wooden tap's noise burst: one buffer made once, a band-pass filter, a buffer source per tap
  get sampleRate() { return 48000; }
  createBuffer(_channels, length) { audioLog.buffers += 1; const data = new Float32Array(length); return { getChannelData: () => data }; }
  createBufferSource() { return { buffer: null, connect: (f) => f, start() { audioLog.notes += 1; }, stop() {} }; }
  createBiquadFilter() { return { type: '', frequency: { setValueAtTime(v) { audioLog.bands.push(v); } }, Q: { setValueAtTime() {} }, connect: (g) => g }; }
}
const context = {
  AudioContext: FakeAudioContext,
  document: doc, console, Node: Node_, NodeFilter: { SHOW_TEXT: 4, FILTER_ACCEPT: 1, FILTER_REJECT: 2 },
  fetch: fetchStub, localStorage: store(), sessionStorage: store(), navigator: { clipboard: {} },
  setTimeout: () => 0, clearTimeout: () => {}, structuredClone, CustomEvent: class {},
  Event: class { constructor(type) { this.type = type; } preventDefault() { this.defaultPrevented = true; } stopImmediatePropagation() { this.stopped = true; } },
  window: { addEventListener() {} }, addEventListener() {}, location: { hash: '' }, confirm: () => false, matchMedia: () => ({ matches: false }),
  innerWidth: 1200, innerHeight: 800, scrollX: 0, scrollY: 0,
  Date, Math, JSON, Promise, Set, Map, Object, Array, String, Number, RegExp, Error, encodeURIComponent, decodeURIComponent,
};
context.globalThis = context;
vm.createContext(context);
for (const name of ['sounds.js', 'art.js', 'tooltip.js', 'match.js', 'picker.js', 'app.js']) {
  vm.runInContext(fs.readFileSync(path.join(dir, name), 'utf-8'), context, { filename: name });
}
await vm.runInContext('Art.ready', context);
context.renderResult(fixture.result);
for (let i = 0; i < 20; i += 1) await new Promise((resolve) => setImmediate(resolve)); // keywordize's fetch settles
const out = doc.getElementById('run-result');
const tips = out.querySelectorAll('[data-tip]').map((e) => e.getAttribute('data-tip'));
const icons = out.querySelectorAll('img').map((e) => e.src ?? e.getAttribute('src'));
// (UI8) the page checks up to the sounds' own check run with no sound module in reach (an Enter pick taps since F17, a
// key press being a user gesture): the sounds check below starts on a page with no gesture yet
const soundsModule = context.Sounds;
context.Sounds = undefined;
// (UI2) the searchable dropdown: opens on focus with the whole list, typing narrows it, a click adds at once, arrows +
// Enter add from the keyboard, a single-choice field keeps the name
const picked = [];
const names = Array.from({ length: 300 }, (_, i) => `Gem ${String(i).padStart(3, '0')}`).concat(['Fireball', 'Firestorm']);
const picker = context.Picker.attach(null, { items: () => names.map((name) => ({ name })), kind: 'gem',
  exclude: () => new Set(picked), onPick: (name) => picked.push(name) });
doc.body.append(picker.wrap);
const rows = () => picker.wrap.querySelectorAll('.picker-row');
const panel = picker.wrap.querySelector('.picker-panel');
picker.input.fire('focus');
const pickerOut = { openOnFocus: !panel.hidden, firstPage: rows().length, count: picker.wrap.querySelector('.picker-count').textContent };
picker.input.value = 'fire';
picker.input.fire('input');
pickerOut.filtered = rows().map((r) => r.textContent);
pickerOut.rowTips = rows().map((r) => r.querySelector('[data-tip]')?.getAttribute('data-tip'));
rows()[1].querySelector('.thing').fire('click');
pickerOut.afterClick = { picked: [...picked], closed: panel.hidden, cleared: picker.input.value === '' };
picker.input.fire('keydown', { key: 'ArrowDown' });
picker.input.fire('keydown', { key: 'ArrowDown' });
picker.input.fire('keydown', { key: 'Enter' });
pickerOut.afterKeys = [...picked];
const single = context.Picker.attach(null, { items: () => names.map((name) => ({ name })), single: true });
single.input.fire('focus');
single.wrap.querySelectorAll('.picker-row')[2].fire('click');
pickerOut.single = single.input.value;
// (UI2, the manager's review 10 Dec 10:04) (1) a click on a row closes the list, stops the click there (a <label> around
// the field would pass it on and open the list again) and lets go of the field; (2) only an entry is ever taken
const pageSaw = [];
const main = context.Picker.attach(null, { items: () => names.map((name) => ({ name })), single: true,
  onPick: (name) => pageSaw.push(`pick ${name}`) });
doc.body.append(main.wrap);
main.input.addEventListener('change', () => pageSaw.push(`change ${main.input.value}`));
const mainPanel = main.wrap.querySelector('.picker-panel');
const flagText = (p) => { const f = p.wrap.querySelector('.picker-flag'); return f.hidden ? '' : f.textContent; };
main.input.fire('focus');
const click = main.wrap.querySelectorAll('.picker-row')[0].fire('click');
const fix = { clickStopped: !!click.defaultPrevented, closedAfterClick: mainPanel.hidden, letGo: main.input.blurred === 1,
  value: main.input.value };
main.input.value = 'fireball';  // typed, exactly an entry (another case), then leaving the field
main.input.fire('input');
main.input.fire('change', { isTrusted: true });
fix.typedExact = main.input.value;
main.input.value = 'Fireballspell echo';  // typed, no entry
main.input.fire('input');
main.input.fire('change', { isTrusted: true });
fix.typedJunk = { value: main.input.value, flag: flagText(main) };
main.input.value = 'Fireballspell echo';  // the same, with Enter
main.input.fire('input');
main.input.fire('keydown', { key: 'Enter' });
fix.enterJunk = main.input.value;
main.input.value = 'nonsense';  // a saved request's free text, loaded by the page
main.settle();
fix.settled = { value: main.input.value, flag: flagText(main) };
main.input.value = 'Gem 007';
main.settle();
fix.settledValid = main.input.value;
fix.pageSaw = pageSaw;
// the same in a list field (Require / Ban, a support slot): an exact name is added, anything else isn't
const multiPicked = [];
const multi = context.Picker.attach(null, { items: () => names.map((name) => ({ name })), onPick: (name) => multiPicked.push(name) });
doc.body.append(multi.wrap);
multi.input.fire('focus');
multi.wrap.querySelectorAll('.picker-row')[3].fire('click');
fix.multiLetGo = multi.input.blurred === 1;
multi.input.value = 'gem 010';
multi.input.fire('input');
multi.input.fire('change', { isTrusted: true });
multi.input.value = 'GEM 011';
multi.input.fire('input');
multi.input.fire('keydown', { key: 'Enter' });
multi.input.value = 'zzz';
multi.input.fire('input');
multi.input.fire('keydown', { key: 'Enter' });
fix.multi = { picked: multiPicked, left: multi.input.value, flag: flagText(multi) };
pickerOut.fix = fix;
// (UI2) skill cards: the main skill and each required skill with support_slots slots; a pinned support fills one and
// goes out as request.skill_supports; a removed skill takes its pins with it
const cards = vm.runInContext(`(() => {
  options = { support_slots: 5, lists: { supports: ["Chain I", "Pierce I"], skills: ["Arc", "Spark"] }, unobtainable: {}, preview_lists: {} };
  document.getElementById("main_skill").value = "Arc";
  choices.require.skills = ["Spark", "Arc"];
  skillPins = { Arc: ["Chain I"], Ghost: ["Pierce I"] };
  drawSkillCards();
  const holder = document.getElementById("chips-require-skills");
  const out = { cards: holder.querySelectorAll(".skill-pin-card").length, main: holder.querySelectorAll(".skill-pin-card").filter((x) => x.classList.contains("main")).length,
    slots: holder.querySelectorAll(".slots").flatMap((x) => x.querySelectorAll(".slot")).length, filled: holder.querySelectorAll(".slot").filter((x) => x.classList.contains("filled")).map((x) => x.textContent),
    pins: JSON.stringify(readPins()) };
  skillPins.Spark = ["Pierce I"];
  choices.require.skills = ["Arc"];
  drawSkillCards();
  out.afterRemove = JSON.stringify(readPins());
  return out;
})()`, context);
// (UI3) the Require / Ban switch on every entry, the 'owned' box under it on what the search prices, the class card
// clicked again unselects the class
const ui3 = vm.runInContext(`(() => {
  options = { support_slots: 5, lists: { supports: ["Chain I", "Rakiata's Flow"], skills: ["Arc", "Spark"], uniques: ["Ring Of Tests"],
    passives: [], item_classes: ["Shield"], augments: ["Iron Rune"], mechanics: [] }, unobtainable: {}, preview_lists: {},
    priced_gems: ["Rakiata's Flow"], enums: { damage: [] }, classes: { Sorceress: ["Stormweaver"], Warrior: ["Titan"] } };
  document.getElementById("main_skill").value = "Arc";
  choices = emptyChoices();
  choices.require.uniques = ["Ring Of Tests"];
  choices.require.item_classes = ["Shield"];
  choices.require.augments = ["Iron Rune"];
  choices.require.skills = ["Spark"];
  skillPins = { Arc: ["Rakiata's Flow", "Chain I"] };
  renderChoices();
  const chipOf = (mode, key, name) => document.getElementById("chips-" + mode + "-" + key).querySelectorAll(".chip")
    .find((c) => c.textContent.includes(name));
  const out = {};
  const ring = chipOf("require", "uniques", "Ring Of Tests");
  out.ringHasToggle = !!ring.querySelector(".rb-toggle");
  out.ringOwnBox = !!ring.querySelector(".own");
  out.shieldOwnBox = !!chipOf("require", "item_classes", "Shield").querySelector(".own");
  ring.querySelector(".own").querySelector("input").checked = true;
  ring.querySelector(".own").querySelector("input").fire("change");
  chipOf("require", "augments", "Iron Rune").querySelector("input").checked = true;
  chipOf("require", "augments", "Iron Rune").querySelector("input").fire("change");
  const slots = document.getElementById("chips-require-skills").querySelectorAll(".slot").filter((x) => x.classList.contains("filled"));
  out.pinOwnBoxes = slots.map((x) => !!x.querySelector(".own"));
  slots[0].querySelector("input").checked = true;
  slots[0].querySelector("input").fire("change");
  const form1 = readForm();
  out.owned1 = { uniques: form1.owned_uniques, gems: form1.owned_gems, augments: form1.owned_augments };
  chipOf("require", "item_classes", "Shield").querySelector(".rb-toggle").fire("click");
  out.shieldBanned = { require: [...choices.require.item_classes], forbid: [...choices.forbid.item_classes],
    chip: !!chipOf("forbid", "item_classes", "Shield")?.querySelector(".rb-toggle") };
  chipOf("forbid", "item_classes", "Shield").querySelector(".rb-toggle").fire("click");
  out.shieldBack = [...choices.require.item_classes];
  // a required skill's card switched to Ban; a pinned support switched to Ban (out of the slot, banned for the build)
  const spark = document.getElementById("chips-require-skills").querySelectorAll(".skill-pin-card")[1];
  spark.querySelector(".rb-toggle").fire("click");
  out.sparkBanned = { require: [...choices.require.skills], forbid: [...choices.forbid.skills] };
  out.mainCardToggle = !!document.getElementById("chips-require-skills").querySelectorAll(".skill-pin-card")[0]
    .querySelector(".skill-pin-head").querySelector(".rb-toggle");
  const chain = document.getElementById("chips-require-skills").querySelectorAll(".slot").find((x) => x.textContent.includes("Chain I"));
  chain.querySelector(".rb-toggle").fire("click");
  out.chainBanned = { pins: JSON.stringify(readPins()), forbid: [...choices.forbid.supports],
    bans: JSON.stringify(readForm().skill_banned_supports),
    label: document.getElementById("chips-require-skills").querySelectorAll(".card-bans")[0].textContent };
  // owned on a unique switched to Ban: no longer sent as owned
  chipOf("require", "uniques", "Ring Of Tests").querySelector(".rb-toggle").fire("click");
  out.owned2 = readForm().owned_uniques;
  // the class cards: a click picks the class, a click on the chosen one unselects it
  document.getElementById("class_name").value = "";
  renderClassCards();
  const card = () => document.getElementById("class-cards").querySelectorAll(".class-card").find((c) => c.textContent.includes("Sorceress"));
  card().fire("click");
  out.classPicked = document.getElementById("class_name").value;
  renderClassCards();
  card().fire("click");
  out.classAgain = document.getElementById("class_name").value;
  // (UI3, items 3-5) the problems box beside Optimize; a full slot's other uniques not offered; an older request's
  // Weapons fields moved into today's rows; the Martyr / Olroth's Boon boxes
  showProblems([{ level: "error", field: "rules.ci_life", message: "X can't" }, { level: "warning", field: "rules.buttons", message: "Y maybe" },
    { level: "warning", field: "floors", message: "not a rule" }]);
  const box = document.getElementById("request-problems");
  out.problems = { shown: !box.hidden, items: box.querySelectorAll("li").map((l) => l.textContent),
    blocked: document.getElementById("optimize").classList.contains("blocked") };
  showProblems([]);
  out.problemsCleared = { hidden: box.hidden, blocked: document.getElementById("optimize").classList.contains("blocked") };
  options.lists.uniques = ["Amu A", "Amu B", "Ring Of Tests", "Ring B"];
  options.unique_types = { "Amu A": "Amulet", "Amu B": "Amulet", "Ring Of Tests": "Ring", "Ring B": "Ring" };
  choices.require.uniques = ["Amu A", "Ring Of Tests"];
  out.uniquesOffered = pickerItems("uniques").map((i) => i.name);
  choices = emptyChoices();
  legacyWeapons({ weapon_unique: "Ring Of Tests", weapon_type: "Bow", offhand: "none" });
  out.legacy = { uniques: [...choices.require.uniques], classes: [...choices.require.item_classes], offhand: readForm().offhand,
    note: document.getElementById("legacy-note").textContent };
  legacyWeapons({ offhand: "shield" });
  out.legacyShield = { classes: [...choices.require.item_classes], offhand: readForm().offhand };
  loadedPoints = { main: 2, set: 0 };
  document.getElementById("martyr_point").checked = true;
  document.getElementById("olroth_boon").checked = true;
  const f1 = readForm();
  document.getElementById("martyr_point").checked = false;
  document.getElementById("olroth_boon").checked = false;
  const f2 = readForm();
  out.points = [f1.extra_passive_points, f1.extra_weapon_set_points, f2.extra_passive_points, f2.extra_weapon_set_points];
  // (UI5) owned = one copy per entry: an augment added again is a second entry, ticked; the request requires it once
  // and owns it twice; removing the first entry keeps the second's box; a loaded request's two owned copies, two entries
  choices = emptyChoices(); owned = new Set(); skillPins = {}; skillBans = {};
  choices.require.augments = ["Iron Rune"];
  renderChoices();
  addChoice("require", "augments", "Iron Rune");
  const runeChips = () => document.getElementById("chips-require-augments").querySelectorAll(".chip");
  const f3 = readForm();
  out.dupRune = { entries: runeChips().length, ticked: [...owned],
    require: f3.require.augments, owned: f3.owned_augments };
  runeChips()[0].querySelector(".chip-x").fire("click");
  out.dupRuneRemoved = { entries: runeChips().length, owned: readForm().owned_augments };
  choices = emptyChoices();
  choices.require.augments = ["Iron Rune"];
  writeOwnedBoxes({ owned_augments: ["Iron Rune", "Iron Rune"], owned_gems: ["Rakiata's Flow"], main_skill: "Arc",
    skill_supports: [{ skill: "Arc", supports: ["Rakiata's Flow"] }, { skill: "Spark", supports: ["Rakiata's Flow"] }] });
  skillPins = { Arc: ["Rakiata's Flow"], Spark: ["Rakiata's Flow"] };
  choices.require.skills = ["Spark"];
  out.loadedOwned = { entries: choices.require.augments.length, gems: readForm().owned_gems };
  // (UI5; THE USER: "That skill only") a skill's ban chip switched to Require pins it into that skill
  skillBans = { Arc: ["Chain I"] };
  renderChoices();
  const banChip = document.getElementById("chips-require-skills").querySelectorAll(".card-bans")[0].querySelectorAll(".chip")[0];
  banChip.querySelector(".rb-toggle").fire("click");
  out.banToPin = { bans: JSON.stringify(readForm().skill_banned_supports), pins: JSON.stringify(readPins()) };
  return out;
})()`, context);
// (UI6) the Mechanics box: the curated catalog by group (a header per group, the game's definition as each row's hover
// text); an older request's raw tag shows as its entry, a dropped flag stays as it was; THEME1's themes: a row only
// when the options list themes, a slider per theme, 'themes' sent only when one is set
const ui6 = vm.runInContext(`(() => {
  const out = {};
  options.mechanics_catalog = { groups: ["Damage types", "Minions & companions"],
    entries: [
      { id: "minion", name: "Minions", group: "Minions & companions", raw: ["minion", "CreatesMinion"], gems: 81, tooltip: "Minions are summoned Allies.", term: "Minions" },
      { id: "fire", name: "Fire damage", group: "Damage types", raw: ["fire"], gems: 113, tooltip: "Fire damage is one of the five Damage Types.", term: "Fire Damage" },
      { id: "cold", name: "Cold damage", group: "Damage types", raw: ["cold"], gems: 94, tooltip: "", term: "" }],
    dropped: [{ family: "support-compatibility flags", names: ["Totemable"], evidence: "..." }],
    raw_to_entry: { minion: "minion", CreatesMinion: "minion", fire: "fire", cold: "cold" } };
  delete options.themes;
  choices = emptyChoices();
  themeCosts = {};
  renderChoices();
  const rowOf = (label) => document.getElementById("choices").querySelectorAll("th").find((th) => th.textContent === label)?.parentNode;
  const mech = rowOf("Mechanics");
  const input = mech.querySelectorAll(".picker")[0].children[0];
  input.fire("focus");
  const list = mech.querySelectorAll(".picker-list")[0];
  out.mechRows = list.children.map((li) => (li.className === "picker-group" ? "# " : "") + li.textContent);
  out.mechTip = list.querySelectorAll(".picker-row")[0].title || null;
  list.querySelectorAll(".picker-row")[1].fire("click");
  out.mechPicked = [...choices.require.mechanics];
  out.mapped = ["CreatesMinion", "FIRE", "Totemable", "Fire damage"].map((n) => mechanicEntryName(n));
  out.noThemesRow = !rowOf("Themes");
  out.noThemesSent = !("themes" in readForm());
  options.themes = [{ id: "bleeding", name: "Bleeding", group: "Ailments", measures: "bleed DPS", unit: "", notes: "" },
    { id: "area", name: "Area of effect size", group: "Reach", measures: "area radius", unit: "m", notes: "" }];
  renderChoices();
  const themes = rowOf("Themes");
  out.themesRow = !!themes;
  const tInput = themes.querySelectorAll(".picker")[0].children[0];
  tInput.fire("focus");
  const tList = themes.querySelectorAll(".picker-list")[0];
  out.themeRows = tList.children.map((li) => (li.className === "picker-group" ? "# " : "") + li.textContent);
  tList.querySelectorAll(".picker-row")[1].fire("click");
  const slider = document.getElementById("chips-themes").querySelectorAll("input")[0];
  slider.value = "35";
  slider.fire("input");
  out.themeLabel = document.getElementById("chips-themes").querySelectorAll(".theme-cost")[0].textContent;
  out.themesSent = readForm().themes;
  document.getElementById("chips-themes").querySelectorAll(".chip-x")[0].fire("click");
  out.themesAfterRemove = "themes" in readForm();
  delete options.themes;
  delete options.mechanics_catalog;
  return out;
})()`, context);
context.Sounds = soundsModule;
// (UI3) sounds: silent until the first click, then a select blip per click, a hover tick per new target, nothing muted
const fireDoc = (type, target) => (docHandlers[type] || []).forEach((fn) => fn({ type, target }));
const button = doc.createElement('button');
doc.body.append(button);
const sounds = { beforeClick: (fireDoc('pointerover', button), audioLog.notes) };
fireDoc('click', button);
sounds.afterClick = audioLog.notes;
const other = doc.createElement('button');
doc.body.append(other);
fireDoc('pointerover', other);
sounds.afterHover = audioLog.notes;
context.Sounds.setMuted(true);
const muted = audioLog.notes;
fireDoc('click', button);
sounds.mutedSilent = audioLog.notes === muted;
sounds.sweeps = audioLog.sweeps;
sounds.bands = audioLog.bands;
context.Sounds.setMuted(false);
sounds.buffers = audioLog.buffers; // (UI7) two taps played (the click, the un-mute): still one buffer
sounds.taps = audioLog.sweeps.length;

// (UI8; THE USER 10 Dec) the request tree and the Passives list are one state, both ways. live.js loads over app.js as
// the page loads it; tree.js needs a canvas, so a stand-in PassiveTree records what marks() gives it at each refresh
// (the real refresh() draws exactly those names: tree.js 909)
El.prototype.dispatchEvent = ((orig) => function (ev) { if (ev && ev.target === undefined) ev.target = this; return orig.call(this, ev); })(El.prototype.dispatchEvent);
context.loadTreeData = () => Promise.resolve(null);
context.treeExpandButton = () => new El('button');
doc.getElementById('tree-panel').append((() => { const head = new El('div'); head.className = 'tree-panel-head'; return head; })());
context.PassiveTree = class {
  constructor(root, opts) { this.options = opts; this.asc = ''; this.drawn = { require: [], forbid: [] }; context.__tree = this; }
  refresh() { const m = this.options.marks(); this.drawn = { require: [...m.require].sort(), forbid: [...m.forbid].sort() }; }
  flash() {} setNote() {} setAscendancyChoices() {} setClass() {} setAscendancy() {} destroy() {}
};
vm.runInContext(fs.readFileSync(path.join(dir, 'live.js'), 'utf-8'), context, { filename: 'live.js' });
const treeSync = vm.runInContext(`(() => {
  const out = {};
  options = { support_slots: 5, classes: { Witch: ["Infernalist"] }, lists: { passives: ["Heartstopper", "Eldritch Battery"] },
    unobtainable: {}, preview_lists: {} };
  document.getElementById("class_name").value = "";
  choices = emptyChoices(); owned = new Set(); skillPins = {}; skillBans = {};
  renderChoices();
  const tree = globalThis.__tree;
  const snap = () => ({ list: { require: [...choices.require.passives], forbid: [...choices.forbid.passives] },
    tree: JSON.parse(JSON.stringify(tree.drawn)) });
  const chip = (mode) => document.getElementById("chips-" + mode + "-passives").querySelectorAll(".chip")[0];
  // tree -> list: a left click requires, a right click bans
  tree.options.onMark("Heartstopper", "require", {});
  out.treeRequire = snap();
  tree.options.onMark("Eldritch Battery", "forbid", {});
  out.treeBan = snap();
  // list -> tree: the chip's switch (require -> ban, then ban -> require), its ×, the row's picker
  chip("require").querySelector(".rb-toggle").fire("click");
  out.listToBan = snap();
  document.getElementById("chips-forbid-passives").querySelectorAll(".chip").find((c) => c.textContent.includes("Eldritch Battery"))
    .querySelector(".rb-toggle").fire("click");
  out.listToRequire = snap();
  chip("forbid").querySelector(".chip-x").fire("click");
  out.listRemoved = snap();
  addChoice("require", "passives", "Heartstopper");
  out.pickerAdded = snap();
  // tree again: clicking a required one clears it (the list follows)
  tree.options.onMark("Eldritch Battery", "require", {});
  out.treeCleared = snap();
  // a saved request loaded: the list and the tree both draw it
  options.enums = { damage: [] };
  writeForm({ require: { passives: ["Eldritch Battery"] }, forbid: { passives: ["Heartstopper"] },
    floors: { resists: {}, max_hit: {} }, budget: {} });
  out.loaded = snap();
  return out;
})()`, context);
// (UI8; UIBREAK1 F10) a number box holding text the browser can't read ("1e": value "", validity.badInput) is named
// at the button and Optimize starts nothing, even inside the check's half second
const badNumber = await (async () => {
  const form = doc.getElementById('request-form');
  const label = new El('label'); label.append('Level ');
  const input = new El('input'); input.type = 'number'; input.id = 'level'; input.validity = { badInput: true };
  label.append(input); form.append(label);
  const resist = new El('label'); resist.append('Fire');
  const fire = new El('input'); fire.type = 'number'; fire.id = 'resist-fire'; fire.validity = { badInput: true };
  resist.append(fire); form.append(resist);
  const issues = context.unreadableNumbers();
  context.showProblems([]); // the last check said nothing (it ran before the typing)
  const before = requests.length;
  await context.optimize();
  const posted = requests.slice(before).filter((u) => u.startsWith('/api/runs')).length;
  const shown = doc.getElementById('request-problems').textContent;
  input.validity = { badInput: false }; fire.validity = { badInput: false };
  const after = context.unreadableNumbers().length;
  label.remove(); resist.remove();
  return { issues: issues.map((i) => i.message), posted, shown, after };
})();
// (UI8; UIBREAK1 F1-F5) a name the list leaves out is refused, with why, whether typed + Enter or typed + leaving
// the field; a single field keeps its pick; a loaded value is kept (the request check names the clash)
const excludedPick = (() => {
  const flagOf = (p) => p.wrap.querySelector('.picker-flag');
  const got = [];
  const multi = context.Picker.attach(null, { items: () => [{ name: 'Arc' }, { name: 'Spark' }], kind: 'gem',
    exclude: () => new Set(['Arc']), whyExcluded: () => 'is banned', onPick: (n) => got.push(n) });
  doc.body.append(multi.wrap);
  multi.input.fire('focus');
  multi.input.value = 'Arc'; multi.input.fire('input'); multi.input.fire('keydown', { key: 'Enter' });
  const enter = { got: [...got], left: multi.input.value, flag: flagOf(multi).textContent };
  multi.input.value = 'arc'; multi.input.fire('input'); multi.input.fire('change', { isTrusted: true });
  const typed = { got: [...got], flag: flagOf(multi).textContent };
  multi.input.value = 'Spark'; multi.input.fire('input'); multi.input.fire('keydown', { key: 'Enter' });
  const allowed = [...got];
  const single = context.Picker.attach(new El('input'), { items: () => [{ name: 'Arc' }, { name: 'Fireball' }], kind: 'gem',
    single: true, exclude: () => new Set(['Arc']), whyExcluded: () => 'is banned (Skills row)' });
  doc.body.append(single.wrap);
  single.input.value = 'Fireball'; single.input.fire('change', { isTrusted: true });
  single.input.value = 'Arc'; single.input.fire('input'); single.input.fire('keydown', { key: 'Enter' });
  const main = { value: single.input.value, flag: flagOf(single).textContent };
  single.input.value = 'Arc'; single.settle();
  const loaded = single.input.value;
  return { enter, typed, allowed, main, loaded };
})();
// (UI8; F2, F4) app.js: a slot never pins a support twice; the Supports row leaves out a support pinned in a skill
const pinLists = vm.runInContext(`(() => {
  options = { support_slots: 5, classes: {}, lists: { skills: ["Arc"], supports: ["Arcane Surge", "Ambush"] }, unobtainable: {},
    preview_lists: {}, enums: { damage: [] } };
  choices = emptyChoices(); owned = new Set();
  document.getElementById("main_skill").value = "Arc";
  skillPins = { Arc: ["Arcane Surge"] }; skillBans = {};
  renderChoices();
  const row = document.getElementById("choices").querySelectorAll("th").find((th) => th.textContent === "Supports").parentNode;
  const input = row.querySelector("input");
  input.value = "Arcane Surge"; input.fire("input"); input.fire("keydown", { key: "Enter" });
  return { forbid: [...choices.forbid.supports], flag: row.querySelector(".picker-flag").textContent };
})()`, context);
// (UI8; UIBREAK1 F7) two copies of a unique, copy 2 owned: the switch on copy 1 moves the name to Ban (Ban = no copy),
// the Ban chip says it holds both, and switching back gives both copies with copy 2 still owned
const copiesFlip = vm.runInContext(`(() => {
  options = { support_slots: 5, classes: {}, lists: { uniques: ["Andvarius"] }, unobtainable: {}, preview_lists: {}, enums: { damage: [] } };
  choices = emptyChoices(); owned = new Set(); parkedCopies = {};
  choices.require.uniques = ["Andvarius", "Andvarius"];
  owned.add(ownKey("uniques", "Andvarius", 1));
  drawChips("require", "uniques"); drawChips("forbid", "uniques");
  document.getElementById("chips-require-uniques").querySelectorAll(".rb-toggle")[0].fire("click");
  const banned = { require: [...choices.require.uniques], forbid: [...choices.forbid.uniques], owned: readForm().owned_uniques,
    hint: document.getElementById("chips-forbid-uniques").textContent };
  document.getElementById("chips-forbid-uniques").querySelectorAll(".rb-toggle")[0].fire("click");
  const back = { require: [...choices.require.uniques], forbid: [...choices.forbid.uniques], owned: readForm().owned_uniques };
  // a Ban chip removed by its x forgets them: a later ban and switch back gives one copy
  document.getElementById("chips-require-uniques").querySelectorAll(".rb-toggle")[0].fire("click");
  document.getElementById("chips-forbid-uniques").querySelectorAll(".chip-x")[0].fire("click");
  addChoice("forbid", "uniques", "Andvarius");
  document.getElementById("chips-forbid-uniques").querySelectorAll(".rb-toggle")[0].fire("click");
  const fresh = { require: [...choices.require.uniques], owned: readForm().owned_uniques };
  return { banned, back, fresh };
})()`, context);
// (UI8; UIBREAK1 F18) the main skill changes and back: its pins, per-skill bans and owned ticks come back; while it is
// away they aren't sent; removing a skill by its x still clears them
const mainSwitch = vm.runInContext(`(() => {
  options = { support_slots: 5, classes: { Witch: ["Infernalist"] }, lists: { skills: ["Arc", "Fireball", "Spark"], supports: [] },
    unobtainable: {}, preview_lists: {}, enums: { damage: [] } };
  choices = emptyChoices(); owned = new Set();
  document.getElementById("main_skill").value = "Arc";
  skillPins = { Arc: ["Arcane Surge"] }; skillBans = { Arc: ["Ambush"] };
  owned.add(ownKey("pin", "Arc|Arcane Surge"));
  drawSkillCards();
  const sent = () => { const r = readForm(); return { pins: JSON.stringify(r.skill_supports), bans: JSON.stringify(r.skill_banned_supports), gems: r.owned_gems }; };
  const before = sent();
  document.getElementById("main_skill").value = "Fireball"; drawSkillCards();
  const away = sent();
  document.getElementById("main_skill").value = "Arc"; drawSkillCards();
  const back = sent();
  choices.require.skills = ["Spark"]; skillPins.Spark = ["Chain I"]; drawSkillCards();
  document.getElementById("chips-require-skills").querySelectorAll("button").find((b) => b.getAttribute("aria-label") === "Remove Spark").fire("click");
  return { before, away, back, sparkCleared: !("Spark" in skillPins) };
})()`, context);
// (UI8; the manager's ruling) two tabs, one request: a stale Save asks Overwrite / Save as new / Cancel in the page,
// each choice sends what it says; the opened version goes out with Save
const staleSave = await (async () => {
  const posts = [];
  let stale = true;
  const oldFetch = context.fetch;
  context.fetch = (url, init = {}) => {
    const u = String(url);
    if (u === '/api/requests' && init.method === 'POST') {
      const body = JSON.parse(init.body);
      posts.push({ id: body.id, version: body.version, overwrite: body.overwrite, name: body.request.name });
      if (stale && !body.overwrite && body.id !== null) {
        return Promise.resolve({ ok: false, status: 409, statusText: 'Conflict', json: () => Promise.resolve({ detail:
          { stale: true, current: 2, message: 'This request changed in another tab since you opened it.' } }) });
      }
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ id: body.id ?? 9, issues: [], version: body.id === null ? 1 : 3 }) });
    }
    if (u === '/api/requests/5') return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({
      name: 'Opened', require: {}, forbid: {}, floors: { resists: {}, max_hit: {} }, budget: {}, saved_version: 1 }) });
    // (the Library already has the request and one copy: 'Save as new' names it '(copy 2)')
    if (u === '/api/requests') return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve([
      { id: 5, name: 'Opened' }, { id: 6, name: 'Opened (copy)' }]) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve([]) });
  };
  const settle = async () => { for (let i = 0; i < 10; i += 1) await new Promise((r) => setImmediate(r)); };
  const issues = doc.getElementById('issues');
  const buttons = () => issues.querySelectorAll('button');
  await context.openRequest(5);
  await context.save();
  await settle();
  const asked = { text: issues.textContent, buttons: buttons().map((b) => b.textContent) };
  buttons().find((b) => b.textContent === 'Cancel').fire('click');
  const cancelled = issues.hidden;
  await context.save(); await settle();
  buttons().find((b) => b.textContent === 'Overwrite').fire('click'); await settle();
  const overwritten = vm.runInContext('({ id: currentId, version: currentVersion })', context);
  await context.openRequest(5);
  await context.save(); await settle();
  buttons().find((b) => b.textContent === 'Save as new').fire('click'); await settle();
  const asNew = vm.runInContext('({ id: currentId, version: currentVersion, field: document.getElementById("name").value })', context);
  context.fetch = oldFetch;
  return { posts, asked, cancelled, overwritten, asNew };
})();
// (UI8; UIBREAK1 F16, F15) Optimize decides on a fresh check of the request it sends; a start the server refuses (409:
// a run already going) is said as such, not as "can't be met", and doesn't keep Optimize blocked
const freshCheck = await (async () => {
  const oldFetch = context.fetch;
  let legal = true;
  let runs = 0;
  let busy = false;
  context.fetch = (url, init = {}) => {
    const u = String(url);
    const reply = (ok, status, body) => Promise.resolve({ ok, status, statusText: '', json: () => Promise.resolve(body) });
    if (u === '/api/validate') return reply(true, 200, { issues: legal ? [] : [{ level: 'error', field: 'rules.x', message: 'Arc is both required and banned' }] });
    if (u === '/api/runs' && init.method === 'POST') { runs += 1; return busy ? reply(false, 409, { detail: 'a run is going' }) : reply(true, 200, { id: 'r1' }); }
    return reply(true, 200, {});
  };
  const realPoll = context.pollRun;
  context.pollRun = () => {}; // (no run to follow here)
  const settle = async () => { for (let i = 0; i < 10; i += 1) await new Promise((r) => setImmediate(r)); };
  const box = doc.getElementById('request-problems');
  // (a) the last check said 'blocked', the form is fixed since: the click starts the run
  context.showProblems([{ level: 'error', field: 'rules.x', message: 'stale problem' }]);
  await context.optimize(); await settle();
  const fixed = runs;
  // (b) the last check said nothing, the form is illegal now: nothing posted, the fresh problem shown
  legal = false;
  context.showProblems([]);
  await context.optimize(); await settle();
  const illegal = { runs, shown: box.textContent };
  // (c) a 409 from /api/runs: said as a failed start; the next click tries again
  legal = true; busy = true;
  await context.optimize(); await settle();
  const failed = { runs, shown: box.textContent };
  busy = false;
  await context.optimize(); await settle();
  context.fetch = oldFetch; context.pollRun = realPoll;
  return { fixed, illegal, failed, retried: runs };
})();
// (UI8; UIBREAK1 F8) the ring slots full: a 4th ring typed + Enter says the slots are full (not "isn't in the list");
// Escape clears the note; a name that is in no list still says "isn't in the list"
const fullRing = vm.runInContext(`(() => {
  options = { support_slots: 5, classes: {}, lists: { uniques: ["Ring A", "Ring B", "Ring C", "Blackheart"] }, unobtainable: {},
    preview_lists: {}, enums: { damage: [] }, unique_types: { "Ring A": "Ring", "Ring B": "Ring", "Ring C": "Ring", Blackheart: "Ring" } };
  choices = emptyChoices(); owned = new Set();
  choices.require.uniques = ["Ring A", "Ring B", "Ring C"];
  renderChoices();
  const row = document.getElementById("choices").querySelectorAll("th").find((th) => th.textContent === "Uniques").parentNode;
  const input = row.querySelector("input");
  const flag = () => row.querySelector(".picker-flag").textContent;
  input.fire("focus");
  input.value = "blackheart"; input.fire("input"); input.fire("keydown", { key: "Enter" });
  const full = flag();
  input.fire("focus");
  input.fire("keydown", { key: "Escape" });
  const afterEscape = flag();
  input.value = "Nothing Like It"; input.fire("input"); input.fire("keydown", { key: "Enter" });
  return { full, afterEscape, unknown: flag(), uniques: [...choices.require.uniques] };
})()`, context);
// (UI8; UIBREAK1 F22) 'Load and check': three quick clicks start one calculation; an empty box says so
const inspectOnce = await (async () => {
  const oldFetch = context.fetch;
  let calls = 0;
  let finish;
  context.fetch = (url) => {
    if (String(url) === '/api/inspect') { calls += 1; return new Promise((r) => { finish = () => r({ ok: false, status: 400, statusText: '', json: () => Promise.resolve({ detail: 'not a build code' }) }); }); }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({}) });
  };
  const out = doc.getElementById('inspect-result');
  doc.getElementById('inspect-code').value = '';
  await context.inspect();
  const empty = out.textContent;
  doc.getElementById('inspect-code').value = 'eNrcode';
  const first = context.inspect(); context.inspect(); context.inspect();
  const busy = doc.getElementById('inspect').disabled;
  finish(); await first;
  const result = { empty, calls, busy, after: doc.getElementById('inspect').disabled, shown: out.textContent };
  context.fetch = oldFetch;
  return result;
})();
// (UI8; UIBREAK1 F11) adding or removing one of 'Your items' is a form change: the check re-runs, a live run hears it
const ownedChange = vm.runInContext(`(() => {
  let changes = 0;
  document.getElementById("request-form").addEventListener("change", () => { changes += 1; });
  setupOwned();
  ownedItems = [];
  ownedPending = { text: "Rarity: Rare\\nX\\nAegis Crown", slot: "Helmet", read: null };
  document.getElementById("owned-add").fire("click");
  const added = { items: ownedItems.length, changes };
  const remove = document.getElementById("owned-list").querySelectorAll("button").find((b) => b.getAttribute("aria-label") === "Remove this item");
  remove.fire("click");
  return { added, removed: { items: ownedItems.length, changes } };
})()`, context);
// (UI8; UIBREAK1 F12) the form knows when it holds edits not yet saved (the page's beforeunload asks then)
const unsaved = vm.runInContext(`(() => {
  writeForm({ name: "Saved one", require: {}, forbid: {}, floors: { resists: {}, max_hit: {} }, budget: {} });
  const loaded = hasUnsavedEdits();
  document.getElementById("notes").value = "an edit";
  const quiet = hasUnsavedEdits(); // (no event yet: a change the page made itself)
  document.getElementById("request-form").fire("input");
  const edited = hasUnsavedEdits();
  markFormSaved();
  const saved = hasUnsavedEdits();
  choices.require.passives = ["Heartstopper"];
  formChanged();
  const chip = hasUnsavedEdits();
  return { loaded, quiet, edited, saved, chip };
})()`, context);
// (UI8; UIBREAK1 F14) shell.js (loaded last, as the page does): a result that fails to open doesn't keep the last
// result's title over its error
const failedOpen = await (async () => {
  context.location = { hash: '' };
  context.document.title = '';
  vm.runInContext(fs.readFileSync(path.join(dir, 'shell.js'), 'utf-8'), context, { filename: 'shell.js' });
  const oldFetch = context.fetch;
  context.fetch = (url) => Promise.resolve(String(url).startsWith('/api/results/')
    ? { ok: false, status: 404, statusText: 'Not Found', json: () => Promise.resolve({ detail: 'no such result' }) }
    : { ok: true, status: 200, json: () => Promise.resolve({}) });
  doc.getElementById('result-title').textContent = 'Ranger · Pathfinder · Detonate Living';
  const rendered = [...doc.getElementById('run-result').childNodes]; // (the checks printed below read the rendered result)
  await vm.runInContext('openResult("nope.json")', context);
  const out = { title: doc.getElementById('result-title').textContent, body: doc.getElementById('run-result').textContent };
  doc.getElementById('run-result').replaceChildren(...rendered);
  context.fetch = oldFetch;
  return out;
})();
// (UI8; UIBREAK1 F17) one tap per action: a refused Optimize click plays the ban tap only, a click that starts the
// select tap only; a pick by Enter taps like a click, a refused one lower
const taps = await (async () => {
  context.Sounds.setMuted(false);
  const oldFetch = context.fetch;
  let legal = false;
  context.fetch = (url, init = {}) => {
    const u = String(url);
    const body = u === '/api/validate' ? { issues: legal ? [] : [{ level: 'error', field: 'rules.x', message: 'no' }] } : { id: 'r2' };
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
  };
  const realPoll2 = context.pollRun;
  context.pollRun = () => {};
  const optimizeButton = new El('button'); optimizeButton.id = 'optimize'; byId.optimize = optimizeButton; doc.body.append(optimizeButton);
  const settle = async () => { for (let i = 0; i < 10; i += 1) await new Promise((r) => setImmediate(r)); };
  const since = () => { const n = audioLog.sweeps.length; return () => audioLog.sweeps.slice(n).map((sw) => sw[0]); };
  let read = since();
  fireDoc('click', optimizeButton); await context.optimize(); await settle();
  const refused = read();
  legal = true; read = since();
  fireDoc('click', optimizeButton); await context.optimize(); await settle();
  const started = read();
  const picker = context.Picker.attach(null, { items: () => [{ name: 'Arc' }, { name: 'Spark' }], kind: 'gem',
    exclude: () => new Set(['Arc']), onPick: () => {} });
  doc.body.append(picker.wrap);
  picker.input.fire('focus');
  read = since();
  picker.input.value = 'Spark'; picker.input.fire('input'); picker.input.fire('keydown', { key: 'Enter' });
  const enter = read();
  read = since();
  picker.input.value = 'Arc'; picker.input.fire('input'); picker.input.fire('keydown', { key: 'Enter' });
  const enterRefused = read();
  context.fetch = oldFetch; context.pollRun = realPoll2;
  return { refused, started, enter, enterRefused };
})();
// (UI8; UIBREAK1 F20) the default name shows as the placeholder (an empty field), and is still what's sent
const untitled = vm.runInContext(`(() => {
  const blank = { require: {}, forbid: {}, floors: { resists: {}, max_hit: {} }, budget: {} };
  writeForm({ ...blank, name: "Untitled request" });
  const fresh = { field: document.getElementById("name").value, sent: readForm().name };
  writeForm({ ...blank, name: "My Spark build" });
  return { fresh, named: { field: document.getElementById("name").value, sent: readForm().name } };
})()`, context);
// (UI8; UIBREAK1 F25) a run Stop was pressed on (in any tab): this tab's run view and strip say it's stopping
const stopping = await (async () => {
  const oldFetch = context.fetch;
  const oldTimeout = context.setTimeout;
  context.setTimeout = () => 0; // (no next poll)
  const run = { id: 3, status: 'running', stopping: true, started: Date.now() / 1000, seconds: 600, events: [], next: 0,
    name: 'Spark', synopsis: null };
  context.fetch = () => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(run) });
  await context.pollRun(3);
  vm.runInContext('runStrip', context)(run);
  const out = { button: doc.getElementById('run-cancel').textContent, disabled: doc.getElementById('run-cancel').disabled,
    status: doc.getElementById('run-status').textContent, strip: doc.getElementById('run-strip-text').textContent,
    phase: doc.getElementById('run-phase').textContent };
  // the run ended by the Stop: a fresh read of the server's state (another tab, a reload) says Stopped
  Object.assign(run, { status: 'cancelled', stopping: false, result: null });
  await context.pollRun(3);
  out.ended = { status: doc.getElementById('run-status').textContent, phase: doc.getElementById('run-phase').textContent,
    buttonHidden: doc.getElementById('run-cancel').hidden, stripHidden: doc.getElementById('run-strip').hidden };
  context.fetch = oldFetch; context.setTimeout = oldTimeout;
  return out;
})();
// (UI9; UIBREAK2 F29) a plain Save of a NEW request under a name the Library has asks first; Save as new names it
// '(copy)'; Replace it overwrites that row
const nameClash = await (async () => {
  const posts = [];
  const oldFetch = context.fetch;
  context.fetch = (url, init = {}) => {
    const u = String(url);
    if (u === '/api/requests' && init.method === 'POST') {
      const body = JSON.parse(init.body);
      posts.push({ id: body.id, overwrite: body.overwrite, name: body.request.name });
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ id: body.id ?? 11, issues: [], version: 1 }) });
    }
    if (u === '/api/requests') return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve([{ id: 7, name: 'My build', updated_at: 1795808574 }]) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve([]) });
  };
  const settle = async () => { for (let i = 0; i < 10; i += 1) await new Promise((r) => setImmediate(r)); };
  const issues = doc.getElementById('issues');
  const buttons = () => issues.querySelectorAll('button');
  vm.runInContext('currentId = null; currentVersion = null', context);
  doc.getElementById('name').value = 'My build';
  await context.save(); await settle();
  const asked = { text: issues.textContent, buttons: buttons().map((b) => b.textContent), posts: posts.length };
  buttons().find((b) => b.textContent === 'Save as new').fire('click'); await settle();
  vm.runInContext('currentId = null; currentVersion = null', context);
  doc.getElementById('name').value = 'My build';
  await context.save(); await settle();
  buttons().find((b) => b.textContent === 'Replace it').fire('click'); await settle();
  // (UI10; UIBREAK3 F38) a name differing only by case (and outer spaces) is the same name: it asks too
  vm.runInContext('currentId = null; currentVersion = null', context);
  doc.getElementById('name').value = '  MY BUILD ';
  issues.replaceChildren();
  const before = posts.length;
  await context.save(); await settle();
  const caseAsked = { text: issues.textContent, posted: posts.length - before };
  context.fetch = oldFetch;
  return { asked, posts, caseAsked };
})();
// (UI10; UIBREAK3 F36) the Library's 'New request' and a row's open ask before discarding unsaved edits, then show
// the form; with nothing unsaved they don't ask
const discard = await (async () => {
  const oldFetch = context.fetch;
  context.fetch = (url) => {
    const u = String(url);
    const body = u === '/api/requests' ? [{ id: 7, name: 'Other', updated_at: 1795808574 }]
      : u === '/api/requests/7' ? { name: 'Other', require: {}, forbid: {}, floors: { resists: {}, max_hit: {} }, budget: {}, saved_version: 2 } : {};
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
  };
  const settle = async () => { for (let i = 0; i < 10; i += 1) await new Promise((r) => setImmediate(r)); };
  const ask = doc.getElementById('library-ask');
  const buttons = () => ask.querySelectorAll('button');
  const name = doc.getElementById('name');
  vm.runInContext('options.defaults = { name: "", require: {}, forbid: {}, floors: { resists: {}, max_hit: {} }, budget: {} }', context);
  const edit = (text) => { name.value = text; doc.getElementById('request-form').fire('input'); };
  const state = () => ({ asked: !ask.hidden, name: name.value, hash: context.location.hash });
  vm.runInContext('newRequest()', context); await settle();
  context.location.hash = '#/library';
  edit('Unsaved work');
  await vm.runInContext('startNewRequest()', context); await settle();
  const asked = { ...state(), text: ask.textContent, buttons: buttons().map((b) => b.textContent) };
  buttons().find((b) => b.textContent === 'Keep editing').fire('click'); await settle();
  const kept = state();
  context.location.hash = '#/library';
  await vm.runInContext('startNewRequest()', context); await settle();
  buttons().find((b) => b.textContent === 'Discard them').fire('click'); await settle();
  const discarded = state();
  context.location.hash = '#/library';
  await vm.runInContext('startNewRequest()', context); await settle();
  const clean = state();
  context.location.hash = '#/library';
  edit('Unsaved again');
  await vm.runInContext('refreshSaved()', context); await settle();
  // (UI10; UIBREAK3 F37) the row: the name in its own box, the date under it
  const rowButton = doc.getElementById('saved-list').querySelectorAll('button').find((b) => b.textContent.startsWith('Other'));
  const row = { cls: rowButton.className, kids: rowButton.children.map((c) => c.className), date: rowButton.children[1]?.textContent.startsWith('Saved ') };
  rowButton.fire('click'); await settle();
  const openAsked = { ...state(), text: ask.textContent };
  buttons().find((b) => b.textContent === 'Discard them').fire('click'); await settle();
  const opened = state();
  context.fetch = oldFetch;
  return { asked, kept, discarded, clean, openAsked, opened, row };
})();
// (UI10; UIBREAK3 F44) Check a build says which request its rows judge; its button asks for the other one
const against = await (async () => {
  const bodies = [];
  const oldFetch = context.fetch;
  context.fetch = (url, init = {}) => {
    if (String(url) === '/api/inspect') {
      const body = JSON.parse(init.body);
      bodies.push(body.against ?? null);
      const own = body.against !== 'form';
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({
        summary: { className: 'Warrior', ascendClassName: 'Knight', level: 90, allocated: 1, ascendancyAllocated: 0 },
        mainSkill: 'Earthquake', buttons: [], stats: {}, warnings: [], items: [], result_match: null, issues: [],
        checks: [{ label: 'Chaos resistance', requested: own ? '≥ 20' : '≥ 75', delivered: '56', ok: own }],
        checked_against: own ? { kind: 'result', request_name: 'Knight request', result: 'k.json' }
          : { kind: 'form', request_name: '', result_has_own: true } }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({}) });
  };
  const settle = async () => { for (let i = 0; i < 10; i += 1) await new Promise((r) => setImmediate(r)); };
  doc.getElementById('inspect-code').value = 'CODE-K';
  doc.getElementById('inspect').disabled = false;
  await context.inspect(); await settle();
  const out = doc.getElementById('inspect-result');
  const note = () => out.querySelector('.checked-against');
  const first = { note: note()?.textContent ?? null, row: out.querySelector('tbody')?.textContent ?? null };
  note().querySelector('button').fire('click'); await settle();
  const second = { note: note()?.textContent ?? null, row: out.querySelector('tbody')?.textContent ?? null };
  context.fetch = oldFetch;
  return { bodies, first, second };
})();
// (UI10; UIBREAK3 F42) a choose-one option taken is named beside its parent, not counted as a small passive
const choiceLine = vm.runInContext(`ascendancyNodesLine({ summary: { ascendClassName: "Knight" }, ascendancy_nodes: [
  { name: "Glorious Entrance", type: "Notable" }, { name: "Lead the Crusade", type: "Notable" },
  { name: "Crusade of Faith", type: "Normal", option_of: "Lead the Crusade" }, { name: "Knight", type: "Normal" },
  { name: "Lone Choice", type: "Normal", option_of: "Untaken Parent" }] }).textContent`, context);
// (QUEST1; THE USER 14 Dec, "Offer them, labelled") a quest-locked passive is named, small or not, with its quest
const questLine = vm.runInContext(`ascendancyNodesLine({ summary: { ascendClassName: "Acolyte of Chayula" }, ascendancy_nodes: [
  { name: "Chaos Damage", type: "Normal", ascendancy: "Acolyte of Chayula", quest: "Chaos Damage: needs the quest Q first" },
  { name: "Archon of Chayula", type: "Notable", ascendancy: "Acolyte of Chayula", quest: "Archon of Chayula: needs the quest Q first" },
  { name: "Chaos Damage", type: "Normal" }] }).textContent`, context);
// (UI10; UIBREAK3 F40) the status line follows the server's phase until a build is scored, then the progress line;
// a run that ends with none scored says Finished (not "Starting…")
const runLine = await (async () => {
  const oldFetch = context.fetch;
  const oldTimeout = context.setTimeout;
  context.setTimeout = () => 0;
  const answer = (run) => { context.fetch = () => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(run) }); };
  const base = { id: 41, status: 'running', stopping: false, started: Date.now() / 1000, seconds: 600, next: 1, name: 'x', synopsis: null };
  const status = () => doc.getElementById('run-status').textContent;
  const out = {};
  answer({ ...base, events: [] }); await context.pollRun(41); out.none = status();
  answer({ ...base, events: [{ t: 3, kind: 'status', message: 'Screening 393 skills' }] }); await context.pollRun(41); out.screening = status();
  answer({ ...base, events: [{ t: 9, kind: 'progress', evals_per_second: 5, tasks: 2, evals: 20, leader: 'Spark', leader_dps: 100, phase: 'searching' }] });
  await context.pollRun(41); out.scored = status();
  answer({ ...base, id: 42, events: [{ t: 3, kind: 'status', message: 'Screening 393 skills' }] }); await context.pollRun(42);
  answer({ ...base, id: 42, status: 'done', events: [], result: null }); await context.pollRun(42); out.endedUnscored = status();
  context.fetch = oldFetch; context.setTimeout = oldTimeout;
  return out;
})();
// (UI9; UIBREAK2 F30) Settings: a workers change the server refuses puts the select back and says so
const workersFail = await (async () => {
  const oldFetch = context.fetch;
  context.fetch = (url, init = {}) => {
    if (String(url) === '/api/settings' && init.method === 'POST') return Promise.resolve({ ok: false, status: 409, statusText: 'Conflict', json: () => Promise.resolve({ detail: 'a run is starting' }) });
    if (String(url) === '/api/settings') return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ workers: 10, max_workers: 13, recommended_workers: 6, cpu_threads: 14 }) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({}) });
  };
  await context.loadSettings();
  const select = doc.getElementById('workers');
  select.value = '9';
  select.fire('change');
  for (let i = 0; i < 10; i += 1) await new Promise((resolve) => setImmediate(resolve));
  const error = doc.getElementById('workers-error');
  context.fetch = oldFetch;
  return { value: String(select.value), error: error.hidden ? null : error.textContent };
})();
// (UI9; UIBREAK2 F27) the Keep working minutes boxes: what each typed value gets
const minutes = Object.fromEntries(['0', '1e', '', '2.5', '-5', '5', '240', '241', ' 30 ']
  .map((v) => [v, vm.runInContext('minutesProblem', context)(v, v === '1e')]));
console.log(JSON.stringify({
  runLine,
  choiceLine,
  questLine,
  against,
  discard,
  nameClash,
  workersFail,
  minutes,
  stopping,
  untitled,
  taps,
  failedOpen,
  unsaved,
  mainSwitch,
  copiesFlip,
  excludedPick,
  pinLists,
  staleSave,
  freshCheck,
  fullRing,
  inspectOnce,
  ownedChange,
  badNumber,
  treeSync,
  sounds,
  ui3,
  ui6,
  cards,
  picker: pickerOut,
  onGlobal: { Art: typeof context.Art, Tips: typeof context.Tips },
  tips, icons, labels: out.querySelectorAll('.label').length, header: out.querySelector('.hero-build')?.textContent ?? null,
  ascendancy: out.querySelector('.hero-ascendancy')?.textContent ?? null,
  tabs: out.querySelectorAll('.tab').map((t) => t.textContent),
}));
