"""(ITEMS17; ITEMS16's design, the manager's OK of 16 Dec 03:00) Uniques that roll ONE of several optional lines: one
copy of the unique per line, each its own option, priced as the plain unique.

Serpent's Egg (Gold Amulet). 1.0's game data (27404403 Mods) has FIVE "Hatched" mods, UniqueHatchedSerpentsEgg
{Fire,Cold,Lightning,Chaos,Physical}GemLevel1, each "+(1-2) to Level of all <type> Spell Skills", all in ONE game
family (IncreaseSocketedGemLevel), so an Egg holds at most one of them (checked: Mods.Families; the one-per-family rule,
rares.GAME_FAMILY_GROUPS' evidence). poe.ninja (Conquerors 13 Dec, 581 listings) lists FOUR on Serpent's Egg as OPTIONAL
lines: Chaos (1-2), Cold (1-2), Lightning +1, Physical +1 (the listed rolls so far). The Fire one is on no listing, so by
the manager's 11 Dec ruling (live listings outrank the export) it is not offered: FIRE_EXPORT_ONLY, a labelled
UNVERIFIED row (0 of 581 listings; RE-CHECK: scratch/manager/r10/recheck/ITEMS.md). PoB's text (overlay
f8cdfed8) has none of them, so before this every Egg lacked its spell levels (an UNDERCOUNT for its spell builds), while
adding all four to one text would overcount (ITEMS16). The plain Egg stays offered too: "Hatched" and poe.ninja's
"optional" read as an Egg that can carry none (UNVERIFIED which share of Eggs are hatched).

Ranges: the live listings' (headline; Lightning / Physical have shown only +1) over the game data's (1-2) for all four
(the other reading, UNVERIFIED for Lightning / Physical: RE-CHECK as more Eggs are listed). Price: the plain unique's
(its variant lines aren't priced apart; a hatched Egg may cost more: LOW). Under POE2_RULES=0.5: none (a 1.0 item text).

(ITEMS19) A unique that rolls ONE of two line SETS (LINE_SWAPS_10): one copy per other set, made by swapping its lines in
the text (the copy names the set), priced as the plain unique. Byrnabas (Wide Belt): 1.0's game data (27404403 Mods) has
two variation mods in two families (6212, 6213), UniqueByrnabasLightningVariation1 (base_lightning_damage_resistance_%
30-40 + base_cannot_be_shocked) and UniqueByrnabasColdVariation1 (base_cold_damage_resistance_% 30-40 +
base_cannot_be_chilled); poe.ninja (Conquerors 13 Dec, 256 listings, one entry for both) lists all four lines as
optional: +(30-39)% Cold Resistance, +(30-40)% Lightning Resistance, Cannot be Shocked, Cannot be Chilled. PoB's text
(and the tool's) holds the Lightning set only, so the Cold copy was never offered (a defence gap: Cold res + Chill
immunity, no DPS line). Range: the game data's (30-40) (the live listings' (30-39) is the rolls seen so far; both
written). Every swap must hit, or no copy (a changed PoB text can't give a half-swapped item).
"""
from __future__ import annotations

from builder import rules10

LINE_VARIANTS_10: dict[str, tuple[tuple[str, str], ...]] = {
    "Serpent's Egg": (
        ("Hatched: Chaos Spell levels", "+(1-2) to Level of all Chaos Spell Skills"),
        ("Hatched: Cold Spell levels", "+(1-2) to Level of all Cold Spell Skills"),
        ("Hatched: Lightning Spell levels", "+1 to Level of all Lightning Spell Skills"),
        ("Hatched: Physical Spell levels", "+1 to Level of all Physical Spell Skills"),
    ),
}
# the export's fifth line, on no live listing (0 of 581): not offered (see above)
FIRE_EXPORT_ONLY = ("Hatched: Fire Spell levels", "+(1-2) to Level of all Fire Spell Skills")
PRICE_NOTE = "priced as the plain unique (its optional line isn't priced apart: LOW)"


# name -> ((version, ((text in a line, its replacement), ...)), ...): each a copy with every swap made in every line
# (AUDIT98 A67-362) The Cold copy's "Grants Skill: ... Storm Caster" is DROPPED: the 1.0 overlay has two gems named
# "Storm Caster" (SkillGemByrnabasTornadoCold / ...Lightning, Data/Gems.lua 22264 / 22291) and PoB's item-grant lookup
# (ModParser gemIdLookup, filled in sorted gem-id order) always lands on the Lightning one, so no item text reaches the
# Cold tornado. Kept, the Cold copy would score a Lightning tornado with the build's Lightning modifiers (an OVERCOUNT
# for a Lightning build); dropped, its Cold tornado is uncounted (an UNDERCOUNT, named in the copy's label): the
# cautious side. FOR MECH / the bridge: a way to grant ByrnabasTornadoCold by id would close it.
STORM_CASTER_COLD_GAP = "its Cold Storm Caster tornado NOT counted (PoB resolves the grant to the Lightning one: a GAP)"
# name -> ((version, ((text in a line, its replacement or None to drop the line), ...)), ...): each a copy with every
# swap made in every line holding it (a dropping swap is optional: a text without the line is fine)
LINE_SWAPS_10: dict[str, tuple[tuple[str, tuple[tuple[str, str | None], ...]], ...]] = {
    "Byrnabas": (
        (f"Cold variant: Cold Resistance, Cannot be Chilled; {STORM_CASTER_COLD_GAP}", (
            ("% to Lightning Resistance", "% to Cold Resistance"),
            ("Cannot be Shocked", "Cannot be Chilled"),
            ("Storm Caster", None))),
    ),
}


def swapped(raw: str, swaps: tuple[tuple[str, str | None], ...]) -> str | None:
    """`raw` with every swap made (in every line holding it; None drops the line), or None when a replacing swap finds
    no line."""
    lines = raw.split("\n")
    for old, new in swaps:
        hits = [i for i, line in enumerate(lines) if old in line]
        if not hits and new is not None:
            return None
        if new is None:
            lines = [line for i, line in enumerate(lines) if i not in hits]
            continue
        for i in hits:
            lines[i] = lines[i].replace(old, new)
    return "\n".join(lines)


def line_variant_copies(name: str, raw: str) -> list[dict]:
    """{"version", "raw"} per optional line of `name` (LINE_VARIANTS_10), the line added at the end of its text, and per
    other line set (LINE_SWAPS_10) a copy with its lines swapped in, under the 1.0 rules; [] otherwise, or where the text
    already holds the line / has no line to swap."""
    if not rules10.on():
        return []
    out = []
    for version, line in LINE_VARIANTS_10.get(name, ()):
        if line in raw:
            continue
        out.append({"version": version, "raw": raw.rstrip("\n") + "\n" + line + ("\n" if raw.endswith("\n") else "")})
    for version, swaps in LINE_SWAPS_10.get(name, ()):
        copy = swapped(raw, swaps)
        if copy is not None and copy != raw:
            out.append({"version": version, "raw": copy})
    return out
