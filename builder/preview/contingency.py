"""Contingency Plan (NEWS1; 1.0.0 line 91 "New Skill: Contingency Plan."; RESEARCH101 R101-32; RECHECK2 P3 re-read).

The installed 1.0 game files (build 27312575, snapshot-27312575; RECHECK2 P3, 11 Dec 2026) replace poe2db's 8 Dec
card (Dagger, refresh, Empower 22%, 36% increased Cooldown Recovery on itself), every part of which was DIFFERENT:
- ActiveSkills contingency_plan: WeaponRequirements 61 = ActiveSkillWeaponRequirement 'Trap': it is cast with the Trap
  itself (no weapon set 2, no Dagger). Description: "gaining a temporary Buff that lets you throw more Traps. Each Trap
  thrown spends a Cooldown use."
- GrantedEffects ContingencyPlanPlayer: cast 0.5 s; its set's constant stats: base_skill_effect_duration 6000 (a 6 s
  Buff), contingency_plan_additional_traps_to_attempt_to_throw 1 ("Trap Skills throw an additional Trap during Buff
  effect"), contingency_plan_additional_max_number_of_active_traps 4 ("+4 to Trap Limit during Buff effect"),
  display_this_skill_cooldown_does_not_recover_during_buff; per level contingency_plan_trap_cooldown_speed_granted_+%
  ("{0}% increased Trap Cooldown Recovery Rate during Buff effect"): L1 -36 (reduced), L10 0, L13 12, L15 20, L19 36,
  L20 40 (+4 a level to L20, +2 after). Its own cooldown 50 s, 1 use.
- No refresh, no Empower and no damage line (checked: every Stats id containing "contingency" (6) and every carrier of
  them in GrantedEffectStatSets / PerLevel, Mods, PassiveSkills, BuffDefinitions, GrantedEffectQualityStats and
  SoulCoreStats: contingency_plan_damage_+%_final and damage_+%_final_from_contingency_plan exist as ids with NO carrier;
  BuffDefinitions contingency_plan holds contingency_plan_cooldown_does_not_tick; its Quality gives more Trap Limit;
  the ActiveSkills description; second source: poe2db's 8 Dec card, superseded, disagreed on every part).
Reading: each extra Trap spends a Cooldown use, so a cooldown-bound trap main gains throws only from the faster Trap
Cooldown Recovery during the Buff: x(1 + uptime x the level's %) throws, uptime = 6 s a cast (its own cooldown waits
for the Buff: a cast at most every cooldown + 6 s). The extra Trap a throw spends the same uses sooner (a burst, no
sustained gain: a row); the +4 Trap Limit: not counted (the tool reads no Trap Limit binding a boss fight).
How often it is cast: the build's own use rate (conditions.skill_use_rate); none in the build, or a main skill that
isn't a trap: 0, with a note.
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

CONTINGENCY = "Contingency Plan"
TRAP_WEAPON = "TrapTool"
LABEL = f"Contingency Plan's Trap Cooldown Recovery{ASTERISK}"
BUFF_SECONDS = 6.0  # (GrantedEffectStatSets ContingencyPlanPlayer base_skill_effect_duration 6000)
# contingency_plan_trap_cooldown_speed_granted_+% by gem level 1-20, then +2 a level (GrantedEffectStatSetsPerLevel)
TRAP_CDR_BY_LEVEL = tuple(-36 + 4 * (n - 1) for n in range(1, 21))


def trap_cdr(level: float) -> float:
    """Increased Trap Cooldown Recovery % during the Buff at gem `level` (the newest export's per-level stat)."""
    from builder.search import live_stats

    n = int(round(level or 20))
    typed = float(TRAP_CDR_BY_LEVEL[max(n, 1) - 1] if n <= 20 else 40 + 2 * (n - 20))
    return live_stats.value("ContingencyPlanPlayer", "contingency_plan_trap_cooldown_speed_granted_+%", typed, max(n, 1))


def extra_traps() -> tuple[int, str]:
    """(REL10) (Traps a throw adds during the Buff, what they do for a lone boss). 1.0.0: 1, each spending a Cooldown use.
    Patch 1.0.1: 2, and "Throwing multiple traps at once now only uses a single cooldown ... with a large minimum distance
    between where they land ... without making multiple traps an overwhelming single target damage boost": one Trap of a
    throw is counted on the boss (the lower reading, MEDIUM-LOW; RE-CHECK in game), so no throw is worth more."""
    from builder.search import live_stats

    n = int(live_stats.value("ContingencyPlanPlayer", "contingency_plan_additional_traps_to_attempt_to_throw", 1))
    if live_stats.since_1_0_1():
        return n, (f"the {n} extra Traps of a throw cost no more uses but land far apart (patch 1.0.1), so one Trap a throw "
                   f"is counted on the boss (row: all {n + 1} reaching it, x{n + 1} hits)")
    return n, "each extra Trap spends a Cooldown use). Rows: the extra Trap a throw spends the same uses sooner (a burst, x1.000 sustained"


def uptime(casts: float, waited: bool = False) -> float:
    """Share of the fight under the 6 s Buff: its cooldown doesn't recover during the Buff, so a cast at most every
    (the read period + 6 s). `waited` (MECHR52): the read use rate already holds the 6 s (models.BUFF_WAIT: the
    useRates row's cooldown waits for the Buff), so each cast's 6 s over the read period."""
    if casts <= 0:
        return 0.0
    if waited:
        return min(1.0, BUFF_SECONDS * casts)
    return min(1.0, BUFF_SECONDS / (1 / casts + BUFF_SECONDS))


def _level(group: dict | None) -> float:
    for gem in (group or {}).get("gems") or []:
        if gem.get("name") == CONTINGENCY:
            return float(gem.get("level") or 20)
    return 20.0


def _group(build: Any) -> dict | None:
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    return next((g for g in groups for gem in g.get("gems") or []
                 if gem.get("name") == CONTINGENCY and gem.get("enabled", True)), None)


SWAP_SLOTS = ("Weapon 1 Swap", "Weapon 2 Swap")
DAGGER = "Dagger"


def swap_dagger(build: Any) -> str | None:
    """The name of a Dagger the build holds in weapon set 2, or None."""
    items = build.call("facts", fields=[]).get("items") or []
    return next((str(i.get("name") or DAGGER) for i in items
                 if i.get("slot") in SWAP_SLOTS and i.get("type") == DAGGER), None)


def _row(name: str) -> dict:
    from builder.preview import gem_rows

    return next((r for r in gem_rows() if r.get("name") == name), {})


def contingency_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods on the main skill, notes) for the build's Contingency Plan (the 1.0 reading above)."""
    from builder.search import conditions, models

    if main is None or main.name == CONTINGENCY:
        return [], []
    group = _group(build)
    if group is None:
        return [], []
    row = _row(main.name)
    if TRAP_WEAPON not in (row.get("weaponTypes") or []):
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": f"its Buff speeds Traps' cooldowns and {main.name} isn't a trap skill: 0{ASTERISK}"}]
    cooldown = models.number((row.get("model") or {}).get("cooldown"))
    rates = build.call("useRates", indices=[group["index"]])["rates"]
    rate = next((r for r in rates if r.get("name") == CONTINGENCY), None)
    casts, why, _ = conditions.skill_use_rate(rate, models.press_choices(build)) if rate else (0.0, "no rate read", True)
    level = _level(group)
    cdr = trap_cdr(level)
    up = uptime(casts, models.buff_wait(rate) > 0)
    if up <= 0 or cooldown <= 0:
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": (f"Contingency Plan is in the build but isn't cast ({why}), or {main.name} has no "
                               f"cooldown for its Buff to speed: 0{ASTERISK}")}]
    more = up * cdr / 100
    extra, extra_how = extra_traps()
    basis = (f"{casts:.4f} casts a second ({why}), each a {BUFF_SECONDS:g} s Buff (its own cooldown waits for the Buff): "
             f"{up:.1%} of the fight; during it {main.name}'s cooldown ({cooldown:g} s) recovers {cdr:+g}% (level "
             f"{level:g}): x{1 + more:.3f} throws over the fight (the 1.0 game files: cast with the Trap, no refresh, "
             f"no Empower; {extra_how}); the +4 Trap Limit not counted{ASTERISK}")
    return ([models.raw_mod("DPS", "MORE", 100 * more, main.name)],
            [{"label": LABEL, "value": f"x{1 + more:.3f} throws", "confidence": "MEDIUM" if cdr else "LOW",
              "basis": basis,
              "play": (f"Cast Contingency Plan on its cooldown and keep throwing {main.name} through its {BUFF_SECONDS:g} s "
                       f"Buff: {extra + 1} Traps a throw and {cdr:+g}% Trap Cooldown Recovery. Without it: {main.name} at one "
                       f"throw a cooldown{ASTERISK}")}])
