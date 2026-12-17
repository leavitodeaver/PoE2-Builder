"""MECHR14 (the manager 01:47 row 2): stat sets whose condition the build doesn't meet are no choice (POE2T31216)."""

from types import SimpleNamespace

from builder.search import conditions, mechr1, models
from builder.search.conditions import Conditions
from builder.search.gems import Gems


def _allows(label: str, main_skills: list[str]) -> bool:
    group = {"skills": [{"name": n, "statSets": [label]} for n in main_skills]}
    me = SimpleNamespace(build=SimpleNamespace(main_group=lambda: group), active={})
    return Conditions.allows(me, label)


def test_ethereal_knives_stealth_never_calculated():  # (the spectral knives "do not Hit targets or deal damage")
    assert conditions.NO_HIT_STAT_SETS["Stealth"] == {"Ethereal Knives"}
    assert _allows("Stealth", ["Ethereal Knives"]) is False
    assert _allows("Standard", ["Ethereal Knives"]) is True


def test_ambush_set_note():
    group = {"mainActiveSkill": 1, "skills": [{"statSets": ["Normal Strikes", "Ambushing", "Hidden"]}]}
    none = mechr1.ambush_set_note("Blade of Night", 0.0)
    assert none[0]["set_never"] == ["Ambushing"]
    assert Gems.never_sets(SimpleNamespace(assumptions=SimpleNamespace(active=none)), group) == {(1, "Ambushing")}
    some = mechr1.ambush_set_note("Blade of Night", 0.25)
    assert "set_never" not in some[0] and some[0]["confidence"] == "LOW"
    assert Gems.never_sets(SimpleNamespace(assumptions=SimpleNamespace(active=some)), group) == set()
    assert mechr1.ambush_set_note("Shadow Assault", 0.0) == []


def test_perfect_squall_is_a_perfect_release():
    main = models.Skill("Perfect Squall", 1)
    main.stat_set = "Large Squall"
    assert models.perfect_releases(main)
    sets = [{"label": "Arrow", "TotalDPS": 2015.0}, {"label": "Large Squall", "TotalDPS": 4296.0}]
    note = models.perfect_timing_note(main, "Large Squall", sets)
    assert note and "Arrow" in note[0]["basis"]
    main.stat_set = "Arrow"
    assert not models.perfect_releases(main)
