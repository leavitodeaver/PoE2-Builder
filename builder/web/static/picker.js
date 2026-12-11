"use strict";

// (UI2) The searchable dropdown every requirement / ban field uses (THE USER, 10 Dec: "a dropdown that lists everything
// with a search bar, so I can scroll thru the list ... when choosing anything, it should be put in the moment you click
// it"). A combobox: the field is the search bar; focusing or clicking it opens the full list below it (scrollable, drawn
// in pages as you scroll), typing filters it, a click adds the entry at once; arrows + Enter and Escape for the keyboard.
// Each entry carries the thing's icon and hover card (art.js, tooltip.js) when it has one.

const Picker = (() => {
  const PAGE = 120; // rows drawn at a time; more as the list scrolls
  let counter = 0;
  let openOne = null; // the picker whose list is open (one at a time)

  const make = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  };

  function label(kind, name) {
    // A hoverable name (with its icon) for the kinds the hover cards know; plain text otherwise
    if (kind && globalThis.Tips) return Tips.thing(kind, name);
    return make("span", "thing", name);
  }

  /**
   * Turn `input` (an <input>, made here when omitted) into a searchable dropdown.
   * opts: items() -> [{name, note?}] (the full list, read each time it opens); kind (hover-card kind: gem, unique,
   * passive) or null; onPick(name) (called the moment an entry is clicked or Enter is pressed); single (the field keeps
   * the picked name, as a select would: main skill, weapon unique); whyExcluded(name) -> the note when an excluded
   * name is typed (UI8); whyNotListed(text) -> {name, reason} for a real entry the list leaves out for now, or null
   * (UI8); exclude() -> Set of names to leave out (already
   * picked); placeholder; ariaLabel. (UI6) An item may carry `group` (the list shows a header per group, in the order
   * of opts.groups, the matches kept under their group) and `tip` (the row's hover text: the game's definition).
   */
  function attach(input, opts) {
    const id = `picker-${++counter}`;
    if (!input) input = make("input");
    const wrap = make("div", `picker${opts.single ? " single" : ""}`);
    const panel = make("div", "picker-panel");
    panel.hidden = true;
    const count = make("p", "picker-count");
    const list = make("ul", "picker-list");
    list.id = `${id}-list`;
    list.setAttribute("role", "listbox");
    panel.append(count, list);
    const toggle = make("button", "picker-toggle", "▾");
    toggle.type = "button";
    toggle.tabIndex = -1;
    toggle.setAttribute("aria-label", "Show the whole list");

    if (input.parentNode) input.replaceWith(wrap);
    wrap.append(input, toggle, panel);
    input.removeAttribute("list");
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-controls", list.id);
    input.autocomplete = "off";
    if (opts.placeholder) input.placeholder = opts.placeholder;
    Match.adopt(input); // (UI9) searched by the shared matcher; its tooltip says how
    if (opts.ariaLabel) input.setAttribute("aria-label", opts.ariaLabel);

    let matches = [];
    let shown = 0;
    let active = -1;

    function filter() {
      const skip = opts.exclude ? opts.exclude() : new Set();
      const all = opts.items().filter((item) => !skip.has(item.name));
      let query = input.value.trim().toLowerCase();
      // a single-choice field showing its chosen name opens on the whole list, the chosen one first
      if (opts.single && all.some((item) => item.name.toLowerCase() === query) && input.dataset.typing !== "1") {
        return all.filter((item) => item.name.toLowerCase() === query).concat(all.filter((item) => item.name.toLowerCase() !== query));
      }
      if (!query) return grouped(all);
      // (UI9; THE USER 10 Dec: "crit chance" finds "Critical Hit Chance") the shared matcher (match.js): every word,
      // any order, as a word-start in the name (best), its note, group or search text (opts / item.search: e.g. a
      // unique's or passive's stat lines); abbreviations too. Best first, then kept under their groups.
      return grouped(Match.rank(query, all, (item) => [item.name, item.note || "", item.group || "", item.search || ""]));
    }

    // (UI6) items with a group stay under it, the groups in opts.groups' order (a stable sort: the best matches first
    // within each group)
    function grouped(items) {
      if (!opts.groups || !items.some((item) => item.group)) return items;
      const order = (item) => { const at = opts.groups.indexOf(item.group); return at < 0 ? opts.groups.length : at; };
      return items.map((item, i) => [order(item), i, item]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map((x) => x[2]);
    }

    function row(item, index) {
      const li = make("li", "picker-row");
      li.id = `${id}-o${index}`;
      li.setAttribute("role", "option");
      li.dataset.index = index;
      const name = label(opts.kind, item.name);
      name.tabIndex = -1; // the field keeps the keyboard; the row's hover card opens on the mouse
      li.append(name);
      if (item.note) li.append(make("span", "picker-note", item.note));
      // (UI9) a row found by its stats says which line matched ("Critical Exploit: 25% increased Critical Hit Chance")
      if (highlight && item.search && !Match.score(highlight, item.name, item.note || "")) {
        const lines = item.search.split(" · ");
        // the line that matches best on its own, else the one with the most matched letters (a word-start "Critical" over
        // an inside-word "crit" of "Alacrity")
        const best = lines.map((line) => [Match.score(highlight, line) * 1000 + Match.spans(highlight, line).reduce((n, [a, b]) => n + b - a, 0), line])
          .sort((a, b) => b[0] - a[0])[0];
        if (best && best[0]) { const why = make("span", "picker-why", best[1]); why.title = item.search; li.append(why); }
      }
      if (highlight) Match.mark(highlight, li); // (UI9) the matched parts of the name, note and line
      if (item.tip) li.title = item.tip;
      return li;
    }

    function more() {
      const end = Math.min(matches.length, shown + PAGE);
      const frag = document.createDocumentFragment();
      for (let i = shown; i < end; i++) {
        // (UI6) a header where the group changes (not an option: the keys and clicks skip it)
        if (matches[i].group && (i === 0 || matches[i - 1].group !== matches[i].group)) {
          const head = make("li", "picker-group", matches[i].group);
          head.setAttribute("role", "presentation");
          frag.append(head);
        }
        frag.append(row(matches[i], i));
      }
      list.append(frag);
      shown = end;
    }

    let highlight = null; // the compiled query the rows mark, or null (the whole list)

    function draw() {
      matches = filter();
      const typed = input.value.trim();
      highlight = typed && !(opts.single && input.dataset.typing !== "1" && matches[0]?.name.toLowerCase() === typed.toLowerCase())
        ? Match.compile(typed) : null;
      shown = 0;
      active = -1;
      list.replaceChildren();
      list.scrollTop = 0;
      const total = opts.items().length;
      count.textContent = matches.length === total ? `${total} to choose from: type to narrow, scroll for more`
        : `${matches.length} of ${total} match`;
      if (!matches.length) list.append(make("li", "picker-empty", "Nothing matches"));
      more();
    }

    function setActive(index) {
      list.querySelector(".picker-row.active")?.classList.remove("active");
      active = Math.max(-1, Math.min(index, matches.length - 1));
      if (active < 0) { input.removeAttribute("aria-activedescendant"); return; }
      while (active >= shown) more();
      const li = list.querySelector(`[data-index="${active}"]`);
      li.classList.add("active");
      input.setAttribute("aria-activedescendant", li.id);
      li.scrollIntoView({ block: "nearest" });
    }

    function open() {
      if (openOne && openOne !== api) openOne.close();
      openOne = api;
      panel.hidden = false;
      input.setAttribute("aria-expanded", "true");
      draw();
    }

    function close() {
      input.dataset.typing = "";
      panel.hidden = true;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      if (openOne === api) openOne = null;
      opts.onClose?.();
    }

    // (UI2, the manager's review 10 Dec 10:04) The field only ever holds a real entry. A single field remembers its
    // last valid pick (empty = "any"); typed text counts once it is exactly an entry's name (any case), with the same
    // effect as clicking it; text that matches nothing is not taken: the field goes back to its last pick and says so.
    let lastValid = opts.single ? input.value.trim() : "";
    const flag = make("p", "picker-flag");
    flag.setAttribute("role", "status");
    flag.hidden = true;
    wrap.append(flag);

    function say(text) {
      flag.textContent = text;
      flag.hidden = !text;
    }

    function fireChange() {
      input.dispatchEvent(new Event("change", { bubbles: true })); // (synthetic: our own listener lets it through)
    }

    function exactly(text) {
      const wanted = text.trim().toLowerCase();
      return wanted ? opts.items().find((item) => item.name.toLowerCase() === wanted) || null : null;
    }

    // (UI8; UIBREAK1 F1-F3, F5) a name the list leaves out (already chosen, banned, pinned) is refused the same way
    // whether clicked (it isn't shown), typed in full or taken by Enter: with a note saying why
    function excluded(name) {
      return (opts.exclude ? opts.exclude() : new Set()).has(name);
    }
    function refuse(name) {
      input.value = opts.single ? lastValid : "";
      say(`“${name}” ${opts.whyExcluded?.(name) || "is already chosen or ruled out here"}, so it wasn't ${opts.single ? "taken" : "added"}.`);
    }

    /** Take what the field holds now (on leaving it, Enter, a load): an exact entry, empty, or nothing. */
    function commit(loading = false) {
      const text = input.value.trim();
      if (opts.single) {
        if (!text) {
          input.value = "";
          if (lastValid !== "") { lastValid = ""; say(""); fireChange(); }
          return;
        }
        const hit = exactly(text);
        // (a saved request's value is kept even if it clashes: the request check names the clash, nothing is dropped)
        if (hit && !loading && excluded(hit.name) && hit.name !== lastValid) { refuse(hit.name); fireChange(); return; }
        if (hit) {
          const changed = hit.name !== lastValid || input.value !== hit.name;
          input.value = hit.name;
          lastValid = hit.name;
          // (a second commit of the same pick, leaving the field after a refusal, keeps the refusal's note showing)
          if (changed) { say(""); fireChange(); opts.onPick?.(hit.name); }
          return;
        }
        input.value = lastValid;
        say(`“${text}” isn't in the list, so it wasn't taken${lastValid ? `: still ${lastValid}` : ""}. Pick one from the list.`);
        fireChange();
        return;
      }
      if (!text) return;
      input.value = "";
      const hit = exactly(text);
      // (UI8; UIBREAK1 F8) a real entry the list leaves out for now (full slots, another class's passive) says why
      const why = hit ? null : opts.whyNotListed?.(text);
      if (!hit) { say(why ? `“${why.name}” wasn't added: ${why.reason}.` : `“${text}” isn't in the list, so it wasn't added. Pick one from the list.`); return; }
      if (excluded(hit.name)) { refuse(hit.name); return; }
      say("");
      opts.onPick?.(hit.name);
    }

    function pick(name, byMouse = false) {
      say("");
      if (opts.single) {
        input.value = name;
        lastValid = name;
        fireChange();
      } else {
        input.value = "";
      }
      close();
      opts.onPick?.(name);
      // a click is done with the field: the next click or key goes where the user points, not back into it
      if (byMouse && input.isConnected) input.blur();
    }

    list.addEventListener("scroll", () => {
      if (list.scrollTop + list.clientHeight > list.scrollHeight - 200 && shown < matches.length) more();
    });
    // mousedown keeps the focus in the field (so the list doesn't close before the click lands)
    panel.addEventListener("mousedown", (event) => event.preventDefault());
    list.addEventListener("click", (event) => {
      // (a field inside a <label>, the main skill's: the browser would pass the click on to the field and open it again)
      event.preventDefault();
      const li = event.target.closest(".picker-row");
      if (li) pick(matches[Number(li.dataset.index)].name, true);
    });
    toggle.addEventListener("mousedown", (event) => event.preventDefault());
    toggle.addEventListener("click", (event) => {
      event.preventDefault();
      if (panel.hidden) { input.focus(); open(); } else close();
    });
    // the browser's own change (typed text, on leaving the field) never reaches the page: commit() decides what counts
    input.addEventListener("change", (event) => {
      if (event.isTrusted) { event.stopImmediatePropagation(); commit(); }
    });
    input.addEventListener("focus", () => { if (panel.hidden) open(); });
    input.addEventListener("click", () => { if (panel.hidden) open(); });
    input.addEventListener("input", () => { say(""); input.dataset.typing = "1"; if (panel.hidden) open(); else draw(); });
    input.addEventListener("blur", () => setTimeout(() => {
      if (document.activeElement !== input) { commit(); close(); }
    }, 120));
    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown") { event.preventDefault(); if (panel.hidden) open(); setActive(active + 1); }
      else if (event.key === "ArrowUp") { event.preventDefault(); setActive(active - 1); }
      else if (event.key === "Escape") {
        if (!panel.hidden) { event.preventDefault(); input.value = opts.single ? lastValid : ""; close(); }
        say(""); // (UI8; F8: Escape clears the note too)
      } else if (event.key === "Enter") {
        event.preventDefault();
        const chosen = active >= 0 ? matches[active] : exactly(input.value) || (matches.length === 1 ? matches[0] : null);
        // (UI8; UIBREAK1 F17) a keyboard pick taps like a click does (a click's tap comes from sounds.js), a refusal lower
        if (chosen && excluded(chosen.name)) { refuse(chosen.name); close(); globalThis.Sounds?.play("ban"); }
        else if (chosen) { pick(chosen.name); globalThis.Sounds?.play("select"); }
        else commit();
      } else if (event.key === "Tab") close();
    });

    const api = {
      input, wrap, open, close, refresh: () => { if (!panel.hidden) draw(); },
      // after the page writes a value itself (a saved request loaded): take it if it is an entry, else drop it, flagged
      settle: () => { lastValid = ""; commit(true); },
      flagged: () => !flag.hidden,
    };
    return api;
  }

  document.addEventListener("mousedown", (event) => {
    if (openOne && !openOne.wrap.contains(event.target)) openOne.close();
  });

  return { attach };
})();
globalThis.Picker = Picker;
