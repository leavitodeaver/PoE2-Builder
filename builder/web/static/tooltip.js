"use strict";

// Hover cards with the game's own words (UI1 slice 4). Any element with data-tip="<kind>:<name>" (kind: gem, keyword,
// passive, unique, base) opens a card on hover and on keyboard focus; Escape closes it. The text comes from
// /api/lore (builder/web/lore.py: the game's tables and PoB's data). Keywords inside a card, written by the game as
// [Id] or [Id|shown text], are hoverable themselves and open a card beside it, so Ignite -> Ailment -> ... can be
// followed. keywordize(text) marks the game's keyword terms in text the page already has (notes, play guide rows).

const Tips = (() => {
  const cache = new Map(); // "kind:name" -> Promise<entry | null>
  const stack = []; // open cards, outermost first: {target, card}
  let openTimer = null;
  let closeTimer = null;
  let keywordTerms = null; // Promise<RegExp | null>
  let lastId = 0;

  function fetchEntry(spec) {
    if (!cache.has(spec)) {
      const [kind, ...rest] = spec.split(":");
      const name = rest.join(":");
      cache.set(spec, fetch(`/api/lore/${encodeURIComponent(kind)}/${encodeURIComponent(name)}`)
        .then((response) => (response.ok ? response.json() : null)).catch(() => null));
    }
    return cache.get(spec);
  }

  // The game's keyword markup -> text with hoverable keywords
  function rich(text) {
    const out = document.createDocumentFragment();
    const pattern = /\[([^\]|]+)(?:\|([^\]]+))?\]/g;
    let at = 0;
    for (const match of String(text || "").matchAll(pattern)) {
      if (match.index > at) out.append(text.slice(at, match.index));
      out.append(keywordSpan(match[1], match[2] || match[1]));
      at = match.index + match[0].length;
    }
    if (at < String(text || "").length) out.append(String(text).slice(at));
    return out;
  }

  function keywordSpan(id, shown) {
    const span = document.createElement("span");
    span.className = "kw";
    span.dataset.tip = `keyword:${id}`;
    span.tabIndex = 0;
    span.textContent = shown;
    return span;
  }

  function paragraphs(text) {
    return String(text || "").replace(/\r/g, "").split(/\n\s*\n|\n/).filter((p) => p.trim()).map((p) => {
      const node = document.createElement("p");
      node.append(rich(p));
      return node;
    });
  }

  function line(cls, ...children) {
    const node = document.createElement("div");
    node.className = cls;
    for (const child of children) if (child != null) node.append(child);
    return node;
  }

  function lineList(cls, lines) {
    const list = document.createElement("ul");
    list.className = cls;
    for (const text of lines || []) {
      const item = document.createElement("li");
      item.append(rich(text));
      list.append(item);
    }
    return list;
  }

  function separator() {
    return line("tip-sep");
  }

  function render(entry, spec) {
    const card = document.createElement("div");
    const kind = entry?.kind || spec.split(":")[0];
    card.className = `tipcard tip-${kind}${entry?.support ? " tip-support" : ""}`;
    card.setAttribute("role", "tooltip");
    card.id = `tipcard-${++lastId}`;
    if (!entry) {
      card.append(line("tip-head", spec.split(":").slice(1).join(":")), line("tip-body tip-missing", "No game text found for this."));
      return card;
    }
    const subtitle = {
      gem: entry.support ? "Support gem" : "Skill gem", keyword: "Keyword",
      passive: [entry.type, entry.ascendancy].filter(Boolean).join(" · "), unique: entry.base, base: entry.type,
    }[kind];
    // (slice 5) the thing's own art from the game, when extracted
    const artKind = { gem: "gem", unique: "unique", base: "base" }[kind];
    const art = artKind && globalThis.Art?.fileOf(artKind, entry.name) ? Art.icon(artKind, entry.name, kind === "gem" ? 48 : 72, "tip-art") : null;
    card.append(line("tip-head", art, line("tip-name", entry.name), subtitle ? line("tip-sub", subtitle) : null));
    const body = line("tip-body");
    if (kind === "gem") {
      if (entry.tags?.length) {
        const tags = line("tip-tags");
        entry.tags.forEach((tag, i) => { if (i) tags.append(", "); tags.append(rich(tag)); });
        body.append(tags);
      }
      // The gem's colour: the attributes its requirement comes from (PoB's reqStr / reqDex / reqInt shares)
      const attrs = entry.req ? ["str", "dex", "int"].filter((a) => entry.req[a]) : [];
      if (attrs.length) body.append(line("tip-req", `${attrs.map((a) => ({ str: "Strength", dex: "Dexterity", int: "Intelligence" }[a])).join(" / ")} gem`));
      body.append(separator(), ...paragraphs(entry.text));
    } else if (kind === "keyword") {
      body.append(...paragraphs(entry.text));
    } else if (kind === "passive") {
      body.append(lineList("tip-mods", entry.lines));
    } else if (kind === "unique" || kind === "base") {
      if (entry.implicits?.length) body.append(lineList("tip-mods tip-implicit", entry.implicits), separator());
      if (entry.lines?.length) body.append(lineList("tip-mods", entry.lines));
      if (kind === "base" && entry.req) {
        const parts = Object.entries(entry.req).filter(([, v]) => v).map(([k, v]) => `${k === "level" ? "Level" : k[0].toUpperCase() + k.slice(1)} ${v}`);
        if (parts.length) body.append(line("tip-req", `Requires ${parts.join(", ")}`));
      }
    }
    card.append(body);
    if (entry.source) card.append(line("tip-source", `From ${entry.source}`));
    return card;
  }

  function place(card, target) {
    const rect = target.getBoundingClientRect();
    const margin = 8;
    card.style.left = "0px";
    card.style.top = "0px";
    const width = card.offsetWidth;
    const height = card.offsetHeight;
    const nested = target.closest(".tipcard");
    let left = nested ? nested.getBoundingClientRect().right + 6 : rect.left;
    if (left + width > innerWidth - margin) left = nested ? nested.getBoundingClientRect().left - width - 6 : innerWidth - width - margin;
    left = Math.max(margin, left);
    let top = nested ? rect.top - 10 : rect.bottom + 6;
    if (top + height > innerHeight - margin) top = nested ? innerHeight - height - margin : rect.top - height - 6;
    top = Math.max(margin, top);
    card.style.left = `${left + scrollX}px`;
    card.style.top = `${top + scrollY}px`;
  }

  function depthOf(target) {
    const host = target.closest(".tipcard");
    if (!host) return 0;
    const index = stack.findIndex((open) => open.card === host);
    return index < 0 ? 0 : index + 1;
  }

  function closeFrom(depth) {
    while (stack.length > depth) {
      const { target, card } = stack.pop();
      card.remove();
      target.removeAttribute("aria-describedby");
    }
  }

  async function open(target) {
    const spec = target.dataset.tip;
    if (!spec) return;
    const depth = depthOf(target);
    if (stack[depth]?.target === target) return;
    closeFrom(depth);
    const entry = await fetchEntry(spec);
    if (depthOf(target) !== depth || stack.length !== depth || !target.isConnected) return; // moved on meanwhile
    const card = render(entry, spec);
    document.body.append(card);
    place(card, target);
    target.setAttribute("aria-describedby", card.id);
    stack.push({ target, card });
  }

  function insideOpen(node) {
    return stack.some(({ target, card }) => target.contains(node) || card.contains(node));
  }

  document.addEventListener("mouseover", (event) => {
    const target = event.target.closest?.("[data-tip]");
    clearTimeout(closeTimer);
    if (target) {
      clearTimeout(openTimer);
      openTimer = setTimeout(() => open(target), 120);
    } else if (!insideOpen(event.target)) {
      clearTimeout(openTimer);
      closeTimer = setTimeout(() => closeFrom(0), 220);
    } else {
      // over an open card but not a keyword: close cards deeper than this one
      const host = event.target.closest(".tipcard");
      const index = stack.findIndex((o) => o.card === host);
      if (index >= 0) closeTimer = setTimeout(() => closeFrom(index + 1), 300);
    }
  });
  document.addEventListener("focusin", (event) => {
    const target = event.target.closest?.("[data-tip]");
    if (target) open(target);
    else if (!insideOpen(event.target)) closeFrom(0);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && stack.length) {
      const top = stack[stack.length - 1].target;
      closeFrom(stack.length - 1);
      if (top.closest(".tipcard")) top.focus();
    }
  });
  window.addEventListener("scroll", () => closeFrom(0), { passive: true });

  /** A span for a game thing: the name, hoverable for its card. */
  function thing(kind, name, text = name, cls = "") {
    const span = document.createElement("span");
    span.className = `thing thing-${kind}${cls ? ` ${cls}` : ""}`;
    span.dataset.tip = `${kind}:${name}`;
    span.tabIndex = 0;
    if (globalThis.Art && ["gem", "unique", "base"].includes(kind)) span.append(Art.icon(kind, name, 18, "inline"));
    span.append(text);
    return span;
  }

  function termPattern() {
    if (!keywordTerms) {
      keywordTerms = fetch("/api/lore/keywords").then((r) => (r.ok ? r.json() : {})).then((terms) => {
        // Capitalised terms of 4+ letters, as the game writes them in text ("Ignite", "Electrocution", "Shocked Ground")
        const byTerm = new Map();
        for (const [id, term] of Object.entries(terms)) {
          for (const word of new Set([term, id])) if (/^[A-Z][A-Za-z' ]{3,}$/.test(word)) byTerm.set(word, id);
        }
        if (!byTerm.size) return null;
        const words = [...byTerm.keys()].sort((a, b) => b.length - a.length).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
        return { regex: new RegExp(`\\b(${words.join("|")})\\b`, "g"), byTerm };
      }).catch(() => null);
    }
    return keywordTerms;
  }

  /** Mark the game's keyword terms in an element's text (first time each term appears in it). */
  async function keywordize(root) {
    const pattern = await termPattern();
    if (!pattern || !root?.isConnected) return;
    const seen = new Set();
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: (node) => (node.parentElement.closest("[data-tip], button, a, textarea, input, select, th, .stats, .no-kw")
        ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      const text = node.nodeValue;
      pattern.regex.lastIndex = 0;
      if (!pattern.regex.test(text)) continue;
      const out = document.createDocumentFragment();
      let at = 0;
      pattern.regex.lastIndex = 0;
      for (const match of text.matchAll(pattern.regex)) {
        if (seen.has(match[1])) continue;
        seen.add(match[1]);
        out.append(text.slice(at, match.index), keywordSpan(pattern.byTerm.get(match[1]), match[1]));
        at = match.index + match[0].length;
      }
      if (at === 0) continue;
      out.append(text.slice(at));
      node.replaceWith(out);
    }
  }

  return { thing, rich, keywordize, closeAll: () => closeFrom(0) };
})();
globalThis.Tips = Tips; // (the manager's review 22:22) a top-level const is not on globalThis
