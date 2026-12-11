"use strict";

// (UI9; THE USER, 10 Dec: "I want to be able to type in "crit chance" and have it bring up everything with "critical
// hit chance". partial string matching") The one matcher every search box uses: the tree search, every picker, the
// Mechanics page, the Library and Check a build's lists.
//
// How a query matches a candidate:
// - Both sides are normalised: lowercase; GGG's 1.0 markup "[Key|Shown text]" / "[Word]" -> the shown text;
//   apostrophes dropped ("Hunter's" = "hunters"); accents dropped; everything else that isn't a letter (punctuation,
//   %, +, numbers, '#' placeholders) separates words.
// - The query is split into words. EVERY query word must match some word of the candidate, in any order, anywhere:
//   best as the START of a word ("crit" -> "Critical"), or, weaker, inside a word (3+ letters: "shock" ->
//   "Electroshock").
// - (UI10; UIBREAK3 F33) Each query word takes a DIFFERENT word of the candidate: one text word can't fill two query
//   words ("fire res" no longer matches "Fires Projectiles" or "Firestarter" through the one word). Word-start matches
//   are placed first; an inside-word match only takes a word no other query word took. Words found on ONE line of
//   the other text (a stat line; texts are lines, and " · " / a line break split them) rank above words spread over
//   several lines ("fire res": "+10% to Fire Resistance" above "Fires arcing ..." + "... Chaos Resistance").
// - A short list of unambiguous abbreviations (ABBREVIATIONS below; shown in the boxes' tooltip) also expands to the
//   full word(s): "crit" -> critical, "res" -> resistance, "ms" -> movement speed... A word on the list still matches
//   as typed too ("res" also finds "Reservation", ranked after Resistance), except the 2-letter ones ("es", "ms",
//   "as"...) when typed alone: alone they mean only their expansion, so "as" alone doesn't light up every "... as
//   Extra Damage" line; inside a longer query they also match a whole word as typed ("damage as extra").
// - Rank (Match.score; higher is better): the exact phrase in the name > every word as a word-start in the name >
//   in the other text (stats, notes) > inside-word matches; in order beats any order; an abbreviation's own expansion
//   beats a word that merely starts the same; then shorter names.
// - A query with no letters at all ("+5", "30%") is found as typed, but (UI10; the manager's ruling 11 Dec 09:15: "a
//   NUMBER in a query matches a WHOLE number") never inside a longer number: '+5' finds '+5%', not '+50' or '+5.5';
//   '30%' not '130%'.
// - (UI10; UIBREAK3 F34) In a query WITH letters, numbers count as words too (they were dropped: 'row 069' showed
//   every row): a run of letters and digits is one word ('uibreak3', '069'); a word of digits alone matches only the
//   same whole number ('5' finds '5', not '50'; the ruling above).

const Match = (() => {
  // Each entry: what's typed -> the word(s) it stands for (every word of a phrase must start consecutive words)
  const ABBREVIATIONS = {
    crit: ["critical"], dmg: ["damage"], res: ["resistance"], resist: ["resistance"], ele: ["elemental"],
    phys: ["physical"], ms: ["movement speed"], as: ["attack speed"], cs: ["cast speed"], es: ["energy shield"],
    aoe: ["area of effect", "area"], regen: ["regeneration", "regenerate"], dot: ["damage over time"],
    cdr: ["cooldown recovery"], hp: ["life"], mp: ["mana"], str: ["strength"], dex: ["dexterity"],
    int: ["intelligence"], inc: ["increased"], red: ["reduced"], ls: ["life leech"], ar: ["armour"],
    armor: ["armour"], ev: ["evasion"], ci: ["chaos inoculation"], eb: ["eldritch battery"],
    mom: ["mind over matter"], lvl: ["level"], attr: ["attribute"], pen: ["penetration", "penetrate"],
    spd: ["speed"], mult: ["multiplier"], dur: ["duration"], proj: ["projectile"],
  };
  const INSIDE_MIN = 3; // a query word shorter than this only matches word-starts

  function normalise(text) {
    return String(text ?? "")
      .replace(/\[([^\]|]*)\|([^\]]*)\]/g, "$2") // [Key|Shown text] -> Shown text
      .replace(/\[([^\]]*)\]/g, "$1") // [Word] -> Word
      .normalize("NFD").replace(/[̀-ͯ]/g, "")
      .toLowerCase()
      .replace(/['’]/g, "");
  }
  // (UI10; the 09:15 ruling) a decimal number is one word ('5.5' is not '5')
  const tokens = (text) => normalise(text).match(/\d+(?:\.\d+)+|[a-z0-9]+/g) || [];

  const cache = new Map(); // text -> its words (the tree and pickers ask for the same texts on every keystroke)
  function words(text) {
    let got = cache.get(text);
    if (!got) {
      if (cache.size > 60000) cache.clear();
      got = tokens(text);
      cache.set(text, got);
    }
    return got;
  }

  // (UI10; F33) the other texts' words with the line each came from (cached by the joined text)
  const lineCache = new Map();
  function lineWords(texts) {
    const key = texts.join("\u0001");
    let got = lineCache.get(key);
    if (!got) {
      if (lineCache.size > 60000) lineCache.clear();
      got = { list: [], line: [], lines: [] };
      texts.flatMap((t) => t.split(/ · |\n/)).forEach((text, i) => {
        got.lines.push(words(text));
        for (const w of words(text)) { got.list.push(w); got.line.push(i); }
      });
      lineCache.set(key, got);
    }
    return got;
  }

  /** (UI10; the 09:15 ruling) Where `plain` (a query with no letters) sits in `text` with no digit glued to either end
   * of a number it starts or ends with ('+5' not in '+50' / '+5.5'; '30%' not in '130%'); -1 if nowhere. */
  function plainAt(plain, text) {
    const low = String(text ?? "").toLowerCase();
    const digit = (c) => c !== undefined && /[0-9]/.test(c);
    const decimal = (a, b) => a === "." && digit(b); // '5' then '.5'
    for (let at = low.indexOf(plain); at >= 0; at = low.indexOf(plain, at + 1)) {
      const end = at + plain.length;
      const startsDigit = digit(plain[0]);
      const endsDigit = digit(plain[plain.length - 1]);
      if (startsDigit && (digit(low[at - 1]) || (low[at - 1] === "." && digit(low[at - 2])))) continue;
      if (endsDigit && (digit(low[end]) || decimal(low[end], low[end + 1]))) continue;
      return at;
    }
    return -1;
  }

  /** The query, ready to match: {raw, words: [{word, alts: [[w, ...], ...], literal, exactOnly}], plain} or null. */
  function compile(query) {
    const raw = String(query ?? "").trim();
    if (!raw) return null;
    const list = tokens(raw);
    if (!/[a-z]/.test(normalise(raw))) return { raw, words: [], plain: raw.toLowerCase() }; // (no letters: plain, whole numbers)
    const alone = list.length === 1;
    return {
      raw,
      plain: null,
      words: list.map((word) => {
        const exp = ABBREVIATIONS[word] || [];
        const short = exp.length && word.length <= 2;
        return {
          word,
          alts: exp.map((phrase) => phrase.split(" ")),
          literal: !(short && alone), // a 2-letter abbreviation typed alone means only its expansion
          exactOnly: short || /^\d+$/.test(word), // ... and inside a longer query it matches a whole word as typed, not a
          // word-start; (UI10; the 09:15 ruling) a number only the same whole number
        };
      }),
    };
  }

  // How one query word matches a word list: {kind: 3 expansion word-start, 2 word-start, 1 inside a word, 0 none, at}
  // (UI10; F33) `used`: places another query word already took (skipped); inside: false looks for word-starts only
  function wordMatch(q, list, used = null, inside = true) {
    const free = (i, n = 1) => !used || Array.from({ length: n }, (_, k) => i + k).every((j) => !used.has(j));
    let best = { kind: 0, at: -1, len: 0 };
    for (const alt of q.alts) {
      for (let i = 0; i + alt.length <= list.length; i++) {
        if (free(i, alt.length) && alt.every((w, k) => list[i + k].startsWith(w))) return { kind: 3, at: i, len: alt.length };
      }
    }
    if (!q.literal) return best;
    for (let i = 0; i < list.length; i++) {
      if (!free(i)) continue;
      if (q.exactOnly ? list[i] === q.word : list[i].startsWith(q.word)) return { kind: 2, at: i, len: 1 };
      if (inside && !best.kind && !q.exactOnly && q.word.length >= INSIDE_MIN && list[i].includes(q.word)) best = { kind: 1, at: i, len: 1 };
    }
    return best;
  }

  /** (UI10; F33) Every query word placed on its own word(s): [{side, hit}] per query word (side 0 the first list, 1 the
   * second), or null when one can't be placed. Word-starts first (the first list before the second), then inside-word
   * matches on the words left. */
  function place(words, ...lists) {
    const used = lists.map(() => new Set());
    const got = words.map(() => null);
    const take = (i, side, hit) => {
      got[i] = { side, hit };
      for (let k = 0; k < hit.len; k++) used[side].add(hit.at + k);
    };
    for (const inside of [false, true]) {
      words.forEach((w, i) => {
        if (got[i]) return;
        for (let side = 0; side < lists.length; side++) {
          const hit = wordMatch(w, lists[side], used[side], inside);
          if (hit.kind) { take(i, side, hit); return; }
        }
      });
    }
    return got.every(Boolean) ? got : null;
  }

  /**
   * How well `query` (a string or Match.compile's result) matches a candidate: its `name` and any `other` texts
   * (stats, notes, groups). 0 = no match; higher is better.
   */
  function score(query, name, ...other) {
    const q = typeof query === "string" ? compile(query) : query;
    if (!q) return 1;
    const otherTexts = other.flat().filter((t) => t != null && t !== "").map(String);
    const otherText = otherTexts.join(" \u0001 ");
    if (q.plain != null) {
      return plainAt(q.plain, name) >= 0 ? 2 : plainAt(q.plain, otherText) >= 0 ? 1 : 0;
    }
    const nameWords = words(String(name ?? ""));
    const { list: otherWords, lines: otherLines } = otherTexts.length ? lineWords(otherTexts) : { list: [], lines: [] };
    let allInName = true;
    let allStarts = true;
    let expansions = 0;
    let whole = 0; // (UI10; F33) query words equal to the whole word they took ('fire' = Fire, not Firestarter)
    const nameAt = [];
    const otherAt = [];
    const placed = place(q.words, nameWords, otherWords); // (UI10; F33) each query word on its own text word
    if (!placed) return 0;
    for (const [i, { side, hit }] of placed.entries()) {
      if (side === 0) nameAt.push(hit.at); else { otherAt.push(hit.at); allInName = false; }
      if (hit.kind < 2) allStarts = false;
      if (hit.kind === 3) expansions++;
      if (hit.kind === 2 && (side === 0 ? nameWords : otherWords)[hit.at] === q.words[i].word) whole++;
    }
    const ordered = (list) => list.every((at, i) => i === 0 || at > list[i - 1]);
    let s;
    const phrase = q.words.map((w) => w.word).join(" ");
    if ((" " + nameWords.join(" ")).includes(" " + phrase)) s = 10000;
    else if (allInName && allStarts) s = 8000;
    else if (allStarts) s = 6000 + 200 * nameAt.length;
    else s = 2000 + 200 * nameAt.length;
    if (s < 10000 && ordered(nameAt) && ordered(otherAt)) s += 500;
    // (UI10; F33) every query word fits on one line of the other text (a stat line), wherever it was placed
    // (less than a name word)
    if (s < 10000 && q.words.length > 1 && otherLines.some((line) => line.length >= q.words.length && place(q.words, line))) s += 150;
    s += 40 * whole;
    s += 50 * expansions;
    if (nameWords.length && q.words.length && wordMatch(q.words[0], nameWords.slice(0, 1)).kind >= 2) s += 30;
    s += Math.max(0, 25 - nameWords.length);
    return s;
  }

  /** `items` that match, best first (ties keep their order); fields(item) -> [name, ...other texts]. */
  function rank(query, items, fields) {
    const q = typeof query === "string" ? compile(query) : query;
    if (!q) return items.slice();
    const scored = [];
    items.forEach((item, i) => {
      const s = score(q, ...fields(item));
      if (s > 0) scored.push([s, i, item]);
    });
    return scored.sort((a, b) => b[0] - a[0] || a[1] - b[1]).map((x) => x[2]);
  }

  /** [start, end) spans of `text` that the query's words matched (for highlighting a shown text). */
  function spans(query, text) {
    const q = typeof query === "string" ? compile(query) : query;
    const shown = String(text ?? "");
    if (!q || !shown) return [];
    if (q.plain != null) {
      const at = plainAt(q.plain, shown);
      return at < 0 ? [] : [[at, at + q.plain.length]];
    }
    // the shown text's words with their places (no markup here: shown text is already plain)
    const found = [];
    const re = /\d+(?:\.\d+)+|[A-Za-z0-9À-ɏ'’]+/g; // (UI10; F34: digits too, decimals whole, as tokens() reads them)
    let m;
    while ((m = re.exec(shown))) found.push({ word: normalise(m[0]), start: m.index, end: m.index + m[0].length });
    const list = found.map((f) => f.word);
    const out = [];
    // (UI10; F33) the same placing as score(): each query word on its own word (one that can't be placed marks nothing)
    const placed = q.words.map((w) => [w]);
    const used = new Set();
    for (const inside of [false, true]) {
      for (const entry of placed) {
        if (entry[1]?.kind) continue;
        const hit = wordMatch(entry[0], list, used, inside);
        if (hit.kind) { entry[1] = hit; for (let k = 0; k < hit.len; k++) used.add(hit.at + k); }
      }
    }
    for (const [w, hit] of placed) {
      if (!hit?.kind) continue;
      if (hit.kind === 3) {
        const alt = w.alts.find((a) => a.every((x, k) => (list[hit.at + k] || "").startsWith(x)));
        for (let k = 0; k < hit.len; k++) out.push([found[hit.at + k].start, found[hit.at + k].start + alt[k].length]);
      } else if (hit.kind === 2) out.push([found[hit.at].start, found[hit.at].start + w.word.length]);
      else {
        const inside = found[hit.at].word.indexOf(w.word);
        out.push([found[hit.at].start + inside, found[hit.at].start + inside + w.word.length]);
      }
    }
    out.sort((a, b) => a[0] - b[0]);
    const merged = [];
    for (const span of out) {
      const last = merged[merged.length - 1];
      if (last && span[0] <= last[1]) last[1] = Math.max(last[1], span[1]); else merged.push(span.slice());
    }
    return merged;
  }

  /** Wrap the matched parts of every text inside `element` in <mark class="match-hit"> (the element is changed). */
  function mark(query, element) {
    const q = typeof query === "string" ? compile(query) : query;
    if (!q || !element || typeof document === "undefined" || !document.createDocumentFragment) return element;
    const texts = [];
    (function walk(node) {
      for (const child of node.childNodes || []) {
        if (child.nodeType === 3) texts.push(child);
        else if (child.nodeType === 1 && child.tagName !== "IMG" && child.tagName !== "MARK") walk(child);
      }
    })(element);
    for (const node of texts) {
      if (!node.replaceWith || typeof node.nodeValue !== "string") continue;
      const list = spans(q, node.nodeValue);
      if (!list.length) continue;
      const frag = document.createDocumentFragment();
      let at = 0;
      for (const [start, end] of list) {
        if (start > at) frag.append(node.nodeValue.slice(at, start));
        const hit = document.createElement("mark");
        hit.className = "match-hit";
        hit.textContent = node.nodeValue.slice(start, end);
        frag.append(hit);
        at = end;
      }
      if (at < node.nodeValue.length) frag.append(node.nodeValue.slice(at));
      node.replaceWith(frag);
    }
    return element;
  }

  /** Undo mark(): the element's <mark class="match-hit"> back to plain text. */
  function unmark(element) {
    if (!element?.querySelectorAll) return element;
    for (const hit of element.querySelectorAll("mark.match-hit")) hit.replaceWith(hit.textContent);
    element.normalize?.();
    return element;
  }

  /** Show only the rows (elements) whose text matches, their matched parts marked; returns how many are shown. */
  function filterRows(query, rows) {
    const q = typeof query === "string" ? compile(query) : query;
    let shown = 0;
    for (const row of rows) {
      unmark(row);
      const ok = !q || score(q, row.textContent) > 0;
      row.hidden = !ok;
      if (ok) { shown += 1; if (q) mark(q, row); }
    }
    return shown;
  }

  /** Mark a box as searched through this matcher (the guard test checks every search box carries it). */
  function adopt(input) {
    if (input?.dataset) input.dataset.match = "1";
    if (input && !input.title) input.title = HELP;
    return input;
  }

  const HELP = "Type any words, in any order: each one finds words that start with it (\"crit chance\" finds Critical "
    + "Hit Chance). Short forms: " + Object.entries(ABBREVIATIONS).map(([k, v]) => `${k} = ${v.join(" / ")}`).join(", ") + ".";

  return { ABBREVIATIONS, HELP, normalise, compile, score, rank, spans, mark, unmark, filterRows, adopt };
})();

if (typeof globalThis !== "undefined") globalThis.Match = Match;
if (typeof module !== "undefined" && module.exports) module.exports = Match;
