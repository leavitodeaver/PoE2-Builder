"use strict";

const CATEGORIES = [
  ["skills", "Skills"], ["supports", "Supports"], ["passives", "Passives"], ["uniques", "Uniques"],
  ["item_classes", "Item classes"], ["augments", "Augments"], ["mechanics", "Mechanics"],
];
const FLOORS = ["life", "energy_shield", "mana", "ward", "block", "evade", "spare_spirit", "recovery", "movement_speed", "item_rarity"]; // (UI9; F32: movement_speed; REQ1: item_rarity)

let options = null;
let currentId = null;
let choices = emptyChoices();
// The user's own items (the user, 22 Nov): exact items pasted in (owned uniques, gems and augments: `owned`, below)
let ownedItems = [];  // [{text, slot, read}]
let ownedPending = null;
const OWNED_SLOTS = ["Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Belt", "Ring 1", "Ring 2", "Ring 3"];

const $ = (id) => document.getElementById(id);
// (UI1) which list holds which kind of game thing, for its hover card (tooltip.js)
const TIP_KIND = { skills: "gem", supports: "gem", passives: "passive", uniques: "unique" };
const tipThing = (key, name) => (TIP_KIND[key] && globalThis.Tips ? Tips.thing(TIP_KIND[key], name) : name);

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== false && value != null) node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child != null) node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

const LABELS = {
  armour_evasion: "Armour + evasion", armour_energy_shield: "Armour + energy shield",
  evasion_energy_shield: "Evasion + energy shield", hybrid: "Armour + evasion + energy shield",
  weapon: "Weapon (dual wield)", boss: "Boss DPS", balanced: "Balanced (boss + clear)", mapping: "Mapping (clear)",
};

function pretty(value) {
  if (LABELS[value]) return LABELS[value];
  const words = String(value).replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function emptyChoices() {
  const make = () => Object.fromEntries(CATEGORIES.map(([key]) => [key, []]));
  return { require: make(), forbid: make() };
}

async function api(path, init = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" }, ...init,
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail;
    const message = Array.isArray(detail) ? detail.map((d) => (d.field ? `${d.field}: ` : "") + d.message).join("; ")
      : detail?.message || detail || response.statusText;
    // (UI8) the status and the detail ride along: a caller can tell a stale Save (409) from a refused request
    throw Object.assign(new Error(message), { status: response.status, detail });
  }
  return body;
}

// Setup ------------------------------------------------------------------------------------

function fillSelect(select, values, anyLabel) {
  select.replaceChildren();
  if (anyLabel) select.append(el("option", { value: "" }, anyLabel));
  for (const value of values) select.append(el("option", { value }, select.id === "class_name" ? previewMark(pretty(value), isPreviewClass(value)) : pretty(value)));
}

function buildDatalists() {
  const holder = $("datalists");
  // (PREVIEW1) 1.0 preview names join the lists marked "1.0 preview*"; a request uses them only with its
  // "Include 1.0 preview content" box ticked (the server says so otherwise)
  const preview = options.preview_lists || {};
  const made = {};  // (MAINRULE5) the datalists this builds, by key: the page has no static element for them
  for (const [key, list] of Object.entries(options.lists)) {
    const extra = (preview[key] || []).filter((name) => !list.includes(name));
    BASE_LISTS[key] = new Set(list);
    made[key] = el("datalist", { id: `list-${key}` }, list.map((name) => el("option", { value: name })),
      extra.map((name) => el("option", { value: name, label: `${name} (${options.preview_note || "*1.0 preview"})` })));
    holder.append(made[key]);
    options.lists[key] = list.concat(extra);
  }
  // (MAINRULE3; THE USER 14 Dec, every granted skill choosable) a skill's parts (Archon of Chayula's "Chayula's Will"),
  // marked with their gem: the server folds a picked part onto its gem and says so (constraints.fold_skill_parts)
  const parts = Object.keys(options.skill_parts || {}).filter((name) => !options.lists.skills.includes(name));
  made.skills?.append(...parts.map((name) => el("option", { value: name, label: `${name} (${partNote(name)})` })));
  options.lists.skills = options.lists.skills.concat(parts);
}
const partNote = (name) => `part of ${options.skill_parts[name]}`;

// (UI7) The 1.0 classes and ascendancies the preview modules add (Duelist, Shadow, ...: /api/options preview_classes):
// marked with the 1.0 asterisk wherever they're offered. Their passives aren't in the Passives list: the tool picks
// a 1.0 ascendancy's nodes itself (builder/preview), so the pill says so.
const PREVIEW_PASSIVES_NOTE = "the tool chooses this ascendancy's passives itself; requiring or banning one of them isn't possible yet";
const isPreviewClass = (name) => Boolean(options?.preview_classes?.[name]) && !(options.preview_classes[name].length
  && options.classes[name]?.some((a) => !options.preview_classes[name].includes(a)));
const isPreviewAscendancy = globalThis.isPreviewAscendancy = (name) => Object.values(options?.preview_classes || {}).some((list) => list.includes(name));
const previewMark = (label, on) => (on ? `${label}*` : label);
const previewTitle = (label, on, extra = "") => (on ? `${label} (${options.preview_note || "*1.0 preview"})${extra}` : label);

// (UI2) The class picker as cards with the game's art of each class; the <select> stays (its value is the class)
function renderClassCards() {
  const holder = $("class-cards");
  const chosen = $("class_name").value;
  const card = (value, label) => el("button", { type: "button", class: `class-card${value === chosen ? " chosen" : ""}`,
    "aria-pressed": value === chosen ? "true" : "false",
    title: value && value === chosen ? `${previewTitle(label, isPreviewClass(value))}: click again for any class`
      : previewTitle(label, isPreviewClass(value)), onclick: () => {
      // (UI3; THE USER 10 Dec: "click the class again to unselect it and display all ascendancies")
      $("class_name").value = value === chosen ? "" : value;
      $("class_name").dispatchEvent(new Event("change", { bubbles: true })); // (bubbles: the form's footer line follows)
    } }, value && globalThis.Art ? Art.portrait(value, null, 72) : el("span", { class: "art-portrait art-none any", style: "--size: 72px" }, "?"),
    el("span", { class: "class-card-name" }, previewMark(label, isPreviewClass(value))));
  holder.replaceChildren(card("", "Any class"), ...Object.keys(options.classes).map((name) => card(name, name)));
}

function renderAscendancies(selected = []) {
  const container = $("ascendancies");
  container.replaceChildren();
  const className = $("class_name").value;
  const classes = className ? { [className]: options.classes[className] } : options.classes;
  for (const [name, ascendancies] of Object.entries(classes)) {
    const group = el("div", { class: "class-group" });
    if (!className) group.append(el("span", { class: "class-name" }, name));
    for (const ascendancy of ascendancies) {
      // (UI2) each ascendancy with the game's illustration of it
      group.append(el("label", { class: "asc-pill" }, el("input", { type: "checkbox", value: ascendancy, checked: selected.includes(ascendancy) }),
        globalThis.Art ? Art.portrait(name, ascendancy, 40) : null, ascendancy));
    }
    container.append(group);
  }
}

// (UI2) What a picker offers for one list: the API's own list, minus what a new character in the league can't get
// (options.unobtainable), the 1.0 preview names marked as such
function pickerItems(key) {
  // (UI6) the Mechanics box: the curated catalog (/api/options mechanics_catalog), by group, the game's definition as
  // each entry's hover text; an older request's raw tag shows as its entry (mechanicEntryName)
  if (key === "mechanics" && options.mechanics_catalog) return mechanicItems();
  const gone = options.unobtainable?.[key] || {};
  const preview = new Set((options.preview_lists || {})[key] || []);
  const unlisted = new Set(options.unlisted?.[key] || []); // (MISSING10) nobody lists it in the league: yours to ask for, marked
  // (UI3) passives: only those the chosen class and ascendancies can take (live.js passiveFilter: ascendancy nodes of
  // the allowed ascendancies, class versions of that class)
  const fits = key === "passives" && globalThis.passiveFilter ? passiveFilter() : key === "uniques" ? uniqueFits() : null;
  return options.lists[key].filter((name) => !gone[name] && (!fits || fits(name)))
    .map((name) => (preview.has(name) && !BASE_LISTS[key]?.has(name) ? { name, note: options.preview_note || "1.0 preview" }
      : key === "skills" && options.skill_parts?.[name] && !BASE_LISTS.skills?.has(name) ? { name, note: partNote(name) }
        : unlisted.has(name) ? { name, note: "nobody offers it in the league" } : { name }))
    .map((item) => (key === "passives" && globalThis.passiveSearchText ? { ...item, search: passiveSearchText(item.name) }
      : searchText[key]?.[item.name] ? { ...item, search: searchText[key][item.name] } : item));
}
// (UI9; THE USER 10 Dec: "apply the same rules for searching skills, supports, gear, whatever") what each entry can also
// be found by: gems' descriptions and stat lines, uniques' and augments' lines (/api/search_text), loaded once after the
// form is up; until it arrives the pickers search names only
let searchText = {};
function loadSearchText() {
  return api("/api/search_text").then((got) => { searchText = got || {}; }).catch(() => { /* names only */ });
}
function mechanicItems() {
  return options.mechanics_catalog.entries.map((e) => ({ name: e.name, group: e.group,
    tip: [e.term && e.term !== e.name ? `${e.term}: ` : "", e.tooltip || "", e.note ? ` (${e.note})` : ""].join("")
      + `${e.tooltip || e.note ? "\n\n" : ""}Skills of this kind: ${e.gems}. Game names: ${e.raw.join(", ")}.`,
    note: `${e.gems} gem${e.gems === 1 ? "" : "s"}`,
    search: [e.term, e.tooltip, e.note].filter(Boolean).join(" · ") }));
}

/** (UI6) A mechanic name as the catalog shows it: an entry's name stays; a raw tag / skill type of an older request
 * becomes its entry's name; a raw name the catalog doesn't offer (a dropped flag) stays as it is (the server still
 * reads it). Returns [name, note]. */
function mechanicEntryName(name) {
  const cat = options.mechanics_catalog;
  if (!cat) return [name, ""];
  const lower = name.toLowerCase();
  if (cat.entries.some((e) => e.name.toLowerCase() === lower)) return [cat.entries.find((e) => e.name.toLowerCase() === lower).name, ""];
  const rawKey = Object.keys(cat.raw_to_entry).find((raw) => raw.toLowerCase() === lower);
  const entry = rawKey && cat.entries.find((e) => e.id === cat.raw_to_entry[rawKey]);
  // (UI6; AUDIT74 A67-106) only where the entry means exactly that name: a wider entry would change what the saved
  // request asks for, so the raw name stays, with a note
  if (entry && new Set(entry.raw.map((r) => r.toLowerCase())).size === 1) return [entry.name, `from the game name ${name}`];
  if (entry) return [name, `a game name, part of “${entry.name}” (kept as it was: the entry is wider)`];
  const family = cat.dropped.find((d) => d.names.some((n) => n.toLowerCase() === lower));
  return [name, family ? `a game flag no longer offered (${family.family}); kept as it was` : "a game name; kept as it was"];
}

function mechanicTip(name) {
  const entry = options.mechanics_catalog?.entries.find((e) => e.name === name);
  return entry ? mechanicItems().find((item) => item.name === entry.name)?.tip : mechanicEntryName(name)[1] || null;
}

// (UI3) A slot that one required unique fills offers no other unique of its kind (legal.py rule 'slots': one Helmet,
// Body Armour, Gloves, Boots, Amulet, Belt; rings stop at three, the third only with Ritualist's '+1 Ring Slot')
const ONE_SLOT = ["Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Belt"];
function fullSlots() {
  const count = {};
  for (const name of choices.require.uniques) {
    const kind = options.unique_types?.[name];
    if (kind) count[kind] = (count[kind] || 0) + 1;
  }
  return new Set(Object.keys(count).filter((kind) => (ONE_SLOT.includes(kind) && count[kind] >= 1) || (kind === "Ring" && count[kind] >= 3)));
}
/** (UI8; UIBREAK1 F8) A name the row's list leaves out for now: why (full slots, the class, unobtainable), or null. */
function whyNotListed(key, text) {
  const wanted = text.trim().toLowerCase();
  const name = (options.lists[key] || []).find((n) => n.toLowerCase() === wanted);
  if (!name) return null;
  if (options.unobtainable?.[key]?.[name]) return { name, reason: `no character can get it (${options.unobtainable[key][name]})` };
  const kind = key === "uniques" ? options.unique_types?.[name] : null;
  if (kind && fullSlots().has(kind)) {
    return { name, reason: `the ${kind === "Ring" ? "ring slots are" : `${kind} slot is`} full (${choices.require.uniques
      .filter((n) => options.unique_types?.[n] === kind).join(", ")}); remove one first` };
  }
  if (key === "passives") return { name, reason: "the chosen class or ascendancies can't take it" };
  return null;
}

function uniqueFits() {
  const full = fullSlots();
  return full.size ? (name) => !full.has(options.unique_types?.[name]) : null;
}
let BASE_LISTS = {};
const ONE = { skills: "skill", supports: "support", passives: "passive", uniques: "unique", item_classes: "item class", augments: "augment", mechanics: "mechanic" }; // each list before the preview names joined it (buildDatalists)

// (UI3; THE USER 10 Dec: "you don't need a separate dropdown for bans; just add a little toggle button on everything you
// select to switch it from required to banned ... skills, supports, ascendancies, gear, whatever", and "a little 'owned'
// checkbox under the require/ban toggle") Each picked entry carries a Require / Ban switch; an entry the search prices
// (every unique and augment, and the priced gems: lineage supports, options.priced_gems) carries an 'owned' box under
// it while required: owned = the search doesn't price it (request.owned_uniques / owned_gems / owned_augments).
// (UI5; THE USER 10 Dec: "if 'owned' is checked, it means that copy is free. if I own two of something and want them
// both used in a build, then I'll add another") each box is ONE entry's: `owned` holds the checked entries' keys
// (ownKey), and the request lists a name once per checked entry (each frees one copy). An augment or a unique may be
// added again (DUP_KEYS): a unique twice is two copies the search wears (two rings; the rule table stops what the slots
// or a 'Limited to' line can't hold), an augment twice is a second owned copy (required once)
const OWNED_KIND = { uniques: "uniques", augments: "augments", supports: "gems", skills: "gems" };
const DUP_KEYS = ["augments", "uniques"];
const COPIES_KEYS = ["uniques"]; // (UI5) sent once per entry: each entry is a copy the build wears
let owned = new Set();
/** The key of one entry's 'owned' box: a list entry by its place among the same name's entries, a pin by its skill. */
function ownKey(key, name, at = 0) { return `${key}:${name}:${at}`; }
/** An entry left `list` at `at` (its index there): the same name's later entries' boxes move up one. */
function dropOwned(key, name, list, at) {
  const index = list.slice(0, at).filter((n) => n === name).length;
  const count = list.filter((n) => n === name).length;
  owned.delete(ownKey(key, name, index));
  for (let k = index + 1; k < count; k++) {
    if (owned.delete(ownKey(key, name, k))) owned.add(ownKey(key, name, k - 1));
  }
}
function dropAllOwned(key, name) { for (const k of [...owned]) if (k.startsWith(`${key}:${name}:`)) owned.delete(k); }
let bannedAscendancies = new Set(); // (UI3) request.banned_ascendancies: the pills switched to Ban

function isPriced(key, name) {
  if (key === "uniques" || key === "augments") return true;
  if (key === "supports" || key === "skills") return (options.priced_gems || []).includes(name);
  return false;
}

function ownBox(key, name, entry) {
  if (!isPriced(key, name) || !entry) return null;
  const extra = DUP_KEYS.includes(key) ? `; own another copy? add ${name} again` : "";
  return el("label", { class: "own", title: `You have this copy: the search doesn't price it (one copy per box${extra})` },
    el("input", { type: "checkbox", checked: owned.has(entry), "aria-label": `I own ${name}`,
      onchange: (event) => { if (event.target.checked) owned.add(entry); else owned.delete(entry); formChanged(); } }),
    "owned");
}

// (UI12; AUDIT82 A67-169, SLOTS1 befaa556a / 1bb74e936) A required weapon or off-hand goes in WEAPON SET 1 (THE USER
// 11 Dec: a required Benevolence went to weapon swap "instead of the primary"); its 'may go in weapon swap' tick
// (request.weapon_swap_items: the unique's name or the item class) lets the search put it in weapon set 2 (or Master at
// Arms' set 3) instead, where it does nothing for the main skill. Default off. One tick per NAME (the field lists names):
// it sits on a name's first entry. Check request blocks (rule hands_set1) when the unticked ones can't fit set 1
let swapOk = new Set();
function isHandItem(key, name) {
  const hands = options.hand_classes || [];
  if (key === "uniques") return hands.includes(options.unique_types?.[name]);
  if (key === "item_classes") return hands.includes(name);
  return false;
}
/** The request's weapon_swap_items: the ticked names still required as a hand item, none when swap is 'never'. */
function swapList() {
  if ($("weapon_swap").value === "never") return [];
  const listed = (key) => [...new Set(choices.require[key])].filter((name) => isHandItem(key, name) && swapOk.has(name));
  return [...listed("uniques"), ...listed("item_classes")];
}
function swapBox(key, name) {
  if (!isHandItem(key, name)) return null;
  const never = $("weapon_swap").value === "never";
  return el("label", { class: "own swap-ok", title: never ? "Weapon swap is set to 'never': every required weapon goes in weapon set 1"
    : `Ticked: the search may put ${name} in weapon set 2 (or a third set), where it does nothing for the main skill. `
      + "Unticked: it goes in weapon set 1, with the main skill" },
  el("input", { type: "checkbox", checked: swapOk.has(name) && !never, disabled: never, "aria-label": `${name} may go in weapon swap`,
    onchange: (event) => setSwapOk(name, event.target.checked) }),
  "may go in weapon swap");
}
function setSwapOk(name, on) {
  if (on) swapOk.add(name); else swapOk.delete(name);
  drawChips("require", "uniques");
  drawChips("require", "item_classes");
  formChanged();
}
// (SEEDS1) A required Heroic Tragedy or Undying Hate: the number on it (its seed) and the name after it say what it makes of each
// notable near it (request.timeless_seeds). Both empty: any one will do, and the result lists the best seeds for the build
let seedBoxes = {}; // {jewel: {seed, conqueror}} as typed
function seedList() {
  return [...new Set(choices.require.uniques)].filter((name) => options.timeless?.[name] && seedBoxes[name]?.seed)
    .map((name) => ({ name, seed: Number(seedBoxes[name].seed), conqueror: seedBoxes[name].conqueror || "" }));
}
function seedBox(key, name) {
  const jewel = key === "uniques" ? options.timeless?.[name] : null;
  if (!jewel) return null;
  const [low, high] = jewel.seeds;
  const typed = (part) => (event) => { seedBoxes[name] = { ...seedBoxes[name], [part]: event.target.value.trim() }; formChanged(); };
  const now = seedBoxes[name] || {};
  return el("span", { class: "own seed-box", title: `Do you have one, or one in mind? The number and the name on it decide what it does to the passives around it. `
    + "Leave them empty if any will do: the result then lists the best numbers for your build" },
  el("input", { type: "number", min: low, max: high, step: 1, placeholder: `${low}–${high}`, value: now.seed ?? "",
    "aria-label": `${name}: the number on it`, onchange: typed("seed") }),
  el("select", { "aria-label": `${name}: the name on it`, onchange: typed("conqueror") },
    el("option", { value: "" }, "by whom?"),
    jewel.conquerors.map((who) => el("option", { value: who, selected: who === now.conqueror }, who))));
}

/** (UI12) The inventory screen's row of the same ticks: one per required weapon / off-hand (inventory.js). */
function swapTicks() {
  const names = [...new Set(choices.require.uniques)].filter((n) => isHandItem("uniques", n)).map((n) => ["uniques", n])
    .concat([...new Set(choices.require.item_classes)].filter((n) => isHandItem("item_classes", n)).map((n) => ["item_classes", n]));
  return names.map(([key, name]) => el("span", { class: "swap-tick" },
    el("span", { class: "thing" }, key === "item_classes" ? `a ${name}` : name), swapBox(key, name)));
}
globalThis.swapTicks = swapTicks;

/** The little Require / Ban switch; onFlip moves the entry to the other side. */
function modeToggle(mode, name, onFlip, note = "") {
  const req = mode === "require";
  return el("button", { type: "button", class: `rb-toggle ${mode}`, "aria-pressed": req ? "false" : "true",
    title: (req ? `Required: click to ban ${name} instead` : `Banned: click to require ${name} instead`) + note,
    "aria-label": `${name}: ${req ? "required" : "banned"} (switch to ${req ? "banned" : "required"})`,
    onclick: (event) => { event.preventDefault(); event.stopPropagation(); onFlip(); } },
  el("span", { class: "rb-req" }, "Require"), el("span", { class: "rb-ban" }, "Ban"));
}

/** The switch, with the 'owned' box under it while required (`entry`: the box's ownKey). */
function chipControls(mode, key, name, onFlip, note = "", entry = null) {
  return el("span", { class: "chip-ctl" }, onFlip ? modeToggle(mode, name, onFlip, note) : null,
    mode === "require" ? ownBox(key, name, entry ?? ownKey(key, name)) : null);
}

/** Move an entry from Require to Ban or back (never on both sides); a skill banned takes its pinned supports with it. */
// (UI8; UIBREAK1 F7) Ban means no copy at all, so a name's every copy moves to Ban; its copies and owned ticks are kept
// here (`key|name` -> {count, owned: [copy index]}) and come back when it's switched back to Require
let parkedCopies = {};
function flipChoice(key, name, from) {
  const to = from === "require" ? "forbid" : "require";
  const park = `${key}|${name}`;
  if (from === "require") {
    const count = choices.require[key].filter((n) => n === name).length;
    const ticks = [...Array(count).keys()].filter((k) => owned.has(ownKey(key, name, k)));
    if (count > 1 || ticks.length) parkedCopies[park] = { count, owned: ticks };
  }
  choices[from][key] = choices[from][key].filter((n) => n !== name);
  dropAllOwned(key, name);
  const back = to === "require" ? parkedCopies[park] : null;
  if (back) delete parkedCopies[park];
  if (back) {
    choices.require[key] = choices.require[key].filter((n) => n !== name).concat(Array(back.count).fill(name));
    for (const k of back.owned) owned.add(ownKey(key, name, k));
  } else if (!choices[to][key].includes(name)) choices[to][key].push(name);
  if (key === "skills" && to === "forbid") { delete skillPins[name]; delete skillBans[name]; }
  drawChips("require", key);
  drawChips("forbid", key);
  if (key === "supports") drawSkillCards();
  formChanged();
}

/** The form changed outside an input's own events (a chip, a toggle): tell the listeners (live edits, the check). */
function formChanged() {
  $("request-form").dispatchEvent(new Event("change", { bubbles: true }));
}

function parkedHint(held) {
  const owns = held.owned.length ? `, ${held.owned.length} owned` : "";
  return held.count > 1 ? `(all ${held.count} copies${owns}: switch back for them)` : `(owned: switch back keeps it)`;
}

function choiceChip(mode, key, name, at = null) {
  const list = choices[mode][key];
  const index = at ?? list.indexOf(name);
  const nth = list.slice(0, index).filter((n) => n === name).length; // (UI5: this entry's place among its name's)
  return el("span", { class: `chip ${mode}` },
    chipControls(mode, key, name, () => flipChoice(key, name, mode), "", ownKey(key, name, nth)),
    key === "mechanics" ? el("span", { class: "thing", title: mechanicTip(name) }, name) : tipThing(key, name),
    mode === "require" && !nth ? swapBox(key, name) : null, // (UI12) the 'may go in weapon swap' tick
    mode === "require" && !nth ? seedBox(key, name) : null,
    mode === "forbid" && parkedCopies[`${key}|${name}`] ? el("span", { class: "hint", title: "Switch it back to Require to get them again" },
      parkedHint(parkedCopies[`${key}|${name}`])) : null,
    nth ? el("span", { class: "hint", title: COPIES_KEYS.includes(key) ? "Another copy: the build wears both" : "Another copy: one more owned copy, free" }, `(copy ${nth + 1})`) : null,
    el("button", { type: "button", class: "chip-x", "aria-label": `Remove ${name}`, onclick: () => {
      if (mode === "require") dropOwned(key, name, list, index);
      else delete parkedCopies[`${key}|${name}`]; // (UI8; F7)
      choices[mode][key] = list.filter((n, i) => i !== index);
      drawChips(mode, key);
      if (key === "supports") drawSkillCards();
      formChanged();
    } }, "×"));
}

// (UI2) Skills with support slots (THE USER, 10 Dec: "when you select a skill, add it in with 5 empty slots for
// supports, and you can click on one of the empty slots to force it to use the support in that skill"). skillPins:
// {skill: [supports]}, sent as request.skill_supports; the search keeps each in that skill's group (builder/search/pins)
let skillPins = {};
// (UI5) {skill: [supports banned from that skill only]}, sent as request.skill_banned_supports (builder/search/pins.py)
let skillBans = {};
// (MAINRULE2; THE USER 19 Dec: "a user-required skill is something the build must include ... it doesn't seem like we
// need separate categories for skills") no Main skill box and no "More main skills": the Skills row's required skills
// are the one list. An older request's main_skill / main_skills load into it (legacyMains)
const singlePickers = []; // the weapon unique's picker (settled after a request loads)
const supportFits = {}; // skill -> Promise of the supports PoB says fit it (/api/supports_for), or null (unknown)

function fitsFor(skill) {
  supportFits[skill] ??= api(`/api/supports_for/${encodeURIComponent(skill)}`).then((r) => r.supports).catch(() => null);
  return supportFits[skill];
}

/** (MAINRULE2) An older request's main skill(s), first and in order (the server folds them into require.skills too). */
function legacyMains(request) {
  return [...new Set([request.main_skill, ...(request.main_skills || [])].filter((n) => n && String(n).trim()))];
}

function pinnedSkills() {
  return [...new Set(choices.require.skills)]; // (MAINRULE2: the required skills, the one list)
}

/** (UI2, UI3) A picker of the supports that fit `skill` (THE USER: "only offer legal supports as a prerequisite or a
 * ban"), put in place of `slot`; onPick gets the name. */
async function openSupportPicker(skill, slot, { ban, onPick }) {
  slot.disabled = true;
  slot.textContent = "loading…";
  const fits = await fitsFor(skill);
  const fitSet = fits ? new Set(fits) : null;
  const items = () => pickerItems("supports").filter((item) => !fitSet || fitSet.has(item.name));
  const note = el("p", { class: "slot-note" }, fits
    ? `${items().length} supports can go in ${skill} (Path of Building's support rules)${ban ? `; banned from ${skill} only (other skills may use it)` : ""}`
    : "Couldn't ask Path of Building which supports fit: showing them all (the search says if one can't)");
  const picker = Picker.attach(null, {
    items, kind: "gem", placeholder: ban ? "Search supports to ban…" : "Search supports…",
    ariaLabel: ban ? `Support to ban (${skill}'s list)` : `Support to pin into ${skill}`,
    exclude: () => new Set([...(skillPins[skill] || []), ...(skillBans[skill] || []), ...choices.forbid.supports]),
    whyExcluded: (name) => (skillPins[skill] || []).includes(name) ? `is already pinned in ${skill}`
      : (skillBans[skill] || []).includes(name) ? `is banned from ${skill}` : "is banned for the whole build",
    onPick,
    // (the slot goes back to its card when the list closes; one that just said "isn't in the list" stays to show it)
    onClose: () => setTimeout(() => { if (!picker.flagged()) drawSkillCards(); }, 0),
  });
  slot.replaceWith(el("div", { class: "slot picking" }, picker.wrap, note));
  picker.input.focus();
  picker.open();
}

/** (UI3) A pinned support switched to Ban: out of the skill's slot, onto the build's banned supports. */
function banPinned(skill, name) {
  skillPins[skill] = (skillPins[skill] || []).filter((n) => n !== name);
  owned.delete(ownKey("pin", `${skill}|${name}`));
  // (UI5; THE USER 10 Dec: "That skill only") out of THIS skill's group; another skill may still use it
  if (!(skillBans[skill] || []).includes(name)) skillBans[skill] = [...(skillBans[skill] || []), name];
  drawSkillCards();
  formChanged();
}

/** (UI5) A support banned from `skill` switched to Require: pinned into the skill's slot, if one is free. */
function pinBanned(skill, name) {
  skillBans[skill] = (skillBans[skill] || []).filter((n) => n !== name);
  if ((skillPins[skill] || []).length < (options.support_slots || 5)) skillPins[skill] = [...(skillPins[skill] || []), name];
  drawSkillCards();
  formChanged();
}

function supportSlot(skill, index) {
  const pins = skillPins[skill] || [];
  const name = pins[index];
  if (name) {
    return el("span", { class: "slot filled", title: `Forced into ${skill}'s group` },
      // (UI5; THE USER 10 Dec: "That skill only") a slot's ban keeps the support out of this skill alone
      chipControls("require", "supports", name, () => banPinned(skill, name),
        ` (banned from ${skill} only: another skill may still use it)`, ownKey("pin", `${skill}|${name}`)),
      tipThing("supports", name),
      el("button", { type: "button", class: "chip-x", "aria-label": `Unpin ${name} from ${skill}`, onclick: () => {
        skillPins[skill] = pins.filter((n) => n !== name);
        owned.delete(ownKey("pin", `${skill}|${name}`));
        drawSkillCards();
        formChanged();
      } }, "×"));
  }
  const slot = el("button", { type: "button", class: "slot empty", "aria-label": `Pin a support into ${skill}`,
    title: "Click to choose a support this skill must use; empty slots are the optimizer's to fill" }, "+ support");
  slot.addEventListener("click", () => openSupportPicker(skill, slot, {
    onPick: (picked) => {
      if ((skillPins[skill] || []).includes(picked)) return; // (UI8; F2: never pinned twice)
      skillPins[skill] = [...(skillPins[skill] || []), picked]; formChanged();
    } }));
  return slot;
}

/** (UI5; THE USER 10 Dec, of a ban in a skill's slot: "That skill only") The supports banned from this skill, on its
 * card (request.skill_banned_supports; another skill may still use them), with a picker to ban more. A build-wide ban
 * is the Supports row's. */
function cardBans(skill) {
  const line = el("div", { class: "card-bans" });
  const button = el("button", { type: "button", class: "slot empty ban", "aria-label": `Ban a support (${skill}'s list)`,
    title: `Ban a support from ${skill} only (other skills may still use it; ban it for the whole build in the Supports row)` },
    "⊘ ban a support");
  button.addEventListener("click", () => openSupportPicker(skill, button, { ban: true, onPick: (picked) => {
    if (!(skillBans[skill] || []).includes(picked)) skillBans[skill] = [...(skillBans[skill] || []), picked];
    formChanged();
  } }));
  const bans = skillBans[skill] || [];
  if (bans.length) {
    line.append(el("span", { class: "hint", title: "Kept out of this skill's group; other skills may still use them" },
      `Banned from ${skill}:`), ...bans.map((name) => el("span", { class: "chip forbid" },
      el("span", { class: "chip-ctl" }, modeToggle("forbid", name, () => pinBanned(skill, name), ` (pins it into ${skill})`)),
      tipThing("supports", name),
      el("button", { type: "button", class: "chip-x", "aria-label": `Unban ${name} from ${skill}`, onclick: () => {
        skillBans[skill] = bans.filter((n) => n !== name);
        drawSkillCards();
        formChanged();
      } }, "×"))));
  }
  line.append(button);
  return line;
}

function skillCard(skill, isMain) {
  const card = el("div", { class: `skill-pin-card${isMain ? " main" : ""}` });
  const name = tipThing("skills", skill);
  if (globalThis.Art && name.querySelector) name.querySelector(".art-icon")?.remove(); // (the big skill icon stands for it)
  // (UI3) a required skill's card switches to Ban like any entry; the main skill is the build's skill, so it has none
  const head = el("div", { class: "skill-pin-head" },
    chipControls("require", "skills", skill, isMain ? null : () => flipChoice("skills", skill, "require"), "", ownKey("skills", skill)),
    globalThis.Art ? Art.icon("skill", skill, 32) : null, name, isMain ? el("span", { class: "badge" }, "main skill") : null);
  if (!isMain) {
    head.append(el("button", { type: "button", class: "remove", "aria-label": `Remove ${skill}`, onclick: () => {
      choices.require.skills = choices.require.skills.filter((n) => n !== skill);
      dropAllOwned("skills", skill);
      delete skillPins[skill];
      delete skillBans[skill];
      drawSkillCards();
      formChanged();
    } }, "×"));
  }
  const slots = el("div", { class: "slots", role: "group", "aria-label": `${skill}'s support slots` });
  const count = options.support_slots || 5;
  for (let i = 0; i < count; i++) slots.append(supportSlot(skill, i));
  card.append(head, slots, cardBans(skill));
  return card;
}

function drawSkillCards() {
  const holder = document.getElementById("chips-require-skills");
  if (!holder) return;
  const skills = pinnedSkills();
  // (UI8; UIBREAK1 F18) a skill that leaves the list only because the main skill changed keeps its pins, per-skill
  // bans and their owned ticks while the form is open, so switching back restores them; the request sends pins only
  // for the skills listed (readPins, ownedLists). Removing a skill (its x) or banning it still clears them.
  holder.replaceChildren(...skills.map((name) => skillCard(name, false))); // (MAINRULE2: no main card)
}

function readPins(from = skillPins) {
  return pinnedSkills().filter((skill) => from[skill]?.length).map((skill) => ({ skill, supports: [...from[skill]] }));
}

/** (UI5) The request's owned lists: a name once per ticked entry (each frees one copy). */
function ownedLists() {
  const listed = (key) => choices.require[key].flatMap((name, i) =>
    owned.has(ownKey(key, name, choices.require[key].slice(0, i).filter((n) => n === name).length)) ? [name] : []);
  const gems = [...listed("supports")];
  for (const skill of pinnedSkills()) {
    if (owned.has(ownKey("skills", skill))) gems.push(skill);
    for (const name of skillPins[skill] || []) if (owned.has(ownKey("pin", `${skill}|${name}`))) gems.push(name);
  }
  return { uniques: listed("uniques"), augments: listed("augments"), gems };
}

/** (UI5) A loaded request's owned lists onto the entries' boxes: the first entries of each name, in the form's order;
 * an augment owned more times than it is listed gets its extra entries. */
function writeOwnedBoxes(request) {
  owned = new Set();
  const tick = (key, names) => {
    const count = {};
    for (const name of names) count[name] = (count[name] || 0) + 1;
    for (const [name, n] of Object.entries(count)) {
      if (DUP_KEYS.includes(key) && !COPIES_KEYS.includes(key)) while (choices.require[key].filter((x) => x === name).length < n) choices.require[key].push(name);
      const have = choices.require[key].filter((x) => x === name).length;
      for (let k = 0; k < Math.min(n, have); k++) owned.add(ownKey(key, name, k));
    }
  };
  tick("uniques", request.owned_uniques ?? []);
  tick("augments", request.owned_augments ?? []);
  const left = {};
  for (const name of request.owned_gems ?? []) left[name] = (left[name] || 0) + 1;
  const take = (name, entry) => { if (left[name] > 0) { left[name] -= 1; owned.add(entry); } };
  const mains = legacyMains(request); // (MAINRULE2: an older request's mains are required skills now)
  for (const skill of mains.concat((request.require?.skills ?? []).filter((n) => !mains.includes(n)))) take(skill, ownKey("skills", skill));
  for (const name of request.require?.supports ?? []) take(name, ownKey("supports", name));
  for (const pin of request.skill_supports ?? []) for (const name of pin.supports) take(name, ownKey("pin", `${pin.skill}|${name}`));
}

function drawChips(mode, key) {
  if (mode === "require" && key === "skills") { drawSkillCards(); return; }
  if (mode === "require" && key === "supports") { drawOldSupports(); return; }
  const holder = document.getElementById(`chips-${mode}-${key}`);
  if (holder) holder.replaceChildren(...choices[mode][key].map((name, i) => choiceChip(mode, key, name, i)));
}

// (UI2) No "required supports" field any more (a support is pinned into a skill's slot instead). A saved request that
// still has some shows them here: the search puts them in the main skill's group, as it always did
function drawOldSupports() {
  const holder = document.getElementById("chips-require-supports");
  if (!holder) return;
  const old = choices.require.supports;
  holder.replaceChildren(old.length
    ? el("div", {}, el("p", { class: "hint" }, "Required in the main skill's group (from an older request, or switched from Ban). "
      + "To choose the skill, remove one here and pin it into a skill's slot above."), ...old.map((name) => choiceChip("require", "supports", name)))
    : el("p", { class: "hint" }, "To require a support, pin it into a skill: click an empty slot on the skill (Skills row above). Supports added here are banned."));
}

// (UI3) One picker per row: what it adds starts as required (supports: banned, since a required support goes in a
// skill's slot); the entry's switch flips it
const ADD_AS = { supports: "forbid" };

/** A row's picker picked `name`. (UI5) An augment already required comes in again as a second entry, its 'owned' box
 * ticked: a second copy the user owns (THE USER: "if I own two of something ... I'll add another"). */
function addChoice(mode, key, name) {
  if (mode === "require" && DUP_KEYS.includes(key) && choices.require[key].includes(name)) {
    // (a second augment entry is for owning, so its box starts ticked; a second unique is a second copy worn)
    if (!COPIES_KEYS.includes(key)) owned.add(ownKey(key, name, choices.require[key].filter((n) => n === name).length));
    choices.require[key].push(name);
  } else if (!choices[mode][key].includes(name)) choices[mode][key].push(name);
  drawChips(mode, key);
  if (key === "supports") drawSkillCards();
  formChanged();
}

function renderChoices() {
  const body = $("choices");
  body.replaceChildren();
  for (const [key, label] of CATEGORIES) {
    const mode = ADD_AS[key] || "require";
    const cell = el("div", { class: "chip-cell" },
      el("div", { class: `chips${key === "skills" ? " skill-pins" : ""}`, id: `chips-require-${key}` }),
      el("div", { class: "chips", id: `chips-forbid-${key}` }));
    const picker = Picker.attach(null, {
      items: () => pickerItems(key), kind: TIP_KIND[key] || null,
      groups: key === "mechanics" ? options.mechanics_catalog?.groups : undefined,
      // (UI5) an augment already required may be added again: a second owned copy (its box starts ticked)
      exclude: () => new Set([...(DUP_KEYS.includes(key) ? [] : choices.require[key]), ...choices.forbid[key],
        ...(key === "supports" ? pinnedSkills().flatMap((skill) => skillPins[skill] || []) : [])]), // (UI8; F4)
      whyExcluded: (name) => choices.forbid[key].includes(name) ? "is already banned"
        : key === "supports" && !choices.require[key].includes(name)
          ? `is pinned in ${pinnedSkills().filter((s) => (skillPins[s] || []).includes(name)).join(", ")}: unpin it there first`
          : "is already required",
      placeholder: mode === "require" ? `Add ${["item class", "augment"].includes(ONE[key]) ? "an" : "a"} ${ONE[key] || key} (required; its switch bans it)…` : "Add a support to ban…",
      ariaLabel: `Add ${label.toLowerCase()}`,
      whyNotListed: (text) => whyNotListed(key, text), // (UI8; F8)
      onPick: (name) => addChoice(mode, key, name),
    });
    cell.append(picker.wrap);
    body.append(el("tr", {}, el("th", { scope: "row" }, label), el("td", {}, cell)));
    drawChips("require", key);
    drawChips("forbid", key);
  }
  renderThemes();
}

// (UI6; THE USER 10 Dec: themes "Weighted, with a slider") THEME1's themes (/api/options themes, present when the
// server has builder/search/themes.py): each picked theme gets a slider, the most boss DPS the user gives up for more
// of it (0-90%), sent as request.themes [{theme, max_dps_cost}] (a fraction). {theme id: fraction}
let themeCosts = {};
const THEME_MAX = 0.9;

function renderThemes() {
  const themes = options.themes;
  if (!themes?.length) return;
  const byName = Object.fromEntries(themes.map((t) => [t.name, t]));
  const groups = [...new Set(themes.map((t) => t.group))];
  const chips = el("div", { class: "chips", id: "chips-themes" });
  const picker = Picker.attach(null, {
    items: () => themes.map((t) => ({ name: t.name, group: t.group, tip: [t.measures, t.unit && `(${t.unit})`, t.notes].filter(Boolean).join(" "),
      search: [t.measures, t.notes].filter(Boolean).join(" · ") })), // (UI9) found by what it measures too
    groups,
    exclude: () => new Set(themes.filter((t) => t.id in themeCosts).map((t) => t.name)),
    placeholder: "Add a theme to favour (a slider: the DPS you'd give up for it)…",
    ariaLabel: "Add a theme",
    onPick: (name) => { themeCosts[byName[name].id] = 0.2; drawThemes(); formChanged(); },
  });
  $("choices").append(el("tr", { class: "themes-row" }, el("th", { scope: "row", title: "A theme is a goal beside DPS: the search may give up up to the slider's share of boss DPS for more of it" }, "Themes"),
    el("td", {}, el("div", { class: "chip-cell" }, chips, picker.wrap))));
  drawThemes();
}

function drawThemes() {
  const holder = document.getElementById("chips-themes"); // (made by renderThemes, not in index.html)
  if (!holder) return;
  holder.replaceChildren(...Object.entries(themeCosts).map(([id, cost]) => {
    const theme = options.themes.find((t) => t.id === id) || { id, name: id };
    const value = el("span", { class: "theme-cost" }, `up to ${Math.round(cost * 100)}% DPS`);
    const slider = el("input", { type: "range", min: 0, max: Math.round(THEME_MAX * 100), step: 5, value: Math.round(cost * 100),
      "aria-label": `Most DPS to give up for ${theme.name}`, oninput: (event) => {
        themeCosts[id] = Number(event.target.value) / 100;
        value.textContent = `up to ${event.target.value}% DPS`;
      }, onchange: () => formChanged() });
    return el("span", { class: "chip theme", title: [theme.measures, theme.notes].filter(Boolean).join(" ") || null },
      el("span", { class: "thing" }, theme.name), slider, value,
      el("button", { type: "button", class: "chip-x", "aria-label": `Remove ${theme.name}`, onclick: () => {
        delete themeCosts[id];
        drawThemes();
        formChanged();
      } }, "×"));
  }));
}

function renderDamageInputs() {
  const make = (prefix) => options.enums.damage.map((type) =>
    el("label", {}, pretty(type), el("input", { id: `${prefix}-${type}`, type: "number", placeholder: "None" })));
  $("resists").replaceChildren(...make("resist"));
  $("max-hit").replaceChildren(...make("maxhit"));
}

// Form <-> request ---------------------------------------------------------------------------

const num = (id) => ($(id).value === "" ? null : Number($(id).value));
const text = (id) => ($(id).value.trim() === "" ? null : $(id).value.trim());

// (UI10, FRESH_AUDIT A3) What a loaded request holds that the form has no box for (a named boss, map density, switched-off
// corrections, the one part to optimize, the build it continues, the Life + Energy Shield floor, the survive-a-boss-hit
// floor, ...): Save and Optimize used to drop it with no word. Kept as it was, whatever the field (a new one too), and
// said on the page with a Drop button each (drawKept).
let kept = { top: {}, floors: {}, seed: null };
// read by the form under another name (legacyMains, themes) or set by the server: never carried
const NOT_KEPT = ["main_skill", "main_skills", "themes", "schema_version", "saved_version"];

function unshown(request) {
  const shown = new Set([...Object.keys(formValues()), ...NOT_KEPT]);
  const rest = (object, known) => Object.fromEntries(Object.entries(object || {}).filter(([key]) => !known.has(key)));
  return { top: rest(request, shown), floors: rest(request.floors, new Set([...FLOORS, "resists", "max_hit"])), seed: request.seed_code || null };
}

/** The form's request: what its boxes say, and what it keeps from the request it loaded. */
function readForm() {
  const form = formValues();
  return { ...form, ...kept.top, floors: { ...form.floors, ...kept.floors } };
}

const keptPart = (focus) => focus.slot || (focus.skill ? `${focus.skill}'s supports` : focus.kind === "jewels" ? "the jewels" : "the passive tree");
const KEPT_WORDS = {
  boss: (v) => `Its damage is scored against the boss ${v}.`,
  map_juice: (v) => `Map density: ${{ plain: "plain maps", t15_3_tablets: "a tier-15 map with 3 tablets" }[v] || pretty(v)}.`,
  forbid_ledger_entries: (v) => `Corrections to PoB switched off: ${v.join(", ")}.`,
  focus: (v) => `It optimizes one part only: ${keptPart(v)}. Everything else stays as in its PoB code.`,
  origin: (v) => `It goes on from ${v.result ? `the saved result ${v.result}` : "an earlier result"} and never returns less than that build, unless the result says NOT COMPARED.`,
  // (UI10, A4) nothing in the search reads allow_exploits (schema.py), so its box is gone
  allow_exploits: () => "Known exploits: not allowed. This changes nothing yet: exploits aren't built.",
  life_es: (v) => `Minimum Life + Energy Shield together: ${formatNumber(v)}.`,
  survive_boss_hits: () => "The build needn't survive the boss's ordinary hits.",
};

function drawKept() {
  const lines = [];
  for (const [where, usual] of [["top", options.defaults], ["floors", options.defaults?.floors]]) {
    for (const [key, value] of Object.entries(kept[where])) {
      if (value == null || JSON.stringify(value) === JSON.stringify(usual?.[key])) continue; // (as in a new request)
      const words = KEPT_WORDS[key]?.(value) ?? `${pretty(key)}: ${JSON.stringify(value).slice(0, 120)}.`;
      lines.push(el("li", {}, words, " ", el("button", { type: "button", class: "link", "data-kept": key, onclick: () => {
        kept[where][key] = structuredClone(usual?.[key] ?? null);
        drawKept();
        formTouched = true; // (an unsaved edit, as a box's change is)
        formChanged();
      } }, "Drop it")));
    }
  }
  $("kept-note").replaceChildren(...(lines.length ? [el("p", {}, "Kept from this request (there is no box for these here; "
    + "Save and Optimize send them as they are):"), el("ul", {}, lines)] : []));
  $("kept-note").hidden = !lines.length;
}

/** Another PoB code (or none) in the box: the request no longer goes on from the result it came from. */
function seedEdited() {
  if (!kept.top.origin || text("seed_code") === kept.seed) return;
  kept.top.origin = null;
  drawKept();
}

function formValues() {
  const floors = { resists: {}, max_hit: {} };
  for (const key of FLOORS) floors[key] = num(`floor-${key}`);
  for (const type of options.enums.damage) {
    if (num(`resist-${type}`) != null) floors.resists[type] = num(`resist-${type}`);
    if (num(`maxhit-${type}`) != null) floors.max_hit[type] = num(`maxhit-${type}`);
  }
  return {
    name: $("name").value.trim() || "Untitled request",
    notes: $("notes").value,
    league: text("league"),
    hardcore: $("hardcore").checked,
    level: num("level") ?? 95,
    // (UI3) the Martyr's point (main tree; default ticked: the manager's ruling 28 Nov) and Olroth's Boon (a weapon-set
    // point); an older request's 2 stays 2 while its box stays ticked
    extra_passive_points: $("martyr_point").checked ? Math.max(1, loadedPoints.main) : 0,
    extra_weapon_set_points: $("olroth_boon").checked ? Math.max(1, loadedPoints.set) : 0,
    class_name: text("class_name"),
    ascendancies: [...$("ascendancies").querySelectorAll("input:checked")].map((box) => box.value),
    banned_ascendancies: [...bannedAscendancies],
    max_buttons: num("max_buttons"),
    // (UI5) a name listed twice (a second owned copy) is required once; its owned entries say how many copies are free
    require: Object.fromEntries(Object.entries(choices.require).map(([key, names]) => [key, COPIES_KEYS.includes(key) ? [...names] : [...new Set(names)]])),
    forbid: choices.forbid,
    skill_supports: readPins(),
    skill_banned_supports: readPins(skillBans),
    // (UI3) no Weapons section: a unique weapon or off hand is a required unique, a weapon type a required item class
    // (builder/search/required_items.required_hand_items holds both in the hands); only an older request's "no off
    // hand" / "dual wield" has no row, and is kept as it was (the note above the table)
    weapon_type: null,
    weapon_unique: null,
    // (UI3, UI5) owned: a name once per ticked entry (ownedLists): uniques, augments and gems (a required skill, the
    // main skill, a pinned or required support)
    owned_uniques: ownedLists().uniques,
    owned_gems: ownedLists().gems,
    owned_augments: ownedLists().augments,
    owned_items: ownedItems.map((item) => ({ text: item.text, slot: item.slot, ...(item.wearer === "squire" ? { wearer: "squire" } : {}) })),
    // (UI11) the inventory screen's per-slot picks (inventory.js; SLOTS1's schema.SlotPick)
    slot_picks: globalThis.Inventory ? Inventory.list() : [],
    // (UI12; A67-169) the 'may go in weapon swap' ticks on required weapons / off-hands (swapList)
    weapon_swap_items: swapList(),
    timeless_seeds: seedList(),
    offhand: legacyOffhand || "any",
    weapon_swap: $("weapon_swap").value,
    defence: $("defence").value,
    floors,
    budget: { divines: num("divines"), gear_tier: $("gear_tier").value, ssf: $("ssf").checked },
    objective: $("objective").value,
    dps_gate: num("dps_gate"),
    preview_1_0: $("preview_1_0").checked,
    seed_code: text("seed_code"),
    effort_minutes: num("effort_minutes") ?? 10,
    // (UI6; the manager's ruling 10 Dec 14:39) sent only when a theme is set, so a server without THEME1's field
    // never sees it
    ...(Object.keys(themeCosts).length ? { themes: Object.entries(themeCosts).map(([theme, cost]) => ({ theme, max_dps_cost: cost })) } : {}),
  };
}

function writeForm(request) {
  const set = (id, value) => { $(id).value = value ?? ""; };
  kept = unshown(request); // (UI10, A3)
  drawKept();
  // (UI8; UIBREAK1 F20) the default name is the field's placeholder, not its text (typing went into the middle of it);
  // readForm sends "Untitled request" for an empty field, as before
  set("name", request.name === "Untitled request" ? "" : request.name);
  set("notes", request.notes);
  set("league", request.league);
  $("hardcore").checked = request.hardcore;
  set("level", request.level);
  // (GGG5, the manager 11 Dec 12:14) no saved choice: Olroth's Boon is on under the 1.0 rules (the server's default too)
  loadedPoints = { main: request.extra_passive_points ?? 1, set: request.extra_weapon_set_points ?? (options && options.rules_1_0 ? 1 : 0) };
  $("martyr_point").checked = loadedPoints.main > 0;
  $("olroth_boon").checked = loadedPoints.set > 0;
  set("class_name", request.class_name);
  bannedAscendancies = new Set(request.banned_ascendancies || []);
  renderClassCards();
  renderAscendancies(request.ascendancies);
  set("max_buttons", request.max_buttons);
  choices = emptyChoices();
  parkedCopies = {}; // (UI8; F7)
  themeCosts = Object.fromEntries((request.themes || []).map((t) => [t.theme, t.max_dps_cost]));
  skillPins = Object.fromEntries((request.skill_supports || []).map((pin) => [pin.skill, [...pin.supports]]));
  skillBans = Object.fromEntries((request.skill_banned_supports || []).map((ban) => [ban.skill, [...ban.supports]]));
  for (const mode of ["require", "forbid"]) {
    for (const [key] of CATEGORIES) choices[mode][key] = [...(request[mode]?.[key] ?? [])];
    // (MAINRULE2) an older request's main skill(s) load as required skills, first (as the server folds them)
    if (mode === "require") choices.require.skills = [...new Set([...legacyMains(request), ...choices.require.skills])];
    // (UI6) an older request's raw mechanic names show as their catalog entry (once each)
    choices[mode].mechanics = [...new Set(choices[mode].mechanics.map((name) => mechanicEntryName(name)[0]))];
  }
  legacyWeapons(request);
  writeOwnedBoxes(request);
  swapOk = new Set(request.weapon_swap_items ?? []); // (UI12)
  seedBoxes = Object.fromEntries((request.timeless_seeds ?? []).map((asked) => [asked.name, { seed: asked.seed, conqueror: asked.conqueror }]));
  renderChoices();
  ownedItems = (request.owned_items ?? []).map((item) => ({ ...item, read: null }));
  renderOwned();
  globalThis.Inventory?.load(request.slot_picks ?? []); // (UI11)
  ownedItems.forEach((item) => readOwned(item.text, item.slot, item.wearer).then((read) => { item.read = read; renderOwned(); }).catch(() => {}));
  // (UI2) a saved name that is no entry (free text saved before 10 Dec) is dropped, with a note; a valid one gets its card
  for (const picker of singlePickers) picker.settle();
  set("weapon_swap", request.weapon_swap);
  drawChips("require", "uniques"); drawChips("require", "item_classes"); // (UI12: the swap ticks follow 'never')
  set("defence", request.defence);
  for (const key of FLOORS) set(`floor-${key}`, request.floors[key]);
  for (const type of options.enums.damage) {
    set(`resist-${type}`, request.floors.resists[type]);
    set(`maxhit-${type}`, request.floors.max_hit[type]);
  }
  set("divines", request.budget.divines);
  set("gear_tier", request.budget.gear_tier);
  $("ssf").checked = request.budget.ssf;
  set("objective", request.objective);
  set("dps_gate", request.dps_gate);
  $("preview_1_0").checked = !!request.preview_1_0;
  set("seed_code", request.seed_code);
  set("effort_minutes", request.effort_minutes);
  effortHint();  // (FINALIZE5: a loaded request's time against the shortest workable)
  showIssues(null);
  scheduleCheck(); // (UI3)
  olrothTouched = request.extra_weapon_set_points != null; // (UI12) a saved request's own value stays as it was
  olrothFromLevel();
  markFormSaved(); // (UI8; F12)
}

// (UI8; UIBREAK1 F12) a reload, closing the tab or typing a URL dropped the whole form silently: the browser now asks
// first while the form differs from what was last loaded, started fresh or saved
// (both must hold: the user edited something (an input or change event on the form) AND it differs, so nothing the page
// settles by itself after a load can make it ask)
let formBaseline = null;
let formTouched = false;
function markFormSaved(request = readForm()) { formBaseline = JSON.stringify(request); formTouched = false; }
function hasUnsavedEdits() { return formTouched && formBaseline !== null && JSON.stringify(readForm()) !== formBaseline; }
for (const type of ["input", "change"]) $("request-form").addEventListener(type, () => { formTouched = true; });
window.addEventListener("beforeunload", (event) => {
  if (!hasUnsavedEdits()) return;
  event.preventDefault();
  event.returnValue = ""; // (older browsers need it set to ask)
});

// (UI3) An older request's Weapons fields, in today's rows: the weapon unique a required unique (owned stays owned),
// the weapon type and a Shield / Focus / Quiver off hand a required item class; "no off hand" / "dual wield" have no
// row and are kept as they were, named in the note above the table with a button to drop them
let loadedPoints = { main: 1, set: 0 };
// (UI12; GGG6 via the manager 12 Dec 07:53) The Olroth's Boon box started TICKED under 1.0 at ANY level (GGG5's default)
// and was sent as the request's own value, so a low-level request counted an endgame Expedition reward. A request that
// doesn't set it (extra_weapon_set_points null: a new request) now gets it from its LEVEL: ticked under the 1.0 rules
// from the endgame level (options.endgame_level, constraints.ENDGAME_LEVEL = 65, GGG6's quest-by-level rule), else not;
// it follows the level while the user hasn't touched the box; a click is the user's choice and stays (sent as before)
let olrothTouched = false;
function olrothFromLevel() {
  if (olrothTouched) return;
  const level = num("level") ?? 95;
  $("olroth_boon").checked = !!options.rules_1_0 && level >= (options.endgame_level ?? 65);
}
let legacyOffhand = null;
const OFFHAND_CLASS = { shield: "Shield", focus: "Focus", quiver: "Quiver" };

function legacyWeapons(request) {
  const moved = [];
  const add = (key, name) => { if (name && !choices.require[key].includes(name)) { choices.require[key].push(name); moved.push(name); } };
  add("uniques", request.weapon_unique);
  add("item_classes", request.weapon_type);
  add("item_classes", OFFHAND_CLASS[request.offhand]);
  legacyOffhand = request.offhand && request.offhand !== "any" && !OFFHAND_CLASS[request.offhand] ? request.offhand : null;
  drawLegacyNote(moved);
}

function drawLegacyNote(moved = []) {
  const note = $("legacy-note");
  const parts = [];
  if (moved.length) parts.push(`From this request's old Weapons fields, now required below: ${moved.join(", ")}.`);
  if (legacyOffhand) parts.push(`Kept from it: off hand "${pretty(legacyOffhand)}" (no row for it here). `);
  note.replaceChildren(parts.join(" "), legacyOffhand ? el("button", { type: "button", class: "link", onclick: () => {
    legacyOffhand = null;
    drawLegacyNote();
    formChanged();
  } }, "Drop the off-hand rule") : "");
  note.hidden = !parts.length;
}

// Your own items -------------------------------------------------------------------------------

function readOwned(text, slot, wearer = "me") {
  // (UI8; UIBREAK1 F21) the slots the other items hold, so 'Auto' can put a ring in the free ring slot
  // (FIX1: and your Squire's second weapon in his other hand)
  const taken = ownedItems.filter((item) => (item.wearer === "squire") === (wearer === "squire")).map((item) => item.slot).filter(Boolean);
  return api("/api/owned/read", { method: "POST", body: { text, slot: slot || null, taken, wearer: wearer || "me" } });
}

/** (SQUIRE2) Whose item a pasted one is: asked only while the build has a Squire (the request's own check says so). */
function showSquireBoxes(on) {
  $("owned-wearer-box").hidden = !on;
  $("owned-squire-hint").hidden = !on;
  if (!on) $("owned-wearer").value = "me";
  $("owned-slot").disabled = $("owned-wearer").value === "squire"; // (each kind of item has one place on him)
}


function describeOwned(read) {
  if (!read) return "reading...";
  if (read.error) return `Can't use it: ${read.error}`;
  return `${read.name}${read.name !== read.base ? ` (${read.base})` : ""}, ${read.rarity.toLowerCase()} ${read.type}, in ${read.slot}`;
}

function renderOwned() {
  const list = $("owned-list");
  list.replaceChildren();
  ownedItems.forEach((item, index) => {
    const remove = el("button", { type: "button", class: "icon", "aria-label": "Remove this item", onclick: () => {
      ownedItems.splice(index, 1);
      renderOwned();
      formChanged(); // (UI8; UIBREAK1 F11: the check re-runs, a running search hears it)
    } }, "×");
    // (UI4) a read item shows as its in-game card (itemcard.js), with its slot beside it
    if (item.read?.card && !item.read.error && globalThis.ItemCard) {
      remove.className = "";
      remove.textContent = "Remove";
      list.append(el("li", { class: "owned-card" }, ItemCard.render(item.read.card, { compact: true }),
        el("div", { class: "owned-side" }, item.wearer === "squire" ? `Worn by your Squire (${item.read.slot})` : `In ${item.read.slot}`, remove)));
      return;
    }
    list.append(el("li", { class: item.read?.error ? "error" : "" },
      item.wearer === "squire" ? "Your Squire's: " : null, describeOwned(item.read), " ", remove));
  });
}

function setupOwned() {
  fillSelect($("owned-slot"), OWNED_SLOTS, "Auto (from the item)");
  // (UI4) the read item's card under the preview line, before it is added
  const cardHolder = el("div", { class: "owned-preview-card", hidden: true });
  $("owned-preview").after(cardHolder);
  const showCard = (read) => {
    cardHolder.replaceChildren(...(read?.card && !read.error && globalThis.ItemCard ? [ItemCard.render(read.card)] : []));
    cardHolder.hidden = !cardHolder.childElementCount;
  };
  const preview = (message, ok, read) => {
    $("owned-preview").textContent = message;
    $("owned-preview").hidden = false;
    $("owned-add").disabled = !ok;
    showCard(ok ? read : null);
  };
  const reset = () => { ownedPending = null; $("owned-add").disabled = true; };
  $("owned-text").addEventListener("input", reset);
  $("owned-slot").addEventListener("change", reset);
  $("owned-wearer").addEventListener("change", () => { // (SQUIRE2)
    if ($("owned-wearer").value === "squire") $("owned-slot").value = "";
    showSquireBoxes(true);
    reset();
  });
  $("owned-read").addEventListener("click", async () => {
    const text = $("owned-text").value.trim();
    if (!text) return preview("Paste an item first.", false);
    try {
      const wearer = $("owned-wearer").value;
      const read = await readOwned(text, $("owned-slot").value, wearer);
      ownedPending = read.error ? null : { text, slot: read.slot, read, wearer };
      // (UI4) what the reader worked out itself (a missing Rarity line, a unique's version) is said beside it
      const worked = (read.card?.notes ?? []).filter((note) => !/^Properties marked/.test(note)).join(" ");
      preview(read.error ? `Can't use it: ${read.error}` : `Read: ${wearer === "squire" ? "your Squire's " : ""}${describeOwned(read)}. Not counted in the budget.${worked ? ` ${worked}` : ""}`, !read.error, read);
      // (UI7; A67-99) no Rarity line and the text doesn't settle rare vs unique (a unique PoB doesn't list yet, e.g. a new
      // 1.0 one): one click reads it as the other rarity (a Rarity line put in front of the paste)
      for (const rarity of (read.card?.rarity_choices ?? []).filter((r) => r !== read.rarity)) {
        $("owned-preview").append(" ", el("button", { type: "button", class: "owned-rarity", onclick: () => {
          $("owned-text").value = `Rarity: ${rarity[0]}${rarity.slice(1).toLowerCase()}
${text}`;
          $("owned-read").click();
        } }, `Read it as ${rarity.toLowerCase()}`));
      }
    } catch (error) {
      preview(`Couldn't read it: ${error.message}`, false);
    }
  });
  $("owned-add").addEventListener("click", () => {
    if (!ownedPending) return;
    ownedItems.push(ownedPending);
    ownedPending = null;
    $("owned-text").value = "";
    $("owned-add").disabled = true;
    $("owned-preview").hidden = true;
    showCard(null);
    renderOwned();
    formChanged(); // (UI8; UIBREAK1 F11)
  });
}

function showIssues(issues, savedMessage) {
  const list = $("issues");
  if (issues === null) { list.hidden = true; return; }
  list.replaceChildren();
  if (savedMessage) list.append(el("li", { class: "ok" }, savedMessage));
  if (!issues.length) list.append(el("li", { class: "ok" }, "Every name and setting checks out."));
  for (const issue of issues) list.append(el("li", { class: issue.level }, (issue.field ? `${issue.field}: ` : "") + issue.message));
  list.hidden = false;
}

// Saved requests -----------------------------------------------------------------------------

async function refreshSaved() {
  const saved = await api("/api/requests");
  const list = $("saved-list");
  list.replaceChildren();
  if (!saved.length) list.append(el("li", { class: "empty" }, "Nothing saved yet."));
  for (const entry of saved) {
    list.append(el("li", { class: entry.id === currentId ? "active" : "" },
      // (UI10; UIBREAK3 F37) the name in its own box (it wraps), so a long one can't squeeze the date to one character
      el("button", { type: "button", class: "open request-entry", onclick: () => askBeforeDiscard(`Opening "${entry.name}"`, () => openRequest(entry.id)) },
        el("span", { class: "open-name" }, entry.name),
        // (UI9; UIBREAK2 F29) when it was last saved, so rows can be told apart
        entry.updated_at && globalThis.when ? el("span", { class: "hint saved-when" }, `Saved ${when(entry.updated_at)}`) : null),
      el("button", { type: "button", class: "icon", "aria-label": `Delete ${entry.name}`, onclick: () => deleteRequest(entry) }, "×")));
  }
  globalThis.filterLibrary?.(); // (UI9) the Library's Find box still applies
}

async function openRequest(id) {
  const { saved_version: version, ...request } = await api(`/api/requests/${id}`);
  writeForm(request);
  currentId = id;
  currentVersion = version ?? null; // (UI8)
  refreshSaved();
}

async function deleteRequest(entry) {
  if (!confirm(`Delete "${entry.name}"?`)) return;
  await api(`/api/requests/${entry.id}`, { method: "DELETE" });
  // (UI10; UIBREAK3 F36) deleting the saved row the form has open: unsaved edits stay in the form, as a new request
  if (entry.id === currentId) {
    if (hasUnsavedEdits()) { currentId = null; currentVersion = null; } else newRequest();
  }
  refreshSaved();
}

/** (UI10; UIBREAK3 F36) Library > 'New request' (and opening another row) wiped the Build form's unsaved edits with no
 * word, and the page stayed on the Library, so nothing visible happened. With unsaved edits it now asks in the page
 * (Discard them / Keep editing); then it goes to the form. */
function askBeforeDiscard(what, proceed) {
  const box = $("library-ask");
  const done = async () => { box.hidden = true; await proceed(); };
  if (!hasUnsavedEdits()) return done();
  const name = $("name").value.trim();
  const button = (label, onclick) => el("button", { type: "button", onclick }, label);
  box.replaceChildren(`The Build form has changes you haven't saved${name ? ` ("${name}")` : ""}. ${what} discards them. `,
    button("Discard them", done), " ",
    button("Keep editing", () => { box.hidden = true; globalThis.go?.("build"); }));
  box.hidden = false;
  box.querySelector("button")?.focus();
}

/** (UI10; F36) the Library's 'New request': asks first if the form has unsaved edits, then shows the fresh form. */
function startNewRequest() {
  return askBeforeDiscard("Starting a new request", () => { newRequest(); globalThis.go?.("build"); });
}

function newRequest() {
  currentId = null;
  currentVersion = null; // (UI8)
  writeForm(structuredClone(options.defaults));
  refreshSaved();
}

// (UI8; the manager's ruling 10 Dec: two tabs with one request) the version this tab opened; a Save from a stale copy
// asks: Overwrite / Save as new / Cancel. choice: null (a plain Save), "overwrite" or "new"
let currentVersion = null;

/** (UI8; the manager 21:36) 'Save as new' names the copy apart from the saved ones: '<name> (copy)', then (copy 2), ... */
async function copyName(name) {
  const taken = new Set(((await api("/api/requests").catch(() => [])) || []).map((entry) => String(entry.name).trim().toLowerCase())); // (UI10; F38)
  const base = name.replace(/ \(copy(?: \d+)?\)$/, "");
  for (let n = 1; ; n += 1) {
    const candidate = `${base} (copy${n > 1 ? ` ${n}` : ""})`;
    if (!taken.has(candidate.trim().toLowerCase())) return candidate;
  }
}

/** (UI10; UIBREAK3 F38) Names compared as a person reads them: case and outer spaces don't count. */
const sameName = (a, b) => String(a ?? "").trim().toLowerCase() === String(b ?? "").trim().toLowerCase();

/** (UI9; UIBREAK2 F29) Another saved request with this name (not the one this tab has open), or null.
 * (UI10; F38) 'UIBREAK3 dup' and 'uibreak3 DUP' are the same name. */
async function nameTaken(name) {
  const saved = await api("/api/requests").catch(() => []);
  return (Array.isArray(saved) ? saved : []).find((entry) => sameName(entry.name, name) && entry.id !== currentId) || null;
}

async function save(choice = null, target = null) {
  try {
    const request = readForm();
    // (UI9; UIBREAK2 F29) a plain Save under a name the Library already has made a second row of that name, the two
    // told apart by nothing: ask in the page (Replace it / Save as new / Cancel), as a stale save does
    if (choice === null) {
      const clash = await nameTaken(request.name);
      if (clash) { askNameTaken(clash); return; }
    }
    if (choice === "new") {
      request.name = await copyName(request.name);
      $("name").value = request.name;
    }
    const id = choice === "new" ? null : choice === "replace" ? target.id : currentId;
    const result = await api("/api/requests", { method: "POST", body: {
      id, request, version: choice === "replace" ? null : currentVersion, overwrite: choice === "overwrite" || choice === "replace" } });
    currentId = result.id;
    currentVersion = result.version ?? null;
    markFormSaved(request); // (UI8; F12: as sent: an edit made while it saved still counts as unsaved)
    showIssues(result.issues, result.note ? `Saved. ${result.note}` : "Saved."); // (UI8; F13)
    refreshSaved();
  } catch (error) {
    if (error.status === 409 && error.detail?.stale) { askStale(error.message); return; }
    showIssues([{ level: "error", field: "request", message: error.message }]);
  }
}

/** (UI9; F29) A Save under a name another saved request has: the choice, in the page. */
function askNameTaken(other) {
  const list = $("issues");
  const button = (label, onclick) => el("button", { type: "button", onclick }, label);
  list.replaceChildren(el("li", { class: "error stale-save" }, `A saved request is already called "${other.name}". `,
    button("Replace it", () => save("replace", other)), " ", button("Save as new", () => save("new")), " ",
    button("Cancel", () => showIssues(null))));
  list.hidden = false;
}

/** (UI8) A stale Save: the choice, in the page (no browser dialog). */
function askStale(message) {
  const list = $("issues");
  const button = (label, onclick) => el("button", { type: "button", onclick }, label);
  list.replaceChildren(el("li", { class: "error stale-save" }, `${message} `,
    button("Overwrite", () => save("overwrite")), " ", button("Save as new", () => save("new")), " ",
    button("Cancel", () => showIssues(null))));
  list.hidden = false;
}

async function validate() {
  try {
    const checked = await api("/api/validate", { method: "POST", body: readForm() });
    showSquireBoxes(Boolean(checked.squire));
    showIssues(checked.issues);
  } catch (error) {
    showIssues([{ level: "error", field: "request", message: error.message }]);
  }
}

// Build check ------------------------------------------------------------------------------

function formatNumber(value) {
  if (value === "inf") return "∞";
  if (typeof value !== "number") return "–";
  return Math.abs(value) >= 1000 ? Math.round(value).toLocaleString() : String(Math.round(value * 10) / 10);
}

// A granted group's source (PoB's group.source): an ascendancy or passive grants "Tree:<node>" (Align Fate, Moment of
// Vulnerability), not an item (the user, 23 Nov)
function grantedFrom(g) {
  const source = String(g.source || "");
  if (source.startsWith("Tree")) return " (from a passive)";
  if (source === "Default Attack") return " (default attack)";
  return " (from an item)";
}

function statTiles(stats, dps, clear) {
  const tiles = [
    ["DPS (PoB)", dps], ...(clear === undefined ? [] : [["Clear score (approx.)", clear]]), ["Life", stats.Life], ["Energy shield", stats.EnergyShield], ["Mana", stats.Mana],
    ["Phys max hit", stats.PhysicalMaximumHitTaken], ["Fire/Cold/Light res", null], ["Chaos res", stats.ChaosResist],
    ["Spare spirit", stats.SpiritUnreserved],
    ["Move speed (% inc.)", typeof stats.MovementSpeedMod === "number" ? (stats.MovementSpeedMod - 1) * 100 : null],
    ["Item rarity (% inc.)", typeof stats.ItemRarityIncrease === "number" ? stats.ItemRarityIncrease : null], // (REQ1)
  ];
  return el("div", { class: "stats" }, tiles.map(([label, value]) => el("div", { class: "stat" },
    el("div", { class: "k" }, label),
    el("div", { class: "v" }, label.startsWith("Fire/")
      ? `${formatNumber(stats.FireResist)} / ${formatNumber(stats.ColdResist)} / ${formatNumber(stats.LightningResist)}`
      : formatNumber(value)))));
}

function checksTable(checks) {
  const mark = (ok) => (ok === null ? ["pending", "–"] : ok ? ["ok", "✓"] : ["bad", "✗"]);
  return [el("h3", {}, "Requested vs delivered"), el("div", { class: "table-wrap" }, el("table", { class: "checks" },
    el("thead", {}, el("tr", {}, el("th", {}, ""), el("th", {}, "Requirement"), el("th", {}, "Requested"), el("th", {}, "Delivered"))),
    el("tbody", {}, checks.map((check) => {
      const [cls, symbol] = check.warning ? ["bad", "⚠"] : mark(check.ok);  // (a soft floor not met: delivered, warned)
      return el("tr", {}, el("td", { class: `status ${cls}` }, symbol), el("td", {}, check.label,
        check.note ? el("div", { class: "note" }, check.note) : null), el("td", {}, check.requested), el("td", {}, check.delivered));
    }))))];
}

function simpleTable(headers, rows) {
  const isNum = (h) => typeof h === "object" && h.num;
  return el("div", { class: "table-wrap" }, el("table", { class: "checks" },
    el("thead", {}, el("tr", {}, headers.map((h) => el("th", { class: isNum(h) ? "num" : "" }, h.label ?? h)))),
    el("tbody", {}, rows.map((row) => el("tr", {}, row.map((cell, i) => el("td", { class: isNum(headers[i]) ? "num" : "" }, cell)))))));
}

// (UI9; UIBREAK2 F31: the same code read 869,788 DPS here and 219,497 on its Result page) which figure each page shows:
// here PoB's own number for the code as it is; a result's headline counts the search's assumptions, which a code can't
// hold (the search's verify step puts them back before it reloads: inner.reload_code). A saved result's code names
// that result's figures beside
const RESULT_DPS_NOTE = "A result's DPS counts the search's assumptions on top of PoB (how often each skill is used, time "
  + "lost to the boss's attacks and stuns, which part of a skill deals the damage, conditions at their share of the fight: "
  + "its Labels & assumptions tab). A PoB code can't hold them, so PoB itself and Check a build show the code without "
  + "them, and the number can differ a lot.";
// (PBEXPORT10, the manager 18 Dec) the code the user copies into PoB: the result's pob_code shows each item's real text
// (the builder's correction lines real PoB can't parse are left out, or put back to the line they replaced:
// builder/pob/codes.user_xml); an older result without one shows its code as before
function userCode(result) {
  return result.pob_code || result.code;
}
function leftOutNote(result) {
  const removed = result.pob_code_removed || [];
  if (!removed.length) return [];
  return [el("div", { class: "hint", title: removed.join("\n") },
    `This code shows each item's real text: ${removed.length} correction line${removed.length === 1 ? "" : "s"} the `
    + "builder counts but PoB can't read are left out or put back to the line they stood for (listed in the code's "
    + "Notes tab), so PoB shows the build without those corrections.")];
}
function checkDpsNote(match) {
  return el("p", { class: "hint dps-basis" },
    "DPS (PoB) here is Path of Building's number for this code as it is: the boss and conditions in its own "
    + "Configuration, nothing else. " + RESULT_DPS_NOTE,
    match ? [" This code is the saved result ", el("a", { href: `#/result/${encodeURIComponent(match.name)}` }, match.label || match.name),
      `: the search counted ${formatNumber(match.dps)} DPS`
      + (typeof match.pob_dps === "number" ? ` (PoB with the search's assumptions: ${formatNumber(match.pob_dps)})` : "") + "."] : null);
}

/** (UI10; UIBREAK3 F44) Which request the 'Requested vs delivered' rows judge, with a button for the other one. */
function checkedAgainstNote(against) {
  if (!against) return null;
  const button = (label, value) => el("button", { type: "button", class: "against-switch", onclick: () => inspect(value) }, label);
  if (against.kind === "result") {
    return el("p", { class: "hint checked-against" },
      `Judged against the request this saved result was searched with ("${against.request_name || "Untitled request"}"). `,
      button("Judge against the Build form's request instead", "form"));
  }
  const fresh = currentId === null && !hasUnsavedEdits();
  return el("p", { class: "hint checked-against" },
    `Judged against the Build form's request ("${against.request_name || "Untitled request"}")`
    + (fresh ? ": a fresh form, so the default floors. " : ". "),
    against.result_has_own ? button("Judge against the saved result's own request", null) : null);
}

async function inspect(against = null) {
  const output = $("inspect-result");
  const button = $("inspect");
  const code = $("inspect-code").value.trim();
  // (UI8; UIBREAK1 F22) an empty box says so (it left the last error up); one check at a time (each is a PoB
  // calculation): the button is off until it ends
  if (!code) { output.replaceChildren(el("p", { class: "error-text" }, "Paste a build code (PoB's Export) first.")); return; }
  if (button.disabled) return;
  button.disabled = true;
  output.replaceChildren(el("p", { class: "hint" }, "Calculating… (the first build takes a few seconds while PoB starts)"));
  let result;
  try {
    result = await api("/api/inspect", { method: "POST", body: { code, request: readForm(), ...(against ? { against } : {}) } });
  } catch (error) {
    output.replaceChildren(el("p", { class: "error-text" }, error.message));
    return;
  } finally {
    button.disabled = false;
  }
  const s = result.summary;
  const stats = result.stats;
  const dps = Math.max(stats.FullDPS || 0, stats.CombinedDPS || 0, stats["Minion.CombinedDPS"] || 0);
  const parts = [
    el("p", { class: "result-summary" },
      el("strong", {}, `${s.ascendClassName || s.className}, level ${s.level}`),
      ` · main skill ${result.mainSkill || "none"} · ${result.buttons.length} button${result.buttons.length === 1 ? "" : "s"}`
      + ` (${result.buttons.join(", ") || "none"}) · ${s.allocated} passives + ${s.ascendancyAllocated} ascendancy`),
    statTiles(stats, dps),
    checkDpsNote(result.result_match),
    squireDpsNote(result),
    squireNote(result.squire?.note),
  ];
  if (result.warnings.length) parts.push(el("p", { class: "warnings" }, "PoB warnings: " + result.warnings.join("; ")));
  if (result.issues?.some((issue) => issue.level === "error")) {
    parts.push(el("p", { class: "error-text" }, "The request has errors (see Check request), so some rows may be missing."));
  }
  if (result.checks) { const [head, table] = checksTable(result.checks); parts.push(head, checkedAgainstNote(result.checked_against), table); }
  output.replaceChildren(...parts.filter(Boolean));
}

// Optimizer --------------------------------------------------------------------------------

let runPoll = null;

// Clear speed is an estimate (PLAN.md §5.5), so it is always shown as approximate
function clearText(clear) {
  return typeof clear === "number" ? `, clear ~${formatNumber(clear)}` : "";
}

function logLine(event) {
  const t = `${Math.round(event.t)}s`;
  let text;
  if (event.kind === "best") {
    text = `Best so far: ${event.skeleton}, ${formatNumber(event.dps)} DPS${clearText(event.clear)}`
      + (event.deficits.length ? ` (short: ${event.deficits.join(", ")})` : "");
  } else if (event.kind === "probe") {
    text = `Probe: ${event.skeleton}, ${formatNumber(event.dps)} DPS${clearText(event.clear)}`;
  } else if (event.kind === "skeletons") {
    text = `${event.count} skeleton${event.count === 1 ? "" : "s"} to search`
      + (event.problems.length ? `; dropped: ${event.problems.join("; ")}` : "");
  } else {
    text = event.message ?? event.kind;
  }
  return el("li", {}, el("span", { class: "t" }, t), text);
}

// (UI10; UIBREAK3 F40) the status line said "Starting…" the whole time a search screened / probed skills (110 s; to
// the end of a run that scored nothing, its phase line already "Finished."): until the first scored build it names
// the phase the server reports, and a run that ends with none says how it ended
const runStatus = { id: null, scored: false, phase: "" };

function showRun(run, events) {
  $("run-progress").hidden = false;
  if (runStatus.id !== run.id) Object.assign(runStatus, { id: run.id, scored: false, phase: "" });
  const log = $("run-log");
  for (const event of events) {
    if (event.kind === "status" && event.message) runStatus.phase = event.message;
    if (event.kind === "progress") {
      runStatus.scored = true;
      $("run-status").textContent = `${formatNumber(event.evals_per_second)} evaluations/s across ${event.tasks} searches · `
        + `${formatNumber(event.evals)} so far · leading: ${event.leader} at ${formatNumber(event.leader_dps)} DPS (${event.phase})`;
      continue;
    }
    log.append(logLine(event));
    log.scrollTop = log.scrollHeight;
  }
  if (!runStatus.scored && run.status === "running" && !run.stopping) {
    $("run-status").textContent = runStatus.phase ? `${runStatus.phase} · no build scored yet` : "Starting…";
  }
  const elapsed = Date.now() / 1000 - run.started;
  $("run-bar").style.width = `${Math.min(100, (100 * elapsed) / Math.max(run.seconds, 1))}%`;
}

const runFailureText = (run) => (globalThis.runFailure ? runFailure(run) : "The run failed.");

async function pollRun(runId, since = 0) {
  clearTimeout(runPoll);
  let run;
  try {
    run = await api(`/api/runs/${runId}?since=${since}`);
  } catch (error) {
    $("run-status").textContent = `Lost the run: ${error.message}`;
    return;
  }
  showRun(run, run.events);
  if (run.status === "running") {
    $("run-cancel").hidden = false;
    // (UI8; UIBREAK1 F25) Stop pressed here, in another tab or before a reload: said the same on every tab
    $("run-cancel").disabled = !!run.stopping;
    $("run-cancel").textContent = run.stopping ? "Stopping…" : "Stop and keep the best so far";
    if (run.stopping) $("run-status").textContent = "Stopping: finishing the best build found so far…";
    $("optimize").disabled = true;
    runPoll = setTimeout(() => pollRun(runId, run.next), 1000);
    return;
  }
  $("run-cancel").hidden = true;
  $("run-cancel").disabled = false;
  $("run-cancel").textContent = "Stop and keep the best so far";
  $("optimize").disabled = false;
  $("run-bar").style.width = "100%";
  // (UI8; UIBREAK1 F25) how it ended, from the server's state (any tab, after a reload): not the last progress line
  const kept = run.result?.rescued ? " The best build found before your edit is on the Result page." : ""; // (UI10, A2)
  if (run.status === "cancelled") $("run-status").textContent = "Stopped: the best build so far is kept.";
  else if (kept) $("run-status").textContent = `${run.status === "error" ? runFailureText(run) : "Finished: no build was found under your edited settings."}${kept}`;
  else if (!runStatus.scored) { // (UI10; F40) no progress line ever replaced "Starting…"
    $("run-status").textContent = run.status === "error" ? runFailureText(run) : "Finished.";
  }
  // (UI10, FRESH_AUDIT A2) a run that failed after an edit still has the best build found before it: shown, with what
  // went wrong above it (rescuedNote), never only the error
  if (run.result) {
    renderResult(run.result);
    if (run.status === "error" && !run.result.rescued) $("run-result").prepend(el("p", { class: "error-text" }, runFailureText(run)));
  } else if (run.status === "error") {
    $("run-result").replaceChildren(el("p", { class: "error-text" }, "The run failed:"), el("pre", {}, run.error));
  }
}

// (UI3; THE USER 10 Dec: "if I do select an illegal combination and click optimize, nothing happens to let me know it's
// a problem ... you need some kind of obvious notification ... or preferably, don't allow illegal combinations at all")
// The request is checked a moment after each change (/api/validate: names, the schema and builder/request/legal.py's
// rule table); its errors show in a red box beside the Optimize button, which stays off until they are fixed. Rule
// warnings (a reading that isn't certain) show in amber and block nothing.
let checkTimer = null;
let checkSeq = 0;
let requestErrors = [];

function scheduleCheck() {
  clearTimeout(checkTimer);
  checkTimer = setTimeout(checkRequest, 500);
}

async function checkRequest(request = readForm()) {
  const seq = ++checkSeq;
  const unreadable = unreadableNumbers();
  let issues;
  try {
    const checked = await api("/api/validate", { method: "POST", body: request });
    issues = checked.issues;
    if (seq === checkSeq) showSquireBoxes(Boolean(checked.squire)); // (SQUIRE2)
  } catch (error) {
    issues = [{ level: "error", field: "request", message: error.message }];
  }
  const all = [...unreadable, ...issues];
  if (seq === checkSeq) showProblems(all);
  return all; // (UI8; F16: Optimize decides on this request's own check)
}

const FIELD_WORDS = { request: "", "require.passives": "Passives", main_skill: "Main skill", ascendancies: "Ascendancies" };

// (UI8; UIBREAK1 F10) a number field holding text the browser can't read as a number ("1e", "--5", "5-") shows the
// text but its value is "", so readForm sent nothing for it (Level 95, a dropped floor) with no word: each such field
// is an error at the button (Optimize doesn't start) until it is fixed or emptied
function unreadableNumbers() {
  const prefix = { resist: "Min resistance", maxhit: "Max hit taken" };
  return [...$("request-form").querySelectorAll("input")]
    .filter((input) => input.type === "number" && input.validity?.badInput)
    .map((input) => {
      const own = (input.closest("label")?.textContent ?? "").trim() || input.id;
      const group = prefix[input.id.split("-")[0]];
      return { level: "error", field: input.id, message: `${group ? `${group}, ${own}` : own}: what's typed there isn't a number (fix it or empty the box)` };
    });
}

function showProblems(issues, flash = false) {
  const box = $("request-problems");
  requestErrors = issues.filter((i) => i.level === "error");
  const warnings = issues.filter((i) => i.level === "warning" && (String(i.field).startsWith("rules.") || i.field === "budget.required")); // (MISSING9 O10)
  const line = (i) => el("li", {}, i.message);
  box.replaceChildren(...[
    requestErrors.length ? el("div", { class: "problems-errors" },
      el("strong", {}, `Can't optimize yet: ${requestErrors.length === 1 ? "this can't" : "these can't"} be met`),
      el("ul", {}, requestErrors.map(line))) : null,
    warnings.length ? el("div", { class: "problems-warnings" }, el("strong", {}, "Check"), el("ul", {}, warnings.map(line))) : null,
  ].filter(Boolean));
  box.hidden = !requestErrors.length && !warnings.length;
  // (blocked, not disabled: a click on it still flashes the problems, so a click never goes unanswered)
  $("optimize").classList.toggle("blocked", requestErrors.length > 0);
  $("optimize").setAttribute("aria-disabled", requestErrors.length ? "true" : "false");
  $("optimize").title = requestErrors.length ? "Fix the problems shown beside this button first" : (options?.tree_preview?.refusal ?? "");
  if (flash && requestErrors.length) {
    box.classList.remove("flash");
    void box.offsetWidth; // (restart the animation)
    box.classList.add("flash");
  }
}

async function optimize() {
  // (UI8; UIBREAK1 F16) decide on a check of exactly the request it would send, not the last one (up to half a second
  // old: a fix refused, an illegal edit posted, a failed start keeping it blocked); the check also covers F10's boxes
  // (TREE10UI) a server showing GGG's 1.0 preview tree is look-only: say why at the button (the server refuses too)
  // (GGG2) only while the server says the search can't run on it (refusal); with PoB on tree 1_0 Optimize starts
  if (options?.tree_preview?.refusal) {
    showIssues([{ level: "error", field: "optimize", message: options.tree_preview.refusal }]);
    showStartFailure(options.tree_preview.refusal);
    globalThis.Sounds?.play("ban");
    return;
  }
  const request = readForm();
  clearTimeout(checkTimer);
  const errors = (await checkRequest(request)).filter((issue) => issue.level === "error");
  if (errors.length) { showProblems(errors, true); globalThis.Sounds?.play("ban"); return; }
  globalThis.Sounds?.play("select"); // (UI8; F17: the one tap of a click that starts)
  try {
    const run = await api("/api/runs", { method: "POST", body: { request, id: currentId } });
    $("run-hint").textContent = "Searching. Progress streams below, and the result replaces it when the search ends.";
    $("run-log").replaceChildren();
    $("run-status").textContent = "Starting…";
    globalThis.startLive?.(run.id, request); // (UI10, A1) live.js: the form is linked by the request it sent
    pollRun(run.id);
    globalThis.go?.("run");  // (UI1) the Run page shows the progress
  } catch (error) {
    showIssues([{ level: "error", field: "optimize", message: error.message }]);
    showStartFailure(error.message); // (UI3: at the button too)
  }
}

/** (UI8; UIBREAK1 F15) The server wouldn't start the search (a run already going, ...): said as that at the button, not
 * as "can't be met", and Optimize isn't marked blocked (the next click checks again). */
function showStartFailure(message) {
  const box = $("request-problems");
  box.replaceChildren(el("div", { class: "problems-errors" }, el("strong", {}, "Couldn't start the search"),
    el("ul", {}, el("li", {}, message))));
  box.hidden = false;
  box.classList.remove("flash");
  void box.offsetWidth; // (restart the animation)
  box.classList.add("flash");
}

async function cancelRun() {
  const run = await api("/api/runs/current");
  if (run.id) await api(`/api/runs/${run.id}/cancel`, { method: "POST" });
  $("run-status").textContent = "Stopping: finishing the best build found so far…";
}

function formatPrice(price) {
  if (price == null) return "–";
  return price < 1 ? price.toFixed(3) : price.toFixed(1);
}

// (UI1 slice 3) the result page: a header (verdict, DPS headline, PoB code) and tabs, each a part of the result -------

const RESULT_TABS = [
  ["summary", "Summary", "DPS, defences and every requirement: requested vs delivered."],
  ["skills", "Skills", "Each skill with its supports, as you socket them."],
  ["gear", "Gear", "What to buy or craft for each slot, at today's prices, and why each item."],
  ["tree", "Passive tree", "The passives this build allocates."],
  ["play", "Play guide", "How to play it: the conditions the DPS counts on, and the campaign choices."],
  ["labels", "Labels & assumptions", "Every number assumed, labelled or left out by PoB, and how to test it in game."],
  ["search", "Search", "Keep working on this build, the skeletons searched and the search's own notes."],
];
let resultTab = sessionStorage.getItem("resultTab") || "summary";

/** A tablist (arrow keys move between tabs, as WAI-ARIA tabs do) over the given panels: [[key, label, purpose, nodes, count]] */
function tabbed(panels) {
  const list = el("div", { class: "tabs", role: "tablist", "aria-label": "Parts of the result" });
  const body = el("div", { class: "tab-panels" });
  const buttons = [];
  if (!panels.some(([key]) => key === resultTab)) resultTab = panels[0][0];
  const select = (key, focus = false) => {
    resultTab = key;
    sessionStorage.setItem("resultTab", key);
    for (const button of buttons) {
      const on = button.dataset.tab === key;
      button.setAttribute("aria-selected", String(on));
      button.tabIndex = on ? 0 : -1;
      if (on && focus) button.focus();
    }
    for (const panel of body.children) panel.hidden = panel.dataset.tab !== key;
    if (typeof resultTree !== "undefined") resultTree?.redraw?.();
  };
  for (const [key, label, purpose, nodes, count] of panels) {
    const button = el("button", { type: "button", role: "tab", class: "tab", id: `tab-${key}`, "aria-controls": `panel-${key}`,
      "data-tab": key, onclick: () => select(key) }, label, count ? el("span", { class: "tab-count" }, String(count)) : null);
    buttons.push(button);
    list.append(button);
    body.append(el("section", { class: "tab-panel", role: "tabpanel", id: `panel-${key}`, "aria-labelledby": `tab-${key}`, "data-tab": key },
      el("p", { class: "tab-purpose" }, purpose), nodes));
  }
  list.addEventListener("keydown", (event) => {
    const at = buttons.findIndex((b) => b.dataset.tab === resultTab);
    const move = { ArrowRight: 1, ArrowLeft: -1, Home: -at, End: buttons.length - 1 - at }[event.key];
    if (move === undefined) return;
    event.preventDefault();
    select(buttons[(at + move + buttons.length) % buttons.length].dataset.tab, true);
  });
  select(resultTab);
  return [list, body];
}

// The labels every result's numbers carry, as badges wherever they appear (the user's rule: assumptions stay visible)
const LABEL_WORDS = /\b(UNVERIFIED|RE-CHECK|LOW|MEDIUM-LOW|MEDIUM|HIGH|ASSUMED|1\.0 preview\*?)\b/g;

function markLabels(root) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: (node) => (node.parentElement.closest(".label, textarea, button, .tipcard") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
  });
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const node of nodes) {
    const text = node.nodeValue;
    LABEL_WORDS.lastIndex = 0;
    if (!LABEL_WORDS.test(text)) continue;
    const out = document.createDocumentFragment();
    let at = 0;
    LABEL_WORDS.lastIndex = 0; // test() above moved it past the first label; matchAll starts from it
    for (const match of text.matchAll(LABEL_WORDS)) {
      out.append(text.slice(at, match.index),
        el("span", { class: `label label-${match[1].toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/-$/, "")}` }, match[1]));
      at = match.index + match[0].length;
    }
    out.append(text.slice(at));
    node.replaceWith(out);
  }
}

/** (SQUIRE2) A Squire whose gear nobody gave: his number is too low, said beside it, never a plain 0. */
function squireNote(note) {
  return note ? el("p", { class: "warnings squire-missing" }, note) : null;
}

/** (SQUIRE2) Check a build: the damage shown is the Squire's own, when he deals more than the skill the build was saved on. */
function squireDpsNote(result) {
  const squire = result.squire;
  if (!squire?.dps) return null;
  return el("p", { class: "hint squire-dps" },
    "This damage is your Squire's. Path of Building counts one of his skills, one hit a use; Optimize counts all of them. "
    + `Your code was saved on ${result.mainSkill || "another skill"}, which deals ${formatNumber(squire.saved_dps || 0)}.`);
}

/** (SQUIRE2) What your Squire wears (result.squire_gear, result.squire): his items as cards, his skills, where they go. */
function squireSection(result) {
  const squire = result.squire;
  if (!squire) return null;
  const items = Object.entries(result.squire_gear ?? {});
  const price = (item) => (item.copy_of_yours ? "a second copy of your own weapon" : item.confidence === "owned" ? "yours"
    : item.price == null ? "" : item.price ? `${formatPrice(item.price)} divine` : "found: a white base");
  const card = ([slot, item]) => el("li", { class: "owned-card" },
    item.card && globalThis.ItemCard ? ItemCard.render(item.card, { compact: true })
      : el("div", {}, el("strong", {}, item.name), item.name === item.base ? null : ` (${item.base})`,
        item.affixes?.length ? el("div", { class: "note" }, item.affixes.join(" · ")) : null),
    el("div", { class: "owned-side" }, el("strong", {}, slot), price(item)));
  return el("div", { class: "result-section squire-gear" }, el("h3", {}, "Your Squire's gear"),
    el("p", { class: "hint" }, `${squire.where}. ${squire.check ?? ""}`),
    squireNote(squire.note),
    squire.pasted ? el("p", { class: "note" }, squire.pasted) : null,
    items.length ? el("ul", { class: "owned-list" }, items.map(card)) : null,
    squire.free_slots?.length ? el("p", { class: "hint" }, `Free choice: ${squire.free_slots.join(", ")}. Nothing the tool found there adds `
      + "damage, so wear what keeps him alive (Life, Resistances).") : null,
    squire.untried?.length ? el("p", { class: "hint" }, `Not looked at: ${squire.untried.join(", ")}. The search ran out of time `
      + "before these; a longer one chooses them.") : null,
    el("p", {}, el("strong", {}, "His skills: "), squire.skills.flatMap((name, i) => [i ? ", " : "", tipThing("skills", name)]),
      ...(squire.supports?.length ? [" · with ", ...squire.supports.flatMap((name, i) => [i ? ", " : "", tipThing("supports", name)])] : [])));
}

function skillCards(result) {
  const groups = result.groups.filter((g) => g.enabled && g.gems?.length);
  if (!groups.length) return [el("p", { class: "hint" }, "No skills in this build.")];
  const gemRow = (gem, support) => el("li", { class: `gem-row${support ? " support" : ""}` },
    globalThis.Art ? Art.icon(support ? "gem" : "skill", gem.name, support ? 26 : 40) : null,
    tipThing("skills", gem.name),
    gem.level ? el("span", { class: "gem-level hint" }, `level ${gem.level}${gem.quality ? `, ${gem.quality}% quality` : ""}`) : null);
  return [el("div", { class: "skill-cards" }, groups.map((g) => {
    const [first, ...rest] = g.gems;
    const flags = [g.main ? "main skill" : null, g.fromItem ? grantedFrom(g).trim().replace(/[()]/g, "") : null,
      g.fullDPS && !g.main ? "counted in Full DPS" : null, g.set1 === false ? "weapon set 2" : null].filter(Boolean);
    return el("article", { class: `skill-card${g.main ? " main" : ""}` },
      // (FINALIZE12: a gem after the first is drawn as a support only when it is one: a Mark socketed in Hand of Chayula,
      // a curse in Blasphemy or a spell in a meta gem is a skill the group triggers or applies)
      el("ul", { class: "gem-list" }, gemRow(first, false), rest.map((gem) => gemRow(gem, gem.support !== false))),
      flags.length ? el("div", { class: "skill-flags" }, flags.map((f) => el("span", { class: "kind" }, f))) : null);
  }))];
}

/** "Druid · Oracle": the class, then the ascendancy when there is one (never the ascendancy twice). */
function classLine(s) {
  return [...new Set([s.className, s.ascendClassName].filter(Boolean))].join(" · ");
}

// (UI10; AUDIT107's A67-532) a run from a build promises never to return a worse one; this result wasn't held against it
// (Run's floor_check; web/runs.py start_compared reads it the same way). At the headline, not only among the notes
function notCompared(result) {
  const floor = result.floor?.start ?? result.floor;
  if (floor?.compared !== false) return null;
  if (result.floor.worse) return el("div", { class: "verdict bad not-compared", role: "alert" },  // (SEARCHB49: Run.against_start)
    el("strong", {}, "WORSE THAN YOUR OWN BUILD"), `: ${result.floor.worse}.`);
  const why = floor.why || "no reason given", was = result.request?.origin?.dps;
  return el("div", { class: "verdict bad not-compared", role: "alert" }, el("strong", {}, "NOT COMPARED"),
    ` with the build you started from: ${why}${/[.!?]$/.test(why) ? "" : "."}`
    + (floor.kept ? "" : " So this result may be worse than that build."
      + (typeof was === "number" ? ` Its own saved result showed ${formatNumber(was)} DPS.` : "")));
}

function resultHeader(result) {
  const s = result.summary;
  const verdict = result.feasible
    ? el("div", { class: "verdict ok" }, "Every requirement is met."  // (SEARCHB47: a required skill kept but not pressed, said here)
      + (result.required_idle?.length ? ` ${result.required_idle.join(", ")}: in the build as you asked, but not used in the boss fight.` : ""))
    : el("div", { class: "verdict bad" }, result.status === "invalid" ? "The request has errors:"
      : result.partial ? "This build isn't finished."  // (SEARCHB46: the search's own build, its finish failed)
      : result.status === "stopped" ? "Stopped before any build was found."  // (SEARCH73, F26: not judged)
      : result.out_of_memory ? "Not enough memory: this PC ran out of memory before the search had a build."  // (SEARCHB47)
      : result.status === "unfinished" ? "Not finished: the search's time ran out before it had a build."  // (FINALIZE2, F39)
      : result.status === "handed over" ? "This build couldn't be finished."  // (UI10: Run.result_handed, _finish_left)
      : "Infeasible: no build met every requirement.",
      el("ul", {}, (result.reasons || []).map((r) => el("li", {}, r)),
        (result.relaxations || []).map((r) => el("li", {}, `Cheapest relaxation: ${r}`))));
  const codeBox = el("details", { class: "code-box" }, el("summary", {}, "PoB code"),
    el("div", { class: "code-row" }, el("textarea", { rows: 3, readonly: true, "aria-label": "PoB code" }, userCode(result))),
    ...leftOutNote(result));
  if (!s) return [verdict, notCompared(result), result.code ? codeBox : null].filter(Boolean);
  // (UI10, FRESH_AUDIT A2) the search after an edit gave no build: this one is from before it, judged by the settings then
  const rescued = result.rescued ? el("div", { class: "verdict bad rescued", role: "alert" },
    `${result.rescued.why[0].toUpperCase()}${result.rescued.why.slice(1)}. This is the best build found before that edit, `
    + "judged by the settings from before it"
    + (result.rescued.changed?.length ? ` (not applied: ${result.rescued.changed.map((key) => globalThis.fieldName?.(key) ?? key).join(", ")}).` : ".")) : null;
  const main = (result.groups || []).find((g) => g.main)?.gems?.[0]?.name;
  const copy = el("button", { type: "button", class: "primary", onclick: async (event) => {
    await navigator.clipboard.writeText(userCode(result));
    event.target.textContent = "Copied";
  } }, "Copy PoB code");
  const badge = result.verified
    ? el("span", { class: "badge" }, "verified: reloads to the same numbers")
    : el("span", { class: "badge bad" }, "did not reload identically");
  return [el("div", { class: "result-hero" },
    globalThis.Art ? Art.portrait(s.className, s.ascendClassName, 96, "hero-portrait") : null,  // (UI2)
    main && globalThis.Art ? Art.icon("skill", main, 64, "hero-icon") : null,
    el("div", { class: "hero-text" },
      el("div", { class: "hero-build" }, `${classLine(s)}, level ${s.level}`,
        main ? [" · ", tipThing("skills", main)] : null),
      el("div", { class: "hero-dps" }, formatNumber(result.dps.full), el("span", { class: "hero-unit" }, " DPS"),
        el("span", { class: "hint" }, ` full · main skill ${formatNumber(result.dps.main)}`
          + (result.clear ? ` · clear ~${formatNumber(result.clear.score)} (approximate)` : "")
          + (result.objective ? ` · goal: ${pretty(result.objective.goal)}` : ""))),
      // (UI9; F31) what the headline counts, and why PoB / Check a build read the code differently
      el("div", { class: "hint dps-basis" }, "The search's DPS: PoB with the search's assumptions"
        + (typeof result.dps.pob_full === "number" ? ` (${formatNumber(result.dps.pob_full)} in PoB with them)` : "")
        + ", conditions at their share of the fight. ", el("span", { title: RESULT_DPS_NOTE }, "Pasting the code into PoB or Check a build shows it without them: the number can differ a lot.")),
      el("div", { class: "hint" }, `${result.label} · ${s.allocated} passives + ${s.ascendancyAllocated} ascendancy`),
      result.late_finish ? el("div", { class: "hint late-finish" }, result.late_finish) : null, // (run.py late_finish)
      madeWithLine(result),
      pricesLine(result),
      ascendancyNodesLine(result)),
    el("div", { class: "hero-actions" }, copy, badge)),
  ...[rescued, notCompared(result)].filter(Boolean),
  verdict,
  // (ADVICE1: a much higher-DPS setup the named-main rule kept out; AUDIT91 A67-243: only when there is one, never a
  // null into replaceChildren, which prints it as the word "null")
  ...(result.alternative_advice ? [alternativeAdvice(result.alternative_advice)] : []), // (an older saved result's)
  // (MAINRULE2; THE USER 19 Dec, "One list, flag + variant") each skill's share, the flags and the variants
  ...(result.required_skills ? [requiredSkillsView(result.required_skills)] : []),
  codeBox];
}

// (MAINRULE2; THE USER 19 Dec, card "One list, flag + variant (Recommended)") result.required_skills (run.py
// required_skills_view): {table: {rows: [{skill, required, dps, share, flagged, parts}], note}, flagged: [...],
// variants: {skill: {found, dps, change, text, changes}}}. A FLAG only, never a failure: the delivered build is the
// highest-DPS one found; a flagged required skill gets the best variant the search saw where it carries the damage
function requiredSkillsView(view) {
  const table = view.table || {};
  // (MAINRULE4, the manager's 05:00 decision) "Involved in" (overlapping: what a skill triggers / primes; the flags read
  // it) beside "Own damage" (each source once: sums to 100%)
  const hasOwn = (table.rows || []).some((r) => typeof r.own === "number");
  const rows = (table.rows || []).map((r) => el("tr", { class: r.flagged ? "flagged" : "" },
    el("td", {}, r.skill, r.required ? el("span", { class: "badge" }, "required") : null,
      r.flagged ? el("span", { class: "badge bad", title: "A skill the search added deals more damage than this one" }, "minor") : null),
    el("td", { class: "num" }, formatNumber(r.dps)),
    el("td", { class: "num" }, `${Math.round((r.share || 0) * 100)}%`),
    ...(hasOwn ? [el("td", { class: "num" }, formatNumber(r.own || 0)),
      el("td", { class: "num" }, `${Math.round((r.own_share || 0) * 100)}%`)] : []),
    el("td", { class: "hint" }, (r.parts || []).map((p) => `${p.name} ${formatNumber(p.dps)}${p.why ? ` (${p.why})` : ""}`).join(" · "))));
  const variants = (view.flagged || []).map((skill) => {
    const v = (view.variants || {})[skill];
    if (!v) return null;
    const ch = v.changes || {};
    const items = [];
    for (const s of ch.skills_added || []) items.push(`Adds ${s.skill}${s.supports?.length ? ` with ${s.supports.join(", ")}` : ""}`);
    if (ch.skills_dropped?.length) items.push(`Drops ${ch.skills_dropped.join(", ")}`);
    for (const s of ch.supports || []) items.push(`${s.skill}: ${[s.add?.length ? `adds ${s.add.join(", ")}` : "",
      s.remove?.length ? `removes ${s.remove.join(", ")}` : ""].filter(Boolean).join("; ")}`);
    for (const g of ch.gear || []) items.push(`${g.slot}: ${g.alternative || "empty"} (this build: ${g.delivered || "empty"})`);
    for (const p of ch.press || []) items.push(`Uses ${p.skill} ${p.alternative} times a second (this build: ${p.delivered})`);
    return el("details", { class: "alt-advice" },
      el("summary", {}, v.found ? `Variant where ${skill} carries the damage: ${formatNumber(v.dps)} DPS`
        + (typeof v.change === "number" ? ` (${v.change < 0 ? "" : "+"}${Math.round(v.change * 100)}%)` : "")
        : `No variant where ${skill} carries the damage`),
      el("p", { class: "hint" }, v.text),
      items.length ? el("ul", {}, items.map((r) => el("li", {}, r))) : null);
  });
  return el("details", { class: "required-skills", open: (view.flagged || []).length > 0 },
    el("summary", {}, "Damage by skill" + ((view.flagged || []).length
      ? ` · ${view.flagged.join(", ")} flagged as a minor part (a flag, not a failure)` : "")),
    el("table", { class: "share-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "Skill"),
        el("th", { title: "What it deals, triggers or primes; a source can count for several skills" }, hasOwn ? "Involved in" : "Boss DPS"),
        el("th", {}, "Share"),
        ...(hasOwn ? [el("th", { title: "Each source once, for the skill that deals it: sums to 100%" }, "Own damage"),
          el("th", {}, "Own share")] : []),
        el("th", {}, "Counts"))),
      el("tbody", {}, rows)),
    table.note ? el("p", { class: "hint" }, table.note + ".") : null,
    ...variants.filter(Boolean));
}

// (ADVICE1; THE USER 12 Dec: "provide some alternative advice when delivering the results if it finds a way to do
// significantly more damage using a different setup") result.alternative_advice (run.py / advice.py): shown as advice,
// never as the delivered build; null when the search saw nothing at least its margin (25%) better
function alternativeAdvice(a) {
  if (!a) return null;
  const ch = a.changes || {};
  const rows = [];
  for (const s of ch.skills_added || []) rows.push(`Adds ${s.skill}${s.supports?.length ? ` with ${s.supports.join(", ")}` : ""}`);
  if (ch.skills_dropped?.length) rows.push(`Drops ${ch.skills_dropped.join(", ")}`);
  for (const s of ch.supports || []) rows.push(`${s.skill}: ${[s.add?.length ? `adds ${s.add.join(", ")}` : "",
    s.remove?.length ? `removes ${s.remove.join(", ")}` : ""].filter(Boolean).join("; ")}`);
  for (const g of ch.gear || []) rows.push(`${g.slot}: ${g.alternative || "empty"} (this build: ${g.delivered || "empty"})`);
  for (const p of ch.press || []) rows.push(`Uses ${p.skill} ${p.alternative} times a second (this build: ${p.delivered})`);
  if (ch.read && !["skills_added", "skills_dropped", "supports", "gear", "press"].some((k) => ch[k]?.length))
    rows.push("Same gems and items as this build: the difference is in how it's played.");  // (POE2T24601, bt8)
  if (typeof ch.main_time === "number") rows.push(`${a.named_main} gets ${Math.round(ch.main_time * 100)}% of your time in it`);
  if (ch.read === false) rows.push("Its exact gems and items weren't recorded (read as a what-if).");
  // (the manager 13 Dec 14:57: compared on this build's requirement basis) what it misses too, each no worse
  if (a.also_misses?.length) rows.push(`Like this build it also misses ${a.also_misses.join(", ")} (each by no more than this build)`);
  const sources = (a.sources || []).map((x) => `${x.name} ${formatNumber(x.dps)} (${Math.round((x.share || 0) * 100)}%)`).join(" · ");
  return el("details", { class: "alt-advice" },
    el("summary", {}, `Alternative advice: ${formatNumber(a.dps)} DPS`
      + (typeof a.gain === "number" ? ` (+${Math.round(a.gain * 100)}%)` : "") + `, but it breaks your ${a.named_main} rule`),
    el("p", { class: "hint" }, a.breaks + `. Confidence ${a.confidence}: a mid-search reading, not a finished build.`
      + (a.mode === "main" ? " Read as the main group's DPS only (the search's mid-run scoring), so it errs low." : "")),
    sources ? el("p", { class: "hint" }, `Its damage: ${sources}`) : null,
    rows.length ? el("ul", {}, rows.map((r) => el("li", {}, r))) : null);
}

// (UI7; BUILDTEST4) the ascendancy passives the build took (result.ascendancy_nodes): notables and keystones by name
// (PoB's own open their hover card), the small ones counted; a 1.0 ascendancy's (virtual) marked with the asterisk
function ascendancyNodesLine(result) {
  const nodes = result.ascendancy_nodes || [];
  if (!nodes.length) return null;
  // (UI10; UIBREAK3 F42) a choose-one option taken (option_of: its parent, from the server) is named beside its
  // parent, 'Lead the Crusade (Crusade of Faith)', not counted among the small passives
  const chosen = {};
  for (const n of nodes) if (n.option_of) (chosen[n.option_of] ??= []).push(n.name);
  const parentTaken = new Set(nodes.filter((n) => chosen[n.name]).map((n) => n.name));
  // (QUEST1; THE USER 14 Dec, "Offer them, labelled") a passive the game hides until a quest is done (n.quest: its
  // label) is always named, small or not, with "needs a quest" beside it and the quest in its hover title
  const named = nodes.filter((n) => n.virtual || n.quest || n.type === "Notable" || n.type === "Keystone" || chosen[n.name]
    || (n.option_of && !parentTaken.has(n.option_of)));
  const small = nodes.filter((n) => !named.includes(n) && !(n.option_of && parentTaken.has(n.option_of))).length;
  const parts = [];
  named.forEach((n, i) => {
    if (i) parts.push(" · ");
    parts.push(n.virtual ? el("span", { class: "asc-node preview", title: options?.preview_note || "*1.0 preview" }, `${n.name}*`)
      : el("span", { class: "asc-node" }, tipThing("passives", n.name)));
    for (const option of chosen[n.name] || []) parts.push(" (", el("span", { class: "asc-node asc-option" }, tipThing("passives", option)), ")");
    if (n.quest) parts.push(" ", el("span", { class: "asc-node asc-quest", title: n.quest }, "(needs a quest: " + n.quest.replace(/^.*?: needs the quest /, "").replace(/ first$/, "") + ")"));
  });
  if (small) parts.push(`${named.length ? " · " : ""}${small} small passive${small === 1 ? "" : "s"}`);
  return el("div", { class: "hero-ascendancy" }, el("strong", {}, `${result.summary.ascendClassName || "Ascendancy"}: `), ...parts);
}

// (UI12; SEARCHB30 via the manager 12 Dec 10:26 / 12:02: 11 Dec results reload at 0 DPS today under a newer Mana
// model) A reloaded saved result says what made it beside what the tool runs now, and when they differ, plainly that
// it was made by an older version and what differs (the code version, the rules, the tree, the game data, PoB's data):
// its DPS is the one saved THEN. result.made_with: the result's stamp (SEARCHB30; none on results saved before it);
// result.made_now: the server's (app.made_now). A fresh result (no saved_as) says nothing.
const MADE_PARTS = [["commit", "code version"], ["rules", "rules"], ["tree", "passive tree"], ["game_data", "game data"]];
function madeDiffs(then, now) {
  if (!then || !now) return [];
  const out = [];
  for (const [key, label] of MADE_PARTS) {
    if (then[key] != null && now[key] != null && then[key] !== now[key]) out.push(`${label} ${then[key]} → ${now[key]}`);
  }
  const pob = (p) => (p ? [p.pob_commit, p.overlay ? p.overlay_stamp || p.overlay_folder : "no 1.0 overlay"].filter(Boolean).join(", ") : null);
  if (pob(then.pob_data) && pob(now.pob_data) && pob(then.pob_data) !== pob(now.pob_data)) out.push(`PoB data ${pob(then.pob_data)} → ${pob(now.pob_data)}`);
  if (then.dirty) out.push("made from uncommitted code");
  return out;
}
function madeWithLine(result) {
  if (!result.saved_as) return null;
  const saved = `The DPS above is the one saved with this result (${formatNumber(result.dps?.full)}).`;
  if (!result.made_with) {
    return el("div", { class: "hint made-with older" }, `${saved} It was made by an older version of the tool (before results `
      + "recorded what made them): the tool may read this build differently today. Run it again (the Search tab's Keep working) for "
      + "today's number.");
  }
  const diffs = madeDiffs(result.made_with, result.made_now);
  if (diffs.length) {
    return el("div", { class: "hint made-with older" }, `${saved} It was made by an older version of the tool (${diffs.join("; ")}): `
      + "the tool may read this build differently today. Run it again (the Search tab's Keep working) for today's number.");
  }
  return el("div", { class: "hint made-with" }, `${saved} Made by the version the tool runs now`
    + (result.made_with.commit ? ` (${result.made_with.commit})` : "") + ".");
}

function renderResult(result) {
  const section = (title, ...children) => el("div", { class: "result-section" }, el("h3", {}, title), ...children);
  const tab = Object.fromEntries(RESULT_TABS.map(([key]) => [key, []]));
  const counts = {};
  if (result.unfinished?.length) tab.summary.push(unfinishedSection(result));
  if (result.summary) {
    if (result.squire?.note) tab.summary.push(squireNote(result.squire.note)); // (SQUIRE2)
    tab.summary.push(statTiles(result.stats, result.dps.full, result.clear?.score), ...checksTable(result.checks));
    if (result.focus) tab.summary.push(focusSection(result));
    if (result.code && result.saved_as) tab.search.push(keepWorkingSection(result));
    if (result.shopping) {
      tab.gear.push(shoppingSection({ ...result.shopping, level: result.request?.level }));
    } else {
      const gear = Object.entries(result.gear).sort();
      tab.gear.push(section(`Gear · ${result.spent.toFixed(2)} divine`,
        simpleTable(["Slot", "Item", "Base", { label: "Price (div)", num: true }, "Confidence"],
          gear.map(([slot, g]) => [slot,
            el("div", {}, g.unique || g.rare ? g.name : `${g.name} (normal)`,
              g.affixes?.length ? el("div", { class: "note" }, g.affixes.join(" · ")) : null,
              g.runes?.length ? el("div", { class: "note" }, `Sockets: ${g.runes.join(", ")}`) : null,
              g.anoints?.length ? el("div", { class: "note" }, `Anointed: ${g.anoints.join(", ")}`) : null),
            g.base, formatPrice(g.price), g.confidence]))));
    }
    const his = squireSection(result); // (SQUIRE2)
    if (his) tab.gear.push(his);
    counts.gear = Object.keys(result.gear || {}).length;
    if (result.why_items && Object.keys(result.why_items).length) {
      // (SEARCHC1) what each item does for the build: DPS and floors with it vs a plain base, and the runner-up
      const pct = (v) => (v == null ? "–" : `${v >= 0 ? "+" : ""}${(v * 100).toFixed(1)}%`);
      tab.gear.push(section("Why each item",
        simpleTable(["Slot", "Item", "Why", { label: "DPS vs plain base", num: true }, "Best other candidate"],
          Object.entries(result.why_items).sort().map(([slot, w]) => [slot, w.item, w.reason, pct(w.dps_change),
            w.runner_up ? `${w.runner_up.name} (score ${w.runner_up.score_vs_chosen >= 0 ? "+" : ""}${w.runner_up.score_vs_chosen})` : "–"]))));
    }
    tab.gear.push(...(result.timeless_seeds || []).map((found) => seedSection(found, result)));
    tab.skills.push(...skillCards(result));
    counts.skills = result.groups.filter((g) => g.enabled && g.gems?.length).length;
    tab.tree.push(el("div", { class: "result-tree-slot" }));
    counts.tree = result.summary.allocated + result.summary.ascendancyAllocated;
    if (result.checklist) tab.labels.push(checklistSection(result));
    if (result.assumptions?.length) {
      tab.labels.push(section("Assumptions * (PoB doesn't model these)",
        simpleTable(["Assumption", { label: "Value", num: true }, "Basis", "Confidence"],
          result.assumptions.map((a) => [`${a.label} *`, formatNumber(a.value), a.basis ?? "", a.confidence ?? "–"]))));
    }
    if (result.blind_spots?.length) {
      tab.labels.push(section(`PoB ignores ${result.blind_spots.length} line${result.blind_spots.length === 1 ? "" : "s"} or gem stat${result.blind_spots.length === 1 ? "" : "s"} on this build`,
        el("p", { class: "hint" }, "Path of Building can't calculate these, so the numbers above leave them out "
          + "(they may help or hurt more than shown). Besides the lines PoB's parser ignores, this lists lines it "
          + "parses into something no calculation reads (no-op) and gem stats it never reads (gem stat)."),
        simpleTable(["Where", "Line", "Correction"], result.blind_spots.map((b) => [b.source, b.line,
          !b.corrected_by ? (b.kind ? `not modeled (${b.kind}): ${b.reason}` : "not modeled")
            : b.as.length ? `* counted as: ${b.as.join("; ")} (${b.confidence})`
            : "no effect on the DPS or defences calculated here"]))));
    }
    counts.labels = (result.assumptions?.length || 0) + (result.blind_spots?.length || 0) + (result.checklist?.length || 0);
    if (result.play_guide?.length) {
      tab.play.push(section("How to play it *",
        el("p", { class: "hint" }, "Conditions the player or the fight decides, each switched for one recalculation of "
          + "the finished build. Rows the headline DPS counts give the DPS without them; the others give the DPS if "
          + "they hold. Player-controlled ones are assumed played as shown."),
        simpleTable(["Condition", "Kind", { label: "DPS with", num: true }, { label: "DPS without", num: true },
          "In the headline", "What you do", "Confidence"], result.play_guide.map((r) => [
          r.label + " *", r.kind, formatNumber(r.dps_with), formatNumber(r.dps_without), r.counted ? "yes" : "no",
          r.play, r.confidence]))));
      counts.play = result.play_guide.length;
    }
    if (result.conditions.length) {
      tab.play.push(section("Conditions turned on (the build sustains them)",
        simpleTable(["Condition", "Evidence"], result.conditions.map((c) => [
          c.label + (c.value === true ? "" : ` = ${formatNumber(c.value)}`), c.evidence]))));
    }
    const quests = Object.entries(result.quests || {}).filter(([, v]) => v !== "None");
    if (quests.length) {
      tab.play.push(section("Campaign reward choices",
        simpleTable(["Quest", "Choice"], quests.map(([q, v]) => [q, v.replaceAll("\n\t", "; ")]))));
    }
  }
  if (result.notes?.length) {
    tab.labels.push(section("Notes from the search", ...result.notes.map((note) => el("p", { class: "note-line" }, note))));
    counts.labels = (counts.labels || 0) + result.notes.length;
  }
  if (result.probes?.length) {
    tab.search.push(section("Skeletons searched",
      simpleTable(["Skeleton", { label: "DPS", num: true }, { label: "Clear (approx.)", num: true }, "Short of"],
        result.probes.map((p) => [p.skeleton, formatNumber(p.dps), formatNumber(p.clear), p.deficits.join(", ") || "–"]))));
  }
  tab.search.push(el("p", { class: "hint" }, `${formatNumber(result.evaluations)} PoB evaluations in ${result.seconds}s `
    + `(${formatNumber(result.evals_per_second)}/s on ${result.workers} workers)`
    + (result.saved_as ? ` · saved as ${result.saved_as}` : "")));
  for (const key of Object.keys(tab)) if (!tab[key].length) tab[key].push(el("p", { class: "hint" }, "Nothing here for this result."));
  const panels = RESULT_TABS.filter(([key]) => key !== "tree" || result.summary)
    .map(([key, label, purpose]) => [key, label, purpose, tab[key], counts[key]]);
  $("run-result").replaceChildren(...resultHeader(result), ...tabbed(panels));
  markLabels($("run-result"));
  globalThis.Tips?.keywordize($("run-result"));  // (UI1) the game's keywords in notes and rows open their card
}

// (SEARCHD1, the user 24 Nov: partial beats empty, and say what wasn't finished) what the time budget cut off ------------

function unfinishedSection(result) {
  return el("div", { class: "result-section unfinished" },
    el("h3", {}, "Not finished"),
    el("p", { class: "hint" }, "The search's time ran out while it worked on these. The build keeps what each step had "
      + "reached (a partly filled item beats an empty slot). Continue, below, runs the search again from this exact "
      + "build, and never returns anything worse than it, unless that result says NOT COMPARED."),
    el("ul", {}, result.unfinished.map((row) => el("li", {}, row.text))));
}

// (SEARCHD1) Continue, and optimize one part, from a finished result ---------------------------------------------

// Default minutes for one part (time budgets, not game numbers): loading and settling a build takes 60-90 s on a busy
// PC (the app check, POE2T8202 / 8207), so each kind gets its rounds' time on top of that; the tree draws on every worker
const PART_MINUTES = { item: 3, flask: 2, jewel: 3, jewels: 6, group: 3, tree: 6 };

function slotKind(slot) {
  if (/^(Flask|Charm) /.test(slot)) return "flask";
  if (/^Jewel /.test(slot) || / Jewel Socket /.test(slot)) return "jewel";
  return "item";
}

/** (FINALIZE12) A group's supports: its gems after the first that are support gems (a socketed Mark or spell isn't). */
function supportCount(g) {
  return g.gems.slice(1).filter((gem) => gem.support !== false).length;
}

function focusParts(result) {
  // Every part the page offers, grouped: the gear slots, flasks and charms, jewel sockets (each by what it holds), each
  // skill group the player fills, and the tree
  const kinds = { item: [], flask: [], jewel: [] };
  for (const slot of Object.keys(result.gear || {}).sort()) {
    const kind = slotKind(slot);
    const where = kind === "jewel" ? `jewel socket ${slot.replace(/^Jewel /, "")}` : slot;
    kinds[kind].push({ label: `${result.gear[slot].name} (${where})`, kind, focus: { kind: "slot", slot } });
  }
  const groups = (result.groups || []).filter((g) => g.enabled && !g.fromItem && g.gems?.length).map((g) => ({
    label: `${g.gems[0].name}${g.main ? " (main skill)" : ""}: ${supportCount(g)} support${supportCount(g) === 1 ? "" : "s"}`,
    kind: "group", focus: { kind: "group", skill: g.gems[0].name, group: g.index } }));
  // (JEWEL9) one more full jewel round over every jewel, the tree's jewel sockets and the items its trials change
  kinds.jewel.unshift({ label: "One more jewel round (every jewel, new jewel sockets, Cadigan's Epiphany, Zarokh's Gift)",
    kind: "jewels", focus: { kind: "jewels" } });
  return [["Gear", kinds.item], ["Flasks and charms", kinds.flask], ["Jewels", kinds.jewel],
    ["A skill's supports", groups],
    ["The tree", [{ label: "The passive tree (and ascendancy)", kind: "tree", focus: { kind: "tree" } }]]];
}

/** (UI9; UIBREAK2 F27) A minutes box's problem, or null: the Build page's rule (F10: text that isn't a number is
 * refused, nothing sent), and the server's range, whole minutes 1-240 (it used to send 5 for 0, "1e" or nothing, and
 * pass 2.5 on to a raw server error). */
function minutesProblem(text, unreadable = false) {
  const value = String(text ?? "").trim();
  if (unreadable) return "What's typed in the minutes box isn't a number: fix it or type a whole number from 1 to 240.";
  if (!value) return "Type how many minutes to search: a whole number from 1 to 240.";
  const minutes = Number(value);
  if (!Number.isInteger(minutes) || minutes < 1 || minutes > 240) return `The search time must be a whole number of minutes from 1 to 240 (not ${value}).`;
  return null;
}

function keepWorkingSection(result) {
  const minutes = el("input", { type: "number", min: 1, max: 240, value: Math.min(result.request?.effort_minutes || 5, 240),
    class: "minutes" });
  const partMinutes = el("input", { type: "number", min: 1, max: 240, class: "minutes" });
  const status = el("span", { class: "hint" });
  const groups = focusParts(result).filter(([, list]) => list.length);
  const choices = groups.flatMap(([, list]) => list);
  const select = el("select", { onchange: () => { partMinutes.value = PART_MINUTES[choices[Number(select.value)].kind]; } },
    groups.map(([label, list]) => el("optgroup", { label }, list.map((p) => el("option", { value: choices.indexOf(p) }, p.label)))));
  partMinutes.value = choices.length ? PART_MINUTES[choices[0].kind] : 3;
  const start = async (focus, chosen) => {
    const problem = minutesProblem(chosen.value, chosen.validity?.badInput);
    status.classList.toggle("error-text", Boolean(problem));
    if (problem) { status.textContent = problem; chosen.focus?.(); return; } // (UI9; F27) nothing is sent
    status.textContent = "";
    try {
      const run = await api("/api/runs/continue", { method: "POST",
        body: { result: result.saved_as, minutes: Number(chosen.value), focus } });
      $("run-hint").textContent = focus ? "Optimizing one part of this build; everything else is held as it is."
        : "Continuing from this exact build. The result is never worse than it, unless it says NOT COMPARED at the top.";
      $("run-log").replaceChildren();
      $("run-status").textContent = "Starting…";
      pollRun(run.id);
      globalThis.go?.("run");  // (UI1) the Run page shows the progress; this result stays on the Result page until the new one ends
    } catch (error) {
      status.classList.add("error-text");
      status.textContent = error.message;
    }
  };
  return el("div", { class: "result-section keep-working" },
    el("h3", {}, "Keep working on this build"),
    el("p", { class: "hint" }, "Both start a new run from this exact build (its PoB code, the same request) and never "
      + "return anything worse than it: if nothing better turns up, you get this build back. If this build couldn't be "
      + "scored in time, the new result says NOT COMPARED at the top. Loading the build takes a minute or so of the time."),
    el("div", { class: "focus-row" },
      el("button", { type: "button", onclick: () => start(null, minutes) }, "Continue the whole build"), "for", minutes,
      "minutes", el("span", { class: "hint" }, "searches every part again, starting here")),
    el("div", { class: "focus-row" }, select,
      el("button", { type: "button", onclick: () => start(choices[Number(select.value)].focus, partMinutes) },
        "Optimize this part only"), "for", partMinutes, "minutes",
      el("span", { class: "hint" }, "everything else is held as it is; a change the game or your request forces is named in the result")),
    status);
}

function focusSection(result) {
  // A one-part run's before / after: the part itself, and the whole build's DPS
  const f = result.focus;
  const gearText = (g) => (g ? `${g.name} (${g.base})${g.affixes?.length ? ": " + g.affixes.join(" · ") : ""}` : "empty");
  const side = (v) => f.kind === "slot" ? gearText(v) : f.kind === "group" ? (v ? v.join(" + ") : "–")
    : f.kind === "jewels" && v ? `${v.jewels} jewels, ${v.passives} passives` : v ? `${v.passives} passives` : "–";
  const rows = [["The part", side(f.before), side(f.after)],
    ["Whole build DPS", formatNumber(f.dps_before), formatNumber(f.dps_after)]];
  if (f.kind === "jewels") rows.push(["Items changed", (f.changed || []).join("; ") || "none", ""]);
  if (f.kind === "tree" || f.kind === "jewels") rows.push(["Passives changed", `removed: ${(f.removed || []).join(", ") || "none"}`,
    `added: ${(f.added || []).join(", ") || "none"}`]);
  const notes = [];
  if (f.problem) notes.push(f.problem);
  if (f.converged) notes.push(`Finished: a pass over the part found nothing more (${f.passes} pass${f.passes === 1 ? "" : "es"}).`);
  if (f.undone?.length) notes.push(`${f.undone.length} step${f.undone.length === 1 ? " was" : "s were"} undone because `
    + `${f.undone.length === 1 ? "it" : "they"} changed a part this run holds: ${[...new Set(f.undone.flatMap((u) => u.changed))].join(", ")}.`);
  if (f.broke?.length) notes.push(`The last pass was undone: it would have broken a limit your build met (${f.broke.join(", ")}).`);
  if (f.held_changed?.length) notes.push(`WARNING: held parts changed: ${f.held_changed.join(", ")}.`);
  return el("div", { class: "result-section one-part" }, el("h3", {}, `Optimized one part: ${f.part || f.kind}`),
    simpleTable(["", "Before", "After"], rows), ...outsidePart(f), ...notes.map((n) => el("p", { class: "hint" }, n)));
}

function outsidePart(f) {
  // (UI10, 22 Dec) What the run changed outside its part, each by name, and the steps it left out (older results have neither)
  if (f.left_out === undefined) return [];
  const out = [];
  if (f.also_changed === null) {
    out.push(el("p", { class: "error-text" }, "The build's other parts couldn't be compared with your starting build."));
  } else if (f.also_changed.length) {
    out.push(el("p", { class: "error-text" }, "Also changed, outside this part:"),
      el("ul", {}, ...f.also_changed.map((text) => el("li", {}, text))),
      el("p", { class: "hint" }, f.also_why?.length ? `Why: ${f.also_why.join("; ")}.` : "No reason was recorded for this."));
  } else {
    out.push(el("p", { class: "hint" }, "Nothing else in the build changed."));
  }
  out.push(el("p", { class: "hint" }, "Steps that improve the whole build were left out of this run"
    + `${f.left_out.length ? ` (left as they are: ${f.left_out.join(", ")})` : ""}. To run them, use Continue the whole build, under `
    + "Keep working on this build in the Search tab."));
  return out;
}

// Shopping list and trade links ------------------------------------------------------------

function craftBlock(shopping, item) {
  const c = item.craft;
  // (JEWEL3; THE USER 24 Nov 00:45) a crafted jewel (4 mods + the effect line) is always priced at its crafting cost,
  // with what it asks bought finished beside it (item.market_ask) and the Trade button for today's asks
  const ask = item.market_ask;
  const basis = ask ? "the crafting cost (a crafted jewel is always priced by how you make it)"
    : item.basis === "crafting" ? "the crafting estimate (jewel market data is thin)" : "the market model (cheaper)";
  return el("div", { class: "craft" },
    el("div", {}, el("strong", {}, "Crafting it: "),
      `about ${formatPrice(c.total)} div expected (lucky ~${formatPrice(c.low)}, unlucky ~${formatPrice(c.high)})`),
    el("ul", { class: "craft-steps" },
      el("li", {}, `Buy: a jewel (${item.base}) with ${c.base.mods.join(" + ")} (any roll within the tier): `
        + `~${formatPrice(c.base.price)} div `, tradeButton(shopping, item, "base")),
      c.steps.map((step) => el("li", {}, `${step.count} × ${step.item} (${formatPrice(step.each)} each) = `
        + `${formatPrice(step.cost)} div: ${step.step}`)),
      c.roll_divines ? el("li", { class: "range" }, `Then about ${c.roll_divines.toLocaleString()} Divine Orbs to bring `
        + `every line to the modeled ${Math.round(c.roll * 100)}% roll (not in the total; far fewer if lower rolls will do)`) : null),
    ask ? el("div", { class: "note" }, `Bought finished: asks a median ${formatPrice(ask.median)} div `
      + `(${formatPrice(ask.low)}-${formatPrice(ask.high)}) across ${ask.packages} searched mod packages on ${ask.date} `
      + `(${ask.kind}); Trade, above, shows today's asks for these mods. The budget uses ${basis}.`)
      : el("div", { class: "note" }, `Market model: ${formatPrice(item.market_estimate)} div (fitted on two-line jewels; `
      + `Trade shows what similar jewels ask). The budget uses ${basis}.`));
}

function itemCell(item, shopping) {
  const kind = { unique: "unique", rare: "rare", magic: "magic", normal: "white base", gem: "lineage gem", owned: "yours" }[item.kind] || item.kind;
  const title = item.kind === "owned" ? `${item.name} · ${item.base} (yours)` : item.kind === "rare" || item.kind === "magic" ? `${pretty(item.kind)} ${item.type} · ${item.base}`
    : item.kind === "unique" ? `${item.name} · ${item.base}${item.variant ? ` (${item.variant})` : ""}`
      : item.kind === "gem" ? item.name : `${item.base} (${kind})`;
  const titleNode = item.kind === "unique" && globalThis.Tips
    ? [Tips.thing("unique", item.name, item.name), ` · ${item.base}${item.variant ? ` (${item.variant})` : ""}`] : title;
  return el("div", {}, el("strong", {}, titleNode),
    item.kind === "unique" ? el("span", { class: "hint" }, " unique") : null,
    item.affixes?.length ? el("ul", { class: "affixes" }, item.affixes.map((a) => el("li", {},
      el("span", { class: "tier" }, a.tier ? `T${a.tier}` : a.crafted ? "craft" : "?"), a.text,
      a.range && a.range !== a.text ? el("span", { class: "range" }, `  (tier range ${a.range})`) : null,
      a.crafted ? el("span", { class: "range" }, "  · crafted")
        : !a.searchable ? el("span", { class: "range" }, "  · not searchable on trade, check by eye")
          : a.boosted ? el("span", { class: "range" }, `  · includes the crafted ${a.boosted}% boost`) : null))) : null,
    item.note ? el("div", { class: "note" }, item.note) : null,
    item.impossible ? el("div", { class: "note error-text" }, item.impossible) : null,
    item.craft && shopping ? craftBlock(shopping, item) : null);
}

function versionStatus(version) {
  // What the trade site had of a unique's chosen version (builder/report/shopping.py version_priced)
  const day = version.priced_at ? ` on ${new Date(version.priced_at * 1000).toLocaleDateString()}` : "";
  if (!version.listed) {
    const looser = version.partial_listed ? ` (${version.partial_listed.toLocaleString()} listed with ${version.partial}`
      + `${version.partial_cheapest != null ? `, asking from ${formatPrice(version.partial_cheapest)} div` : ""})` : "";
    return `no listing of this exact version${day}${looser}`;
  }
  const asking = version.price != null ? `, asking from ${formatPrice(version.cheapest)} div, typically ${formatPrice(version.price)}` : "";
  return `${version.listed.toLocaleString()} listed of this exact version${day}${asking}`;
}

function tradeButton(shopping, item, part, onVersion) {
  const status = el("span", { class: "trade-status" });
  const known = part === "item" ? item.version_price : null;
  if (known) {
    const href = !known.listed && known.partial_listed ? known.partial_url : known.url;  // the search with listings
    status.replaceChildren(`${versionStatus(known)} · `, el("a", { href, target: "_blank", rel: "noopener" }, "open"));
  }
  const button = el("button", {
    type: "button",
    onclick: async () => {
      if (Trade.inWindow) {  // (WIN1) the search opens beside the page, ready; Check price does the counting
        try {
          Trade.open((await api("/api/trade/link", { method: "POST", body: { item, part, league: shopping.league, ready: true } })).url);
        } catch (error) { status.textContent = error.message; }
        return;
      }
      // Open the tab now, while the click still counts as the user's (popup blockers), then point it at the search
      const tab = window.open("about:blank", "_blank");
      button.disabled = true;
      status.textContent = "searching the trade site…";
      try {
        const link = await api("/api/trade/link", { method: "POST", body: { item, part, league: shopping.league } });
        if (tab) {
          tab.opener = null;
          tab.location.href = link.url;
        }
        if (link.unasked) {  // (FIX1, U323: the site only answers a browser: the search is ready to open, nothing counted)
          status.replaceChildren(`${link.unasked} · `, el("a", { href: link.url, target: "_blank", rel: "noopener" }, "open"));
          return;
        }
        const found = link.total ? `${link.total.toLocaleString()} listed`
          : item.kind === "unique" ? "nothing listed"
          : "nothing listed, even loosened: likely craft-only, and its price here is only the model's estimate";
        const asking = link.asking ? ` · asking from ${formatPrice(link.asking.cheapest)} div, `
          + `typically ${formatPrice(link.asking.typical)}` : "";
        if (link.version) {
          // A unique's chosen version: only the first search is that exact version
          status.replaceChildren(`${versionStatus(link.version)}${link.cached ? " · cached" : ""} · `,
            el("a", { href: link.url, target: "_blank", rel: "noopener" }, "open"));
          if (onVersion) onVersion(link.version);
        } else {
          status.replaceChildren(`${found}${asking} · ${link.matches}${link.cached ? " · cached" : ""} · `,
            el("a", { href: link.url, target: "_blank", rel: "noopener" }, "open"));
        }
      } catch (error) {
        if (tab) tab.close();
        status.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    },
  }, "Trade");
  return el("div", {}, button, status);
}

/** (SEEDS1) What is known of the market: the price of one with any number, and how many copies of one number are listed on average. */
function seedMarket(found) {
  const price = found.price != null ? `One with any number costs about ${formatPrice(found.price)} divine; a good number can cost more. ` : "";
  if (!found.listed) return `${price}Whether anybody sells one of these isn't known. `;
  const here = Math.round(100 * (1 - Math.exp(-found.listed)));
  return `${price}By the number of jewels listed, a given number is for sale about ${here < 1 ? "less than 1" : here} times in 100 (if all are equally common *). `;
}

/** (SEEDS1) The best seeds of one Timeless jewel for this build (SeedSearch.lists), each with a search for it on the trade site. */
function seedSection(found, result) {
  const change = (v) => `${v >= 0 ? "+" : ""}${(v * 100).toFixed(1)}%`;
  const link = (href, text) => el("a", { href, target: "_blank", rel: "noopener" }, text);
  const ssf = result.shopping?.ssf;
  const where = found.worn ? `Your build has seed ${found.worn} in it now.`
    : found.instead_of?.length ? `The build doesn't wear one: it would take the place of ${found.instead_of.join(" and ")}.`
      : "The build wears one without a chosen number, counted as the average of them all: the gains are against that.";
  const by = found.conquerors.length > 1 ? "The name on it (whose line it is by) makes no difference to this build."
    : `It has to be by ${found.conquerors[0]}: the name decides what a keystone near it becomes.`;
  return el("div", { class: "result-section seed-list" },
    el("h3", {}, `The best ${found.jewel} for this build, if you find it`),
    el("p", { class: "hint" }, `The number on a ${found.jewel} decides what it makes of each notable around its socket (Jewel ${found.socket} here). `
      + `These are the ${found.rows.length} numbers that do most for the finished build, its tree as it stands. ${where} ${by} `
      + seedMarket(found)
      + (ssf ? "" : "A link opens a search on the trade site; nothing is asked there before you click. ")),
    simpleTable(["Number", { label: "DPS", num: true }, { label: "Whole build", num: true }, "What it changes", ...(ssf ? [] : ["Trade site"])],
      found.rows.map((row) => [String(row.seed), found.dps ? change(row.dps / found.dps - 1) : "–",
        `${row.gain >= 0 ? "+" : ""}${row.gain.toFixed(3)}`,
        el("div", { class: "note" }, Object.entries(row.changes).map(([id, name]) => `${found.notables[id] ?? id} → ${name}`).join(" · ")),
        ...(ssf ? [] : [row.link ? link(row.link, "look for it") : "–"])])),
    ssf || !found.links?.length ? null : el("p", { class: "hint" }, `All ${found.rows.length} in one search: `,
      ...found.links.flatMap((one, i) => [i ? " · " : "", link(one.link, `by ${one.conqueror}`)])));
}

function shoppingSection(shopping) {
  const rows = [], checks = [];
  const budget = shopping.budget == null || shopping.ssf ? "" : ` of ${shopping.budget} budget`;
  const totalCell = el("td", { class: "num" });
  const totalNote = el("td", {});
  const heading = el("h3", {});
  const showTotal = () => {
    const over = !shopping.ssf && shopping.budget != null && shopping.total > shopping.budget + 1e-6;
    totalCell.className = `num${over ? " error-text" : ""}`;
    totalCell.textContent = formatPrice(shopping.total);
    totalNote.replaceChildren(`divine${budget}`, ...(over ? [el("div", { class: "note error-text" }, "over budget at today's prices")] : []));
    heading.textContent = `Shopping list · ${formatPrice(shopping.total)} divine${budget}`;
  };
  for (const item of shopping.items) {
    const priceCell = el("td", { class: "num" }, item.kind === "normal" ? "found" : item.on_top != null ? `on top: ${formatPrice(item.on_top)}` // (MISSING9 O10)
      : item.kind === "owned" ? "owned" : formatPrice(item.price));
    const confidenceCell = el("td", {}, item.confidence || "–");
    const cell = itemCell(item, shopping);
    // A Trade click that prices a unique's chosen version replaces the feed's any-version price
    const onVersion = (version) => {
      const note = cell.querySelector(":scope > .note");
      if (!version.listed) confidenceCell.textContent = "low: this version isn't listed";
      if (!version.listed && note) note.textContent = "No listing of this exact version today. The price shown is "
        + "poe.ninja's for any version: this one may cost far more, or not be for sale.";
      if (version.price == null) return;
      if (note) note.textContent = "Priced from the trade site's listings of this exact version today"
        + (item.feed_price != null ? `; poe.ninja's ${formatPrice(item.feed_price)} div is for any version.` : ".");
      shopping.total += version.price - (item.price || 0);
      item.price = version.price;
      priceCell.textContent = formatPrice(version.price);
      confidenceCell.textContent = `trade, this version (${version.listed} listed, today)`;
      showTotal();
    };
    const trade = shopping.ssf || item.kind === "normal" || item.kind === "owned" ? "–" : tradeButton(shopping, item, "item", onVersion);
    // (WIN1) what sellers ask for one like it, by a click; the answer stands in a row of its own under the item
    const check = shopping.ssf || item.kind === "normal" || item.kind === "owned" ? null : Trade.check(shopping, item, "item", onVersion);
    rows.push(el("tr", {}, el("td", {}, item.slot), el("td", {}, cell), priceCell, confidenceCell, el("td", { class: "buy" }, check?.button, trade)));
    if (check) {
      rows.push(check.row);
      checks.push(check);
    }
    for (const rune of item.runes || []) {
      // (SEARCHC1) the augment's lines, its Bonded lines marked "(inactive: no Bonded source)" without an unlock, and a
      // quality-of-life filler's note (the player's choice)
      const runeLines = [...(rune.lines || []), ...(rune.bonded || []).map((b) => `Bonded: ${b.text || b.line}`)];
      const runeCell = el("td", {}, rune.name,
        runeLines.length ? el("div", { class: "note" }, runeLines.join(" · ")) : null,
        rune.choice ? el("div", { class: "note" }, rune.choice) : null,
        rune.route ? el("div", { class: "note" }, rune.route) : null);  // (SEARCHB23: a Masterwork upgrade)
      rows.push(el("tr", { class: "socket" }, el("td", {}, "socket"), runeCell,
        el("td", { class: "num" }, formatPrice(rune.price)), el("td", {}, rune.price == null ? "unpriced" : rune.confidence),
        el("td", {}, shopping.ssf ? "–" : tradeButton(shopping, item, `rune:${rune.name}`))));
    }
    for (const anoint of item.anoints || []) {
      rows.push(el("tr", { class: "socket" }, el("td", {}, "anoint"),
        el("td", {}, `${anoint.name}: ${anoint.emotions.join(" + ") || "recipe unknown"}`),
        el("td", { class: "num" }, formatPrice(anoint.price)), el("td", {}, anoint.price == null ? "unpriced" : anoint.confidence),
        el("td", {}, "–")));
    }
  }
  Trade.known(shopping, checks);
  showTotal();
  rows.push(el("tr", { class: "total" }, el("td", {}, "Total"), el("td", {}, ""), totalCell, totalNote, el("td", {}, "")));
  if (shopping.on_top) { // (MISSING9 O10; THE USER 24 Dec) required, and dearer than the whole budget: counted as already owned
    rows.push(el("tr", { class: "on-top" }, el("td", {}, "On top"),
      el("td", {}, [...new Set(shopping.on_top.items.map((item) => item.name))].join(", "),
        el("div", { class: "note" }, "You require this and it costs more than your whole budget, so it counts as already yours.")),
      el("td", { class: "num" }, formatPrice(shopping.on_top.total)), el("td", {}, "divine, only if you still have to buy it"), el("td", {}, "")));
  }
  const model = shopping.rare_prices;
  const rareNote = !model?.fitted_at
    ? "Rare prices are uncalibrated estimates (Calibrate rare prices, at the top, fits them to the trade site)."
    : `Rare prices come from the model fitted ${new Date(model.fitted_at * 1000).toLocaleDateString()} on `
      + `${model.total_samples} trade samples (typically within ×${model.error_factor ?? "?"}); slots with thin data stay estimates.`;
  return el("div", { class: "result-section" },
    heading,
    el("p", { class: "hint" }, "Uniques are priced from poe.ninja, which has one price per unique; runes, gems and currency at "
      + "what they traded for on the game's own exchange, or poe.ninja's price where nobody traded; "
      + "a unique whose version the optimizer chose (Megalomaniac's notables, From Nothing's keystone, a ring size) is "
      + `priced from the trade site's listings of that exact version once you click its Trade. ${rareNote} `
      + (Trade.state.own ? "Check price looks up what sellers ask for one like it, by what its lines are worth to this build. " : "")
      + "Trade opens an official trade-site search for that line, made when you click (one search, or a few "
      + "looser ones when nothing matches). T1 is the best tier the base can roll; the search asks for at least "
      + "the modeled roll first, then any roll within each tier. The trade site shows a search only when you're "
      + "signed in to your Path of Exile account in that browser, or in the trade site's view of our own window."),
    el("div", { class: "table-wrap" }, el("table", { class: "checks" },
      el("thead", {}, el("tr", {}, ["Slot", "Item and target affixes", "Price (div)", "Confidence", "Buy"].map((h, i) =>
        el("th", { class: i === 2 ? "num" : "" }, h)))),
      el("tbody", {}, rows))));
}

function checklistSection(result) {
  const items = result.checklist || [];
  const key = `checklist:${result.saved_as || result.label}`;
  let done = [];
  try { done = JSON.parse(localStorage.getItem(key) || "[]"); } catch { done = []; }
  const save = () => { try { localStorage.setItem(key, JSON.stringify(done)); } catch { /* private window */ } };
  if (!items.length) {
    return el("div", { class: "result-section" }, el("h3", {}, "Test in game"),
      el("p", { class: "hint" }, "Nothing to test: no number in this result is assumed or left out by PoB."));
  }
  return el("div", { class: "result-section" }, el("h3", {}, `Test in game · ${items.length}`),
    el("p", { class: "hint" }, "Every number marked * or not modeled above, and how to check it before you spend."),
    el("ol", { class: "checklist" }, items.map((c, i) => {
      const li = el("li", { class: done.includes(i) ? "done" : "" });
      const box = el("input", { type: "checkbox", checked: done.includes(i), onchange: () => {
        done = box.checked ? [...done, i] : done.filter((d) => d !== i);
        li.classList.toggle("done", box.checked);
        save();
      } });
      li.append(el("label", {}, box, el("span", { class: "kind" }, c.kind), el("strong", {}, c.title),
        c.where ? el("span", { class: "hint" }, ` (${c.where})`) : null),
        el("div", { class: "note" }, c.why), el("div", { class: "note" }, `How: ${c.how}`));
      return li;
    })));
}

async function attachToRun() {
  const run = await api("/api/runs/current").catch(() => ({}));
  if (run.id) {
    pollRun(run.id);
    return;
  }
  // No run since the page server started: show the last saved result, if any
  const saved = await api("/api/results").catch(() => []);
  if (saved.length) {
    const result = await api(`/api/results/${encodeURIComponent(saved[0].name)}`).catch(() => null);
    if (result) {
      $("run-hint").textContent = `Showing the last saved result (${saved[0].name}). Optimize runs a new search.`;
      renderResult(result);
    }
  }
}

// Prices -----------------------------------------------------------------------------------

function describePrices(status) {
  if (status.origin?.uniques) {
    const line = pricesFrom(status.origin, Date.now() / 1000);
    return el("span", {}, `${status.league}: `, ...line, status.refreshing ? " · asking for today's prices…" : "");
  }
  return `prices: ${status.league}, ${status.exchange + status.uniques} items, updated ${ageText(Date.now() / 1000 - status.fetched_at)} ago`;
}

// (PRICE1; THE USER 26 Dec: prices had stood 13 days without a word) where each kind of price is from and how old it is
// at `now` (seconds): PriceFeed.origin's fields; a kind older than its old_after (3 days) in red
function ageText(seconds) {
  const minutes = Math.max(0, Math.round(seconds / 60));
  return minutes < 120 ? `${minutes} min` : minutes < 48 * 60 ? `${Math.round(minutes / 60)} h` : `${Math.round(minutes / 1440)} days`;
}
function pricesFrom(origin, now) {
  const part = (what, kind, words) => {
    if (!kind?.at) return el("span", { class: "error-text" }, `${what}: no prices here`);
    const age = now - kind.at;
    return el("span", age > origin.old_after ? { class: "error-text" } : {}, `${what} ${words(ageText(age), kind)}`);
  };
  return [
    part("uniques", origin.uniques, (age) => `from poe.ninja, ${age} old`), " · ",
    part("currency, runes and gems", origin.exchange, (age, kind) => kind.hours
      ? `as traded on the game's own exchange, ${age} old` : `from poe.ninja, ${age} old`), " · ",
    origin.rares?.at ? part("rares", origin.rares, (age, kind) => `ESTIMATED by a formula from ${kind.count} trade samples, ${age} old`)
      : "rares ESTIMATED by a formula no trade samples stand behind",
  ];
}
function pricesLine(result) {
  const origin = result.prices_from;
  if (!origin?.uniques) return null;
  return el("div", { class: "hint prices-from" }, `Prices the search bought at (${origin.league}): `, ...pricesFrom(origin, origin.read_at),
    result.saved_as ? ". The shopping list shows today's." : ".");
}

let priceLook = null;
async function loadPrices(refresh = false) {
  clearTimeout(priceLook);
  const league = $("league").value || "";
  const query = league ? `?league=${encodeURIComponent(league)}` : "";
  try {
    const status = refresh
      ? await api(`/api/prices/refresh${query}`, { method: "POST" })
      : await api(`/api/prices${query}`);
    $("price-status").replaceChildren(describePrices(status));
    // (PRICE1) a refresh is under way at the server (it asks poe.ninja and GGG's public feed): look again until it is in
    if (status.refreshing) priceLook = setTimeout(loadPrices, 3000);
  } catch (error) {
    $("price-status").textContent = `prices: unavailable (${error.message})`;
  }
}

// Rare price calibration ------------------------------------------------------------------

function describeRareModel(model) {
  if (!model.fitted_at) return "rare prices: uncalibrated estimates";
  const date = new Date(model.fitted_at * 1000).toLocaleDateString();
  const thin = model.thin?.length ? `; thin data: ${model.thin.join(", ")}` : "";
  return `rare prices: calibrated ${date} on ${model.total_samples} trade samples${thin}`;
}

async function loadCalibration() {
  const league = $("league").value || "";
  const query = league ? `?league=${encodeURIComponent(league)}` : "";
  try {
    const status = await api(`/api/prices/calibration${query}`);
    const job = status.job;
    const running = job.state === "running";
    $("calibrate-prices").hidden = running;
    $("calibrate-cancel").hidden = !running;
    $("rare-status").textContent = running
      ? `calibrating rare prices: ${job.done}/${job.total || "?"} · ${job.message}`
      : describeRareModel(status.model) + (["error", "cancelled"].includes(job.state) ? ` (last run: ${job.message})` : "");
    // Only while our own job runs: this asks the local server, never the trade site
    if (running) setTimeout(loadCalibration, 2000);
  } catch (error) {
    $("rare-status").textContent = `rare prices: unavailable (${error.message})`;
  }
}

async function calibrate() {
  const ok = window.confirm("Calibrate rare prices?\n\nThis searches the official trade site for about 24 "
    + "representative rares (one search and one listing fetch each), paced by the site's rate limits: a few "
    + "minutes. Nothing is bought. The new prices apply to the next optimizer run.");
  if (!ok) return;
  const league = $("league").value || "";
  const query = league ? `?league=${encodeURIComponent(league)}` : "";
  try {
    await api(`/api/prices/calibrate${query}`, { method: "POST" });
  } catch (error) {
    $("rare-status").textContent = `rare prices: ${error.message}`;
    return;
  }
  loadCalibration();
}

// Unique version pricing (From Nothing's keystones, Controlled Metamorphosis's rings) ------------

function describeVersions(status) {
  const uniques = status.planned.uniques;
  const priced = uniques.map((name) => [name, status.priced[name]]).filter(([, p]) => p);
  if (!priced.length) return `unique versions: ${uniques.join(" and ")} budgeted at poe.ninja's any-version price`;
  const oldest = Math.min(...priced.map(([, p]) => p.priced_at));
  const parts = priced.map(([name, p]) => `${name} ${p.versions} (${p.listed} listed)`);
  return `unique versions: ${parts.join(", ")} priced ${new Date(oldest * 1000).toLocaleDateString()}`;
}

async function loadVersionPricing() {
  const league = $("league").value || "";
  const query = league ? `?league=${encodeURIComponent(league)}` : "";
  try {
    const status = await api(`/api/prices/versions${query}`);
    const job = status.job;
    const running = job.state === "running";
    $("price-versions").hidden = running;
    $("price-versions-cancel").hidden = !running;
    $("version-status").textContent = running
      ? `pricing unique versions: ${job.done}/${job.total || "?"} · ${job.message}`
      : describeVersions(status) + (job.state && job.state !== "idle" ? ` (last run: ${job.message})` : "");
    // Only while our own job runs: this asks the local server, never the trade site
    if (running) setTimeout(loadVersionPricing, 2000);
    return status;
  } catch (error) {
    $("version-status").textContent = `unique versions: unavailable (${error.message})`;
    return null;
  }
}

async function priceVersions() {
  const status = await loadVersionPricing();
  const planned = status?.planned;
  const what = planned ? `every version of ${planned.uniques.join(" and ")} (${planned.searches} searches, one `
    + "listing fetch for each listed version)" : "every version of From Nothing and Controlled Metamorphosis";
  const minutes = planned ? Math.max(1, Math.round(planned.searches / 5.5)) : 8;
  const ok = window.confirm(`Price unique versions?\n\nThis searches the official trade site for ${what}, paced `
    + `by the site's rate limits: about ${minutes} minutes. Nothing is bought. From the next optimizer run, each `
    + "version is budgeted at its trade price, and versions nobody lists aren't offered.");
  if (!ok) return;
  const league = $("league").value || "";
  const query = league ? `?league=${encodeURIComponent(league)}` : "";
  try {
    await api(`/api/prices/versions${query}`, { method: "POST" });
  } catch (error) {
    $("version-status").textContent = `unique versions: ${error.message}`;
    return;
  }
  loadVersionPricing();
}

// CPU workers --------------------------------------------------------------------------------

function describeWorkers(s) {
  // (the manager, 9 Dec 21:31: THE USER's full-power rule) full power is the fastest choice; fewer is the option
  const full = s.workers >= s.max_workers;
  $("workers-hint").textContent = (full
    ? `Full power: ${s.workers} workers keep all but one of your ${s.cpu_threads} threads busy while a search runs (the fastest). `
    : `${s.workers} of the ${s.max_workers} workers your ${s.cpu_threads} threads allow: the search finds less in the same time. `)
    + "Use fewer workers to keep the PC responsive for other things. Workers run at low priority, so other programs "
    + "come first. Changes apply to the next run.";
}

// (FINALIZE5; the manager 11 Dec 23:58 (2)) the shortest search time that holds the finishing steps on this PC at the
// chosen workers (/api/settings' shortest_minutes, from their measured costs): a shorter time still runs, said here
let shortestMinutes = null;

function effortHint() {
  const hint = $("effort-hint");
  if (!hint) return;
  const minutes = num("effort_minutes") ?? 10;
  if (!shortestMinutes || minutes >= shortestMinutes) {
    hint.hidden = true;
    return;
  }
  hint.textContent = `With ${$("workers")?.value || "these"} worker(s), this PC needs about ${shortestMinutes} minute(s) `
    + "to search and then finish the build (spend every point, fill every slot, set the press rates). A shorter time "
    + "still runs, but its finishing steps run past the time asked, in their shortest form.";
  hint.hidden = false;
}

async function loadSettings() {
  const s = await api("/api/settings");
  shortestMinutes = s.shortest_minutes ?? null;
  const select = $("workers");
  select.replaceChildren();
  for (let count = 1; count <= s.max_workers; count++) {
    const note = count === s.max_workers ? " (full power, fastest)" : count === s.recommended_workers ? " (half: a quieter PC)" : "";
    select.append(el("option", { value: count }, `${count}${note}`));
  }
  select.value = s.workers;
  describeWorkers(s);
  effortHint();
  let saved = s.workers; // (UI9; UIBREAK2 F30) what the server holds: the select goes back to it when a save fails
  select.addEventListener("change", async () => {
    const error = $("workers-error");
    try {
      const now = await api("/api/settings", { method: "POST", body: { workers: Number(select.value) } });
      saved = now.workers;
      error.hidden = true;
      describeWorkers(now);
      shortestMinutes = now.shortest_minutes ?? null;  // (FINALIZE5: it depends on the workers)
      effortHint();
    } catch (failure) {
      // the select, the hint and the rail badge kept three different stories: put the select back and say so
      select.value = saved;
      error.textContent = `Couldn't change the workers (${failure.message}): the search still uses ${saved}.`;
      error.hidden = false;
    }
  });
}

/** (UI10; FRESH_AUDIT A9) What the search doesn't try yet, said beside the goal (the server's switched_off.rows). */
function drawSearchOff() {
  const rows = options.search_off ?? [];
  const box = $("search-off");
  box.hidden = !rows.length;
  if (!rows.length) return;
  box.replaceChildren(
    el("summary", {}, `${rows.length} things the search doesn't try yet, or only in part`),
    el("p", { class: "hint" }, "They are built but switched off: tests haven't shown that they give better builds in the same "
      + "search time. So a build without one may still gain from it. An item of your own that you paste in keeps whatever it has."),
    el("ul", {}, rows.map((row) => el("li", {}, row.text))));
}

// Start ------------------------------------------------------------------------------------

async function start() {
  options = await api("/api/options");
  loadSearchText(); // (UI9) not awaited: the form doesn't wait for it
  const pob = options.data.pob;
  $("data-version").textContent = `PoB ${pob.branch} ${pob.commit.slice(0, 7)} (${pob.commit_date})`;
  if (options.tree_preview) {  // (TREE10UI) GGG's 1.0 preview tree: look-only while the server refuses (GGG2: else searchable)
    const preview = options.tree_preview;
    $("data-version").textContent += ` · tree: ${preview.label}` + (preview.refusal ? " (look only)" : "");
    $("data-version").title = preview.refusal || preview.note || "";
    $("optimize").title = preview.refusal ?? "";
  }
  buildDatalists();
  drawSearchOff();
  // (MAINRULE2) no Main skill box: required skills are picked in the Skills row (pickerItems("skills"), granted skills
  // included: memory item-granted-skills-selectable)
  // (UI8; UIBREAK1 F19) 1.0 is live (11 Dec): under the 1.0 rules its content is always in, so the old preview box
  // would say it excludes something it doesn't: it shows only on a server running the 0.5 rules (POE2_RULES=0.5)
  $("preview_1_0").closest("label").hidden = options.rules_1_0 !== false;
  fillSelect($("class_name"), Object.keys(options.classes), "Any class");
  // (the manager, 18 Nov 14:50) the default is a setting, not poe.ninja's first league; say what's wrong with it
  const leagueWarnings = options.default_league_warnings || [];
  // (the manager's review 22:22) say plainly when the default league has ended, not just a ⚠ with a hover
  const ended = leagueWarnings.some((w) => w.includes("isn't in poe.ninja's league list"));
  const next = options.release_league && options.release_league !== options.default_league ? options.release_league : null;
  fillSelect($("league"), options.leagues, ended
    ? `${options.default_league} (ended): prices stale${next ? ` until ${next} opens` : ""}`
    : `Default (${options.default_league ?? "unknown"})${leagueWarnings.length ? " ⚠" : ""}`);
  $("league").title = leagueWarnings.join("\n");
  $("league-note").textContent = ended
    ? `The default price league, ${options.default_league}, has ended: poe.ninja no longer lists it, so its prices are `
      + `stale.${next ? ` The tool switches to ${next} when that league opens.` : ""} Pick a current league here to price with it.`
    : "";
  $("league-note").hidden = !ended;
  for (const [id, values] of [["weapon_swap", options.enums.weapon_swap],
    ["defence", options.enums.defence], ["gear_tier", options.enums.gear_tier], ["objective", options.enums.objective]]) {
    fillSelect($(id), values);
  }
  renderDamageInputs();
  setupOwned();
  globalThis.Inventory?.setup(); // (UI11) the inventory screen
  $("weapon_swap").addEventListener("change", () => { drawChips("require", "uniques"); drawChips("require", "item_classes"); }); // (UI12)
  $("olroth_boon").addEventListener("change", () => { olrothTouched = true; }); // (UI12) the user's own choice
  for (const kind of ["input", "change"]) $("level").addEventListener(kind, () => olrothFromLevel());
  $("class_name").addEventListener("change", () => { renderAscendancies(readForm().ascendancies); renderClassCards(); });
  renderClassCards();
  $("league").addEventListener("change", () => { loadPrices(); loadCalibration(); loadVersionPricing(); });
  $("new-request").addEventListener("click", () => startNewRequest()); // (UI10; F36)
  $("save").addEventListener("click", () => save());
  $("validate").addEventListener("click", validate);
  $("inspect").addEventListener("click", () => inspect()); // (UI10; F44: not the click event as `against`)
  $("optimize").addEventListener("click", optimize);
  $("request-form").addEventListener("input", scheduleCheck); // (UI3: the request checked as it changes)
  $("seed_code").addEventListener("input", seedEdited); // (UI10, A3)
  $("effort_minutes").addEventListener("input", effortHint);  // (FINALIZE5: the shortest workable time)
  $("request-form").addEventListener("change", scheduleCheck);
  $("run-cancel").addEventListener("click", cancelRun);
  $("refresh-prices").addEventListener("click", () => loadPrices(true));
  $("calibrate-prices").addEventListener("click", calibrate);
  $("calibrate-cancel").addEventListener("click", async () => {
    await api("/api/prices/calibration/cancel", { method: "POST" }).catch(() => null);
  });
  $("price-versions").addEventListener("click", priceVersions);
  $("price-versions-cancel").addEventListener("click", async () => {
    await api("/api/prices/versions/cancel", { method: "POST" }).catch(() => null);
  });
  newRequest();
  loadPrices();
  loadCalibration();
  loadVersionPricing();
  loadSettings();
  attachToRun();
}

start().catch((error) => {
  document.querySelector("main").prepend(el("p", { class: "card error-text" }, `Couldn't start: ${error.message}`));
});
