"""(ITEMS22) The Conquerors of Wraeclast league's Bloodforged suffixes (Blood Nova on a Life Flask, Toxic Pustule on
Poison, the Moonbeam trigger, the belt Purities, +1 Charm Slot ...), offered on rares.

How they reach an item (game-27434897, 1.0.0c; checked: KeywordPopups 1124 Forgemark / 1125 Bloodmark, BaseItemTypes'
Bloodvials, Mods Domain 30; poe2db's Bloodvial pages): a Bloodvial "Applies a Bloodmark in place of a suffix modifier of
your choice" (Eldra: rare Armour / Belt; Komaki: rare Weapon / Quiver; Rithva: rare Amulet / Ring; minimum modifier level
65). "Bloodmarks behave identically to Forgemarks, but transform into exclusive Bloodforged Modifiers when the item is
Reforged. An item may only have a single Bloodmark." So an item carries one Bloodforged suffix at most, drawn from its
base's Bloodforged rows, and fractured. The draw's weights are all 1 (Mods SpawnWeight), so one try hits the wanted row
1 time in N (N: the base's rows, the untexted ones too); a miss can't be marked again (a Forgemark can't go on an item
with a Fractured modifier), so the route is repeat-until-hit on fresh rares.

Price: poe.ninja's exchange feed carries no Bloodvial and no Sanguar (Reforging) price (checked 16 Dec, ITEMS22), so the
craft is offered only where the price doesn't decide (no budget cap, or SSF) and labelled "price unknown": the item's
price is the plain rare's market price, a LOWER BOUND (budget_verdict warns on it).

PoB 1.0 has no Bloodforged rows (ModItem / ModItemExclusive: 0 Conquerors rows; checked ITEMS22), so a line PoB can't
parse scores 0. A row that grants a skill PoB knows (`pob_gems`) also carries "Grants Skill: Level 20 <gem>", a labelled
stand-in (ModGrantedSkills gives no level; THE USER's roll-to-20 rule; PoB then sets the level from the
character level, CalcSetup getGrantedSkillLevel) so PoB builds the skill (probe POE2T29330). Rows with no spawn tag in
the game data (Bone Shrapnel on Pin, Buried Blade on Frenzy Charge) aren't offered: how they reach an item is not known
(UNVERIFIED; left as the data gives it). POE2_SEARCH_BLOODFORGED=0 switches the offer off.

(AUDIT100 NIT, 17 Dec) PoB builds the stand-in's skill group, but a TRIGGERED skill scores 0 here unless a model reads
its trigger: on this branch none reads Toxic Pustules (on Poison), Moonbeams (Power Charge spent on Hit), Flesh Chunks
(on kill), Impaling Blade (on Heavy Stun), Skittering Stone (on Slam) or Buried Blade (no spawn tag either): UNSCORED,
an UNDERCOUNT; the search never prefers those rows, and the craft note says so where one is kept for another reason
(fixup-2 877475088 reads Moonbeam by skill id: merge order with it)."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from builder import rules10

DATA = Path(__file__).resolve().parent.parent / "data" / "bloodforged_10.json"
LEVEL = 65  # (Mods.Level of every Bloodforged row; the Bloodvials' "Minimum Modifier Level: 65")
GRANT_LEVEL = 20  # (the stand-in grant's level: an assumption, labelled)
VIALS = {"jewellery": "Bloodvial of Rithva", "belt": "Bloodvial of Eldra", "armour": "Bloodvial of Eldra",
         "weapon": "Bloodvial of Komaki"}


# (MISSING13, U270) GEMR19 (r10_gemr1.bloodforged_model, 17 Dec) scores five of the six the docstring names from their own triggers;
# Engulf in Darkness (a Dagger's suffix, in PoB's data since the 1.0 export) has no trigger model, and Buried Blade no known base
UNSCORED = frozenset({"Buried Blade", "Engulf in Darkness"})


def unscored_note(lines: tuple[str, ...]) -> str:
    """"; its triggered <skill> isn't scored ..." for a row whose stand-in grants an UNSCORED skill, else ""."""
    names = [g for g in sorted(UNSCORED) if any(line.endswith(f"Level {GRANT_LEVEL} {g}") for line in lines)]
    return (f"; its triggered {', '.join(names)} isn't scored (no trigger model on this branch: 0, an UNDERCOUNT)"
            if names else "")


def enabled() -> bool:
    return rules10.on() and os.environ.get("POE2_SEARCH_BLOODFORGED", "1") == "1"


@lru_cache(maxsize=1)
def rows() -> tuple[dict, ...]:
    from builder import live_build

    return tuple(live_build.with_changes(DATA.name, json.loads(DATA.read_text(encoding="utf-8")))["mods"])


def lines(row: dict) -> tuple[str, ...]:
    """The row's lines as PoB reads them: a bare "Grants Skill: X" becomes the Level 20 stand-in; a trigger line keeps
    its text and gets the stand-in after it."""
    out = []
    stand_in = [f"Grants Skill: Level {GRANT_LEVEL} {gem}" for gem in row["pob_gems"]]
    for line in row["lines"]:
        if line.startswith("Grants Skill: ") and stand_in:
            continue
        out.append(line)
    return tuple(out + stand_in)


def pool(tags: set[str], item_level: int) -> list[dict]:
    """Every Bloodforged row a base with these spawn tags can take (none below item level 65)."""
    if item_level < LEVEL:
        return []
    return [r for r in rows() if tags & set(r["tags"])]


def vial(item_type: str, family: str | None) -> str | None:
    if item_type == "Belt":
        return VIALS["belt"]
    if item_type == "Quiver":
        return VIALS["weapon"]
    return VIALS.get(family or "")
