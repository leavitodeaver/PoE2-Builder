"use strict";

// (UI11) The Build page's inventory screen. THE USER, 11 Dec 2026: "Ideally, the build page would use a version of the
// game's inventory screen, so you could just click on a slot, add whatever piece of gear you want in that slot, and then
// the optimizer builds around those choices as well", and "that needs to account for the alterations to that screen as
// well, like ritualist having 3 ring slots and master at arms having 3 weapon swaps and any others I'm forgetting".
//
// The slots are laid out like the game's equipment panel, and THIS request's build decides which exist: the server's
// /api/slots/layout (SLOTS1's slot_picks.slot_layout) gives each slot's state: "yes" (every build of the request has
// it), "if" (only with a passive or item the request leaves possible, named on the slot: Ring 3 with Unfurled Finger,
// weapon set 3 with Manifold Master, more charm slots with the belt / passives), "no" (ruled out, the reason on the
// slot). An empty slot = the optimizer decides. A click opens the slot's editor: a named unique (only the uniques that
// fit the slot; the smart matcher), a base type, a rare with must-have mods, or an item pasted from the game (Ctrl+C).
// Picks are sent as request.slot_picks (schema.SlotPick). A picked unique is also a required unique (the Requirements
// list shows it, and removing it there clears the slot); a required unique no slot holds shows, dimmed, in the slot
// it would fill ("the optimizer places it"); a click pins it there. Art comes only from /api/art (the user's own game).

const Inventory = (() => {
  // the game's equipment panel, roughly: weapons tall on both sides, helmet / body / belt down the middle, the amulet by
  // the helmet, the rings beside the body, gloves and boots low on the sides; flasks and charms along the bottom
  const AREA = {
    "Weapon 1": "w1", "Weapon 2": "w2", "Weapon 1 Swap": "w1", "Weapon 2 Swap": "w2",
    "Weapon 1 Set 3": "w1", "Weapon 2 Set 3": "w2", Helmet: "helm", "Body Armour": "body", Gloves: "gloves",
    Boots: "boots", Belt: "belt", Amulet: "amulet", "Ring 1": "ring1", "Ring 2": "ring2", "Ring 3": "ring3",
    "Flask 1": "flask1", "Flask 2": "flask2",
  };
  const SETS = [["Weapon 1", "Weapon 2"], ["Weapon 1 Swap", "Weapon 2 Swap"], ["Weapon 1 Set 3", "Weapon 2 Set 3"]];
  const KINDS = [["unique", "Unique"], ["base", "Base type"], ["rare", "Rare with mods"], ["text", "Paste from the game"]];
  let layout = null; // {slots: [{slot, holds, state, why, calculated}], notes}
  let picks = new Map(); // slot -> {slot, unique?, base?, mods?, text?, owned?}
  const cards = new Map(); // slot -> {key, card, error} (the drawn card of the slot's current pick)
  let weaponSet = 0;
  let editing = null; // the slot whose editor is open
  let layoutTimer = null;
  let layoutAsked = 0;

  const $ = (id) => document.getElementById(id);
  const fit = (slot) => layout?.slots.find((s) => s.slot === slot);
  const keyOf = (pick) => JSON.stringify([pick.unique, pick.base, (pick.mods || []).map((m) => [m.group, m.min ?? null]), pick.text]);
  const kindOf = (pick) => (pick.unique ? "unique" : pick.text ? "text" : pick.mods?.length ? "rare" : pick.base ? "base" : null);
  const uniqueType = (name) => options?.unique_types?.[name];
  // (UI12) a must-have mod's minimum (schema.PickMod.min: at least this on the line's first number); a box left empty or
  // not a number: none
  const minOf = (m) => (m.min === "" || m.min == null || !Number.isFinite(Number(m.min)) ? null : Number(m.min));
  const required = () => choices?.require?.uniques ?? [];

  /** Who an "if" slot needs, short: "Unfurled Finger (Ritualist)"; the full reason is the slot's hover text. */
  function needs(why) {
    const found = /only with (.+?) \('/.exec(why || "");
    if (found) return found[1];
    if (/counts only when/.test(why || "")) return "if counted";
    return "";
  }

  // ---- the request ------------------------------------------------------------------------------------------
  function list() {
    return [...picks.values()].map((p) => {
      const out = { slot: p.slot };
      for (const k of ["unique", "base", "text"]) if (p[k]) out[k] = p[k];
      if (p.mods?.length) out.mods = p.mods.map((m) => ({ group: m.group, line: m.line || "", ...(minOf(m) != null ? { min: minOf(m) } : {}) }));
      // a unique's owned box is its Requirements entry's (one item, one box); a paste's is its own (default: owned)
      if (p.unique) out.owned = uniqueOwned(p.unique, p.slot);
      else if (p.text) out.owned = p.owned !== false;
      else if (p.owned != null) out.owned = p.owned; // (UI10, A3: a base or rare pick's own, which has no box here)
      return out;
    });
  }

  function load(slotPicks = []) {
    picks = new Map((slotPicks || []).map((p) => [p.slot, { ...p, mods: (p.mods || []).map((m) => ({ ...m })) }]));
    cards.clear();
    editing = null;
    draw();
    askLayout();
  }

  /** Which copy of a unique a slot's pick is (its place among the picks of that name, in slot order). */
  function copyIndex(name, slot) {
    const order = [...picks.values()].filter((p) => p.unique === name).map((p) => p.slot);
    return Math.max(0, order.indexOf(slot));
  }
  function uniqueOwned(name, slot) {
    return owned?.has(ownKey("uniques", name, copyIndex(name, slot))) ?? false;
  }

  /** A picked unique is a required unique: one Requirements entry per picked copy (added when missing). */
  function requireCopy(name) {
    const have = required().filter((n) => n === name).length;
    const want = [...picks.values()].filter((p) => p.unique === name).length;
    if (want > have) addChoice("require", "uniques", name);
  }
  /** A slot's unique left it: one copy of it leaves the Requirements list too (the last one, with its owned box). */
  function dropCopy(name) {
    const listNow = required();
    const at = listNow.lastIndexOf(name);
    if (at < 0) return;
    dropOwned("uniques", name, listNow, at);
    choices.require.uniques = listNow.filter((n, i) => i !== at);
    drawChips("require", "uniques");
  }

  function setPick(slot, pick) {
    const old = picks.get(slot);
    if (old?.unique && old.unique !== pick?.unique) {
      picks.delete(slot);
      dropCopy(old.unique);
    }
    if (pick) picks.set(slot, { ...pick, slot });
    else picks.delete(slot);
    cards.delete(slot);
    if (pick?.unique) requireCopy(pick.unique);
    globalThis.Sounds?.play(pick ? "select" : "ban");
    draw();
    formChanged();
  }

  /** The Requirements list changed (an entry removed there, a saved request loaded): picks of a unique beyond its
   * required copies leave their slots (the newest first). */
  function syncFromRequirements() {
    let changed = false;
    for (const name of new Set([...picks.values()].filter((p) => p.unique).map((p) => p.unique))) {
      const have = required().filter((n) => n === name).length;
      const mine = [...picks.values()].filter((p) => p.unique === name);
      for (const p of mine.slice(have).reverse()) { picks.delete(p.slot); cards.delete(p.slot); changed = true; }
    }
    return changed;
  }

  /** Required uniques no slot holds: {slot: name} for the first free slot each would fill (weapon set 1 first). */
  function ghosts() {
    const out = {};
    if (!layout) return out;
    const left = [...required()];
    for (const p of picks.values()) if (p.unique) left.splice(left.indexOf(p.unique), left.indexOf(p.unique) >= 0 ? 1 : 0);
    for (const name of left) {
      const type = uniqueType(name);
      if (!type) continue;
      const slot = layout.slots.find((s) => s.state !== "no" && s.calculated && !picks.has(s.slot) && !out[s.slot]
        && (s.holds || []).includes(type) && !(s.slot.endsWith("Swap") && fit("Weapon 1")?.holds?.includes(type) && !picks.has("Weapon 1") && !out["Weapon 1"])
        && !(s.slot === "Ring 3" && (!picks.has("Ring 1") && !out["Ring 1"] || !picks.has("Ring 2") && !out["Ring 2"])));
      if (slot) out[slot.slot] = name;
    }
    return out;
  }

  // ---- the server ---------------------------------------------------------------------------------------------
  function askLayout() {
    clearTimeout(layoutTimer);
    layoutTimer = setTimeout(async () => {
      const asked = ++layoutAsked;
      try {
        const got = await api("/api/slots/layout", { method: "POST", body: readForm() });
        if (asked !== layoutAsked) return;
        layout = got;
        const weapons = SETS[weaponSet].map(fit);
        if (weapons.some((s) => !s || s.state === "no")) weaponSet = 0;
        draw();
      } catch { /* the request doesn't read yet (Check request says why): keep the last layout */ }
    }, 250);
  }

  function cardFor(slot) {
    const pick = picks.get(slot);
    if (!pick) return null;
    const key = keyOf(pick);
    const known = cards.get(slot);
    if (known?.key === key) return known;
    const entry = { key, card: null, error: null, pending: true };
    cards.set(slot, entry);
    api("/api/slots/card", { method: "POST", body: { ...pick, slot, mods: pick.mods || [] } })
      .then((got) => Object.assign(entry, { card: got.card, error: got.error, pending: false }))
      .catch((error) => Object.assign(entry, { error: error.message, pending: false }))
      .then(() => { if (cards.get(slot) === entry) draw(); });
    return entry;
  }

  // ---- drawing --------------------------------------------------------------------------------------------------
  function pickName(pick) {
    if (pick.unique) return pick.unique;
    if (pick.text) return cards.get(pick.slot)?.card?.name || "Pasted item";
    if (pick.mods?.length) return `Rare${pick.base ? ` ${pick.base}` : ""}: ${pick.mods.length} must-have mod${pick.mods.length > 1 ? "s" : ""}`;
    return pick.base;
  }

  function slotBox(s, ghost) {
    const pick = picks.get(s.slot);
    const classes = ["inv-slot", `inv-${s.state}`];
    if (!s.calculated) classes.push("inv-uncalculated");
    if (pick) classes.push("inv-filled");
    if (ghost) classes.push("inv-ghost");
    if (editing === s.slot) classes.push("inv-editing");
    const box = el("button", { type: "button", class: classes.join(" "), style: `grid-area: ${AREA[s.slot] || "auto"}`,
      "data-slot": s.slot, title: s.why || "", "aria-label": `${s.slot}: ${pick ? pickName(pick) : ghost ? `${ghost}, required` : "the optimizer decides"}`,
      onclick: () => open(s.slot) });
    box.append(el("span", { class: "inv-label" }, s.slot.replace(/ Swap$| Set 3$/, "")));
    if (pick) {
      const entry = cardFor(s.slot);
      const rarity = (entry?.card?.rarity || (pick.unique ? "UNIQUE" : pick.mods?.length ? "RARE" : "NORMAL")).toLowerCase();
      const art = globalThis.Art ? Art.icon(pick.unique && Art.fileOf("unique", pick.unique) ? "unique" : "base",
        pick.unique && Art.fileOf("unique", pick.unique) ? pick.unique : entry?.card?.base || pick.base || pick.unique, 56, "inv-art") : null;
      if (art) box.append(art);
      box.append(el("span", { class: `inv-name inv-r-${rarity}` }, pickName(pick)));
      if (entry?.error) box.append(el("span", { class: "inv-error" }, entry.error));
      // the game's way: the whole card on hover
      if (entry?.card && globalThis.ItemCard) box.append(el("span", { class: "inv-pop", "aria-hidden": "true" }, ItemCard.render(entry.card, { compact: true })));
    } else if (ghost) {
      if (globalThis.Art) box.append(Art.icon(Art.fileOf("unique", ghost) ? "unique" : "base", ghost, 56, "inv-art"));
      box.append(el("span", { class: "inv-name inv-r-unique" }, ghost), el("span", { class: "inv-note" }, "required: the optimizer places it"));
    } else if (s.state === "no") {
      box.append(el("span", { class: "inv-note" }, s.calculated ? "can't be used" : "not available"));
    } else if (!s.calculated) {
      box.append(el("span", { class: "inv-note" }, "PoB can't score it yet"));
    } else {
      box.append(el("span", { class: "inv-empty" }, "optimizer decides"));
    }
    if (s.state === "if" && needs(s.why)) box.append(el("span", { class: "inv-needs" }, `+ ${needs(s.why)}`));
    if (s.state === "no" && s.why) box.append(el("span", { class: "inv-why" }, s.why));
    return box;
  }

  function draw() {
    const holder = $("inventory");
    if (!holder) return;
    if (!layout) { holder.replaceChildren(el("p", { class: "hint" }, "Loading the slots...")); return; }
    if (syncFromRequirements()) formChanged();
    const ghost = ghosts();
    const byName = (name) => fit(name);
    const tabs = el("div", { class: "inv-sets", role: "tablist", "aria-label": "Weapon sets" },
      SETS.map(([main], i) => {
        const s = byName(main);
        if (!s || (i === 2 && s.state === "no")) return null; // (the third set only where the build can have it)
        const off = s.state === "no";
        return el("button", { type: "button", role: "tab", class: `inv-set${weaponSet === i ? " active" : ""}${off ? " off" : ""}`,
          "aria-selected": weaponSet === i ? "true" : "false", disabled: off, title: s.why || "",
          onclick: () => { weaponSet = i; draw(); } }, `Weapon set ${i + 1}${s.state === "if" ? " *" : ""}`);
      }));
    const weapons = new Set(SETS[weaponSet]);
    const grid = el("div", { class: "inv-grid" });
    const charms = el("div", { class: "inv-charms", style: "grid-area: charms" });
    for (const s of layout.slots) {
      if (/^Weapon/.test(s.slot) && !weapons.has(s.slot)) continue;
      if (s.slot.startsWith("Charm")) { charms.append(slotBox(s, ghost[s.slot])); continue; }
      grid.append(slotBox(s, ghost[s.slot]));
    }
    grid.append(charms);
    const setNote = SETS[weaponSet].map(fit).find((s) => s?.why)?.why;
    const notes = layout.notes?.length ? el("details", { class: "inv-notes" }, el("summary", {}, "Other ways this screen changes"),
      el("ul", {}, layout.notes.map((n) => el("li", {}, n)))) : null;
    // (UI12; A67-169) the required weapons / off-hands' 'may go in weapon swap' ticks (app.js swapTicks: the same ticks
    // as on their Requirements entries): unticked, a required one goes in weapon set 1
    const ticks = globalThis.swapTicks ? swapTicks() : [];
    const swapRow = ticks.length ? el("p", { class: "inv-swap-ticks", title: "A required weapon or off-hand goes in weapon set 1 "
      + "unless ticked" }, el("span", { class: "hint" }, "Required weapons:"), ...ticks) : null;
    holder.replaceChildren(...[tabs, setNote ? el("p", { class: "hint inv-set-note" }, setNote) : null, swapRow, grid,
      editing ? editor(editing) : null, notes].filter(Boolean)); // (replaceChildren writes a null as "null")
  }

  // ---- the slot's editor ----------------------------------------------------------------------------------------
  const optionsCache = new Map();
  function slotOptions(slot, base) {
    const key = `${slot}|${base || ""}`;
    if (!optionsCache.has(key)) {
      optionsCache.set(key, api(`/api/slots/options?slot=${encodeURIComponent(slot)}${base ? `&base=${encodeURIComponent(base)}` : ""}`)
        .catch((error) => { optionsCache.delete(key); throw error; }));
    }
    return optionsCache.get(key);
  }

  function open(slot) {
    if (editing === slot) { editing = null; draw(); return; }
    editing = slot;
    const pick = picks.get(slot);
    draft = { kind: pick ? kindOf(pick) : (ghosts()[slot] ? "unique" : "unique"), base: pick?.base || "", mods: (pick?.mods || []).map((m) => ({ ...m })),
      text: pick?.text || "", read: null };
    if (!pick && ghosts()[slot]) {
      // a required unique shown here: the first click pins it to this slot
      setPick(slot, { unique: ghosts()[slot] });
      return;
    }
    draw();
    $("inventory").querySelector(".inv-editor")?.scrollIntoView({ block: "nearest" });
  }

  let draft = { kind: "unique", base: "", mods: [], text: "", read: null };

  function editor(slot) {
    const s = fit(slot);
    const pick = picks.get(slot);
    const box = el("div", { class: "inv-editor", role: "region", "aria-label": `${slot}: pick an item` });
    const close = el("button", { type: "button", class: "inv-close", onclick: () => { editing = null; draw(); } }, "Done");
    box.append(el("div", { class: "inv-editor-head" }, el("strong", {}, slot),
      s?.why ? el("span", { class: "hint" }, ` ${s.why}`) : null, close));
    if (!s || s.state === "no" || !s.calculated) {
      box.append(el("p", { class: "notice" }, !s ? "This build has no such slot." : s.state === "no" ? `Not available: ${s.why}`
        : `${s.why}. A pick here can't be scored, so the tool doesn't take one.`));
      if (pick) box.append(el("p", {}, `It holds ${pickName(pick)}: Check request refuses it here. `,
        el("button", { type: "button", class: "inv-clear", onclick: () => setPick(slot, null) }, "Clear this slot")));
      return box;
    }
    const entry = pick ? cardFor(slot) : null;
    const current = el("div", { class: "inv-current" },
      pick ? [entry?.card && globalThis.ItemCard ? ItemCard.render(entry.card) : el("p", {}, pickName(pick)),
        entry?.error ? el("p", { class: "error-text" }, entry.error) : null,
        pick.unique ? el("label", { class: "check" }, el("input", { type: "checkbox", class: "inv-owned", checked: uniqueOwned(pick.unique, slot),
          onchange: (event) => { const k = ownKey("uniques", pick.unique, copyIndex(pick.unique, slot)); event.target.checked ? owned.add(k) : owned.delete(k); drawChips("require", "uniques"); formChanged(); } }),
        " I have it (not counted in the budget)") : null,
        pick.text ? el("label", { class: "check" }, el("input", { type: "checkbox", class: "inv-owned", checked: pick.owned !== false,
          onchange: (event) => { pick.owned = event.target.checked; formChanged(); } }), " I have it (not counted in the budget)") : null,
        el("button", { type: "button", class: "inv-clear", onclick: () => setPick(slot, null) }, "Clear: the optimizer decides")]
        : el("p", { class: "hint" }, "Empty: the optimizer decides. Pick something to build around it."));
    const tabs = el("div", { class: "inv-kinds", role: "tablist" }, KINDS.map(([k, label]) => el("button", { type: "button", role: "tab",
      class: draft.kind === k ? "active" : "", "aria-selected": draft.kind === k ? "true" : "false",
      onclick: () => { draft.kind = k; draw(); } }, label)));
    const body = el("div", { class: "inv-kind-body" });
    box.append(current, tabs, body);
    fillKind(slot, body);
    return box;
  }

  function fillKind(slot, body) {
    if (draft.kind === "text") return fillPaste(slot, body);
    body.append(el("p", { class: "hint" }, "Loading this slot's items..."));
    slotOptions(slot, draft.kind === "rare" ? draft.base || null : null).then((opts) => {
      body.replaceChildren();
      if (draft.kind === "unique") {
        const banned = new Set(choices.forbid?.uniques ?? []);
        const gone = options.unobtainable?.uniques ?? {};
        const input = el("input", { class: "inv-unique", placeholder: `Find a unique ${opts.classes.join(" / ").toLowerCase() || "item"}`, "aria-label": `${slot}: unique` });
        body.append(el("p", { class: "hint" }, `${opts.uniques.length} uniques fit this slot. Type a name or any of its lines.`), input);
        Picker.attach(input, {
          items: () => opts.uniques.filter((n) => !gone[n]).map((name) => (searchText.uniques?.[name] ? { name, search: searchText.uniques[name] } : { name })),
          kind: "unique", ariaLabel: `${slot}: unique`,
          exclude: () => banned,
          whyExcluded: (name) => (banned.has(name) ? "banned in Requirements and bans" : null),
          onPick: (name) => setPick(slot, { unique: name }),
        });
      } else if (draft.kind === "base") {
        const input = el("input", { class: "inv-base", placeholder: "Find a base type", "aria-label": `${slot}: base type` });
        body.append(el("p", { class: "hint" }, "The optimizer fills its mods within the budget."), input);
        Picker.attach(input, { items: () => opts.bases.map((b) => ({ name: b.name, note: b.type })), kind: null,
          ariaLabel: `${slot}: base type`, onPick: (name) => setPick(slot, { base: name }) });
      } else {
        fillRare(slot, body, opts);
      }
    }).catch((error) => body.replaceChildren(el("p", { class: "error-text" }, `Couldn't load this slot's items: ${error.message}`)));
  }

  function fillRare(slot, body, opts) {
    const baseInput = el("input", { class: "inv-rare-base", value: draft.base, placeholder: "Any base (optional)", "aria-label": `${slot}: rare's base` });
    const modInput = el("input", { class: "inv-mod", placeholder: "Find a mod (e.g. maximum life)", "aria-label": `${slot}: must-have mod` });
    // (UI12; the manager 11 Dec 22:14, item 2) each chosen mod's MINIMUM-VALUE box: at least this on the line's first
    // number (its first '#'), sent as PickMod.min. (UI12; A67-177, the manager 11 Dec 23:20) SLOTS2 e5bbc7ab2 ENFORCES
    // it: Check request refuses a minimum the group's best tier can't roll; the search rolls the affix up to it, and the
    // end check names any pick left below it. The box shows the best tier's top roll (the options' `top`)
    const topOf = new Map(opts.mods.map((m) => [m.group, m.top]));
    const chosen = el("ul", { class: "inv-mods" }, draft.mods.map((m, i) => el("li", {}, m.line || m.group, " ",
      el("label", { class: "inv-mod-min", title: "At least this value on the mod's first number (#): the search rolls the mod "
        + `up to it${topOf.get(m.group) != null ? `; its best tier rolls at most ${topOf.get(m.group)}` : ""}` }, "at least ",
      el("input", { type: "number", step: "any", class: "inv-min", value: m.min ?? "",
        placeholder: topOf.get(m.group) != null ? `≤ ${topOf.get(m.group)}` : "#", ...(topOf.get(m.group) != null ? { max: topOf.get(m.group) } : {}),
        "aria-label": `${m.line || m.group}: at least`, oninput: (event) => { m.min = event.target.value; } })),
      " ",
      el("button", { type: "button", class: "chip-x", "aria-label": `Remove ${m.line || m.group}`, onclick: () => { draft.mods.splice(i, 1); draw(); } }, "×"))));
    const lineOf = new Map(opts.mods.map((m) => [`${m.line} (${m.type.toLowerCase()})`, m]));
    const use = el("button", { type: "button", class: "primary inv-use", disabled: !draft.mods.length,
      onclick: () => setPick(slot, { ...(draft.base ? { base: draft.base } : {}),
        mods: draft.mods.map((m) => ({ group: m.group, line: m.line, ...(minOf(m) != null ? { min: minOf(m) } : {}) })) }) },
    "Use this rare");
    body.append(el("p", { class: "hint" }, "A rare with these mods; the optimizer picks their tiers and fills the rest. "
      + "'At least': the search rolls that mod at least this high (Check request says if no tier can)."),
      el("label", {}, "Base ", baseInput), chosen, el("label", {}, "Must-have mod ", modInput), el("p", {}, use));
    Picker.attach(baseInput, { items: () => opts.bases?.map((b) => ({ name: b.name, note: b.type })) ?? [], kind: null, single: true,
      ariaLabel: `${slot}: rare's base`, onPick: (name) => { draft.base = name; draft.mods = []; draw(); } });
    slotOptions(slot, null).then((all) => {
      if (!draft.base) return;
      const bases = new Set(all.bases.map((b) => b.name));
      if (!bases.has(draft.base)) { draft.base = ""; draw(); }
    }).catch(() => {});
    Picker.attach(modInput, {
      items: () => [...lineOf.keys()].map((name) => ({ name })), kind: null, ariaLabel: `${slot}: must-have mod`,
      exclude: () => new Set([...lineOf].filter(([, m]) => draft.mods.some((d) => d.group === m.group)).map(([name]) => name)),
      onPick: (name) => {
        const mod = lineOf.get(name);
        if (mod && !draft.mods.some((m) => m.group === mod.group)) draft.mods.push({ group: mod.group, line: mod.line });
        draw();
      },
    });
  }

  function fillPaste(slot, body) {
    const area = el("textarea", { class: "inv-paste", rows: 7, placeholder: "Hover an item in the game, press Ctrl+C, paste it here", "aria-label": `${slot}: pasted item` });
    area.value = draft.text;
    const result = el("div", { class: "inv-paste-read" });
    const use = el("button", { type: "button", class: "primary inv-use", disabled: true }, "Put it in this slot");
    const read = el("button", { type: "button", class: "inv-read", onclick: async () => {
      draft.text = area.value.trim();
      if (!draft.text) { result.replaceChildren(el("p", { class: "notice" }, "Paste an item first.")); return; }
      try {
        const got = await api("/api/slots/card", { method: "POST", body: { slot, text: draft.text } });
        // (a swap slot's paste reads as its set 1 twin: slot_picks.read_slot; AUDIT82 A67-156)
        const wrong = !got.error && got.slots?.length && !got.slots.includes(slot) && !got.slots.includes(slot.replace(/ Swap$/, ""));
        const problem = got.error || (wrong ? `it goes in ${got.slots.join(" / ")}, not ${slot}` : null);
        result.replaceChildren(...(got.card && globalThis.ItemCard ? [ItemCard.render(got.card)] : []),
          ...(!problem && got.card ? [readLine(got.card)] : []),
          ...(problem ? [el("p", { class: "error-text" }, `Can't use it here: ${problem}`)] : []));
        use.disabled = !!problem;
      } catch (error) {
        result.replaceChildren(el("p", { class: "error-text" }, `Couldn't read it: ${error.message}`));
      }
    } }, "Read");
    use.addEventListener("click", () => setPick(slot, { text: draft.text, owned: true }));
    area.addEventListener("input", () => { use.disabled = true; });
    body.append(el("p", { class: "hint inv-paste-what" }, pasteWhat(slot)), area, el("p", {}, read, " ", use), result);
  }

  // (UI12; SLOTS2 e5bbc7ab2, the manager 12 Dec 06:09) pasted flasks and charms are read now: say what the tool reads
  // from a paste in this slot (itemtext.card's properties, SLOTS2's list), and after reading, what it read
  function pasteWhat(slot) {
    if (slot === "Flask 1" || slot === "Flask 2") {
      return `A ${slot === "Flask 1" ? "Life" : "Mana"} flask. Read: its quality, how much it recovers and over how long, `
        + "its charges (used per drink and held), and its mod lines.";
    }
    if (slot.startsWith("Charm")) {
      return "A charm. Read: how long it lasts, its charges (used and held), its effect, the 'Used when ...' condition "
        + "that sets it off, and its mod lines.";
    }
    return "Read: its name, base, properties and mod lines.";
  }
  function readLine(card) {
    const props = (card.properties || []).map((p) => `${p.name} ${p.value}`.trim());
    const mods = (card.mods || []).length;
    return el("p", { class: "hint inv-paste-readline" }, `Read: ${[card.name || card.base, ...props].filter(Boolean).join("; ")}`
      + `${mods ? `; ${mods} mod line${mods > 1 ? "s" : ""}` : ""}.`);
  }

  function setup() {
    // (a change inside the panel itself, e.g. a picker's field losing focus as its list is clicked, must not redraw it
    // under the click; the panel's own picks call formChanged, whose event comes from the form)
    $("request-form")?.addEventListener("change", (event) => {
      if (event.target !== $("request-form") && $("inventory")?.contains(event.target)) return;
      askLayout();
      draw();
    });
    draw();
    askLayout();
  }

  return { setup, load, list, refresh: askLayout, slots: () => layout };
})();
globalThis.Inventory = Inventory;
