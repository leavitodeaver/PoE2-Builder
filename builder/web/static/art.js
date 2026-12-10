"use strict";

// The game's own art and font on the page (UI1 slice 5), from /api/art: extracted from the user's own game install into
// data/ (builder/web/gameart.py), never shipped with the tool. Until it is extracted every icon is a lettered
// placeholder and headings use a serif; the page works the same.

const Art = (() => {
  let index = null; // the art index once loaded ({available: false} without art)
  const ready = fetch("/api/art").then((r) => (r.ok ? r.json() : { available: false })).catch(() => ({ available: false }))
    .then((data) => {
      index = data;
      if (data.available) {
        loadFonts(data.fonts || {});
        document.documentElement.classList.add("has-art");
        document.dispatchEvent(new CustomEvent("art-ready"));
      }
      return data;
    });

  function loadFonts(fonts) {
    // The game's font under the names style.css asks for
    const faces = [["fontin-smallcaps", "Fontin SmallCaps", "normal", "normal"], ["fontin-regular", "Fontin", "normal", "normal"],
      ["fontin-bold", "Fontin", "normal", "bold"], ["fontin-italic", "Fontin", "italic", "normal"]];
    for (const [stem, family, style, weight] of faces) {
      if (!fonts[stem] || !globalThis.FontFace) continue;
      const face = new FontFace(family, `url(/api/art/fonts/${encodeURIComponent(fonts[stem])})`, { style, weight, display: "swap" });
      face.load().then((loaded) => document.fonts.add(loaded)).catch(() => { /* the serif stays */ });
    }
  }

  const GROUPS = { gem: ["gems"], skill: ["skills", "gems"], unique: ["uniques"], base: ["bases"] };

  function fileOf(kind, name) {
    if (!index?.available || !name) return null;
    for (const group of GROUPS[kind] || []) {
      const file = index[group]?.[name];
      if (file) return file;
    }
    return null;
  }

  /** An <img> of a thing's art (kind: gem, skill, unique, base), or a lettered placeholder. Fills in once art loads. */
  function icon(kind, name, size = 24, cls = "") {
    const holder = document.createElement("span");
    holder.className = `art-icon art-${kind}${cls ? ` ${cls}` : ""}`;
    holder.style.setProperty("--size", `${size}px`);
    holder.setAttribute("aria-hidden", "true");
    const fill = () => {
      const file = fileOf(kind, name);
      if (file) {
        const img = document.createElement("img");
        img.src = `/api/art/img/${file}`;
        img.alt = "";
        img.loading = "lazy";
        img.decoding = "async";
        holder.replaceChildren(img);
        holder.classList.remove("art-none");
      } else {
        holder.textContent = (name || "?").replace(/^the /i, "").charAt(0).toUpperCase();
        holder.classList.add("art-none");
      }
    };
    fill();
    if (!index) ready.then(fill);
    return holder;
  }

  return { ready, icon, fileOf, index: () => index };
})();
globalThis.Art = Art; // (the manager's review 22:22) a top-level const is not on globalThis: the other scripts look here
