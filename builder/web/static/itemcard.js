"use strict";

// In-game item cards (UI4; THE USER, 10 Dec: "when adding an item this way, it should add it in a nicely formatted box to
// look like it does in game, displaying all the stats with the proper art"). ItemCard.render(card) draws the parts
// /api/owned/read returns as `card` (builder/request/itemtext.py): the header in its rarity's frame (the game's
// ItemsHeader<Rarity>Left / Middle / Right pieces), the name and base, properties, requirements, item level, the enchant
// / rune / implicit / explicit sections between the game's separators, flavour text, Corrupted, and the item's art
// beside it. The art comes from /api/art (art.js: extracted from the user's own game, never shipped); without it the
// card draws the same parts with plain styling (a gradient header, line separators, a lettered placeholder).

const ItemCard = (() => {
  const FRAME = { NORMAL: "White", MAGIC: "Magic", RARE: "Rare", UNIQUE: "Unique", RELIC: "Unique" };
  const SEPARATOR = { NORMAL: "White", MAGIC: "Magic", RARE: "Rare", UNIQUE: "Unique", RELIC: "Unique" };
  const trimmed = new Map(); // art file -> Promise<data URL | null>: the piece cut to its drawn area

  // The game's header and separator textures are stored padded on the right and bottom (to the texture's size); cut
  // each to its opaque area so the pieces join up. Read from the image itself, so other art drops in as it is.
  function trim(file) {
    if (!trimmed.has(file)) {
      trimmed.set(file, new Promise((resolve) => {
        if (typeof Image === "undefined") return resolve(null); // (no browser: the plain styling stays)
        const img = new Image();
        img.onload = () => {
          try {
            const canvas = document.createElement("canvas");
            canvas.width = img.naturalWidth;
            canvas.height = img.naturalHeight;
            const ctx = canvas.getContext("2d");
            ctx.drawImage(img, 0, 0);
            const { data, width, height } = ctx.getImageData(0, 0, canvas.width, canvas.height);
            let right = 0;
            let bottom = 0;
            let left = width;
            let top = height;
            for (let y = 0; y < height; y++) {
              for (let x = 0; x < width; x++) {
                if (data[(y * width + x) * 4 + 3] > 8) {
                  if (x < left) left = x;
                  if (x > right) right = x;
                  if (y < top) top = y;
                  if (y > bottom) bottom = y;
                }
              }
            }
            if (right < left) return resolve(null);
            const out = document.createElement("canvas");
            out.width = right - left + 1;
            out.height = bottom - top + 1;
            out.getContext("2d").drawImage(canvas, left, top, out.width, out.height, 0, 0, out.width, out.height);
            resolve({ url: out.toDataURL("image/png"), width: out.width, height: out.height });
          } catch {
            resolve(null);
          }
        };
        img.onerror = () => resolve(null);
        img.src = `/api/art/img/${file}`;
      }));
    }
    return trimmed.get(file);
  }

  function uiFile(piece) {
    const index = globalThis.Art?.index();
    return index?.available ? index.ui?.[piece] || null : null;
  }

  function node(tag, cls, ...children) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    for (const child of children) if (child != null && child !== false) el.append(child);
    return el;
  }

  // The header: the game's three-piece frame when the art is there (a gradient band otherwise)
  function header(card, double) {
    const head = node("div", `ic-head ${double ? "ic-double" : "ic-single"}`);
    const names = node("div", "ic-names");
    names.append(node("div", "ic-name", card.name || card.base_line || card.base));
    if (double && card.base_line && card.base_line !== card.name) names.append(node("div", "ic-name ic-base", card.base_line));
    head.append(names);
    const kind = FRAME[card.rarity] || "White";
    const pieces = ["Left", "Middle", "Right"].map((side) => uiFile(`ItemsHeader${kind}${side}`));
    if (pieces.every(Boolean)) {
      Promise.all(pieces.map(trim)).then(([left, middle, right]) => {
        if (!left || !middle || !right) return;
        const h = double ? 56 : 34; // drawn height; each piece keeps its own proportions
        const w = (p) => Math.round((p.width * h) / p.height);
        const piece = (cls, art, width) => {
          const el = node("span", `ic-frame ${cls}`);
          el.style.backgroundImage = `url(${art.url})`;
          el.style.backgroundSize = `${w(art)}px ${h}px`;
          if (width) el.style.width = `${width}px`;
          return el;
        };
        head.style.setProperty("--ic-h", `${h}px`);
        head.style.setProperty("--ic-lw", `${w(left)}px`);
        head.style.setProperty("--ic-rw", `${w(right)}px`);
        head.prepend(piece("ic-fl", left, w(left)), piece("ic-fm", middle), piece("ic-fr", right, w(right)));
        head.classList.add("ic-framed");
      });
    }
    return head;
  }

  function separator(rarity) {
    const sep = node("div", "ic-sep");
    const file = uiFile(`ItemsSeparator${SEPARATOR[rarity] || "White"}`);
    if (file) {
      trim(file).then((piece) => {
        if (!piece) return;
        const img = document.createElement("img");
        img.src = piece.url;
        img.alt = "";
        sep.replaceChildren(img);
        sep.classList.add("ic-sep-art");
      });
    }
    return sep;
  }

  // "39-62 (fire), 9-14 (cold)": each range in its element's colour
  function propertyValue(prop) {
    const out = node("span", `ic-value${prop.augmented ? " ic-augmented" : ""}${prop.base ? " ic-from-base" : ""}`);
    const parts = String(prop.value).split(/,\s*/);
    parts.forEach((part, i) => {
      if (i) out.append(", ");
      const match = part.match(/^(.*?)\s*\((fire|cold|lightning|chaos)\)$/i);
      out.append(match ? node("span", `ic-${match[2].toLowerCase()}`, match[1]) : part);
    });
    return out;
  }

  function properties(card) {
    if (!card.properties?.length) return null;
    const block = node("div", "ic-block ic-props");
    for (const prop of card.properties) {
      const row = node("div", "ic-prop", node("span", "ic-label", `${prop.name}: `), propertyValue(prop));
      if (prop.base) row.title = "The base type's own value (the pasted text didn't give it)";
      block.append(row);
    }
    return block;
  }

  function requirements(card) {
    const req = card.requires || {};
    const parts = [];
    if (req.level) parts.push(["Level ", req.level]);
    for (const [key, label] of [["str", "Str"], ["dex", "Dex"], ["int", "Int"]]) if (req[key]) parts.push([req[key], ` ${label}`]);
    if (!parts.length) return null;
    const row = node("div", "ic-prop ic-req", node("span", "ic-label", "Requires: "));
    parts.forEach(([a, b], i) => {
      if (i) row.append(node("span", "ic-label", ", "));
      if (typeof a === "number") row.append(node("span", "ic-value", String(a)), node("span", "ic-label", b));
      else row.append(node("span", "ic-label", a), node("span", "ic-value", String(b)));
    });
    return node("div", "ic-block", row);
  }

  function modLine(mod) {
    const row = node("div", `ic-mod ic-${mod.kind}${mod.tag ? ` ic-tag-${mod.tag}` : ""}`, mod.text);
    if (mod.ranges?.length) row.append(node("span", "ic-range", ` (${mod.ranges.join(", ")})`));
    const tips = [mod.affix, mod.tag ? `${mod.tag[0].toUpperCase()}${mod.tag.slice(1)} modifier` : null].filter(Boolean);
    if (tips.length) row.title = tips.join(" · ");
    return row;
  }

  // The game's order: enchants and runes, implicits (and skills the base grants), explicits, flavour, usage
  const SECTIONS = [["enchant", "rune"], ["implicit"], ["granted"], ["explicit"], ["flavour"], ["usage"]];

  function render(card, options = {}) {
    const rarity = card.rarity || "NORMAL";
    const double = rarity === "RARE" || rarity === "UNIQUE" || rarity === "RELIC";
    const box = node("div", `itemcard ic-${rarity.toLowerCase()}${options.compact ? " ic-compact" : ""}`);
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", `${card.name} (${rarity.toLowerCase()} ${card.base || ""})`);

    const tip = node("div", "ic-tip");
    tip.append(header(card, double));
    const body = node("div", "ic-body");
    const blocks = [];
    const props = properties(card);
    if (props) blocks.push(props);
    const req = requirements(card);
    if (req) blocks.push(req);
    const meta = [];
    if (card.sockets) meta.push(node("div", "ic-prop", node("span", "ic-label", "Sockets: "), node("span", "ic-value", "S ".repeat(card.sockets).trim())));
    if (card.item_level) meta.push(node("div", "ic-prop", node("span", "ic-label", "Item Level: "), node("span", "ic-value", String(card.item_level))));
    if (meta.length) blocks.push(node("div", "ic-block", ...meta));
    for (const kinds of SECTIONS) {
      const mods = (card.mods || []).filter((m) => kinds.includes(m.kind));
      if (mods.length) blocks.push(node("div", `ic-block ic-section-${kinds[0]}`, ...mods.map(modLine)));
    }
    const flags = [];
    if ((card.flags || []).includes("unidentified")) flags.push(node("div", "ic-flag ic-unidentified", "Unidentified"));
    if ((card.flags || []).includes("mirrored")) flags.push(node("div", "ic-flag", "Mirrored"));
    if ((card.flags || []).includes("sanctified")) flags.push(node("div", "ic-flag", "Sanctified"));
    if ((card.flags || []).includes("corrupted")) flags.push(node("div", "ic-flag ic-corrupted", "Corrupted"));
    if (flags.length) blocks.push(node("div", "ic-block", ...flags));
    blocks.forEach((block, i) => {
      if (i) body.append(separator(rarity));
      body.append(block);
    });
    if (card.note) body.append(node("div", "ic-note", `Note: ${card.note}`));
    tip.append(body);

    // The item's art beside the card: the unique's own art, else its base's (a lettered placeholder without art)
    const artName = rarity === "UNIQUE" || rarity === "RELIC" ? card.name : card.base;
    const kind = (rarity === "UNIQUE" || rarity === "RELIC") && globalThis.Art?.fileOf("unique", card.name) ? "unique" : "base";
    const art = node("div", "ic-art");
    if (globalThis.Art) art.append(globalThis.Art.icon(kind, kind === "unique" ? artName : card.base, options.compact ? 72 : 96, "ic-icon"));
    box.append(art, tip);
    return box;
  }

  return { render };
})();
globalThis.ItemCard = ItemCard;
