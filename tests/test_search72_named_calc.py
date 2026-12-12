"""(SEARCH72; SEARCH71's glory1, POE2T16960) A NAMED main is the main group's calculated skill whenever the group holds it
and it deals damage: Starborn Onslaught, not Armour Explosion (its triggered support's skill). Gems.named_options."""
from types import SimpleNamespace

from builder.search.gems import Gems

GROUP = {"index": 1, "mainActiveSkill": 2, "skills": [
    {"name": "Starborn Onslaught", "parts": [], "statSets": ["Starborn Onslaught"], "noDamageSets": []},
    {"name": "Armour Explosion", "parts": [], "statSets": ["Armour Explosion"], "noDamageSets": []}]}
TYPES = {"Starborn Onslaught": ["Attack"], "Cast on Critical": ["Meta", "Triggers"], "Fireball": ["Spell"]}


def gems(main):
    g = SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(main_skill=main), skill_types=lambda n: TYPES.get(n, [])))
    return g


def test_the_named_main_is_the_only_choice():
    options = Gems.active_options(GROUP)
    assert Gems.named_options(gems("Starborn Onslaught"), GROUP, options) == [(1, None, 1, "Starborn Onslaught")]


def test_no_named_main_or_not_held_changes_nothing(monkeypatch):
    options = Gems.active_options(GROUP)
    assert Gems.named_options(gems(None), GROUP, options) == []
    assert Gems.named_options(gems("Spark"), GROUP, options) == []
    monkeypatch.setenv("POE2_SEARCH_NAMED_CALC", "0")
    assert Gems.named_options(gems("Starborn Onslaught"), GROUP, options) == []


def test_a_named_meta_leaves_the_choice_free():
    group = {"index": 1, "skills": [{"name": "Cast on Critical", "parts": [], "statSets": ["Cast on Critical"],
                                     "noDamageSets": []},
                                    {"name": "Fireball", "parts": [], "statSets": ["Fireball"], "noDamageSets": []}]}
    assert Gems.named_options(gems("Cast on Critical"), group, Gems.active_options(group)) == []


def test_a_no_damage_set_of_the_named_skill_is_never_forced():
    group = {"index": 1, "skills": [{"name": "Load Hailstorm Rounds", "parts": [], "statSets": ["Load"],
                                     "noDamageSets": [1]}]}
    assert Gems.named_options(gems("Hailstorm Rounds"), group, [(1, None, 1, "Load")]) == []


def test_choose_active_skill_reads_it_first():
    import inspect

    src = inspect.getsource(Gems._choose_active_skill)
    assert src.index("named_options") < src.index("build.objective.full")
