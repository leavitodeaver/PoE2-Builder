"""SEEDFIX1 (16 Dec 2026) through a real engine: GAP 1, a pasted code's items get the ledger's item corrections (and a
result pasted back gets no line twice); GAP 2, a choose-one ascendancy pick saved the way current PoB saves it
(<VariantOverride effectId nodeId>) survives the load and is written back on export. Boots one PoB engine."""

from __future__ import annotations

import faulthandler
import os
import re

import pytest

from builder.data import GameData
from builder.search import pasted_items
from tests.test_seedfix1 import BENEVOLENCE

F = ["CombinedDPS", "TotalDPS", "AverageHit", "IgniteDPS", "MainHand.ChaosHitAverage", "MainHand.FireHitAverage",
     "MainHand.PhysicalHitAverage"]
LUCID_DREAMING, CHOICE_OF_POWER = 52395, 664  # (Acolyte of Chayula; "All Flames of Chayula that you manifest are Purple")


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("POE2_TREE", "1.0")  # (THE USER's codes are on the 1_0 tree; the engine reads it at boot)
        yield PobEngine()
    if enabled:
        faulthandler.enable()


def _xml(engine) -> str:
    out = engine.call("exportXml")
    return out["xml"] if isinstance(out, dict) else out


def _ttr(engine, stat_set: int = 1) -> dict:
    groups = engine.call("groups")["groups"]
    index = next(g["index"] for g in groups if any(s.get("name") == "Tear Through Reality" for s in g.get("skills") or []))
    return engine.call("setGroup", index=index, main=True, skillPart=1, statSet=stat_set, fields=F)["stats"]


# a rare adding Fire to Attacks (nothing to correct on it): Chaos Incarnate's Fire -> Chaos conversion shows on its Fire
FIRE_RING = "\n".join(["Rarity: RARE", "Probe Loop", "Ruby Ring", "Implicits: 0", "Adds 40 to 60 Fire damage to Attacks"])


def _pasted_benevolence(engine) -> str:
    engine.call("newBuild")
    engine.call("setClass", className="Monk", ascendancy="Acolyte of Chayula")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", raw=BENEVOLENCE, fields=[])
    engine.call("equip", slot="Ring 1", raw=FIRE_RING, fields=[])
    return _xml(engine)


def _allocated(engine) -> set[int]:
    # (bridge.allocatedNodes leaves ascendancy nodes out: facts' passives hold them)
    return {p["id"] for p in engine.call("facts", fields=[])["passives"]}


def test_a_pasted_benevolence_hits_with_chaos_and_its_ignite_reads_chaos_res(engine):
    xml = _pasted_benevolence(engine)
    engine.call("loadXml", xml=xml)
    raw, raw_tear = _ttr(engine), _ttr(engine, 2)
    engine.call("loadXml", xml=xml)
    notes = pasted_items.correct_loaded(engine.call)
    assert notes and "Benevolence" in notes[0]
    fixed_tear = _ttr(engine, 2)
    fixed = _ttr(engine)
    # Chaos Incarnate's conversions: as pasted the ring's Fire stayed Fire; corrected the Tear hit is all Chaos, and so is
    # the Dash's: the Fire the Dash GAINS (its own stat) is converted too, as the game orders it (RESEARCH114 Q1;
    # bridge.skillGainShift; PoB alone left it Fire, POE2T28806), unless POE2_SKILL_GAIN_CONVERSION=0
    assert raw_tear.get("MainHand.FireHitAverage", 0) > 0
    assert fixed_tear.get("MainHand.PhysicalHitAverage", 0) == 0 and fixed_tear.get("MainHand.FireHitAverage", 0) == 0
    assert fixed_tear["MainHand.ChaosHitAverage"] > raw_tear.get("MainHand.ChaosHitAverage", 0)
    if os.environ.get("POE2_SKILL_GAIN_CONVERSION") != "0":
        assert fixed.get("MainHand.FireHitAverage", 0) == 0 and fixed["MainHand.ChaosHitAverage"] > 0
    assert fixed.get("IgniteDPS", 0) > raw.get("IgniteDPS", 0)  # (Chaos can Ignite; 240% Ignite magnitude)
    if fixed.get("IgniteDPS"):  # (Chaos can Ignite / Ignite as Chaos: the boss's Chaos res, not its Fire res)
        at = {}
        for fire, chaos in ((0, 0), (75, 0), (0, 40)):
            at[(fire, chaos)] = engine.call("setConfig", vars={"enemyFireResist": fire, "enemyChaosResist": chaos},
                                            fields=["IgniteDPS"])["stats"]["IgniteDPS"]
        assert at[(0, 0)] == pytest.approx(at[(75, 0)]) and at[(0, 40)] < at[(0, 0)]


def test_a_result_pasted_back_scores_the_same_with_no_line_twice(engine):
    engine.call("loadXml", xml=_pasted_benevolence(engine))
    pasted_items.correct_loaded(engine.call)
    first = _ttr(engine)
    result = _xml(engine)
    engine.call("loadXml", xml=result)
    assert pasted_items.correct_loaded(engine.call) == []
    again = _ttr(engine)
    assert again["CombinedDPS"] == pytest.approx(first["CombinedDPS"])
    weapon = engine.call("equipped")["slots"]["Weapon 1"]
    assert sum("Convert 100% of Fire Damage of Attack Skills to Chaos Damage" in x for x in weapon.split("\n")) == 1


def _chayula_with_choice_of_power(engine) -> str:
    engine.call("newBuild")
    engine.call("setClass", className="Monk", ascendancy="Acolyte of Chayula")
    engine.call("setLevel", level=90)
    engine.call("allocate", add=[LUCID_DREAMING, CHOICE_OF_POWER])
    assert {LUCID_DREAMING, CHOICE_OF_POWER} <= _allocated(engine)
    return _xml(engine)


def test_the_export_writes_the_pick_as_current_pob_saves_it(engine):
    xml = _chayula_with_choice_of_power(engine)
    assert f'<VariantOverride effectId="{CHOICE_OF_POWER}" nodeId="{LUCID_DREAMING}"/>' in xml
    assert xml.count("<VariantOverride") == 1


def test_a_pick_saved_by_current_pob_survives_the_load_and_the_export(engine):
    xml = _chayula_with_choice_of_power(engine)
    # current PoB's own form: only the parent in nodes, the pick in the VariantOverride
    nodes = re.search(r'\snodes="([^"]*)"', xml).group(1)
    theirs = xml.replace(nodes, ",".join(x for x in nodes.split(",") if x != str(CHOICE_OF_POWER)), 1)
    left = re.search(r'\snodes="([^"]*)"', theirs).group(1).split(",")
    assert str(CHOICE_OF_POWER) not in left and str(LUCID_DREAMING) in left
    engine.call("loadXml", xml=theirs)
    ids = _allocated(engine)
    assert CHOICE_OF_POWER in ids and LUCID_DREAMING in ids
    again = _xml(engine)
    assert f'<VariantOverride effectId="{CHOICE_OF_POWER}" nodeId="{LUCID_DREAMING}"/>' in again
    assert again.count("<VariantOverride") == 1  # (the load's own element and the export's are one, not two)


def test_a_variant_override_whose_parent_isnt_allocated_adds_nothing(engine):
    engine.call("newBuild")
    engine.call("setClass", className="Monk", ascendancy="Acolyte of Chayula")
    xml = _xml(engine).replace("<Overrides>", f'<Overrides>\n<VariantOverride effectId="{CHOICE_OF_POWER}" '
                                              f'nodeId="{LUCID_DREAMING}"/>', 1)
    engine.call("loadXml", xml=xml)
    assert CHOICE_OF_POWER not in _allocated(engine)
