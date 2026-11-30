"""MECHC79 (RESEARCH73's R73-11; models.GLORY_SUPPORTED's note): a Glory support (Zerphi's Infamy) on a Glory skill
(Hammer of the Gods) makes ONE pool: the requirements add (20 + 50 = 70) and both generators fill it; the support gets no
uses of its own; its Life share counts Life spent on OTHER skills only."""
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search.assumptions import Assumptions

HAMMER = "Hammer of the Gods"
ZERPHI = "Zerphi's Infamy"
STATS = {"Speed": 2.0, "HitChance": 100.0, "LifePerSecondCost": 100.0}


@pytest.fixture(autouse=True)
def _events(monkeypatch):
    monkeypatch.setattr(models, "glory_events", lambda st, main: {"heavy stun": 0.5})
    monkeypatch.setattr(models, "stun_landed_by_others", lambda st: 1.0)


def plan(names, stats, main=None):
    skills = [models.Skill(name=n) for n in names]
    return models.glory_plan(names, stats, main, skills, [])


def own_glory(stats):
    """Hammer's own Glory a second, back from its own plan (no cooldown, its 2.5 s instance)."""
    uses = plan([HAMMER], stats)[0][HAMMER][0]
    return 20 / (1 / uses - models.GLORY_INSTANCE[HAMMER])


def test_one_pool_pays_each_use_70():
    pooled = {**STATS, models.GLORY_SUPPORTED: {HAMMER: (ZERPHI,)}}
    found, how = plan([HAMMER, ZERPHI], pooled)
    assert ZERPHI not in found and "one pool" in how
    glory = own_glory(STATS) + 0.05 * 100.0
    assert found[HAMMER][0] == pytest.approx(1 / (models.GLORY_INSTANCE[HAMMER] + 70 / glory))
    assert found[HAMMER][1] == pytest.approx(70)
    # fewer uses than the old two pools (Hammer's own 20-Glory uses + Zerphi's 50-Glory uses)
    two = plan([HAMMER], STATS)[0][HAMMER][0] + plan([ZERPHI], STATS)[0][ZERPHI][0]
    assert found[HAMMER][0] < two


def test_its_own_life_cost_feeds_nothing_when_the_supported_skill_is_the_main():
    pooled = {**STATS, models.GLORY_SUPPORTED: {HAMMER: (ZERPHI,)}}
    main = models.Skill(name=HAMMER)
    found, how = plan([HAMMER], pooled, main)
    base, _ = plan([HAMMER], STATS, main)
    alone = 20 / (1 / base[HAMMER][0] - models.GLORY_INSTANCE[HAMMER])
    assert found[HAMMER][0] == pytest.approx(1 / (models.GLORY_INSTANCE[HAMMER] + 70 / alone))
    assert "OTHER skills" in how


def test_a_switched_off_support_keeps_its_requirement():
    pooled = {**STATS, models.GLORY_SUPPORTED: {HAMMER: (ZERPHI,)}, models.GLORY_OFF: {ZERPHI}}
    found, how = plan([HAMMER], pooled)
    assert found[HAMMER][0] == pytest.approx(1 / (models.GLORY_INSTANCE[HAMMER] + 70 / own_glory(STATS)))
    assert "switched off" in how


def test_a_support_on_a_non_glory_skill_keeps_its_own_uses():
    found, _ = plan([ZERPHI], {**STATS, models.GLORY_SUPPORTED: {"Leap Slam": (ZERPHI,)}})
    assert found[ZERPHI][0] == pytest.approx(1 / (50 / 5.0))


def test_glory_supported_reads_the_groups():
    def gem(name, support=False, enabled=True):
        return {"name": name, "enabled": enabled, "support": support}

    groups = [{"index": 1, "enabled": True, "gems": [gem(HAMMER), gem(ZERPHI, True)]},
              {"index": 2, "enabled": True, "gems": [gem("Leap Slam"), gem(ZERPHI, True, enabled=False)]},
              {"index": 3, "enabled": False, "gems": [gem("Rend"), gem(ZERPHI, True)]}]
    a = Assumptions.__new__(Assumptions)
    a.build = SimpleNamespace(groups=lambda: groups)
    assert a._glory_supported() == {HAMMER: (ZERPHI,)}
    a.build = SimpleNamespace()
    assert a._glory_supported() == {}


def test_the_supported_skills_press_time_is_charged(monkeypatch):
    """POE2T0739: with the support listed after Hammer in its group, glory_uses_capped keyed the group's speed on the
    support (0 uses since the one pool) and charged no press time for Hammer; the skill is picked over its support."""
    from builder.search import conditions

    gems = {HAMMER: {"skillTypes": ["Attack"], "support": False}, "Boneshatter": {"skillTypes": ["Attack"], "support": False}}

    class Build:
        objective = SimpleNamespace(full=False, press_choices={}, glory_busy=0.0, glory_off=set())
        ctx = SimpleNamespace(gems=gems)

        def groups(self):
            return [{"index": 1, "main": False, "enabled": True, "fullDPS": False, "fromItem": False,
                     "gems": [{"name": HAMMER, "enabled": True, "support": False},
                              {"name": ZERPHI, "enabled": True, "support": True}]},
                    {"index": 2, "main": True, "enabled": True, "fullDPS": True, "fromItem": False,
                     "gems": [{"name": "Boneshatter", "enabled": True, "support": False}]}]

        def call(self, name, **kw):
            return {"rates": [{"index": 1, "speed": 2.0}]}

    monkeypatch.setattr(models, "glory_uses", lambda names, st, *more: (0.1 if HAMMER in names else 0.0, "x"))
    a = Assumptions.__new__(Assumptions)
    a.build = Build()
    monkeypatch.setattr(Assumptions, "glory_stats", lambda self, st, main: st)
    total, _ = a.glory_uses_capped([HAMMER, ZERPHI], {}, models.Skill(name="Boneshatter"))
    assert total == pytest.approx(0.1)
    assert a.build.objective.glory_busy == pytest.approx(0.05)
