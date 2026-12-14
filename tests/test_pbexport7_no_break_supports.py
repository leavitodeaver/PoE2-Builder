"""PBEXPORT7 (the manager's 13 Dec 20:15 rulings): (A67-298, AUDIT93) a SIDE group holding Armour Implosion (or
Exploit Weakness / Battershout) Breaks no Armour in break_others, even when the support's cannot_break_armour doesn't
reach the bridge's supportStats (real PoB over the overlay, probe POE2T20310: Armour Implosion's never does); each group
reads its OWN skill entry (the same skill in two groups); and the main skill's gate (_main_cannot_break) is widened from
Armour Implosion to NO_BREAK_SUPPORTS plus any support's cannot_break_armour on it. Pure (stand-in builds)."""
import types

import pytest

from builder.search import conditions
from builder.search.conditions import NO_BREAK_SUPPORTS, break_others

EVERY = {"Earthquake": {"skillTypes": ["Attack", "Slam"]}, "Infernal Cry": {"skillTypes": ["Warcry"]}}
ROW = {"triggered": True, "speed": 1.0, "HitChance": 100.0, "CritChance": 0.0, "PhysicalHitAverage": 1000.0}
BREAK = {"apply_X_armour_break_on_hit": 300}


def _groups(support):
    return [{"index": 1, "gems": [{"name": "Earthquake"}]},
            {"index": 2, "gems": [{"name": "Infernal Cry"}]},
            {"index": 3, "gems": [{"name": "Infernal Cry"}, {"name": support}]}]


@pytest.mark.parametrize("support", sorted(NO_BREAK_SUPPORTS))
def test_a_side_group_holding_a_no_break_support_breaks_nothing(support):
    skills = [{"name": "Infernal Cry", "group": 2, "levelStats": BREAK, "supportStats": {}},
              {"name": "Infernal Cry", "group": 3, "levelStats": BREAK, "supportStats": {}}]  # (no stat reached)
    rows = {2: {**ROW, "index": 2, "name": "Infernal Cry"}, 3: {**ROW, "index": 3, "name": "Infernal Cry"}}
    got = break_others(skills, rows, _groups(support), {"Infernal Cry"}, 1, [], EVERY)
    assert got[0][1] == pytest.approx(300.0)  # the plain Warcry Breaks
    assert got[1][1] == 0.0 and support in got[1][2] and "cannot Break" in got[1][2]


def test_each_group_reads_its_own_entry_of_the_same_skill():
    skills = [{"name": "Infernal Cry", "group": 2, "levelStats": BREAK, "supportStats": {}},
              {"name": "Infernal Cry", "group": 3, "levelStats": BREAK, "supportStats": {conditions.CANNOT_BREAK: 1}}]
    groups = [{"index": 1, "gems": [{"name": "Earthquake"}]}, {"index": 2, "gems": [{"name": "Infernal Cry"}]},
              {"index": 3, "gems": [{"name": "Infernal Cry"}, {"name": "Some Support"}]}]
    rows = {2: {**ROW, "index": 2, "name": "Infernal Cry"}, 3: {**ROW, "index": 3, "name": "Infernal Cry"}}
    got = break_others(skills, rows, groups, {"Infernal Cry"}, 1, [], EVERY)
    assert got[0][1] == pytest.approx(300.0) and got[1][1] == 0.0 and "cannot_break_armour" in got[1][2]


def _cond(gems, skills, main="Earthquake"):
    c = conditions.Conditions.__new__(conditions.Conditions)
    groups = [{"index": 1, "enabled": True, "gems": [{"name": g} for g in gems]}]
    c.build = types.SimpleNamespace(call=lambda method, **kw: {"groups": groups}, main_group=lambda: groups[0])
    c.main_skill = main
    return c.main_cannot_break(skills)


@pytest.mark.parametrize("support", sorted(NO_BREAK_SUPPORTS))
def test_the_main_gate_covers_each_no_break_support(support):
    assert support in _cond(["Earthquake", support], [])


def test_the_main_gate_reads_a_support_s_stat_and_nothing_else():
    stat = [{"name": "Earthquake", "group": 1, "supportStats": {conditions.CANNOT_BREAK: 1}}]
    assert "cannot_break_armour" in _cond(["Earthquake", "Runeforged Blades"], stat)
    assert _cond(["Earthquake", "Brutality I"], [{"name": "Earthquake", "group": 1, "supportStats": {}}]) == ""
    # levelStats (every set merged) is not what the gate reads: setStats is
    own = [{"name": "Earthquake", "group": 1, "supportStats": {}, "levelStats": {conditions.CANNOT_BREAK: 1}}]
    assert _cond(["Earthquake"], own) == ""


def test_the_basis_names_the_support(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    stats = {"Speed": 1.0, "HitChance": 100, "CritChance": 0, "_main_types": {"Attack"}, "_enemy_armour": 1200,
             "_main_cannot_break": "Battershout: 'cannot themselves Break Armour'",
             "_break_others": [("Side Slam", 100.0, "Side Slam 100/s")]}
    _, basis = conditions._armour_broken(["Break 100 Armour on Hit"], stats)
    assert "Breaks no Armour (Battershout" in basis


def test_the_main_gate_reads_its_own_stat_on_the_set_it_uses():
    """(the manager 14 Dec 03:39) the main's OWN cannot_break_armour, on the stat set it uses (the bridge's setStats)."""
    sets = [{"index": 1, "label": "Wave", "chosen": True, "stats": {conditions.CANNOT_BREAK: 1}},
            {"index": 2, "label": "Shockwave", "chosen": False, "stats": {}}]
    own = [{"name": "Sunder", "group": 1, "supportStats": {}, "setStats": sets}]
    assert "'Wave'" in _cond(["Sunder"], own, main="Sunder")
    other = [{**own[0], "setStats": [{**sets[0], "chosen": False}, {**sets[1], "chosen": True}]}]
    assert _cond(["Sunder"], other, main="Sunder") == ""  # (the set in use doesn't carry it)
