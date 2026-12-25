"""MISSING8 (24 Dec 2026): rows of MISSING_LIST.md its lane took from MISSING3, MISSING5 and MISSING7.

Each section names its lines (their game stat ids, game 27643583), what was read before, the build-side sources that change
the number ("Caveats checked"), and how sure it is. Nothing here is a flat rate: a mechanic the build doesn't feed counts 0,
with a note that says so.
"""
from __future__ import annotations

import math
import re
from typing import Any, Callable, Iterable

from builder.search import live_stats
from builder.search.models import number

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
    gem = (build.ctx.gems.get(main.name) or {}) if main is not None else {}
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
                row, uses, how = next((r for r in assume._side_rows(main_index, lambda g, i=index: g["index"] == i)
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
        attack = "Attack" in set((build.ctx.gems.get(maker) or {}).get("skillTypes") or [])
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
            uses, uses_how = next(((u, w) for r, u, w in assume._side_rows(main_index, lambda g, i=index: g["index"] == i)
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
# the boss; the Covenant is pressed only when its buff reaches the main skill (covenant.reaches), so a Chaos hitter without
# damage over time doesn't press it for the Withered alone (an UNDERCOUNT). Not counted: the swarm's own small hit (its number
# at your level isn't in the export: an UNDERCOUNT). Read a round behind (build.ghorr_withered), like the other shares.
GHORR_SET, GHORR_ENTRY = "CovenantOfGhorrPlayer", "model-missing8-ghorr-swarm"
FLY_SPEED, FLY_REACH, FLY_CAST, FLY_WITHERED = 0.8, 0.6, 1.0, 2.0  # m a second, m, s, s
COVENANT_BUFFS = {
    "Covenant of Beidat": ("CovenantOfBeidatPlayer", "skill_buff_grants_spell_damage_+%_final"),
    "Covenant of Ghorr": (GHORR_SET, "skill_buff_grants_damage_over_time_+%_final"),
    "Covenant of K'Tash": ("CovenantOfKtashPlayer", "skill_buff_grants_minion_damage_+%_final")}


def covenant_buff(name: str, level: int, typed: float = 10.0) -> float:
    """The % more of a Covenant's buff at the skill's level, from the newest export."""
    return live_stats.value(*COVENANT_BUFFS[name], typed, level)


def swarm_withered(recasts: float, recovery: float = 1.0, metres: float = 0.0, boss_radius: float = 0.0,
                   duration: float = 10.0) -> tuple[float, str]:
    """(Withered stacks the swarms keep on the boss on average over the fight, how): `recasts` Covenants a second, `recovery`
    the cooldown recovery, the boss's middle `metres` from where the swarms appear."""
    every = live_stats.value(GHORR_SET, "base_cooldown_modifiable_repeat_interval_ms", 2000.0) / 1000 / max(recovery, 1e-9)
    lives = live_stats.value(GHORR_SET, "base_secondary_skill_effect_duration", 6000.0) / 1000
    swarms = math.floor((duration - 1e-6) / every)
    walk = max(0.0, metres - boss_radius - FLY_REACH) / FLY_SPEED
    hits = max(0, math.floor((lives - walk) / FLY_CAST + 1e-9))
    stacks = max(recasts, 0.0) * swarms * hits * FLY_WITHERED
    return stacks, (f"{swarms} swarms a Covenant (one every {every:.2g} s, {lives:g} s each), {hits} hits each after a {walk:.1f} s "
                    f"walk, {FLY_WITHERED:g} s of Withered a hit, a Covenant every {1 / recasts if recasts > 0 else 0:.1f} s")


# ---------------------------------------------------------------------------------------------------------------------
# 4. Holyflame Link (The Hallowed Monarch; U34; an UNDERCOUNT to 0): "Linked targets Gain 2% of your maximum Life as added Fire
# Damage to Attacks", 49-69 added Fire Damage to Attacks at level 20 (8-11 at 1), "Linked Minions take 54% less Damage" (35 at 1)
# (HolyflameLinkPlayer; poe2db Holyflame_Link, read 24 Dec, the same lines; 2.9 Mana a second at level 20).
# One target: its description, "Targets an Ally to apply a buff which Links you to them" (whether two casts keep two Links up
# isn't stated by either: UNVERIFIED, so ONE minion holds it, the lower reading). It is given to the main minion skill's minions
# at 1 / their count, as models.hallowed_monarch_model shares the crown's other line. Attacks only: PoB's Attack flag, so a
# minion that casts gains nothing.
# Caveats checked: the Mana it drains comes off (2.9 a second, taken at every level: the higher cost); no minion main skill: 0.
# Not counted: the linked minion's "less Damage taken" (its survival; an UNDERCOUNT), an Ally in a party.
HOLYFLAME, HOLYFLAME_SET, HOLYFLAME_ENTRY = "Holyflame Link", "HolyflameLinkPlayer", "model-missing8-holyflame-link"
HOLYFLAME_GRANT = re.compile(r"^Grants Skill: (?:Level .+? )?Holyflame Link$", re.I)
HOLYFLAME_MANA, ATTACK_FLAG = 2.9, 1  # (a second; PoB's ModFlag.Attack, Data/Global.lua 224)


def holyflame_link(texts: Iterable[str], main: Any, life: float, level: int) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the crown's Link on one of the main skill's minions."""
    from builder.search import models

    if not any(HOLYFLAME_GRANT.match(str(t or "").strip()) for t in texts):
        return [], []
    label = f"{HOLYFLAME}: added Fire damage on one linked minion's attacks*"
    if main is None or not main.summon:
        return [], [{"label": label, "value": 0, "entry": HOLYFLAME_ENTRY, "confidence": "MEDIUM",
                     "basis": "the main skill makes no minions, so there is no minion to link: 0"}]
    count = max(models.minion_alive_count(main)[0], 1.0)
    low, high = (live_stats.value(HOLYFLAME_SET, f"flame_link_{end}_fire_attack_damage", typed, level)
                 for end, typed in (("minimum", 49.0), ("maximum", 69.0)))
    share = live_stats.value(HOLYFLAME_SET, "flame_link_added_fire_attack_damage_from_life_%", 2.0, level)
    less = -live_stats.value(HOLYFLAME_SET, "flame_link_minions_take_damage_+%_final", -54.0, level)
    own = share / 100 * max(life, 0.0)
    mods = [{**models.twin_mod({"name": n, "type": "BASE", "flags": ATTACK_FLAG}, (v + own) / count, HOLYFLAME_ENTRY),
             "minion": True} for n, v in (("FireMin", low), ("FireMax", high))]
    mods.append(models.raw_mod("ManaDegen", "BASE", HOLYFLAME_MANA, tag=HOLYFLAME_ENTRY))
    return mods, [{
        "label": label, "value": f"+{low + own:,.0f} to {high + own:,.0f} Fire a hit on 1 of {count:g}", "entry": HOLYFLAME_ENTRY,
        "confidence": "MEDIUM-LOW",
        "basis": (f"level {level}: {low:g}-{high:g} + {share:g}% of your {life:,.0f} Life, to Attacks, on one of the {count:g} minions "
                  f"counted (so 1/{count:g} on each), for {HOLYFLAME_MANA:g} Mana a second. Whether you can link more than one is "
                  f"UNVERIFIED. Not counted: it also takes {less:g}% less Damage"),
        "play": f"Link your strongest {main.name} minion and keep it near you. Without it 0"}]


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
# which spreads the Consumed Ignite and follows enemies" (trigger_solerais_spite_orb_on_hit_vs_ignited_enemies, never_ignite; the
# Sun: 3 m Ignite radius, 5 s, a 1 s cooldown with 3 stored uses; it lists no damage of its own).
# Already read: never_ignite (PoB's CannotIgnite), and the consuming (the support adds SkillConsumesIgnite, which conditions.
# main_consumes / side_consumes count: the boss's Ignite ends at the supported skill's next hit and he is immune to it for 1 s).
# Not read: the Sun giving that Ignite back. Neither the game's text nor poe2db (Solerais_Spite and Solerais_Sun, read 24 Dec)
# says whether it Ignites the enemy it was taken from, how fast it spreads, or whether the Ignite keeps its strength, so the
# boss's share of the fight Ignited stays the lower one (0 added) and the higher is a row: with a Sun beside him he is Ignited
# again as soon as the 1 s is over. Adds and packs within its 3 m would burn with the same Ignite: not counted (an UNDERCOUNT).
SOLERAI, SOLERAI_ENTRY = "Solerai's Spite", "model-missing8-solerais-spite"


def solerai_spite(main_name: str, on_main: bool, hits: float, ignited: float | None) -> list[dict]:
    """Notes: what Solerai's Sun would give back, `hits` the supported main skill's hits a second, `ignited` the boss's share."""
    from builder.search import models

    last = 1 / hits if hits > 0 else 0.0
    higher = last / (last + models.CONSUME_IMMUNE) if on_main and hits > 0 else None
    now = "not read" if ignited is None else f"{ignited:.0%}"
    return [{"label": f"{SOLERAI}: the Sun spreading the Ignite you consumed*", "value": 0, "entry": SOLERAI_ENTRY,
             "confidence": "LOW",
             "basis": (f"the boss is Ignited {now} of the fight as scored: "
                       + (f"{main_name}'s next hit" if on_main else "the supported skill's hit")
                       + f" consumes it, then he is immune for {models.CONSUME_IMMUNE:g} s. Whether the Sun (3 m, 5 s) Ignites him "
                         "again isn't said by the game's text or poe2db, so nothing is added"
                       + (f"; if it does, he is Ignited {higher:.0%} of the fight" if higher is not None else "")
                       + ". Adds and packs within 3 m would burn too: not counted (an UNDERCOUNT)"),
             "play": "Ignite with another skill, hit with the supported one, and let the Sun follow the pack"}]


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
                                                                     lambda g, i=index: g["index"] == i)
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
# Not counted: the Blind it gives him, and packs around you (each hit by the Nova: an UNDERCOUNT with adds and on maps).
GLARE, GLARE_ENTRY, GLARE_RADIUS, GLARE_COOLDOWN = "Blazing Glare", "model-missing8-blazing-glare", 3.0, 1.0


def blazing_glare_model(hit: float, taken: float, cooldown: float, metres: float, reach: float, how: str) -> tuple[float, dict]:
    """(DPS, the note): one Nova of `hit` for each of the `taken` hits a second you take, one a `cooldown`."""
    every = max(cooldown or GLARE_COOLDOWN, 1e-9)
    rate = 1.0 / (1.0 / taken + every) if taken > 0 else 0.0  # (the next hit after the cooldown is over)
    dps = rate * max(hit, 0.0) if metres <= reach else 0.0
    why = (f"{hit:,.0f} a Nova (PoB's hit) x {rate:.2f} a second ({how}, one after each {every:.2g} s cooldown)" if dps > 0 else
           f"the boss stands {metres:g} m away, past its {reach:.1f} m: 0" if metres > reach else
           f"no hits taken ({how}) or no damage read from PoB: 0")
    return dps, {
        "label": f"{GLARE}: a Fire Nova when you're Hit*", "value": f"{dps:,.0f} DPS", "entry": GLARE_ENTRY,
        "confidence": "MEDIUM-LOW",
        "basis": f"{why}. Not counted: it Blinds what it hits, and adds around you are hit too (UNDERCOUNTS)",
        "play": "Stay within 3 m of the boss: it goes off by itself when he hits you"}


def blazing_glare(build: Any, stats: dict, metres: float, cut: Callable[[dict], Any] | None = None) -> tuple[float, list[dict]]:
    """(DPS, notes) for the build's granted Blazing Glare, `stats` with the boss and the evade / block fields."""
    from builder.search import boss_hits, bosses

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
    dps, note = blazing_glare_model(number(sets[0].get("AverageDamage")), taken, number(row.get("cooldown")), metres,
                                    (number(row.get("areaRadius")) / 10 or GLARE_RADIUS) + bosses.hit_radius(stats)[0], how)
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
