"""MECH135 (real PoB): the ledger lines its gem-stat entries write parse in PoB as meant."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_more_stun_buildup_parses_to_the_heavy_stun_buildup_more(engine):
    parsed = engine.call("parseLines", lines=["1% more Stun Buildup"])["results"][0]
    assert [(p["name"], p["type"], p["value"]) for p in parsed["parsed"]] == [("EnemyHeavyStunBuildup", "MORE", 1)]


def test_bleeding_concoction_carries_its_own_aggravate_stat(engine):
    from builder.search import models
    engine.call("newBuild")
    engine.call("setGroup", gems=[{"name": "Bleeding Concoction", "level": 20, "quality": 0}], label="mech135",
                fullDPS=True, fields=["FullDPS"])
    raw = engine.call("activeSkills", levelStats=["Bleeding Concoction"])
    assert models.own_aggravate_line(raw, "Bleeding Concoction") == (
        "100% chance to Aggravate Bleeding on targets you Hit with Attacks")
