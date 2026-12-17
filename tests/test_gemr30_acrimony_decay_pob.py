"""GEMR30 (MECHR26 rows 384 / 419) on real PoB (the 1.0 overlay): Acrimony's 20% more Non-Ailment damage over time and
Decay's 25% less damage, which PoB maps nowhere, are mapped by engine/bridge.lua. Skipped without the 1.0 overlay."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27464856"
FIELDS = ["TotalDot", "TotalDPS", "FullDPS", "IgniteDPS", "PoisonDPS", "BleedDPS", "CombinedDPS"]


@pytest.fixture(scope="module")
def engine10():
    if not (OVERLAY / "Data" / "Skills" / "sup_int.lua").exists():
        pytest.skip("no 1.0 PoB data overlay 27464856")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_TREE")}
    os.environ.pop("POE2_RULES", None)
    os.environ["POE2_TREE"] = "1.0"
    os.environ["POE2_POB_DATA"] = "1.0"
    os.environ["POE2_POB_DATA_DIR"] = str(OVERLAY)
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        engine = PobEngine()
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def score(engine, *gems):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="\n".join(gems), main=True)
    return engine.call("stats", fields=FIELDS)


def test_acrimony_twenty_percent_more_skill_dot(engine10):
    alone = score(engine10, "Contagion 20/0 1")
    with_ = score(engine10, "Contagion 20/0 1", "Acrimony 1/0 1")
    print("Contagion", alone, "with Acrimony", with_)
    assert alone["TotalDot"] > 0
    assert with_["TotalDot"] == pytest.approx(alone["TotalDot"] * 1.2, rel=1e-3)
    for ailment in ("IgniteDPS", "PoisonDPS", "BleedDPS"):  # (Non-Ailment only: the counter MORE nets them to x1)
        assert (with_.get(ailment) or 0) == pytest.approx(alone.get(ailment) or 0, rel=1e-3, abs=1e-6)


def test_decay_twenty_five_percent_less_damage(engine10):
    alone = score(engine10, "Contagion 20/0 1")
    with_ = score(engine10, "Contagion 20/0 1", "Decay 1/0 1")
    print("Contagion", alone, "with Decay", with_)
    assert with_["TotalDot"] == pytest.approx(alone["TotalDot"] * 0.75, rel=1e-3)


def test_chayulas_grasp_extra_chaos_per_curse(engine10):
    """MECHR26 row 281: 30% of damage gained as extra Chaos per Curse on the target (PoB's Multiplier:CurseOnEnemy), on
    its Crushing Vacuum set (2), read through useRates' statSets (MECH82's set choice)."""
    engine10.call("newBuild")
    engine10.call("setLevel", level=90)
    engine10.call("addSkillGroup", text="Chayula's Grasp 20/0 1", main=True)
    index = engine10.call("groups")["groups"][0]["index"]

    def vacuum():
        row = engine10.call("useRates", indices=[index], statSets=[2])["rates"][0]
        return row.get("AverageHit") or 0.0, row.get("ChaosHitAverage") or 0.0, row.get("PhysicalHitAverage") or 0.0

    alone = vacuum()
    engine10.call("addSkillGroup", text="Enfeeble 20/0 1")
    cursed = vacuum()
    engine10.call("addSkillGroup", text="Despair 20/0 1")
    two = vacuum()
    print("Chayula's Grasp (hit, chaos, phys)", alone, "one curse", cursed, "two curses", two)
    assert alone[0] > 0
    # a Curse on the target adds the gain (before the mapping: POE2T32077, Enfeeble moved nothing, 799 -> 799); the
    # default limit is ONE Curse, so the second group's Despair takes Enfeeble's slot (CurseOnEnemy stays 1) and its own
    # Chaos effect raises the hit further (before the mapping 664 -> 830 Chaos; after 913 -> 1,141: x1.375 both ways)
    assert cursed[0] > alone[0] * 1.05 and two[0] > cursed[0] * 1.05
    assert two[1] / cursed[1] == pytest.approx(830 / 664, rel=1e-3)  # (one Curse both times: Despair's own effect only)
