// The tool's own window and the trade site beside the page (WIN1; builder/web/windowed.py): the price check on an item, its
// waiting line, trade-site links that open in the window, how to get the window where it is missing, the log.
// Uses app.js's el, $, api, formatPrice when it runs. Loaded before app.js.

const Trade = (() => {
  // Whether THIS page stands in the tool's window (web/__main__.py opens it with ?window=1); `state.own`: whether there is one
  const IN_WINDOW = new URLSearchParams(location.search).has("window");
  const SITE = "https://www.pathofexile.com/trade2";
  let state = { own: IN_WINDOW, trade: null, missing: null };
  const listeners = new Set();  // told when the state is read anew
  const line = [];  // the checks clicked and not answered yet, in the order of the clicks
  let running = false;

  async function refresh() {
    try {
      state = await api("/api/window");
      listeners.forEach((tell) => tell(state));
    } catch { /* an older server, or it is ending */ }
    return state;
  }

  // Words -------------------------------------------------------------------------------------------------------------

  const clock = (at) => {
    const day = new Date(at * 1000);
    const time = day.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    return day.toDateString() === new Date().toDateString() ? time : `${day.toLocaleDateString()} ${time}`;
  };
  const ago = (at, now = Date.now() / 1000) => (now - at < 60 ? "just now" : `${age(now - at)} ago`);
  const age = (seconds) => {
    const minutes = Math.max(1, Math.round(seconds / 60));
    if (minutes < 90) return `${minutes} min`;
    return minutes < 36 * 60 ? `${Math.round(minutes / 60)} h` : `${Math.round(minutes / 1440)} days`;
  };
  // Small prices in exalted orbs, as sellers write them; the rest in divines
  const whole = (n) => (n >= 10 ? Math.round(n).toLocaleString() : String(Math.round(n * 10) / 10));
  const unit = (divine, exalted) => (exalted && divine < 0.5 ? [divine / exalted, "exalted"] : [divine, "divine"]);
  const price = (divine, exalted) => { const [n, name] = unit(divine, exalted); return `${whole(n)} ${name}`; };
  function range(low, high, exalted) {
    const [a, one] = unit(low, exalted), [b, two] = unit(high, exalted);
    if (one !== two) return `${whole(a)} ${one} to ${whole(b)} ${two}`;
    return whole(a) === whole(b) ? `${whole(a)} ${one}` : `${whole(a)} to ${whole(b)} ${one}`;
  }
  const several = (n, one, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`;

  function askedFor(asked) {
    if (!asked.points) return `Asked for: ${asked.what}`;
    if (asked.mode === "same" || asked.mode === "base") {
      const all = asked.lines.length;
      return `Asked for: ${asked.what} with ${all === 1 ? "this line" : `all ${all} of these lines`}, at the same tier or better`;
    }
    const each = asked.lines.every((l) => l.points === 1);
    if (each) return `Asked for: ${asked.what} with at least ${asked.least} of these ${asked.points} lines`;
    return `Asked for: ${asked.what} with at least ${asked.least} of ${asked.points} points in `
      + (asked.lines.length === 1 ? "this line" : `these ${asked.lines.length} lines`);
  }

  // One check's answer as the page shows it
  function answer(found, again) {
    const { asked } = found;
    const parts = [];
    if (found.state === "found") {
      const [young, old] = found.newest == null ? [] : [age(found.at - found.newest), age(found.at - found.oldest)];
      const offers = !young ? "" : young === old ? ` · put up ${young} before` : ` · their offers ${young} to ${old} old`;
      parts.push(el("div", { class: "check-price" }, el("strong", {}, range(found.low, found.high, found.exalted)),
        found.sellers === 1 ? " · one seller" : ` · ${found.sellers} sellers`,
        offers, ` · looked at ${clock(found.at)}, ${ago(found.at)}`));
      if (found.sellers > 1) {
        parts.push(el("div", { class: "note" }, `From the cheapest to the middle one of the ${found.sellers} cheapest sellers, one price each; `
          + `${several(found.total, "item")} like it listed.`));
      }
      if (found.odd.length) {
        parts.push(el("div", { class: "note" }, `Left out: ${found.odd.map((p) => price(p, found.exalted)).join(" and ")}. The next seller asks `
          + "more than twice as much, so it is most likely a mistake or bait."));
      }
      if (asked.instead) parts.push(el("div", { class: "note" }, `Nobody sells the very same${asked.mode === "base" ? " on this base" : ""}, so this is the nearest there is.`));
      if (asked.mode === "base") parts.push(el("div", { class: "note" }, "The same lines at the same tiers, but on any base: look at its defences and its own line."));
      else if (!asked.exact) parts.push(el("div", { class: "note" }, asked.mode === "near"
        ? "Some of these are weaker than the one in your build: with one of them it may miss a requirement, such as 75% resistances."
        : "These sellers offer something near it, not quite the same."));
    } else {
      parts.push(el("div", { class: "check-price" }, el("strong", {}, found.total ? "No price one can read" : "Nobody sells one like it"),
        ` · looked at ${clock(found.at)}, ${ago(found.at)}`));
    }
    const details = asked.lines.length || asked.left.length ? el("details", {}, el("summary", {}, askedFor(asked)),
      el("ul", {}, asked.lines.map((l) => el("li", {}, l.text, !asked.points ? null : el("span", { class: "range" },
        l.at.length > 1 ? ` · ${l.points} points: one each from ${l.at.join(", ")}` : l.at.length ? ` · counts from ${l.at[0]}`
          : ` · ${several(l.points, "point")}`))),
      asked.left.map((l) => el("li", { class: "left" }, `Not asked for: ${l.text}`, el("span", { class: "range" }, ` · ${l.why}`)))))
      : el("div", { class: "note" }, askedFor(asked));
    parts.push(details, el("div", { class: "actions" },
      el("button", { type: "button", onclick: () => open(found.url) }, "See them on the trade site"),
      found.looser != null ? el("button", { type: "button", onclick: () => again(found.looser) },
        !asked.points ? "Ask without one of its lines" : found.looser === -1 ? "Ask on any base" : found.looser === -2 ? "Ask for weaker ones too"
          : `Ask for ${found.looser} of ${asked.points}`) : null,
      el("button", { type: "button", onclick: () => again(null) }, "Look again")));
    return parts;
  }

  // The line of clicks --------------------------------------------------------------------------------------------------

  const wait = (ms) => new Promise((done) => { setTimeout(done, ms); });

  async function work() {
    if (running) return;
    running = true;
    try {
      while (line.length) {
        const job = line[0];
        line.forEach((later, n) => { if (n) later.say(`In line: ${several(n, "check")} before it.`, true); });
        await one(job);
        line.splice(line.indexOf(job), 1);
      }
    } finally {
      running = false;
    }
  }

  async function one(job) {
    while (!job.gone) {
      job.say(state.trade?.state === "open" ? "Asking the trade site…" : "Opening the trade site…");
      let found;
      try {
        found = await api("/api/market/check", { method: "POST", body: job.body });
      } catch (error) {
        job.say(error.message, false, true);
        return;
      }
      if (found.state === "wait") {
        // The pace: the click waits its turn, seen, and can be taken back
        for (let left = found.wait; left > 0 && !job.gone; left -= 1) {
          job.say(`The next look goes out in ${left} s: we ask slowly, so that the trade site doesn't shut us out`
            + `${found.others > 2 ? `; it also counts ${found.others} looks by you or others on this connection` : ""}.`, true);
          await wait(1000);
        }
        continue;
      }
      if (found.state === "stopped") {
        stopped(job, found);
        return;
      }
      if (found.version && job.onVersion) job.onVersion(found.version);
      job.show(found);
      refresh();
      return;
    }
  }

  // Nothing goes out any more: every click in line is told, none is sent later by itself
  function stopped(job, found) {
    const until = found.until ? clock(found.until) : null;
    const words = found.kind === "check" || found.kind === "sign_in" ? found.why
      : found.kind === "hour" ? `The 60 looks for this hour are used up. The next can go at ${until}.`
        : `The trade site told us to stop asking for now. Nothing goes out until ${until}; click again after that.`;
    for (const each of line.splice(0, line.length, job)) {
      if (each !== job) each.gone = true;
      each.say(words, false, true);
    }
    if (found.kind === "check") passed(job);
  }

  // The site's check is in front of the user: when they have passed it, the page says so (and asks nothing by itself)
  async function passed(job) {
    for (let n = 0; n < 300; n += 1) {
      await wait(2000);
      if ((await refresh()).trade?.state === "open") {
        job.say("The trade site is open now. Click again to look.");
        return;
      }
    }
  }

  // The button and the row under an item: {button, row}, null where no check can be made. `known` fills in the last one
  function check(shopping, item, part = "item", onVersion = null) {
    const box = el("div", { class: "check" });
    const row = el("tr", { class: "check-row", hidden: true }, el("td", {}), el("td", { colspan: "4" }, box));
    const button = el("button", { type: "button", class: "check-button", onclick: () => ask(null) }, "Check price");
    let job = null, latest = null, before = [];  // the click under way; the last one; what stood here before it
    const settle = () => { button.textContent = "Check price"; job = null; };
    function ask(least) {
      if (job) {  // (a second click takes it back while it waits; the first in line sees `gone` and ends by itself)
        if (!job.waits) return;
        job.gone = true;
        if (line[0] !== job) line.splice(line.indexOf(job), 1);
        box.replaceChildren(...before);
        row.hidden = !before.length;
        settle();
        return;
      }
      before = [...box.childNodes];
      const mine = job = latest = {
        body: { item, part, league: shopping.league, least, level: shopping.level ?? null }, onVersion, gone: false, waits: false,
        say(words, waits = false, over = false) {
          if ((mine.gone && !over) || latest !== mine) return;
          mine.waits = waits;
          button.textContent = waits ? "Don't wait" : "Check price";
          row.hidden = false;
          box.replaceChildren(el("div", { class: over ? "note error-text" : "note", role: "status" }, words));
          if (over && job === mine) settle();
        },
        show(found) { if (!mine.gone) { fill(found); settle(); } },
      };
      line.push(mine);
      if (line.length > 1) mine.say(`In line: ${several(line.length - 1, "check")} before it.`, true);
      work();
    }
    const fill = (found) => { row.hidden = false; box.replaceChildren(...answer(found, ask).filter(Boolean)); };
    const place = { button, row, item, part, fill };
    const shown = () => { button.hidden = !state.own; };
    listeners.add(shown);
    shown();
    return place;
  }

  // The last check of each item of a list, from whenever it was made
  async function known(shopping, places) {
    if (!places.length) return;
    try {
      const { checks } = await api("/api/market/known", { method: "POST", body: { league: shopping.league, items: places.map(({ item, part }) => ({ item, part })) } });
      checks.forEach((found, n) => { if (found && places[n].row.hidden) places[n].fill(found); });
    } catch { /* the list stands without them */ }
  }

  // The trade site ----------------------------------------------------------------------------------------------------

  async function open(url) {
    if (IN_WINDOW) {
      const done = await api("/api/window/open", { method: "POST", body: { url } }).catch(() => ({}));
      if (done.opened) return;
    }
    window.open(url, "_blank", "noopener");
  }

  document.addEventListener("click", (event) => {
    const link = event.target.closest?.("a[href]");
    if (!IN_WINDOW || !link || !link.href.startsWith(SITE)) return;
    event.preventDefault();
    open(link.href);
  });

  // Settings, and the line on a PC without the window -----------------------------------------------------------------

  function missingLine(missing) {
    const words = el("span", {}, `PoE2 Builder can open in a window of its own, with price checks on the trade site in it. Here ${missing.why}. `);
    const bar = el("div", { class: "window-note", role: "note" }, words);
    if (missing.click) {
      const get = el("button", { type: "button", onclick: async () => {
        get.disabled = true;
        words.textContent = "Getting it… ";
        try {
          const done = await api("/api/window/get", { method: "POST" });
          words.textContent = done.opened ? "The window is open. You can close this tab." : `It is there now, but the window didn't open: ${done.why}. `;
          get.remove();
        } catch (error) {
          words.textContent = `${error.message} `;
          get.disabled = false;
        }
      } }, "Get the window");
      bar.append(get, el("span", { class: "hint" }, ` ${missing.how}`));
    } else bar.append(missing.how);
    bar.append(el("button", { type: "button", class: "icon", "aria-label": "Don't show this again", onclick: () => {
      try { localStorage.setItem("window-note", "seen"); } catch { /* private window */ }
      bar.remove();
    } }, "✕"));
    return bar;
  }

  function settings(now) {
    const card = $("window-card");
    if (!card) return;
    const said = el("p", { class: "hint", role: "status" });
    const button = (words, path, done) => el("button", { type: "button", class: "link", onclick: async () => {
      try { said.textContent = done(await api(path, { method: "POST" })); } catch (error) { said.textContent = error.message; }
    } }, words);
    const rows = [];
    if (now.own) {
      rows.push(el("dt", {}, "This page"), el("dd", {}, "in its own window ", button("Open it in my browser too", "/api/window/browser", () => "")),
        el("dt", {}, "Trade site"), el("dd", {}, { open: "open in the window ", check: "shows its check for people " }[now.trade?.state] || "not opened yet ",
          el("button", { type: "button", class: "link", onclick: () => open(SITE) }, "Show it"), " · ",
          button("Sign out and forget it", "/api/window/forget", () => "Everything the trade site kept in this window is deleted.")));
    } else {
      rows.push(el("dt", {}, "This page"), el("dd", {}, "in your browser. ", now.missing ? `No window of its own: ${now.missing.why}. ${now.missing.how}` : ""));
      if (now.stop) rows.push(el("dt", {}, "PoE2 Builder"), el("dd", {}, button("Stop it", "/api/stop", () => "Stopped. You can close this tab.")));
    }
    const log = el("pre", { class: "window-log", hidden: true });
    if (now.log) {
      rows.push(el("dt", {}, "Messages and errors"), el("dd", {}, el("button", { type: "button", class: "link", onclick: async () => {
        log.hidden = !log.hidden;
        if (log.hidden) return;
        try {
          const found = await api("/api/log");
          log.textContent = `${found.path}\n\n${found.lines.join("\n") || "(nothing yet)"}`;
        } catch (error) { log.textContent = error.message; }
      } }, "Show the log")));
    }
    card.replaceChildren(el("h2", {}, "Window"), el("dl", { class: "settings-list" }, rows), said, log);
  }

  async function begin() {
    await refresh();
    settings(state);
    listeners.add(settings);
    window.addEventListener("hashchange", () => { if (location.hash === "#/settings") refresh(); });
    let seen = null;
    try { seen = localStorage.getItem("window-note"); } catch { /* private window */ }
    if (state.missing && !seen) document.querySelector("main")?.before(missingLine(state.missing));
  }
  document.addEventListener("DOMContentLoaded", begin);

  return { check, known, open, inWindow: IN_WINDOW, words: { range, price, age, askedFor }, get state() { return state; } };
})();
globalThis.Trade = Trade;
