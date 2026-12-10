"""COV82 (9 Dec 2026): flavour closes on main's coverage report re-read by meaning; pure tests."""
from __future__ import annotations

import pytest

from builder.data import GameData
from builder.search import models


@pytest.fixture(scope="module")
def data():
    try:
        return GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")


def test_annihilation_converts_to_the_supported_curse_gems_damage_tags(data):
    """display_annihilation_tag_conversion: "100% of Physical Damage Converted to other Damage Types matching the
    Supported Curse Gem's Tags". Despair -> all Chaos; Elemental Weakness -> a third each of Fire, Cold, Lightning;
    Vulnerability (Physical) and Temporal Chains (no damage tag) -> nothing converted."""
    lines, how = models.annihilation_conversion("Despair")
    assert [(m["name"], m["value"]) for m in lines] == [("SkillPhysicalDamageConvertToChaos", 100.0)]
    assert all(m.get("skill") == models.ANNIHILATION or models.ANNIHILATION in str(m) for m in lines)
    lines, how = models.annihilation_conversion("Elemental Weakness")
    assert sorted(m["name"] for m in lines) == ["SkillPhysicalDamageConvertToCold", "SkillPhysicalDamageConvertToFire",
                                                "SkillPhysicalDamageConvertToLightning"]
    assert sum(m["value"] for m in lines) == pytest.approx(100.0, abs=0.01)
    assert models.annihilation_conversion("Vulnerability")[0] == []
    assert models.annihilation_conversion("Temporal Chains")[0] == []
