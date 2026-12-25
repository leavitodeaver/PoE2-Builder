"""MISSING8 (24 Dec 2026): rows of MISSING_LIST.md its lane took from MISSING3, MISSING5 and MISSING7.

Each section names its lines (their game stat ids, game 27643583), what was read before, the build-side sources that change
the number ("Caveats checked"), and how sure it is. Nothing here is a flat rate: a mechanic the build doesn't feed counts 0,
with a note that says so.
"""
from __future__ import annotations

from typing import Any, Iterable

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
