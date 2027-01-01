"""FIX5/FIX6, U705: Pragmatism stands on the Maji Platemail under 1.0 (its notes line 294), which has twice Explorer Armour's Armour and
Evasion and asks for level 65. Over Path of Building's 0.5 data, which lacks that base, it stays where it was."""
import pytest

from builder.search import items10

RAW = {"name": "Pragmatism", "type": "Body Armour", "base": "Explorer Armour", "raw": "Pragmatism\nExplorer Armour\nImplicits: 0\n+10 to Strength"}


@pytest.fixture(autouse=True)
def rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


def test_the_base_of_1_0_and_its_level():
    from builder.data import GameData

    data = GameData()
    unique = {u["name"]: u for u in data.uniques}["Pragmatism"]
    if items10._pob_05():
        pytest.skip("Path of Building's 0.5 data here")
    lines = unique["raw"].split("\n")
    assert unique["base"] == "Maji Platemail" and "Maji Platemail" in lines[:3] and "{base:1}Maji Platemail" in lines
    assert "LevelReq: 65" in lines and not {"Explorer Armour", "{base:1}Explorer Armour"} & set(lines)


def test_the_base_has_twice_the_armour():
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    if items10._pob_05():
        pytest.skip("Path of Building's 0.5 data here")
    bases = Context(make_payload(BuildRequest(level=90, class_name="Warrior", main_skill="Boneshatter"))).bases_by_name
    new, old = bases["Maji Platemail"]["armour"], bases["Explorer Armour"]["armour"]
    assert all(new[k] > 2 * old[k] for k in old if "Armour" in k or "Evasion" in k), (new, old)


def test_over_the_old_data_it_stays(monkeypatch):
    monkeypatch.setattr(items10, "_pob_05", lambda: False)
    assert items10.unique_10(dict(RAW))["base"] == "Maji Platemail"
    monkeypatch.setattr(items10, "_pob_05", lambda: True)
    assert items10.unique_10(dict(RAW))["base"] == "Explorer Armour"


def test_the_switch(monkeypatch):
    monkeypatch.setattr(items10, "_pob_05", lambda: False)
    monkeypatch.delitem(items10.BASE_MOVES_10, "Pragmatism")
    assert items10.unique_10(dict(RAW))["base"] == "Explorer Armour"
