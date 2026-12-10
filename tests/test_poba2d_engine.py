"""POBA2D (R10, 1.0.0 line 556): Exposure's default -30% under 1.0, -20% under 0.5, through a real engine; a source
that states its own value keeps it. Needs the game-data dump."""

from __future__ import annotations

import faulthandler

import pytest

from builder.search import models

FIELDS = ["TotalDPS"]  # (Spark deals Lightning only: its DPS moves with the boss's Lightning resistance)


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


def _read(engine, box: bool, stated: int | None = None) -> dict:
    mods = [models.raw_mod("Condition:CanApplyLightningExposure", "FLAG", 1)]
    if stated is not None:
        mods.append(models.raw_mod("LightningExposure", "BASE", stated, enemy=True))
    engine.call("setAssumptions", mods=mods, fields=[])
    return engine.call("setConfig", vars={"conditionEnemyLightningExposure": True if box else False},
                       fields=FIELDS)["stats"]


def test_the_box_lowers_lightning_resistance_by_the_rules_default(engine, monkeypatch):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Spark", "level": 20}], main=True, fields=[])
    seen = {}
    for rules in ("0.5", "1.0"):
        monkeypatch.setenv("POE2_RULES", rules)
        seen[rules] = {"none": _read(engine, False), "box": _read(engine, True),
                       "stated25": _read(engine, False, 25)}
    engine.call("setConfig", vars={"conditionEnemyLightningExposure": False}, fields=[])
    engine.call("setAssumptions", mods=[], fields=[])
    print("PROBE POBA2D Spark TotalDPS:", seen)
    old, ten = seen["0.5"], seen["1.0"]
    assert old["none"]["TotalDPS"] == pytest.approx(ten["none"]["TotalDPS"])
    gain_old = old["box"]["TotalDPS"] - old["none"]["TotalDPS"]
    gain_ten = ten["box"]["TotalDPS"] - ten["none"]["TotalDPS"]
    assert gain_old > 0
    # DPS is linear in (1 - resistance): 30 vs 20 points off it (the boss's Exposure-effect scaling alike, floored)
    assert gain_ten == pytest.approx(1.5 * gain_old, rel=0.02)
    # a source stating its value (25) keeps it under both rules
    assert ten["stated25"]["TotalDPS"] == pytest.approx(old["stated25"]["TotalDPS"])
