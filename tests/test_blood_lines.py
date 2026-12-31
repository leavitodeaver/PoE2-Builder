"""(OLD1, U603) Two Bloodforged suffixes that nothing read: "Warcries inflict Blind" and "Inflict Haunted for 6 seconds on Blinding an
enemy". Pure."""
import pytest

from builder.search import conditions, mechr1

GLOVES = "Inflict Haunted for 6 seconds on Blinding an enemy"


def test_each_warcry_blinds_the_boss_for_blinds_own_seconds():
    stats = {"_events": {"Warcry": (0.1, "Infernal Cry")}, "_main_types": {"Attack"}}
    on, basis, up = conditions.debuff_uptime("conditionEnemyBlinded")(["Warcries inflict Blind"], stats)
    assert up == pytest.approx(0.4) and "Infernal Cry" in basis  # (one in 10 s, 4 s each)
    none = conditions.debuff_uptime("conditionEnemyBlinded")(["Warcries inflict Blind"], {"_main_types": {"Attack"}, "_events": {}})
    assert not none[0]  # (no Warcry in the build: no Blind)


def test_haunted_outlasts_the_blinds_that_put_it_on():
    mods, notes, up = mechr1.blind_haunted_mods([GLOVES], 0.5)
    assert up == pytest.approx(1 - 0.5 ** 1.5)  # (6 s of Haunted from each 4 s Blind)
    assert {m["keywords"][0] for m in mods} == {"Bleed", "Poison", "Ignite"} if "keywords" in mods[0] else len(mods) == 3
    assert mods[0]["value"] == pytest.approx(10 * up, abs=0.1) and "Haunted 65%" in notes[0]["basis"]
    assert mechr1.blind_haunted_mods([GLOVES], 1.0)[2] == 1.0


def test_no_blind_no_haunted_and_the_boss_is_haunted_once():
    mods, notes, up = mechr1.blind_haunted_mods([GLOVES], 0.0)
    assert mods == [] and up == 0.0 and "nothing in the build Blinds" in notes[0]["basis"]
    assert mechr1.blind_haunted_mods([GLOVES], 1.0, shades=0.25)[2] == pytest.approx(0.75)
    assert mechr1.blind_haunted_mods([GLOVES], 1.0, shades=1.0)[0] == []
    assert mechr1.blind_haunted_mods(["Warcries inflict Blind"], 1.0) == ([], [], 0.0)


def test_the_switch_puts_both_back(monkeypatch):
    monkeypatch.setattr(conditions, "BLOOD_LINES", False)
    assert mechr1.blind_haunted_mods([GLOVES], 1.0) == ([], [], 0.0)
