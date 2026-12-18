"""Read any pasted item text (UI4, THE USER 10 Dec: "I copied an item directly from PoB into it, hit 'Read', and it says
it can't use it because there's no rarity line ... it should be able to figure that out on its own"), into the parts an
in-game item card shows.

Formats read (samples in tests/test_itemtext.py):
- the game's copy (Ctrl+C) and advanced copy (Ctrl+Alt+C: "{ Prefix Modifier ... }" headers, rolls as "31(25-34)"),
  which the trade site's copy button also gives: "Item Class:", "Rarity:", name, base, "--------" sections, "Requires:
  Level 59, 33 Str", "(implicit)" / "(rune)" / "(enchant)" / "(crafted)" / "(fractured)" / "(desecrated)" suffixes;
- Path of Building's item export (its item list's copy, a build's items): "Rarity: RARE", name, base, "Item Level:",
  "LevelReq:", "Implicits: N", "{enchant}{rune}" / "{crafted}" / "{range:0.5}" tags;
- Path of Building's unique list copy (Ctrl+C in its Uniques database), which has NO Rarity line: name, base,
  "Variant: ...", "Implicits: N", "{variant:2,3}" lines, "Requires Level 55".
A paste without a Rarity line gets its rarity worked out (infer_rarity): a unique by its name in PoB's unique list;
a rare by its name line followed by a base line; a normal item by a name line that is a base; a magic item by a name
line holding a base ("Prefix Base of Suffix").

Pure: no PoB, no I/O; the base and unique lists come from builder.data.GameData (PoB's item data).
"""
from __future__ import annotations

import pathlib
import re
from dataclasses import dataclass, field

SEPARATOR = "--------"
RARITIES = ("NORMAL", "MAGIC", "RARE", "UNIQUE", "RELIC")
# Path of Building's item spec names (parseItemSpec in vendor/PathOfBuilding-PoE2/src/Classes/Item.lua: every
# `specName == "..."`; checked 10 Dec on the vendored copy) plus the game's own header / property names. A line
# "Name: value" whose name is not here is a modifier ("Grants Skill: ...", "Bonded: ...").
SPEC_NAMES = {
    "Allow Duplicate Variants", "Armour", "Attacks per Second", "Base Variant", "Block chance", "Catalyst",
    "CatalystQuality", "Chance to Block", "Chaos Damage", "Charm Slots", "Cluster Jewel Node Count", "Cluster Jewel Skill",
    "Cold Damage", "Crafted", "Critical Hit Chance", "Critical Hit Range", "Elemental Damage", "Energy Shield",
    "Evasion Rating", "Evasion", "Fire Damage", "Has Alt Variant Five", "Has Alt Variant Four", "Has Alt Variant Three",
    "Has Alt Variant Two", "Has Alt Variant", "Has Variants", "Implicit", "Implicits", "Item Level", "League", "Level",
    "LevelReq", "Lightning Damage", "Limited to", "Note", "Physical Damage", "Prefix", "Quality", "Radius", "Reload Time",
    "Requires Class", "Requires Level", "Requires", "Rune", "Runic Ward", "Selected Alt Variant Five",
    "Selected Alt Variant Four", "Selected Alt Variant Three", "Selected Alt Variant Two", "Selected Alt Variant",
    "Selected Base Variant", "Selected Variant Group", "Selected Variant", "Selected Variants", "Selected Version",
    "Sockets", "Source", "Spirit", "Suffix", "Talisman Tier", "Unique ID", "Unreleased", "Upgrade", "Variant", "Version",
    "Ward", "Weapon Range",
    # the game's copy
    "Item Class", "Rarity", "Stack Size", "Block Chance", "Requirements", "Str", "Dex", "Int", "Limited To",
    "Recovers Life", "Recovers Mana", "Consumes", "Currently has", "Lasts", "Charges",
}
# What the card shows as the item's properties (the game's grey lines under the header), in the game's order
PROPERTY_ORDER = ["Quality", "Charm Slots", "Spirit", "Block chance", "Block Chance", "Chance to Block", "Armour",
                  "Evasion Rating", "Evasion", "Energy Shield", "Runic Ward", "Ward", "Physical Damage", "Elemental Damage",
                  "Fire Damage", "Cold Damage", "Lightning Damage", "Chaos Damage", "Critical Hit Chance",
                  "Attacks per Second", "Reload Time", "Weapon Range", "Radius", "Limited to", "Limited To",
                  "Recovers Life", "Recovers Mana", "Consumes", "Currently has", "Lasts", "Effect", "Stack Size"]
FLAGS = {"Corrupted": "corrupted", "Twice Corrupted": "corrupted", "Unidentified": "unidentified",
         "Mirrored": "mirrored", "Sanctified": "sanctified", "Split": "split", "Fractured Item": "fractured_item",
         "Desecrated Prefix": "desecrated_prefix", "Desecrated Suffix": "desecrated_suffix"}
# The game's line suffixes that say what a modifier is ("(augmented)" / "(unmet)" only mark values)
LINE_KINDS = ("implicit", "enchant", "rune", "crafted", "fractured", "desecrated", "mutated")
_SUFFIX = re.compile(r"\s+\((implicit|enchant|rune|crafted|fractured|desecrated|mutated)\)\s*$", re.I)
_TAG = re.compile(r"\{([a-zA-Z]+)(?::([^}]*))?\}")
_ROLL = re.compile(r"(-?\d+(?:\.\d+)?)\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)")
_AFFIX = re.compile(r"^\{\s*(.*?)\s*\}$")
USAGE_STARTS = ("Right click", "Right-click", "Place into", "Place an item", "Can only be", "Used to", "Use this",
                "Travel to", "Can be used", "Shift click", "Socket this", "Drag this", "Hold Alt",
                "Used automatically")  # (SLOTS2: a charm's "Used automatically when condition is met. ...")
# (SLOTS2) A flask's or charm's property block in the game's copy (its grey lines, no "Name: value" form): each line ->
# (property name, value). The block's other lines are a charm's buff ("Grants Immunity to Freeze", "+18% to Chaos
# Resistance"): property "Effect". PoB works all of them out from the base and the mods, so none goes into the text PoB
# is given (a buff line there would read as a permanent mod: ItemText.omit)
FLASK_PROPERTIES = (
    (re.compile(r"^Recovers (.+?) (Life|Mana) over (.+)$"), lambda m: (f"Recovers {m[2]}", f"{m[1]} over {m[3]}")),
    (re.compile(r"^Recovers (.+?) (Life|Mana)$"), lambda m: (f"Recovers {m[2]}", m[1])),
    (re.compile(r"^Consumes (.+) Charges? on use$"), lambda m: ("Consumes", f"{m[1]} Charges on use")),
    (re.compile(r"^Currently has (.+) Charges?$"), lambda m: ("Currently has", f"{m[1]} Charges")),
    (re.compile(r"^Lasts (.+)$"), lambda m: ("Lasts", m[1])),
)


def _spec(line: str) -> tuple[str, str] | None:
    """(name, value) when the line is a spec line (PoB's parseItemSpec, the game's headers), else None."""
    match = re.match(r"^([A-Za-z ()]+:?): (.+)$", line)
    if match:
        name = match.group(1).rstrip(":") if match.group(1) != "Class:" else "Requires Class"
        if name in SPEC_NAMES:
            return name, match.group(2).strip()
    match = re.match(r"^(Requires [A-Za-z]+) (.+)$", line)
    if match and match.group(1) in SPEC_NAMES:
        return match.group(1), match.group(2).strip()
    return None


def _lines(text: str) -> list[str]:
    return [line.strip() for line in (text or "").replace("\r", "").split("\n") if line.strip()]


@dataclass
class ModLine:
    text: str  # as the game shows it: tags, suffixes and roll ranges taken out
    kind: str = "explicit"  # implicit / enchant / rune / granted / explicit / flavour / usage
    tag: str | None = None  # crafted / fractured / desecrated / mutated
    ranges: list[str] = field(default_factory=list)  # an advanced copy's roll ranges, "25-34"
    affix: str | None = None  # the advanced copy's header: 'Prefix Modifier "Azure" (Tier: 7)'

    def as_dict(self) -> dict:
        out = {"text": self.text, "kind": self.kind}
        if self.tag:
            out["tag"] = self.tag
        if self.ranges:
            out["ranges"] = self.ranges
        if self.affix:
            out["affix"] = self.affix
        return out


@dataclass
class ItemText:
    raw: str
    format: str = ""  # game / game-advanced / pob / pob-unique-list / plain
    rarity: str = ""  # NORMAL / MAGIC / RARE / UNIQUE / RELIC
    rarity_given: bool = False  # the paste had a Rarity line
    rarity_reason: str = ""  # how the rarity was worked out, when not given
    name: str = ""
    base: str = ""  # the base's name in PoB's data (empty when none matched)
    base_line: str = ""  # the base line as pasted ("Runemastered Wrapped Greathelm")
    item_class: str = ""
    header: list[str] = field(default_factory=list)  # the name lines as pasted
    item_level: int | None = None
    quality: int | None = None
    properties: list[dict] = field(default_factory=list)  # [{"name", "value", "augmented"}]
    requires: dict = field(default_factory=dict)  # {"level", "str", "dex", "int"}
    sockets: int = 0
    runes: list[str] = field(default_factory=list)
    mods: list[ModLine] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)  # corrupted / unidentified / mirrored / sanctified / ...
    note: str = ""
    variant: str = ""  # the unique list's variant shown ("Current")
    # (UI7; AUDIT74 A67-99) no Rarity line and the shape doesn't settle rare vs unique: the rarities the page offers
    # in one click (the read one first); empty when the rarity is given or settled
    rarity_choices: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # what was worked out, in plain words
    # (ITEMS24) a unique's anvil weapon row the search chose ("LedgerWeaponBase:<Field> <value>" lines,
    # base_variants.weapon_row_copies): its base damage / crit / attack rate, shown in place of the base name's
    weapon_row: dict = field(default_factory=dict)
    error: str | None = None
    omit: list[str] = field(default_factory=list)  # (SLOTS2) a flask's / charm's property lines: not in pob_text

    def card(self) -> dict:
        """What the page's item card draws (builder/web/static/itemcard.js)."""
        return {
            "format": self.format, "rarity": self.rarity, "rarity_given": self.rarity_given,
            "rarity_reason": self.rarity_reason, "name": self.name, "base": self.base, "base_line": self.base_line,
            "item_class": self.item_class, "item_level": self.item_level, "quality": self.quality,
            "properties": self.properties, "requires": self.requires, "sockets": self.sockets, "runes": self.runes,
            "mods": [m.as_dict() for m in self.mods], "flags": self.flags, "note": self.note, "variant": self.variant,
            "notes": self.notes, "rarity_choices": self.rarity_choices,
        }

    def pob_text(self) -> str:
        """The text handed to Path of Building: the paste as it is, with a Rarity line put in when it had none
        (PoB reads a paste without one as a unique in its own unique-list format, so a pasted rare, magic or normal
        item needs it). PoB's unique-list copy stays as it is: that is PoB's own format for it. (SLOTS2) A flask's or
        charm's property lines (omit) are left out: PoB works them out from its base and mods."""
        raw = self.raw
        if self.omit:
            left = list(self.omit)
            kept = []
            for line in raw.replace("\r", "").split("\n"):
                if line.strip() in left:
                    left.remove(line.strip())
                    continue
                kept.append(line)
            raw = "\n".join(kept)
        if self.rarity_given or not self.rarity or (self.rarity == "UNIQUE" and self.format == "pob-unique-list"):
            return raw
        lines = raw.replace("\r", "").split("\n")
        at = 1 if lines and lines[0].strip().startswith("Item Class:") else 0
        return "\n".join(lines[:at] + [f"Rarity: {self.rarity}"] + lines[at:])


# Bases and uniques --------------------------------------------------------------------------------------------------

class Catalogue:
    """PoB's item bases and uniques, looked up by name (built once per GameData)."""

    def __init__(self, data) -> None:
        self.bases: dict[str, dict] = {b["name"]: b for b in data.bases}
        self.uniques: dict[str, list[dict]] = {}
        for unique in data.uniques:
            self.uniques.setdefault(unique["name"], []).append(unique)
        self._by_length = sorted(self.bases, key=len, reverse=True)

    def base_in(self, line: str) -> dict | None:
        """The base a name line holds: the whole line, else the longest base name inside it at word boundaries (a magic
        item's "Prefix Base of Suffix", "Superior Base", "Runemastered Base")."""
        if line in self.bases:
            return self.bases[line]
        for name in self._by_length:
            at = line.find(name)
            if at >= 0 and (at == 0 or line[at - 1] == " ") and (at + len(name) == len(line) or line[at + len(name)] == " "):
                return self.bases[name]
        return None


_catalogues: dict[int, Catalogue] = {}


def catalogue(data) -> Catalogue:
    key = id(data)
    if key not in _catalogues:
        _catalogues[key] = Catalogue(data)
    return _catalogues[key]


# Rarity -------------------------------------------------------------------------------------------------------------

def infer_rarity(first: str, second: str | None, cat: Catalogue) -> tuple[str, str] | tuple[None, str]:
    """(rarity, why) for a paste with no Rarity line, from its first two name lines; (None, why not) when the lines
    name nothing known."""
    if first in cat.uniques:
        return "UNIQUE", f"'{first}' is a unique's name"
    second_base = cat.base_in(second) if second else None
    if first in cat.bases or (first.startswith("Superior ") and first[9:] in cat.bases):
        return "NORMAL", f"its name line '{first}' is the base itself"
    if second_base is not None:
        return "RARE", (f"a name line '{first}' and then the base '{second_base['name']}' (a rare's two lines; "
                        f"'{first}' is no unique Path of Building knows)")
    first_base = cat.base_in(first)
    if first_base is not None:
        return "MAGIC", f"its name line holds the base '{first_base['name']}' with affix words around it"
    shown = f"'{first}'" + (f" or '{second}'" if second and second != first else "")  # (UI8; F21: not one line twice)
    return None, (f"its first line {shown} names no unique and no item base Path of Building knows; the first lines "
                  f"should be the item's name and then its base type (e.g. 'Doom Crusher' then 'Blacksmith Maul')")


# (UI7; AUDIT74 A67-99; the manager 10 Dec 15:57: tomorrow every NEW 1.0 unique is one the shipped PoB doesn't list) A
# paste with no Rarity line whose name line names no unique PoB knows, followed by a base line, reads as RARE above;
# its other lines say whether it is really a unique. SIGNS, not proofs:
# - unique: PoB's unique-list lines (Variant / Selected Variant / Alt Variant / Source / League / Upgrade / Version /
#   Unreleased spec lines, {variant:...} lines). PoB fills variantList only from 'Variant:' lines (Item.lua 594) and
#   writes them back only from it (2017-2019); its unique files use them, and so do 3 of its RARE templates
#   (Data/Rares.lua 395-397, Purity Aura Sceptre: with Crafted / Suffix lines, so that paste has both kinds of sign);
#   and a base no rare can have: PoB marks it hidden (not dropped as a normal base) AND a unique PoB knows uses it
#   (checked 10 Dec on the vendored data: 20 bases; 231 of the 251 hidden bases are Runemastered / Runeforged / skill
#   bases no unique uses, so 'hidden' alone settles nothing) AND (UI7; AUDIT74 A67-108) the game's own rows agree:
#   every BaseItemTypes row of that name has a unique's id (".../FourStaffUnique1"); Shrine Sceptre also has the
#   droppable FourSceptre6a/b/c rows (and a rare template, PoB Data/Rares.lua 393-397), Timeless Jewel's id is
#   JewelTimeless: both out (checked 10 Dec, game 26650308: the other 18 have only *Unique* ids). Without the game's
#   files (a hosted copy), the names PoB's rare templates use are taken out instead.
# - rare: Prefix / Suffix spec lines naming an affix (PoB writes them for an item's affixes, Item.lua 1894-1900; a
#   unique has none), {crafted} / {prefix} / {suffix} tags. NOT 'Item Level' (PoB writes it for every rarity, 1921)
#   nor 'Crafted: true' (set by any advanced copy, 713).
# Neither, or both: the read stays RARE and the page offers 'read as unique' in one click (rarity_choices). Flavour
# text isn't used: a pasted rare's lines can be prose too (UNVERIFIED as a sign either way).
UNIQUE_SPECS = {"Variant", "Selected Variant", "Has Variants", "Has Alt Variant", "Has Alt Variant Two",
                "Has Alt Variant Three", "Has Alt Variant Four", "Has Alt Variant Five", "Selected Alt Variant",
                "Selected Alt Variant Two", "Selected Alt Variant Three", "Selected Alt Variant Four",
                "Selected Alt Variant Five", "Source", "League", "Upgrade", "Version", "Selected Version", "Unreleased"}
RARE_SPECS = {"Prefix", "Suffix"}


def unique_only_bases(data) -> frozenset[str]:
    """Bases no rare can have: hidden in PoB's bases (not dropped as a normal base), a known unique's base, and every
    game row of that name a unique's (else, without the game's files, no PoB rare template names it)."""
    key = id(data)
    if key not in _unique_only:
        used = {u.get("base") for u in data.uniques}
        names = {b["name"] for b in data.bases if b.get("hidden") and b["name"] in used}
        ids = _game_base_ids(data)
        if ids is not None:
            names = {n for n in names if ids.get(n) and all("Unique" in i.rsplit("/", 1)[-1] for i in ids[n])}
        else:
            names -= _rare_template_lines(data)
        _unique_only[key] = frozenset(names)
    return _unique_only[key]


def _game_base_ids(data) -> dict[str, list[str]] | None:
    """Base name -> the game's BaseItemTypes ids with that name (the newest data/game-*/tables), or None."""
    import json

    root = getattr(data, "dir", None)
    if root is None:
        return None
    found = sorted(p for p in pathlib.Path(root).parent.glob("game-*") if (p / "tables" / "BaseItemTypes.json").exists())
    if not found:
        return None
    out: dict[str, list[str]] = {}
    for row in json.loads((found[-1] / "tables" / "BaseItemTypes.json").read_text(encoding="utf-8")):
        if row.get("Name"):
            out.setdefault(row["Name"], []).append(str(row.get("Id") or ""))
    return out


def _rare_template_lines(data) -> set[str]:
    """Every line of PoB's rare templates (Data/Rares.lua beside the vendored PoB), or none."""
    root = pathlib.Path(__file__).resolve().parents[2] / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "Rares.lua"
    return {line.strip() for line in root.read_text(encoding="utf-8").splitlines()} if root.exists() else set()


_unique_only: dict[int, frozenset[str]] = {}


def rarity_shape(rest: list[str], base: str | None, data) -> tuple[list[str], list[str]]:
    """(the unique signs, the rare signs) in a no-Rarity paste's lines after its name lines, in plain words."""
    unique, rare = [], []
    for line in rest:
        spec = _spec(line)
        if spec and spec[0] in UNIQUE_SPECS:
            unique.append(f"a '{spec[0]}:' line (Path of Building's unique list)")
        elif spec and spec[0] in RARE_SPECS and spec[1].strip() != "None":
            rare.append(f"a '{spec[0]}:' line")
        tags = {t.group(1).lower() for t in _TAG.finditer(line)}
        if "variant" in tags:
            unique.append("'{variant:...}' lines (a unique's versions)")
        if tags & {"crafted", "prefix", "suffix"}:
            rare.append("'{" + sorted(tags & {"crafted", "prefix", "suffix"})[0] + "}' lines (affixes)")
    if base and base in unique_only_bases(data):
        unique.append(f"the base '{base}', which only uniques have")
    return list(dict.fromkeys(unique)), list(dict.fromkeys(rare))


# Lines --------------------------------------------------------------------------------------------------------------

def _clean(line: str, wanted_variant: str | None) -> tuple[str | None, dict]:
    """A PoB / game modifier line without its markup: (text, info) or (None, {}) when the line belongs to another
    variant. info: kind / tag from PoB's tags and the game's suffix, the roll ranges."""
    info: dict = {}
    for tag, value in _TAG.findall(line):
        low = tag.lower()
        if low == "variant" and wanted_variant is not None:
            if wanted_variant not in {v.strip() for v in (value or "").split(",")}:
                return None, {}
        elif low in ("enchant", "rune", "implicit"):
            # {enchant}{rune}: a rune's line (PoB writes both); {enchant} alone: an enchant
            info["kind"] = "rune" if low == "rune" or info.get("kind") == "rune" else low
        elif low in ("crafted", "fractured", "desecrated", "mutated"):
            info["tag"] = low
    text = _TAG.sub("", line).strip()
    suffix = _SUFFIX.search(text)
    if suffix:
        kind = suffix.group(1).lower()
        text = text[:suffix.start()].rstrip()
        if kind in ("implicit", "enchant", "rune"):
            info["kind"] = kind
        else:
            info["tag"] = kind
    text = re.sub(r"\s+—\s+Unscalable Value\s*$", "", text)
    ranges = []

    def roll(match: re.Match) -> str:
        ranges.append(f"{match.group(2)}-{match.group(3)}")
        return match.group(1)
    text = _ROLL.sub(roll, text)
    if ranges:
        info["ranges"] = ranges
    return text, info


def _property(name: str, value: str) -> dict:
    augmented = "(augmented)" in value
    return {"name": "Block chance" if name in ("Block Chance", "Chance to Block") else name,
            "value": re.sub(r"\s*\((augmented|unmet)\)", "", value).strip(), "augmented": augmented}


def _requires(value: str, out: dict) -> None:
    """'Level 59, 33 Str, 81 (unmet) Dex' (the game) / '55' (PoB's 'Requires Level 55' / 'LevelReq: 55')."""
    value = re.sub(r"\s*\((augmented|unmet)\)", "", value)
    for part in value.split(","):
        part = part.strip()
        match = re.match(r"^(?:Level\s+)?(\d+)$", part)
        if match:
            out["level"] = int(match.group(1))
            continue
        match = re.match(r"^(\d+)\s+(Str|Dex|Int)", part, re.I) or re.match(r"^(Str|Dex|Int)\w*:?\s+(\d+)$", part, re.I)
        if match:
            groups = match.groups()
            number, attr = (groups[0], groups[1]) if groups[0].isdigit() else (groups[1], groups[0])
            out[attr[:3].lower()] = int(number)


def _int(value: str) -> int | None:
    match = re.search(r"-?\d+", value or "")
    return int(match.group(0)) if match else None


# Reading -----------------------------------------------------------------------------------------------------------

def parse(text: str, data) -> ItemText:
    """Read a pasted item. On a paste that can't be read, .error says which line and why, in plain words."""
    cat = catalogue(data)
    item = ItemText(raw=(text or "").strip())
    lines = _lines(text)
    if not lines:
        item.error = "the box is empty: paste an item first"
        return item
    at = 0
    if lines[0].startswith("Item Class:"):
        item.item_class = lines[0].split(":", 1)[1].strip()
        at = 1
    if at < len(lines) and lines[at].lower().startswith("rarity:"):
        value = lines[at].split(":", 1)[1].strip().upper()
        item.rarity = "UNIQUE" if "UNIQUE" in value and value != "RELIC" else value
        item.rarity_given = True
        at += 1
        if item.rarity not in RARITIES and item.rarity not in ("GEM", "CURRENCY"):
            item.error = f"the line 'Rarity: {lines[at - 1].split(':', 1)[1].strip()}' names no rarity the game has"
            return item
        if item.rarity in ("GEM", "CURRENCY"):
            item.error = f"this is a {item.rarity.lower()}, not a piece of equipment"
            return item
    while at < len(lines) and lines[at] == SEPARATOR:
        at += 1
    # The name lines: up to the first separator, spec line or (for the no-rarity formats) the second line
    header: list[str] = []
    most = 1 if item.rarity in ("NORMAL", "MAGIC") else 2
    while at < len(lines) and lines[at] != SEPARATOR and len(header) < most:
        line = lines[at]
        if _spec(line) or line.startswith("{") or line in FLAGS:
            break
        if header and not item.rarity_given and cat.base_in(line) is None:
            break  # (no Rarity line: a second name line counts only when it is a base)
        header.append(line)
        at += 1
    if not header:
        item.error = (f"the line '{lines[min(at, len(lines) - 1)]}' is where the item's name should be: paste the "
                      f"whole item, starting with its name (or the game's 'Item Class:' / 'Rarity:' lines)")
        return item
    item.header = header
    if not item.rarity_given:
        rarity, why = infer_rarity(header[0], header[1] if len(header) > 1 else None, cat)
        if rarity is None:
            following = lines[at] if at < len(lines) and len(header) == 1 and lines[at] != SEPARATOR else None
            if following and not _spec(following):
                _, why = infer_rarity(header[0], following, cat)
            item.error = f"no Rarity line, and I couldn't work it out: {why}"
            return item
        if rarity == "RARE" and len(header) == 2:  # (UI7; A67-99) an unknown name + a base: rare, or a new unique?
            second = cat.base_in(header[1])
            unique, rare = rarity_shape(lines[at:], second["name"] if second else None, data)
            if unique and not rare:
                rarity, why = "UNIQUE", (f"'{header[0]}' is no unique Path of Building knows (a new 1.0 unique?), but "
                                         f"the text has a unique's shape: {'; '.join(unique)}")
            elif rare and not unique:
                why += f"; the text has a rare's shape: {'; '.join(rare)}"
            else:
                item.rarity_choices = ["RARE", "UNIQUE"]
                why += ("; the rest of the text doesn't say whether it's a rare or a unique Path of Building doesn't "
                        "list yet" + (f" (it has both: {'; '.join(unique + rare)})" if unique else "")
                        + ": if it's a unique, read it as one")
        item.rarity, item.rarity_reason = rarity, why
        item.notes.append(f"No Rarity line: read as {rarity.lower()}, because {why}.")
    rest = lines[at:]
    _name_and_base(item, header, cat)
    if item.error:
        return item
    has_sep = SEPARATOR in rest
    advanced = any(_AFFIX.match(line) and "Modifier" in line for line in rest)
    pob_like = any(_spec(line) and _spec(line)[0] in ("Implicits", "LevelReq", "Variant", "Selected Variant", "Unique ID")
                   for line in rest) or any(line.startswith("{") and not _AFFIX.match(line) for line in rest)
    if has_sep or item.item_class:
        item.format = "game-advanced" if advanced else "game"
        _read_game(item, rest)
    else:
        item.format = ("pob-unique-list" if not item.rarity_given and item.rarity == "UNIQUE" else "pob") if pob_like else "plain"
        _read_pob(item, rest)
    _fill_from_base(item, cat)
    return item


def _name_and_base(item: ItemText, header: list[str], cat: Catalogue) -> None:
    if item.rarity in ("UNIQUE", "RELIC"):
        if len(header) == 1 and cat.base_in(header[0]) and header[0] not in cat.uniques:
            item.name, item.base_line = header[0], header[0]  # an unidentified unique shows its base only
            item.flags.append("unidentified")
        else:
            item.name = header[0]
            item.base_line = header[1] if len(header) > 1 else ""
            if not item.base_line and header[0] in cat.uniques:
                item.base_line = cat.uniques[header[0]][0]["base"]
    elif item.rarity == "RARE":
        if len(header) == 1:  # an unidentified rare shows its base only
            item.name = item.base_line = header[0]
            if "unidentified" not in item.flags:
                item.flags.append("unidentified")
        else:
            item.name, item.base_line = header[0], header[1]
    else:
        item.name = item.base_line = header[0]
    base = cat.base_in(item.base_line) if item.base_line else None
    if base is None and item.rarity in ("UNIQUE", "RELIC") and item.name in cat.uniques:
        base = cat.bases.get(cat.uniques[item.name][0]["base"]) or cat.base_in(cat.uniques[item.name][0]["base"])
    if base is not None:
        item.base = base["name"]


def _add_mod(item: ItemText, line: str, kind: str, variant: str | None, affix: str | None = None) -> None:
    text, info = _clean(line, variant)
    if text is None or not text:
        return
    if text.startswith("Grants Skill:") and info.get("kind") in (None, "implicit"):
        info["kind"] = "granted"
    mod = ModLine(text, info.get("kind", kind), info.get("tag"), info.get("ranges", []), affix)
    item.mods.append(mod)


def _read_meta(item: ItemText, name: str, value: str) -> bool:
    """A spec line both formats share; True when taken."""
    if name == "Item Level":
        item.item_level = _int(value)
    elif name == "Quality":
        item.quality = _int(value)
        item.properties.append(_property("Quality", value if "%" in value else f"+{_int(value)}%"))
    elif name in ("LevelReq", "Requires Level"):
        _requires(value, item.requires)
    elif name == "Requires":
        _requires(value, item.requires)
    elif name in ("Level", "Str", "Dex", "Int"):  # the game's older 'Requirements:' block
        _requires(f"{value} {name}" if name != "Level" else value, item.requires)
    elif name == "Sockets":
        item.sockets = len(re.findall(r"[A-Za-z]", value))
    elif name == "Rune":
        if value != "None":
            item.runes.append(value)
    elif name == "Note":
        item.note = value
    elif name == "Item Class":
        item.item_class = value
    elif name in PROPERTY_ORDER:
        item.properties.append(_property(name, value))
    else:
        return False
    return True


def _read_game(item: ItemText, rest: list[str]) -> None:
    sections: list[list[str]] = [[]]
    for line in rest:
        if line == SEPARATOR:
            sections.append([])
        else:
            sections[-1].append(line)
    seen_explicit = False
    for section in (s for s in sections if s):
        if all(line in FLAGS for line in section):
            item.flags.extend(FLAGS[line] for line in section if FLAGS[line] not in item.flags)
            continue
        if section[0] == "Requirements:" or all(_spec(line) for line in section):
            for line in section:
                spec = _spec(line)
                if spec:
                    _read_meta(item, *spec)
            continue
        if section[0].startswith(USAGE_STARTS):
            item.mods.extend(ModLine(line, "usage") for line in section)
            continue
        if any(rule.match(line) for line in section for rule, _ in FLASK_PROPERTIES):  # (SLOTS2) a flask / charm block
            for line in section:
                spec = _spec(line)
                if spec and _read_meta(item, *spec):
                    continue
                found = next((make(m) for rule, make in FLASK_PROPERTIES if (m := rule.match(line))), None)
                name, value = found or ("Effect", line)
                item.properties.append({**_property(name, value), "name": name})
                item.omit.append(line)
            continue
        plain = [line for line in section if not _AFFIX.match(line)]
        prose = all(not re.search(r"\d", line) and not _SUFFIX.search(line) for line in plain)
        if seen_explicit and prose and item.rarity in ("UNIQUE", "RELIC"):
            item.mods.extend(ModLine(line, "flavour") for line in section)
            continue
        affix = None
        kind = "explicit"
        for line in section:
            header = _AFFIX.match(line)
            if header and "Modifier" in header.group(1):
                affix = header.group(1).replace(" - ", " — ")
                kind = "implicit" if "Implicit Modifier" in affix else "explicit"
                continue
            spec = _spec(line)
            if spec and _read_meta(item, *spec):
                continue
            if line in FLAGS:
                if FLAGS[line] not in item.flags:
                    item.flags.append(FLAGS[line])
                continue
            tag = None
            if affix:
                for word in ("Desecrated", "Fractured", "Crafted", "Mutated"):
                    if affix.startswith(word):
                        tag = word.lower()
            _add_mod(item, line, kind, None, affix)
            if tag and item.mods and not item.mods[-1].tag:
                item.mods[-1].tag = tag
            if item.mods and item.mods[-1].kind == "explicit":
                seen_explicit = True


def _read_pob(item: ItemText, rest: list[str]) -> None:
    variants = [v for name, v in (_spec(line) or ("", "") for line in rest) if name == "Variant"]
    selected = next((v for name, v in (_spec(line) or ("", "") for line in rest) if name == "Selected Variant"), None)
    variant = None
    if variants:
        variant = selected if selected and selected.isdigit() else str(len(variants))  # the newest ("Current") by default
        item.variant = variants[int(variant) - 1] if 0 < int(variant) <= len(variants) else ""
        if item.variant and len(variants) > 1:
            item.notes.append(f"Path of Building lists {len(variants)} versions of this unique; shown: "
                              f"'{item.variant}'.")
    base_variant = next((v for name, v in (_spec(line) or ("", "") for line in rest) if name == "Selected Base Variant"),
                        "1")
    implicits_left = 0
    for line in rest:
        row = re.match(r"^LedgerWeaponBase:(\w+) (-?[\d.]+)$", line)
        if row:  # (ITEMS24: the anvil row's numbers, not a modifier line)
            item.weapon_row[row.group(1)] = float(row.group(2))
            continue
        if line in FLAGS:
            if FLAGS[line] not in item.flags:
                item.flags.append(FLAGS[line])
            continue
        base_tag = re.match(r"^\{base:(\d+)\}(.*)$", line)
        if base_tag:  # a unique's base variants (PoB's "{base:2}Runeforged Felt Cap")
            if base_tag.group(1) == base_variant and base_tag.group(2).strip():
                item.base_line = base_tag.group(2).strip()
            continue
        spec = _spec(line)
        if spec:
            name, value = spec
            if name in ("Implicits", "Implicit"):
                implicits_left = _int(value) or 0
            else:
                _read_meta(item, name, value)  # (a crafted item's "Prefix: <mod id>" lines are left out: the lines say it)
            continue
        if implicits_left:
            before = len(item.mods)
            _add_mod(item, line, "implicit", variant)
            # (a line of another variant counts too: PoB's "Implicits: N" counts the lines as written)
            implicits_left -= 1
            if len(item.mods) > before and item.mods[-1].kind == "explicit":
                item.mods[-1].kind = "implicit"
            continue
        _add_mod(item, line, "explicit", variant)


def _fill_from_base(item: ItemText, cat: Catalogue) -> None:
    """What the paste left out but the base says: its requirements and its base properties (marked 'base')."""
    base = cat.bases.get(item.base)
    if base is None:
        return
    req = base.get("req") or {}
    for key in ("level", "str", "dex", "int"):
        if req.get(key) and key not in item.requires:
            item.requires[key] = req[key]
    have = {p["name"] for p in item.properties}
    shown = []
    armour = base.get("armour") or {}
    for key, label in (("BlockChance", "Block chance"), ("Armour", "Armour"), ("Evasion", "Evasion Rating"),
                       ("EnergyShield", "Energy Shield"), ("Ward", "Runic Ward")):
        if armour.get(key) and label not in have and not (label == "Evasion Rating" and "Evasion" in have):
            shown.append({"name": label, "value": f"{armour[key]}%" if key == "BlockChance" else str(armour[key]),
                          "augmented": False, "base": True})
    weapon = base.get("weapon") or {}
    if weapon and item.weapon_row:  # (ITEMS24: the anvil row the item is on, whole: its damage types replace the base's)
        weapon = {k: v for k, v in weapon.items() if not re.match(r"^[A-Z][a-z]+M(in|ax)$", k)} | item.weapon_row
    if weapon:
        for kind in ("Physical", "Fire", "Cold", "Lightning", "Chaos"):
            label = f"{kind} Damage" if kind == "Physical" else f"{kind} Damage (base)"
            if weapon.get(f"{kind}Max") and (kind != "Physical" or "Physical Damage" not in have) and label not in have:
                if kind == "Physical" or item.weapon_row:
                    shown.append({"name": label, "value": f"{round(weapon[f'{kind}Min'])}-{round(weapon[f'{kind}Max'])}",
                                  "augmented": False, "base": True})
        if weapon.get("CritChanceBase") and "Critical Hit Chance" not in have:
            shown.append({"name": "Critical Hit Chance", "value": f"{weapon['CritChanceBase']:.2f}%", "augmented": False,
                          "base": True})
        if weapon.get("AttackRateBase") and "Attacks per Second" not in have:
            shown.append({"name": "Attacks per Second", "value": f"{weapon['AttackRateBase']:.2f}", "augmented": False,
                          "base": True})
        if weapon.get("ReloadTime") and "Reload Time" not in have:
            shown.append({"name": "Reload Time", "value": f"{weapon['ReloadTime']:.2f}", "augmented": False, "base": True})
    if shown:
        item.properties.extend(shown)
        item.notes.append("Properties marked 'base' are the base type's own values (the paste didn't give them).")
    order = {name: i for i, name in enumerate(PROPERTY_ORDER)}
    item.properties.sort(key=lambda p: order.get(p["name"], len(order)))
