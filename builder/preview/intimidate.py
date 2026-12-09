"""Intimidate (R10 NEWD1; 1.0.0 line 66 "New Skill: Intimidate."): a Warcry (cooldown 8 s, use time 0.8 s) that
Intimidates nearby enemies for 8 s and Empowers subsequent Melee Attacks to Trigger a Shockwave on Hit: "Empowers one
Attack per 10 enemy Power in range, counting up to 50 Power"; Shockwave 86%, 70% more Stun buildup, 1.4 m; "This Skill's
cooldown can be bypassed by expending an Endurance Charge" (poe2db's 1.0 page, read 8 Dec 2026: provisional until the
11 Dec game files).

What this module counts: the Shockwaves. Uses a second = the Intimidate group's own use rate
(conditions.skill_use_rate: on its cooldown, PoB's cooldown recovery included); Empowered attacks a use = the boss's
Power (models.power_of: 20 for a Unique, more with the build's Power lines) // 10, at most 5; at most the main skill's own
uses (each Empowered attack is one of them); each Shockwave = the main skill's hit x 86 / the main skill's own damage
effectiveness at its gem level (PoB's LedgerBaseMultiplier, the yardstick supports.py's giant sword uses; LOW: the
Shockwave taken to carry the main skill's modifiers). The main must be a Melee Attack, else 0, said.
NOT here, routed: the Intimidated debuff on the boss (10% increased damage taken; 8 s from each use) is MECH-A's
conditionEnemyIntimidated, whose uptime combines every Intimidate source (conditions.DEBUFFS): a second source here
would double count: FOR MECH146 (an UNDERCOUNT until then). Endurance Charges spent to skip the cooldown: not read (no
Endurance flow reaches it in MECH-C's charge model; an UNDERCOUNT, FOR MECHCB1). The Shockwave's 70% more Stun buildup:
not read (an UNDERCOUNT for Heavy Stun builds).
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

INTIMIDATE = "Intimidate"
SHOCKWAVE_PCT = 86.0
POWER_PER_EMPOWER = 10.0
POWER_CAP = 50.0
USE_TIME_S = 0.8  # (poe2db "Use Time: 0.80s"; PoB's castTime where it gives one)
COOLDOWN_S = 8.0  # the gem's own (gems.json); PoB's Warcry path gives a 0-damage Warcry no Cooldown (probe POE2T15010)


def empowered(power: float) -> int:
    return int(min(max(0.0, power), POWER_CAP) // POWER_PER_EMPOWER)


def shockwave_dps(uses: float, attacks: int, main_uses: float, hit: float, own_pct: float) -> float:
    if own_pct <= 0:
        return 0.0
    return min(max(0.0, uses) * attacks, max(0.0, main_uses)) * max(0.0, hit) * SHOCKWAVE_PCT / own_pct


def intimidate_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) for an Intimidate group beside a main Melee Attack."""
    from builder.preview.duplicity import _group
    from builder.search import conditions, models

    if main is None or main.name == INTIMIDATE:
        return [], [], 0.0
    group = _group(build, INTIMIDATE)
    if group is None:
        return [], [], 0.0
    label = f"Intimidate's Shockwaves{ASTERISK}"
    types = set((build.ctx.gems.get(main.name) or {}).get("skillTypes") or [])
    if not {"Attack", "Melee"} <= types:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"Intimidate Empowers Melee Attacks; {main.name} isn't one: 0{ASTERISK}"}], 0.0
    rates = build.call("useRates", indices=[group["index"]])["rates"]
    rate = next((r for r in rates if r.get("name") == INTIMIDATE), rates[0] if rates else {})
    fallback = ""
    if not models.number(rate.get("cooldown")):  # (PoB's Warcry path: speed 0, no Cooldown for this 0-damage Warcry)
        rate = {**rate, "cooldown": COOLDOWN_S}
        fallback = " (PoB gives this Warcry no cooldown: the gem's own 8 s; cooldown recovery not read, an UNDERCOUNT)"
    used, how, _low = conditions.skill_use_rate(rate, models.press_choices(build))
    how += fallback
    main_uses = models.number(models.at_main_share(stats).get("Speed"))
    power = models.power_of(stats)
    attacks = empowered(power)
    hit = models.number(stats.get("AverageHit") or stats.get("MainHand.AverageHit"))
    hit *= min(models.number(stats.get("HitChance")) or 100.0, 100.0) / 100
    own = models.number(stats.get("LedgerBaseMultiplier")) * 100
    dps = shockwave_dps(used, attacks, main_uses, hit, own)
    # (AUDIT67 A67-13: its use time costs the main skill: the upkeep round leaves Warcries to their own models, and PoB
    # gives this one speed 0, so it is charged here: uses x its use time (PoB's castTime; Warcry speed not read, LOW),
    # a DPS MORE on the main skill, the time ledger's PLAYER_TIME_KEY)
    seconds = models.number(rate.get("castTime")) or USE_TIME_S
    share = min(1.0, used * seconds)
    mods = [{**models.raw_mod("DPS", "MORE", -100.0 * share, main.name), models.PLAYER_TIME_KEY: "Intimidate's Warcries"}]         if share > 0 else []
    note = {"label": label, "value": f"{dps:,.0f} DPS", "confidence": "LOW",
            "basis": (f"{used:.3f} Warcries a second ({how}), each Empowering {attacks} of {main.name}'s attacks (the "
                      f"boss's {power:g} Power, one per 10, up to 50 Power; at most its own {main_uses:.2f} uses a "
                      f"second), each Triggering a Shockwave {SHOCKWAVE_PCT:g}% against {main.name}'s {own:g}% (its "
                      f"damage effectiveness at its gem level; no yardstick: 0), from its hit {hit:,.0f}. NOT here: "
                      f"the Intimidated debuff (MECH-A's), Endurance Charges skipping the cooldown, the 70% more Stun "
                      f"buildup (UNDERCOUNTs). Its {seconds:g} s Warcry costs {main.name} {share:.1%} of the fight "
                      f"(a DPS MORE on it). poe2db 1.0, 8 Dec 2026, provisional{ASTERISK}"),
            "play": f"Warcry Intimidate on cooldown next to the boss, then attack with {main.name}{ASTERISK}"}
    return mods, [note], dps
