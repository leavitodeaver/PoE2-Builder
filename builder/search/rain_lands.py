"""(U424; AUD1, 31 Dec 2026: an OVERCOUNT of about x5 on a boss of ordinary size) Rain of Arrows: the arrows land over a circle.

Path of Building scores a hit each 0.12 s for as long as it rains. The game (RainOfArrowsPlayer, 27643583; poe2db the same, 31 Dec
2026): "One arrow lands every 0.08 seconds", "Rain radius is 3.6 metres", "Arrow impact radius is 0.7 metres", and 0.12 s is a
LIMIT ("Can Hit each enemy only once every 0.12 seconds"), of which GGG says "This will have little to no impact outside of boss
fights with very large hitboxes" (0.1.0d): on an ordinary boss far fewer than one arrow each 0.12 s reach it.

The reading is Firestorm's (models.firestorm_landing / limited_landings, GEM50): arrows landing evenly over the circle reach a boss of
hit radius r at its centre with p = ((impact + r) / circle)^2, the build's area in both; after a hit the arrows of the next 0.12 s
can't hit. AIMED ARROWS: 1.0's "The targeting behaviour has also been improved for where Arrows land" (1.0.0) came with a new stat,
rain_of_arrows_target_delay_ms 1200: read as one of the arrows each 1.2 s falling on the target (UNVERIFIED: no text shows it; a
row leaves it out). The circle stays where it was fired: x bosses.stay_share until the next attack.

It goes on beside GEM9's rule (models.rain_landing_share: slowed arrows, rains with a pause between them), as a cut of the hits, not of
a hit's size: an Ignite of one arrow stays whole. Another main skill's side Rain of Arrows gets the base radii (its area isn't read).
Not counted, both an UNDERCOUNT: "Now fires Arrows more frequently when consuming a Frenzy Charge" (1.0.0: how much stands in no
stat of the skill's set in 27643583; a row reads 2.5 times, its 150% more arrows in the same time); the quality's "Arrows fall N%
faster" (whether more of them land a second is UNVERIFIED).
POE2_RAIN_LANDS=0: every arrow on the boss, as before."""
from __future__ import annotations

import os
from typing import Any

from builder.search import models
from builder.search.models import number

RAIN_LANDS = os.environ.get("POE2_RAIN_LANDS", "1") != "0"
ENTRY = "model-old1-rain-lands"
CIRCLE, IMPACT, AIMED = 3.6, 0.7, 1.2  # (m, m, s: the stat set's 36, 7 and 1200, when the build's own aren't read)
FRENZY = 2.5  # (the row: 150% more arrows in the same time)


def hits(interval: float, limit: float, share: float, aimed: float = 0.0) -> float:
    """Hits a second on the boss from an arrow each `interval` s, `share` of them landing on it and one each `aimed` s (0: none)
    aimed at it, one hit per `limit` s at most."""
    if interval <= 0:
        return 0.0
    share = min(max(share, 0.0), 1.0)
    if aimed > 0:
        share += (1.0 - share) * min(1.0, interval / aimed)
    return models.limited_landings(1.0 / interval, share, limit)


def model(interval: float, limit: float, circle: float, impact: float, boss: tuple[float, str], aimed: float,
          stay: tuple[float, str] = (1.0, ""), upper: float = 0.0, base: bool = False) -> tuple[list[dict], list[dict]]:
    """(mods, notes): PoB's hit each max(interval, limit) s against the arrows that reach the boss (`boss`: its hit radius in m, how;
    `upper` the larger reading's; `stay` the share of the time it is inside the circle; `base`: radii without the build's area)."""
    pob = 1.0 / max(interval, limit)

    def part(radius: float, every: float = interval, aim: float = aimed) -> float:
        return hits(every, limit, models.firestorm_landing(impact, circle, radius), aim) / pob

    share = models.firestorm_landing(impact, circle, boss[0])
    f = part(boss[0]) * stay[0]
    rows = ["every arrow on the boss (PoB's) x1", f"no aimed arrow x{part(boss[0], aim=0.0) * stay[0]:.3f}",
            f"arrows {FRENZY:g} times as often on a Frenzy Charge x{part(boss[0], interval / FRENZY) * stay[0]:.3f}"]
    if upper > 0:
        rows.append(f"the upper boss radius ({upper:g} m) x{part(upper) * stay[0]:.3f}")
    if stay[0] < 1:
        rows.append(f"the boss standing still x{part(boss[0]):.3f}")
    mod = models.with_per_use(models.raw_mod("DPS", "MORE", 100.0 * (f - 1.0), models.RAIN_SKILL, tag=ENTRY), f)
    return [mod], [{
        "label": "Rain of Arrows: the arrows that land on the boss*", "value": f"x{f:.3f}", "entry": ENTRY,
        "confidence": "LOW (even landing; the skill's base radii)" if base else "LOW-MEDIUM (even landing over the circle)",
        "basis": (f"an arrow each {interval:.3g} s falls somewhere in a circle of {circle:.2f} m and reaches {impact:.2f} m: {share:.0%} "
                  f"of them hit a boss of {boss[0]:g} m ({boss[1]})"
                  + (f", and one each {aimed:g} s is aimed at it (1.0's targeting, UNVERIFIED)" if aimed > 0 else "")
                  + f"; one hit per {limit:g} s at most: {f * pob:.2f} hits a second, not {pob:.2f}"
                  + (f"; {stay[1]}" if stay[0] < 1 else "") + f". Rows: {'; '.join(rows)}"),
        "play": ("Keep the boss in the middle of the rain. Faster projectiles let more arrows land, a larger area spreads them "
                 "over more ground")}]


def lines(owner: Any, main: Any, skills: list, stats: dict, forbidden: set[str]) -> tuple[list[dict], list[dict]]:
    """model for the build's Rain of Arrows (Assumptions `owner`), the main skill or one pressed beside it."""
    from builder import rules10
    from builder.search import bosses

    if not RAIN_LANDS or ENTRY in forbidden:
        return [], []
    own = main is not None and main.name == models.RAIN_SKILL
    skill = main if own else next((s for s in skills if s.name == models.RAIN_SKILL and not getattr(s, "disabled", False)), None)
    if skill is None:
        return [], []
    values = getattr(skill, "level_stats", None) or {}
    delay = number(values.get("rain_of_arrows_delay_per_arrow")) / 1000 or models.RAIN_DELAY
    limit = number(values.get("rain_hit_delay_ms")) / 1000 or models.RAIN_CAP
    aimed = number(values.get("rain_of_arrows_target_delay_ms")) / 1000 or (AIMED if rules10.on() else 0.0)
    circle, impact, stay = CIRCLE, IMPACT, (1.0, "")
    if own:
        delay /= number(stats.get("ProjectileSpeedMod")) or 1.0
        circle = number(stats.get("AreaOfEffectRadius")) / 10 or CIRCLE
        impact = number(stats.get("AreaOfEffectRadiusSecondary")) / 10 or IMPACT * circle / CIRCLE
        speed, arrows = number(stats.get("Speed")), number(stats.get("ProjectileCount"))
        if speed > 0 and arrows > 0:
            held = getattr(getattr(owner, "build", None), "boss_held", None)
            stay = bosses.stay_share({**stats, bosses.HELD_INPUT: held}, circle, min(arrows * delay, 1.0 / speed))
    return model(delay, limit, circle, impact, bosses.hit_radius(stats), aimed, stay, bosses.hit_radius(stats, "upper")[0], not own)
