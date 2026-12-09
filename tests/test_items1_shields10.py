"""R10 ITEMS1: the Shield split (1.0.0 line 1431): every shield class still reads as a Shield."""
from __future__ import annotations

import pytest

from builder.search import items10, rares


@pytest.mark.parametrize("kind", ["Tower Shield", "Crest Shields", "Targe", "Buckler", "Shield"])
def test_every_shield_class_reads_as_shield(kind):
    base = items10.shield_base_10({"name": "X", "type": kind, "subType": "Armour"})
    assert base["type"] == "Shield" and items10.is_shield(kind)
    assert base.get("shieldClass", "Shield") == kind
    assert {"armour", "shield", "buckler"} <= rares.rune_categories({"name": "X", "type": kind})


def test_other_types_untouched():
    focus = {"name": "F", "type": "Focus"}
    assert items10.shield_base_10(focus) is focus and not items10.is_shield("Focus") and not items10.is_shield(None)


def test_gamedata_bases_hold_no_other_shield_class():
    from builder.data import GameData

    try:
        bases = GameData().bases
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    assert not {b["type"] for b in bases} & (items10.SHIELD_CLASSES - {"Shield"})
