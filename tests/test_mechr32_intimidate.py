"""MECHR32: "N% increased effect of Intimidate" (Crushing Fear / Grandstanding; mechr1.intimidate_effect_mods) as the
debuff's own 10% / 10% scaled, under the boss's Intimidated condition. Pure tests."""
from __future__ import annotations

import pytest

from builder.search import mechr1


def test_both_tens_scale_under_the_intimidated_condition():
    mods, (note,) = mechr1.intimidate_effect_mods(["10% increased effect of Intimidate", "20% increased effect of Intimidate"])
    got = {m["name"]: m for m in mods}
    assert got["DamageTaken"]["value"] == pytest.approx(3.0) and got["Damage"]["value"] == pytest.approx(-3.0)
    assert all(m["enemy"] and m["enemyCondition"] == "Intimidated" and m["type"] == "INC" for m in mods)
    assert note["value"] == "13% / 13%"


def test_no_line_and_the_boosted_line_are_not_read():
    assert mechr1.intimidate_effect_mods(["30% increased effect of Intimidate inflicted by Boosted Skills"]) == ([], [])
    assert mechr1.intimidate_effect_mods([]) == ([], [])
