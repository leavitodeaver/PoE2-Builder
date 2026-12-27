"""A listing of the trade site -> what the tool keeps of it (PRICE1). Never the seller: no account, stash or whisper.

Checked on 3,938 recorded listings (27 Dec 2026, scratch/prices/work/domains.py, magnitudes.py, magnitudes2.py):
- a search for "explicit.stat_X" also finds an item that has X as its desecrated, crafted or fractured line alone (571, 144
  and 44 times), so those four count as one stat here;
- the values shown are the final ones: catalyst quality (109 lines above their roll range) and "N% increased Explicit
  Resistance Modifier magnitudes" (72 resistance lines above it) are in them already. In a text with an "Implicits:"
  line (the search's own form) our item ledger raises such lines itself (ledger/items.py magnitude_lines), so the text
  handed on leaves both the catalyst and that line out.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field, replace
from datetime import datetime

MARKUP = re.compile(r"\[(?:[^\]|]*\|)?([^\]]*)\]")  # "[Resistances|Fire Resistance]" -> "Fire Resistance"
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
AS_EXPLICIT = ("explicit", "crafted", "fractured", "desecrated")
SUFFIXED = ("crafted", "fractured", "desecrated")  # as the game's copy text marks them
PARTS = (("enchantMods", "enchant"), ("runeMods", "rune"), ("implicitMods", "implicit"), ("explicitMods", ""))
IN_THE_VALUES = re.compile(r"^\d+(?:\.\d+)?% (?:increased|reduced) [A-Za-z ]*Modifier magnitudes$", re.I)
# the item's own marks -> the word kept; "duplicated" is the site's word for a mirrored item
MARKS = {"corrupted": "corrupted", "doubleCorrupted": "corrupted", "duplicated": "mirrored", "mirrored": "mirrored",
         "sanctified": "sanctified", "fractured": "fractured", "desecrated": "desecrated", "forgemarked": "forgemarked",
         "mutated": "mutated"}
FIGURES = ("dps", "pdps", "edps", "ar", "ev", "es", "ward", "block", "spirit", "crit", "aps")


@dataclass(frozen=True)
class Listing:
    """One item on the trade site as it was read."""
    id: str
    league: str
    kind: str | None  # the site's category ("accessory.ring"), None when the base isn't known
    base: str
    name: str
    rarity: str
    level: int
    amount: float | None
    currency: str | None
    divine: float | None  # the price in divines, at the rates of the moment it was read
    seen: float  # when the price was read
    listed: float | None  # when the seller put it up (the site's "indexed")
    query: str  # the search it came from: its page on the site, and what a second look needs
    text: str  # the game's own copy text, for our item reader
    stats: dict[str, float] = field(default_factory=dict)  # {the site's stat id: value}
    lines: tuple[dict, ...] = ()  # {text, stat, value, how, mods: [[name, tier, level, low, high], ...]}
    figures: dict[str, float] = field(default_factory=dict)  # dps, armour, ... as the site works them out
    marks: tuple[str, ...] = ()
    gone: float | None = None  # when it was found sold or taken down

    def usable(self, level: int | None = None) -> str | None:
        """None, or why a new character of the league can't take it as it is (the brief: level, league, not corrupted)."""
        if self.gone:
            return "sold or taken down"
        for mark in ("corrupted", "mirrored", "unidentified"):
            if mark in self.marks:
                return mark
        if self.divine is None:
            return "no price we can read"
        if level is not None and self.level > level:
            return f"needs level {self.level}"
        return None

    def priced(self, rates: dict[str, float]) -> float | None:
        """The asked price in divines at today's rates."""
        rate = rates.get(self.currency or "")
        return self.amount * rate if rate is not None and self.amount else self.divine


def plain(text: str) -> str:
    return MARKUP.sub(r"\1", text)


def number(text: str, wording: str | None = None) -> float | None:
    """The number the site filters on: the first, or the middle of "# to #"; below zero where the site's wording of the stat
    says "increased" and the item says "reduced"."""
    found = [float(n) for n in NUMBER.findall(text)]
    if not found:
        return None
    pair = wording.count("#") >= 2 if wording is not None else re.search(r"\d to \d", text) is not None
    value = (found[0] + found[1]) / 2 if pair and len(found) > 1 else found[0]
    said = f" {text.lower()} "
    turned = any(less in said and (wording is None or more in f" {wording.lower()} ")
                 for less, more in ((" reduced ", " increased "), (" less ", " more ")))
    return -value if turned and value > 0 else value


def lines_of(item: dict, wordings: dict[str, dict] | None = None) -> list[dict]:
    """Every line with the site's stat id, its value and its tiers. `wordings`: TradeClient.stats()."""
    found = []
    for part, _ in PARTS:
        for mod in item.get(part) or []:
            if not isinstance(mod, dict):
                continue
            how, _, code = str(mod.get("hash") or "").removeprefix("stat.").partition(".")
            text = plain(mod.get("description") or "")
            stat = f"{'explicit' if how in AS_EXPLICIT else how}.{code}" if code else None
            wording = ((wordings or {}).get(stat) or {}).get("text") if stat else None
            found.append({"text": text, "stat": stat, "value": number(text, wording), "how": mod.get("domain") or how,
                          "mods": [[m.get("name"), m.get("tier"), m.get("level")] + _range(m) for m in mod.get("mods") or []]})
    for skill in item.get("grantedSkills") or []:
        said = plain(f"{skill.get('name')}: {((skill.get('values') or [['']])[0] or [''])[0]}")
        level = NUMBER.search(said)
        found.append({"text": said, "stat": str(skill.get("hash") or "").removeprefix("stat.") or None,
                      "value": float(level.group()) if level else 1.0, "how": "skill", "mods": []})
    return found


def _range(mod: dict) -> list:
    ends = mod.get("magnitudes") or []
    return [[m.get("min") for m in ends], [m.get("max") for m in ends]]


def stats_of(lines: list[dict]) -> dict[str, float]:
    """{stat id: value}, a stat an item has twice summed as the site does."""
    total: dict[str, float] = {}
    for line in lines:
        if line["stat"] and line["value"] is not None:
            total[line["stat"]] = round(total.get(line["stat"], 0.0) + line["value"], 3)
    return total


def _first(rows, name: str):
    for row in rows or []:
        if plain(row.get("name") or "") == name and row.get("values"):
            return row["values"][0][0]
    return None


def game_text(item: dict) -> str:
    """The item as the game copies it, which our item reader takes (request/owned.py read_item)."""
    out = [f"Rarity: {item['rarity'].upper()}"]
    if item.get("name"):
        out.append(plain(item["name"]))
    out.append(plain(item["typeLine"] if item["rarity"] == "Magic" else item["baseType"]))
    out.append("--------")
    if quality := _first(item.get("properties"), "Quality"):  # (not a catalyst's "Quality (Attack Modifiers)": above)
        out.append(f"Quality: {quality} (augmented)")
    if level := _first(item.get("requirements"), "Level"):
        out.append(f"Requires: Level {level}")
    if item.get("sockets"):
        out.append("Sockets: " + " ".join("S" for _ in item["sockets"]))
    out += [f"Item Level: {item.get('ilvl', 0)}", "--------"]
    for part, kind in PARTS:
        lines = []
        for mod in item.get(part) or []:
            if not isinstance(mod, dict):
                continue
            how = kind or (mod.get("domain") if mod.get("domain") in SUFFIXED else "")
            lines += [line + (f" ({how})" if how else "") for line in plain(mod.get("description") or "").split("\n")
                      if not IN_THE_VALUES.match(line)]
        if part == "implicitMods":
            lines += [plain(f"{s.get('name')}: {s['values'][0][0]}") for s in item.get("grantedSkills") or [] if s.get("values")]
        if lines:
            out += lines + ["--------"]
    for mark, word in (("corrupted", "Corrupted"), ("duplicated", "Mirrored"), ("mirrored", "Mirrored"), ("sanctified", "Sanctified")):
        if item.get(mark) and word not in out:
            out.append(word)
    return "\n".join(out).removesuffix("\n--------")


def moment(said: str | None) -> float | None:
    """The site's "2026-12-25T08:57:36Z" as seconds."""
    try:
        return datetime.fromisoformat(said.replace("Z", "+00:00")).timestamp() if said else None
    except ValueError:
        return None


def listing(row: dict, query: str, rates: dict[str, float], kind: str | None = None, wordings: dict[str, dict] | None = None,
            now: float | None = None) -> Listing:
    """One row of a fetch as we keep it."""
    item, offer = row["item"], row.get("listing") or {}
    price, now = offer.get("price") or {}, time.time() if now is None else now
    amount, currency = price.get("amount"), price.get("currency")
    lines = lines_of(item, wordings)
    marks = {word for mark, word in MARKS.items() if item.get(mark)}
    if item.get("identified") is False:
        marks.add("unidentified")
    if item.get("veiledMods"):
        marks.add("unrevealed")  # a desecrated line not revealed yet: what it will be isn't known
    extended, level = item.get("extended") or {}, _first(item.get("requirements"), "Level")
    return Listing(
        id=row["id"], league=item.get("league") or "", kind=kind, base=plain(item.get("baseType") or ""),
        name=plain(item.get("name") or ""), rarity=item.get("rarity") or "", level=int(NUMBER.search(str(level)).group()) if level else 0,
        amount=float(amount) if amount else None, currency=currency,
        divine=float(amount) * rates[currency] if amount and currency in rates else None,
        seen=now, listed=moment(offer.get("indexed")), query=query, text=game_text(item), stats=stats_of(lines), lines=tuple(lines),
        figures={k: float(extended[k]) for k in FIGURES if isinstance(extended.get(k), (int, float))},
        marks=tuple(sorted(marks)), gone=now if row.get("gone") else None)


def sold(item: Listing, now: float) -> Listing:
    return replace(item, gone=now)
