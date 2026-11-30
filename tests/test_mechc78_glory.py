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
