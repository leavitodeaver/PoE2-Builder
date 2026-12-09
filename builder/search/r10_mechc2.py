"""R10 MECHCB1 (MECH-C2: charges, buffs, resources, banners): the 1.0 rules of this lane's queue rows, as pure helpers.

Every 1.0 number here comes from the 1.0.0 patch notes (C:/PROJECTS/PoE2 Builder/scratch/manager/research/patchnotes/
1.0.0.md, cited "1.0.0 line N") or, where the notes give none, poe2db's datamined 1.0 entry ("poe2db 1.0, <date>,
provisional"), ONE named constant per number so the 11 Dec game-file export replaces it in one place. Callers ask
builder.rules10.on() and keep the 0.5 reading in the else (imported 0.5 builds, regression tests).
"""
from __future__ import annotations

from builder import rules10

# ---- Pinnacle of Power (Adonia's Ego's granted skill) ------------------------------------------------------------------
# 1.0.0 line 369: "The Pinnacle of Power skill now has a base duration of 12 seconds (previously 5 seconds per power
# charge consumed)." So a press holds the buff 12 s x its Skill Effect Duration whatever the charges spent (0.5: 5 s a
# charge, 15 s a press at 3 charges: an OVERCOUNT of its uptime under 1.0). Still "can only be used while you have
# maximum Power Charges" and still a per-charge more-damage stat: the notes change neither (1.0.0 lines 368-369 are the
# item's whole entry), so a press still spends the maximum M.
PINNACLE_BASE_SECONDS_10 = 12.0  # (1.0.0 line 369)


def pinnacle_uptime(spent: float, most: float, per_charge_s: float, scale: float) -> tuple[float, float]:
    """(uptime share, seconds a press holds the buff) for Pinnacle of Power. `spent`: Power Charges a second it spends;
    `most`: the maximum it spends a press; `per_charge_s`: 0.5's seconds a charge (its level stat); `scale`: its Skill
    Effect Duration multiplier. 1.0: presses (spent / most) x 12 s x scale; 0.5: spent x per_charge_s x scale."""
    if most < 1 or spent <= 0:
        return 0.0, 0.0
    if rules10.on():
        hold = PINNACLE_BASE_SECONDS_10 * scale
        return min(1.0, spent / most * hold), hold
    hold = per_charge_s * most * scale
    return min(1.0, spent * per_charge_s * scale), hold


# ---- Sanguine Tides (Blood Mage) ----------------------------------------------------------------------------------------
# 1.0.0 line 749: "The Sanguine Tides Ascendancy Passive Skill has been reworked. It now requires the Vitality Siphon
# Passive Skill, and grants the Blood Reservoir Skill. While active, this skill stores blood equal to a percentage of the
# life you recover from Leech. Using this Skill violently expels the stored blood, damaging enemies around you for a short
# duration." The 0.5 node (Life spent fills Life Flask charges, a full flask's charges consumed on Hit for % of damage as
# extra Physical: models.sanguine_model) is gone, but our tree data is still 0.5's until the 11 Dec export, so its lines
# still match the ledger's sanguine-tides entry: under 1.0 sanguine_model counts nothing (an OVERCOUNT taken away). The
# new Blood Reservoir skill (damage from blood stored out of Leech) is not modelled here yet: WAITS-1.0-DATA (its stats).
SANGUINE_TIDES_10_NOTE = {
    "label": "Sanguine Tides (1.0)", "value": "not counted",
    "basis": ("reworked in 1.0 (1.0.0 line 749): the 0.5 node's Life Flask charges and extra Physical are gone; it now "
              "grants Blood Reservoir (blood stored from Leech, released as an area hit), not yet modelled: its 1.0 "
              "numbers wait for the 11 Dec game files"),
    "confidence": "HIGH (the patch note)"}


# ---- Bypassing a cooldown restarts it ----------------------------------------------------------------------------------
# 1.0.0 line 855: "Bypassing a skill's cooldown now also restarts its cooldown." In 0.5 a bypass (a use paid with a
# charge, or Rage with Enraged Warcry, while the skill is on cooldown) left the running cooldown alone, so the cooldown's
# own uses went on and the bypasses ADDED to them (conditions.bypass_mods: e more uses a second on top of the plain rate
# p). In 1.0 each bypass starts the cooldown again, so a cooldown use comes only after a full cooldown with no bypass in
# it. HEADLINE (MEDIUM-LOW): the spare charges arrive at random (the Poisson refresh model the charge code uses) at e a
# second, each spent at once (the skill is always on cooldown between uses: a cooldown use fires the moment it's ready),
# so the time between uses is min(cooldown, the wait for a spare charge): mean (1 - e^(-e x c)) / e with c = 1 / p, and
# the uses a second r = e / (1 - e^(-e / p)), the added uses r - p (at most e: e.g. e = p adds 0.58 p, not p). The charges
# spent stay e a second. ROW: evenly spaced spares (one every 1 / e s): r = max(p, e), the added uses max(0, e - p).
def bypass_restart_added(e: float, plain: float) -> float:
    """Uses a second a bypass at `e` a second adds above the cooldown rate `plain` (1.0.0 line 855: a bypass restarts
    the cooldown). Under POE2_RULES=0.5 the 0.5 reading: e (the bypasses simply add)."""
    if e <= 0:
        return 0.0
    if not rules10.on() or plain <= 0:
        return e
    import math
    return max(0.0, e / -math.expm1(-e / plain) - plain)


def bypass_restart_even(e: float, plain: float) -> float:
    """The evenly-spaced row of bypass_restart_added: max(0, e - plain) under 1.0, e under 0.5."""
    return max(0.0, e - plain) if rules10.on() and plain > 0 else max(e, 0.0)


# ---- Arcane Surge --------------------------------------------------------------------------------------------------------
# 1.0.0 line 554: "The Arcane Surge Buff now lasts for 8 seconds (previously 4)" (every source that names no duration:
# conditions.ARCANE_SURGE_DURATION, 0.5's KeywordPopups "lasts for 4 seconds by default"). 1.0.0 line 1176, the Arcane
# Surge support: "after spending 40% of your maximum Mana on Supported Skills (previously 100% ...) ... for the default
# duration of 8 seconds (previously 10)" (0.5: support_arcane_surge_gain_buff_on_%_of_maximum_mana_use_threshold 100,
# support_arcane_surge_base_duration_ms 10000 at its one level, PoB sup_int.lua 614-615).
ARCANE_SURGE_SECONDS_10 = 8.0  # (1.0.0 lines 554, 1176)
ARCANE_SURGE_SUPPORT_PCT_10 = 40.0  # (1.0.0 line 1176)


def arcane_surge_default_s(old: float) -> float:
    """Arcane Surge's default duration: 8 s under 1.0, `old` (0.5's 4 s) under POE2_RULES=0.5."""
    return ARCANE_SURGE_SECONDS_10 if rules10.on() else old


def arcane_surge_support(pct: float, seconds: float) -> tuple[float, float]:
    """(threshold % of maximum Mana, seconds) of the Arcane Surge support: 1.0's (40, 8), or the gem data's under 0.5."""
    return (ARCANE_SURGE_SUPPORT_PCT_10, ARCANE_SURGE_SECONDS_10) if rules10.on() else (pct, seconds)

# ---- Infusions collected wherever they fall: Living Bomb, Frost Bomb, Orb of Storms --------------------------------------
# 1.0.0 line 929: "Infusions generated with Living Bomb, Frost Bomb and Orb of Storms are now automatically collected by
# the caster, no matter how far away they are." assumptions.BOSS_SPOT_INFUSIONS (MECHC33, R26-35) left Living Bomb's and
# Frost Bomb's Remnants uncollected while you stand still at range (they appear at the boss): under 1.0 they are
# collected. Snap's and Siphon Elements' stay in that rule (the line names only the three; whether theirs changed is
# UNVERIFIED: the note is silent, so the 0.5 reading stands). Orb of Storms was never in it (its Orb can sit at your feet).
AUTO_COLLECTED_INFUSIONS_10 = ("Living Bomb", "Frost Bomb", "Orb of Storms")  # (1.0.0 line 929)


def out_of_reach_infusions(old: tuple[str, ...]) -> tuple[str, ...]:
    """The Infusion sources whose Remnants a ranged, standing-still build can't collect: under 1.0 without
    AUTO_COLLECTED_INFUSIONS_10; under 0.5 `old`."""
    return tuple(n for n in old if n not in AUTO_COLLECTED_INFUSIONS_10) if rules10.on() else tuple(old)
