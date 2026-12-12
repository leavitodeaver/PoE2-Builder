"""The level of a skill a passive (tree or ascendancy node) grants: ONE place for every reader (the manager's ruling,
11 Dec 10:57, on RECHECK3B's question; RECHECK5B's Dominate, 89d70fee5, uses the same table).

PoB's rule (CalcSetup getGrantedSkillLevel, 678-701 / 1874-1879; RESEARCH40 R40-7, GEM30): the highest gem level whose
levelRequirement the character meets, up to 20. The requirements by gem level 1-20 are the gem table's own
(0, 3, 6, 10, 14, 18, 22, 26, 31, 36, 41, 46, 52, 58, 64, 66, 72, 78, 84, 90): level 20 from character level 90, 19 at
84-89, 18 at 78-83. In 1.0 the game's level for a passive-granted skill is in no exported field (PassiveSkills only
names the skill: GrantedSkill), so this stays UNVERIFIED for 1.0 (PoB's rule, labelled), never a flat level.
Unknown character level (0): GRANTED_LEVEL_UNKNOWN (20, the project's level-20 rule for an unread level), said.
"""
from __future__ import annotations

GRANTED_LEVEL_REQ = (0, 3, 6, 10, 14, 18, 22, 26, 31, 36, 41, 46, 52, 58, 64, 66, 72, 78, 84, 90)  # gem levels 1..20
GRANTED_LEVEL_UNKNOWN = 20
GRANTED_LEVEL_LABEL = ("the level a passive grants its skill at: PoB's rule, the highest gem level the character level "
                       "allows (UNVERIFIED for 1.0: no exported field gives it)")


def granted_skill_level(char_level: int | None, unknown: int = GRANTED_LEVEL_UNKNOWN) -> int:
    """The gem level a passive-granted skill has at `char_level` (see above); `unknown` when the level is unread (0 or
    None)."""
    level = int(char_level or 0)
    if level <= 0:
        return unknown
    return max(i + 1 for i, req in enumerate(GRANTED_LEVEL_REQ) if req <= level)
