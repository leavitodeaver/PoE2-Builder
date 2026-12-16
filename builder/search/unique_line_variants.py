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


def line_variant_copies(name: str, raw: str) -> list[dict]:
    """{"version", "raw"} per optional line of `name` (LINE_VARIANTS_10), the line added at the end of its text, under
    the 1.0 rules; [] otherwise, or where the text already holds the line."""
    if not rules10.on():
        return []
    out = []
    for version, line in LINE_VARIANTS_10.get(name, ()):
        if line in raw:
            continue
        out.append({"version": version, "raw": raw.rstrip("\n") + "\n" + line + ("\n" if raw.endswith("\n") else "")})
    return out
