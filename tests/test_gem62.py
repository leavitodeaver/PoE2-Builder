"""GEM62: a set model's "Damage" mix line lands at its factor against an armoured boss (PoB applies the line before the
boss's Armour, which takes a larger share of a smaller hit: a cut landed harder, a raise softer); and every set model
reads its stat sets' rows without its own line (bridge setRates `without`). The engine test needs the game-data dump."""

from __future__ import annotations

import faulthandler
import re
from pathlib import Path

import pytest

from builder.search import models
from builder.search.models import Skill


def test_a_damage_mix_line_carries_the_armour_as_though_at_one_over_its_factor():
    mods = models.set_mix_mods("Damage", 0.25, "Boneshatter", "t")
    assert [(m["name"], m["type"], m.get("skill"), m.get("tag")) for m in mods] == [
        ("Damage", "MORE", "Boneshatter", "t"), (models.ARMOUR_AS_THOUGH_LINE, "MORE", "Boneshatter", "t")]
    assert mods[0]["value"] == pytest.approx(-75) and mods[1]["value"] == pytest.approx(300)
    assert [m["name"] for m in models.set_mix_mods("DPS", 0.25, "Boneshatter", "t")] == ["DPS"]  # (after Armour)
    assert models.set_mix_mods("Damage", 1.0, "Boneshatter", "t") == []


def test_the_switch_off_sends_the_damage_line_alone(monkeypatch):
    monkeypatch.setattr(models, "ARMOUR_AS_THOUGH", False)
    assert [m["name"] for m in models.set_mix_mods("Damage", 2.0, "Boneshatter", "t")] == ["Damage"]


def test_a_raised_strike_carries_it_too():
    from tests.test_gem_description_mode import MAIN_STUN_STATS, _bone_sets

    mods, _ = models.stun_set_model(Skill("Boneshatter", 1, attack=True, melee=True), "Initial Strike", _bone_sets(),
                                    MAIN_STUN_STATS, 2.0, "x")
    assert [m["name"] for m in mods] == ["Damage", models.ARMOUR_AS_THOUGH_LINE] and mods[0]["value"] > 0
    assert (1 + mods[0]["value"] / 100) * (1 + mods[1]["value"] / 100) == pytest.approx(1, rel=1e-4)
    assert models.set_damage(mods, "Boneshatter") == pytest.approx(1 + mods[0]["value"] / 100)  # (GEM42's reader)


def test_clean_rows_follows_the_switch(monkeypatch):
    assert models.clean_rows("a", None, "b") == ["a", "b"]
    monkeypatch.setattr(models, "CLEAN_SET_ROWS", False)
    assert models.clean_rows("a") == []


# every set model that divides its own line out (models.unscale_own) is fed rows read without it
SET_MODEL_CALLS = ["lone_boss_set_model", "both_parts_model", "cluster_grenade_model", "rend_buff_model",
                   "gated_set_model", "frostbolt_wall_row", "oil_barrage_volley_model", "ailment_set_model",
                   "detonated_set_model", "fissure_count_model", "stun_set_model", "shock_set_model"]


@pytest.mark.parametrize("name", SET_MODEL_CALLS)
def test_each_set_model_reads_rows_without_its_own_line(name):
    src = (Path(models.__file__).parent / "assumptions.py").read_text(encoding="utf-8").splitlines()
    calls = [i for i, line in enumerate(src) if f"models.{name}(" in line]
    assert calls, name
    for i in calls[:1]:  # (the main skill's call; a side Fissure call reads another group's rows, no line of its own)
        read = next(j for j in range(i, max(0, i - 120), -1) if "setRates" in src[j])  # (90 -> 120: TRAIN173, MECHBB6 44bea411e's Forge Hammer lines sit between)
        window = " ".join(src[read:read + 3])
        assert "clean_rows(" in window, (name, src[read])
    assert len(re.findall(r"def unscale_own", (Path(models.__file__)).read_text(encoding="utf-8"))) == 1


MACE = "\n".join(["Rarity: Normal", "Morning Star"])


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
    yield PobEngine()
    if enabled:
        faulthandler.enable()


@pytest.mark.parametrize("factor", [0.25, 0.5, 2.0, 3.0])
def test_a_mix_line_lands_at_its_factor_against_the_bosss_armour(engine, factor):
    """Boneshatter's Physical hit against an Armour about 5 x its hit (mid-way on Armour's curve; a bare Morning Star's
    hit alone is so small that the default preset's 9,675 Armour reduces it at the cap, where any line is linear): the
    line alone lands off its factor (a cut harder, a raise softer: probe POE2T10829 read x0.57 of a x0.4 cut on the
    Shockwave set, x1.44 of a x2.5 raise); with the Armour as though, within 1%. A fixture's x10 more keeps PoB's
    rounding of small hits out (a bare hit read x0.203 of a x0.2 line, POE2T10834)."""
    big = [models.raw_mod("Damage", "MORE", 900, "Boneshatter")]  # (the fixture's hit size; untagged, stays in)
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", raw=MACE, fields=[])
    engine.call("addSkillGroup", text="Boneshatter 20/0 1", main=True)
    engine.call("setConfig", vars={"enemyArmour": 0})
    hit = engine.call("setAssumptions", mods=big, fields=["AverageDamage"])["stats"]["AverageDamage"]
    assert hit > 0
    engine.call("setConfig", vars={"enemyArmour": round(5 * hit)})
    base = engine.call("setAssumptions", mods=big, fields=["TotalDPS"])["stats"]["TotalDPS"]
    assert base > 0
    line = models.raw_mod("Damage", "MORE", 100 * (factor - 1), "Boneshatter")
    alone = engine.call("setAssumptions", mods=big + [line], fields=["TotalDPS"])["stats"]["TotalDPS"] / base
    fixed = engine.call("setAssumptions", mods=big + models.set_mix_mods("Damage", factor, "Boneshatter", "gem62"),
                        fields=["TotalDPS"])["stats"]["TotalDPS"] / base
    engine.call("setAssumptions", mods=[], fields=[])
    assert fixed == pytest.approx(factor, rel=0.01)
    assert (alone < factor * 0.97) if factor < 1 else (alone > factor * 1.03)  # (PoB's order alone: off its factor)
