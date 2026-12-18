"""Rain of Steel (R10 NEWD1; 1.0.0 line 68 "New Skill: Rain of Steel."). poe2db's 1.0 page (read 8 Dec 2026, provisional
until the 11 Dec game files): "Build Glory by Heavy Stunning enemies. When you have maximum Glory, you can call forth a
hail of swords at the target location. Each sword damages enemies as it lands and leaves behind a Buried Blade."
Requires 40 Glory to use; "generates 200% of Monster Power as Glory when you Heavy Stun a target"; 18 Projectiles (the preview;
1.0: 15 + quality, PoB's projectile count, see SWORDS);
storm 9 m long, 3 m wide; impact radius 0.8 m; Attack Speed 50% of base; Attack Damage 282%.

The model (no flat rates):
- uses a second: the build's Heavy Stuns of the boss (models.heavy_stun_rate, from the main skill's hits) x 200% of the
  boss's Power (models.power_of: 20 for a Unique, more with the build's Power lines) / 40 Glory, at most Rain of Steel's
  own speed. No Heavy Stun: 0, said. (The Knight's "Skills which require Glory generate 1 Glory every 2 seconds" waits
  for the Knight to be allocatable: not read, an UNDERCOUNT where taken.)
- swords on the boss a use: the impacts (SWORDS) spread evenly over the 9 x 3 m storm, aimed at the boss: those landing within
  the boss's hit radius (bosses.hit_radius) + 0.8 m of its centre, 18 x that disc's area (clipped to the storm's width) /
  27 m^2 (LOW: the hail's real spread is unpublished; THE USER's rule: shapes from visuals, so a video question goes to
  RESEARCH). Area modifiers aren't read (an UNDERCOUNT).
- as a side skill: each sword = PoB's own hit for the Rain of Steel group (its useRates AverageHit x hit chance); the
  time it takes from the main skill (its use time = 1 / its PoB speed) is taken off at the main skill's own DPS.
- as the main skill: PoB scores it unbounded by Glory (one sword a use at its full attack speed). Every Heavy Stun of
  the boss feeds it (GEMR33): its own swords' (swords on the boss a use) and the build's other hitting skills'
  (models.heavy_stun_rate's MECH95 buildup), 200% Power Glory each, 40 a use: its uses are the most up to its speed that
  Glory pays (main_uses), x swords on the boss (a DPS MORE on PoB's number; no Heavy Stun at all: 0, said).
Its Buried Blades are builder/preview/buried.py's (a Blade Plunge release explodes those in reach once). Not counted: as
a side skill, its own swords' Heavy Stun buildup feeding Glory (an UNDERCOUNT).
"""

from __future__ import annotations

import math
from typing import Any

from builder.preview import ASTERISK

RAIN = "Rain of Steel"
GLORY_COST = 40.0
GLORY_PER_POWER = 2.0  # "200% of Monster Power as Glory when you Heavy Stun a target"
# (GEMR33, MECHPLAN1 row 3; 1.0 data game-27491293 act_str RainOfSteelPlayer: base_number_of_projectiles 15, quality
# +0.2 a %, the ProjectileNumber type, so projectile modifiers add swords; was poe2db's preview 18: an OVERCOUNT x1.2 at
# quality 0, an UNDERCOUNT with quality / projectile modifiers) the swords a use are PoB's own ProjectileCount for the
# skill (the main skill's stats, or its group's useRates projectileCount); 15, the 1.0 base, only where PoB gives none.
# Its sword_storm_number_of_blades_to_create is 0 and has no description line in the 1.0 stat descriptions (checked:
# every .csd of game-27491293); the skill's own text "Each sword ... leaves behind a Buried Blade" is read: a Blade a sword.
SWORDS = 15.0
STORM_LENGTH, STORM_WIDTH, IMPACT_RADIUS = 9.0, 3.0, 0.8


def sword_count(source: dict | None) -> float:
    """Rain of Steel's swords a use: PoB's ProjectileCount (stats) / projectileCount (a useRates row); SWORDS if none."""
    source = source or {}
    for key in ("ProjectileCount", "projectileCount"):
        value = source.get(key)
        if isinstance(value, (int, float)) and value > 0:
            return float(value)
    return SWORDS


def in_storm(reach: float, swords: float | None = None) -> float:
    """Of the `swords` (SWORDS when None; the figures below are R101-53's, for 18) swords (or the Buried Blades they
    leave), spread evenly over the 9 x 3 m storm centred on the boss, how many lie within `reach` of its centre: 18 x area(disc of radius reach, clipped to the storm's 3 m width) / 27 m^2
    (RESEARCH101 R101-53: 0.4 m boss + 1.7 m explosion: 7.6; + 2.3 m primed: 10.2; + 0.8 m impact: 3.0)."""
    reach = max(0.0, reach)
    half = STORM_WIDTH / 2
    if reach <= half:
        area = math.pi * reach * reach
    else:  # (the disc between |y| <= 1.5 m: 2 x (h sqrt(R^2 - h^2) + R^2 asin(h / R)))
        area = 2 * (half * math.sqrt(reach * reach - half * half) + reach * reach * math.asin(half / reach))
    area = min(area, 2 * min(reach, STORM_LENGTH / 2) * STORM_WIDTH)
    swords = SWORDS if swords is None else max(0.0, float(swords))
    return min(swords, swords * area / (STORM_LENGTH * STORM_WIDTH))


def swords_on_boss(boss_radius: float, swords: float | None = None) -> float:
    """Swords of a use landing on the boss: those within boss radius + 0.8 m (R101-53: ~2.5-3.5 of 18 for the presets)."""
    return in_storm(max(0.0, boss_radius) + IMPACT_RADIUS, swords)


def main_uses(stats: dict, speed: float, on_boss: float, power: float, rate=None) -> tuple[float, float]:
    """(GEMR33, the manager 18 Dec 09:22 item 3; an UNDERCOUNT) Rain of Steel as the main skill: (its uses a second, the
    boss's Heavy Stuns a second at them). Glory comes from every Heavy Stun of the boss ("Build Glory by Heavy Stunning
    enemies"), its own swords' and the build's other hitting groups' (models.heavy_stun_rate reads both: MECH95's
    _buildup_others); 40 Glory a use. Its own hits a second are `on_boss` swords a use, so the uses are the largest u up
    to its `speed` with u = H(u) x 200% Power / 40, H(u) the Heavy Stun rate with its hits at u x on_boss (PoB's stats
    score one sword a use at `speed`). Before, its own Heavy Stuns alone (all or nothing): 0 unless one use's swords
    earned 40 Glory, while the other skills' stuns were scaled by its swords."""
    from builder.search import models

    rate = rate or (lambda s: models.heavy_stun_rate(s)[0])
    raw = models.number(stats.get("Speed"))
    if speed <= 0 or raw <= 0 or power <= 0:
        return 0.0, 0.0

    def heavy_at(u: float) -> float:
        return max(0.0, rate({**stats, "Speed": raw * (u * on_boss / speed)}))
    u = speed
    for _ in range(200):  # (from the top: H rises with u, so this falls to the largest fixed point)
        nxt = min(speed, heavy_at(u) * GLORY_PER_POWER * power / GLORY_COST)
        if abs(nxt - u) <= 1e-9 * max(1.0, speed):
            u = nxt
            break
        u = nxt
    if u <= 1e-6 * speed:  # (its own stuns alone can't pay: the Glory runs out, 0)
        u = 0.0
    return u, heavy_at(u)


def gated_uses(heavy_stuns: float, power: float, own_speed: float) -> float:
    uses = max(0.0, heavy_stuns) * GLORY_PER_POWER * max(0.0, power) / GLORY_COST
    return min(uses, own_speed) if own_speed > 0 else uses


def rain_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) for Rain of Steel, as the main skill or beside it."""
    from builder.preview.duplicity import _group
    from builder.search import bosses, models

    if main is None:
        return [], [], 0.0
    is_main = main.name == RAIN
    group = None if is_main else _group(build, RAIN)
    if not is_main and group is None:
        return [], [], 0.0
    label = f"Rain of Steel's Glory-gated hail{ASTERISK}"
    heavy, heavy_how = models.heavy_stun_rate(stats)
    power = models.power_of(stats)
    radius = bosses.hit_radius(stats)[0]
    rates = [] if is_main else build.call("useRates", indices=[group["index"]])["rates"]
    rate = {} if is_main else next((r for r in rates if r.get("name") == RAIN), rates[0] if rates else {})
    swords = sword_count(stats if is_main else rate)
    on_boss = swords_on_boss(radius, swords)
    base = (f"40 Glory a use from Heavy Stuns ({heavy:.3f}/s: {heavy_how}) at 200% of the boss's {power:g} Power; "
            f"{on_boss:.2f} of its {swords:g} swords (PoB's projectile count; 1.0 base 15) on the boss (the {radius:g} m boss + 0.8 m impacts over a 9 x 3 m storm, "
            f"LOW). No Heavy Stun: 0. Not counted: its Buried Blades, the Knight's Glory node. poe2db 1.0, 8 Dec 2026, "
            f"provisional{ASTERISK}")
    if is_main:
        # its own Heavy Stuns feed it: PoB's rate is one sword a use at its full speed, so one use (on_boss swords)
        # earns per_use Glory; it keeps going at its speed only if that is 40+, else the Glory runs out (0, said)
        speed = models.number(models.at_main_share(stats).get("Speed"))
        uses, stuns = main_uses(stats, speed, on_boss, power)  # (GEMR33: every Heavy Stun feeds Glory)
        factor = uses * on_boss / speed if speed > 0 else 0.0
        base = (f"the boss Heavy Stunned {stuns:.3f} times a second (its own {on_boss:.2f} swords a use and the build's "
                f"other hitting skills: {heavy_how}), {stuns * GLORY_PER_POWER * power:.1f} Glory a second for 40 a use ("
                + ("enough: it keeps going at its speed" if uses >= speed - 1e-9 else
                   f"{uses:.3f} uses a second" if uses > 0 else "none: no Glory, 0") + "); " + base)
        mods = [models.raw_mod("DPS", "MORE", 100.0 * (factor - 1), main.name)]
        return mods, [{"label": label, "value": f"x{factor:.3f}", "confidence": "LOW",
                       "basis": f"as the main skill: {uses:.3f} uses a second of the {speed:.2f} PoB scores, {base}",
                       "play": f"Heavy Stun the boss to fill 40 Glory, then call Rain of Steel on it{ASTERISK}"}], 0.0
    speed = models.number(rate.get("speed"))
    uses = gated_uses(heavy, power, speed)
    sword = models.number(rate.get("AverageHit")) * min(models.number(rate.get("HitChance")) or 100.0, 100.0) / 100
    hit = models.number(stats.get("AverageHit") or stats.get("MainHand.AverageHit"))
    hit *= min(models.number(stats.get("HitChance")) or 100.0, 100.0) / 100
    # (AUDIT67 A67-13's rule: its use time charged on the main skill as a DPS MORE, the time ledger's key; not netted
    # out of the added DPS, where a net loss would vanish)
    share = min(1.0, uses / speed) if speed > 0 else 0.0
    dps = uses * on_boss * sword
    mods = [{**models.raw_mod("DPS", "MORE", -100.0 * share, main.name), models.PLAYER_TIME_KEY: "Rain of Steel's uses"}]         if share > 0 else []
    return mods, [{"label": label, "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                 "basis": (f"{uses:.3f} uses a second, each {on_boss:.2f} swords of {sword:,.0f}; its use time costs "
                           f"{main.name} {share:.1%} of the fight (a DPS MORE on it); {base}"),
                 "play": f"Heavy Stun the boss to fill 40 Glory, then call Rain of Steel on it{ASTERISK}"}], dps
