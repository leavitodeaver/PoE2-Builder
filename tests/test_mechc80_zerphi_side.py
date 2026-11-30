"""MECHC80 (RESEARCH74's R74-4; models.GLORY_SIDE_LIFE's note): Zerphi's Infamy's Glory counts 5% of the Life the build's
SIDE skills spend on their costs too, at their own use rates; the supported skill's own group and the main group are
not side groups."""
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
    return models.glory_plan(names, stats, main, [models.Skill(name=n) for n in names], [])


def test_side_life_adds_to_the_pool_when_the_supported_skill_is_the_main():
    main = models.Skill(name=HAMMER)
    pooled = {**STATS, models.GLORY_SUPPORTED: {HAMMER: (ZERPHI,)}}
    side = {**pooled, models.GLORY_SIDE_LIFE: {HAMMER: (40.0, "Temporal Chains 40.0 Life x 1/s", 1.0)}}
    before = plan([HAMMER], pooled, main)[0][HAMMER][0]
    after, how = plan([HAMMER], side, main)
    assert after[HAMMER][0] > before
    glory_before = 70 / (1 / before - models.GLORY_INSTANCE[HAMMER])
    glory_after = 70 / (1 / after[HAMMER][0] - models.GLORY_INSTANCE[HAMMER])
    assert glory_after - glory_before == pytest.approx(0.05 * 40.0)
    assert "side skills" in how and "Temporal Chains" in how


def test_main_and_side_life_both_count_when_the_main_is_another_skill():
    pooled = {**STATS, models.GLORY_SUPPORTED: {HAMMER: (ZERPHI,)},
              models.GLORY_SIDE_LIFE: {HAMMER: (40.0, "a curse", 1.0)}}
    main = models.Skill(name="Boneshatter")
    found, how = plan([HAMMER], pooled, main)
    alone = plan([HAMMER], {**STATS}, main)[0][HAMMER][0]
    own = 20 / (1 / alone - models.GLORY_INSTANCE[HAMMER])
    assert found[HAMMER][0] == pytest.approx(1 / (models.GLORY_INSTANCE[HAMMER] + 70 / (own + 0.05 * 140.0)))
    assert "by the main skill" in how and "by the side skills" in how


def make(groups, rates, main_index=1):
    a = Assumptions.__new__(Assumptions)
    a.build = SimpleNamespace(
        main_group=lambda: {"index": main_index},
        groups=lambda: groups,
        call=lambda name, indices: {"rates": [r for r in rates if r["index"] in indices]})
    return a


def test_side_life_reads_other_groups_only():
    groups = [{"index": 1, "gems": [{"name": "Boneshatter"}]},
              {"index": 2, "gems": [{"name": HAMMER}, {"name": ZERPHI, "support": True}]},
              {"index": 3, "gems": [{"name": "Temporal Chains"}, {"name": "Blood Magic", "support": True}]},
              {"index": 4, "gems": [{"name": "Shield Wall"}]},
              {"index": 5, "enabled": False, "gems": [{"name": "Lifetap thing"}]}]
    rates = [{"index": 2, "name": HAMMER, "lifePerSecond": 50.0, "speed": 1.0, "cooldown": 5.0},
             {"index": 3, "name": "Temporal Chains", "lifePerSecond": 60.0, "speed": 2.0, "cooldown": 4.0},
             {"index": 4, "name": "Shield Wall", "lifePerSecond": 0.0, "speed": 1.0, "cooldown": 6.0}]
    found = make(groups, rates)._glory_side_life({HAMMER: (ZERPHI,)})
    life, how, uses = found[HAMMER]
    assert life == pytest.approx(30.0 * 0.25)  # 60 / 2 = 30 Life a use, one use per 4 s
    assert uses == pytest.approx(0.25)
    assert "Temporal Chains" in how and HAMMER not in how


def test_no_side_life_without_a_life_cost_group():
    groups = [{"index": 1, "gems": [{"name": HAMMER}, {"name": ZERPHI, "support": True}]}]
    assert make(groups, [])._glory_side_life({HAMMER: (ZERPHI,)}) == {}
