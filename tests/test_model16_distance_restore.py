"""R10 MODEL16 (the manager 23:12; FINALIZE4's POE2T20726: the boss distance reset once from the play choice's 2 m to
5 m): Conditions.sync, run after every reload / restore, adopts the restored config's distance when the choice was left
None (it only dropped a choice before), so the next settle doesn't write the natural 5 m over it. Pure."""
from types import SimpleNamespace

from builder.search import conditions
from builder.search.conditions import Conditions


def _conds(distance, config):
    build = SimpleNamespace(call=lambda method, **kw: {"input": dict(config)})
    return SimpleNamespace(build=build, active={}, distance=distance, main_types={"Spell", "Projectile"},
                           main_skill="Spark", nova_reach=(None, ""))


def test_a_restored_choice_is_adopted_when_the_choice_was_left_none():
    natural = conditions.natural_distance({"Spell", "Projectile"}, "Spark")
    assert natural == conditions.RANGED_DISTANCE != 2.0
    c = _conds(None, {"enemyDistance": 20})
    Conditions.sync(c)
    assert c.distance == (2.0, "restored")
    assert conditions._boss_distance([], {"_distance_choice": c.distance, "_main_types": c.main_types})[0] == 20


def test_the_natural_distance_or_none_in_the_config_leaves_no_choice():
    for config in ({"enemyDistance": conditions.RANGED_DISTANCE * 10}, {}):
        c = _conds(None, config)
        Conditions.sync(c)
        assert c.distance is None


def test_a_held_choice_still_follows_the_restored_config():
    c = _conds((2.0, "edge"), {"enemyDistance": conditions.RANGED_DISTANCE * 10})
    Conditions.sync(c)
    assert c.distance is None
    c = _conds((2.0, "edge"), {"enemyDistance": 30})
    Conditions.sync(c)
    assert c.distance == (3.0, "restored")
