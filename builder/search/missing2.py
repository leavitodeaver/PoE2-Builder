"""(MISSING2, 24 Dec 2026) Mechanics from scratch/manager/MISSING_LIST.md that nothing read: rows U4 to U7 and U10 to U15.

Every number is the game's own (data/staging-game-27643583, patch 1.0.1; the same in data/game-27491293 unless a line says
otherwise), named by its stat id so the next export can replace it in one place.

U4, CHAYULA'S GRASP (Dreamer's Benediction's granted Spell; an UNDERCOUNT to 0 beside another main skill). The skill has
two stat sets: "Hands" (ChayulasGraspPlayer: the hands' limit, arming time and trigger radius, no damage stat at all) and
"Crushing Vacuum" (ChayulasGraspPlacedPlayer: 133-199 Physical and 465-863 Chaos at level 20, 13% critical hit chance).
Assumptions.damage_sets moves a side skill off a set that deals no damage, but knows such a set by base_deal_no_damage,
which "Hands" does not carry, so the group stayed on it and scored 0. ZERO_SETS names it. As the MAIN skill it was right
before: Gems.choose_active_skill tries every set.
- One hand a cast: no stat gives a number a cast (checked: every Stats id holding "breach_hand", in Mods, PassiveSkills,
  both stat-set tables, the qualities and SoulCoreStats of both builds; poe2db not consulted: UNVERIFIED there), so the
  limit (3 at level 1, 5 at 20) is how many WAIT, not how many a cast makes. A hand laid at the boss goes off after its
  0.15 s arming, so casts never reach the limit there.
- Read elsewhere already: 30% of damage as extra Chaos for each Curse on the boss (the bridge, GEMR30), and 80% less when
  the boss sets a hand off within 0.5 s (models.hazard_early_model, whose play row is laying the hands ahead of the boss).

U6, BONESPEAR FIELD (The Infinite Pursuit's granted Attack; an UNDERCOUNT on a wide boss). Spearfield's twin: one spear per
0.19 m of the field's radius (spear_wall_cm_per_spear 19), at most 60 at once (bonespear_field_maximum_active_spears), each
an Attack hit of its own that Impales at 4 times the size (active_skill_impale_magnitude_+%_final 300, which the bridge
reads). PoB counts ONE spear a use; models.hazards_on_boss counts those under the boss's own circle for the skills in
HAZARD_LAYOUTS, and this one wasn't there. bonespear_layout() is its row. The field's angle is in no data: Spearfield's 90
degrees, LOW. On a 0.3 m boss that is still one a use; on a 1 m boss about three."""

from __future__ import annotations

from typing import Any

# --- U4: Chayula's Grasp ---------------------------------------------------------------------------------------------
# {skill: labels of its stat sets that hold no damage stat and no base_deal_no_damage either}
ZERO_SETS: dict[str, tuple[str, ...]] = {"Chayula's Grasp": ("Hands",)}


def zero_sets(skill: dict[str, Any]) -> set[int]:
    """The numbers (1 on) of the stat sets of `skill` (a row of build.groups()' skills) that deal no damage: the bridge's
    noDamageSets (base_deal_no_damage) and ZERO_SETS' (no damage stat of their own)."""
    named = ZERO_SETS.get(str(skill.get("name") or ""), ())
    labels = skill.get("statSets") or []
    return set(skill.get("noDamageSets") or []) | {n for n, label in enumerate(labels, start=1) if label in named}


def zero_set_why(skill: dict[str, Any], number: int) -> str:
    """Why stat set `number` of `skill` deals no damage, for the note's basis."""
    if number in set(skill.get("noDamageSets") or []):
        return "whose own stats carry base_deal_no_damage"
    return "which holds no damage stat of its own"


# --- U6: Bonespear Field ---------------------------------------------------------------------------------------------
BONESPEAR = "Bonespear Field"
BONESPEAR_CM_PER_SPEAR = 19.0  # spear_wall_cm_per_spear
BONESPEAR_MAX = 60.0  # bonespear_field_maximum_active_spears
BONESPEAR_REACH = 0.6  # metres: active_skill_base_secondary_area_of_effect_radius 6 (read as Spearfield's is, a row)


def bonespear_layout(cone_degrees: float) -> tuple[float, float, float, float, None, float]:
    """models.HAZARD_LAYOUTS' row: (spears a metre of radius, fixed count, most at once, cone, base radius, reach)."""
    return (100.0 / BONESPEAR_CM_PER_SPEAR, 0.0, BONESPEAR_MAX, cone_degrees, None, 0.0)
