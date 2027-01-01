"""(FIX6, U851) Skills that a trigger gem casts are seen by the readers that ask useRates for whole groups (conditions.fired_rows)."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, models

META = {"index": 3, "name": "Cast on Critical", "speed": 0.0}
COMET = {"index": 3, "name": "Comet", "speed": 0.8, "HitChance": 50.0, "ShockChance": 100.0}


class Build(SimpleNamespace):
    """Group 3: Cast on Critical with Comet in second place, cast 0.8 times a second."""

    def __init__(self, **more):
        super().__init__(fired_spots={(3, 2): "Comet"}, press_choices={}, asked=[], stats={}, **more)

    def groups(self):
        return [{"index": 1, "enabled": True}, {"index": 3, "enabled": True}]

    def main_group(self):
        return {"index": 1}

    def call(self, method, **kw):
        if method == "stats":
            return {"Life": 2000.0}
        assert method == "useRates"
        self.asked.append(kw)
        return {"rates": [COMET if "actives" in kw else {**META, "index": i} for i in kw["indices"]]}


def test_the_rows_are_the_casts_own_and_only_in_the_groups_asked_for(monkeypatch):
    build = Build()
    assert conditions.fired_rows(build, [3]) == [{**COMET, "triggered": True}] and build.asked == [{"indices": [3], "actives": [2]}]
    assert conditions.fired_rows(build, [4]) == [] and len(build.asked) == 1
    build.fired_spots = {(3, 2): "Arc"}  # (the group holds another skill by now)
    assert conditions.fired_rows(build, [3]) == [] == conditions.fired_rows(SimpleNamespace(), [3])
    monkeypatch.setattr(conditions, "META_FIRED", False)
    assert conditions.fired_rows(Build(), [3]) == []


def test_the_spots_are_published_with_the_side_rows():
    group = {"index": 3, "enabled": True, "mainActiveSkill": 1, "skills": [{"name": "Cast on Critical"}, {"name": "Comet"}]}
    skills = [{"group": 3, "name": "Comet", "triggered": True, "hitsOnUse": True}]
    build = Build(triggered_now={("Comet", 3): 0.8}, press_actives=None)
    build.fired_spots = None
    conditions.Conditions._side_actives(SimpleNamespace(build=build, main_skill="Spark"), [group], skills, 1)
    assert build.fired_spots == {(3, 2): "Comet"}
    conditions.Conditions._side_actives(SimpleNamespace(build=build, main_skill="Spark"), [group], [], 1)
    assert build.fired_spots == {}


def test_a_spell_cast_by_a_trigger_gem_sacrifices_its_life(monkeypatch):
    comet = models.Skill("Comet", group=3, triggered=True, support_stats={models.SACRIFICE_STAT: 10.0})
    main = models.Skill("Spark", group=1)
    build = Build(life_stand=None, pact_life=None)
    assert assumptions.sacrifice_life(build, [main, comet], main, {"Speed": 2.0})[0] == pytest.approx(0.8 * 0.10 * 2000)
    monkeypatch.setattr(conditions, "META_FIRED", False)
    assert assumptions.sacrifice_life(Build(life_stand=None, pact_life=None), [main, comet], main, {"Speed": 2.0})[0] == 0.0


def test_its_shocks_count(monkeypatch):
    stand = SimpleNamespace(build=Build())
    applied, how = assumptions.Assumptions.other_shocks(stand, 1)
    assert applied == pytest.approx(0.8 * 0.5) and "Comet" in how
    monkeypatch.setattr(conditions, "META_FIRED", False)
    assert assumptions.Assumptions.other_shocks(stand, 1)[0] == 0.0


def test_its_hits_count(monkeypatch):
    comet = {"name": "Comet", "group": 3, "disabled": False, "triggered": True}
    monkeypatch.setattr(models.Skill, "of", classmethod(lambda cls, s: models.Skill(s["name"], group=s["group"])))
    stand = SimpleNamespace(build=Build(), hitters=lambda found: {"Comet"})
    assert assumptions.Assumptions.other_group_hits(stand, [comet])[0] == pytest.approx(0.8 * 0.5)
