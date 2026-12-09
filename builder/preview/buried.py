"""Buried Blades and Sand Disks: how many the build makes, from its own skills (R10 NEWD1; the manager, 8 Dec: "BUILD the
Buried Blades model ... and, if a Duelist skill makes them, Sand Disks"; FOR GEMB1's Eroding Sands and Quench, and
Seething Metal, 1.0.0 line 72). No flat rates (CLAUDE.md): every Blade / Disk comes from a skill the build uses, at that
skill's own use rate; no maker in the build: 0.

Sources (poe2db 1.0 pages read 8 Dec 2026, provisional until the 11 Dec game files):
- Buried Blades (poe2db Blade Plunge's Buried Blade block: "blades 8 s, limit 10"):
  - Earthrend: its fissure ends in one Buried Blade a use (builder/preview/skills.py).
  - Rain of Steel: 18 swords a use, "each Triggering Buried Blade (+10 to its limit)"; its uses are Glory-gated by the
    build's Heavy Stuns (builder/preview/rain.py), never its bare attack speed.
  - Blade Plunge: 3 Blades a plunge (one a fissure), which explode when the channel ends (builder/preview/plunge.py):
    alive for half the channel on average, never past it (LOW reading).
  Every Blade made is taken to be within reach (2 m for Galvanising Blades, your Presence for Seething Metal: LOW, an
  OVERCOUNT where a Blade lands farther: Rain of Steel's 9 m storm).
- Sand Disks: all the Duelist's Sand Disks are Sand Stance parts (Sand Scour 3 disks a use; Cyclone's Sand-Enhanced 1 disk
  every 0.33 s; Blade Plunge's "Sand Disks every 0.15 s", UNVERIFIED as a disk count). When Sand Stance is up isn't
  published (poe2db's Sand Stance page has stat ids, no numbers or duration; Stance / Ready Stance pages 404; checked
  8 Dec 2026), so the headline counts 0 Disks and `with_stance` gives the rate while in Sand Stance (a "with it" row).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from builder.preview import ASTERISK

BLADE_SECONDS, BLADE_LIMIT = 8.0, 10.0
EARTHREND, RAIN, PLUNGE = "Earthrend", "Rain of Steel", "Blade Plunge"
RAIN_BLADES, RAIN_LIMIT_BONUS = 18.0, 10.0
PLUNGE_BLADES = 3.0
SAND_SCOUR, CYCLONE = "Sand Scour", "Cyclone"
SCOUR_DISKS = 3.0  # a use, in Sand Stance
CYCLONE_DISK_S = 0.33  # one disk every 0.33 s while Sand-Enhanced
SEETHING = "Seething Metal"
LIQUEFY_S, FLOATING_MAX = 2.0, 6.0


@dataclass
class Supply:
    """Made a second, alive on average, the limit, and each maker's (name, made a second, how)."""

    rate: float = 0.0
    alive: float = 0.0
    limit: float = BLADE_LIMIT
    makers: list[tuple[str, float, str]] = field(default_factory=list)
    with_stance: float = 0.0  # (Sand Disks only: the rate while in Sand Stance)

    def how(self) -> str:
        return "; ".join(f"{name} {rate:.2f}/s ({how})" for name, rate, how in self.makers) or "no maker in the build: 0"


def _uses(build: Any, main: Any, stats: dict, name: str) -> tuple[float, str, dict]:
    """(uses a second, how, PoB's useRates entry or {}) of a skill in the build: the main skill's own share, else its
    group's rate (conditions.skill_use_rate), else 0."""
    from builder.preview.duplicity import _group
    from builder.search import conditions, models

    if main is not None and main.name == name:
        return models.number(models.at_main_share(stats).get("Speed")), f"{name}'s own uses", {}
    group = _group(build, name)
    if group is None:
        return 0.0, "", {}
    rates = build.call("useRates", indices=[group["index"]])["rates"]
    row = next((r for r in rates if r.get("name") == name), rates[0] if rates else {})
    rate, how, _ = conditions.skill_use_rate(row, models.press_choices(build))
    return rate, how, row


def _rain_uses(build: Any, main: Any, stats: dict) -> tuple[float, str]:
    """Rain of Steel's Glory-gated uses a second (rain.py's reading, as the main skill or beside it)."""
    from builder.preview import rain
    from builder.search import bosses, models

    speed, how, row = _uses(build, main, stats, RAIN)
    if speed <= 0:
        return 0.0, how
    heavy, heavy_how = models.heavy_stun_rate(stats)
    power = models.power_of(stats)
    if main is not None and main.name == RAIN:
        on_boss = rain.swords_on_boss(bosses.hit_radius(stats)[0])
        per_use = heavy / speed * on_boss * rain.GLORY_PER_POWER * power
        return (speed if per_use >= rain.GLORY_COST else 0.0), f"Glory-gated by its own Heavy Stuns ({heavy_how})"
    own = models.number(row.get("speed")) or speed
    return rain.gated_uses(heavy, power, own), f"Glory-gated by the build's Heavy Stuns ({heavy:.3f}/s: {heavy_how})"


def blade_supply(build: Any, main: Any, stats: dict, only: set[str] | None = None) -> Supply:
    """The build's Buried Blades (only: the makers to count, e.g. a support's own group; None: all)."""
    from builder.preview import plunge

    out = Supply()
    alive = 0.0
    if only is None or EARTHREND in only:
        uses, how, _ = _uses(build, main, stats, EARTHREND)
        if uses > 0:
            out.makers.append((EARTHREND, uses, f"one a use, {how}"))
            alive += uses * BLADE_SECONDS
    if only is None or RAIN in only:
        uses, how = _rain_uses(build, main, stats)
        if uses > 0 or how:
            out.makers.append((RAIN, uses * RAIN_BLADES, f"18 a use at {uses:.3f} uses/s, {how}"))
            out.limit += RAIN_LIMIT_BONUS
            alive += uses * RAIN_BLADES * BLADE_SECONDS
    if only is None or PLUNGE in only:
        uses, how, _ = _uses(build, main, stats, PLUNGE)
        if uses > 0:
            n, _units = plunge.best_channel(uses)
            channel_s = n / uses
            made = min(plunge.LIMIT, PLUNGE_BLADES * n) / channel_s if channel_s > 0 else 0.0
            out.makers.append((PLUNGE, made, f"3 a plunge up to 10, {n} plunges a channel ({how}); each explodes at the "
                                             f"channel's end ({channel_s:.1f} s)"))
            alive += made * min(BLADE_SECONDS, channel_s / 2)
    out.rate = sum(rate for _, rate, _ in out.makers)
    out.alive = min(out.limit, alive)
    return out


def disk_supply(build: Any, main: Any, stats: dict, only: set[str] | None = None) -> Supply:
    """The build's Sand Disks: rate 0 in the headline (Sand Stance's uptime is unpublished); with_stance = the rate in
    Sand Stance."""
    out = Supply(limit=0.0)
    if only is None or SAND_SCOUR in only:
        uses, how, _ = _uses(build, main, stats, SAND_SCOUR)
        if uses > 0:
            out.makers.append((SAND_SCOUR, uses * SCOUR_DISKS, f"3 a use in Sand Stance, {how}"))
    if only is None or CYCLONE in only:
        uses, how, _ = _uses(build, main, stats, CYCLONE)
        if uses > 0:
            out.makers.append((CYCLONE, 1 / CYCLONE_DISK_S, "one every 0.33 s while channelling Sand-Enhanced"))
    out.with_stance = sum(rate for _, rate, _ in out.makers)
    return out


def seething_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """Seething Metal (1.0.0 line 72; poe2db 8 Dec: 30 Spirit; liquefies a Buried Blade in your Presence every 2 s, up
    to 6 floating swords, fired by using a skill from Ready Stance). Its swords' damage isn't published (no Attack Damage
    on its page): 0 DPS, with the swords it would make from the build's own Blades shown."""
    from builder.preview.duplicity import _group

    if main is None or _group(build, SEETHING) is None:
        return [], [], 0.0
    blades = blade_supply(build, main, stats)
    swords = min(1 / LIQUEFY_S, blades.rate)
    return [], [{"label": f"Seething Metal's floating swords{ASTERISK}", "value": 0, "confidence": "LOW",
                 "basis": (f"{swords:.2f} swords a second (one Buried Blade liquefied every 2 s, at most the build's "
                           f"{blades.rate:.2f} Blades a second: {blades.how()}), up to 6 held, fired when a skill is "
                           f"used from Ready Stance. Their damage isn't published (poe2db 8 Dec 2026): 0 DPS until "
                           f"1.0's data (WAITS-1.0-DATA). Cooldown recovery (it speeds the liquefying) not read: an "
                           f"UNDERCOUNT of the swords{ASTERISK}"),
                 "play": f"Keep making Buried Blades near you, then use a skill from Ready Stance{ASTERISK}"}], 0.0
