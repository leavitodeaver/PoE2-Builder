"""MECH131: Exploit Weakness and Leap Slam Consume the Full Break (conditions.FBA_CONSUME_SUPPORTS / FBA_CONSUME_SKILLS)."""
from __future__ import annotations

from builder.search import conditions
from builder.search.conditions import _armour_broken

BASE = {"_enemy_armour": 1000.0, "_final_break": (100.0, "a Break source")}  # (10 s of Breaking a Full Break)


def test_a_side_consumer_ends_the_full_break(monkeypatch):
    """A side Leap Slam pressed once a second Consumes each Full Break: the boss is Fully Broken a sliver of the fight,
    not 12 s in every 22 s."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: the 0.5 Full Break / ailment / Sunder numbers; tests/test_mech146.py the 1.0)
    plain, _ = _armour_broken([], dict(BASE))
    stats = {**BASE, "_fba_consumers": (0.0, 1.0, "Leap Slam")}
    eaten, how = _armour_broken([], stats)
    assert 0.5 < plain < 0.6
    assert eaten < 0.05 and "Leap Slam (Consume on hit, MECH131)" in how and stats["_battershout_rate"] == 0
    assert stats["_break_cycle"] is None


def test_a_main_consumer_reads_its_hits_on_the_broken_boss():
    """The main skill with Exploit Weakness at 2 hits a second: one hit in each cycle (10 s of Breaking + 0.25 s) lands
    on the Fully Broken boss, about 1 in 20.5 of its hits; the time share is half that."""
    stats = {**BASE, "_fba_consumers": (2.0, 0.0, "Boneshatter (with Exploit Weakness)")}
    up, how = _armour_broken([], stats)
    assert abs(up - 1 / (2.0 * 10.25)) < 1e-6
    assert "of its hits land on the Fully Broken boss" in how and "Exploit Weakness" in how


def test_consumers_share_one_cycle_with_battershout():
    stats = {**BASE, "_battershout_uses": 0.5, "_fba_consumers": (0.0, 1.5, "Leap Slam")}
    _armour_broken([], stats)
    rate = stats["_battershout_rate"]
    alone = {**BASE, "_battershout_uses": 0.5}
    _armour_broken([], alone)
    assert 0 < rate < alone["_battershout_rate"]  # (its explosions at its share of the Consumes)


def test_no_consumer_leaves_the_break_whole():
    stats = {**BASE, "_fba_consumers": (0.0, 0.0, "")}
    assert _armour_broken([], stats)[0] == _armour_broken([], dict(BASE))[0]


class _Build:
    def __init__(self, groups):
        self._groups = groups

    def call(self, what, **_):
        if what == "groups":
            return {"groups": self._groups}
        if what == "stats":
            return {"Speed": 3.0, "HitChance": 50.0}
        raise AssertionError(what)


def _conditions(groups, main):
    c = conditions.Conditions.__new__(conditions.Conditions)
    c.build, c.main_skill = _Build(groups), main
    c._group_uses = lambda groups, names, rows=None: {n: 0.4 for n in names}
    c._chosen_use = lambda name: 0.0
    return c


GEMS = {"Exploit Weakness": {"support": True}, "Boneshatter": {}, "Leap Slam": {}, "Armour Breaker": {}}


def test_consumer_uses_read_the_groups():
    groups = [{"index": 1, "gems": [{"name": "Boneshatter"}, {"name": "Exploit Weakness"}]},
              {"index": 2, "gems": [{"name": "Leap Slam"}]},
              {"index": 3, "gems": [{"name": "Armour Breaker"}]},
              {"index": 4, "enabled": False, "gems": [{"name": "Leap Slam"}]}]
    main, side, who = _conditions(groups, "Boneshatter").fba_consumer_uses(GEMS)
    assert main == 1.5 and side == 0.4 and "Boneshatter (with Exploit Weakness)" in who and "Leap Slam" in who
    main, side, who = _conditions(groups[2:], "Armour Breaker").fba_consumer_uses(GEMS)
    assert (main, side, who) == (0.0, 0.0, "")
    off = [{"index": 1, "gems": [{"name": "Boneshatter"}, {"name": "Exploit Weakness", "enabled": False}]}]
    assert _conditions(off, "Boneshatter").fba_consumer_uses(GEMS)[2] == ""
