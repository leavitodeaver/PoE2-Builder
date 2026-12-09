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
