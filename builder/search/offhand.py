"""(MECHR67, FRESHFIX1 D114; an OVERCOUNT) What a skill needs in the OFF hand, beside its weapon list.

Path of Building knows "a Shield" and a list of weapon types. The game asks for more (each gem's own Requires line,
Gems.lua weaponRequirements in game 27491293; poe2db's pages of the five gems say the same, read 22 Dec 2026):
- "Armoured Shield": KeywordPopups ArmouredShield, "any type of Shield other than Bucklers" (so a Targe counts).
- "Dagger & Parrying Shield, Dual Daggers": KeywordPopups ParryingShield, "Bucklers or Targes".
A gem not listed here needs nothing more than PoB's own check (checked: every weaponRequirements text of game-27491293
naming a shield, "&" or "Dual", scratch/mechr67/wr2.py: "Any Shield" is PoB's own rule, and "Dual Swords" / "Dual Swords,
Two Hand Sword" are the bridge's and PoB's DualWieldOnly rule. tests/test_mechr67_offhand.py reads the live file again).

The engine refuses the skill by the same texts (engine/bridge.lua bridge.installOffHandKinds); this module is for what
picks gear or a setup BEFORE the engine sees it."""

from __future__ import annotations

ARMOURED_SHIELD = "Armoured Shield"
DUPLICITY_HANDS = "Dagger & Parrying Shield, Dual Daggers"
OFF_HAND_KINDS: dict[str, str] = {
    "Shield Charge": ARMOURED_SHIELD, "Shield Wall": ARMOURED_SHIELD, "Resonating Shield": ARMOURED_SHIELD,
    "Fortifying Cry": ARMOURED_SHIELD, "Raise Shield": ARMOURED_SHIELD, "Duplicity": DUPLICITY_HANDS}
# (requirement texts PoB or the bridge already meets by itself: the class test names them)
READ_ELSEWHERE = frozenset({"Any Shield", "Dual Swords", "Dual Swords, Two Hand Sword"})


def off_hand_ok(skill: str, off_type: str | None, off_tags=()) -> bool:
    """Can `skill` be used with this off hand? `off_type`: the base's type ("Shield", "Dagger", "Focus", None: empty);
    `off_tags`: the base's tags ("buckler", "targe"). True for a skill with no rule here (the weapon list decides)."""
    kind = OFF_HAND_KINDS.get(skill)
    tags = set(off_tags or ())
    if kind == ARMOURED_SHIELD:
        return off_type == "Shield" and "buckler" not in tags
    if kind == DUPLICITY_HANDS:
        return off_type == "Dagger" or off_type == "Shield" and bool(tags & {"buckler", "targe"})
    return True
