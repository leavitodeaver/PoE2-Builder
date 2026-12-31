"""Runeforged / Runemastered copies of uniques (COV32; the manager, 15 Nov 08:42: the copies' data is COV-A's).

Patch 0.5.0 (Runes of Aldur): "After unlocking Unique Verisium Runeforging in Act 3 you can upgrade the base type of
Unique Weapons and Armours that drop at levels lower than 55. Upgraded Unique Weapons will have higher damage, and
Upgraded Armours will have increased base defences as well as Runic Ward"; 0.5.5: "The Verisium Anvil is now unlocked by
completing The Runeseeker quest in Act 4 outside of the Runes of Aldur League" (league-obtainable). PoB's text for such a
unique lists "Base Variant: Regular Base / Runeforged / Runemastered", tags the base-name line and any base-specific line
with {base:N} (an implicit, "5% increased Movement Speed", a Runemastered-only mod) and selects one with "Selected Base
Variant: N" (1, the regular base, by default). Nothing in the tool set it, so every one of the 269 uniques with such
versions was scored on its regular base only (checked: git grep "Base Variant" over builder/: readers only).

base_variant_copies gives each non-regular version as its own text: the same text with "Selected Base Variant: N", and
the base PoB will use for it (the {base:N} base-name line). copy_price (COV33) prices a copy: poe.ninja's own line for
that version, or the plain unique + the Verisium Anvil recipe's materials, the cheaper; no price, no offer. Offering
them is SEARCH's hook (COV32 report section 9, COV33 report).
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from builder.data.prices import named

BASE_VARIANT = re.compile(r"^Base Variant: (.+)$", re.M)
SELECTED = re.compile(r"^Selected Base Variant: \d+$", re.M)
TAGGED = re.compile(r"^((?:\{[^}]*\})*)(.*)$")
BASE_TAG = re.compile(r"\{base:([\d,]+)\}")


# (FIX2, U339, a small OVERCOUNT) the lines that only an upgraded base has come at their best roll in the uniques' texts (12 of
# them, "{base:2}{range:1}"), every other line at its middle: the middle for all, so that a copy's versions compare fairly
BEST_ROLL = re.compile(r"(\{base:[2-9]\})\{range:1\}")


def base_variants(raw: str) -> list[str]:
    """The unique's base versions as PoB names them ("Regular Base", "Runeforged", "Runemastered"), in order (1-based)."""
    return BASE_VARIANT.findall(raw)


def variant_base(raw: str, index: int, base_names: set[str]) -> str | None:
    """The base PoB uses for version `index`: the {base:index}-tagged line that is a base name."""
    for line in raw.split("\n"):
        tags, text = TAGGED.match(line).groups()
        for m in BASE_TAG.finditer(tags):
            if index in {int(x) for x in m.group(1).split(",")} and text.strip() in base_names:
                return text.strip()
    return None


def select(raw: str, index: int) -> str:
    """The text with base version `index` selected."""
    if SELECTED.search(raw):
        return SELECTED.sub(f"Selected Base Variant: {index}", raw, count=1)
    lines = raw.split("\n")
    at = max(i for i, l in enumerate(lines) if l.startswith("Base Variant:")) + 1
    return "\n".join(lines[:at] + [f"Selected Base Variant: {index}"] + lines[at:])


# (FIX2, U348's search, 31 Dec 2026, an UNDERCOUNT) AN UPGRADED COPY KEEPS ITS OLD BASE'S OWN LINE beside the new base's: in 1.0
# many plain bases got a new line ("Final Strikes can be performed twice in succession" on the Forked Spear) and their upgraded
# rows didn't, and PoB's texts give such a line to the plain version only ("{base:1}"). MEDIUM: poe.ninja's live list (30 Dec,
# 1.0's league) shows both lines on 10 of the 10 upgraded uniques that can tell (Tangletongue, Brutus' Lead Sprinkler, Cloak of
# Defiance, Sacrosanctum, The Coming Calamity, The Auspex, Yriel's Fostering, Hyrri's Ire, Silks of Veneration, Matsya); the
# game's own rows of the upgraded bases (BaseItemTypes 27643583) hold the new base's line alone. Not checked in the game yet.
NUMBERS = re.compile(r"\(?-?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?\))?")


def _shape(line: str) -> str:
    """A line without its tags and numbers: the same modifier at another roll has the same shape."""
    return NUMBERS.sub("#", TAGGED.match(line).group(2).strip().lower())


def _implicit_block(lines: list[str]) -> tuple[int, int]:
    """(the "Implicits: N" line's index, N); (-1, 0) without one."""
    at = next((i for i, l in enumerate(lines) if l.startswith("Implicits:")), -1)
    return at, int(lines[at].split(":")[1]) if at >= 0 else 0


def _base_tag(line: str) -> list[str] | None:
    """The versions a line belongs to (["1", "2"]), or None for a line of every version."""
    found = BASE_TAG.search(TAGGED.match(line).group(1))
    return found.group(1).split(",") if found else None


def keeps_plain_lines(raw: str, index: int) -> str:
    """The text with the plain base's own implicit lines counted on version `index` too (1.0 rules; the note above), but for a
    line whose like the version has itself, and for a skill the base grants."""
    from builder import rules10

    lines = raw.split("\n")
    at, count = _implicit_block(lines)
    if at < 0 or not index or not rules10.on():  # (index 0: recipe_copies writes them itself)
        return raw
    block, mine = range(at + 1, at + 1 + count), str(index)
    own = {_shape(lines[i]) for i in block if (_base_tag(lines[i]) or [mine]).count(mine)}
    for i in block:
        held = _base_tag(lines[i])
        if held and "1" in held and mine not in held and _shape(lines[i]) not in own and "Grants Skill" not in lines[i]:
            lines[i] = BASE_TAG.sub("{base:" + ",".join(held + [mine]) + "}", lines[i], count=1)
    return "\n".join(lines)


HEADER = re.compile(r"^(?:Variant|Selected Variant|Has Alt Variant|Selected Alt Variant|League|Source|Quality|Sockets|LevelReq|Radius|"
                    r"Limited to|Item Level|Requires|Armour|Evasion|Evasion Rating|Energy Shield|Ward|Runic Ward)\b[^:]*:")


def _plain_text(raw: str, base_names: set[str]) -> list[str]:
    """The regular version's lines, without the versions' headers and tags."""
    lines = raw.split("\n")
    at, count = _implicit_block(lines)
    out, block = [], 0
    for i, line in enumerate(lines):
        held = _base_tag(line)
        if line.startswith(("Base Variant:", "Selected Base Variant:")) or (held and TAGGED.match(line).group(2).strip() in base_names):
            continue
        if held and "1" not in held:
            continue
        block += at < i <= at + count
        out.append(BASE_TAG.sub("", line, count=1) if held else line)
    return [f"Implicits: {block}" if l.startswith("Implicits:") else l for l in out]


def recipe_copies(unique: dict, base_names: set[str], have: set[str]) -> list[dict]:
    """(FIX2, U348's search, 31 Dec 2026, an UNDERCOUNT) The upgraded versions the Verisium Anvil makes of this unique that PoB's
    text of it doesn't hold (`have`: the bases that it does), in base_variant_copies' form. PoB's texts say nothing of the
    versions patch 1.0.1 added ("Added Verisium Upgrades to the following Unique Weapons: Redbeak, Bluetongue, Greentusk, Edge of
    Confluence, Winter's Bite, Seske's Spoon, Viper's Pledge, Ancestral Arbalest"), of those of the uniques that 1.0 added or
    changed, of the quarterstaves', and of the second step of nine weapons (Runeforged, then Runemastered). Source: the recipes
    (runeforging_10.json, poe2db 31 Dec); the base rows are the game's (27643583), and poe.ninja lists copies of them.
    The text is the plain one on the new base; its implicit lines: the new base's own, then the plain ones (the note above)."""
    if not in_recipes_10():
        return []
    from builder.search.items10 import _ledger_standins_10, export_implicit_10

    out = []
    for (name, to), _made in recipes()[0].items():
        if name != ascii_name(unique["name"]) or to in have or to not in base_names or not to.startswith(UPGRADED):
            continue
        lines = _plain_text(unique["raw"], base_names)
        base_at = 2 if lines[0].startswith("Rarity:") else 1
        lines[base_at] = to
        at, count = _implicit_block(lines)
        if at < 0:  # (no "Implicits:" line: after the header, before the first modifier)
            at = base_at + 1
            while at < len(lines) and HEADER.match(lines[at]):
                at += 1
            lines.insert(at, "Implicits: 0")
        old = lines[at + 1:at + 1 + count]
        text = [l for l in (export_implicit_10(to)[1] or _own_lines(to)).split("\n") if l.strip()]
        joined = " ".join(text)  # (one line of the game's that PoB's base breaks in two: the unique's text has it whole)
        new = [] if joined and _shape(joined) in {_shape(l) for l in old} else [
            x for l in text if not l.startswith("Grants Skill") for x in _ledger_standins_10(l).split("\n")]
        shapes = {_shape(l) for l in new}
        old = [l for l in old if _shape(l) not in shapes]
        new = [("{range:0.5}" if "(" in l else "") + l for l in new]
        lines[at:at + 1 + count] = [f"Implicits: {len(new) + len(old)}"] + new + old
        out.append({"version": to.split(" ", 1)[0], "index": 0, "base": to, "raw": "\n".join(lines)})
    return out


def _own_lines(base: str) -> str:
    """The own lines of an upgraded base that PoB lacks (preview/uniques.json "bases", "own_lines")."""
    from builder import preview

    return next((row.get("own_lines") or "" for row in preview.base_rows() if row["name"] == base), "")


def base_variant_copies(unique: dict, base_names: set[str]) -> list[dict]:
    """Each non-regular base version of a unique ({"name", "base", "raw"} as in uniques.json), as
    {"version": "Runeforged" / "Runemastered", "index": N, "base": its base name, "raw": the text with it selected}: PoB's own
    versions, then those that only the recipes tell of (recipe_copies, "index" 0). A version whose base neither PoB nor the
    preview's bases have is left out."""
    copies = []
    for index, label in enumerate(base_variants(unique["raw"]), start=1):
        if index == 1 or label == "Regular Base":
            continue
        base = variant_base(unique["raw"], index, base_names)
        if base is None:
            continue
        copies.append({"version": label, "index": index, "base": base, "raw": BEST_ROLL.sub(r"\1{range:0.5}", select(unique["raw"], index))})
    return copies + recipe_copies(unique, base_names, {c["base"] for c in copies})


# --- H4-4 (COV33): one copy per base row where a Runemastered base has rows that differ -------------------------------
# PoB keeps one row per base name (Data/Bases: one key per name, the last row wins), and the game has more than one for
# 3 names a unique sits on (4 in build 26650308: Keeper of the Arc's Spiritbone Crown, COV40). Game files (BaseItemTypes + ArmourTypes + Implicit_Mods, build 26476662) give each row; poe2db's
# "Unique Runeforging" recipes (15 Nov; each recipe's result names its row) give which rows the anvil makes for which
# unique, all at one cost: the anvil gives one of them at random (FIX1, U329: ANVIL_VERSIONS below). Grasping Mail's 4 rows are rare-able bases, no
# unique's (COV32 section 7). A row is scored as PoB's kept row plus "LedgerMod:<Defence> BASE <row - kept>" lines (PoB's
# Item.lua calcLocal adds an item's untagged Armour / Evasion / EnergyShield / Ward BASE mod to its own base, before its
# % increases) and the row's own implicit in place of the kept row's.
ROWS = {
    # Svalinn: all 4 rows have a recipe. PoB keeps row 4 (Ar 162 / Ward 35, "Mana before Life").
    "Svalinn": {
        "base": "Runemastered Crucible Tower Shield",
        "kept": {"Armour": 162, "Ward": 35}, "kept_implicit": "of Damage is taken from Mana before Life",
        "rows": [
            {"row": "Runic Ward 250", "id": "FourShieldStr9VerisiumUnique1", "defences": {"Ward": 250}, "implicits": []},
            {"row": "Armour 100, Runic Ward 100", "id": "FourShieldStr9VerisiumUnique2",
             "defences": {"Armour": 100, "Ward": 100},
             "implicits": ["{range:0.5}Recover (15-25) Runic Ward when you Block"]},  # SvalinnVerisiumImplicitRunicWardOnBlock1
            {"row": "Evasion 148, Runic Ward 35", "id": "FourShieldStr9VerisiumUnique3",
             "defences": {"Evasion": 148, "Ward": 35}, "implicits": []},
            {"row": "Armour 162, Runic Ward 35", "id": "FourShieldStr9VerisiumUnique4", "kept": True},
        ],
    },
    # Eyes of the Runefather: recipes make rows 1 (Ar 203), 2 (ES 135) and 3 (a Buckler: Evasion 148). PoB keeps row 4
    # (Ar 112 / Ev 102), which no recipe makes (poe2db's 3 recipes' results; how it is obtained now: UNVERIFIED), so it
    # is priced from its poe.ninja line only. Row 3 is a Buckler (ItemClass 94, not a Shield; 0.5.2: "only the version
    # with Parry" is a Buckler): PoB scores this base as a Shield with Raise Shield, not a Buckler with Parry, so it is
    # not offered (an UNDERCOUNT for a build that wants the Evasion Buckler, named).
    "Eyes of the Runefather": {
        "base": "Runemastered Venerable Defender",
        "kept": {"Armour": 112, "Evasion": 102, "Ward": 53}, "kept_anvil": False,
        "rows": [
            {"row": "Armour 203", "id": "FourShieldStrDexUnique1VerisiumUnique1",
             "defences": {"Armour": 203, "Ward": 53}, "implicits": []},
            {"row": "Energy Shield 135", "id": "FourShieldStrDexUnique1VerisiumUnique2",
             "defences": {"EnergyShield": 135, "Ward": 53}, "implicits": []},
            {"row": "Armour 112, Evasion 102", "id": "FourShieldStrDexUnique1VerisiumUnique4", "kept": True},
        ],
    },
    # The Unleashed: recipes make rows 1, 2 and 3; PoB keeps row 3 (Ar 164 / ES 45 / Ward 301, Geofri's Sanctuary's too).
    "The Unleashed": {
        "base": "Runemastered Revered Vestments",
        "kept": {"Armour": 164, "EnergyShield": 45, "Ward": 301},
        "rows": [
            {"row": "Arcane Surge", "id": "FourBodyStrInt11VerisiumUnique1",
             "defences": {"Armour": 232, "EnergyShield": 64, "Ward": 86},
             "implicits": ["{range:0.5}(30-50)% increased effect of Arcane Surge on you"]},  # ...ArcaneSurgeEffect1
            {"row": "Energy Shield Recharge", "id": "FourBodyStrInt11VerisiumUnique2",
             "defences": {"Armour": 199, "EnergyShield": 88, "Ward": 86},
             # TheUnleashedVerisiumImplicitBypassEnergyShield1 (0.5.1: "now grants 10-15% increased Energy Shield
             # Recharge Rate")
             "implicits": ["{range:0.5}(10-15)% increased Energy Shield Recharge Rate"]},
            {"row": "Runic Ward 301", "id": "FourBodyStrInt11VerisiumUnique3", "kept": True},
        ],
    },
    # Keeper of the Arc (COV40, the manager 23:00): game build 26650308 has three Runemastered Spiritbone Crown rows
    # (BaseItemTypes FourHelmetStrInt6VerisiumUnique1-3, ArmourTypes all Ar 116 / ES 32 / Ward 113), each with its own
    # implicits (KeeperOfTheArcVerisiumImplicit3Sockets1; ...WardRegen1 + ...IntelligenceRequirement1 +
    # ...UnaffectedbyCurses1; ...VerisiumCharges1); poe2db "Unique Runeforging /3": the three, one cost (25 Exceptional
    # Verisium + Olroth's Crest of the Sun). PoB keeps row 3 (Data/Bases helmet.lua: three keys of one name, the last wins).
    "Keeper of the Arc": {
        "base": "Runemastered Spiritbone Crown",
        "kept": {"Armour": 116, "EnergyShield": 32, "Ward": 113},
        "kept_implicit": "Every 5 seconds, gain a Verisium Infusion",
        "rows": [
            {"row": "Has 3 Sockets", "id": "FourHelmetStrInt6VerisiumUnique1",
             "defences": {"Armour": 116, "EnergyShield": 32, "Ward": 113},
             "implicits": ["Has 3 Sockets"]},  # KeeperOfTheArcVerisiumImplicit3Sockets1 (local_has_X_sockets 3)
            {"row": "Curses and Runic Ward", "id": "FourHelmetStrInt6VerisiumUnique2",
             "defences": {"Armour": 116, "EnergyShield": 32, "Ward": 113},
             "implicits": ["+250 Intelligence Requirement", "100% reduced Duration of Curses on you",
                           "{range:0.5}(25-50)% increased Runic Ward Regeneration Rate"]},
            {"row": "Verisium Infusion", "id": "FourHelmetStrInt6VerisiumUnique3", "kept": True},
        ],
    },
    # (FIX2, U339; FIX1's open point, an UNDERCOUNT for a build that wants another version) The belt's four rows, the amulet's three
    # and the wand's three (BaseItemTypes 27643583, "...VerisiumUnique<n>", each row's own Implicit_Mods; poe2db's Unique
    # Runeforging lists as many results: ANVIL_VERSIONS). Path of Building keeps the last row of each name, so the other seven
    # weren't offered. The lines are the game's words for those mods' stats (stat_descriptions.csd), which PoB's ModCache reads but
    # for the Overflow line (recovery.start_overflow reads that one). No base defence or damage differs between the rows.
    "Waistgate": {
        "base": "Runemastered Heavy Belt", "kept": {}, "kept_implicit": "charges per Second",
        "rows": [
            {"row": "Life Flasks recover Runic Ward", "id": "FourBelt9VerisiumUnique1", "defences": {},
             # WaistgateVerisiumImplicitLifeFlaskToRunicWard1
             "implicits": ["{range:0.5}(15-25)% Life Recovery from Flasks also applies to Runic Ward"]},
            {"row": "Runic Ward Regeneration", "id": "FourBelt9VerisiumUnique2", "defences": {},
             "implicits": ["{range:0.5}(20-40)% increased Runic Ward Regeneration Rate"]},  # ...RunicWardRegeneration1
            {"row": "Runic Ward Overflow", "id": "FourBelt9VerisiumUnique3", "defences": {},
             "implicits": ["Runic Ward recovery can Overflow maximum Runic Ward"]},  # ...RunicWardCanOverflow1
            {"row": "Flask charges", "id": "FourBelt9VerisiumUnique4", "kept": True},
        ],
    },
    "Eventide Petals": {
        "base": "Runemastered Veridical Chain", "kept": {}, "kept_implicit": "increased maximum Runic Ward",
        "rows": [
            {"row": "Maximum Cold Resistance", "id": "FourAmuletUnique1VerisiumUnique1", "defences": {},
             # AmuletImplicitRunicWard1, EventidePetalsVerisiumImplicitMaxColdRes1
             "implicits": ["{range:0.5}+(30-40) to maximum Runic Ward", "{range:0.5}+(2-3)% to Maximum Cold Resistance"]},
            {"row": "Cold Skill levels", "id": "FourAmuletUnique1VerisiumUnique2", "defences": {},
             "implicits": ["{range:0.5}+(30-40) to maximum Runic Ward", "{range:0.5}+(1-2) to Level of all Cold Skills"]},
            {"row": "Maximum Runic Ward", "id": "FourAmuletUnique1VerisiumUnique3", "kept": True},
        ],
    },
    "Runeseeker's Call": {
        "base": "Runemastered Runic Fork", "kept": {}, "kept_implicit": "+300 to maximum Runic Ward",
        "rows": [
            {"row": "Additional Projectiles", "id": "FourWandUnique2VerisiumUnique1", "defences": {},
             # RuneseekersCallVerisiumImplicitChanceForTwoProjectiles1
             "implicits": ["{range:0.5}(30-50)% chance for Spell Skills to fire 2 additional Projectiles"]},
            {"row": "Mana Regeneration", "id": "FourWandUnique2VerisiumUnique2", "defences": {},
             "implicits": ["{range:0.5}(30-50)% increased Mana Regeneration Rate"]},  # ...ManaRegen1
            {"row": "Runic Ward 300", "id": "FourWandUnique2VerisiumUnique3", "kept": True},
        ],
    },
}
DEFENCES = ("Armour", "Evasion", "EnergyShield", "Ward")


def _row_raw(raw: str, spec: dict, row: dict) -> str:
    """The copy's text on `row`: the kept row's implicit swapped for the row's, and the defence differences as lines."""
    lines = raw.split("\n")
    out, count_at = [], None
    for line in lines:
        if spec.get("kept_implicit") and spec["kept_implicit"] in line:
            continue
        out.append(line)
        if line.startswith("Implicits: "):
            count_at = len(out) - 1
    if count_at is None:
        raise ValueError("no Implicits line")
    count = int(out[count_at].split(":")[1]) - (len(lines) - len(out)) + len(row["implicits"])
    out[count_at] = f"Implicits: {count}"
    out[count_at + 1:count_at + 1] = row["implicits"]
    kept = spec["kept"]
    for d in DEFENCES:
        delta = row["defences"].get(d, 0) - kept.get(d, 0)
        if delta:
            out.append(f"LedgerMod:{d} BASE {delta}")
    return "\n".join(out)


# (FIX2, U348's search, 31 Dec 2026, an UNDERCOUNT) two armour bases with a row for each of two uniques, of which PoB's 1.0 data
# keeps the last: Bristleboar's copy was scored on The Wanderer's row (Runic Ward 65, no Evasion) and Hand of Wisdom and Action's
# on Dreamer's Benediction's. {unique: its own row}; the other two uniques' rows are the kept ones (poe2db's Runeforging page
# links each recipe to its row, 31 Dec; the numbers: ArmourTypes 27643583).
OWN_ROWS_10 = {
    "Bristleboar": {"base": "Runemastered Leather Vest", "kept": {"Ward": 65}, "own": {"Evasion": 82, "Ward": 165}},
    "Hand of Wisdom and Action": {"base": "Runemastered Spiral Wraps", "kept": {"Evasion": 6, "EnergyShield": 2, "Ward": 98},
                                  "own": {"Evasion": 38, "EnergyShield": 12, "Ward": 67}},
}


def row_copies(unique_name: str, copy: dict) -> list[dict]:
    """The copy once per base row (ROWS), each with "row", "row_id" and "anvil" (a recipe makes it); a copy whose base PoB keeps
    another unique's row of, on its own row (OWN_ROWS_10); other copies as they are, with anvil True."""
    own = OWN_ROWS_10.get(unique_name)
    if own is not None and copy["base"] == own["base"] and in_recipes_10():
        return [dict(copy, anvil=True, raw=_row_raw(copy["raw"], own, {"defences": own["own"], "implicits": []}))]
    spec = ROWS.get(unique_name)
    if spec is None or copy["base"] != spec["base"]:
        return [dict(copy, anvil=True)]
    out = []
    for row in spec["rows"]:
        if row.get("kept"):
            out.append(dict(copy, row=row["row"], row_id=row["id"], anvil=spec.get("kept_anvil", True)))
        else:
            out.append(dict(copy, row=row["row"], row_id=row["id"], anvil=True, raw=_row_raw(copy["raw"], spec, row)))
    return out


# --- (ITEMS24, 17 Dec 2026) one copy per WEAPON row the unique's recipes make ------------------------------------------
# The 1.0 game holds 8 weapon base names as several rows (weapon_bases_10.json "variants", by BaseItemTypes id; ITEMS23
# ba16c1722), six of them upgraded copies of offered uniques (items10.WEAPON_ROW_COPIES_10). PoB keeps the LAST row per
# name, so before this every such copy was scored on that row: Mjolner's Lightning 85-403 + (40-60)% increased Lightning
# row, Twisted Empyrean's Physical 138-288 row, Serle's Grit's 98-163 row, Duality's 15% crit row etc. were never offered
# (an UNDERCOUNT), and Olrovasara's copy was scored on Mjolner's row (left out by ITEMS23). Now each row the unique's
# recipe makes (its "recipe_unique", poe2db 17 Dec) is its own copy: the kept row as it is; any other row with
# "LedgerWeaponBase:<Field> <value>" lines carrying the WHOLE row (the bridge's installLedgerWeaponBase gives the item its
# own copy of the base with that row: damage, crit, attack rate, range), and the kept row's implicit lines swapped for
# the row's. The player can't pick the row (ANVIL_VERSIONS).
WEAPON_FIELDS = ("AttackRateBase", "CritChanceBase", "Range")

# (FIX1, U329, prices too LOW) HOW MANY VERSIONS THE ANVIL MAY GIVE. For these uniques poe2db lists several results of one
# recipe (one input, one cost), and until now each version was priced as if the player picked it. The anvil gives one of them
# AT RANDOM (seen in game, 30 Dec 2026; poe2wiki, Runeforging: "selected randomly"). So making a wanted one takes as many tries
# as there are versions, each a plain copy of the unique and the materials: no recipe takes a finished copy of these back
# (checked: runeforging_10.json, poe2db's 343 unique recipes of 31 Dec 2026: the inputs that are upgraded bases already are
# Quill Rain's, Geofri's Sanctuary's, Horror's Flight's and the Runeforged step of 11 others, none of them here).
# LOW: even odds (the game's files hold none: checked, BaseItemTypes and the tables that name its rows, 27643583); and the
# copies you didn't want may sell, which isn't counted.
# The counts: the game's rows "...VerisiumUnique<n>" of that base (BaseItemTypes 27643583) that the unique's own recipe makes
# (Torment Club's six are Olrovasara's and Mjolner's three each; Venerable Defender's fourth has no recipe). All 13 are the
# uniques for which poe2db's page of 31 Dec lists more than one result. Two rows but one result each, so not here: OWN_ROWS_10's
# two bases, and the Runeforged Shortsword and Arced Blade (weapon_bases_10.json "recipe_unique").
ANVIL_VERSIONS = {
    ("Agnar", "Runemastered Vampiric Longsword"): 4, ("Duality", "Runemastered Warding Quarterstaff"): 3,
    ("Eventide Petals", "Runemastered Veridical Chain"): 3, ("Eyes of the Runefather", "Runemastered Venerable Defender"): 3,
    ("Keeper of the Arc", "Runemastered Spiritbone Crown"): 3, ("Mjolner", "Runemastered Torment Club"): 3,
    ("Olrovasara", "Runemastered Torment Club"): 3, ("Runeseeker's Call", "Runemastered Runic Fork"): 3,
    ("Serle's Grit", "Runeforged Kalguuran Forgehammer"): 4, ("Svalinn", "Runemastered Crucible Tower Shield"): 4,
    ("The Unleashed", "Runemastered Revered Vestments"): 3, ("Twisted Empyrean", "Runemastered Aberrant Sledge"): 4,
    ("Waistgate", "Runemastered Heavy Belt"): 4,
}
VERSIONS_NOTE = "the Verisium Anvil gives one of its {n} versions at random, so a wanted one takes about {n} tries (even odds: LOW)"
# Quill Rain's two rows are no draw but two steps: Shortbow -> Runeforged Shortbow (Verisium x200 + Medved's Crest), and that
# one -> Runeforged Shortbow again (Exceptional Verisium x5 + Uhtred's Crest). That the second step makes the stronger row
# (2b: Physical 44-81, 1.4 APS, the Fork line; 2a: 30-56, 1.25) is MEDIUM: the ids' order. {row id: the step that makes it}.
ANVIL_STEPS = {"FourBowVerisium2b": 2}


def with_versions(unique_name: str, copy: dict) -> dict:
    """The copy with "versions" (how many the anvil may give instead, ANVIL_VERSIONS) or "step" (ANVIL_STEPS), and the
    "price_note" that says so; as it is where one recipe gives one result, or no recipe makes it."""
    if copy.get("row_id") in ANVIL_STEPS:
        return dict(copy, step=ANVIL_STEPS[copy["row_id"]])
    n = ANVIL_VERSIONS.get((ascii_name(unique_name), copy["base"]), 1) if copy.get("anvil", True) else 1
    if n == 1:
        return copy
    note = VERSIONS_NOTE.format(n=n)
    if not copy.get("row"):  # (one copy offered, on the row PoB keeps: say which version it is, by its own implicit lines)
        own = [m.group(2) for m in map(TAGGED.match, copy["raw"].split("\n"))
               if f"{{base:{copy['index']}}}" in m.group(1) and m.group(2) != copy["base"]]
        note = (f"this is the version with \"{' / '.join(own)}\"; " if own else "") + note
    return dict(copy, versions=n, price_note=note)


def _implicit_lines(row: dict) -> list[str]:
    text = (row.get("implicit") or "").replace("\\n", "\n")
    return [l.strip() for l in text.split("\n") if l.strip()]


def _bare(line: str) -> str:
    return TAGGED.match(line).group(2).strip()


def weapon_row_label(row: dict) -> str:
    """A row's short name for the offer: its base damage (and crit / speed), then its implicit lines."""
    parts = []
    for key, value in row.items():
        if key.endswith("Min") and value:
            kind = key[:-3]
            parts.append(f"{kind} {value}-{row.get(kind + 'Max')}")
    parts.append(f"crit {row.get('CritChanceBase')}%, {row.get('AttackRateBase')} APS")
    return "; ".join([", ".join(parts)] + _implicit_lines(row))


def _weapon_row_raw(raw: str, kept: dict, row: dict) -> str:
    """The copy's text on `row` (not PoB's kept row): the kept row's implicit lines the row lacks removed, the row's own
    added, and the whole row as LedgerWeaponBase lines."""
    kept_lines, row_lines = _implicit_lines(kept), _implicit_lines(row)
    drop = {l for l in kept_lines if l not in row_lines}
    add = [l for l in row_lines if l not in kept_lines]
    lines = raw.split("\n")
    out, count_at = [], None
    for line in lines:
        if line.startswith("Implicits: "):
            count_at = len(out)
        elif count_at is not None and _bare(line) in drop:
            drop.discard(_bare(line))
            continue
        out.append(line)
    if count_at is None:
        raise ValueError("no Implicits line")
    count = int(out[count_at].split(":")[1]) - (len(lines) - len(out)) + len(add)
    out[count_at] = f"Implicits: {count}"
    out[count_at + 1:count_at + 1] = [("{range:0.5}" if "(" in l else "") + l for l in add]
    for key, value in row.items():
        if key in WEAPON_FIELDS or key.endswith(("Min", "Max")):
            out.append(f"LedgerWeaponBase:{key} {value:g}" if isinstance(value, float) else
                       f"LedgerWeaponBase:{key} {value}")
    return "\n".join(out)


def weapon_row_copies(unique_name: str, copy: dict) -> list[dict] | None:
    """(ITEMS24) The copy once per weapon row its unique's recipes make (weapon_bases_10.json "variants"), each with
    "row", "row_id" and "anvil" True; None when the copy's base is a one-row name (or under 0.5)."""
    from builder import rules10
    from builder.search.items10 import overlay_row_fix_10, weapon_rows_10

    rows = weapon_rows_10(copy["base"]) if rules10.on() else {}
    if not rows:
        fix = overlay_row_fix_10(copy["base"])  # (ITEMS26: PoB's overlay row is wrong: the game's row on the copy)
        if fix is None:
            return None
        return [dict(copy, raw=_weapon_row_raw(copy["raw"], fix, fix), row=weapon_row_label(fix))]
    kept_id, kept = list(rows.items())[-1]
    if not any(r.get("recipe_unique") for r in rows.values()):
        return None  # (no row names its recipe's unique: the copy as it is, on PoB's kept row)
    out = []  # (rows only other uniques' recipes make: no copy, as kept_row_is_its_own_10 did)
    for row_id, row in rows.items():
        if row.get("recipe_unique") != unique_name:
            continue
        raw = copy["raw"] if row_id == kept_id else _weapon_row_raw(copy["raw"], kept, row)
        out.append(dict(copy, row=weapon_row_label(row), row_id=row_id, anvil=True, raw=raw))
    if len(out) == 1:  # (FIX2: the base's other rows are other uniques': Redbeak's and Bluetongue's Runeforged Shortsword)
        del out[0]["row"]
    return out


def offered_copies(unique: dict, base_names: set[str]) -> list[dict]:
    """Every copy the search may offer: base_variant_copies, split per base row where the rows differ (ROWS, and
    weapon_row_copies for the 1.0 game's multi-row weapon bases: each row the unique's own recipes make, ITEMS24), each with
    what making that very version takes (with_versions)."""
    out = []
    for c in base_variant_copies(unique, base_names):
        weapon = weapon_row_copies(unique["name"], c)
        for x in weapon if weapon is not None else row_copies(unique["name"], c):
            # (the old base's own line last, so that a row's own line of the same kind isn't counted twice)
            x["raw"] = keeps_plain_lines(x["raw"], x["index"])
            out.append(with_versions(unique["name"], x))
    return out


# --- What a copy costs (COV33; the manager, 15 Nov: "no price, no offer") -------------------------------------------
# Two routes, the cheaper one wins, both shown:
#  - market: poe.ninja lists the upgraded versions on their own (baseType "Runemastered Crucible Tower Shield" ...; 260
#    uniques in the 25 Oct cache), so a copy has a plain poe.ninja price when anyone lists it;
#  - craft: the unique on the recipe's input base (its own poe.ninja line) + the Verisium Anvil recipe's materials at
#    poe.ninja's exchange prices (Verisium, Exceptional Verisium and the four Kalguuran Crests are all on its "Verisium"
#    exchange). A recipe with one result costs that once; one with several, once per version it may give (ANVIL_VERSIONS;
#    FIX1: 0.5.2's "the Verisium Anvil would not preview the effects of Augments" says nothing of seeing the version first).
# Recipes: builder/data/runeforging.json (poe2db "Unique Runeforging" and "Runeforging", 15 Nov). A unique's own recipe
# is used where poe2db has one; otherwise the base's plain Runeforging recipe (Verisium only), which the game applies to
# unique armours too (0.5.0: "Unique Armours above level 55 can still be Runeforged to modify their defences to include
# Runic Ward"; poe.ninja lists Runeforged copies of low-level unique armours too, e.g. Blackbraid on a Runeforged Fur
# Plate). That a unique pays the plain base's Verisium amount is MEDIUM (poe2db lists the recipe by base; a guide says the
# cost depends on the base alone, playnews.gg "Rune Save"; no source on uniques). No route = no price = not offered.

RUNEFORGING = Path(__file__).resolve().parents[1] / "data" / "runeforging.json"
# (FIX2, 31 Dec 2026) 1.0's recipes, with 1.0's base names (poe2db, 31 Dec; tools/refetch_poe2db_tables.py): 343 for uniques
# against 309, some moved to other bases, five dearer (Ab Aeterno: Verisium 540 -> 5,500), 83 more bases.
RUNEFORGING_10 = RUNEFORGING.with_name("runeforging_10.json")
UPGRADED = ("Runeforged ", "Runemastered ")


def ascii_name(name: str) -> str:
    """poe2db writes "Mjölner", PoB "Mjolner": compare names without accents."""
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()


def recipes() -> tuple[dict, dict]:
    """({(unique, result base): [recipe, ...]}, {result base: [recipe, ...]}): 1.0's (runeforging_10.json) under the 1.0 rules
    with PoB's 1.0 data, else 0.5's (runeforging.json)."""
    return _recipes(in_recipes_10())


def in_recipes_10() -> bool:
    """Whether 1.0's recipes and base names are in use (the 1.0 rules with PoB's 1.0 data)."""
    from builder import renames10

    return renames10.base_names_10()


@lru_cache(maxsize=2)
def _recipes(names_10: bool) -> tuple[dict, dict]:
    doc = json.loads((RUNEFORGING_10 if names_10 else RUNEFORGING).read_text(encoding="utf-8"))
    unique: dict = {}
    from builder.search.items10 import UNIQUE_NAMES_10

    # (ITEMS5) an item renamed in 1.0 is found under both names: 0.5's list and Path of Building's builds have the old one (Horns of
    # Bynden, The Dancing Mirage), 1.0's list the new one (Horns of Brynden, Vow of Naoma)
    other = {**UNIQUE_NAMES_10, **{new: old for old, new in UNIQUE_NAMES_10.items()}}
    for r in doc["unique_recipes"]:
        unique.setdefault((ascii_name(r["unique"]), r["to"]), []).append(r)
        if r["unique"] in other:
            unique.setdefault((ascii_name(other[r["unique"]]), r["to"]), []).append(r)
    base: dict = {}
    for r in doc["base_recipes"]:
        base.setdefault(r["to"], []).append(r)
    return unique, base


def market_price(table, unique: str, base: str):
    """poe.ninja's most-listed uncorrupted line for this unique on this exact base, or None."""
    lines = [p for p in (named(table.uniques, unique) or []) if p.base == base and not p.corrupted]  # (Mjölner's too: U331)
    return max(lines, key=lambda p: p.listings or 0, default=None)


def materials_price(table, materials: dict) -> tuple[float | None, list[str]]:
    """The materials at poe.ninja's exchange prices (None if any has no price), and their text."""
    total, text = 0.0, []
    for name, n in materials.items():
        p = table.item(name)
        if p is None or p.divine is None:
            return None, [f"{name} x{n}: no poe.ninja price"]
        total += p.divine * n
        text.append(f"{name} x{n} ({p.divine * n:.3g} div)")
    return total, text


def copy_price(table, unique: str, base: str, _seen: frozenset = frozenset(), anvil: bool = True,
               row: str | None = None, versions: int = 1, step: int = 1) -> dict | None:
    """What the unique on `base` (a Runeforged / Runemastered base, or its plain base) costs:
    {"divine", "listings", "confidence", "how", "market", "craft"} or None when neither route has a price.
    anvil=False: no recipe makes this copy (a row_copies row), so its poe.ninja line is its only price. row: the base
    row (row_copies); poe.ninja lists a base name once, so its price is for any row of it (said in "how"). versions, step
    (FIX1, U329; with_versions): making it takes `versions` tries, or `step` recipes in a row on the same base."""
    market = market_price(table, unique, base)
    best = None
    if market is not None:
        any_row = f"; the price is for any row of {base}: check it's the {row} one" if row else ""
        best = {"divine": market.divine, "listings": market.listings, "confidence": market.confidence,
                "how": f"poe.ninja: {unique} on {base} ({market.listings} listed{any_row})"}
    craft = None
    if anvil and base.startswith(UPGRADED) and base not in _seen:
        by_unique, by_base = recipes()
        options = by_unique.get((ascii_name(unique), base)) or by_base.get(base) or []
        again = [materials_price(table, r["materials"]) for r in options if r["from"] == base][:step - 1]
        if len(again) < step - 1 or any(cost is None for cost, _ in again):
            options = []  # (a later step without a recipe or a price: no route)
        for r in options:
            if r["from"] == base or r["from"] in _seen:
                continue  # poe2db shows Geofri's Sanctuary's recipe from its own Runemastered base: no route from it
            source = copy_price(table, unique, r["from"], _seen | {base})
            cost, text = materials_price(table, r["materials"])
            if source is None or cost is None:
                continue
            kind = "its own anvil recipe" if "unique" in r else "the base's Runeforging recipe (MEDIUM: priced as the base)"
            how = f"{source['how']} + {kind}: " + ", ".join(text) + "".join(", then again: " + ", ".join(t) for _, t in again)
            option = {"divine": (source["divine"] + cost + sum(c for c, _ in again)) * versions, "listings": source["listings"],
                      "confidence": "low" if versions > 1 else source["confidence"],
                      "how": f"about {versions} tries, each {how}" if versions > 1 else how}
            if craft is None or option["divine"] < craft["divine"]:
                craft = option
    if craft is not None and (best is None or craft["divine"] < best["divine"]):
        best = dict(craft)
    if best is None:
        return None
    if versions > 1 and best["how"].startswith("poe.ninja: ") and market is not None:  # (what such a listing may turn out to be)
        best["confidence"] = "low"
        best["how"] += (f"; that list mixes its {versions} versions, so the wanted one may ask more" + (
            "" if craft is None else f", at most about the {craft['divine']:.3g} div it takes to make it"))
    best["market"] = None if market is None else round(market.divine, 4)
    best["craft"] = None if craft is None else round(craft["divine"], 4)
    return best
