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


# Sitting Duck (1.0 new support, an overlay stub gem: GEMMAP1's list; an UNDERCOUNT: PoB knows the gem but maps its stat
# to nothing). Overlay game-27404403 SupportSittingDuckPlayer: "causing targets Pinned by Supported Skills to
# also take increased Physical damage while Pinned"; pinned_enemies_have_physical_damage_taken_+% 20 (its only stat).
# Neither PoB's SkillStatMap nor our ledger read the stat (checked: grep of the overlay's SkillStatMap.lua / Modules,
# vendor PoB's, ledger/entries; GEM11's classify_stubs run on the live overlay, scratch/gem11/classes10.tsv). Counted as
# PoB's own enemy-side "PhysicalDamageTaken" INC under the enemy's Pinned condition (the line PoB's config box sets),
# which the conditions resolver weighs at the boss's Pinned share (conditionEnemyPinned, from the main skill's Pin
# buildup): so every Physical hit of the build on the boss while it is Pinned, as the text says "targets ... take". Only
# where it supports the MAIN skill (the Pins the share is worked out from); on a side skill 0 with a note (its own Pins
# aren't in the share: an UNDERCOUNT there).
SITTING_DUCK_STAT = "pinned_enemies_have_physical_damage_taken_+%"
SITTING_DUCK_TAG = "GEM11SittingDuck"


def sitting_duck_10(build: object) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Sitting Duck (above); ([], []) without it."""
    from builder.search.models import raw_mod

    main_group = build.call("groups").get("mainSocketGroup")
    on_main, on_side, value = set(), set(), 0.0
    for row in build.call("activeSkills", supportStats=[SITTING_DUCK_STAT])["skills"]:
        got = number((row.get("supportStats") or {}).get(SITTING_DUCK_STAT))
        if row.get("disabled") or got <= 0:
            continue
        if row.get("group") == main_group:
            on_main.add(row.get("name"))
            value = max(value, got)
        else:
            on_side.add(row.get("name"))
    if not on_main and not on_side:
        return [], []
    side = (f"; on {', '.join(sorted(on_side))} (not the main skill): 0, its Pins aren't in the boss's Pinned share "
            "(an UNDERCOUNT there)") if on_side else ""
    if not on_main:
        return [], [{"label": "Sitting Duck: Pinned targets take increased Physical damage*", "value": "+0",
                     "basis": "Supports no main skill" + side, "confidence": "MEDIUM"}]
    # (R10 GEM12) only the boss's Pins made by the supported skill: the Pinned box also counts Pins from Thorns' and the
    # other groups' buildup, so the line is scaled by the main skill's own share of the Pin bar's fill (conditions'
    # build.pin_own_part, the Rusted Spikes reading); before the first conditions round (no share yet) the box is off,
    # so the full value there counts nothing
    part, part_how = getattr(build, "pin_own_part", None) or (1.0, "")
    part = min(max(number(part), 0.0), 1.0)
    credited = value * part
    if credited <= 0:
        return [], [{"label": "Sitting Duck: Pinned targets take increased Physical damage*", "value": "+0",
                     "basis": f"{', '.join(sorted(on_main))}: its hits make none of the boss's Pins ({part_how})" + side,
                     "confidence": "MEDIUM"}]
    own = (f"; x{part:.2f}: only Pins made by the supported skill count ({part_how}; Pins credited by share of the "
           "fill, MEDIUM-LOW)") if part_how and part < 1 else ""
    return [raw_mod("PhysicalDamageTaken", "INC", credited, tag=SITTING_DUCK_TAG, enemy=True,
                    enemy_condition="Pinned")], [{
        "label": "Sitting Duck: Pinned targets take increased Physical damage*",
        "value": f"+{credited:.3g}% Physical damage taken while the boss is Pinned",
        "basis": (f"{', '.join(sorted(on_main))}: the boss takes {value:g}% increased Physical damage while Pinned "
                  "(pinned_enemies_have_physical_damage_taken_+%, the 1.0 data; PoB maps nothing to it), every "
                  "Physical hit of the build, at the share of the fight the boss is Pinned (the conditions resolver's "
                  "Pinned box, from the build's own Pin buildup; Sitting Duck's line doesn't turn it on: POE2T29406 / "
                  "29410)" + own + side),
        "confidence": "MEDIUM (the Pinned share is the build's buildup model's)",
        "play": ("Sitting Duck: Pin the boss with the supported skill; while it is Pinned all your Physical damage "
                 f"hits {value:g}% harder. Without Pins: +0")}]
