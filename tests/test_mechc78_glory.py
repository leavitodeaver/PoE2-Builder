"""MECHC78: the Glory-press switch (models.GLORY_OFF's note): a Glory skill in objective.glory_off is not pressed, so
it gives no uses, no Glory share and no press time; the main skill is never switched off."""
from types import SimpleNamespace

import pytest

from builder.search import conditions, models
from builder.search.assumptions import Assumptions

HAMMER = "Hammer of the Gods"
STATS = {"Speed": 2.0, "HitChance": 100.0, "_heavy_stuns": 0.5}


def plan(names, stats, main=None):
    return models.glory_plan(names, stats, main, [models.Skill(name=n) for n in names], [])


def test_a_switched_off_glory_skill_has_no_uses(monkeypatch):
    monkeypatch.setattr(models, "glory_events", lambda st, main: {"heavy stun": 0.5})
    on, _ = plan([HAMMER], dict(STATS))
    assert on[HAMMER][0] > 0
    off, how = plan([HAMMER], {**STATS, models.GLORY_OFF: frozenset({HAMMER})})
    assert HAMMER not in off and "switched off" in how
    assert models.glory_uses([HAMMER], {**STATS, models.GLORY_OFF: {HAMMER}}, None)[0] == 0.0


def test_the_main_skill_is_never_switched_off(monkeypatch):
    monkeypatch.setattr(models, "glory_events", lambda st, main: {"heavy stun": 0.5})
    monkeypatch.setattr(models, "stun_landed_by_others", lambda st: 1.0)
    found, how = plan([HAMMER], {**STATS, models.GLORY_OFF: {HAMMER}}, models.Skill(name=HAMMER))
    assert "switched off" not in how


def test_glory_feed_carries_the_switch():
    build = SimpleNamespace(objective=SimpleNamespace(glory_off={HAMMER}))
    assert conditions.glory_off(build) == frozenset({HAMMER})
    assert conditions.glory_feed(build, None, {}) == {models.GLORY_OFF: frozenset({HAMMER})}
    assert conditions.glory_off(SimpleNamespace()) == frozenset()
    assert conditions.glory_feed(SimpleNamespace(objective=SimpleNamespace()), None, {}) == {}


def test_a_switched_off_skill_takes_no_press_time(monkeypatch):
    """glory_uses_capped through glory_stats: the off skill's uses and press time fall to 0."""
    gems = {HAMMER: {"skillTypes": ["Attack"], "support": False},
            "Fireball": {"skillTypes": ["Spell"], "support": False}}

    class Build:
        def __init__(self, off):
            self.objective = SimpleNamespace(full=False, press_choices={}, glory_busy=0.0, glory_off=off)
            self.ctx = SimpleNamespace(gems=gems)

        def groups(self):
            return [{"index": 1, "main": False, "enabled": True, "fullDPS": False, "fromItem": False,
                     "gems": [{"name": HAMMER, "enabled": True, "support": False}]},
                    {"index": 2, "main": True, "enabled": True, "fullDPS": True, "fromItem": False,
                     "gems": [{"name": "Fireball", "enabled": True, "support": False}]}]

        def call(self, name, **kw):
            assert name == "useRates"
            return {"rates": [{"index": 1, "speed": 4.0}]}

    monkeypatch.setattr(models, "glory_uses", lambda names, st, *more: (
        0.0 if HAMMER in (st.get(models.GLORY_OFF) or ()) else (2.0 if HAMMER in names else 0.0), "x"))
    for off, uses, busy in ((set(), 2.0, 0.5), ({HAMMER}, 0.0, 0.0)):
        a = Assumptions.__new__(Assumptions)
        a.build = Build(off)
        monkeypatch.setattr(Assumptions, "glory_stats", lambda self, st, main: {**st, **conditions.glory_feed(
            self.build, main, st)})
        total, _ = a.glory_uses_capped([HAMMER, "Fireball"], {}, models.Skill(name="Fireball"))
        assert total == pytest.approx(uses)
        assert a.build.objective.glory_busy == pytest.approx(busy)


def test_the_switch_survives_a_glory_feed_that_fails(monkeypatch):
    """POE2T0707: on Boyfist's settle path conditions.glory_feed failed and _glory_feed's fallback {} dropped the switch,
    so the off arm still pressed Hammer of the Gods; the fallback keeps it."""
    def broken(build, main, stats):
        raise KeyError("index")

    monkeypatch.setattr(conditions, "glory_feed", broken)
    a = Assumptions.__new__(Assumptions)
    a.build = SimpleNamespace(objective=SimpleNamespace(glory_off={HAMMER}), side_rows=[], combo_feed=None)
    assert a._glory_feed({}, None) == {models.GLORY_OFF: frozenset({HAMMER})}
    a2 = Assumptions.__new__(Assumptions)
    a2.build = SimpleNamespace(objective=SimpleNamespace(), side_rows=[], combo_feed=None)
    assert a2._glory_feed({}, None) == {}


def test_a_glory_supports_uses_go_to_the_skill_it_supports(monkeypatch):
    """Zerphi's Infamy (a support) pays uses of the skill in its group: Boyfist's Hammer of the Gods gets its own
    Glory's uses plus the support's (MECHC79: no longer; one pool in its own glory_plan) (before, the support's went to no skill while their press time was charged); a
    non-Glory skill it supports gets the support's alone; the main group is left to usage.py."""
    zerphi = "Zerphi's Infamy"

    def gem(name, support=False):
        return {"name": name, "enabled": True, "support": support}

    groups = [{"index": 1, "main": False, "enabled": True, "gems": [gem(HAMMER), gem(zerphi, True)]},
              {"index": 2, "main": False, "enabled": True, "gems": [gem("Leap Slam"), gem(zerphi, True)]},
              {"index": 3, "main": True, "enabled": True, "gems": [gem("Boneshatter"), gem(zerphi, True)]}]
    a = Assumptions.__new__(Assumptions)
    a.build = SimpleNamespace(groups=lambda: groups)
    monkeypatch.setattr(Assumptions, "glory_stats", lambda self, st, main: st)
    monkeypatch.setattr(models, "glory_plan", lambda names, *more: ({n: (0.125, 42.5) for n in names}, "life"))
    found = a._glory_support_caps({HAMMER: (0.002, "stuns")}, [], {}, None, [])
    assert HAMMER not in found  # (MECHC79, R73-11: a Glory skill's one pool is in its own plan; tests/test_mechc79_glory_pool.py)
    assert found["Leap Slam"][0] == pytest.approx(0.125)
    assert "Boneshatter" not in found
