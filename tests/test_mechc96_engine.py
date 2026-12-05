"""MECHC96: Waistgate's either-slot override and flaskData's pool through a real engine."""
from __future__ import annotations

import faulthandler

import pytest

WAISTGATE = ("Rarity: UNIQUE\nWaistgate\nHeavy Belt\nImplicits: 0\n+60 to maximum Life\n"
             "Life and Mana Flasks can be equipped in either slot")
PLAIN_BELT = "Rarity: NORMAL\nHeavy Belt"
MANA = "Rarity: NORMAL\nUltimate Mana Flask"
LIFE = "Rarity: NORMAL\nUltimate Life Flask"


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_flask_data_gives_the_base_pool(engine):
    out = engine.call("flaskData", raws=[LIFE, MANA])["results"]
    assert [o.get("pool") for o in out] == ["Life", "Mana"]


def test_waistgate_lets_a_flask_into_either_slot(engine):
    engine.call("equip", slot="Belt", raw=PLAIN_BELT, fields=["Life"])
    valid = lambda raw, slot: engine.call("validForSlot", raw=raw, slot=slot)["valid"]  # noqa: E731
    assert valid(LIFE, "Flask 1") and valid(MANA, "Flask 2")
    assert not valid(MANA, "Flask 1") and not valid(LIFE, "Flask 2")  # PoB's own rule without the line
    engine.call("equip", slot="Belt", raw=WAISTGATE, fields=["Life"])
    assert valid(MANA, "Flask 1") and valid(LIFE, "Flask 2") and valid(LIFE, "Flask 1")
    engine.call("equip", slot="Belt", fields=["Life"])
    assert not valid(MANA, "Flask 1")
