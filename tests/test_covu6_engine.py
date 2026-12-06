"""COVU6: its bridge read (bridge.mainDamageInc) and the Shredding Contraptions enemy mods through a real PoB engine.
Boots one engine on a gate build (benchmarks/results/gate4-20261112-152004.json's first row, as test_engine_cost_whatif)."""
from __future__ import annotations

import faulthandler
import json
from pathlib import Path

import pytest

from builder.data import GameData
from builder.pob import codes
from builder.search import models

ET = Path(__file__).resolve().parents[1] / "benchmarks" / "results" / "gate4-20261112-152004.json"


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    eng = PobEngine()
    eng.call("loadXml", xml=codes.decode(json.loads(ET.read_text(encoding="utf-8"))["rows"][0]["code"]))
    yield eng
    if enabled:
        faulthandler.enable()


def test_main_damage_inc_reads_the_main_skills_sums(engine):
    read = engine.call("mainDamageInc")
    print("mainDamageInc", read)
    assert read["found"] is True
    assert all(isinstance(read[k], (int, float)) for k in ("physical", "cold", "fire", "lightning"))


def test_hazard_shred_mods_lower_the_boss_armour(engine):
    shred = ["Enemies affected by your Hazards Recently have 25% reduced Armour",
             "Enemies affected by your Hazards Recently have 25% reduced Evasion Rating"]
    mods, notes = models.hazard_shred_model(shred, {"Speed": 1.0}, None, {"Caltrops": 1.0})
    assert len(mods) == 2 and notes[0]["value"] > 0.9
    none = engine.call("setAssumptions", mods=[], fields=["TotalDPS"])["stats"]["TotalDPS"]
    probe = [models.raw_mod("Armour", "INC", -10000, enemy=True)]  # (enough to show the enemy-side path works)
    shredded = engine.call("setAssumptions", mods=probe, fields=["TotalDPS"])["stats"]["TotalDPS"]
    real = engine.call("setAssumptions", mods=mods, fields=["TotalDPS"])["stats"]["TotalDPS"]
    print("TotalDPS none / -10000% armour / shred", none, shredded, real)
    assert shredded >= none and real >= none
