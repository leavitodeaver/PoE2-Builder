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


# ---------------------------------------------------------------------------------------------------------------------
# (PARSE4 row 1, part 2) Model-written counts: a model's raw_mod("Multiplier:<X>", "BASE", fractional) (Mist Ravens'
# mean flock, Demon Form's mean Demonflame, Virtuous's motes, a self-curse's kept share, the boss's Power with
# Runefather's Challenge share) is floored the same way. Their per-stack lines are whatever the build holds (skills,
# items, ledger stand-ins), so they are read from PoB (bridge.multiplierLines) and each one's dropped fraction goes back
# as a "Twin" of the line (MECHC92's kind), one pass behind like Rage's (the count read from PoB, moved by this pass's
# own offsets). Linear lines only: a step line (per N, a total limit) or a threshold keeps PoB's step, said in the note.
FRACTION_TAG = "FlooredFraction"


def model_vars(mods: list[dict]) -> set[str]:
    """The Multiplier variables a model writes a fractional BASE value into this pass."""
    return {m["name"][len("Multiplier:"):] for m in mods or []
            if m.get("kind") == "Raw" and str(m.get("name", "")).startswith("Multiplier:") and m.get("type") == "BASE"
            and not m.get("skill") and m.get("tag") != FRACTION_TAG
            and abs(float(m.get("value") or 0) - round(float(m.get("value") or 0))) > WHOLE_TOL}


def _own_sum(mods: list[dict] | None, var: str) -> float:
    return sum(float(m.get("value") or 0) for m in mods or [] if m.get("kind") == "Raw" and m.get("type") == "BASE"
               and m.get("name") == f"Multiplier:{var}" and not m.get("skill"))


def fraction_twins(read: dict, mods: list[dict], previous: list[dict] | None) -> tuple[list[dict], list[dict]]:
    """(twin mods, notes) from bridge.multiplierLines' `read`: each linear line at count n + f (PoB: n) gets a twin
    worth its f (MORE: the ratio that makes PoB's n into n + f). The count is PoB's read moved from the previous pass's
    own BASE offsets to this pass's."""
    from builder.search.models import twin_mod  # (MECHC92's Twin)

    if not read or not read.get("found"):
        return [], []
    twins: list[dict] = []
    parts: list[str] = []
    gaps: list[str] = []
    for line in read.get("lines") or []:
        var = line.get("var")
        typ, value = line.get("type"), float(line.get("value") or 0)
        if typ not in ("INC", "BASE", "MORE") or value == 0:
            continue
        count = float(line.get("count") or 0) - _own_sum(previous, var) + _own_sum(mods, var)
        if line.get("limit") is not None:
            count = min(count, float(line["limit"]))
        pob = math.floor(count + 0.0001)
        frac = count - pob
        if frac < WHOLE_TOL or count <= 0:
            continue
        if line.get("step"):
            gaps.append(f"{line.get('name')} {typ} per {var} (a step line: PoB's step at the mean)")
            continue
        if typ == "MORE":
            low = 1 + value * pob / 100
            twin = 100.0 * ((1 + value * count / 100) / low - 1) if low > 0 else 0.0
        else:
            twin = value * frac
        if abs(twin) < 1e-9:
            continue
        # (PARSE5, AUDIT97 A67-330: a SkillName tag alone also reached a same-named copy of the skill in another group,
        # one without the line, when that copy was scored: an OVERCOUNT) a skill copy's line is tagged to its own
        # socket group too (BridgeGroup<index>, as models.in_group's mods); a copy with no group whose name another
        # copy shares is left out (named in the note), a lone name keeps the SkillName tag
        group = line.get("group") if line.get("skill") and not line.get("minion") else None
        if line.get("skill") and not line.get("minion") and group is None \
                and int((read.get("named") or {}).get(line["skill"]) or 0) > 1:
            gaps.append(f"{line.get('name')} {typ} per {var} on {line['skill']} (a copy with no socket group beside "
                        "same-named ones)")
            continue
        mod = twin_mod(line, twin, FRACTION_TAG)
        if line.get("skill"):
            mod["tags"] = list(mod["tags"]) + [{"type": "SkillName", "skillName": line["skill"]}]
        if group is not None:
            mod["tags"] = list(mod["tags"]) + [{"type": "Condition", "var": f"BridgeGroup{int(group)}"}]
        if line.get("minion"):
            mod["minion"] = True
        twins.append(mod)
        parts.append(f"{line.get('name')} {typ} {value:g} per {var}{' (minion)' if line.get('minion') else ''}: "
                     f"{count:.2f}, PoB {pob:g}")
    if not twins and not gaps:
        return [], []
    note = {"label": "Mean counts PoB rounds down: the fraction put back*",
            "value": f"{len(twins)} line(s)",
            "basis": ("PoB floors a Multiplier count (ModStore.lua 530); the models' mean counts are fractional, so each "
                      "line read per whole stack gets its fraction back (linear between the two whole counts): "
                      + "; ".join(parts[:8]) + (f"; not put back: {'; '.join(gaps[:4])}" if gaps else "")),
            "confidence": "HIGH (PoB's own lines, linear)", "entry": "parse4-floored-fraction"}
    return twins, [note]
