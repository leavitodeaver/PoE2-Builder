"""R10 MODEL14 through a real PoB engine: Premeditation's Damage MORE and Potential's CritChance MORE (r10_models10) land
on the main skill at their shares; and a build's assumptions run with the hook in place."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _build(engine, main: str):
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    return search.build


def test_premeditation_and_potential_mods_move_the_main_skill(engine):
    from builder.search import r10_models10

    build = _build(engine, "Spark")
    build.call("setAssumptions", mods=[], fields=[])
    before = build.call("stats", fields=["TotalDPS", "CritChance"])
    mods, _ = r10_models10.premeditation_mods("Spark", 1.0, 2.0, 15.0, "test")  # (half the uses: x1.075)
    build.call("setAssumptions", mods=mods, fields=[])
    dmg = build.call("stats", fields=["TotalDPS", "CritChance"])
    mods, _ = r10_models10.potential_mods("Spark", 1.0, 1.0, 40.0, "test")  # (every use: x1.4 crit chance)
    build.call("setAssumptions", mods=mods, fields=[])
    crit = build.call("stats", fields=["TotalDPS", "CritChance"])
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL14 gems", before, dmg, crit, flush=True)
    assert before["TotalDPS"] > 0
    assert dmg["TotalDPS"] / before["TotalDPS"] == pytest.approx(1.075, rel=0.01)
    assert crit["CritChance"] > before["CritChance"]
    assert crit["CritChance"] <= min(100.0, before["CritChance"] * 1.4) + 1e-6


def test_a_build_settles_with_the_hook_in_place(engine):
    build = _build(engine, "Boneshatter")  # (settle runs Assumptions.models, the 1.0 block with the new hook)
    assert build.call("stats", fields=["TotalDPS"])["TotalDPS"] > 0


def test_the_stance_buffs_move_a_real_build(engine):
    from builder.search import r10_models10 as r

    build = _build(engine, "Boneshatter")
    build.call("setAssumptions", mods=[], fields=[])
    before = build.call("stats", fields=["Speed", "Armour", "Evasion"])
    mods, notes = r.stance_mods(["Gain Champion of Sarn for 8 seconds when you enter a Sand Stance",
                                 "Gain Champion of Theopolis for 8 seconds when you enter a Blood Stance"],
                                1.0, 1.0, "test")  # (one entry a second each: both up all fight)
    build.call("setAssumptions", mods=mods, fields=[])
    after = build.call("stats", fields=["Speed", "Armour", "Evasion"])
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL14 stance", before, after, notes[0]["value"], flush=True)
    assert after["Speed"] > before["Speed"]
    if before.get("Armour"):
        assert after["Armour"] > before["Armour"]


def test_chaos_incarnate_converts_a_real_attack_and_its_ignite_reads_chaos(engine):
    from builder.search import r10_models10 as r

    build = _build(engine, "Boneshatter")
    hits = ["PhysicalHitAverage", "ChaosHitAverage", "FireHitAverage"]
    fields = ["TotalDPS", "IgniteDPS", *hits, *(f"MainHand.{h}" for h in hits)]
    extra = [{"kind": "Line", "line": "Adds 100 to 200 Fire Damage to Attacks", "scale": 1.0},
             {"kind": "Line", "line": "Adds 100 to 200 Chaos Damage to Attacks", "scale": 1.0}]
    build.call("setAssumptions", mods=extra, fields=[])
    before = build.call("stats", fields=fields)
    mods, notes = r.chaos_incarnate_mods(["Chaos Incarnate"])
    build.call("setAssumptions", mods=extra + mods, fields=[])
    after = build.call("stats", fields=fields)
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL14 chaos incarnate", before, after, flush=True)
    for d in (before, after):
        for h in hits:
            d[h] = d.get(h, d.get(f"MainHand.{h}", 0.0)) or 0.0
    assert before["PhysicalHitAverage"] > 0 and before["FireHitAverage"] > 0
    assert after["PhysicalHitAverage"] == pytest.approx(0, abs=1e-6)
    assert after["FireHitAverage"] == pytest.approx(0, abs=1e-6)
    assert after["ChaosHitAverage"] > before["ChaosHitAverage"]
    assert r.chaos_incarnate_mods(["Some other line"]) == ([], [])
