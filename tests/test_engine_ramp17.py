"""RAMP17 (real PoB): Assumptions.self_curse_removal reads the build's Mana flask's own use rate for "Remove a Curse
when you use a Mana Flask" (flasks.uses_per_second, as es_flask_income), and 0 without a Mana flask. Needs the
game-data dump."""
from __future__ import annotations

import faulthandler

import pytest

FLASK = "Remove a Curse when you use a Mana Flask"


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


def test_the_removals_ride_the_mana_flasks_uses(engine):
    from types import SimpleNamespace

    from builder.search import flasks
    from builder.search.assumptions import Assumptions
    from tests.test_engine_models import spark_with

    build = spark_with(engine, []).build
    build.equipped.pop("Flask 2", None)
    assert Assumptions(build).self_curse_removal([FLASK]) == (0.0, f"{FLASK}: 0.000/s (no Mana flask equipped)")
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Fine Belt", "Item Level: 82", "Implicits: 0",
                         "Flasks gain 1 charges per Second"])
    mana = chr(10).join(["Rarity: Normal", "Ultimate Mana Flask", "Item Level: 82", "Implicits: 0"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    build.call("equip", slot="Flask 2", raw=mana, active=True, fields=[])
    build.equipped["Flask 2"] = SimpleNamespace(name="Ultimate Mana Flask", raw=mana)
    info = build.call("flaskData", raws=[mana])["results"][0]
    expected = flasks.uses_per_second(info, flasks.Charges.of(build), mana, "Mana")[0]
    rate, how = Assumptions(build).self_curse_removal([FLASK])
    print("removals:", rate, how)
    assert expected > 0 and rate == pytest.approx(expected) and "Ultimate Mana Flask" in how
    assert Assumptions(build).self_curse_removal(["Some other line"]) == (0.0, "")
