"""(SEARCH46; the manager 28 Nov 07:29, RESEARCH71 R71-2) Weapon set 2 as the game plays it: a set-2-only persistent
skill goes on both sets (or off), and with a side skill on set 2 alone the main skill is pinned to the set it scores best
on, set 1 on a tie, with a play note. Pure: a stand-in Search whose score reads the groups' sets."""
from types import SimpleNamespace

import builder.search.inner as inner


def _search(groups, score, types=None):
    """groups: index -> dict(name, main, set1, set2, enabled, fromItem); score(groups) -> (score, deficits)."""
    build = SimpleNamespace(stats={})

    def set_group(index, **kw):
        g = groups[index]
        if "set1" in kw:
            g["set1"] = kw["set1"]
        if "set2" in kw:
            g["set2"] = kw["set2"]
        if "enabled" in kw:
            g["enabled"] = kw["enabled"]
    build.set_group = set_group
    build.groups = lambda: [{"index": i, "main": g.get("main", False), "enabled": g.get("enabled", True),
                             "fromItem": g.get("fromItem", False), "set1": g["set1"], "set2": g["set2"],
                             "gems": [{"name": g["name"]}]} for i, g in groups.items()]
    build.objective = SimpleNamespace(deficits=lambda stats: build.stats["short"])
    search = object.__new__(inner.Search)
    search.build, search.play_notes = build, {}
    search.gem_types = lambda name: (types or {}).get(name, set())

    def rescore():
        value, short = score(groups)
        build.stats, build.score = {"short": short}, value
        return value
    search._rescore = rescore
    return search


def test_a_set_two_aura_goes_on_both_sets_when_that_pays_and_off_when_not():
    groups = {1: {"name": "Spark", "main": True, "set1": True, "set2": True},
              2: {"name": "Archmage", "set1": False, "set2": True, "enabled": True}}
    aura = {"Archmage": {"Persistent", "Buff"}}
    pays = _search(groups, lambda g: (1.0 if g[2]["enabled"] and g[2]["set1"] else 0.0, []), aura)
    assert pays.weapon_set_rules() == ["Archmage: put on both weapon sets (a persistent skill on set 2 alone is off "
                                       "while you hold set 1)"]
    assert groups[2]["set1"] and groups[2]["enabled"] and "weapon_sets" not in pays.play_notes
    groups[2].update(set1=False, enabled=True)
    short = _search(groups, lambda g: (1.0, ["Spirit"] if g[2]["enabled"] and g[2]["set1"] else []), aura)
    assert short.weapon_set_rules()[0].startswith("Archmage: switched off")
    assert not groups[2]["enabled"] and not groups[2]["set1"]


def test_with_a_set_two_side_skill_the_main_skill_is_pinned_to_set_one_on_a_tie():
    groups = {1: {"name": "Spark", "main": True, "set1": True, "set2": True},
              2: {"name": "Frost Wall", "set1": False, "set2": True}}
    search = _search(groups, lambda g: (1.0, []))
    assert search.weapon_set_rules() == ["Spark: pinned to Weapon Set I"]
    assert (groups[1]["set1"], groups[1]["set2"]) == (True, False)
    note = search.play_notes["weapon_sets"]
    assert note["label"] == "Pin Spark to Weapon Set I" and "swaps back by itself" in note["basis"]


def test_the_main_skill_goes_to_set_two_where_it_scores_better_there():
    groups = {1: {"name": "Spark", "main": True, "set1": True, "set2": True},
              2: {"name": "Frost Wall", "set1": False, "set2": True}}
    search = _search(groups, lambda g: (2.0 if not g[1]["set1"] else 1.0, []))
    search.weapon_set_rules()
    assert (groups[1]["set1"], groups[1]["set2"]) == (False, True)
    assert search.play_notes["weapon_sets"]["label"] == "Pin Spark to Weapon Set II"


def test_nothing_on_set_two_alone_changes_nothing():
    groups = {1: {"name": "Spark", "main": True, "set1": True, "set2": True},
              2: {"name": "Frost Wall", "set1": True, "set2": True}}
    search = _search(groups, lambda g: (1.0, []))
    assert search.weapon_set_rules() == [] and groups[1]["set2"] and not search.play_notes


def test_set_two_only_reads_the_bridges_flags():
    assert inner.set_two_only({"set1": False, "set2": True})
    assert not inner.set_two_only({"set1": True, "set2": True}) and not inner.set_two_only({}) and not inner.set_two_only(None)
