"""Ethereal Knives and Whirling Blades: how many of a use's knives hit one boss (PREVIEW4; every number '1.0 preview,
subject to change').

The rule they break: KeywordPopups Projectile, "only one Projectile in the group can hit each target unless otherwise
specified" (game files; PoB counts one projectile a use on one target). Both 1.0 gems specify otherwise (poe2db, read 24
Nov 2026): Ethereal Knives throws "a fan of daggers, multiple of which can Hit the same target"; Whirling Blades throws "a
volley of knives in a spiral around you ... Multiple knives can hit the same target". Unlike the crossbow fragments
(models.shotgun_fragments_share: Merging, one combined hit), nothing says these knives Merge, so each knife that lands is
its own hit: its own Impale, its own Extraction, its own ailment chance. Counted as DPS MORE with its hits a use
(models.with_hits_per_use, as crossbow_sequence_model does), so DERIVED.impale's hits a second (TotalDPS / AverageHit)
grow with the knives, each knife Impaling and Extracting.

How many land (never a flat count: the build's own projectile count, PoB's ProjectileCount with every +projectile line,
and the boss preset's hit radius):
- '35% more Projectiles while Dual Wielding' (both gems): x1.35 on the count when the main skill hits with both hands
  (PoB's OffHand hit > 0), rounded down (the game's rounding UNVERIFIED; the lower reading).
- Whirling Blades' spiral goes all round you: the boss's share of the circle at melee range, N x 2 asin(r / d) / 360
  degrees (models.nova_unaimed_hits, R39-12's reading for a circle not aimed: the headline, LOW); rows: the circle with one
  knife aimed (models.nova_circle_hits, R31-11 (b)), and every knife.
- Ethereal Knives' fan: its spread angle is unpublished (checked: poe2db's page; the description says "fan", the Stealth
  version "a tighter spread"). The headline follows the manager's shotgun ruling (14 Nov, the user's 9 Nov rule for
  conditions the player controls; models.SHOTGUN_PLAY): thrown point-blank, every knife lands (LOW). Rows: one knife (the
  group rule, PoB's), and half the fan.
"""

from __future__ import annotations

import functools
import math
import re
from typing import Any

from builder.preview import ASTERISK, gem_rows

# (R10 GEM10, 13 Dec 2026; an OVERCOUNT away from the boss) 1.0's game data gives the fan: Ethereal Knives' "Standard"
# set carries total_projectile_spread_angle_override 60 and its "Stealth" set 20 (the 1.0 overlay game-27353744's
# act_dex.lua EtherealKnivesPlayer; poe2db's 1.0 page, read 13 Dec 2026: the same hidden stats, "Fires (10-12)
# Projectiles", "Fires 35% more Projectiles while Dual Wielding, distributed between your weapons"; "a fan of daggers,
# multiple of which can Hit the same target"). The unit isn't stated (no stat text): read as DEGREES, the game's unit for
# its other spread angles (models.SHOTGUN_SPREAD_SD's note), MEDIUM-LOW. The knives are taken as EVENLY spaced across
# that angle, centred on the aim (a total-spread override with no per-knife randomness stat in the set: the set's only
# variation stat is active_skill_projectile_speed_+%_variation_final 110, their SPEED, which changes when each knife
# arrives, not where it flies), MEDIUM-LOW. A knife reaches a boss of hit radius r from d metres when its angle off the
# aim is within asin(r / d) (all of them when d <= r), as the shotgun spread (RESEARCH96 R95-21). The headline: the
# expected count over an aim anywhere within half a gap of the boss's centre (the cursor on a moving boss, not a
# pixel-exact aim); rows: the aim exactly centred, every knife (point-blank, the old reading), one knife (PoB's). The
# distance is the build's own (models.shotgun_distance: PoB's enemyDistance, the search's choice), so the search can
# stand close on purpose (the user's 9 Nov rule for conditions the player controls). Not counted (UNVERIFIED, RE-CHECK at
# 1.0, scratch/manager/r10/recheck/GEM10.md): the Standard set's ballistic arc (projectile_ballistic_angle_override -8,
# projectile_ballistic_gravity_override 650: the knives may fall short of a far boss: an OVERCOUNT past their reach, if
# any), and the backflip before the throw (the skill's description: "Flip backwards and throw"; no distance in its data),
# which puts the player a little further from the boss than the distance read here.
FAN_STAT = "total_projectile_spread_angle_override"
_FAN_ANGLE = re.compile(r'"' + FAN_STAT + r'",\s*(-?\d+(?:\.\d+)?)')


@functools.lru_cache(maxsize=8)
def _fan_angles_in(path: str, name: str) -> tuple[tuple[str, float], ...]:
    from pathlib import Path

    file = Path(path)
    if not file.is_file():
        return ()
    for block in re.split(r'\n(?=skills\[")', file.read_text(encoding="utf-8", errors="replace")):
        if f'\n\tname = "{name}"' not in block:
            continue
        rows = []
        for part in re.split(r'\n\t\t\tlabel = "', block)[1:]:
            angle = _FAN_ANGLE.search(part)
            if angle:
                rows.append((part.split('"', 1)[0], float(angle.group(1))))
        return tuple(rows)
    return ()


def fan_angles(name: str) -> dict[str, float]:
    """{stat set label: total fan angle in degrees} of a skill in the PoB data in use (the 1.0 overlay's act_dex.lua while
    it is active); {} where none is given (the 0.5 data: the preview row's point-blank reading stands)."""
    from builder.pob import data10

    return dict(_fan_angles_in(str(data10.pob_data_file("Skills/act_dex.lua")), name))


def fan_hits(count: int, angle: float, radius: float, metres: float, offset: float | None = None) -> float:
    """Knives of an even fan (`count` across `angle` degrees, centred on the aim) that reach a boss of `radius` m at
    `metres` m. `offset`: the aim's offset from the boss's centre in degrees (None: the expected count over an offset
    uniform within half a gap either side)."""
    if count <= 1 or angle <= 0:
        return float(max(count, 0))
    if metres <= radius:
        return float(count)
    half = math.degrees(math.asin(radius / metres))
    gap = angle / (count - 1)
    knives = [-angle / 2 + gap * i for i in range(count)]
    if offset is not None:
        return float(sum(1 for t in knives if abs(t + offset) <= half + 1e-9))
    lo, hi = -gap / 2, gap / 2  # each knife's share of aims u in [lo, hi] with |t + u| <= half
    return sum(max(0.0, min(hi, half - t) - max(lo, -half - t)) for t in knives) / gap

FIELDS = ["ProjectileCount", "OffHand.AverageHit", "PhysicalHitAverage", "MainHand.PhysicalHitAverage",
          "LedgerImpaleEffect"]


def knife_row(name: str) -> dict | None:
    """The preview gem row for a knife skill (one with a 'knives' block), else None."""
    return next((r for r in gem_rows() if r["name"] == name and r.get("knives")), None)


def knife_count(projectiles: float, dual_wielding: bool, row: dict) -> int:
    """Knives a use: PoB's ProjectileCount, x(1 + dual wield more) when dual wielding, rounded down."""
    count = max(projectiles, 1.0)
    if dual_wielding:
        count *= 1 + row["knives"].get("dual_wield_more_pct", 0) / 100
    return max(1, math.floor(count + 1e-9))


def knives_on_boss(count: int, layout: str, radius: float, metres: float) -> dict[str, float]:
    """{'headline', 'rows'...}: knives of one use that hit a boss of `radius` m at `metres` m, by layout."""
    from builder.search import models

    if layout == "spiral":
        return {"headline": models.nova_unaimed_hits(count, radius, metres),
                "aimed": models.nova_circle_hits(count, radius, metres), "all": float(count)}
    return {"headline": float(count), "one": 1.0, "half": max(1.0, count / 2)}


def knife_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """The main skill's knives on the boss as DPS MORE with its hits a use, and the labelled note."""
    from builder.search import bosses, models
    from builder.search.conditions import MELEE_DISTANCE

    row = knife_row(main.name) if main is not None else None
    if row is None:
        return [], []
    dual = models.number(stats.get("OffHand.AverageHit")) > 0
    count = knife_count(models.number(stats.get("ProjectileCount")), dual, row)
    radius, radius_how = bosses.hit_radius(stats)
    layout = row["knives"]["layout"]
    hits = knives_on_boss(count, layout, radius, MELEE_DISTANCE)
    k = max(1.0, hits["headline"])
    label = f"{main.name}: several knives of a use hit the boss{ASTERISK}"
    dw = f" (x1.35 dual wielding, rounded down)" if dual else ""
    angles = fan_angles(main.name) if layout == "fan" else {}
    if angles:  # (R10 GEM10: the 1.0 data's fan, at the build's own distance; the note on FAN_STAT above)
        set_label = getattr(main, "stat_set", None)
        angle = angles.get(set_label) if set_label in angles else next(iter(angles.values()))
        if "_config" not in stats and hasattr(build, "call"):
            stats = {**stats, "_config": build.call("getConfig")["input"]}
        metres, where = models.shotgun_distance(stats, main)
        expected = fan_hits(count, angle, radius, metres)
        centred = fan_hits(count, angle, radius, metres, offset=0.0)
        close = fan_hits(count, angle, radius, MELEE_DISTANCE)
        k = max(1.0, expected)
        how = (f"{count} knives a use{dw} spread evenly over a {angle:g}-degree fan (the 1.0 data's {FAN_STAT}, read as "
               f"degrees; MEDIUM-LOW): {expected:.2f} reach a boss {radius:g} m in radius ({radius_how}) from {metres:g} "
               f"m ({where}), the aim anywhere within half a gap of its centre. Rows: {centred:g} with the aim exactly "
               f"centred; {close:.2f} from {MELEE_DISTANCE:g} m; all {count} point-blank (the reading before the 1.0 "
               f"data); one knife (the projectile group rule, PoB's). Not counted: the knives' ballistic arc and the "
               f"backflip (UNVERIFIED)")
        play = (f"Throw close: from {metres:g} m about {expected:.1f} of the {count} knives hit the boss; closer, more "
                f"of the fan lands (all of it once you stand inside its {radius:g} m).")
        note = {"label": label, "value": f"x{k:.2f}", "confidence": "MEDIUM-LOW",
                "basis": (f"the game's text: multiple knives can hit the same target, each its own hit (no Merging): "
                          f"{how}. Each knife Impales (Impale's model counts the extra hits){ASTERISK}"),
                "play": play + ASTERISK}
        if k <= 1:
            return [], [note]
        return [models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (k - 1), main.name), k)], [note]
    if layout == "spiral":
        how = (f"{count} knives a use{dw} in a spiral all round you: the boss's share of the circle at "
               f"{MELEE_DISTANCE:g} m ({radius_how}), {k:.2f} knives (LOW: the spiral's spacing is unpublished, taken as "
               f"even and not aimed). Rows: one knife aimed at it, {hits['aimed']:g}; every knife, {hits['all']:g}; "
               "PoB's one")
        play = (f"Spin right next to the boss: the closer you are, the more of the spiral's knives hit it (x{k:.2f} "
                f"headline; standing away, fewer).")
    else:
        how = (f"{count} knives a use{dw} in a fan: thrown point-blank, all {count} taken to land (LOW: the fan's angle is "
               f"unpublished; the manager's shotgun ruling for conditions you control). Rows: half the fan, "
               f"{hits['half']:g}; one knife (the projectile group rule, PoB's)")
        play = (f"Throw point-blank so the whole fan lands (x{k:.0f} the hits; from range, as few as one). The backflip "
                "moves you away first: throw while touching the boss.")
    note = {"label": label, "value": f"x{k:.2f}", "confidence": "LOW",
            "basis": (f"poe2db: multiple knives can hit the same target, each its own hit (no Merging): {how}. Each "
                      f"knife Impales and Extracts (Impale's model counts the extra hits){ASTERISK}"),
            "play": play + ASTERISK}
    if k <= 1:
        return [], [note]
    return [models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (k - 1), main.name), k)], [note]


def spectral_row(build: Any, main: Any, stats: dict, ambush_rate: float) -> str:
    """Ethereal Knives' Stealth version as a row (Spectral Impale is undefined: never in the headline). Its knives 'do
    not Hit' and 'Impale targets as though Hitting' at 125% more Impale Magnitude instead of 250%. Read plainly, those
    Impales are weaker than the ones its own hits already keep on the boss, and a hit Extracts only the strongest, so
    they add nothing (the headline). The upper row: every Spectral Impale Extracted beside them."""
    from builder.search import models

    row = knife_row(main.name)
    version = (row or {}).get("knives", {}).get("stealth_version")
    if not version or ambush_rate <= 0:
        return ""
    dual = models.number(stats.get("OffHand.AverageHit")) > 0
    count = knife_count(models.number(stats.get("ProjectileCount")), dual, row)
    physical = models.number(stats.get("PhysicalHitAverage") or stats.get("MainHand.PhysicalHitAverage"))
    effect = models.number(stats.get("LedgerImpaleEffect"))
    own = 1 + dict(row["model"]["constantStats"]).get("active_skill_impale_magnitude_+%_final", 0) / 100
    spectral = effect / own * (1 + version["impale_more_pct"] / 100) if effect > 0 else 0.0
    upper = ambush_rate * count * models.IMPALE_STORED * spectral * physical
    return (f"Stealth version: a use from Stealth doesn't hit (no damage) and inflicts {count} Spectral Impales at 125% "
            f"more magnitude. 'Spectral' is undefined (UNVERIFIED, LOW): read plainly they are weaker than the 250% "
            f"Impales its hits keep on the boss and a hit Extracts only the strongest, so 0 in the headline; upper row, "
            f"every one Extracted: +{upper:,.0f} DPS at {ambush_rate:.3f} Stealth uses a second")


# (GEMR25, the manager 17 Dec 09:58 row 2; an UNDERCOUNT) A SIDE knife skill (Ethereal Knives / Whirling Blades in a
# group that isn't the main one): its useRates row is PoB's one projectile a use, and knife_model reads the main skill
# only, so the Impale readers (vortex.impale_inflow_rows, assumptions.impale, r10_gemr1.maligaro_sources) counted one knife
# a throw. side_knives gives the knives of one of its uses that reach the boss by the same reading as knife_model: its own
# row's projectileCount (x1.35 dual wielding when its off hand hits), its fan (the 1.0 data's angle, the build's distance)
# or spiral (at melee range), at least 1. Each knife Impales (its own hit), so the readers scale its uses by it.
def side_knives(build: Any, rate: dict) -> tuple[float, str]:
    """(knives of one use of the side group `rate` (a useRates row) that hit the boss, how); (1.0, "") for a non-knife skill."""
    from builder.search import bosses, models
    from builder.search.conditions import MELEE_DISTANCE

    name = str(rate.get("name") or "").split(":")[0].strip()
    row = knife_row(name)
    if row is None:
        return 1.0, ""
    dual = models.number(rate.get("OffHand.AverageHit")) > 0
    count = knife_count(models.number(rate.get("projectileCount")), dual, row)
    boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None)
    radius, _ = bosses.hit_radius({"_boss": boss} if boss else {})
    layout = row["knives"]["layout"]
    angles = fan_angles(name) if layout == "fan" else {}
    if angles:
        angle = angles.get("Standard", next(iter(angles.values())))
        try:
            config = build.call("getConfig")["input"]
        except Exception:
            config = {}
        metres, _ = models.shotgun_distance({"_config": config})
        k = fan_hits(count, angle, radius, metres)
        how = f"{k:.2f} of its {count} knives a throw reach the boss ({angle:g}-degree fan from {metres:g} m)"
    else:
        k = knives_on_boss(count, layout, radius, MELEE_DISTANCE)["headline"]
        how = f"{k:.2f} of its {count} knives a use reach the boss ({layout}, at {MELEE_DISTANCE:g} m)"
    return max(1.0, k), how
