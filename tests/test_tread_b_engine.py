"""TREAD2 (real PoB): the 8 s consumed-charge model's correction lines parse whole with no condition left, the ledger's
stopgap lines carry PoB's Removable-charge multiplier (what the model subtracts), and PoB's stats answer the three
Removable fields the model reads. Boots one PoB engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder import ledger
from builder.search import r10_tread_b as t8

TEXTS = ["20% increased Armour if you've consumed an Endurance Charge in the past 8 seconds",
         "20% increased Critical Damage Bonus if you've consumed a Power Charge in the past 8 seconds",
         "12% increased Skill Speed if you've consumed a Frenzy Charge in the past 8 seconds"]


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    eng = PobEngine()
    eng.call("newBuild")
    yield eng
    if enabled:
        faulthandler.enable()


def test_model_lines_parse_whole_and_stopgaps_carry_the_removable_multiplier(engine):
    mods, _ = t8.charge_8s_model(TEXTS, {k: (0.5, "test") for k in ("Endurance", "Power", "Frenzy")},
                                 {"Endurance": 0, "Power": 0, "Frenzy": 0})
    mods += t8.capped_dex_attack_speed(["1% increased Attack Speed per 20 Dexterity, up to a maximum of 12%"], 100)[0]
    lines = sorted({m["line"] for m in mods})
    assert len(lines) == 4
    for r in engine.call("parseLines", lines=lines)["results"]:
        assert r["supported"] and all(p["tags"] == [] for p in r["parsed"]), r
    stopgaps = [ledger.translate(t)[1][0] for t in TEXTS]
    for r, kind in zip(engine.call("parseLines", lines=stopgaps)["results"], ("Endurance", "Power", "Frenzy")):
        assert r["supported"] and r["parsed"][0]["tags"] == [f"Multiplier:Removable{kind}Charge"], r


def test_pob_answers_the_removable_fields(engine):
    got = engine.call("stats", fields=list(t8.REMOVABLE_FIELDS.values()) + ["Dex"])
    for field in list(t8.REMOVABLE_FIELDS.values()) + ["Dex"]:  # (Dex: capped_dex_attack_speed)
        assert field in got and isinstance(got[field], (int, float)), (field, got)
