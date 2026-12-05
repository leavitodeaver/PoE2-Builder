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
