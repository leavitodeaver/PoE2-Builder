"""FIX3, U413 (an OVERCOUNT of about x3 on AUD1's build 0019): Dark Pact on your own Life takes a share of the Life you HAVE, so its casts
drain you to what your recovery holds. The Life you stand at makes the added damage, its cost counts against the recovery, and the
missing Life comes off the biggest hit you survive. Pure: stand-in builds, no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import assumptions, models, objective
from builder.search import r10_gemr1 as g

pytestmark = pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")


class _Build:
    """A build whose stats are given; its added stats are what the last pass published."""

    def __init__(self, **stats):
        self.stats = {"Life": 5000.0, "Speed": 2.0, **stats}

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": [{"name": "Dark Pact", "levelStats": {g.PACTS["Dark Pact"][1]: 13.0}}]}
        if name == "stats":
            return dict(self.stats)
        raise AssertionError(name)


def _main(extraction=0.0):
    return SimpleNamespace(name="Dark Pact", group=1, support_stats={models.SACRIFICE_STAT: extraction} if extraction else {})


def _pact(build, main=None, minions=()):
    group = {"index": 1, "gems": [{"name": "Dark Pact", "level": 20}]}
    mods, notes = g.pact_for(SimpleNamespace(build=build), main or _main(), group, dict(build.stats), minions=list(minions))
    return {(m["name"], m["type"]): m["value"] for m in mods if m.get("kind") != "Derived"}, notes[0]


def test_the_life_you_cast_at_is_what_your_recovery_holds():
    build = _Build(LifeRegenRecovery=260.0)  # 260 a second against 2 casts of 13%: 1,000 Life
    by, note = _pact(build)
    assert by[("ChaosMin", "BASE")] == pytest.approx(130.0) and by[("Damage", "MORE")] == pytest.approx(100.0)
    assert build.pact_life == pytest.approx((1000.0, 0.13, 2.0, 5000.0))
    assert "you stand at 1,000 of your 5,000 Life" in note["basis"] and "the old reading, 650" in note["basis"]


def test_every_kind_of_recovery_counts_and_costs_come_off():
    leech = _pact(_Build(LifeRegenRecovery=100.0, LifeLeechGainRate=160.0))[0]
    fields = objective.SUSTAIN_POOLS["Life"][1]
    assert "LifeRegenRecovery" in fields
    if "LifeLeechGainRate" in fields:
        assert leech[("ChaosMin", "BASE")] == pytest.approx(130.0)
    paid = _pact(_Build(LifeRegenRecovery=260.0, LifePerSecondCost=130.0))[0]
    assert paid[("ChaosMin", "BASE")] == pytest.approx(65.0)


def test_no_recovery_adds_no_life_and_plenty_adds_all_of_it():
    assert _pact(_Build())[0].get(("ChaosMin", "BASE"), 0.0) == pytest.approx(0.0)
    full, note = _pact(_Build(LifeRegenRecovery=1e5))
    assert full[("ChaosMin", "BASE")] == pytest.approx(650.0) and "maximum Life" in note["basis"]


def test_extraction_on_the_same_casts_drains_the_same_life():
    build = _Build(LifeRegenRecovery=260.0)
    by, note = _pact(build, _main(extraction=13.0))  # (twice the share: half the Life)
    assert by[("ChaosMin", "BASE")] == pytest.approx(65.0) and "their supports another 13%" in note["basis"]


def test_casts_on_a_minion_leave_your_life_alone():
    zombies = [("Raise Zombie", 8000.0, 50.0, 7.5, 0.0, 0.0)]
    build = _Build(LifeRegenRecovery=0.0)
    by, _ = _pact(build, minions=zombies)
    assert by[("ChaosMin", "BASE")] == pytest.approx(1040.0) and build.pact_life[1] == pytest.approx(0.0)


def test_the_switch_gives_the_old_reading(monkeypatch):
    monkeypatch.setattr(g, "PACT_LIFE", False)
    build = _Build(LifeRegenRecovery=260.0)
    by, note = _pact(build)
    assert by[("ChaosMin", "BASE")] == pytest.approx(650.0) and build.pact_life is None and "Row (current Life" in note["basis"]


def test_its_own_cost_of_the_last_pass_is_not_taken_twice():
    """The pass before published its cost as LifeSacrificed: put back, or the Life would go up and down between passes."""
    build = _Build(LifeRegenRecovery=260.0)
    first = _pact(build)[0]
    assumptions.sacrifice_life(build, [], _main(), build.stats)
    assert build.sacrifice_life[0] == pytest.approx(260.0) and build.sacrifice_main == pytest.approx(260.0)
    build.stats.update({"LifeSacrificed": -260.0, models.MAIN_SACRIFICED: 260.0})
    assert _pact(build)[0] == pytest.approx(first)


def test_extraction_is_charged_at_the_life_you_stand_at():
    build, main = _Build(LifeRegenRecovery=260.0), _main(extraction=13.0)
    _pact(build, main)
    life, notes = assumptions.sacrifice_life(build, [main], main, build.stats)
    assert life == pytest.approx(260.0) and build.sacrifice_main == pytest.approx(260.0)  # (before: 13% of 5,000 x 2 = 1,300)
    assert "500 Life" in notes[0]["basis"]


def test_no_pact_leaves_sacrificed_life_as_it_was():
    main = SimpleNamespace(name="Fireball", group=1, support_stats={models.SACRIFICE_STAT: 10.0})
    build = _Build()
    build.pact_life = (100.0, 0.13, 2.0, 5000.0)  # (left over from another main skill)
    assert assumptions.sacrifice_life(build, [main], main, build.stats)[0] == pytest.approx(1000.0) and build.sacrifice_main == 0.0


def test_the_missing_life_comes_off_the_biggest_hit_and_is_no_self_damage():
    stats = {"FireMaximumHitTaken": 10000.0, "FireTotalHitPool": 5000.0, "Life": 5000.0, models.MAIN_LIFE_MISSING: 4000.0}
    assert models.with_darkness(dict(stats))["FireMaximumHitTaken"] == pytest.approx(2000.0)
    drained = {"Life": 5000.0, "LifeRegenRecovery": 200.0, "LifeSacrificed": -260.0}
    assert objective.self_drain(drained)[0] == pytest.approx(60.0 / 260.0)
    assert objective.self_drain({**drained, models.MAIN_SACRIFICED: 260.0})[0] == 0.0
