"""R10 MODEL20 on real PoB (the manager's ruling 12 Dec 07:30, RECHECK2 turn 6): PoB rounds a layer's MORE product to 2
decimals (ModDB / ModList MoreInternal and MoreInternalMulti), so a model's 0.3% MORE line vanished and a 0.7% one read
as 1%. engine/bridge.lua's installExactDpsMore (GEM40's "DPS" layer, now every name) multiplies our lines (source
"Assumption...") in exact and leaves PoB's own mods rounded as PoB rounds them. Damage goes through MoreInternalMulti
(its type names), Speed through MoreInternal. Needs the game-data dump."""
from __future__ import annotations

import faulthandler

import pytest

from builder.search.models import raw_mod


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    engine = PobEngine()
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    yield engine
    engine.close()
    if enabled:
        faulthandler.enable()


FIELDS = ["AverageHit", "Speed", "TotalDPS"]
# (a big flat Lightning hit, so PoB's whole-number min / max damage can't hide a 0.3% line: Spark 20's own hit is ~62)
FLAT = [raw_mod("LightningMin", "BASE", 100000.0), raw_mod("LightningMax", "BASE", 100000.0)]


def _stats(engine, mods):
    engine.call("setAssumptions", mods=FLAT + mods, fields=[])
    return engine.call("setConfig", vars={}, fields=FIELDS)["stats"]


@pytest.mark.parametrize("name,field,value", [("Damage", "AverageHit", 0.3), ("Damage", "AverageHit", 0.7),
                                              ("DPS", "TotalDPS", 0.3), ("DPS", "TotalDPS", 0.7)])
def test_small_more_lines_arrive_exact(engine, name, field, value):
    base = _stats(engine, [])
    moved = _stats(engine, [raw_mod(name, "MORE", value)])
    print("PROBE exact-more", name, value, base[field], moved[field])
    engine.call("setAssumptions", mods=[], fields=[])
    assert base[field] > 0
    # (rounded before: 0.3% -> x1.00, 0.7% -> x1.01; POE2T21278 read Damage 0.7% on Spark's own hit as x1.0088)
    assert moved[field] / base[field] == pytest.approx(1 + value / 100, rel=2e-5)


def test_two_lines_multiply_exact_and_cancel(engine):
    base = _stats(engine, [])
    both = _stats(engine, [raw_mod("Damage", "MORE", 0.4), raw_mod("Damage", "MORE", -0.4)])
    engine.call("setAssumptions", mods=[], fields=[])
    assert both["AverageHit"] / base["AverageHit"] == pytest.approx(1.004 * 0.996, rel=2e-5)


@pytest.mark.parametrize("value", [0.3, 0.7])
def test_speed_keeps_pobs_own_rounding_of_the_whole_speed_multiplier(engine, value):
    # (NOT the MORE layer: CalcOffence ~2950 sets output.Speed = 1 / (baseTime / round((1 + inc / 100) * more, 2) ...),
    # so the whole speed multiplier is rounded once more, after More() handed ours back exact (POE2T21278: 0.3% -> x1.00,
    # 0.7% -> x1.01). Pinned: the manager 12 Dec 08:52 (1), left as PoB has it (it may match the game's display; UNVERIFIED).)
    base = _stats(engine, [])
    moved = _stats(engine, [raw_mod("Speed", "MORE", value)])
    engine.call("setAssumptions", mods=[], fields=[])
    assert moved["Speed"] / base["Speed"] == pytest.approx(round(1 + value / 100, 2), rel=1e-9)
