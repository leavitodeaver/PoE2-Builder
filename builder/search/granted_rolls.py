"""The level of a skill a unique grants ("Grants Skill: Level (1-20) Thundergod's Wrath"), priced per level from the
official trade site (the user, 8 Nov 2026: "Needed roll, trade-priced").

Which uniques: every unique in PoB's export (data/pob-*/uniques.json) with a "Grants Skill: Level (a-b)" line, 62 in
build bb52d6b368, all (1-20). The game files back the list's skills, not its levels: ModGrantedSkills (65 mods) names
each unique's granted skill, but no exported table (55 of the schema's 1,550, ItemInherentSkills and Mods' stat and
GrantedEffectsPerLevel columns searched) holds a level or a range for them, and poe2db shows ONE level per unique
(Mjolner 15, Forgotten Warden 16, Svalinn 14: the level of a gem of the unique's level requirement): one copy's roll,
never a fixed level (THE USER 8 / 17 Dec; ROLLCHECK1).

What sets it: the item's level, not a free roll (trade listings, 10 Nov 2026, Forbidden Rites): Mjolner at item level
79-81 grants level 18, at 82 and 84 level 19; every level-20 copy of 21 listed was corrupted (a Vaal implicit), asking
40-165 div against 1 chaos for level 18 or 19. So the cheapest copy is often a high level, and PoB's middle roll (11)
undercounts: once priced, the search offers each level the trade site sells at that level's price, and keeps the
middle roll, labelled, only until then.
Item level sets it only loosely (trade, 11 Nov 2026, ten cheapest copies each): Svalinn 18 at item level 81, 19 at 82;
Choir of the Storm 18 at 81, 19 at 84; Lifesprig 13 at 54, 14 at 65-67, 15 at 67-68, 16 at 68, 17 at 76, 18 at 79-81;
The Searing Touch 13 at 53, 16 at 73, 17 or 19 at 78, 18 or 19 at 81-82. So copies of one item level can differ by one
or two levels; it is bought by the listed level, never inferred from the item level.

Until a unique's levels are priced, the build assumes the top roll, TOP_LEVEL 20 (THE USER's confirmed fact, 8 Dec
2026: "all items can roll up to level 20": price and model the level-20 roll; the manager's ruling 09 Dec 00:16, COV75:
every item-granted skill on a unique, 0.5 and 1.0 alike, SSF too, and above the single levels the sources show: The
Auspex's 15 (KNOWN_LEVELS), The Master's Reach's 15). It replaces the 11 Nov "typical endgame drop level" 18
(ENDGAME_LEVEL, kept for a generated rare's item-level skill only, gear.variant_options) and SSF's middle roll 11.
MEDIUM confidence, with an asterisk; the price meanwhile is poe.ninja's cheapest copy of any level.

A level the character can't use isn't counted: PoB scores an item-granted skill at the highest level, up to the
item's, whose character-level and attribute requirements the character meets (CalcSetup 2166-2178,
getGrantedSkillLevel), the game's rule since 0.5.4 ("Unique Items that grant Skills now use the lowest level of the
Skill that you meet the requirements of when equipped, scaling up to the maximum described level on the item"), and
for every item, rares too (the user, 14 Nov 2026, in-game: "Yes, same as uniques"). Probe POE2T2504 (COV31): a
"Level 20" line scores at 14 on a level-60 character with 165 Int. So a priced level 19 or 20 copy only scores above an
18 for a character that meets it (level 84 / 90, gem levels 19 / 20); below that it costs more for the same score.
Whether attributes count is PoB's reading (the note's example is character level only; UNVERIFIED).

A unique granting two skills at rolled levels (Dusk Vigil's Firebolt and Ember Fusillade, Earthbound) is priced by its
first one's level; the others are ASSUMED to follow the same item level, so they get the same level.
"""

from __future__ import annotations

import re

from builder.search import models

# The label a priced level is kept under in builder/data/unique_versions.py and carried as ItemOption.variants
LABEL = re.compile(r"^Grants Skill: Level (\d+)\+ (.+)$")
LISTED_LEVEL = r"Level (\d+) %s\s*$"
TOP_LEVEL = 20  # the top roll every item-granted skill can reach (THE USER, 8 Dec), assumed until its levels are priced
ENDGAME_LEVEL = 18  # a generated rare's item-level ~80 skill (rares.INHERENT_SKILL_LEVELS), gear.variant_options' trials
# The single levels the sources show (one copy each, not fixed), a record only since 09 Dec 2026: the user's fact outranks research (the manager,
# 09 Dec 00:16), so the build assumes TOP_LEVEL for these too (RE-CHECK at 1.0: scratch/manager/r10/recheck/COV75.md).
# The Auspex's Mist Raven 15 (COV46; RESEARCH35 R35-7: poe2db's page and Fextralife "Grants Skill: Level 15 Mist Raven",
# requirement 65); The Master's Reach's Untether 15 (poe2db, 15 Nov 2026; its text now "Level (1-20)", tool_uniques.json).
# Trade copies of Mjolner, which poe2db also shows at 15, grant 18-19 at item level 79-84 (this module's note).
KNOWN_LEVELS = {"The Auspex": 15, "The Master's Reach": 15}


def assumed_level(name: str) -> int:
    """The granted level assumed for an unpriced copy of unique `name`: TOP_LEVEL, the level-20 roll (THE USER, 8 Dec;
    `name` is kept for the callers and a later per-unique ruling)."""
    return TOP_LEVEL


def rolled(raw: str) -> list[tuple[str, int, int]]:
    """(skill, low, high) for each 'Grants Skill: Level (low-high)' line with a range, in the text's order."""
    found = []
    for m in models.GRANTED_RANGE.finditer(raw):
        _, low, high, skill = models.granted_level(m)
        if low != high and skill not in {s for s, _, _ in found}:
            found.append((skill, low, high))
    return found


def label(level: int, skill: str) -> str:
    return f"Grants Skill: Level {level}+ {skill}"


def parse_label(variants) -> tuple[int, str] | None:
    """(level, skill) when a version's variants are a granted level (label()), else None."""
    if len(variants or ()) != 1:
        return None
    m = LABEL.match(variants[0])
    return (int(m.group(1)), m.group(2)) if m else None


def with_level(raw: str, level: int) -> str:
    """The unique's text with every rolled 'Grants Skill: Level (a-b)' line at `level` (clamped to its range), as a
    {range:} tag PoB loads (models.granted_level reads it back)."""
    def at(m: re.Match) -> str:
        low, high = int(m.group(2)), int(m.group(3))
        if low == high:
            return m.group(0)
        rank = (min(max(level, low), high) - low) / (high - low)
        line = m.group(0)
        at_text = line.index("Grants Skill:")
        # Every {range:} among the tags goes, not only a leading one: PoB keeps the LAST (models.granted_level), and a
        # base-variant copy's `{variant:2}{range:0.5}` kept the middle roll under ours (BUILDTEST1, bt01's The Covenant)
        tags = re.sub(r"\{range:[\d.]+\}", "", line[:at_text])
        return f"{{range:{rank:.4f}}}{tags}{line[at_text:]}"
    return models.GRANTED_RANGE.sub(at, raw)


def listed_level(item: dict, skill: str) -> int | None:
    """The granted level a trade listing's item shows for `skill` ("grantedSkills": [["Level 18 Thundergod's Wrath",
    25]]), or None."""
    pattern = re.compile(LISTED_LEVEL % re.escape(skill))
    for granted in item.get("grantedSkills") or []:
        for value in granted.get("values") or []:
            if m := pattern.search(str(value[0] if isinstance(value, (list, tuple)) else value)):
                return int(m.group(1))
    return None
