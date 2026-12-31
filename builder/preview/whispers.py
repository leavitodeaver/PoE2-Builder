"""Whispers of the Damned (NEWS1; 1.0.0 line 113; every number '1.0 preview, subject to change').

poe2db 1.0 (https://poe2db.tw/us/Whispers_of_the_Damned, read 8 Dec 2026, provisional): a Warcry, level 13, 56 Mana,
cooldown 6 s, cast 0.8 s, Dagger; "Warcry radius is 6 metres"; "Links enemies' fates for 8 seconds"; "Empowers 1 Attack
for every 10 Power of enemies in range, counting up to 50 Power"; "Empowered Attacks gain 42% of their damage as extra
Chaos damage".

Model: the build's own cries (its use rate: conditions.skill_use_rate, its 6 s cooldown) times the Attacks each cry
Empowers (the boss's Power, models.power_of: 20 for a Unique, so 2; up to 5 at 50 Power) give the share of the main
Attack's uses that are Empowered; those gain 42% of their damage as extra Chaos, so the main skill gets "Gain 42% x share
of Damage as extra Chaos" (PoB's DamageGainAsChaos: Chaos modifiers and the boss's Chaos resistance apply). The cry's
cast time comes out of the main skill's time through the search's time share (the hook's _main_share). No cry, or a main
skill that isn't an Attack: 0, said. Linked fates: one boss has no one to share its fate with: 0 (an add
beside it loses Life with it, which is no damage to the boss); on a map's packs builder/search/missing10.py's shared_fate (U77).
The average over uses is exact for the hit damage; an ailment from an Empowered hit is stronger than the average says
(only the strongest instance counts): a small UNDERCOUNT, left as it is.
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

WHISPERS = "Whispers of the Damned"
WHISPERS_CHAOS_GAIN_PCT = 42.0  # (poe2db 1.0, 8 Dec, provisional; level 13): only when the skill's own stat isn't read
# (MECHPLAN1, an OVER below level 13 / UNDER above it: the constant was the preview's level-13 number) 1.0's
# WhispersOfTheDamnedPlayer gives dark_whispers_cry_gain_all_damage_%_as_chaos by level (30 at 1 .. 49 at 20, overlay
# game-27491293 Data/Skills/act_dex.lua 17775) and +0.5 a quality point (its qualityStats); read from PoB's built stats.
WHISPERS_GAIN_STAT = "dark_whispers_cry_gain_all_damage_%_as_chaos"
WHISPERS_POWER_PER_ATTACK = 10
WHISPERS_POWER_CAP = 50
LABEL = f"Whispers of the Damned's Empowered Attacks{ASTERISK}"


def empowered_per_cry(power: float) -> int:
    """Attacks one cry Empowers: 1 for every 10 Power of enemies in range, counting up to 50."""
    return int(min(max(power, 0.0), WHISPERS_POWER_CAP) // WHISPERS_POWER_PER_ATTACK)


def empowered_share(cries: float, power: float, uses: float) -> float:
    """The share of the main Attack's uses that are Empowered (at most all of them)."""
    if cries <= 0 or uses <= 0:
        return 0.0
    return min(1.0, cries * empowered_per_cry(power) / uses)


def chaos_gain(build: Any) -> tuple[float, str]:
    """(% of damage gained as Chaos by an Empowered Attack, its source): the gem's built stat (level and quality), else
    the provisional constant."""
    rows = build.call("activeSkills", levelStats=[WHISPERS])["skills"]
    stats = next((r.get("levelStats") or {} for r in rows if r.get("name") == WHISPERS and r.get("levelStats")), {})
    try:
        value = float(stats.get(WHISPERS_GAIN_STAT) or 0)
    except (TypeError, ValueError):
        value = 0.0
    if value > 0:
        return value, "the gem's level and quality (1.0 files)"
    return WHISPERS_CHAOS_GAIN_PCT, "poe2db's level-13 preview number (the gem's stat not read)"


def _group(build: Any) -> dict | None:
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    return next((g for g in groups for gem in g.get("gems") or []
                 if gem.get("name") == WHISPERS and gem.get("enabled", True)), None)


def whispers_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods on the main skill, notes) for the build's Whispers of the Damned."""
    from builder.search import conditions, models

    if main is None or main.name == WHISPERS:
        return [], []
    group = _group(build)
    if group is None:
        return [], []
    from builder.search.context import skill_types_of

    types = set(skill_types_of(getattr(build, "ctx", None), main.name))
    if types and "Attack" not in types:
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": f"it Empowers Attacks and {main.name} isn't one: 0{ASTERISK}"}]
    rates = build.call("useRates", indices=[group["index"]])["rates"]
    rate = next((r for r in rates if r.get("name") == WHISPERS), None)
    cries, why, _ = conditions.skill_use_rate(rate, models.press_choices(build)) if rate else (0.0, "no rate read", True)
    power = models.power_of(stats)
    uses = models.number(models.at_main_share(stats).get("Speed"))
    share = empowered_share(cries, power, uses)
    each = empowered_per_cry(power)
    if share <= 0:
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": f"Whispers of the Damned is in the build but isn't used ({why}): 0{ASTERISK}"}]
    pct, pct_how = chaos_gain(build)
    gain = pct * share
    basis = (f"{cries:.3f} cries a second ({why}) x {each} Empowered Attack(s) a cry (1 per "
             f"{WHISPERS_POWER_PER_ATTACK} of the boss's {power:g} Power, up to {WHISPERS_POWER_CAP}) = {share:.0%} of "
             f"{main.name}'s {uses:.2f} uses a second, each gaining {pct:g}% of its damage as extra "
             f"Chaos ({pct_how}): on average {gain:.1f}% (through PoB's Chaos modifiers and the boss's Chaos resistance). Linked "
             f"fates: one boss, nothing to share (0; map packs have a row). Its cast time comes out of {main.name}'s time{ASTERISK}")
    return ([models.raw_mod("DamageGainAsChaos", "BASE", gain, main.name)],
            [{"label": LABEL, "value": f"+{gain:.1f}% as Chaos", "confidence": "LOW", "basis": basis,
              "play": f"Cry Whispers of the Damned on cooldown next to the boss, then attack with {main.name}: its next "
                      f"{each} Attack(s) gain {pct:g}% as Chaos. Without it: +0%{ASTERISK}"}])
