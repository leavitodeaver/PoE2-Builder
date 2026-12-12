// UI4 item card render check (tests/test_itemcard.py runs it): itemcard.js loaded as the page loads it, then
// ItemCard.render on each card of a fixture (cards from builder/request/itemtext.py). A minimal fake DOM, no browser.
// Prints one JSON line per card: what the drawn card holds.
// Usage: node itemcard_render_check.mjs <static dir> <fixture.json>
import * as fs from 'node:fs';
import * as path from 'node:path';
import vm from 'node:vm';

class El {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.childNodes = []; this.attrs = {}; this.className = ''; this.title = '';
    this.style = { props: {}, setProperty(k, v) { this.props[k] = v; } };
    const self = this;
    this.classList = { add: (...c) => { self.className = [...new Set([...self.className.split(' ').filter(Boolean), ...c])].join(' '); },
      contains: (c) => self.className.split(' ').includes(c) }; }
  append(...kids) { for (const k of kids) this.childNodes.push(typeof k === 'string' ? { text: k } : k); }
  prepend(...kids) { this.childNodes.unshift(...kids); }
  replaceChildren(...kids) { this.childNodes = []; this.append(...kids); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  get textContent() { return this.childNodes.map((c) => (c instanceof El ? c.textContent : c.text)).join(''); }
  set textContent(v) { this.childNodes = [{ text: String(v) }]; }
  all(cls) { const out = []; const walk = (n) => { for (const c of n.childNodes) if (c instanceof El) { if (c.classList.contains(cls)) out.push(c); walk(c); } }; walk(this); return out; }
}
const icons = [];
const sandbox = {
  document: { createElement: (t) => new El(t) },
  console,
  Promise,
};
sandbox.globalThis = sandbox;
const [staticDir, fixturePath] = process.argv.slice(2);
const fixture = JSON.parse(fs.readFileSync(fixturePath, 'utf-8'));
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(staticDir, 'itemcard.js'), 'utf-8'), sandbox);
for (const [label, withArt, card] of fixture) {
  sandbox.Art = {
    index: () => (withArt ? { available: true, ui: Object.fromEntries(['White', 'Magic', 'Rare', 'Unique'].flatMap((k) =>
      ['Left', 'Middle', 'Right'].map((s) => [`ItemsHeader${k}${s}`, `${k}${s}.webp`]).concat([[`ItemsSeparator${k}`, `sep${k}.webp`]]))) } : { available: false }),
    fileOf: (kind, name) => (withArt && kind === 'unique' && name ? `${name}.webp` : null),
    icon: (kind, name, size, cls) => { icons.push([kind, name]); const e = new El('span'); e.className = `art-icon art-${kind} ${cls}`; e.textContent = name || '?'; return e; },
  };
  const box = sandbox.ItemCard.render(card, { compact: label.endsWith('compact') });
  const text = (n) => n.textContent;
  console.log(JSON.stringify({
    label, className: box.className, aria: box.getAttribute('aria-label'),
    names: box.all('ic-name').map(text),
    head: box.all('ic-head')[0].className,
    props: box.all('ic-prop').map(text),
    blocks: box.all('ic-block').map((b) => b.className),
    seps: box.all('ic-sep').length,
    mods: box.all('ic-mod').map((m) => [m.className, text(m)]),
    flags: box.all('ic-flag').map(text),
    note: box.all('ic-note').map(text),
    icon: icons.at(-1),
  }));
}
