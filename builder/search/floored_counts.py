"""(PARSE4 row 1; PARSE3's a76a4b824 finding) Fractional mean counts that PoB rounds DOWN.

PoB's ModStore floors the count a "Multiplier" tag reads (ModStore.lua 530: m_floor(base / (div or 1) + 0.0001)), so a
mean count handed to PoB as a config box (2.6 Power Charges held, 1.7 times Hit Recently, 0.8 Fragile Regrowth) scores as
its whole part: 2, 1, 0. Every "per Power Charge" line counted 2 of the 2.6 (an UNDERCOUNT of up to one whole stack's
effect, all of it under 1). Each box below is read by PoB through such tags (checked: scratch/parse4/mult_use.py over
PoB's src, the ConfigOptions apply of each box and every `type = "Multiplier"` / GetMultiplier / "Multiplier:<var>" read
of the variable it sets; PowerCharge / FrenzyCharge / EnduranceCharge from output.*Charges, CalcPerform 996).

The fix is the one fight_ramp already uses for Withered's real-fight mean (RAMP1): the box goes in as ceil(mean) for
the mean's fractional share of the fight and floor(mean) the rest, through the box's on / off weighing
(Search.weigh_uptimes: D(on) x (u + (1 - u) x D(off) / D(on))). A line read per whole stack is linear in the count
between the two, so the weighing gives exactly the line at the mean (a share-weighted reading of PoB's own
step, not a model of how the count moves in the fight; MEDIUM where a "while at maximum" line also reads it: then the
mean's two neighbours stand in for the count's spread).

Not here: Rage (MECHC92's bridge.rageFloor / models.rage_fraction already put the floored fraction back); Incision
(_incision_stacks rounds to the nearest whole stack, its own rule); the boxes whose value function already gives a
share (Withered from fight_ramp, Shock / Chill's two-state readings): skipped when the box already has a share.
"""
from __future__ import annotations

import math

# box -> the value that means "no stacks" for the box's off state, or None where PoB has none (the split is then
# skipped under one whole stack: the box's mean is left as before, which PoB floors to 0, said in the basis).
# A "count" box ignores 0 (ConfigTab.lua 1184: applied only when not 0), so False (unset) is "none" unless the box
# has a placeholder: Sigil of Power's placeholder is 1 stage (countAllowZero: 0 is applied); Shock / Chill Stacks'
# placeholder is 1 and a "count" box can't say 0; an unset Power / Frenzy / Endurance override is the MAXIMUM
# (CalcPerform 929: Override or the maximum), so none of those can be 0 through the box.
FLOORED_COUNTS: dict[str, object] = {
    "overridePowerCharges": None,
    "overrideFrenzyCharges": None,
    "overrideEnduranceCharges": None,
    "multiplierBeenHitRecently": False,
    "multiplierFragileRegrowth": False,
    "scavengedPlatingStacks": False,
    "windDancerStacks": 0,
    "sigilOfPowerStages": 0,
    "configResonanceCount": False,
    "multiplierCombo": False,
    "multiplierPoisonAppliedRecently": False,
    "multiplierBlockedPast10Sec": False,
    "multiplierWitheredStackCount": False,
    "ShockStacks": None,
    "ChillStacks": None,
}
WHOLE_TOL = 1e-6  # a mean within this of a whole number is that number


def split(found: dict, uptimes: dict, off_values: dict, switch_on: float) -> dict[str, float]:
    """Split each fractional floored box in `found` (var -> (value, basis, ...)) into ceil for its fractional share
    (uptimes[var]) and floor the rest (off_values[var]; nothing stored where the floor is the box unset). Boxes that
    already have a share or an off value are left alone. Returns {var: the mean} for the boxes split (in place)."""
    means: dict[str, float] = {}
    for var, zero in FLOORED_COUNTS.items():
        got = found.get(var)
        if got is None or var in uptimes or var in off_values:
            continue
        value = got[0]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            continue
        low = math.floor(value + WHOLE_TOL)
        frac = value - low
        if frac < WHOLE_TOL:
            continue
        if low == 0 and (zero is None or frac < switch_on):
            # (no "0 stacks" for this box's off state, or a share too small to switch on: as before, PoB's floor 0)
            found[var] = (value, f"{got[1]}; PoB floors this count to {low} (ModStore.lua 530) and the box has no "
                                 f"0 to weigh it against: the {frac:.2f} not counted (an UNDERCOUNT, small)", *got[2:])
            continue
        found[var] = (float(low + 1), f"{got[1]}; PoB floors this count (ModStore.lua 530), so the mean {value:.2f} goes "
                                      f"in as {low + 1} for {frac:.0%} of the fight and {low} the rest (weighed: the "
                                      f"lines read per whole stack at the mean)", *got[2:])
        uptimes[var] = frac
        if low > 0:
            off_values[var] = float(low)
        elif zero is not False:
            off_values[var] = zero
        means[var] = float(value)
    return means
