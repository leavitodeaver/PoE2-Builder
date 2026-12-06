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


@pytest.fixture(scope="module")
def boneshatter(engine):
    """(COVU7) A Boneshatter search build: a PHYSICAL hit, so the boss's Armour cuts it. POE2T12629 ran the shred check on
    the gate4 build, whose main gives TotalDPS 0: it passed with 0 >= 0 and showed nothing."""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def test_hazard_shred_mods_lower_the_boss_armour(boneshatter):
    build = boneshatter.build
    base = list(boneshatter.assumptions.mods)
    shred = ["Enemies affected by your Hazards Recently have 25% reduced Armour",
             "Enemies affected by your Hazards Recently have 25% reduced Evasion Rating"]
    mods, notes = models.hazard_shred_model(shred, {"Speed": 1.0}, None, {"Caltrops": 1.0})
    assert len(mods) == 2 and notes[0]["value"] > 0.9

    def dps(extra):
        return build.call("setAssumptions", mods=base + extra, fields=["TotalDPS"])["stats"]["TotalDPS"]

    none = dps([])
    probe = [models.raw_mod("Armour", "INC", -10000, enemy=True)]  # (the boss with no Armour left: the ceiling)
    shredded = dps(probe)
    real = dps(mods)
    print("TotalDPS none / -10000% armour / shred", none, shredded, real)
    assert none > 0  # (a real hit to read, unlike 12629's gate build)
    assert shredded > none  # (the enemy-side Armour path reaches the hit: the boss has Armour)
    assert none < real < shredded  # (25% less Armour at ~the whole fight's share: some, not all, of the ceiling)
