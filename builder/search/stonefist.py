"""Way of the Stonefist (COV34; the manager, 15 Nov 15:19): the Martial Artist notable transforms equipped gloves.

Tree text: "Gloves you equip have their Base Type transformed to Fists of Stone while equipped, and their Explicit
Modifiers are transformed into more powerful related Modifiers" + "Ignore Attribute Requirements to equip Gloves".
Neither PoB nor the tool did it (PoB has the Fists of Stone base and the HandWraps mods; Item.lua 727 only guards
their names), so a build with the notable was scored on plain gloves: build-dependent, an overcount on the test
skeletons (probe POE2T2570: Tempest Flurry Full DPS 189 -> 148, Total EHP 1329 -> 1202 with a typical rare pair).

The map (game files, build 26476662, data/game-26476662 Mods): 588 of the 598 "HandWraps*" mods are named "HandWraps" +
the regular mod's id (HandWrapsStrength1 <- Strength1); no link column in our export, so the name is the map
(UNVERIFIED that the game keeps no other table: to recheck in a newer export). PoB's mod pools carry the pairs with
their texts. A line is matched to its regular mod by its text with the numbers taken out, the tier whose range holds
its value; the HandWraps mod's lines are rolled at the same place in their ranges. A line with no pair stays as it is
(named in `unmatched`). Uniques: their own transformed texts (builder/data/stonefist_uniques.json: poe2db's page, and the game's
rows for Caged Mammoth).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

NOTABLE = "Way of the Stonefist"
BASE = "Fists of Stone"
# PoB Data/Bases/gloves.lua 2039 (the game's FourGlovesDexIntAscendancy implicits)
IMPLICITS = ["Has +3 to Evasion Rating per player level", "Has +1 to maximum Energy Shield per player level"]
UNIQUES_FILE = Path(__file__).resolve().parents[1] / "data" / "stonefist_uniques.json"
PREFIX = "HandWraps"
NUMBER = re.compile(r"\(?(-?\d+(?:\.\d+)?)(?:-(-?\d+(?:\.\d+)?))?\)?")


def template(line: str) -> str:
    """A line with its numbers and ranges as '#' (the key both texts share)."""
    return NUMBER.sub("#", line.strip())


def _numbers(line: str) -> list[tuple[float, float]]:
    """Each number or (low-high) range of a line, as (low, high)."""
    return [(float(a), float(b or a)) for a, b in NUMBER.findall(line.strip())]


def _lines(mod: dict) -> list[str]:
    return [mod[key] for key in sorted((k for k in mod if k.isdigit()), key=int)]


_PAIRS: dict[int, tuple[object, dict]] = {}


def pairs(mod_pools: dict) -> dict[tuple[str, ...], list[tuple[dict, dict]]]:
    """(the regular mod's line templates) -> [(regular mod, its HandWraps mod)], over every pool (cached per pools)."""
    cached = _PAIRS.get(id(mod_pools))
    if cached is not None and cached[0] is mod_pools:
        return cached[1]
    by_id = {m["id"]: m for mods in mod_pools.values() for m in (mods if isinstance(mods, list) else mods.values())}
    found: dict[tuple[str, ...], list[tuple[dict, dict]]] = {}
    for mod_id, mod in by_id.items():
        if mod_id.startswith(PREFIX) and mod_id[len(PREFIX):] in by_id:
            regular = by_id[mod_id[len(PREFIX):]]
            found.setdefault(tuple(template(line) for line in _lines(regular)), []).append((regular, mod))
    _PAIRS[id(mod_pools)] = (mod_pools, found)
    return found


def _place(lines: list[str], regular: dict) -> float | None:
    """Where the item's values sit in the regular mod's ranges (0-1), or None when a value is outside them."""
    places = []
    for have, mod_line in zip(lines, _lines(regular)):
        for value, (low, high) in zip([v for v, _ in _numbers(have)], _numbers(mod_line)):
            if not min(low, high) - 1e-9 <= value <= max(low, high) + 1e-9:
                return None
            if high != low:
                places.append((value - low) / (high - low))
    return sum(places) / len(places) if places else 0.5


def roll(text: str, fraction: float) -> str:
    """Every (low-high) range of a line fixed at `fraction` of the way up (rares.roll's rounding)."""
    def value(match: re.Match) -> str:
        low, high = float(match.group(1)), float(match.group(2))
        number = low + fraction * (high - low)
        return f"{number:.1f}" if "." in match.group(1) or "." in match.group(2) else str(int(round(number)))
    return re.sub(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)", value, text)


def _preference(mod: dict) -> int:
    """Which of several mods with the same text a rare's line is: one that rolls on gloves first (PoB's weightKey /
    weightVal), then any non-unique mod, then a unique's (whose texts are poe2db's anyway: unique_texts)."""
    weights = dict(zip(mod.get("weightKey") or [], mod.get("weightVal") or []))
    if weights.get("gloves", 0) > 0:
        return 0
    return 2 if mod["id"].startswith("Unique") else 1


# 1.0 (ITEMS1; 1.0.0 lines 798-802, "The Fist of Stone Gloves Modifiers from the Way of the Stone Ascendancy Passive Skill
# have been adjusted"). (RECHECK1B) The notes gave only the tops of three families, and every tier was scaled by new top
# / old top (HANDWRAPS_10_SCALE, retired). The 1.0 export has every row: builder/data/handwraps_rows_10.json ("rows":
# each HandWraps row whose text 1.0 changed, id -> [0.5 lines, 1.0 lines], 97 rows; "lines": each changed 0.5 line ->
# its one 1.0 line, where every row carrying it agrees, 64 lines), made by scratch/recheck1b/gen_handwraps10.py from
# PoB's 0.5 dump and the dump of PoB's exporter on the 1.0 files. The scale was wrong both ways: the lower tiers aren't
# proportional (ES recharge T1 (26-30) is (10-14) in 1.0, the scale gave 16-18), unique rows 1.0 left alone were cut
# (Dreadfist / Killjoy +(1.5-2) / +(1-2)% crit), others 1.0 changed were missed (Killjoy's Runic Ward (30-50) ->
# (50-70), Maligaro's crit (25-40) -> (25-30)%); and on the 1.0 PoB data (on by default) the pool's rows are already
# 1.0's, which the scale cut AGAIN. Rares: a row still holding its 0.5 lines takes its 1.0 lines (lines_10); a 1.0 row
# is as it is. Uniques (poe2db's 0.5 transformed text): the unique's OWN row first (unique_lines_10: a HandWrapsUnique*
# row all of whose 0.5 lines stand together in its list, one 1.0 outcome among the rows that match), then each other
# line through "lines" (unique_line_10); a line not there is unchanged in 1.0 or ambiguous.
# (RECHECK2, the manager's 21:17 / AUDIT83 A80-31, an UNDERCOUNT before) Blueflame Bracers' "+1% to Maximum Fire
# Resistance" + "+(5-15)% to Fire Resistance" are its row HandWrapsUniqueFireResist7 together, which 1.0 makes +2% +
# (20-30)%; the per-line map alone kept +1% (four rows carry the +1% line and only two become +2%). Checked: all 37
# uniques in stonefist_uniques.json x the 14 HandWrapsUnique* rows in handwraps_rows_10.json: Blueflame Bracers is the
# one unique whose result the own-row reading changes (scratch/recheck2/own_rows.py).
HANDWRAPS_ROWS_10_FILE = Path(__file__).resolve().parents[1] / "data" / "handwraps_rows_10.json"


@lru_cache(maxsize=1)
def _rows_10() -> dict:
    return json.loads(HANDWRAPS_ROWS_10_FILE.read_text(encoding="utf-8"))


def lines_10(mod: dict) -> list[str]:
    """A HandWraps row's lines under the rules in force: its 1.0 lines if the row still reads as 0.5's (1.0 only)."""
    from builder import rules10

    lines = _lines(mod)
    row = _rows_10()["rows"].get(mod.get("id")) if rules10.on() else None
    return list(row[1]) if row and lines == row[0] else lines


def unique_line_10(line: str) -> str:
    """A transformed unique's (0.5) line as 1.0 has it (1.0 only; a line 1.0 kept, or an ambiguous one: as it is)."""
    from builder import rules10

    return _rows_10()["lines"].get(line, line) if rules10.on() else line


def unique_lines_10(explicit: list[str]) -> list[str]:
    """A transformed unique's (0.5) explicit lines as 1.0 has them: its own HandWrapsUnique* row's 1.0 lines where all of
    that row's 0.5 lines stand together (the longest first; only when the matching rows agree), each other line through
    unique_line_10 (1.0 only; 0.5: as they are)."""
    from builder import rules10

    if not rules10.on():
        return list(explicit)
    rows = [old_new for key, old_new in _rows_10()["rows"].items() if key.startswith("HandWrapsUnique")]
    out, i = [], 0
    while i < len(explicit):
        for size in sorted({len(old) for old, _ in rows}, reverse=True):
            news = {tuple(new) for old, new in rows if len(old) == size and explicit[i:i + size] == list(old)}
            if len(news) == 1:
                out += list(next(iter(news)))
                i += size
                break
        else:
            out.append(unique_line_10(explicit[i]))
            i += 1
    return out


# "Explicit and Implicit Modifiers that were per 1 Player level are now Per 2 Player Levels" (1.0.0 line 802). The two
# lines of that kind on Fists of Stone (checked: every PoB HandWraps* mod line holding "level" + the 37 uniques in
# stonefist_uniques.json + IMPLICITS: only "Has +N to Evasion Rating per player level" / "Has +N to maximum Energy Shield
# per player level"; game Mods ids HandWraps* are the same rows PoB exports). PoB reads "Has +N ... per player level" as a
# LOCAL per-level base (Item.lua 2570-2595) whose pattern takes only whole numbers (ModParser 3463-3465), so half a point
# a level can't be written that way: the 1.0 text is given as "+N to <defence> per 2 player levels", which PoB parses
# today (ModParser 1483: Multiplier Level, div N, floored: floor(level / 2)) as a global flat base. What that loses: the
# gloves' own quality no longer scales this part (Fists of Stone have no local % defence line: their % lines become
# "more Global"), an UNDERCOUNT of up to the quality share of these points (LOW).
# (RECHECK1B) the 1.0 rows themselves read "Has +N to ... per 2 player levels" (the 1.0 dump; lines_10): they get the
# same "+N to ... per 2 player levels" line
# (MISSING7 13, an UNDERCOUNT) Runeforged Fists of Stone's 1.0 "Has +1 to maximum Runic Ward per 2 player levels" too
PER_LEVEL = re.compile(r"^Has ([+-]\d+) to (Evasion Rating|maximum Energy Shield|maximum Runic Ward) per (?:2 )?player "
                       r"levels?$")


def per_level_10(line: str) -> str:
    """A Fists of Stone per-level line as 1.0 has it (per 2 player levels); 0.5's rules (POE2_RULES=0.5): as it is."""
    from builder import rules10

    if not rules10.on():
        return line
    found = PER_LEVEL.match(line.strip())
    return f"{found.group(1)} to {found.group(2)} per 2 player levels" if found else line


def transform_lines(explicits: list[str], mod_pools: dict) -> tuple[list[str], list[str]]:
    """(the transformed explicit lines, the lines no pair matched, kept as they are)."""
    index = pairs(mod_pools)
    longest = max((len(k) for k in index), default=1)
    out, unmatched, i = [], [], 0
    while i < len(explicits):
        for size in range(min(longest, len(explicits) - i), 0, -1):
            chunk = explicits[i:i + size]
            options = index.get(tuple(template(line) for line in chunk))
            placed = [(_preference(regular), p, hw) for regular, hw in options or []
                      if (p := _place(chunk, regular)) is not None]
            if placed:
                _, fraction, hand_wraps = min(placed, key=lambda x: x[0])
                out += [per_level_10(roll(line, fraction)) for line in lines_10(hand_wraps)]
                i += size
                break
        else:
            out.append(explicits[i])
            unmatched.append(explicits[i])
            i += 1
    return out, unmatched


@lru_cache(maxsize=1)
def unique_texts() -> dict[str, dict]:
    """poe2db's transformed uniques by name: {"implicit": [...], "explicit": [...]}."""
    if not UNIQUES_FILE.exists():
        return {}
    from builder import live_build

    table = live_build.with_changes(UNIQUES_FILE.name, json.loads(UNIQUES_FILE.read_text(encoding="utf-8")))
    return {u["name"]: u for u in table["uniques"]}


def unique_explicit(unique: dict) -> list[str]:
    """A unique's transformed explicit lines under the rules in force: its own 1.0 list where 1.0 gave it another modifier
    (`explicit_10`; ITEMS30: Empire's Grasp kept 0.5's "Attack Damage with Hits is Lucky while you are Surrounded", an
    OVERCOUNT), else unique_lines_10's."""
    from builder import rules10

    return list(unique["explicit_10"]) if rules10.on() and unique.get("explicit_10") else unique_lines_10(unique["explicit"])


def ledger_corrected(explicits: list[str], name: str) -> list[str]:
    """A transformed unique's explicit lines with the ledger's corrections (COV46). The unique's own corrections
    (context.corrected_raw) were made on its untransformed text, which the transform drops, so its hand-wraps lines got
    none: Painter's Servant's "Physical damage from Hits Contributes to ..." counted 0 (MECH91). As corrected_raw and
    ledger.items.corrected_item do: a line PoB can't parse gets its gap entry's stand-ins (added at the end), a line PoB
    gets wrong its pob_wrong replacement (or is switched off)."""
    from builder.ledger import item_lines, translate, wrong
    from builder.ledger.items import template as item_template, unparsed_templates

    unparsed = unparsed_templates()
    out, added = [], []
    for line in explicits:
        if item_template(line) in unparsed:
            if (translated := translate(line)) and translated[0].on_items:
                added += item_lines(translated[1])
        elif fixed := wrong(line, name):
            line = fixed[1] if fixed[1] is not None else "{disabled}" + line
        out.append(line)
    return out + added


# (ROLLCHECK1, 17 Dec; THE USER 8 Dec "all items can roll up to level 20", 17 Dec "items can roll higher levels. we talked
# about this") poe2db's Fists of Stone list writes each transformed unique's grant at ONE level, "Grants Skill: Level 1
# Smash to Smithereens" (Atziri's Acuity, Facebreaker, The Master's Reach, Gelid Palm's and Crushing Fear's carriers:
# stonefist_uniques.json): one shown roll, not the item's. The transform put that "Level 1" in place of the item's own
# rolled grant ("{range:..}Grants Skill: Level (1-20) X", granted_rolls.with_level's priced or assumed level), so PoB
# built the skill at level 1 (an UNDERCOUNT: Facebreaker's Smash to Smithereens group, smash_smithereens_model, scored
# at level 1 whatever the copy). Now the item's own grant line of the same skill is kept as it is (tags, roll); a grant
# only poe2db's text has (Facebreaker's: its own text grants nothing) is written "Level (1-20)" at the assumed
# level-20 roll (granted_rolls.TOP_LEVEL, as every unpriced grant: a bare (1-20) loads PoB's middle roll, 11) (the
# user's rule; no game table holds a grant's level: Mods, ModGrantedSkills and ItemInherentSkills checked, game
# 27464856), and PoB caps it by the character's level and attributes.
GRANT = re.compile(r"^(?:\{[^}]*\})*Grants Skill: (?:Level (?:\(\d+-\d+\)|\d+) )?(.+?)\s*$")


def rolled_grants(new_implicits: list[str], own: list[str]) -> list[str]:
    """`new_implicits` (poe2db's transformed implicits) with each "Grants Skill" line replaced by the item's own grant of
    the same skill from `own` (its untransformed implicits), else written at the rolled "Level (1-20)"."""
    mine = {}
    for line in own:
        if found := GRANT.match(line):
            mine.setdefault(found.group(1).lower(), line)
    out = []
    for line in new_implicits:
        found = GRANT.match(line)
        if found is None:
            out.append(line)
        elif found.group(1).lower() in mine:
            out.append(mine[found.group(1).lower()])
        else:
            from builder.search import granted_rolls  # (lazy: granted_rolls imports models)
            rolled = re.sub(r"Grants Skill: Level \d+ ", "Grants Skill: Level (1-20) ", line, count=1)
            out.append(granted_rolls.with_level(rolled, granted_rolls.TOP_LEVEL))
    return out


def transform(raw: str, mod_pools: dict) -> tuple[str, list[str]]:
    """A gloves item's text as Way of the Stonefist makes it: (text, lines kept untransformed). The header (rarity,
    name, base), quality, sockets and runes stay; the base becomes Fists of Stone; implicits become the base's
    per-level pair (a unique's from poe2db's text); explicits are transformed."""
    from builder.ledger.items import ADDED, corrected_item

    # (COV46) the ledger's stand-ins stood for the untransformed lines: dropped here; the transformed text gets its
    # corrections again (a rare's by corrected_item at the end, a unique's in ledger_corrected)
    lines = [line for line in raw.split("\n") if not line.startswith(ADDED)]
    head_end = next((k for k, line in enumerate(lines) if line.startswith("Implicits:")), None)
    if head_end is None:
        return raw, []
    count = int(lines[head_end].split(":")[1])
    head, implicits, explicits = lines[:head_end], lines[head_end + 1:head_end + 1 + count], \
        [line for line in lines[head_end + 1 + count:] if line.strip()]
    unique = next((unique_texts()[line] for line in head if line in unique_texts()), None)
    rarity_at = 1 if head and head[0].startswith("Rarity:") else 0
    # the base line: the line after the name for a rare / unique (PoB's raw order)
    base_at = rarity_at + 1 if len(head) > rarity_at + 1 else None
    if base_at is not None:
        if head[base_at] == BASE:
            return raw, []  # already transformed (a restored or re-equipped item): never twice
        head[base_at] = BASE
    granted = [line for line in implicits if GRANT.match(line)]
    if unique is not None:
        new_implicits = unique["implicit"] if any(l.startswith("Has ") for l in unique["implicit"]) else \
            [l for l in unique["implicit"] if l.startswith("Grants Skill:")] + IMPLICITS
        new_implicits = rolled_grants(new_implicits, granted)
        new_explicits, kept = ledger_corrected(unique_explicit(unique), unique["name"]), []
    else:
        new_implicits = granted + IMPLICITS
        new_explicits, kept = transform_lines(explicits, mod_pools)
    # 1.0: per 1 player level -> per 2 player levels, implicit and explicit (per_level_10; 0.5 unchanged)
    new_implicits = [per_level_10(line) for line in new_implicits]
    new_explicits = [per_level_10(line) for line in new_explicits]
    text ="\n".join(head + [f"Implicits: {len(new_implicits)}", *new_implicits, *new_explicits])
    return (text if unique is not None else corrected_item(text)), kept


def node_id(tree: dict) -> int | None:
    """The notable's node id in the tool's tree data."""
    return next((n["id"] for n in tree.get("nodes") or [] if n.get("name") == NOTABLE and n.get("ascendancy")), None)


def item_kwargs(method: str, kwargs: dict, mod_pools: dict) -> dict:
    """An engine call's arguments with the Gloves item transformed: "equip" (slot Gloves, a raw) and the what-if
    methods' cases on Gloves. Other calls unchanged."""
    if method == "equip" and kwargs.get("slot") == "Gloves" and kwargs.get("raw"):
        return {**kwargs, "raw": transform(kwargs["raw"], mod_pools)[0]}
    if method == "itemDeltas" and any(c.get("slot") == "Gloves" and c.get("raw") for c in kwargs.get("cases") or []):
        cases = [{**c, "raw": transform(c["raw"], mod_pools)[0]} if c.get("slot") == "Gloves" and c.get("raw") else c
                 for c in kwargs["cases"]]
        return {**kwargs, "cases": cases}
    return kwargs

