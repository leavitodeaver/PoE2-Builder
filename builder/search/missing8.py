"""MISSING8 (24 Dec 2026): rows of MISSING_LIST.md its lane took from MISSING3, MISSING5 and MISSING7.

Each section names its lines (their game stat ids, game 27643583), what was read before, the build-side sources that change
the number ("Caveats checked"), and how sure it is. Nothing here is a flat rate: a mechanic the build doesn't feed counts 0,
with a note that says so.
"""
from __future__ import annotations

import math
import os
import random
import re
from typing import Any, Callable, Iterable, NamedTuple

from builder.search import live_stats
from builder.search.models import number
from builder.search.traced import number_cache

# ---------------------------------------------------------------------------------------------------------------------
# 1. What the Vortices of Blazing Vortex and the Tornado of Tornado Shot do to a boss standing in them (U32's other half; an
# UNDERCOUNT to 0 on the default stat set, an OVERCOUNT on the other one).
# Both skills have two stat sets: "Impact" (the arrow's landing Hit) and "Tornado" (the same Hit and the damage over time:
# BlazingVortexNovaPlayer base_fire_damage_to_deal_per_minute 12,522, TornadoShotNovaPlayer base_physical_damage_to_deal_per_
# minute 12,522, level 20). PoB scores ONE set. On "Impact", the one it starts with, the damage over time was 0; on "Tornado"
# it was whole for as long as one lasts, wherever it lies.
# ONE counts on one target however many overlap: KeywordPopups Debuff, "Unless otherwise stated, Debuffs of the same type do
# not stack - only the copy with the strongest effect applies" (neither set says otherwise: checked, both sets' stats and texts
# in 27643583; a second source: PoB scores a skill DoT as one instance, CalcOffence 6174-6180). So 8 Vortices don't burn a boss
# 8 times: they make it likelier that one lies under it.
# - Blazing Vortex lands 8 (limit 8) scattered over its 4 m secondary radius, 1 m each: a Vortex reaches the boss when its
#   middle is within 1 m + the boss's own radius. Taken as landing evenly (LOW-MEDIUM: the game's scatter isn't in the export,
#   as missing3.vortex_copy_model takes it). Tornado Shot lands one, on the target.
# - One is gone when its 15 s are over, when a new use passes the limit, or when it has copied its number of projectiles
#   (3 / 5 to 8): with a main skill that fires arrows, spears or bolts, every projectile is taken as going into one (the lower
#   reading; aiming past them keeps them longer).
# - The boss walks off: bosses.stay_share over the scatter.
# Caveats checked: its uses are the build's own (the main skill's Speed at its share; a side skill's paid uses, _side_rows);
# the set scored already is taken off (the main's at its uptime, as DERIVED.owndot leaves it), so banning the entry gives the
# old number back. Packs: a monster standing in the scatter burns with one Vortex's chance to lie on it, said in the note.
VORTEX_BURN_ENTRY = "model-missing8-vortex-burn"
BURN_SET = "Tornado"
# skill: (its set's id, the most that lie at once, projectiles each copies, metres they scatter over, the damage's type)
BURNING = {"Blazing Vortex": ("BlazingVortexPlayer", 8.0, 3.0, 4.0, "Fire"),
           "Tornado Shot": ("TornadoShotPlayer", 1.0, 8.0, 0.0, "Physical")}
BURN_SECONDS, BURN_RADIUS = 15.0, 1.0


def lies_on(radius: float, scatter: float, count: float) -> float:
    """The chance that at least one of `count` areas scattered evenly over `scatter` m has its middle within `radius` m of
    the centre."""
    if scatter <= 0:
        return 1.0 if count >= 1 else 0.0
    one = min(1.0, (max(radius, 0.0) / scatter) ** 2)
    return 1.0 - (1.0 - one) ** max(count, 0.0)


def burn_share(uses: float, seconds: float, count: float, scatter: float, reach: float, shots: float = 0.0,
               copies: float = 3.0) -> tuple[float, float, float]:
    """(the share of the time one of a use's `count` areas lies on the target, how long a use's areas last, the chance one
    lies on it while all do): `uses` a second, each lasting `seconds`, fewer when the next use replaces them or `shots`
    projectiles a second use them up (`copies` each, one after another)."""
    if uses <= 0 or seconds <= 0 or count <= 0:
        return 0.0, 0.0, 0.0
    life = min(seconds, 1.0 / uses, count * copies / shots if shots > 0 else seconds)
    steps = 40
    left = [count - int(shots * life * (i + 0.5) / steps / copies) for i in range(steps)]  # (whole areas used up)
    lying = sum(lies_on(reach, scatter, n) for n in left) / steps
    return min(1.0, life * uses) * lying, life, lies_on(reach, scatter, count)


def vortex_burn_model(name: str, dot: float, uses: float, seconds: float, radius: float, shots: float, scored: float,
                      boss: dict | None, how: str, copies: float = 0.0) -> tuple[float, dict]:
    """(DPS on the boss, the note): one Vortex's `dot` for the time one lies on it. `scored`: the part PoB counts already
    (said, not taken off here); `copies`: the projectiles each takes (0: its stat set's own number)."""
    from builder.search import bosses

    set_id, most, takes, scatter, kind = BURNING[name]
    count = live_stats.value(set_id, "base_number_of_tornado_shots_allowed", most)
    size = bosses.hit_radius(boss)[0]
    share, life, one = burn_share(uses, seconds, count, scatter, radius + size, shots, copies or takes)
    stay, stay_how = bosses.stay_share(boss, max(scatter, radius), life) if life > 0 else (0.0, "it is never used")
    total = dot * share * stay
    lies = (f"{count:g} lie scattered over {scatter:g} m, {radius:g} m each: one is under the boss ({size:g} m) {one:.0%} of the "
            f"time while all last" if scatter > 0 else f"it lands on the boss, {radius:g} m")
    full_life = min(seconds, 1 / uses) if uses > 0 else seconds
    ends = (f"your main skill's {shots:.1f} projectiles a second use them up in {life:.1f} s" if life < full_life - 1e-9
            else f"{'they last' if scatter > 0 else 'it lasts'} {life:.1f} s")
    packs = (f". Adds and packs: a monster inside the scatter burns {lies_on(radius, scatter, count):.0%} of the time they last, "
             "not counted here") if scatter > 0 else ""
    return total, {
        "label": f"{name}: damage over time on a boss standing in {'a Vortex' if scatter > 0 else 'the Tornado'}*",
        "value": f"{total:,.0f} DPS ({share * stay:.0%} of the fight at {dot:,.0f})", "entry": VORTEX_BURN_ENTRY,
        "confidence": "LOW-MEDIUM",
        "basis": (f"{uses:.2f} uses a second ({how}); {lies}; {ends}; {stay_how}. One counts on a target however many overlap "
                  f"(the game's Debuff rule)" + (f"; {scored:,.0f} was counted before" if scored > 0 else "") + packs),
        "play": f"Use {name} on the boss each time it is ready. Without it 0, with it {total:,.0f} {kind} damage a second"}


def fires_projectiles(main: Any, gem: dict) -> bool:
    """Whether the main skill's own shots (arrows, thrown spears, bolts) can go into a Tornado or a Vortex."""
    from builder.search import models

    weapons = set(gem.get("weaponTypes") or [])
    return (main is not None and main.name not in BURNING and bool(main.attack) and not main.triggered
            and "Projectile" in set(gem.get("skillTypes") or []) and (not weapons or bool(weapons & models.TORNADO_WEAPONS)))


def vortex_burn(assume: Any, main: Any, stats: dict, copied: Iterable[str] = ()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): vortex_burn_model for each Blazing Vortex / Tornado Shot the build uses: the main skill, a side one the
    score counts (Full DPS), or one in `copied` (the main skill's arrows are scored as fired into it). One a skill name."""
    from builder.search import bosses, models

    build = assume.build
    if not any(s.get("name") in BURNING for g in build.groups() if g.get("enabled", True) for s in g.get("skills") or []):
        return [], []
    boss = {"_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT,
            bosses.HELD_INPUT: getattr(build, "boss_held", None)}
    full = bool(getattr(build.objective, "full", False))
    main_index = main.group if main is not None else None
    from builder.search.context import gem_named

    gem = gem_named(build.ctx, main.name) if main is not None else {}
    speed = number(stats.get("Speed"))
    shots = speed * max(number(stats.get("ProjectileCount")), 1.0) if fires_projectiles(main, gem) else 0.0
    levels = {s["name"]: s["levelStats"] for s in build.call("activeSkills", levelStats=sorted(BURNING))["skills"]
              if s.get("name") in BURNING and s.get("levelStats")}
    best: dict[str, tuple[float, float, dict]] = {}
    for group in build.groups():
        if not group.get("enabled", True):
            continue
        for at, skill in enumerate(group.get("skills") or [], 1):
            name, index = skill.get("name"), group["index"]
            if name not in BURNING or skill.get("disabled"):
                continue
            own = main is not None and main.name == name and index == main_index
            counted = own or bool(group.get("fullDPS") and full)
            if not counted and name not in set(copied):
                continue
            answer = build.call("setRates", index=index, active=at)
            burn = next((s for s in answer.get("sets") or [] if s.get("label") == BURN_SET), {})
            dot = number(burn.get("TotalDot"))
            if dot <= 0:
                continue
            row: dict = {}
            if own:
                uses, how = number(models.at_main_share(stats, per_use=False).get("Speed")), "the main skill"
            else:
                row, uses, how = next((r for r in assume._side_rows(main_index, lambda g, i=index: g["index"] == i, {name})
                                       if r[0].get("name") == name), ({}, 0.0, "no use rate read from PoB"))
            seconds = number(burn.get("Duration")) or number(row.get("duration")) or BURN_SECONDS
            scored = 0.0
            if counted and answer.get("chosen") == BURN_SET:
                scored = dot * (min(1.0, speed * seconds) if own else 1.0)
            total, note = vortex_burn_model(name, dot, uses, seconds, number(burn.get("AreaOfEffectRadius")) / 10 or BURN_RADIUS,
                                            0.0 if own else shots, scored, boss, how,
                                            number((levels.get(name) or {}).get(models.TORNADO_HITS_STAT)))
            old = best.get(name)  # (two of one skill: still one on the target, the strongest)
            best[name] = ((total, scored, note) if old is None else
                          (max(total, old[0]), scored + old[1], note if total > old[0] else old[2]))
    mods = [models.added_input(name.replace(" ", "") + "Burn", total - scored) for name, (total, scored, _) in best.items()
            if abs(total - scored) > 1e-6]
    return mods, [note for _, _, note in best.values()]


# ---------------------------------------------------------------------------------------------------------------------
# 2. Splintering Ice (support, 1.0; U25): "Supports Skills which create Ice Crystals, causing the Ice Crystals to Trigger the
# Matching Ice Fragments skill when they lose life": support_frozen_fragments_create_ice_fragment_every_X_life_lost, 10 at
# level 1, 3,302 at level 20. Before: PoB lists BOTH Fragment effects in the group (an Attack one, a Spell one:
# TriggeredSupportSplinteringIceIceFragmentAttackPlayer / SpellPlayer) and rates them as plain triggers: an OVERCOUNT (one of
# the two never fires for a skill, SPLIT_ATTACK_IDS' note) and a rate that knows no crystal. Now both of PoB's entries come out
# of Full DPS and the matching one counts at the crystals the build breaks near the boss.
# - Crystals broken a use: assumptions.crystal_explosion_count (GEM74 / GEM75: the build's breakers at their own rates, the
#   crystals within an explosion's reach of the boss, the share he stays); Midnight Zenith's, zenith_crystals. Each has the
#   Life PoB gives it (iceCrystalLife), so it throws floor(Life / X) Fragments before it is gone.
# - KeywordPopups IceFragment: "If a Skill creates multiple Ice Fragments at the same time, only one of them can damage a
#   single enemy". A breaker takes a crystal's whole Life at once: one hit on the boss a break, however many it throws. The
#   main skill's own hits wear one down: a hit that crosses X throws its own. The upper row counts every Fragment alone.
# - The triggered skill has 5 stored uses and a 0.2 s cooldown (GrantedEffectsPerLevel, both variants): at most 5 at once and
#   1 / cooldown a second (PoB's cooldown, so the build's recovery counts).
# - A Fragment flies 0.1-4 m from its crystal and explodes 2.5 s later over 1.8 m: models.fragment_reach from where the
#   crystals stand (0.8 m apart, CRYSTAL_SPACING), Scattered Fragments' throw with that support.
# Caveats checked: a group neither main nor in Full DPS isn't scored (as Shred's Fragments); no crystal broken: 0, said. Not
# counted: crystals the boss breaks by walking into them (KeywordPopups IceCrystals, "larger monsters will destroy Ice Crystals
# in their path"; an UNDERCOUNT), and a pack around the crystals (each monster hit by one Fragment a break).
SPLINTERING, SPLINTERING_ENTRY = "Splintering Ice", "model-missing8-splintering-ice"
SPLINTERING_SET, SPLINTERING_STAT = "SupportSplinteringIcePlayer", "support_frozen_fragments_create_ice_fragment_every_X_life_lost"
SPLINTERING_FRAGMENT = "TriggeredSupportSplinteringIceIceFragmentSpellPlayer"  # (the Attack one has the same reach and fuse)
SPLINTERING_STORED, SPLINTERING_COOLDOWN, SPLINTERING_BLAST = 5.0, 0.2, 1.8


def splintering_breaks(crystals: float, life: float, per: float, whole: bool = False, hit: float = 0.0,
                       stored: float = SPLINTERING_STORED) -> tuple[float, float]:
    """(Fragment groups a use of the crystal maker, Fragments in each): `crystals` broken a use of `life` each, a Fragment for
    each `per` Life lost. `whole`: one blow breaks them all; `hit`: no breaker, the main skill's hits of that size wear them
    down one hit after another."""
    each = math.floor(life / per) if per > 0 else 0
    if each <= 0 or crystals <= 0:
        return 0.0, 0.0
    if whole:
        return min(crystals, 1.0), min(stored, each * max(crystals, 1.0))
    if 0 < hit < life:
        blows = min(each, math.ceil(life / hit))
        return crystals * blows, min(stored, each / blows)
    return crystals, min(stored, float(each))


def splintering_model(maker: str, uses: float, crystals: float, life: float, per: float, damage: float, how: str,
                      whole: bool = False, hit: float = 0.0, cooldown: float = 0.0, blast: float = 0.0,
                      land: tuple[float, float] | None = None, boss: dict | None = None,
                      variant: str = "Spell") -> tuple[float, dict]:
    """(DPS on the boss, the note): `maker` used `uses` a second, `damage` one Fragment's hit on the boss."""
    from builder.search import bosses, models

    cooldown, blast = cooldown or SPLINTERING_COOLDOWN, blast or SPLINTERING_BLAST
    land = land or tuple(live_stats.value(SPLINTERING_FRAGMENT, f"skill_fragment_{end}_firing_distance", typed) / 10
                         for end, typed in (("min", 1.0), ("max", 40.0)))
    groups, each = splintering_breaks(crystals, life, per, whole, hit)
    rate = min(uses * groups, 1.0 / cooldown / each) if each > 0 else 0.0
    size = bosses.hit_radius(boss)[0]
    stand = max(crystals, 1.0)
    offset = models.CRYSTAL_SPACING * (stand * stand - 1) / (4 * stand)  # (the mean distance along a line through the boss)
    reach = models.fragment_reach(each, blast + size + models.FRAGMENT_AUTO_AIM, offset, land=land) if each > 0 else 0.0
    one = models.fragment_reach(1.0, blast + size + models.FRAGMENT_AUTO_AIM, offset, land=land)
    dps, upper = rate * reach * damage, rate * each * one * damage
    label = f"{SPLINTERING}: Ice Fragments from {maker}'s crystals*"
    if dps <= 0:
        why = ("the build breaks none of its crystals near the boss" if uses * crystals <= 0 else
               f"a crystal's {life:,.0f} Life is less than the {per:,.0f} a Fragment takes" if groups <= 0 else
               "PoB gives the Fragment no hit (its weapon)")
        return 0.0, {"label": label, "value": 0, "entry": SPLINTERING_ENTRY, "confidence": "MEDIUM", "basis": f"{why} ({how})"}
    return dps, {
        "label": label, "value": f"{dps:,.0f} DPS", "entry": SPLINTERING_ENTRY, "confidence": "LOW-MEDIUM",
        "basis": (f"{uses:.2f} uses a second x {crystals:.2f} crystals broken near the boss ({how}), {life:,.0f} Life each, a "
                  f"Fragment for each {per:,.0f} lost: {rate:.2f} throws a second of {each:.3g}, one of a throw can hit the boss "
                  f"and {reach:.0%} do ({land[0]:g}-{land[1]:g} m from the crystal, {blast:g} m blast) x {damage:,.0f} (PoB's "
                  f"{variant} Fragment). PoB's own two entries are out. If every Fragment hit on its own: {upper:,.0f}"),
        "play": f"Stand {maker}'s crystals on the boss and break them. Without it 0, with it {dps:,.0f} DPS"}


def splintering(assume: Any, main: Any, stats: dict, cut: Callable[[dict], Any] | None = None) -> tuple[float, list[dict]]:
    """(added DPS, notes): splintering_model for each enabled group holding the support and its Fragments, counted for the
    main skill or a group in Full DPS; PoB's two Fragment entries for the group taken out through `cut`."""
    from builder.search import assumptions as rules, bosses, models, r10_patch101

    build = assume.build
    fragment = models.ICE_TIPPED_FRAGMENT
    main_index = main.group if main is not None else None
    full = bool(getattr(build.objective, "full", False))
    press = getattr(build.objective, "press_scales", None) or {}
    boss = {"_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT,
            bosses.HELD_INPUT: getattr(build, "boss_held", None)}
    total, notes = 0.0, []
    for group in build.groups():
        skills = group.get("skills") or []
        at = [i for i, x in enumerate(skills, 1) if x["name"] == fragment]
        if (not group.get("enabled", True) or not at
                or not any(g.get("name") == SPLINTERING and g.get("enabled", True) for g in group.get("gems") or [])):
            continue
        index, in_full = group["index"], bool(group.get("fullDPS"))
        rows = build.call("useRates", indices=[index] * len(at), actives=at)["rates"]
        if in_full and cut is not None:
            cut({fragment: sum(number(r.get("TotalDPS")) for r in rows) * rules._child_left(build, group)})
        if index != main_index and not (in_full and full):
            continue
        spot = next((i for i, x in enumerate(skills, 1) if x["name"] in models.ICE_CRYSTAL_SETS), 0)
        if not spot:
            continue
        maker = skills[spot - 1]["name"]
        from builder.search.context import skill_types_of

        attack = "Attack" in skill_types_of(build.ctx, maker)
        fires = models.split_variant(skills, fragment, attack)
        row = rows[at.index(fires)] if fires in at else rows[0]
        speed = number(row.get("speed"))
        sets = build.call("setRates", index=index, active=fires or at[0]).get("sets") or [{}]
        damage = number(row.get("TotalDPS")) / speed if speed > 0 else number(sets[0].get("AverageDamage"))
        got = next((x for x in build.call("activeSkills", supportStats=[SPLINTERING_STAT])["skills"]
                    if x.get("name") == maker and x.get("group") == index), {})
        per = (number((got.get("supportStats") or {}).get(SPLINTERING_STAT))
               or live_stats.value(SPLINTERING_SET, SPLINTERING_STAT, 3302.0, 20))
        breakers = assume.crystal_breakers(index, main.name if main is not None else "")
        whole = any(w for _, _, r, w in breakers if r > 0)
        maker_row = next(iter(build.call("useRates", indices=[index], actives=[spot])["rates"]), None) or {}
        life = number(maker_row.get("iceCrystalLife"))
        if index == main_index:
            uses, uses_how = number(models.at_main_share(stats, per_use=False).get("Speed")), "the main skill"
        else:
            uses, uses_how = next(((u, w) for r, u, w in assume._side_rows(main_index, lambda g, i=index: g["index"] == i, {maker})
                                   if r.get("name") == maker), (0.0, "no use rate read from PoB"))
        crystals, how = rules.crystal_explosion_count(build, maker, index, spot, breakers)
        worn = 0.0 if breakers or main is None or index == main_index else number(stats.get("AverageDamage"))
        scale = dict(whole=whole, hit=worn, cooldown=number(row.get("cooldown")),
                     blast=number(row.get("areaRadius")) / 10, land=r10_patch101.scattered_land(group), boss=boss,
                     variant="Attack" if attack else "Spell")
        dps, note = splintering_model(maker, uses, crystals, life, per, damage, f"{uses_how}; {how}", **scale)
        rules.press_add(build, group, maker, press, "SplinteringIce", lambda f, a=(maker, uses, crystals, life, per, damage, how),
                        s=scale: splintering_model(a[0], a[1] * f, *a[2:], **s)[0], main_index, uses)
        total += dps
        notes.append(note)
    return total, notes


def granted_level(build: Any, name: str) -> int:
    """The level PoB gives the skill `name` an item or a passive grants (its group's gem), else the one its character level
    allows (models.granted_level_10)."""
    from builder.search import models

    level = next((int(number(g.get("level"))) for group in build.call("groups")["groups"] for g in group.get("gems") or []
                  if g.get("name") == name and number(g.get("level")) > 0), 0)
    return level or models.granted_level_10(number(getattr(getattr(build, "ctx", None), "level", 0)))


# ---------------------------------------------------------------------------------------------------------------------
# 3. Covenant of Ghorr's Bloatfly Swarms (U35; an UNDERCOUNT to 0, covenant.py named it a gap), and the Covenants' buff by
# level (an UNDERCOUNT: 10% at every level; the game's is 10% at level 1, 15% at 20, all three Covenants).
# The swarm is MonsterVarieties 3237 BloatflyPlayerSummoned_ ("Bloatfly"): one skill, GSGhorrMinionWither, a Spell of 1 s cast
# with withered_on_hit_for_2_seconds_%_chance 100 and 3-5 Physical at level 1; it moves at 8 (0.8 m a second) and reaches 0.6 m.
# CovenantOfGhorrPlayer: a swarm every 2 s (cooldown recovery applies: cooldown_recovery_modifiers_also_apply_to_repeat_interval)
# for the Covenant's 10 s, each living 6 s. poe2db (Covenant_of_Ghorr, read 24 Dec) says the same of the Covenant; it has no
# page for the swarm (404), so what the swarm does rests on the game files alone (HIGH for the numbers).
# Its Withered counts on the boss through conditions._withered_stacks, capped with every other source at 10: swarms a Covenant
# x the hits each lands (one a second from when it gets there) x 2 s / the time between Covenants.
# Caveats checked: a swarm is ONE Bloatfly (one monster a spawn; more would be more stacks: the lower reading); the first swarm
# taken 2 s in, so the last falls as the Covenant ends and isn't counted (the lower: 4, not 5); the walk from where you stand to
# the boss; the Covenant is pressed only when its buff reaches the main skill (covenant.reaches: damage over time), and nothing
# is lost by that: under 1.0 Withered raises Damage over Time taken (KeywordPopups Withered), the same damage. Not counted: the
# swarm's own small hit (its number at your level isn't in the export: an UNDERCOUNT). Read a round behind
# (build.ghorr_withered), like the other shares.
# On a map (A67-608, AUDIT112; an OVERCOUNT: the boss's 3.2 stood there too) the Covenant stays with the pack it was cast for, so
# only the swarms and hits inside that pack's fight count, each hit's Withered up to the fight's end, times the share of packs that
# get a cast (one cast each cooldown, or each pack if that is longer). The skill has no Area type (ActiveSkills geometry_spell:
# Triggerable, Spell, Hit, AttackInPlace), so a hit is taken to reach one monster of the pack: the lower reading; the row has the
# whole pack hit at once.
GHORR_SET, GHORR_ENTRY = "CovenantOfGhorrPlayer", "model-missing8-ghorr-swarm"
FLY_SPEED, FLY_REACH, FLY_CAST, FLY_WITHERED = 0.8, 0.6, 1.0, 2.0  # m a second, m, s, s


def swarm_withered(recasts: float, recovery: float = 1.0, metres: float = 0.0, boss_radius: float = 0.0,
                   duration: float = 10.0, fight: float = 0.0, travel: float = 0.0, monsters: float = 1.0) -> tuple[float, str]:
    """(Withered stacks the swarms keep on the boss on average over the fight, how): `recasts` Covenants a second (as the
    cooldown allows, before any map share), `recovery` the cooldown recovery, the boss's middle `metres` from where the swarms
    appear. On a map (`fight` s a pack, `travel` s to the next, `monsters` of it): on an average monster of the pack while you
    fight it."""
    every = live_stats.value(GHORR_SET, "base_cooldown_modifiable_repeat_interval_ms", 2000.0) / 1000 / max(recovery, 1e-9)
    lives = live_stats.value(GHORR_SET, "base_secondary_skill_effect_duration", 6000.0) / 1000
    swarms = math.floor((duration - 1e-6) / every)
    walk = max(0.0, metres - boss_radius - FLY_REACH) / FLY_SPEED
    hits = max(0, math.floor((lives - walk) / FLY_CAST + 1e-9))
    if fight > 0:
        if recasts <= 0:
            return 0.0, "no Covenant cast"
        interval = 1 / recasts
        casts = math.ceil(fight / interval - 1e-9)  # (a pack fought for longer than the cooldown gets another)
        landed = [t for c in range(casts) for s in range(1, swarms + 1) for h in range(1, hits + 1)
                  if (t := c * interval + s * every + walk + h * FLY_CAST) < fight]
        whole = sum(min(FLY_WITHERED, fight - t) for t in landed) / fight
        packs = min(1.0, (fight + max(travel, 0.0)) / interval)
        return whole * packs / max(monsters, 1.0), (
            f"on a map: {len(landed)} hits land in a pack's {fight:.1f} s fight (a swarm every {every:.2g} s, the first hit "
            f"{every + walk + FLY_CAST:.1f} s in), {whole:.2f} Withered on average if each hit reached the whole pack; "
            f"{packs:.0%} of packs get a cast, and a hit is taken to reach 1 of the pack's {max(monsters, 1.0):.1f} monsters")
    stacks = max(recasts, 0.0) * swarms * hits * FLY_WITHERED
    return stacks, (f"{swarms} swarms a Covenant (one every {every:.2g} s, {lives:g} s each), {hits} hits each after a {walk:.1f} s "
                    f"walk, {FLY_WITHERED:g} s of Withered a hit, a Covenant every {1 / recasts if recasts > 0 else 0:.1f} s")


# ---------------------------------------------------------------------------------------------------------------------
# 4. Holyflame Link (The Hallowed Monarch; U34; an UNDERCOUNT to 0): "Linked targets Gain 2% of your maximum Life as added Fire
# Damage to Attacks", 49-69 added Fire Damage to Attacks at level 20 (8-11 at 1), "Linked Minions take 54% less Damage" (35 at 1)
# (HolyflameLinkPlayer; poe2db Holyflame_Link, read 24 Dec, the same lines; 2.9 Mana a second at level 20).
# One target a cast: its description, "Targets an Ally to apply a buff which Links you to them". (FIX1, U334) Two Links stand at
# once (seen in game, 30 Dec 2026: squire.LINKS_HELD), so it is given to the main minion skill's minions at 2 / their count (1 with
# one minion), as models.hallowed_monarch_model shares the crown's other line. Attacks only: PoB's Attack flag, so a minion that
# casts gains nothing.
# Caveats checked: the Mana it drains comes off, 2.9 a second for EACH Link (whether a second one costs its own is UNVERIFIED: the
# higher cost, at every level); no minion main skill: 0.
# Not counted: an Ally in a party. (SQUIRE2) Its "less Damage taken" is squire.link_taken's; and where squire.link_fire gives the
# Fire to the minion you Link (a lasting one, of the main skill or beside it), only the Mana is taken here: once, not twice.
HOLYFLAME, HOLYFLAME_SET, HOLYFLAME_ENTRY = "Holyflame Link", "HolyflameLinkPlayer", "model-missing8-holyflame-link"
HOLYFLAME_GRANT = re.compile(r"^Grants Skill: (?:Level .+? )?Holyflame Link$", re.I)
HOLYFLAME_MANA, ATTACK_FLAG = 2.9, 1  # (a second; PoB's ModFlag.Attack, Data/Global.lua 224)


def holyflame_link(texts: Iterable[str], main: Any, life: float, level: int, given: float = 0) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the crown's Links on the main skill's minions. `given`: how many Links squire.link_fire gave their Fire already."""
    from builder.search import models
    from builder.search.squire import LINKS_HELD

    if not any(HOLYFLAME_GRANT.match(str(t or "").strip()) for t in texts):
        return [], []
    if given:
        return [models.raw_mod("ManaDegen", "BASE", HOLYFLAME_MANA * given, tag=HOLYFLAME_ENTRY)], []
    label = f"{HOLYFLAME}: added Fire damage on the linked minions' attacks*"
    if main is None or not main.summon:
        return [], [{"label": label, "value": 0, "entry": HOLYFLAME_ENTRY, "confidence": "MEDIUM",
                     "basis": "the main skill makes no minions, so there is no minion to link: 0"}]
    count = max(models.minion_alive_count(main)[0], 1.0)
    links = min(LINKS_HELD, max(int(count), 1))
    low, high = (live_stats.value(HOLYFLAME_SET, f"flame_link_{end}_fire_attack_damage", typed, level)
                 for end, typed in (("minimum", 49.0), ("maximum", 69.0)))
    share = live_stats.value(HOLYFLAME_SET, "flame_link_added_fire_attack_damage_from_life_%", 2.0, level)
    less = -live_stats.value(HOLYFLAME_SET, "flame_link_minions_take_damage_+%_final", -54.0, level)
    own = share / 100 * max(life, 0.0)
    mods = [{**models.twin_mod({"name": n, "type": "BASE", "flags": ATTACK_FLAG}, (v + own) * links / count, HOLYFLAME_ENTRY),
             "minion": True} for n, v in (("FireMin", low), ("FireMax", high))]
    mods.append(models.raw_mod("ManaDegen", "BASE", HOLYFLAME_MANA * links, tag=HOLYFLAME_ENTRY))
    return mods, [{
        "label": label, "value": f"+{low + own:,.0f} to {high + own:,.0f} Fire a hit on {links} of {count:g}", "entry": HOLYFLAME_ENTRY,
        "confidence": "MEDIUM-LOW",
        "basis": (f"level {level}: {low:g}-{high:g} + {share:g}% of your {life:,.0f} Life, to Attacks, on {links} of the {count:g} minions "
                  f"counted (so {links}/{count:g} on each), for {HOLYFLAME_MANA:g} Mana a second a Link. {LINKS_HELD} Links at once were "
                  f"seen in game; more is UNVERIFIED. It also takes {less:g}% less Damage (counted in its deaths where it lasts)"),
        "play": f"Link {'your strongest' if links == 1 else 'your two strongest'} {main.name} minion{'s' if links > 1 else ''} and keep "
                f"{'it' if links == 1 else 'them'} near you. Without it 0"}]


# ---------------------------------------------------------------------------------------------------------------------
# 5. Serpent Bearer (Quatl's Molt; U33): "While active, store Venom while you Sprint. When your sprint ends, this skill is
# Triggered to unleash the stored Venom to damage and apply Necrotic Poison to enemies around you": 1,530 a second up to 7,629 at
# level 20 (10 up to 22 at level 1), Physical, 100% chance to Poison; "any number of Necrotic Poisons can affect a target"
# (KeywordPopups NecroticPoison); 1.5 m, up to 600% more area when full (poe2db Serpent_Bearer, read 24 Dec, the same lines).
# The headline of every boss fight sprints 0 (recovery.sprint_row's note, RESEARCH26 R26-22), and sprinting ends on any skill
# use, so it pays only when the venom of a second's sprint beats a second of the main skill. Said as a row with both numbers;
# scored 0, the lower reading. The venom's damage is unscaled here (PoB maps none of its stats: the build's Physical, Area and
# Poison modifiers aren't in the row, an UNDERCOUNT). On maps you sprint between packs anyway, so each pack can meet a nova: not
# counted (an UNDERCOUNT, named).
SERPENT, SERPENT_SET, SERPENT_ENTRY = "Serpent Bearer", "SerpentBearerPlayer", "model-missing8-serpent-bearer"
SERPENT_GRANT = re.compile(r"^Grants Skill: (?:Level .+? )?Serpent Bearer$", re.I)
POISON_SHARE, POISON_SECONDS = 0.2, 4.0  # (of the hit a second; the 1.0 data's PoisonHitDamagePercentPerMinute 1200, BasePoisonDuration 4)


def serpent_bearer(texts: Iterable[str], main_dps: float, level: int) -> list[dict]:
    """Notes: the venom nova's worth a second of sprinting, against the main skill's."""
    if not any(SERPENT_GRANT.match(str(t or "").strip()) for t in texts):
        return []
    gain = live_stats.value(SERPENT_SET, "serpent_bearer_gains_venom_per_minute", 91800.0, level) / 60
    most = live_stats.value(SERPENT_SET, "serpent_bearer_maximum_stored_poison_damage", 7629.0, level)
    seconds = most / gain if gain > 0 else 0.0
    nova = most * (1 + POISON_SHARE * POISON_SECONDS)
    second = nova / seconds if seconds > 0 else 0.0
    better = second > main_dps > 0
    return [{"label": f"{SERPENT}: the venom nova when a sprint ends (a play row)*", "value": 0, "entry": SERPENT_ENTRY,
             "confidence": "MEDIUM-LOW",
             "basis": (f"level {level}: a full {seconds:.1f} s sprint stores {most:,.0f} venom; its nova Hits for that much Physical "
                       f"and Poisons for {nova - most:,.0f} more, {second:,.0f} DPS for the time you sprint before your modifiers "
                       f"(not applied: PoB maps none of it). Your main skill deals {main_dps:,.0f} in that time, and sprinting "
                       "stops it, so the boss fight counts "
                       + ("0 all the same (the lower reading; an UNDERCOUNT here)" if better else "0")
                       + ". Not counted either: a nova for each pack you sprint up to on a map (an UNDERCOUNT)"),
             "play": (f"Sprint {seconds:.1f} s up to a pack or when the boss moves away, and stop beside it: {nova:,.0f} damage a "
                      "nova. Without it 0")}]


# ---------------------------------------------------------------------------------------------------------------------
# 6. Solerai's Spite (lineage support; U26): "Supported Skills cannot Ignite and Consumes Ignite on Hit to create Solerai's Sun,
# which spreads the Consumed Ignite and follows enemies" (GemEffects SoleraisSpiteSupport of 27643583;
# trigger_solerais_spite_orb_on_hit_vs_ignited_enemies, never_ignite; the Sun: 3 m Ignite radius, 5 s, a 1 s cooldown with 3
# stored uses; it lists no damage of its own). never_ignite and the consuming were read already (PoB's CannotIgnite;
# conditions.main_consumes: the boss's Ignite ends at the supported skill's next hit and he is immune to it for 1 s).
# What the Sun gives back follows the game's rule for spreading (KeywordPopups AilmentSpread, 27643583; the manager 24 Dec 22:08):
# "Spreading an ailment inflicts a new, matching ailment on another target, from the same source. The new ailment can potentially
# spread further, but never back to the same target twice." So:
# - BOSS ALONE: nothing. An Ignite taken from him never comes back to him (a row says what it would give otherwise: the gem's
#   sentence links the Consume and Ignite keywords, not this one, checked: its SupportText and solerais_spite_orb.csd).
# - BOSS WITH ADDS: an Ignite taken from an ADD is another chain and can reach him: one Sun for each add that dies within 3 m of
#   him (bosses.adds_near) and was Ignited first (1 - e^(-the other skills' Ignites a second x the add's Life / your DPS)), at most
#   one a second. It joins the other skills' Ignites on the boss (build.ailment_others), so his Ignited share and the Ignite's
#   damage both read it. The adds burning is worth no score in a boss fight (the preset sets their deaths, not your damage).
# - MAPPING: the members of the pack your skill doesn't reach burn with the matching Ignite, full strength, clear score only: one
#   Sun a pack, those within its 3 m (mechr1.ignite_spread_caught), from when an Ignite has landed and been consumed until the pack
#   is dead, at most 5 s. The members your skill does reach have theirs consumed again: not counted (the lower reading).
# UNVERIFIED: whether the new Ignite starts a full 5 s (taken as yes; packs die sooner). Patch 0.4.0: a spread Ignite needs no
# Flammability roll (the manager's note), so each Sun counts as one Ignite.
SOLERAI, SOLERAI_ENTRY = "Solerai's Spite", "model-missing8-solerais-spite"
SUN_SOURCE = "Solerai's Sun, from adds beside the boss"
SUN_RADIUS, SUN_SECONDS, SUN_EVERY = 3.0, 5.0, 1.0  # metres; seconds; its cooldown


def sun_from_adds(near: float, life: float, dps: float, ignites: float) -> tuple[float, str]:
    """(Ignites a second the boss gets from Suns made off adds, how): `near` adds dying within the Sun's reach of him a second, one
    add's `life`, your `dps` and the `ignites` a second the build's other skills make."""
    if min(near, life, dps, ignites) <= 0:
        return 0.0, ""
    alive = life / dps
    lit = 1.0 - math.exp(-ignites * alive)
    rate = min(near * lit, 1.0 / SUN_EVERY)
    return rate, (f"{SUN_SOURCE}: {near:.3f} adds a second die within {SUN_RADIUS:g} m of him, {lit:.0%} of them Ignited first "
                  f"({ignites:.2f} Ignites a second over the {alive:.2f} s one lives), each a new Ignite on him: {rate:.3f} a second")


def sun_on_boss(build, main_gems, stats: dict, others: list) -> tuple[list, str]:
    """([(name, a second, chance, seconds)], how) for conditions' list of other skills' Ignites: none without the support on the main
    skill, without another skill that Ignites, or on a map (its packs: sun_on_pack)."""
    from builder.search import bosses, objective, packs

    if SOLERAI not in main_gems or not others or SOLERAI_ENTRY in set(build.ctx.request.forbid_ledger_entries) or packs.is_mapping_build(build):
        return [], ""
    name = bosses.of(stats).name
    rate, how = sun_from_adds(bosses.adds_near(name, SUN_RADIUS)[0], bosses.add_life(name)[0],
                              objective.main_dps(getattr(build, "stats", None) or {}), sum(h * c for _, h, c, _ in others))
    return ([(SUN_SOURCE, rate, 1.0, SUN_SECONDS)] if rate > 0 else []), how


def sun_burn(fight: float, hits: float, ignites: float) -> float:
    """Seconds of a pack's `fight` its other members burn, on average: an Ignite lands (`ignites` a second), the main skill's next hit
    (`hits` a second) makes the Sun, and it lasts until the pack is dead, at most SUN_SECONDS."""
    left = fight - 1.0 / hits if hits > 0 else 0.0
    if left <= 0 or ignites <= 0:
        return 0.0
    return min(left - (1.0 - math.exp(-ignites * left)) / ignites, SUN_SECONDS)


def sun_on_pack(ignite: float, ignites: float, hits: float, size: float, targets: float, fight: float) -> tuple[float, str]:
    """(DPS a reached target for the clear score, how): the pack members the main skill doesn't reach, burning in the Sun."""
    from builder.search import mechr1, objective

    if min(ignite, ignites, hits, size, targets, fight) <= 0:
        return 0.0, "no other skill Ignites the pack, or no pack was read: 0"
    burn = sun_burn(fight, hits, ignites)
    caught = mechr1.ignite_spread_caught(SUN_RADIUS, targets, size, objective.PACK_RADIUS, 1.0 / targets)  # (one Sun)
    added = ignite * caught / targets * burn / fight
    return added, (f"your skill reaches {targets:.1f} of a pack of {size:.1f}; {caught:.1f} more stand within {SUN_RADIUS:g} m of the "
                   f"Sun and burn {burn:.2f} s of the pack's {fight:.1f} s (another skill's {ignites:.2f} Ignites a second, then your "
                   f"next hit), at the consumed Ignite's {ignite:,.0f} DPS: {added:,.1f} DPS a reached target, clear score only")


def solerai_spite(main_name: str, on_main: bool, hits: float, ignited: float | None, pack: tuple | None = None,
                  adds: str = "") -> list[dict]:
    """Notes for the three cases: `hits` the supported main skill's hits a second, `ignited` the boss's share; `pack` sun_on_pack's
    result on a map; `adds` sun_from_adds' words."""
    from builder.search import models, objective

    rule = ("the game's Spread rule (KeywordPopups AilmentSpread): a spread Ignite is a new, matching one, and never goes back to the "
            "enemy it came from")
    base = {"entry": SOLERAI_ENTRY, "play": "Ignite with another skill, hit with the supported one, and let the Sun follow the pack"}
    if pack is not None and on_main:
        added, how = pack
        note = {**base, "label": f"{SOLERAI}: the pack burning in the Sun (mapping)*", "value": f"{added:,.1f} DPS",
                "confidence": "LOW-MEDIUM",
                "basis": f"{how}. By {rule}. The members your skill reaches have theirs consumed again: not counted (lower)"}
        if added > 0:
            note[objective.CLEAR_ADDED_NOTE] = added
        return [note]
    last = 1 / hits if hits > 0 else 0.0
    higher = last / (last + models.CONSUME_IMMUNE) if on_main and hits > 0 else None
    now = "not read" if ignited is None else f"{ignited:.0%}"
    return [{**base, "label": f"{SOLERAI}: the Sun spreading the Ignite you consumed*", "value": 0, "confidence": "MEDIUM",
             "basis": (f"the boss is Ignited {now} of the fight as scored: "
                       + (f"{main_name}'s next hit" if on_main else "the supported skill's hit")
                       + f" consumes it, then he is immune for {models.CONSUME_IMMUNE:g} s. The Sun gives him nothing back: {rule}. "
                       + (adds + " (counted)" if adds else "An Ignite taken from an add can reach him: none counted (no add dies within "
                          f"{SUN_RADIUS:g} m of him at a known rate, or nothing else Ignites)")
                       + (f". ROW, only if this gem doesn't follow that rule (its own sentence doesn't link it): Ignited {higher:.0%} of "
                          "the fight" if higher is not None else "")
                       + f". Adds within {SUN_RADIUS:g} m burn at the same strength: no score in a boss fight")}]


# ---------------------------------------------------------------------------------------------------------------------
# 7. The Bat Idol (U41; an UNDERCOUNT to 0, limit 1, 1.0's ModRunes / SoulCoreStats; poe2db Bat_Idol, read 24 Dec, the same lines).
# Boots: "Drop Blood Ground while moving, dealing 25% of your maximum Life per second as Physical Damage"
# (bat_idol_drop_blood_ground_while_moving; the text is TWO lines on the item, so the first is matched). KeywordPopups
# BloodGround: Physical damage over time to enemies in it, 4 seconds by default; the drop's own size and seconds aren't stated.
# Read as the tool's other trails (conditions: Ignited and Shocked Ground while moving): laid where the boss stands as you walk or
# roll through him, so 0 when the build stands still and doesn't roll, and 0 when it fights from further than the ground reaches
# (taken as 2 m, Blade Plunge's and the Blood Fields', LOW). The strongest Blood Ground alone counts (r10_gemr1.
# blood_ground_dps, RESEARCH120 B33), so it adds only what it is beyond the build's others. Its damage isn't scaled by your
# modifiers (nothing says it is: the lower reading) but Coagulation's line names Blood Ground, so that applies. The boss's
# Physical reduction comes off; Armour doesn't lower damage over time.
# Also read: Blood Fever ("Your Blood Ground applies ...") and Satiated ("while standing on Blood Ground") take it as a ground.
# Not counted: packs you walk through (an UNDERCOUNT on maps).
# Sceptre: "Minions Leech 8% of Physical Attack Damage as Life" (minion_base_life_leech_from_physical_attack_damage_permyriad):
# one instance at a time (KeywordPopups Leech), less the boss's Leech resistance, for each of your Attacking minions against the
# boss's hits (assumptions.minion_heals). Bonded: "Minions Leeching Life from their Hits also causes you to Leech 25% of that much
# Life": one instance of yours at a time too, from the main skill's minions.
BAT_GROUND = re.compile(r"\bDrop Blood Ground while moving, dealing (\d+(?:\.\d+)?)% of your\b", re.I)
BAT_LEECH = re.compile(r"^Minions Leech (\d+(?:\.\d+)?)% of Physical Attack Damage as Life$", re.I)
BAT_SHARE = re.compile(r"\byou to Leech (\d+(?:\.\d+)?)% of that much Life\b", re.I)
BAT_GROUND_ENTRY, BAT_LEECH_ENTRY = "model-missing8-bat-idol-ground", "model-missing8-bat-idol-leech"
BAT_GROUND_RADIUS, BLOOD_GROUND_SECONDS = 2.0, 4.0


def bat_idol_ground(texts: Iterable[str], life: float, metres: float, still: bool, reduction: float,
                    others: Iterable[tuple[float, float, str]] = (), scale: tuple[float, str] = (1.0, "")
                    ) -> tuple[float, tuple[float, float] | None, list[dict]]:
    """(added DPS, (DoT a second, uptime) or None, notes) of the Blood Ground the boots drop: `metres` you fight the boss from,
    `still` the build stands still and doesn't roll, `reduction` his Physical reduction in %, `others` the build's other Blood
    Grounds as (DoT, uptime, name), `scale` Coagulation's factor."""
    from builder.search import r10_gemr1

    share = sum(float(m.group(1)) for t in texts if (m := BAT_GROUND.search(str(t or ""))))
    if share <= 0 or life <= 0:
        return 0.0, None, []
    dot = share / 100 * life * max(scale[0], 0.0) * (1 - min(max(reduction, 0.0), 100.0) / 100)
    label = "Bat Idol: Blood Ground dropped while moving*"
    why = ("the build stands still and doesn't roll" if still else
           f"you fight {metres:g} m from the boss, past the ground's {BAT_GROUND_RADIUS:g} m" if metres > BAT_GROUND_RADIUS else "")
    amount = (f"{share:g}% of your {life:,.0f} maximum Life a second as Physical damage over time"
              + (f", {scale[1]}" if scale[1] else "") + (f", less the boss's {reduction:g}% reduction" if reduction > 0 else "")
              + f" = {dot:,.0f}")
    if why:
        return 0.0, (dot, 0.0), [{
            "label": label, "value": 0, "entry": BAT_GROUND_ENTRY, "confidence": "MEDIUM",
            "basis": f"{amount}, but {why}, so none is laid under him: 0",
            "play": f"Walk or roll through the boss's spot every {BLOOD_GROUND_SECONDS:g} s: up to {dot:,.0f} DPS"}]
    pairs = [(o[0], o[1]) for o in others if number(o[0]) > 0 and number(o[1]) > 0]
    added = r10_gemr1.blood_ground_dps([(dot, 1.0), *pairs]) - r10_gemr1.blood_ground_dps(pairs)
    beside = (", ".join(f"{o[2]} ({number(o[0]):,.0f} a second, up {number(o[1]):.0%})" for o in others
                        if number(o[0]) > 0 and number(o[1]) > 0))
    return added, (dot, 1.0), [{
        "label": label, "value": f"{added:,.1f} DPS", "entry": BAT_GROUND_ENTRY, "confidence": "MEDIUM-LOW",
        "basis": (f"{amount}. You walk or roll through the boss's spot at least every {BLOOD_GROUND_SECONDS:g} s (Blood Ground's "
                  f"default time; the drop's own time and its {BAT_GROUND_RADIUS:g} m aren't stated: LOW)"
                  + (f". Only the strongest Blood Ground applies, beside {beside}" if beside else "")
                  + ". Your damage modifiers aren't applied to it, and packs you walk through aren't counted (UNDERCOUNTS)"),
        "play": (f"Walk or roll through the boss at least every {BLOOD_GROUND_SECONDS:g} s: {added:,.0f} DPS. Without it 0")}]


def minion_leech(row: dict, percent: float, resist: float) -> tuple[float, str]:
    """(Life a second one minion leeches from its own Physical Attack hits, how): its useRates `row`, the boss's Leech `resist`
    (0-1). A minion skill that isn't an Attack leeches 0; a Melee one is an Attack where the row doesn't say."""
    attack = row.get("minionAttack") if row.get("minionAttack") is not None else row.get("minionMelee")
    hit = max(number(row.get("minionPhysicalHit")), 0.0) * min(number(row.get("minionHitChance")) or 100.0, 100.0) / 100
    speed = max(number(row.get("minionSpeed")), 0.0)
    if percent <= 0 or not attack or hit <= 0 or speed <= 0:
        return 0.0, ""
    one = hit * percent / 100 * max(1.0 - resist, 0.0)
    rate = one * min(speed, 1.0)
    return rate, (f"it Leeches {percent:g}% of its {hit:,.0f} Physical Attack hit, less the boss's {resist:.0%} Leech resistance: "
                  f"{rate:,.0f} Life a second, one instance at a time (Bat Idol, MEDIUM)")


def bat_leech_percent(texts: Iterable[str]) -> float:
    return sum(float(m.group(1)) for t in texts if (m := BAT_LEECH.match(str(t or "").strip())))


def bat_leech_share(texts: Iterable[str], row: dict, resist: float, count: float) -> tuple[float, list[dict]]:
    """(Life a second YOU leech from the main skill's minions' Leech, notes): the Bonded line at one of its `count` minions."""
    texts = [str(t or "") for t in texts]
    share = sum(float(m.group(1)) for t in texts if (m := BAT_SHARE.search(t)))
    percent = bat_leech_percent(texts)
    if share <= 0:
        return 0.0, []
    each, how = minion_leech(row, percent, resist)
    mine = each * share / 100
    return mine, [{
        "label": "Bat Idol: you Leech part of what your minions Leech*", "value": f"{mine:,.1f} Life a second",
        "entry": BAT_LEECH_ENTRY, "confidence": "MEDIUM-LOW",
        "basis": (f"{share:g}% of what one minion Leeches ({how}). One instance of Life Leech at a time: with all "
                  f"{max(count, 1.0):g} minions' at once (not counted) {mine * max(count, 1.0):,.1f}" if mine > 0 else
                  "the main skill's minions Leech no Life (no Attack with Physical damage, or no \"Minions Leech\" line): 0"),
        "play": "Keep your Attacking minions on the boss"}]


# ---------------------------------------------------------------------------------------------------------------------
# 8. Viper's Pledge: "Regenerate 0.33 Life per second per 10 Corrupted Blood removed by your Hits Recently" (U40; an UNDERCOUNT to
# 0; life_regeneration_per_minute_per_10_corrupted_blood_removed_by_hits_recently 20 a minute). Recently is 4 s (KeywordPopups).
# The Corrupted Blood your hits remove a second is the extra Life the boss loses to it (KeywordPopups CorruptedBlood: losing Life
# "removes an equal amount of Corrupted Blood to double the amount of Life lost"): models.corrupted_blood_extra over all the
# build inflicts, with only the hits that can remove it (hits that inflict it can't), none while his Energy Shield is up.
# Given to PoB as "Regenerate N Life per second", as the Rage lines are, so your regeneration modifiers apply. Without any
# source of Corrupted Blood: 0. Not counted: packs (hits remove it from every enemy: an UNDERCOUNT on maps and with adds).
VIPER_REGEN = re.compile(r"^Regenerate (\d+(?:\.\d+)?) Life per second per (\d+) Corrupted Blood removed by your Hits Recently$", re.I)
VIPER_ENTRY, RECENT_SECONDS = "model-missing8-vipers-pledge-regeneration", 4.0


def viper_regen(texts: Iterable[str], inflict: float, hits: float, life: float, shield: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the Life regeneration from the Corrupted Blood your `hits` (DPS that can remove it) take off a boss of
    `life` / `shield`, `inflict` gained by him a second."""
    from builder.search import models

    per = sum(float(m.group(1)) / float(m.group(2)) for t in texts if (m := VIPER_REGEN.match(str(t or "").strip())))
    if per <= 0:
        return [], []
    removed = max(models.corrupted_blood_extra(inflict, hits, life, shield)[0], 0.0)
    rate = per * removed * RECENT_SECONDS
    note = {"label": "Viper's Pledge: Life Regeneration from Corrupted Blood your Hits remove*", "value": f"{rate:,.1f} Life/s",
            "entry": VIPER_ENTRY, "confidence": "MEDIUM",
            "basis": (f"your Hits remove {removed:,.0f} of the {inflict:,.0f} Corrupted Blood the boss gains a second, "
                      f"{removed * RECENT_SECONDS:,.0f} in the last {RECENT_SECONDS:g} s, at {per * 10:.3g} Life a second per 10; packs and "
                      "adds not counted (an UNDERCOUNT)" if rate > 0 else
                      "no Corrupted Blood on the boss that your Hits can remove: 0"),
            "play": "Keep Corrupted Blood on the boss (Blood Sacrifice, Ambushing Hits with the dagger) and keep hitting him. Without it 0"}
    return ([models.line("Regenerate 1 Life per second", rate, tag="VipersPledgeRegen")] if rate > 0 else []), [note]


# ---------------------------------------------------------------------------------------------------------------------
# 9. Surefooted Sigil: "Skills which leap into the air grant Agility when you land" (U40; grant_agility_for_X_units_travelled_on_
# landing). KeywordPopups Agility: "a Buff that grants you the benefits of Sprinting while active. The Buff lasts until you move 6
# metres". The leaping skills are the game's Jumping type. What it helps on a boss is the build's "while Sprinting" lines: whether
# those lines read Agility as Sprinting isn't said outright (UNVERIFIED), so they stay 0 as every sprint line in a boss fight
# (recovery.sprint_row) and the row names the ones that would be on. Its movement speed deals no damage.
AGILITY = re.compile(r"^Skills which leap into the air grant Agility when you land$", re.I)
AGILITY_ENTRY, WHILE_SPRINTING = "model-missing8-agility", re.compile(r"\bwhile Sprinting\b", re.I)


def agility_row(texts: Iterable[str], leaps: Iterable[str]) -> list[dict]:
    """Notes: what Agility would switch on, `leaps` the build's skills that leap."""
    texts = [str(t or "").strip() for t in texts]
    if not any(AGILITY.match(t) for t in texts):
        return []
    leaps, lines = list(dict.fromkeys(leaps)), list(dict.fromkeys(t for t in texts if WHILE_SPRINTING.search(t)))
    return [{"label": "Surefooted Sigil: Agility when a leap lands (a row)*", "value": 0, "entry": AGILITY_ENTRY, "confidence": "MEDIUM-LOW",
             "basis": ("no skill that leaps into the air: 0" if not leaps else
                       f"each {' or '.join(leaps)} landing gives the benefits of Sprinting until you have moved 6 m. "
                       + (f"Your lines that would then be on, counted 0 (the lower reading): {'; '.join(lines)}" if lines else
                          "You have no \"while Sprinting\" line, so on a boss it is movement speed alone")),
             "play": "Leap, then stay within 6 m of where you land to keep Agility"}]


# ---------------------------------------------------------------------------------------------------------------------
# 10. Hoarfrost (support; C4): "Supported Skills create chilling areas which deal Cold damage over time INSTEAD OF creating Ice
# Crystals" (its description; ice_crystals_are_hoarfrost, hoarfrost_cold_damage_to_deal_per_minute_per_1000_ice_crystal_life 500 =
# 8.33 a second per 1,000 Life the crystal would have). Two sides:
# - an OVERCOUNT: the crystals of a supported skill were still counted (their explosions on the main skill, Impales from them,
#   Splintering Ice's Fragments). Now none (assumptions.crystal_explosion_count, and hoarfrost_model for the makers that rate one
#   crystal a use themselves: Frozen Locus, Grim Pillars, Midnight Zenith).
# - an UNDERCOUNT to 0: the areas' Cold damage over time. ONE counts however many overlap (KeywordPopups Debuff), while the boss
#   stays in it. Unscaled by your modifiers (the lower reading). Its Chill isn't counted (its size isn't stated).
# (TRAIN194, A67-630, an OVERCOUNT) The areas are a skill of their own in the game's data, TriggeredHoarfrostPlayer, "[DNT-UNUSED]
# triggered_hoarfrost" in PoB: a Spell with the Hit type and no damage stat at all, so PoB let it Hit with whatever "Adds N Damage
# to Spells" the build has (33,957 DPS on the lane's own test build, main and join). The support's text gives it damage over time
# and no Hit: hoarfrost() switches its Hits off. (checked: every Hit-typed Spell of 27643583's Skills/*.lua that a gem grants, by the
# damage stats of its sets: the ten others without one take their damage from Bleeding, Mana, corpse Life or Physical, deal none
# by base_deal_no_damage, or are left for their damaging set, missing2.ZERO_SETS; scratch t194/nodmg/scan.py. One source.)
HOARFROST, HOARFROST_STAT, HOARFROST_SET = "Hoarfrost", "ice_crystals_are_hoarfrost", "SupportHoarfrostPlayer"
HOARFROST_ENTRY, HOARFROST_RADIUS = "model-missing8-hoarfrost", 1.0  # (m: a crystal's own size, not stated for the area: LOW)


def has_hoarfrost(build: Any, index: int) -> bool:
    """Whether the enabled group `index` holds Hoarfrost, so its skills make no Ice Crystals."""
    return any(g.get("index") == index and g.get("enabled", True)
               and any(x.get("name") == HOARFROST and x.get("enabled", True) for x in g.get("gems") or [])
               for g in build.groups())


def hoarfrost_model(maker: str, life: float, uses: float, seconds: float, stay: float, scored: bool, how: str
                    ) -> tuple[list[dict], list[dict]]:
    """(mods, notes): `maker`'s chilling areas, `life` its crystal's, `uses` a second of `seconds` each, `stay` the boss's share in
    one; `scored`: the main skill is scored on its crystal explosion, which no longer happens (its DPS taken off here)."""
    from builder.search import models

    per = live_stats.value(HOARFROST_SET, "hoarfrost_cold_damage_to_deal_per_minute_per_1000_ice_crystal_life", 500.0) / 60
    up = min(1.0, max(uses, 0.0) * max(seconds, 0.0))
    dps = per * max(life, 0.0) / 1000 * up * stay
    mods = ([models.added_input("Hoarfrost", dps)] if dps > 0 else []) + (
        [models.raw_mod("DPS", "MORE", -100.0, maker, tag=HOARFROST_ENTRY)] if scored else [])
    return mods, [{
        "label": f"{HOARFROST}: {maker}'s chilling areas instead of Ice Crystals*", "value": f"{dps:,.1f} DPS",
        "entry": HOARFROST_ENTRY, "confidence": "MEDIUM-LOW",
        "basis": (f"{per:.2f} Cold a second per 1,000 of a crystal's {life:,.0f} Life, one area counted, up {up:.0%} ({uses:.2f} uses "
                  f"a second, {seconds:g} s; {how}) x {stay:.0%} the boss in it. Your modifiers and its Chill aren't applied (an "
                  "UNDERCOUNT). The skill makes no Ice Crystals, so no crystal explosions, Impales or Fragments are counted for it"),
        "play": f"Lay {maker}'s areas under the boss. For crystal explosions, take {HOARFROST} out"}]


def hoarfrost(assume: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes): hoarfrost_model for each enabled group holding the support beside an Ice Crystal maker."""
    from builder.search import bosses, models

    build, mods, notes = assume.build, [], []
    boss = {"_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT,
            bosses.HELD_INPUT: getattr(build, "boss_held", None)}
    for group in build.groups():
        skills = group.get("skills") or []
        areas = next((x["name"] for x in skills if "hoarfrost" in str(x["name"]).lower()), None)
        if areas and not mods and group.get("enabled", True) and has_hoarfrost(build, group["index"]):  # (A67-630: once, by its name)
            mods.append(models.raw_mod("DealNoDamage", "FLAG", 1, areas, tag=HOARFROST_ENTRY))
        spot = next((i for i, x in enumerate(skills, 1) if x["name"] in models.ICE_CRYSTAL_SETS), 0)
        if not group.get("enabled", True) or not spot or not has_hoarfrost(build, group["index"]):
            continue
        maker, index = skills[spot - 1]["name"], group["index"]
        row = next(iter(build.call("useRates", indices=[index], actives=[spot])["rates"]), None) or {}
        on_main = main is not None and main.group == index
        if on_main:
            uses, how = number(models.at_main_share(stats, per_use=False).get("Speed")), "the main skill"
        else:
            uses, how = next(((u, w) for r, u, w in assume._side_rows(main.group if main is not None else None,
                                                                     lambda g, i=index: g["index"] == i, {maker})
                              if r.get("name") == maker), (0.0, "no use rate read from PoB"))
        seconds = number(row.get("duration")) or models.FROST_WALL_SECONDS
        stay = bosses.stay_share(boss, HOARFROST_RADIUS, seconds)[0]
        scored = (on_main and main.name == maker and maker not in models.CRYSTAL_WALLS
                  and main.stat_set in models.ICE_CRYSTAL_SETS.get(maker, ()))  # (the wall makers: crystal_explosion_count's 0)
        got = hoarfrost_model(maker, number(row.get("iceCrystalLife")), uses, seconds, stay, scored, how)
        mods, notes = mods + got[0], notes + got[1]
    return mods, notes


# ---------------------------------------------------------------------------------------------------------------------
# 11. Siren's Scales (Nightscale; C1; an UNDERCOUNT to 0): "While active, constantly drains your mana ..., reducing the amount of
# Physical and Cold Hit Damage taken": -61 Physical and -61 Cold Damage taken from Hits for 17 Mana a second at level 20 (-10 and
# 2.7 at 1). PoB maps none of its three stats (checked: SkillStatMap). Given to PoB as flat damage taken from Hits, and the drain
# as a Mana cost a second at the gem's own level. Taken as always on: a build out of Mana loses it (the Mana floors see the drain).
SIREN, SIREN_SET, SIREN_ENTRY = "Siren's Scales", "SirensScalesPlayer", "model-missing8-sirens-scales"
SIREN_GRANT = re.compile(r"^Grants Skill: (?:Level .+? )?Siren's Scales$", re.I)


def sirens_scales(texts: Iterable[str], level: int) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of the aura Nightscale grants at `level`."""
    from builder.search import models

    if not any(SIREN_GRANT.match(str(t or "").strip()) for t in texts):
        return [], []
    phys = live_stats.value(SIREN_SET, "skill_physical_damage_taken_+", -61.0, level)
    cold = live_stats.value(SIREN_SET, "skill_cold_damage_taken_+", -61.0, level)
    mana = live_stats.value(SIREN_SET, "skill_mana_degeneration_per_minute", 1023.0, level) / 60
    return [models.raw_mod("PhysicalDamageTakenWhenHit", "BASE", phys, tag=SIREN_ENTRY),
            models.raw_mod("ColdDamageTakenWhenHit", "BASE", cold, tag=SIREN_ENTRY),
            models.raw_mod("ManaDegen", "BASE", mana, tag=SIREN_ENTRY)], [{
        "label": f"{SIREN}: less Physical and Cold damage from Hits*", "value": f"{phys:g} Physical, {cold:g} Cold a hit",
        "entry": SIREN_ENTRY, "confidence": "MEDIUM-HIGH",
        "basis": f"level {level}: for {mana:.1f} Mana a second, taken as always on", "play": f"Keep {SIREN} on"}]


# ---------------------------------------------------------------------------------------------------------------------
# 12. Blazing Glare (Solerai's Radiance; C2; an UNDERCOUNT to 0): "When Hit, release a Nova of fiery vengeance, dealing Spell Fire
# Damage and Blinding enemies Hit": 366-548 Fire at level 20, 3 m, a 1 s cooldown (cast_when_hit_% 100). PoB builds the granted
# group but it is in no Full DPS. Its rate is the boss's own hits that land on you (boss_hits.gain_hits, the "when hit" pace), at
# most one a cooldown; its hit is PoB's (your modifiers, the boss's resistance). 0 when he stands past its reach.
# Not counted: packs around you (each hit by the Nova: an UNDERCOUNT with adds and on maps).
# (U451, LOOP1's N96; two UNDERCOUNTS) "Trigger this Spell when you're Hit" names no Enemy, and "Any damage that isn't damage over time
# is Hit damage" (KeywordPopups Hit, 27643583), so the hits a build deals ITSELF set it off too: own_hits' list, each at the build's own
# rate (the withdrawn 1.0.1 draft says the same of Gloomform's "if you are Hit while Sprinting": missing6, U153). And
# global_chance_to_blind_on_hit_% 100 (BlazingGlarePlayer) Blinds him for 4 s (KeywordPopups Blind): glare_blinded gives the Blinded box
# (conditions._skill_blind, a round behind) its share, which the same belt's two Blind lines ask for ("Ignites you inflict on Blinded
# targets deal Damage N% faster", "Targets Blinded by you cannot inflict Damaging Ailments"). poe2db Solerais_Radiance and Blazing_Glare
# (read 31 Dec 2026): the same words. POE2_GLARE_OWN=0: before (his hits alone, no Blind).
GLARE, GLARE_ENTRY, GLARE_RADIUS, GLARE_COOLDOWN = "Blazing Glare", "model-missing8-blazing-glare", 3.0, 1.0
GLARE_OWN = os.environ.get("POE2_GLARE_OWN", "1") != "0"
GLARE_BLIND = 4.0


def own_hits(build: Any, texts: Iterable[str]) -> tuple[list[tuple[float, str]], float]:
    """(U451) ([(hits a second you deal yourself, what does)], Queen's Procession's own over the fight, which come in bouts): from what the
    models keep on the build (two of them a round behind)."""
    from builder.search import parse11_lines

    def pair(name: str) -> tuple[float, float]:
        got = getattr(build, name, None) or (0.0, 0.0)
        return number(got[0]), max(number(got[1]), 0.0)

    swarm = pair("sprint_hurt")
    paid, burnt = pair("cost_damage"), pair("ignite_self_damage")
    died = getattr(build, "minion_died", None) or (0.0, "")
    attacks = (number(getattr(build, "attack_self_uses", 0.0))
               if any(parse11_lines.ATTACK_SELF_HIT.match(str(t or "").strip()) for t in texts) else 0.0)
    rows = [(burnt[1] if burnt[0] > 0 else 0.0, "the burn at each Ignite of yours"),
            (max(paid[1] - swarm[1], 0.0) if paid[0] - swarm[0] > 1e-9 else 0.0, "the Mana costs you take as damage"),
            (number(died[0]) if number(getattr(build, "self_damage", 0.0)) > 0 else 0.0, "the damage at each Minion's death"),
            (attacks, "the damage at each Attack you use"),
            (number(getattr(build, "step_hits", 0.0)), "Infernal Step's Fire damage at each use")]
    return [(rate, what) for rate, what in rows if rate > 0], swarm[1]


def glare_phases(steady: float, swarm: float = 0.0) -> list[tuple[float, float]]:
    """(U451) [(share of the fight, hits on you a second in it)]: `steady` all fight, and Queen's Procession's `swarm` hits a second (over
    the fight), which come one a tick while you sprint and none else, so that the cooldown eats most of them."""
    from builder.search.models import QP_TICK_10

    bout = min(max(swarm, 0.0) * QP_TICK_10, 1.0)
    return [(part, hits) for part, hits in ((1.0 - bout, max(steady, 0.0)), (bout, max(steady, 0.0) + 1.0 / QP_TICK_10)) if part > 0]


def glare_rate(phases: Iterable[tuple[float, float]], cooldown: float) -> float:
    """(U451) Novas a second over `phases`: the next hit after each cooldown."""
    return sum(part / (1.0 / hits + max(cooldown, 1e-9)) for part, hits in phases if hits > 0)


def glare_blinded(phases: Iterable[tuple[float, float]], cooldown: float, seconds: float) -> float:
    """(U451) The share of the fight the boss is Blinded by Novas that each Blind him for `seconds`: from one Nova to the next is the
    cooldown and a wait for a hit (random, 1 / hits on average); he is Blinded for the first `seconds` of it."""
    up = 0.0
    for part, hits in phases:
        if hits <= 0:
            continue
        wait = max(seconds - cooldown, 0.0)
        up += part * (min(seconds, cooldown) + (1.0 - math.exp(-hits * wait)) / hits) / (cooldown + 1.0 / hits)
    return min(up, 1.0)


def glare_blind(build: Any, seconds: float) -> tuple[float, str] | None:
    """(U451) (the share of the fight Blazing Glare's Blind is on the boss, how) from the last round's Novas; None without them."""
    got = getattr(build, "glare_novas", None)
    if not GLARE_OWN or not got:
        return None
    phases, cooldown = got
    up = glare_blinded(phases, cooldown, seconds)
    return (up, f"{GLARE}'s Nova Blinds him {glare_rate(phases, cooldown):.2f} times a second, {seconds:g} s each: {up:.0%} up") if up > 0 else None


def blazing_glare_model(hit: float, taken: float, cooldown: float, metres: float, reach: float, how: str,
                        rate: float | None = None) -> tuple[float, dict]:
    """(DPS, the note): one Nova of `hit` for each of the `taken` hits a second you take, one a `cooldown` (or at `rate`)."""
    every = max(cooldown or GLARE_COOLDOWN, 1e-9)
    if rate is None:
        rate = 1.0 / (1.0 / taken + every) if taken > 0 else 0.0  # (the next hit after the cooldown is over)
    dps = rate * max(hit, 0.0) if metres <= reach else 0.0
    why = (f"{hit:,.0f} a Nova (PoB's hit) x {rate:.2f} a second ({how}, one after each {every:.2g} s cooldown)" if dps > 0 else
           f"the boss stands {metres:g} m away, past its {reach:.1f} m: 0" if metres > reach else
           f"no hits taken ({how}) or no damage read from PoB: 0")
    return dps, {
        "label": f"{GLARE}: a Fire Nova when you're Hit*", "value": f"{dps:,.0f} DPS", "entry": GLARE_ENTRY,
        "confidence": "MEDIUM-LOW",
        "basis": f"{why}. Not counted: " + ("" if GLARE_OWN else "it Blinds what it hits, and ") + "adds around you are hit too (an UNDERCOUNT)",
        "play": "Stay within 3 m of the boss: it goes off by itself when he hits you"}


def blazing_glare(build: Any, stats: dict, metres: float, cut: Callable[[dict], Any] | None = None,
                  texts: Iterable[str] = ()) -> tuple[float, list[dict]]:
    """(DPS, notes) for the build's granted Blazing Glare, `stats` with the boss and the evade / block fields; its Novas are left on
    build.glare_novas for the Blinded box (U451)."""
    from builder.search import boss_hits, bosses

    build.glare_novas = None
    group = next((g for g in build.groups() if g.get("enabled", True)
                  and any(s.get("name") == GLARE for s in g.get("skills") or [])), None)
    if group is None:
        return 0.0, []
    at = next(i for i, s in enumerate(group["skills"], 1) if s.get("name") == GLARE)
    row = next(iter(build.call("useRates", indices=[group["index"]], actives=[at])["rates"]), None) or {}
    sets = build.call("setRates", index=group["index"], active=at).get("sets") or [{}]
    if group.get("fullDPS") and cut is not None and number(row.get("TotalDPS")) > 0:
        cut({GLARE: number(row.get("TotalDPS"))})  # (PoB's own rate, a use every cooldown: this one instead)
    taken, how = boss_hits.gain_hits(stats)
    cooldown = number(row.get("cooldown")) or GLARE_COOLDOWN
    reach = (number(row.get("areaRadius")) / 10 or GLARE_RADIUS) + bosses.hit_radius(stats)[0]
    hit = number(sets[0].get("AverageDamage"))
    if not GLARE_OWN:
        dps, note = blazing_glare_model(hit, taken, cooldown, metres, reach, how)
        return dps, [note]
    mine, swarm = own_hits(build, list(texts))
    phases = glare_phases(taken + sum(r for r, _ in mine), swarm)
    alone = glare_rate(glare_phases(taken), cooldown)
    if mine or swarm > 0:
        how += "".join(f" + {r:.2f} from {what}" for r, what in mine) + (
            f" + {swarm:.2f} from Queen's Procession's swarm, all while you sprint" if swarm > 0 else "")
    dps, note = blazing_glare_model(hit, taken, cooldown, metres, reach, how, glare_rate(phases, cooldown))
    if metres <= reach:
        build.glare_novas = (tuple(phases), cooldown)
        note["basis"] += (f". It Blinds him {glare_blinded(phases, cooldown, GLARE_BLIND):.0%} of the fight (4 s a Nova, before lines on "
                          "Blind Duration; counted in the Blinded state)")
        if mine or swarm > 0:
            note["basis"] += f". With the boss's hits alone: {alone:.2f} Novas a second, {alone * hit:,.0f} DPS"
            note["play"] += ", and when you hurt yourself: " + ", ".join(
                [what for _, what in mine] + (["Queen's Procession's swarm"] if swarm > 0 else []))
    return dps, [note]


# ---------------------------------------------------------------------------------------------------------------------
# 13. Assassin's Mark (C5; an UNDERCOUNT): "Hits against Marked target cause 35% increased Immobilisation buildup"
# (skill_buff_grants_enemy_immobilisation_buildup_+%, 25 at level 1): Freeze, Electrocute, Pin and Heavy Stun come sooner, and so do
# the Mark's own Activations. Given to the main skill for the share of the fight the boss is Marked: all of it less the time from
# each Activation (which Consumes the Mark) to the next Mark, its 1 s cooldown and 0.5 s use (the lower reading: the cooldown
# may be over by then). "increased", so it adds to your other increases.
MARK_SET, MARK_BUILDUP = "AssassinsMarkPlayer", "skill_buff_grants_enemy_immobilisation_buildup_+%"


def mark_buildup(level: int, acts: float, gap: float) -> tuple[float, float]:
    """(% increased Immobilisation buildup over the fight, the share the boss is Marked): `acts` Activations a second, each
    leaving him without a Mark for `gap` s."""
    share = min(1.0, max(0.0, 1.0 - max(acts, 0.0) * gap))
    return live_stats.value(MARK_SET, MARK_BUILDUP, 35.0, level) * share, share


# ---------------------------------------------------------------------------------------------------------------------
# 14. Raise Husk's Poisoned Ground (Grasp of Undeath; U97; an UNDERCOUNT to 0). "Trigger Raise Husk if a Minion is killed this
# way": in the steady state each cast drains the Husk the cast before it raised (parse8_lines.grasp_mods), so Husks die at your
# cast rate, and each leaves RaiseHuskTriggeredPoisonCloud: 2 m, 4 s, triggered_poison_cloud_base_chaos_damage_%_of_minion_
# maximum_life 10. No text of the game says whether that is 10% a second or in all (no description names the stat; poe2db's Raise
# Husk card, 24 Dec 2026, says Poisoned Ground without a number): in all, over its 4 s, is scored and 10% a second is the row.
# One cloud counts however many overlap (KeywordPopups Debuff: the same type doesn't stack).
# - A Husk's Life: PoB's monsterAllyLifeTable at its minion level (poe2db: gem level 20 = minion level 40) x 0.70 (MonsterVarieties
#   PlayerSummonedHusk LifeMultiplier) x your "Minions have N% increased / reduced maximum Life" lines (TRAIN194, A67-625, an
#   OVERCOUNT: the wand itself has 50% reduced, so its Husks were twice too big). It dies only when the drain (100% of your
#   maximum Life) is at least that much; else it stays for the next cast and no cloud comes.
# - A Husk lives one cast: at 1.25 s an attack and a walk to the boss it seldom hits, so its own hits stay 0 (the lower reading).
# - The Husk stands beside you, so the boss is in the cloud only when you fight within its 2 m plus his own radius.
# Caveats checked: the boss's Chaos resistance comes off; packs that walk into the cloud aren't counted (an UNDERCOUNT on maps).
HUSK_ENTRY = "model-missing8-husk-cloud"
HUSK_LIFE, HUSK_CLOUD_RADIUS, HUSK_CLOUD_SECONDS, HUSK_CLOUD_PERCENT = 0.70, 2.0, 4.0, 10.0


def husk_life(base: float, texts: Iterable[str]) -> float:
    """A Husk's maximum Life: `base` (its level's, x HUSK_LIFE) x the build's Minion Life lines."""
    from builder.search import models

    lines = [m for t in texts if (m := models.MINION_LIFE_LINE.match(str(t).strip()))]
    more = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1) for m in lines)
    return max(base * (1 + more / 100), 0.0)


def husk_cloud(life: float, husk: float, casts: float, metres: float, reach: float, resist: float) -> tuple[float, list[dict]]:
    """(DPS, notes): your maximum `life`, a Husk's Life `husk`, your drains a second `casts`, `metres` from the boss, the cloud's
    `reach` with his radius, his Chaos `resist` in %."""
    if husk <= 0 or life <= 0:
        return 0.0, []
    percent = live_stats.value("RaiseHuskTriggeredPoisonCloud", "triggered_poison_cloud_base_chaos_damage_%_of_minion_maximum_life",
                               HUSK_CLOUD_PERCENT)
    up = min(1.0, max(casts, 0.0) * HUSK_CLOUD_SECONDS)
    each = husk * percent / 100 * max(0.0, 1 - resist / 100) * up  # (the whole of one cloud)
    why = ("you don't cast the Spell that drains them" if casts <= 0 else
           f"a Husk has {husk:,.0f} Life and the drain takes your {life:,.0f}: it lives, so no cloud" if life < husk else
           f"you fight {metres:g} m from the boss, past the cloud's {reach:.1f} m" if metres > reach else "")
    dps = 0.0 if why else each / HUSK_CLOUD_SECONDS
    return dps, [{
        "label": "Raise Husk: Poisoned Ground when a drained Husk dies*", "value": f"{dps:,.1f} DPS", "entry": HUSK_ENTRY,
        "confidence": "LOW",
        "basis": (f"{why}: 0" if why else
                  f"each cast kills the last Husk ({casts:.2f} a second) and leaves a cloud: {percent:g}% of its {husk:,.0f} Life as "
                  f"Chaos over {HUSK_CLOUD_SECONDS:g} s, up {up:.0%}, less the boss's {resist:g}% resistance. If the {percent:g}% is a "
                  f"second (no text says): {each:,.0f} DPS") + ". A Husk's own hits aren't counted: it lives one cast",
        "play": f"Fight within {reach:.1f} m of the boss so the Husks die beside him"}]


# ---------------------------------------------------------------------------------------------------------------------
# 15. The cores of Volatile Dead and Bitter Dead on their way (U99; an UNDERCOUNT to 0): "a volatile core that seeks out enemies
# and Ignites enemies near it" / "bitter cores that seek out enemies and Chill enemies near them": each has a stat set "Core" whose
# damage is all "as though dealing" (146-218 Fire, 2,404-3,606 Cold at level 20, 1.5 m), so it never Hits. missing2.ZERO_SETS
# scores the Explosion set, and nothing read the Core.
# - How long a core flies beside him isn't in the export (no projectile table), so each core is taken to touch him once, as it
#   explodes on him (the lower reading): Ignited 4 s, Chilled 8 s from then.
# - The Ignite comes only while the boss holds 50% Flammability (conditions.no_hit_ignite, with the core's own), and only the
#   strongest Ignite counts (models.ground_life_ignite_model). The Chill needs the game's 30% floor.
# - Their size: PoB's own hit of the Core set with the boss's resistance taken back out, as PoB sizes an ailment.
# - Cores a second: the corpses the build has (models.corpse_model's rates, a round behind on build.core_rates); none, none.
# Packs: a core passes several monsters and leaves each Ignited or Chilled: not counted (an UNDERCOUNT with adds and on maps).
CORES = {"Volatile Dead": ("Ignite", "Fire", 4.0), "Bitter Dead": ("Chill", "Cold", 8.0)}
CORE_SET = "Core"


def core_rates(mods: Iterable[dict]) -> dict[str, float]:
    """{skill: cores a second} from models.corpse_model's trigger rates (the last one given counts, as PoB keeps it)."""
    return {m["skill"]: max(number(m.get("value")), 0.0) for m in mods
            if m.get("kind") == "SkillData" and m.get("key") == "triggerRate" and m.get("skill") in CORES}


def core_touch(name: str, rate: float, damage: float, threshold: float = 0.0) -> tuple[float, str]:
    """(share of the fight one of `name`'s cores leaves its ailment on the boss before any Flammability gate, how)."""
    ailment, kind, seconds = CORES[name]
    if rate <= 0 or damage <= 0:
        return 0.0, ""
    size = 100.0 * damage / threshold if threshold > 0 else 0.0
    if ailment == "Chill" and size < 30.0:
        return 0.0, (f"{name}'s cores Chill as though dealing {damage:,.0f} {kind}: a {size:.0f}% Chill on this boss, under the game's "
                     "30% floor: 0")
    up = min(1.0, rate * seconds)
    return up, (f"{name}'s cores ({rate:.2f} a second) {ailment} him as though dealing {damage:,.0f} {kind}, {seconds:g} s from the "
                f"moment each explodes: {up:.0%} of the fight")


def core_ailments(build: Any, stats: dict) -> tuple[list, tuple[float, str]]:
    """(Ignite pieces as conditions.ground_ignite takes them: (label, share, seconds, Fire), (share Chilled, how))."""
    rates = {n: r for n, r in (getattr(build, "core_rates", None) or {}).items() if number(r) > 0 and n in CORES}
    pieces, chill = [], (0.0, "")
    if not rates:
        return pieces, chill
    config = build.call("getConfig")["input"]
    for name, rate in rates.items():
        group, at = next(((g, i) for g in build.groups() if g.get("enabled", True)
                          for i, s in enumerate(g.get("skills") or [], 1) if s.get("name") == name), (None, 0))
        if group is None:
            continue
        ailment, kind, seconds = CORES[name]
        row = next((s for s in build.call("setRates", index=group["index"], active=at).get("sets") or []
                    if s.get("label") == CORE_SET), {})
        damage = number(row.get(f"{kind}HitAverage")) / max(1 - number(config.get(f"enemy{kind}Resist")) / 100, 0.05)
        up, how = core_touch(name, number(rate), damage, number(stats.get("EnemyAilmentThreshold")))
        if ailment == "Ignite" and up > 0:
            pieces.append((f"{name}'s cores", up, seconds, damage))
        elif ailment == "Chill" and how:
            chill = (up, how)
    return pieces, chill


# ---------------------------------------------------------------------------------------------------------------------
# 16. Two supports that step "per 5 Rage" (U98; either way): Prototype Seventeen "20% increased Critical Hit Chance per 5 Rage"
# (critical_strike_chance_+%_per_5_rage) and Medved's Felling "5% increased Attack Speed per 5 Rage" (support_medveds_felling_
# attack_speed_+%_per_5_rage, 1.0.0: supported_skill_...). models.rage_fraction already reads every step line of the player's own
# at the Rage path (E[floor(R / N)]); a support's line sits on the skill, where it isn't seen, so PoB read it at the average Rage,
# floored. Here the difference, on the main skill it supports. (checked: every "_rage" stat of the overlay's Skills/*.lua that
# SkillStatMap reads with a div: these two; second source: skills.txt's listing of 27643583.)
RAGE_STEPS = {
    "Prototype Seventeen": ("SupportPrototypeSeventeenPlayer", "critical_strike_chance_+%_per_5_rage", 20.0, "CritChance", ()),
    "Medved's Felling": ("SupportMedvedsFelling", "support_medveds_felling_attack_speed_+%_per_5_rage", 5.0, "Speed", ("Attack",))}
RAGE_STEP, RAGE_STEP_ENTRY = 5, "model-missing8-rage-step-support"


def rage_step_support(name: str, main: str, rage: float, path: dict | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the support `name`'s step line on `main` at the Rage path ({whole Rage: share of the time}) instead of at the
    average `rage`, floored. Nothing without a path (a steady Rage: PoB's step is right)."""
    from builder.search import models

    hist = {int(float(k)): number(v) for k, v in (path or {}).items() if number(v) > 0}
    total = sum(hist.values())
    if name not in RAGE_STEPS or total <= 0:
        return [], []
    stat_set, stat, typed, mod, flags = RAGE_STEPS[name]
    each = live_stats.value(stat_set, stat, typed)
    pob = math.floor(max(rage, 0.0) / RAGE_STEP + 0.0001)
    true = sum(share * (r // RAGE_STEP) for r, share in hist.items()) / total
    if abs(true - pob) < 1e-6:
        return [], []
    return [models.raw_mod(mod, "INC", each * (true - pob), main, tag="RageStepSupport", mod_flags=list(flags))], [{
        "label": f"{name}: its bonus per {RAGE_STEP} Rage over the Rage you really hold*", "entry": RAGE_STEP_ENTRY,
        "value": f"{each * true:.1f}% (PoB {each * pob:g}%)", "confidence": "MEDIUM",
        "basis": (f"your Rage swings around {rage:.1f}: {true:.2f} steps of {RAGE_STEP} on average, where PoB counts the {pob} of the "
                  "average"),
        "play": "Keep your Rage up"}]


def rage_steps(build: Any, main: str | None, rage: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of rage_step_support for each such support in the main skill's group. `main`: the main skill's name
    (Assumptions.main_skill). (MISSING11, POE2T38710) It was read as an object with a group: every build whose Rage swings stopped
    with an AttributeError."""
    path = getattr(build, "rage_path", None)
    if main is None or not path or not isinstance(path[0], dict):
        return [], []
    gems = {x.get("name") for x in (build.main_group() or {}).get("gems") or [] if x.get("enabled", True)}
    mods, notes = [], []
    for name in RAGE_STEPS:
        if name in gems:
            more, said = rage_step_support(name, main, rage, path[0])
            mods, notes = mods + more, notes + said
    return mods, notes


# ---------------------------------------------------------------------------------------------------------------------
# 17. The "Leave No Trace" coin (1.0.1's new suffix coin of Prospero's Blade): "Skills detonated by Detonators deal 10% more
# Damage" (an UNDERCOUNT to 0 without the Infiltrator node of that name, whose model reads its own 20% only: preview/
# infiltrator.leave_no_trace_model). The share of the main skill's damage a Detonator of the build sets off: a grenade set off
# before its fuse ends (that model's reading), or the part of models.DETONATED_SETS at the build's Detonators' own use rates.
# With the node too, its Fire area skills count as Detonators and its x1.2 is in the part already.
DETONATED_LINE = re.compile(r"^Skills detonated by Detonators deal (\d+(?:\.\d+)?)% more Damage$", re.I)
DETONATED_ENTRY = "model-missing8-detonated-coin"


def detonated_part(build: Any, main: Any, stats: dict, node: bool) -> tuple[float, str]:
    """(the share of `main`'s damage its Detonators set off, how); `node`: Leave No Trace is allocated."""
    from builder.preview import infiltrator
    from builder.search import models

    base, extra, parts = infiltrator._detonators(build, main)
    rate = base + (extra if node else 0.0)
    how = "; ".join(p for p in parts if node or "by Leave No Trace" not in p) or "no Detonator beside it"
    if rate <= 0:
        return 0.0, how
    if main.name not in models.DETONATED_SETS:
        if "Grenade" not in (infiltrator._gem(build, main.name).get("skillTypes") or []):
            return 0.0, f"{main.name} has no part a Detonator sets off"
        fuse = number(stats.get("DetonationTime")) or number(build.call("stats", fields=["DetonationTime"]).get("DetonationTime"))
        return min(1.0, rate * fuse), f"{how}: its grenades wait {fuse:.2f} s"
    plain_labels, label = models.DETONATED_SETS[main.name][:2]
    share = models.detonated_share(main.name, number(models.at_main_share(stats).get("Speed")), rate)
    skills = next((g.get("skills") or [] for g in build.groups() if g.get("index") == main.group), [])
    at = next((n for n, x in enumerate(skills, 1) if x.get("name") == main.name), 1)
    dps = {x.get("label"): number(x.get("TotalDPS")) for x in build.call("setRates", index=main.group, active=at).get("sets") or []}
    part = share * dps.get(label, 0.0) * (1 + infiltrator.DETONATED_MORE / 100 if node else 1.0)
    whole = max((dps.get(k, 0.0) for k in plain_labels), default=0.0) + part
    return (part / whole if whole > 0 else 0.0), f"{how}: its {label}"


def detonated_coin(percent: float, name: str, share: float, how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes): `percent` more damage on the `share` of the main skill `name` that Detonators set off."""
    from builder.search import models

    more = percent * share
    return ([models.raw_mod("DPS", "MORE", more, name, tag="DetonatedCoin")] if more > 0 else []), [{
        "label": "Leave No Trace coin: what Detonators set off deals more*", "value": f"{more:.1f}% more", "entry": DETONATED_ENTRY,
        "confidence": "LOW", "basis": f"{percent:g}% more on the {share:.0%} of {name}'s damage they set off ({how})",
        "play": f"Keep a Detonator skill going beside {name}"}]


# ---------------------------------------------------------------------------------------------------------------------
# 18. "Gain Deflection Rating equal to N% of Missing Armour" (Aerisvane's Wings, the row's "Pledge of Absolution"; U120; an
# UNDERCOUNT to 0). KeywordPopups MissingArmour: "the amount of Armour you have lost due to it being Broken ... While your Armour
# is Fully Broken, this is equal to the full amount of Armour you would have, if it was Unbroken". So it needs your Armour Broken:
# the build's own lines do that (parse5_lines.own_break, its self-Break lines and the boss's hits under them). Counted only while
# Fully Broken (the partial Break while it builds: a row), at the smaller of that model's two shares, its pace for a gain and for
# a cost. A boss's own skills that Break Armour aren't read (an UNDERCOUNT).
MISSING_ARMOUR = re.compile(r"^Gain Deflection Rating equal to (\d+(?:\.\d+)?)% of Missing Armour$", re.I)
MISSING_ARMOUR_ENTRY = "model-missing8-missing-armour"


def missing_armour(texts: Iterable[str], armour: float, broken: float, how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes): your unbroken `armour`, Fully Broken for the share `broken` of the fight."""
    from builder.search import models

    percent = sum(float(m.group(1)) for t in texts if (m := MISSING_ARMOUR.match(str(t).strip())))
    if percent <= 0:
        return [], []
    share = min(max(broken, 0.0), 1.0)
    rating = percent / 100 * max(armour, 0.0) * share
    climb = percent / 100 * max(armour, 0.0) * (share + (1 - share) / 2 if share > 0 else 0.0)
    return ([models.raw_mod("DeflectionRating", "BASE", rating, tag="MissingArmour")] if rating > 0 else []), [{
        "label": "Deflection Rating from your Missing Armour*", "value": f"+{rating:,.0f}", "entry": MISSING_ARMOUR_ENTRY,
        "confidence": "MEDIUM",
        "basis": (f"{percent:g}% of your {max(armour, 0.0):,.0f} Armour while it is Fully Broken, {share:.0%} of the fight ({how}); with the "
                  f"part Broken on the way there too: +{climb:,.0f}" if share > 0 else f"nothing Breaks your Armour ({how}): 0"),
        "play": "It works while your own Armour is Broken"}]


# ---------------------------------------------------------------------------------------------------------------------
# 19. Despoliation (U113; an UNDERCOUNT): "Fissures created by Empowered Attacks create Jagged Ground with a radius of 2 metres at
# the end of the Fissures". Assumptions.jagged_ground_share read the main skill's own Jagged Ground without it. One patch for each
# Empowered use of a main skill that makes Fissures (several Fissures a use: the lower reading), 4 s each with the build's Jagged
# Ground Duration, less the boss walking out (conditions.ground_stay). "at the end" may be the end of its time or of its length:
# both give one patch a use; that it lies at the boss is taken as for every Jagged Ground source (LOW).
# (checked: the fissure stats of 27643583's skills.txt listing: these four are the player's own Attacks that make them; the
# support-made craters are Triggered, so no Empowered use of yours; second source: PoB's gem tags.)
DESPOLIATION = re.compile(r"^Fissures created by Empowered Attacks create Jagged Ground with a radius of (\d+(?:\.\d+)?) metres?"
                          r" at the end of the Fissures$", re.I)
FISSURE_MAINS = ("Volcanic Fissure", "Molten Crash", "Fury of the Mountain", "Forge Hammer")


def despoliation(main: str | None, texts: Iterable[str], empowered: float, stats: dict) -> tuple[float, str]:
    """(share of the fight the boss stands in a patch from Despoliation, how): `empowered` Empowered uses a second."""
    from builder.search import conditions

    texts = [str(t).strip() for t in texts]
    radius = max((float(m.group(1)) for t in texts if (m := DESPOLIATION.match(t))), default=0.0)
    if radius <= 0 or main not in FISSURE_MAINS:
        return 0.0, ""
    if empowered <= 0:
        return 0.0, f"Despoliation: none of {main}'s uses is Empowered"
    inc = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
              for t in texts if (m := conditions.JAGGED_DURATION_LINE.search(t)))
    seconds = conditions.JAGGED_GROUND_SECONDS * max(0.0, 1 + inc / 100)
    up = min(1.0, empowered * seconds) * conditions.ground_stay(stats, radius, seconds, empowered)[0]
    return up, f"Despoliation: a {radius:g} m patch from each Empowered {main} ({empowered:.2f} a second, {seconds:g} s): {up:.0%}"


# ---------------------------------------------------------------------------------------------------------------------
# 20. Spring Forest (U114; an UNDERCOUNT): "Overgrow allied Plants in your Presence when you use a Flask". Every Plant standing
# when you drink is Overgrown from then on: with a drink every T s and Plants that last D s, a Plant is Overgrown for D / 2T of its
# time (D <= T), else 1 - T / 2D. The drinks are the build's own flask uses (passive_models.flask_uses). 0 when he stands outside
# your Presence. It joins models.overgrown_parts beside Toxic Bloom, as one more independent source.
SPRING_FOREST = re.compile(r"^Overgrow allied Plants in your Presence when you use a Flask$", re.I)


def flask_overgrow_share(uses: float, seconds: float) -> float:
    """The share of a Plant's time after the first drink it stands through."""
    if uses <= 0 or seconds <= 0:
        return 0.0
    reach = uses * seconds
    return reach / 2 if reach <= 1 else 1 - 1 / (2 * reach)


def flask_overgrow(build: Any, bloom: tuple) -> tuple:
    """Assumptions' build.bloom_overgrow with Spring Forest's share joined: (share, how, what)."""
    from builder.search import passive_models

    if not any(SPRING_FOREST.match(str(e["text"]).strip()) for e in build.call("sourceLines")["lines"]):
        return bloom
    read = build.call("stats", fields=["Duration", "PresenceRadius"])
    metres = number(build.call("getConfig")["input"].get("enemyDistance")) / 10
    if metres > number(read.get("PresenceRadius")) / 10:
        return bloom
    uses = sum(max(number(u), 0.0) for u, _ in passive_models.flask_uses(build).values())
    share = flask_overgrow_share(uses, number(read.get("Duration")))
    if share <= 0:
        return bloom
    said = f"Spring Forest: {uses:.3f} Flask uses a second over Plants that last {number(read.get('Duration')):.3g} s: {share:.0%}"
    old = number(bloom[0]) if bloom else 0.0
    return 1 - (1 - old) * (1 - share), "; ".join(filter(None, [f"Toxic Bloom {old:.0%}, {bloom[1]}" if old > 0 else "", said])), \
        "Overgrown where they stand"


# ---------------------------------------------------------------------------------------------------------------------
# 21. Dazzle eats the boss's Daze (found reading real_gaps.tsv's named wordings; an OVERCOUNT): "Dazed Enemies cannot Evade Hits
# from Supported Skills. Supported Skills Consume Daze on Hit" (consume_enemy_daze_to_always_hit, SupportDazzlePlayer, 27643583;
# it also carries cannot_daze). The search offers it: live.json calls it "live (inferred)", from its support weight alone. Whether
# players can get it is UNVERIFIED and doubtful: its SkillGems row has no CraftingTypes, no CraftingLevel and Tier 0, as the
# removed Overextend's, and poe2db's page (24 Dec 2026) shows no tier and no source, where Ancestral Call II's shows both.
# conditions' Dazed box kept the Daze of the build's other sources up as if nothing took it. Now each hit of a skill Dazzle supports
# takes the Daze off, the boss is immune to it for 1 s (KeywordPopups Consume, models.CONSUME_IMMUNE), and it waits for the next
# source. Not counted: that such a hit can't be Evaded (an UNDERCOUNT: the boss's own chance to evade a hit).
DAZZLE = "Dazzle"


def dazzle_hits(groups: Iterable[dict], main: str | None, hits: float, uses: dict[str, float]) -> float:
    """Hits a second that Consume the boss's Daze: the main skill's `hits`, and the other skills' `uses`, where Dazzle supports."""
    total = 0.0
    for g in groups:
        names = [x.get("name") for x in g.get("gems") or [] if x.get("enabled", True)]
        if g.get("enabled", True) and DAZZLE in names:
            total += hits if main in names else sum(max(number(uses.get(n)), 0.0) for n in names)
    return total


def daze_left(made: float, eaten: float, duration: float) -> float:
    """The most of the fight the boss is Dazed: `made` Dazes a second, `eaten` consuming hits a second."""
    from builder.search import models

    if eaten <= 0:
        return 1.0
    if made <= 0:
        return 0.0
    on = min(1 / eaten, duration)
    return on / (on + models.CONSUME_IMMUNE + 1 / made)


# ---------------------------------------------------------------------------------------------------------------------
# 22. Three flask nodes (U116; UNDERCOUNTS; PassiveSkills of 27643583). Read by flasks.Charges.of, so every flask reader has them.
# - Emergency Cork (life_flasks55): "40% of Life Flask Recovery applied Instantly when on Low Life"
#   (life_flask_recovery_amount_%_to_recover_instantly_while_on_low_life 40): joins flasks.instant_share while you are on Low Life
#   when you drink: all fight by reservation or a line (lowlife.all_fight), or because your Life costs outrun your regeneration
#   (poba4.mana_falls_low's rule, for Life). Otherwise 0: the tool keeps you healthy, and the boss's hits taking you to Low Life
#   aren't read. Its "Remove Bleeding ..." is read already (boss_hits.REMOVE_BLEED_ON_FLASK). Its "Remove Corrupted Blood ..." stays
#   0: boss_hits.corrupted_blood_loss_10 counts what is inflicted a second, and a drink only takes off what is held just then, at
#   most one dose (an UNDERCOUNT against Atziri).
# - The Cup Runneth Over (life_flasks60): "Mana Flask Effects are not removed when Unreserved Mana is Filled if used while on Low
#   Mana" (mana_flask_effects_not_removed_at_full_mana_if_used_while_on_low_mana): flasks.full_pool_cap is lifted for a build whose
#   Mana falls to Low Mana (the same rule as its "more Recovery if used while on Low Mana" reader). Its uses stay held to the dips
#   below full. Its other line is r10_models10.MANA_LOW_CHARGES.
# - Eye for Trouble (shadow_stealth1): "30% increased Flask Charges gained on kill from High Alert Enemies": on the charges of the
#   adds killed, for the share of the fight your Stealth keeps them on High Alert (stealth.high_alert_share, a round behind). Its
#   other line is stealth.STEALTH_SIDE_LINES'.
LOW_LIFE_INSTANT = re.compile(r"^(\d+(?:\.\d+)?)% of Life Flask Recovery applied Instantly when on Low Life$", re.I)
MANA_KEPT_LOW = re.compile(r"^Mana Flask Effects are not removed when Unreserved Mana is Filled if used while on Low Mana$", re.I)
ALERT_CHARGES = re.compile(r"^(\d+(?:\.\d+)?)% increased Flask Charges gained on kill from High Alert Enemies$", re.I)
FLASK_NODES_ENTRY = "model-missing8-flask-nodes"


def flask_nodes(build: Any, gain: Any, texts: Iterable[str]) -> Any:
    """flasks.Charges `gain` with the three nodes' lines (the note above): low_life_instant, mana_kept_low, alert_kill_inc."""
    from dataclasses import replace

    from builder.search import lowlife, poba4

    texts = [str(t).strip() for t in texts]
    instant = sum(float(m.group(1)) for t in texts if (m := LOW_LIFE_INSTANT.match(t)))
    kept = any(MANA_KEPT_LOW.match(t) for t in texts)
    alert = sum(float(m.group(1)) for t in texts if (m := ALERT_CHARGES.match(t)))
    if not (instant or kept or alert):
        return gain
    request = getattr(getattr(build, "ctx", None), "request", None)
    if FLASK_NODES_ENTRY in set(getattr(request, "forbid_ledger_entries", None) or ()):
        return gain
    if instant > 0 and (poba4.mana_falls_low(gain.life_cost, gain.life_regen)
                        or lowlife.all_fight(texts, build.call("stats", fields=list(lowlife.FIELDS)))["Life"][0]):
        gain = replace(gain, low_life_instant=instant)
    if kept and poba4.mana_falls_low(gain.mana_cost, gain.mana_regen):
        gain = replace(gain, mana_kept_low=True)
    if alert > 0 and gain.add_kills > 0:
        share = min(max(number((getattr(build, "stealth_entries", None) or {}).get("alert")), 0.0), 1.0)
        gain = replace(gain, alert_kill_inc=alert * share)
    return gain


def flask_node_notes(texts: Iterable[str], gain: Any) -> list[dict]:
    """The three nodes' rows."""
    texts = [str(t).strip() for t in texts]
    rows = []

    def row(label: str, value: str, basis: str) -> None:
        rows.append({"label": label, "value": value, "entry": FLASK_NODES_ENTRY, "confidence": "MEDIUM", "basis": basis, "play": ""})

    if instant := sum(float(m.group(1)) for t in texts if (m := LOW_LIFE_INSTANT.match(t))):
        on = gain.low_life_instant > 0
        row("Life Flask recovery at once on Low Life*", f"{instant:g}% at once" if on else "0",
            "you drink on Low Life: your Life is reserved or spent down to it" if on else
            f"you aren't on Low Life when you drink; on Low Life {instant:g}% would come at once (the boss's hits taking you there "
            "aren't counted)")
    if any(MANA_KEPT_LOW.match(t) for t in texts):
        row("Mana Flask effect kept at full Mana*", "kept" if gain.mana_kept_low else "0",
            "your Mana costs outrun your regeneration, so you drink on Low Mana" if gain.mana_kept_low else
            "your Mana never falls to Low Mana, so the effect still ends at full Mana")
    if alert := sum(float(m.group(1)) for t in texts if (m := ALERT_CHARGES.match(t))):
        row("Flask Charges from High Alert kills*", f"{gain.alert_kill_inc:.1f}% increased on kills",
            f"{alert:g}% for the share of the fight your Stealth keeps enemies on High Alert; only kills give charges, so 0 with no adds")
    return rows


# ---------------------------------------------------------------------------------------------------------------------
# 23. Oath of the Brotherhood (U115; an UNDERCOUNT; PassiveSkills criticals29, collect_all_remnants_in_presence_when_losing_stealth):
# "Collect all Remnants in your Presence when Stealth breaks". Every Stealth entry ends in a break (your Ambush, a hit or being
# seen), so the breaks come at the build's own entries (stealth's build.stealth_entries, a round behind). A Remnant that lasts D s
# is still there at the next break for min(1, breaks a second x D) of them (even breaks), if it lies in your Presence: those at the
# boss when he stands inside it, those that land around you (Into the Breach, Wildwood's Gifts) by area. It joins the shares you
# walk over; no walking is saved in the figures (a labelled part of the play note).
OATH = re.compile(r"^Collect all Remnants in your Presence when Stealth breaks$", re.I)


def oath_share(build: Any, texts: Iterable[str], life: float, spread: float = 0.0, distance: float = 0.0) -> tuple[float, str]:
    """(share of the Remnants Oath of the Brotherhood collects, how): each lasts `life` s, lying anywhere within `spread` m of
    you, or `distance` m away (without a spread)."""
    if not any(OATH.match(str(t).strip()) for t in texts):
        return 0.0, ""
    rate = max(number((getattr(build, "stealth_entries", None) or {}).get("rate")), 0.0)
    presence = number(build.call("stats", fields=["PresenceRadius"]).get("PresenceRadius")) / 10
    inside = min(1.0, (presence / spread) ** 2) if spread > 0 else float(distance <= presence)
    share = min(1.0, rate * max(life, 0.0)) * inside
    return share, (f"Oath of the Brotherhood: {rate:.3f} Stealth breaks a second over {life:g} s Remnants, {inside:.0%} of them in your "
                   f"{presence:.1f} m Presence: {share:.0%}")


def with_oath(share: float, oath: float) -> float:
    """`share` collected by walking joined with Oath's, as independent."""
    return 1 - (1 - min(max(share, 0.0), 1.0)) * (1 - min(max(oath, 0.0), 1.0))


# ---------------------------------------------------------------------------------------------------------------------
# 24. Prospero's Coins, three suffixes (U117; Mods of 27643583):
# - Righteous Bastion (gain_guard_equal_to_%_of_damage_blocked_on_block 10-12; the Knight's notable of the same name has 25): "Gain
#   Guard for 4 seconds equal to N% of Damage Blocked" (an UNDERCOUNT: nothing read either). recovery.event_guard's row, at the
#   boss's hits the build Blocks and one blocked hit's size after your mitigation, as the "damage Blocked Recouped as Mana" reader
#   has both (the lower reading of "Damage Blocked").
# - Shaper of Winter (physical_damage_can_chill): "Physical Damage from Hits also Contributes to Chill Magnitude" (an UNDERCOUNT:
#   PoB reads "All Damage from Hits Contributes ..." only; ModParser's flags for one type sit under Chilling Conflux and Glorious
#   Madness). Its own flag for the type, PhysicalCanChill, unconditional.
# - Sunder the Flesh: "+N% to Spell Critical Hit Chance" (PoB reads it) and "Maximum base Critical Hit Chance for Spells is 15%"
#   (base_spell_critical_strike_chance_cap_is_15%; an OVERCOUNT: nothing read the cap). The main Spell's own base (SpellCritChance
#   of its stat set) with every "+N% to (Spell) Critical Hit Chance" line stops at 15%. Side skills' aren't capped here. A
#   weapon's own "+N% to Critical Hit Chance" is its Attacks' alone (local_critical_strike_chance; PoB's Item.lua takes it into
#   the weapon), so it isn't in the Spell's base and cuts nothing (TRAIN194, A67-626, an UNDERCOUNT: spell_crit_texts).
# Reaper ("Consume all Power Charges when you enter Stealth to gain equivalent Reaper's Touch"): the charges it spends are the
# charge model's (conditions.REAPER, A67-609), its Reaper's Touch is section 26's.
BLOCK_GUARD = re.compile(r"^Gain Guard for (\d+(?:\.\d+)?) seconds equal to (\d+(?:\.\d+)?)% of Damage Blocked$", re.I)
PHYSICAL_CHILLS = re.compile(r"^Physical Damage from Hits also Contributes to Chill Magnitude$", re.I)
SPELL_CRIT_CAP = re.compile(r"^Maximum base Critical Hit Chance for Spells is (\d+(?:\.\d+)?)%$", re.I)
SPELL_CRIT_ADDED = re.compile(r"^\+(\d+(?:\.\d+)?)% to (?:Spell )?Critical Hit Chance$", re.I)
REAPER_COIN = re.compile(r"^Consume all Power Charges when you enter Stealth to gain equivalent Reaper's Touch$", re.I)
COINS_ENTRY = "model-missing8-coins"


def spell_crit_texts(source_lines: Iterable[dict]) -> list[str]:
    """The build's lines (bridge.sourceLines) without a weapon's own "+N% to Critical Hit Chance"."""
    return [e["text"] for e in source_lines
            if not (str(e.get("source") or "").startswith("item:Weapon") and SPELL_CRIT_ADDED.match(e["text"].strip())
                    and "spell" not in e["text"].lower())]


def blocked_hits(hit: dict) -> tuple[float, float]:
    """(one blocked boss hit's damage after your mitigation, blocked hits a second), as Assumptions.hit_rates reads both."""
    from builder.search import boss_hits, objective

    _, _, deflect = objective.boss_taken(hit)
    weights = boss_hits.taken_weights(hit)
    size = sum(max(number(hit.get(f"{t}TakenHit")), 0.0) * weights[t] for t in objective.RECOVERY_DAMAGE_TYPES) * deflect
    return size, boss_hits.block_share(hit) / objective.benefit_every(hit)


def block_guard(texts: Iterable[str], size: float, rate: float) -> tuple[float, float, str] | None:
    """(Guard a blocked hit grants, its seconds, how) of the BLOCK_GUARD lines; None without one."""
    found = [m for t in texts if (m := BLOCK_GUARD.match(str(t).strip()))]
    if not found:
        return None
    percent = sum(float(m.group(2)) for m in found)
    return percent / 100 * max(size, 0.0), max(float(m.group(1)) for m in found), (
        f"{percent:g}% of the {size:,.0f} damage a blocked hit holds (after your mitigation: the lower reading), {rate:.3f} of the "
        "boss's hits Blocked a second")


def coin_lines(texts: Iterable[str], base: float, spell: str | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of Shaper of Winter and Sunder the Flesh's cap. `spell`: the main skill where it is a Spell, `base` its own
    base Critical Hit Chance in % (0: not read)."""
    from builder.search import models

    texts, mods, notes = [str(t).strip() for t in texts], [], []

    def row(label: str, value: str, basis: str, confidence: str = "MEDIUM") -> None:
        notes.append({"label": label, "value": value, "entry": COINS_ENTRY, "confidence": confidence, "basis": basis, "play": ""})

    if any(PHYSICAL_CHILLS.match(t) for t in texts):
        mods.append(models.raw_mod("PhysicalCanChill", "FLAG", 1, tag="ShaperOfWinterCoin"))
        row("Physical damage Chills too*", "counted", "your hits' Physical damage adds to the Chill they inflict")
    caps = [float(m.group(1)) for t in texts if (m := SPELL_CRIT_CAP.match(t))]
    if caps and spell:
        added = sum(float(m.group(1)) for t in texts if (m := SPELL_CRIT_ADDED.match(t)))
        over = max(base + added - min(caps), 0.0) if base > 0 else 0.0
        if over > 0:
            mods.append(models.raw_mod("CritChance", "BASE", -over, spell, tag="SpellCritCap"))
        row("Spells' base Critical Hit Chance is capped*", f"-{over:.2f}%" if over > 0 else "0",
            f"{spell}'s own {base:g}% and your +{added:g}% against the cap of {min(caps):g}%" if base > 0 else
            f"{spell}'s own base wasn't read, so no cap was applied")
    return mods, notes


# ---------------------------------------------------------------------------------------------------------------------
# 25. Covered in Ash under 1.0 (found reading U118's Spirit of Ngamahu; an OVERCOUNT and an UNDERCOUNT). KeywordPopups CoverInAsh:
# "a debuff which causes 100% increased Flammability magnitude inflicted on the target. Unless otherwise stated, this debuff lasts
# for 4 seconds"; second source: BuffDefinitions cover_in_ash, whose one stat is flammability_magnitude_+%_inflicted_on_self
# (Covered in Frost's still holds cold_damage_taken_+%). PoB's box gives 20% increased Fire Damage taken (0.5's effect;
# CalcPerform 819-821), so under 1.0 the box stays off (conditions.ash_box). Its lines ("Cover Enemies in Ash when they Hit you",
# CoverInAshWhenHitUnique__1) are on no unique of PoB's 1.0 lists (checked: Uniques/*.lua of the overlay and vendored; the
# item's trade listing UNVERIFIED), so their Flammability isn't read (an UNDERCOUNT, said in the box's row).
# Ashcaller's Spirits do cover him (SpiritOfNgamahuSpell cover_in_ash_on_hit_% 100): how often a Spirit casts is in no data, so the
# lower reading is one cover of 4 s a Spirit (12 s each); the row has a Spirit that keeps him covered. PoB scales his Flammability
# by the enemy's SelfIgniteChance (CalcOffence 5619-5621).
ASH_SECONDS, ASH_FLAMMABILITY = 4.0, 100.0
ASH_ENTRY = "model-missing8-covered-in-ash"


def ash_cover(spirits: float, how: str, spirit_seconds: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for `spirits` Spirits of Ngamahu up on average, each lasting `spirit_seconds`."""
    from builder.search import models

    if spirits <= 0 or spirit_seconds <= 0:
        return [], []
    share = min(1.0, spirits * ASH_SECONDS / spirit_seconds)
    return [models.raw_mod("SelfIgniteChance", "INC", ASH_FLAMMABILITY * share, tag="CoveredInAsh", enemy=True)], [{
        "label": "Spirits of Ngamahu Cover the boss in Ash*", "value": f"+{ASH_FLAMMABILITY * share:.0f}% Flammability on him",
        "entry": ASH_ENTRY, "confidence": "LOW",
        "basis": (f"{ASH_FLAMMABILITY:g}% increased Flammability magnitude for {ASH_SECONDS:g} s from each Spirit, {share:.0%} of the fight ({how}). "
                  f"If a Spirit keeps casting on him: {min(1.0, spirits):.0%} (how often one casts is in no data)"),
        "play": "Hit the boss with Ancestrally Boosted Fire Spells: each makes a Spirit that Covers him in Ash"}]


# ---------------------------------------------------------------------------------------------------------------------
# 26. Reaper's Touch on maps (A67-609, AUDIT112; an UNDERCOUNT to 0: every reader said "nothing on the boss" and none counted it
# on a map). KeywordPopups ReapersTouch (27643583): "You can have up to 100 Reaper's Touch. You lose 1 Reaper's Touch if able when
# Hitting a Normal or Magic target to give that Hit Culling Strike and infinite Culling Strike threshold. All Reaper's Touch is lost
# if you go 15 seconds without gaining any": one Hit kills one Normal or Magic monster, whatever Life it has.
# Its sources (checked: every Stats id with "reaper" and "touch" and where Mods, PassiveSkills, the skill stat sets and BuffDefinitions
# use it, 27643583, plus KeywordPopups' Killstreak and DeathsChords; second source poe2db Reapers_Touch, ledger
# no-effect-reapers-touch-gain):
# - "Gain N per Power of slain Rare or Unique Enemies" (the Assassin's notable, Deathblow): a Rare has 5 Power (KeywordPopups Power);
# - "Gain N when you Hit a Rare or Unique Enemy with Unarmed Attacks" (gloves): the main skill's Hits on each Rare of a pack;
# - the Reaper coin: the Power Charges it consumes at your Stealth entries (the charge model's, a round behind);
# - Death's Harp's Chords: the 6th gives 2 and the 7th repeats it, 4 every 7 uses of the main Projectile Attack while you fight;
# - Soul Collector: Killstreak 60 gives 20, once an area. How much Power an area holds: packs.area_power (MISSING11; LOW. Before, 1,000).
# Whole packs (THE USER's rule), played: one area's packs (that Power of monsters, the map mix's own shares and pack size, seeded, so the
# same build always reads the same) Hit by Hit, once with the touches and once without. A touch kills a Normal or Magic monster in one
# Hit; a Rare still takes its Life, and with several targets it is the Rare that sets the pack's time (A67-612, AUDIT112, an OVERCOUNT:
# a formula that shared every monster's Life among the targets gave x1.45 where x1.09 is right). You Hit the first monsters until they
# are dead, or turn a free Hit to the next one at once: both are played and the smaller gain counts. The ratio of the two fights
# shortens the clear score's own (objective.CLEAR_ADDED_NOTE: the clear score alone).
# Caveats checked: your own Hits only (a minion main spends none), a main without Hits spends none, a monster that dies to one Hit
# anyway saves nothing, a boss takes none of it (Unique) and his adds die at the boss preset's pace whatever kills them. Map bosses'
# 20 Power isn't counted as a source (an UNDERCOUNT). You don't choose whom to Hit first (the Rare first would feed the rest: a play
# this doesn't read, an UNDERCOUNT).
REAPERS_ENTRY = "model-missing8-reapers-touch"
TOUCH_SLAIN = re.compile(r"^Gain (\d+(?:\.\d+)?) Reaper's Touch per Power of slain Rare or Unique Enemies$", re.I)
TOUCH_UNARMED = re.compile(r"^Gain (\d+(?:\.\d+)?) Reaper's Touch when you Hit a Rare or Unique Enemy with Unarmed Attacks$", re.I)
TOUCH_NODE = "Reaper's Touch"
TOUCH_MOST, TOUCH_SECONDS = 100.0, 15.0
STREAK_TOUCHES = 20.0
STREAK_AT, CHORDS = 60.0, 7  # (the Killstreak milestone; every 7th use of the Harp's Projectile Attack repeats the 6th's 2)
TOUCH_STEPS = 10  # (the most steps a Normal's Life is played in; one area and 10 steps read within 2.3% of twelve areas and 40 steps)


def reaper_entries(build: Any, texts: Iterable[str]) -> float:
    """Stealth entries a second that consume the Power Charges (the Reaper coin; 0 without it)."""
    if not any(REAPER_COIN.match(str(t).strip()) for t in texts):
        return 0.0
    return max(number((getattr(build, "stealth_entries", None) or {}).get("rate")), 0.0)


def touch_lines(entries: Iterable[dict], have: Iterable[str]) -> dict[str, float]:
    """{"slain": N, "unarmed": N, "coin": 0 or 1} summed over the build's lines; the Assassin's notable counts once whether its line
    is in them (a 1.0 tree) or only its node is held (`have`, the tool's own Assassin)."""
    out = {"slain": 0.0, "unarmed": 0.0, "coin": 0.0}
    node = False
    for e in entries:
        text = str(e.get("text") or "").strip()
        if m := TOUCH_SLAIN.match(text):
            out["slain"] += float(m.group(1))
            node = node or TOUCH_NODE.lower() in str(e.get("source") or "").lower()
        elif m := TOUCH_UNARMED.match(text):
            out["unarmed"] += float(m.group(1))
        elif REAPER_COIN.match(text):
            out["coin"] = 1.0
    if TOUCH_NODE in set(have) and not node:
        out["slain"] += 1.0
    return out


class TouchGains(NamedTuple):
    """What a build gains Reaper's Touch from: `slain` for each Power of a slain Rare, `unarmed` a Hit on a Rare, `coin` at each Stealth
    entry, one every `entry` s, Death's Chords, Soul Collector's 20 an area."""
    slain: float = 0.0
    unarmed: float = 0.0
    coin: float = 0.0
    entry: float = 0.0
    chords: bool = False
    streak: bool = False


@number_cache(maxsize=16)
def _area(shares: tuple, size: float, whole: float) -> tuple:
    """One area's packs until its `whole` Power is met: each (a number in [0, 1) for the targets' fraction, its monsters' rarities)."""
    from builder.search import packs as pack_mod

    rnd, power, packs = random.Random(8000), 0.0, []
    names, weights = zip(*shares)
    while power < whole:
        count = max(int(size) + (rnd.random() < size - int(size)), 1)
        pack = tuple(rnd.choices(names, weights)[0] for _ in range(count))
        power += sum(pack_mod.MONSTER_POWER[r] for r in pack)
        packs.append((rnd.random(), pack))
    return tuple(packs)


def _play_area(packs: tuple, life: float, hit: float, uses: float, targets: float, travel: float, gains: TouchGains,
               stay: bool) -> tuple[float, float, float]:
    """(seconds spent fighting, Reaper's Touch gained, spent) over an area: `life` a Normal monster's, `hit` one use's damage to each of its
    `targets`, `travel` s between packs. `stay`: you Hit the same monsters until all of them are dead."""
    from builder.search import packs as pack_mod

    lives = {r: life * x for r, x in pack_mod.RARITY_LIFE.items()}
    step = max(int(life / (TOUCH_STEPS * hit)), 1)  # (tiny Hits several at a time: at most this part of a Normal's Life a step)
    now = fight = gained = spent = bank = power = 0.0
    last, entry, use = -math.inf, gains.entry or math.inf, 0
    for part, pack in packs:
        # (at least one: under 1 target, where only number_cache's slope asks, some packs were hit by nobody and never fell: A67-676's class)
        want, waiting, batch = max(int(targets) + (part < targets - int(targets)), 1), [[r, lives[r]] for r in pack], []
        while waiting or batch:
            if not stay or not batch:
                while waiting and len(batch) < want:
                    batch.append(waiting.pop())
            now += step / uses
            fight += step / uses
            got = 0.0
            while entry <= now:
                got, entry = got + gains.coin, entry + gains.entry
            if gains.chords:
                got += 2.0 * sum(n % CHORDS in (0, CHORDS - 1) for n in range(use + 1, use + step + 1))
            use += step
            if now - last > TOUCH_SECONDS:
                bank = 0.0
            for m in batch:
                if bank + got >= 1 and m[0] != "Rare":
                    bank, spent, m[1] = bank - 1, spent + 1, 0.0
                    continue
                m[1] -= hit * step
                if m[0] == "Rare":
                    got += gains.unarmed * step + (gains.slain * pack_mod.MONSTER_POWER["Rare"] if m[1] <= 0 else 0.0)
            before = power
            power += sum(pack_mod.MONSTER_POWER[m[0]] for m in batch if m[1] <= 0)
            if gains.streak and before < STREAK_AT <= power:
                got += STREAK_TOUCHES
            if got > 0:
                last, gained, bank = now, gained + got, min(bank + got, TOUCH_MOST)
            batch = [m for m in batch if m[1] > 0]
        now += travel
    return fight, gained, spent


@number_cache(maxsize=512)
def _plain_uses(shares: tuple, size: float, hits: float, targets: float, stay: bool, whole: float) -> float:
    """Uses the area's packs take without Reaper's Touch, a Normal's Life being `hits` Hits (whatever your pace or the walk)."""
    return _play_area(_area(shares, size, whole), hits, 1.0, 1.0, targets, 0.0, TouchGains(), stay)[0]


@number_cache(maxsize=512)
def _touch_ratio(shares: tuple, size: float, life: float, hit: float, uses: float, targets: float, travel: float,
                 gains: TouchGains, whole: float) -> tuple[float, float, float]:
    area, rows = _area(shares, size, whole), []
    met = sum(r != "Rare" for _, pack in area for r in pack)
    for stay in (True, False) if targets > 1 else (True,):
        fight, gained, spent = _play_area(area, life, hit, uses, targets, travel, gains, stay)
        plain = _plain_uses(shares, size, life / hit, targets, stay, whole) / uses
        rows.append((max(plain / fight, 1.0), gained / (fight + travel * len(area)), spent / max(met, 1)))
    return min(rows)


def touch_ratio(shares: dict, size: float, life: float, damage: float, uses: float, targets: float, travel: float,
                gains: TouchGains, whole: float = 1000.0) -> tuple[float, float, float]:
    """(how many times faster the packs fall with Reaper's Touch, touches gained a second, the share of the Normal and Magic monsters
    they kill): `life` an average monster's, `damage` a second to each target, `whole` the area's Monster Power. Inputs held to 3 figures, so near builds share it."""
    from builder.search import packs

    if min(size, life, damage, uses, targets) <= 0 or not any(gains):
        return 1.0, 0.0, 0.0

    def short(x: float) -> float:
        return float(f"{x:.3g}")
    normal = life / sum(s * packs.RARITY_LIFE[r] for r, s in shares.items())
    return _touch_ratio(tuple((r, round(s, 3)) for r, s in shares.items()), round(size, 1), short(normal), short(damage / uses), short(uses),
                        round(min(max(targets, 1.0), size), 1), short(travel), TouchGains(*(short(float(x)) for x in gains[:4]), *gains[4:]), short(whole))


def touch_factor(ratio: float, damage: float, targets: float, uses: float) -> float:
    """The damage factor with which the clear score's own fight (objective.clear_score: Life / damage + 1 / uses, a use at least a
    tenth) ends `ratio` times sooner."""
    from builder.search import objective

    alone = objective.MONSTER_LIFE / damage
    left = max((alone + 1 / uses) / max(ratio, 1.0) - 1 / uses, 0.1 / uses)
    return max(alone / left, 1.0)


def reapers_touch(build: Any, main: Any, entries: list[dict], main_types: set[str]) -> list[dict]:
    """The row of the build's Reaper's Touch, its worth on a map riding on it for the clear score; [] without a source."""
    from builder.preview import assassin
    from builder.search import conditions, objective, packs, parse6_lines

    if main is None:
        return []
    have = assassin.allocated(build)
    lines = touch_lines(entries, have)
    chords = parse6_lines.chords_on([str(e.get("text") or "") for e in entries], main_types)
    streak = assassin.SOUL_COLLECTOR in have
    if not any(lines.values()) and not chords and not streak:
        return []
    note = {"label": "Reaper's Touch: one Hit kills a Normal or Magic monster (maps)*", "value": 0, "entry": REAPERS_ENTRY,
            "confidence": "LOW", "play": ""}
    if not packs.is_mapping_build(build):
        return [{**note, "confidence": "HIGH", "basis": (
            "counted when you ask for a mapping build. A boss is Unique, and the game spends Reaper's Touch on Normal and Magic "
            "monsters only; his adds die at the boss preset's pace here whatever kills them")}]
    fields = [p + f for p in ("", "Minion.") for f in (*packs.KILL_FIELDS, *objective.CLEAR_PARTS)]
    stats = {**build.call("stats", fields=[*fields, "EffectiveMovementSpeedMod", packs.USE_SHARE, "LedgerUnarmedMelee"]),
             **packs.own_chains(build), **(build.boss_stats or {})}
    cycle = packs.clear_cycle(stats)
    if not cycle:
        return [{**note, "basis": "the build's clear couldn't be read (no damage yet)"}]
    if objective.per_second(stats, "Minion.") > objective.per_second(stats):
        return [{**note, "basis": f"{main.name}'s damage is its minions', and only your own Hits spend Reaper's Touch: 0"}]
    if number(stats.get("LedgerNoHit")) or max(number(stats.get("TotalDPS")), number(stats.get("AverageDamage"))) <= 0:
        return [{**note, "basis": f"{main.name} doesn't Hit, and only Hits spend Reaper's Touch: 0"}]
    parts = objective.clear_estimate(stats, cycle["damage"])
    uses = parts["uses_per_second"]
    spent, entered = [number(x) for x in (((getattr(build, "consume_all", None) or {}).get("Power") or {}).get(conditions.REAPER) or (0, 0))[:2]]
    coin = spent / entered if lines["coin"] and spent > 0 and entered > 0 else 0.0
    unarmed = lines["unarmed"] if number(stats.get("LedgerUnarmedMelee")) > 0 else 0.0
    gains = TouchGains(lines["slain"], unarmed, coin, 1 / entered if coin else 0.0, chords, streak)
    ratio, gained, share = touch_ratio(cycle["shares"], cycle["size"], objective.MONSTER_LIFE, cycle["damage"], uses,
                                       parts["targets"], cycle["travel"], gains, packs.area_power(stats))
    if gained <= 0:
        return [{**note, "basis": "you have a source of Reaper's Touch, but this build gains none of it (no Power Charges at a Stealth "
                                  "entry, or a main skill that isn't Unarmed): 0"}]
    factor = touch_factor(ratio, cycle["damage"], parts["targets"], uses)
    words = [w for w, on in ((f"{lines['slain']:g} for each Power of a slain Rare", lines["slain"]), ("your Unarmed Hits on Rares", unarmed),
                             (f"the Reaper coin's {coin:.1f} Power Charges every {gains.entry:.1f} s", coin),
                             ("Death's Chords, 4 every 7 uses", chords), (f"Soul Collector's {STREAK_TOUCHES:g} an area", streak)) if on]
    note.update(value=f"packs fall x{ratio:.2f} as fast", basis=(
        f"{gained:.2f} gained a second ({'; '.join(words)}): {share:.0%} of the Normal and Magic monsters die to one Hit, whatever their Life; "
        f"a Rare doesn't, and it sets the pace of a wide skill. An area's packs played Hit by Hit with and without them, {parts['targets']:.1f} "
        "monsters a use. Counted in the clear score only"),
        play="Hit packs with a skill that reaches many monsters: each Normal or Magic monster hit spends one and dies")
    return [{**note, objective.CLEAR_ADDED_NOTE: cycle["damage"] * (factor - 1)}]
