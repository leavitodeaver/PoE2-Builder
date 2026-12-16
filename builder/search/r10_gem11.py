"""1.0 gem models of the GEM lane's GEM11 (R10; PLAN_R10 rule 4: new 1.0 mechanics in a module of one's own).

Each is on only under the 1.0 rules (builder.rules10.on()).
"""
from __future__ import annotations

from builder import rules10
from builder.search.models import number

# Sin's Lament (1.0; 0.5's Freezefork, the same gem SupportGemFreezefork; AUDIT94 A67-305: a rename that changed what it
# does). 0.5: chance_to_fork_from_frozen_enemy_% 100 ("always Fork when the initial Projectile Hits Frozen Enemies"),
# never_freeze. 1.0 (overlay game-27404403 sup_int.lua SupportFreezeforkPlayer): freezefork_fork_once_on_hitting_frozen_
# enemy, never_freeze, and freezefork_minimum / maximum_added_cold_damage_if_forked_from_frozen_enemy 40 / 60 (added
# Cold on the projectiles that Forked from a Frozen enemy). KeywordPopups Fork (game-27404403): "Projectiles that Fork
# split into two the first time they collide with an enemy and do not Split from it or Pierce it", so the forked
# projectiles leave the boss they forked from: the added Cold is on their later hits, 0 against a lone boss (the reading
# the manager ruled for its twin Innocence's Ambition, 12 Dec 02:08; REWORK1's innocences_ambition_10). Neither 1.0 stat
# is mapped by PoB (checked: the overlay's SkillStatMap.lua and Modules, vendor PoB's; never_freeze is, on both).
# Row (not counted): the forking hit itself getting it, +40 to 60 added Cold while the boss is Frozen. UNVERIFIED which
# (r10/recheck/GEM11.md). The skill can't Freeze, so the Freeze must come from another skill either way.
SINS_LAMENT_STATS = ("chance_to_fork_from_frozen_enemy_%",
                     "freezefork_minimum_added_cold_damage_if_forked_from_frozen_enemy")
SINS_LAMENT_ADDED_10 = (40.0, 60.0)  # (the overlay game-27404403's values)


def sins_lament_10(build: object) -> tuple[list[dict], list[dict]]:
    """(mods, notes): under the 1.0 rules no mods (0 on a lone boss, above) and a note naming the skills Sin's Lament
    (0.5's Freezefork) supports with the forking hit's reading as a row; ([], []) under the 0.5 rules or without it."""
    if not rules10.on():
        return [], []
    done = set()
    for row in build.call("activeSkills", supportStats=list(SINS_LAMENT_STATS))["skills"]:
        held = row.get("supportStats") or {}
        if row.get("disabled") or not any(number(held.get(s)) > 0 for s in SINS_LAMENT_STATS):
            continue
        done.add(row.get("name"))
    if not done:
        return [], []
    low, high = SINS_LAMENT_ADDED_10
    return [], [{
        "label": "Sin's Lament (1.0, was Freezefork): added Cold after Forking from a Frozen enemy",
        "value": ", ".join(sorted(done)) + ": 0 against a lone boss (the added Cold is on the forked projectiles)",
        "basis": ("The 1.0 Lineage Support: projectiles Fork once when the initial projectile hits a Frozen target and "
                  f"the forked ones deal {low:g} to {high:g} added Cold Damage; the supported skill can't Freeze, so "
                  "another skill must. A Forked projectile leaves the enemy it forked from (KeywordPopups Fork), so "
                  "headline 0 against a lone boss (another enemy behind it, or a returning / chaining projectile: not "
                  f"modelled). Row (not counted): if the forking hit itself got it, +{low:g} to {high:g} added Cold "
                  "Damage on its projectiles while the boss is Frozen. Which is right: UNVERIFIED (to re-check in "
                  "game). PoB maps neither 1.0 stat. POE2_RULES=0.5 keeps 0.5's Fork"),
        "confidence": "MEDIUM-LOW (the reading is UNVERIFIED)",
        "play": ("Sin's Lament: counted at 0 on a lone boss; it pays where its projectiles fork off a Frozen enemy "
                 "into others")}]
