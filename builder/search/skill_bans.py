"""(SEARCHB25; the manager 10 Dec 08:27, a GRANT in gems.py) Skill-type bans on worn items: while an item says "Cannot use
Warcries" (The Empty Roar), "Cannot use Shield Skills" (The Wailing Wall) or "Cannot use Projectile Attacks" (Tyranny's
Grip; the Ceremonial Halberd BASE's implicit, so every rarity of it), the gem search picks no skill of that type and drops
one it holds, and the gear search doesn't offer such an item to a build whose main or required skill is of that type.

PoB already disables such a skill in its calculation (ModParser 5803-5809: flag DisableSkill with SkillType tags; Calc-
ActiveSkill 726), so a what-if's score was right; but the gem search still socketed (and paid for) the dead skill, and the
gear search could put the ban on a build whose REQUIRED skill it kills (a request the delivered build silently breaks).

The wordings are PoB's own ModParser list (each tag set: the skill types a skill must ALL have to be banned):
  checked: ModParser's every flag("DisableSkill", ...) line (5803-5809, plus 3082's "other aegis skills are disabled",
  left out: Primal Aegis is exempt from it, and no line in PoB's uniques / mods / tree data carries it); PoB's
  uniques.json / bases.json / mods.json / tree.json grepped for "cannot use ... skills / attacks / spells / warcries"
  and "... are disabled": The Empty Roar (Two Hand Mace), The Wailing Wall (Shield), Tyranny's Grip (Spear), the
  Ceremonial Halberd base (AxeImplicitCannotBeThrown1); "Your Spells are disabled" (SpellsAreDisabledUnique__1) and "Your
  Blessing Skills are Disabled" (SocketedAurasReserveNoManaUnique__1) are game mods on NO unique in PoB's list (kept here
  by line: they act if one turns up); no passive or ascendancy line (tree.json) bans a skill type; game 26650308 Stats:
  cannot_use_warcries / virtual_cannot_use_warcries (UniqueCannotUseWarcries1), silence_cannot_use_spells_or_warcries (a
  debuff, no item); no stat for shield skills or projectile attacks by that id pattern (their mods carry other ids:
  UniqueDisableShieldSkills1, UniqueCannotBeThrown1). gems.json has no "Blessing" skill type (a PoE1 leftover: no-op).
"""

from __future__ import annotations

import os
import re
from functools import lru_cache

SWITCH = "POE2_SEARCH_SKILL_BANS"  # ON by default (a correctness fix); "0" is the old reading
SKILL_BANS: dict[str, frozenset[str]] = {
    "cannot use warcries": frozenset({"Warcry"}),
    "cannot use shield skills": frozenset({"RequiresShield"}),
    "cannot use projectile attacks": frozenset({"Attack", "Projectile"}),
    "your aura skills are disabled": frozenset({"Aura"}),
    "your blessing skills are disabled": frozenset({"Blessing"}),
    "your spells are disabled": frozenset({"Spell"}),
    "your travel skills are disabled": frozenset({"Travel"}),
}
_TAGS = re.compile(r"^(\{[^}]*\})+")


def on() -> bool:
    """POE2_SEARCH_SKILL_BANS (ON by default; read at call time)."""
    return os.environ.get(SWITCH, "1").strip() != "0"


def bans_in(lines) -> frozenset[frozenset[str]]:
    """The type sets the given lines ban (PoB's {variant}/{range} tags stripped, case as PoB's parser: lowered)."""
    out = set()
    for line in lines or ():
        ban = SKILL_BANS.get(_TAGS.sub("", str(line)).strip().lower())
        if ban is not None:
            out.add(ban)
    return frozenset(out)


@lru_cache(maxsize=4096)
def item_bans(raw: str) -> frozenset[frozenset[str]]:
    """The type sets an item text bans (every line; the build's applied lines decide what's worn: bans_in)."""
    return bans_in((raw or "").splitlines())


def banned(types, bans) -> bool:
    """Whether a skill with these skill types is banned by any of `bans` (a ban needs ALL its types)."""
    have = set(types or ())
    return any(ban <= have for ban in bans or ())
