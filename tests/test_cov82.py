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


def test_bone_offering_losses_are_each_walks_own():
    """(AUDIT67's MINOR, the manager 9 Dec 21:45) the shield losses go from the shielded walk to its caller explicitly:
    a stale value left by an earlier minion is cleared, and a minion with no Life reads 0 losses."""
    from builder.search import bosses

    place = {"melee": True, "range": 10.0}
    models._SHIELD_LOSSES[0] = 99.0  # (as an earlier minion's walk could have left it)
    rate, _, losses = models._shielded_kills({}, 0.0, 0.0, place, "Skeletal Warrior", bosses.DEFAULT, 1.0, None, 1.5,
                                             1.0, None, (1.0, 0.75, 150.0, 8.0))
    assert rate == 0 and losses == 0
    _, _, losses = models._shielded_kills({}, 3000.0, 0.0, place, "Skeletal Warrior", bosses.DEFAULT, 1.0, None, 1.5,
                                          1.0, None, (1.0, 0.75, 1.0, 8.0))
    assert 0 < losses <= 1 / 8.0 + 1e-9
    assert models._SHIELD_NOW == [1.0, 0.0, 0.0]


def test_an_empty_pob_parse_is_not_a_parse(tmp_path):
    """(POBA3's finding 5) ModCache's {{},nil} (ModParser's `= { }` rules: "reflects (%d+) physical damage to melee
    attackers") is PoB reading nothing; it no longer counts the template as parsed (it counted 18 Reflects lines `pob`)."""
    from builder.ledger import coverage

    data = tmp_path / "Data"
    data.mkdir()
    (data / "ModCache.lua").write_text(
        'c["Reflects 106 Physical Damage to Melee Attackers"]={{},nil}\n'
        'c["10% increased Damage"]={{[1]={flags=0,keywordFlags=0,name="Damage",type="INC",value=10}},nil}\n'
        'c["Unknown 5 line"]={nil,"Unknown 5 line"}\n', encoding="utf-8")
    found = coverage.cached_templates.__wrapped__(tmp_path)
    assert found == {"Reflects # Physical Damage to Melee Attackers": False, "#% increased Damage": True,
                     "Unknown # line": False}
