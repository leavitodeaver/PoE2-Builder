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


FROST_WALL = {"index": 3, "name": "Frost Wall", "speed": 0.5, "castRate": 2.0, "iceCrystalLife": 1000.0, "active": 2}


class WallBuild(Build):
    """Group 3: Cast on Critical with Frost Wall in second place and Comet in third; group 4: Frost Wall pressed by you."""

    def __init__(self, **more):
        super().__init__(ctx=SimpleNamespace(request=None, gems={"Frost Wall": {"skillTypes": ["Spell"]}, "Comet": {"skillTypes": ["Fire", "DamageOverTime"]}}),
                         **more)
        self.fired_spots = {(3, 2): "Frost Wall", (3, 3): "Comet"}

    def groups(self):
        return [{"index": 1, "gems": [{"name": "Spark"}]},
                {"index": 3, "gems": [{"name": "Cast on Critical"}, {"name": "Frost Wall"}, {"name": "Comet"}, {"name": "Seal", "support": True}]},
                {"index": 4, "gems": [{"name": "Frost Wall"}]}]

    def call(self, method, **kw):
        if method == "setRates":
            return {"sets": [{"AverageDamage": 700.0 if (kw["index"], kw["active"]) == (3, 2) else 0.0, "TotalDot": 5.0, "Duration": 1.0}]}
        if "actives" in kw:
            return {"rates": [{2: FROST_WALL, 3: COMET}[n] for n in kw["actives"]]}
        return {"rates": [{**META, "index": 3} if i == 3 else {"index": 4, "name": "Frost Wall", "cooldown": 5.0, "cooldownRecoveryMod": 1.0}
                          for i in kw["indices"]]}


def _side(build):
    me = SimpleNamespace(build=build, escape_misses=lambda: set())
    for name in ("_side_rows", "frost_wall_uses", "supported_uses", "burning_up"):
        if hasattr(assumptions.Assumptions, name):
            setattr(me, name, getattr(assumptions.Assumptions, name).__get__(me))
    return me


def test_the_side_rows_hold_the_casts_that_the_reader_asks_for(monkeypatch):
    me = _side(WallBuild())
    every = me._side_rows(1, lambda g: g["index"] == 3, assumptions.EVERY_FIRED)
    assert [(r["name"], uses) for r, uses, _ in every] == [("Frost Wall", 0.5), ("Comet", 0.8)]  # (the trigger gem's empty row gives way)
    assert [r["name"] for r, _, _ in me._side_rows(1, lambda g: g["index"] == 3, {"Comet"})] == ["Comet"]
    assert [(r["name"], uses) for r, uses, _ in me._side_rows(1, lambda g: g["index"] == 3, {"Arc"})] == [("Cast on Critical", 0.0)]
    monkeypatch.setattr(conditions, "META_FIRED", False)
    assert [(r["name"], uses) for r, uses, _ in me._side_rows(1, lambda g: g["index"] == 3, assumptions.EVERY_FIRED)] == [("Cast on Critical", 0.0)]


def test_a_frost_wall_cast_by_a_trigger_gem_is_a_wall(monkeypatch):
    uses, speed, how, life, hit = _side(WallBuild()).frost_wall_uses(1)
    assert uses == pytest.approx(0.5 + 1 / 5.0) and speed == 2.0 and life == 1000.0 and "its trigger gem's rate" in how
    build = WallBuild()
    build.groups = lambda: WallBuild.groups(build)[:2]  # (without the pressed one: its hit is the cast one's, not the trigger gem's)
    assert _side(build).frost_wall_uses(1)[0] == 0.5 and _side(build).frost_wall_uses(1)[4] == 700.0
    monkeypatch.setattr(conditions, "META_FIRED", False)
    assert _side(build).frost_wall_uses(1)[0] == 0.0


def test_what_a_trigger_gem_casts_is_no_use_of_yours():
    """Atziri's Impatience: "when you use Supported Skills"; Catalysing Elements asks by what the ground boosts."""
    me = _side(WallBuild())
    assert sum(uses for _, uses, _ in me.supported_uses("Seal", models.Skill("Spark", group=1), {})[0]) == 0.0
    assert [uses for _, uses, _ in me.supported_uses("Seal", models.Skill("Spark", group=1), {}, {"Comet"})[0]] == [0.8]


def test_a_wall_has_a_spot_though_its_use_does_not_hit():
    group = {"index": 3, "mainActiveSkill": 1, "skills": [{"name": n} for n in ("Cast on Critical", "Frost Wall", "Comet", "Arc", "Spark")]}
    skills = [{"group": 3, "name": "Frost Wall", "triggered": True, "hitsOnUse": False}, {"group": 3, "name": "Comet", "triggered": True},
              {"group": 3, "name": "Arc", "triggered": True}, {"group": 3, "name": "Spark"}]
    rates = {("Frost Wall", None): 0.5, ("Comet", 3): 0.0, ("Spark", 3): 1.0}  # (Comet: no Energy; Arc: no model; Spark: pressed)
    assert conditions.cast_spots([group], skills, rates, 1, "Spark") == {(3, 2): "Frost Wall"}
    assert conditions.cast_spots([{**group, "enabled": False}], skills, rates, 1, "Spark") == {}
    assert conditions.cast_spots([group], skills, rates, 3, "Frost Wall") == {}
