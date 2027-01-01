"""(OLD1; MISSING_LIST U820, 31 Dec) One number for the Life that stands: Life that your skills Sacrifice (Extraction, Sacrificial Offering,
Guatelitzi's Ablation: "Sacrifice N% of Life on use") protects you no more, can't outrun what is there, and leaves skill costs paid."""
import math
from types import SimpleNamespace

import pytest

from builder.search import assumptions, lived_hits, mana_curve, models, objective, poba4, recovery
from builder.search.assumptions import Assumptions


def _stepped(level, seconds, gain, pull, free, slow=1.0, steps=200_000):
    dt, under, empty = seconds / steps, 0.0, 0.0
    for _ in range(steps):
        rate = gain - pull * level
        new = min(max(level + (rate if rate > 0 else rate * slow) * dt, 0.0), free)
        under += (level + new) / 2 * dt
        empty += dt if new <= 0 else 0.0
        level = new
    return level, under, empty


@pytest.mark.parametrize("level, gain, pull, slow", [
    (1000.0, 40.0, 0.2, 1.0),  # (settles at 200)
    (1000.0, -60.0, 0.2, 1.0),  # (runs dry)
    (1000.0, 400.0, 0.2, 1.0),  # (more comes back than goes: full)
    (300.0, 400.0, 0.2, 1.0),  # (fills up to the brim)
    (100.0, 40.0, 0.2, 1.0),  # (climbs to 200)
    (1000.0, 40.0, 0.2, 0.4),  # (Temporal Rift slows the fall)
    (1000.0, -150.0, 0.0, 1.0),  # (a set size alone: a straight line)
    (200.0, 30.0, 0.0, 1.0),
])
def test_the_curve_is_the_one_you_get_step_by_step(level, gain, pull, slow):
    want = _stepped(level, 20.0, gain, pull, 1000.0, slow, 20_000)
    assert mana_curve.run_down(level, 20.0, gain, pull, 1000.0, slow) == pytest.approx(want, abs=max(2.0, 0.002 * want[1]))


def test_it_settles_where_the_recovery_meets_the_sacrifice():
    long = mana_curve.stand(2000.0, 200.0, 0.0, 0.0, 0.0, 0.25, 10_000.0)
    assert long["end"] == pytest.approx(800.0) and long["mean"] == pytest.approx(800.0, rel=1e-2) and long["empty"] == float("inf")
    assert long["sacrificed"] == pytest.approx(200.0, rel=1e-2)  # (at rest it takes what comes back, not 500)
    assert mana_curve.stand(2000.0, 200.0, 0.0, 0.0, 0.0, 0.25, 0.0)["mean"] == pytest.approx(800.0)  # (no length of the fight)
    short = mana_curve.stand(2000.0, 200.0, 0.0, 0.0, 0.0, 0.25, 4.0)
    assert 800 < short["end"] < short["mean"] < 2000
    assert mana_curve.stand(2000.0, 200.0, 0.0, 0.0, 0.0, 0.05, 60.0)["mean"] == pytest.approx(2000.0)  # (all of it comes back)


def test_costs_and_the_hits_that_the_recovery_pays_take_from_the_same_life():
    alone = mana_curve.stand(2000.0, 200.0, 0.0, 0.0, 0.0, 0.25, 10_000.0)["end"]
    assert mana_curve.stand(2000.0, 200.0, 0.0, 100.0, 0.0, 0.25, 10_000.0)["end"] == pytest.approx(alone - 400.0)
    assert mana_curve.stand(2000.0, 200.0, 100.0, 0.0, 0.0, 0.25, 10_000.0)["end"] == pytest.approx(alone - 400.0)
    hard = mana_curve.stand(2000.0, 200.0, 5000.0, 0.0, 0.0, 0.25, 10_000.0)  # (what is past the recovery is what the pool is for)
    assert hard["hits"] == 200.0 and hard["end"] == pytest.approx(0.0, abs=1e-6)


def test_what_is_gone_of_the_full_pool_is_counted_once():
    """Over the fight: what costs and Sacrifices took less what came back, at most the pool."""
    got = mana_curve.stand(2000.0, 0.0, 0.0, 0.0, 100.0, 0.0, 10.0)
    assert got["own"] == pytest.approx(1000.0) and got["end"] == pytest.approx(1000.0) and got["mean"] == pytest.approx(1500.0)
    assert mana_curve.stand(2000.0, 0.0, 0.0, 0.0, 100.0, 0.0, 60.0)["own"] == pytest.approx(2000.0)
    assert mana_curve.stand(2000.0, 300.0, 0.0, 0.0, 100.0, 0.0, 60.0)["own"] == 0.0


def test_the_fights_breaks_bring_some_of_it_back():
    whole = mana_curve.stand(2000.0, 50.0, 0.0, 0.0, 0.0, 0.25, 40.0)
    parts = mana_curve.stand(2000.0, 50.0, 0.0, 0.0, 0.0, 0.25, 40.0, parts=[(20.0, 10.0), (20.0, 0.0)], regen=50.0)
    assert parts["seconds"] == 40.0 and parts["mean"] > whole["mean"]


class _Build:
    def __init__(self, seconds=30.0, **stats):
        self.stats = {"Life": 2000.0, "LifeUnreserved": 2000.0, "LifeRegenRecovery": 100.0, "Speed": 3.0, "enemySkillTime": 0.7, **stats}
        self.objective = SimpleNamespace(dps=lambda s: 1.0)
        self.recovery_sources, self.seconds = {}, seconds

    def call(self, what, **kw):
        return {f: self.stats.get(f) for f in kw["fields"]} if what == "stats" else {"rates": [
            {"index": i, "triggered": True, "speed": 1.0} for i in kw.get("indices") or []]}


def _skill(name="Spark", pct=10.0, group=1):
    return SimpleNamespace(name=name, group=group, support_stats={models.SACRIFICE_STAT: pct} if pct else {})


def _pass(build, found, main, monkeypatch):
    """One pass: what the supports Sacrifice, the recovery sources, the Life that stands."""
    monkeypatch.setattr(lived_hits, "fight", lambda b, s: (b.seconds, "a test's boss"))
    monkeypatch.setattr(Assumptions, "cap_stats", staticmethod(lambda b: {**b.stats, **b.recovery_sources}))
    assumptions.sacrifice_life(build, found, main, build.stats)
    build.recovery_sources = {"LifeSacrificed": -build.sacrifice_life[0]}
    if build.sacrifice_share > 0:
        build.recovery_sources[models.MAIN_SACRIFICED] = build.sacrifice_share
    return Assumptions.life_stands(SimpleNamespace(build=build))


def test_the_supports_take_a_share_of_the_life_that_stands_and_the_passes_agree(monkeypatch):
    build, main = _Build(), _skill()
    row = _pass(build, [main], main, monkeypatch)
    assert build.sacrifice_life[0] == pytest.approx(600.0)  # (the first pass knows no curve yet: 10% of 2,000 x 3)
    first = build.life_stand
    assert 333 < first < 700 and row["value"].startswith("-") and "of your maximum Life" in row["basis"]
    for _ in range(3):
        _pass(build, [main], main, monkeypatch)
        assert build.life_stand == pytest.approx(first)  # (what the pass before took is no loss of someone else)
    assert build.sacrifice_life[0] == pytest.approx(0.3 * first)
    assert build.recovery_sources[models.LIFE_MISSING] == pytest.approx(2000.0 - first)


def test_another_groups_sacrifice_drains_the_same_life(monkeypatch):
    build, main, side = _Build(), _skill(), _skill("Bone Offering", 15.0, group=2)
    _pass(build, [main], main, monkeypatch)
    alone = build.life_stand
    _pass(build, [main, side], main, monkeypatch)
    assert build.sacrifice_pull == pytest.approx(0.45) and build.sacrifice_pull_main == pytest.approx(0.3) and build.life_stand < alone


def test_the_missing_life_comes_off_the_biggest_hit_and_off_the_fight(monkeypatch):
    build, main = _Build(PhysicalMaximumHitTaken=4000.0, PhysicalTotalHitPool=2000.0), _skill()
    _pass(build, [main], main, monkeypatch)
    seen = {**build.stats, **build.recovery_sources}
    assert models.with_darkness(dict(seen))["PhysicalMaximumHitTaken"] == pytest.approx(2.0 * build.life_stand)
    monkeypatch.setattr(objective, "boss_taken", lambda s: ({"Physical": 100.0}, 1.0, 1.0))
    assert lived_hits.pool(seen) == pytest.approx(2000.0 - seen[models.LIFE_SPENT]) and seen[models.LIFE_SPENT] > 0


def test_a_sacrifice_of_a_share_is_no_damage_that_outruns_you():
    drained = {"Life": 2000.0, "LifeRegenRecovery": 100.0, "LifeSacrificed": -180.0}
    assert objective.self_drain(drained)[0] > 0 and objective.self_drain({**drained, models.MAIN_SACRIFICED: 180.0})[0] == 0.0


def test_a_skill_cost_is_paid_before_the_sacrifice_takes(monkeypatch):
    """The Spark of the finding: 41 Life a second comes back, 37 goes to costs, and Extraction takes what is left."""
    stats = {"Life": 2036.0, "LifePerSecondCost": 37.0, "LifeCost": 13.0, "LifeRegenRecovery": 41.0, "LifeSacrificed": -573.0}
    assert objective.sustain(stats) == (1.0, None)
    monkeypatch.setattr(mana_curve, "STANDS", False)
    assert objective.sustain(stats) == (0.0, "Life")


def test_the_finding_itself():
    """2,036 Life, 10% at 2.81 uses a second, 41 back, 37 of costs, Temporal Rift bringing back four tenths of a loss: nearly nothing
    stands for most of the fight, whichever Life the support's share is of."""
    of_now = mana_curve.stand(2036.0, 41.0, 0.0, 37.0, 0.0, 0.281, 40.0, 0.4, uses=2.81)
    of_most = mana_curve.stand(2036.0, 41.0, 0.0, 37.0, 0.281 * 2036.0, 0.0, 40.0, 0.4, uses=2.81)
    assert of_now["mean"] < 0.2 * 2036 and of_most["mean"] < 0.2 * 2036 and of_now["end"] < 30


def test_low_life_and_full_life_read_the_same_curve(monkeypatch):
    build, main = _Build(), _skill()
    _pass(build, [main], main, monkeypatch)
    pools = {**build.stats, mana_curve.LIFE_KEY: build.life_flow}
    share, how = poba4.low_life_share([], {poba4.POOLS_KEY: pools})  # (settles at 333 of 2,000: under 700 after about 5 s of 30)
    fall = -math.log((700 - 1000 / 3) / (2000 - 1000 / 3)) / 0.3
    assert share == pytest.approx(1 - fall / 30.0) and "Sacrifice" in how
    assert poba4.low_life_share([], {poba4.POOLS_KEY: {**pools, mana_curve.LIFE_KEY: None}})[0] == 0.0
    light = {**build.life_flow, "pull": 0.06}  # (100 back against 6% of 2,000: settles at 1,667)
    assert mana_curve.stand_low_share(light, 0.35)[0] == 0.0
    steady = {**build.life_flow, "pull": 0.0, "fixed": 200.0}  # (a straight line: 1,300 Life at 100 a second)
    assert mana_curve.stand_low_share(steady, 0.35)[0] == pytest.approx(17.0 / 30.0)
    calm = {"Life": 2000.0, "LifeRegenRecovery": 100.0, "LifeSacrificed": -100.0}
    assert recovery.full_life_share(calm)[0] == 0.0
    assert recovery.full_life_share({**calm, "LifeSacrificed": -25.0})[0] == pytest.approx(0.75)
    monkeypatch.setattr(mana_curve, "STANDS", False)
    assert recovery.full_life_share(calm)[0] == 1.0


def test_blood_novas_take_a_quarter_of_what_you_have():
    build = SimpleNamespace(life_stand=400.0)
    assert mana_curve.share_taken(build, 0.05, 2000.0) == (pytest.approx(20.0), 400.0)
    assert build.sacrifice_pull == pytest.approx(0.05) and build.sacrifice_share == pytest.approx(20.0)


def test_nothing_without_a_sacrifice_on_one_life_or_with_the_switch(monkeypatch):
    build, main = _Build(), _skill(pct=0.0)
    assert _pass(build, [main], main, monkeypatch) is None and models.LIFE_MISSING not in build.recovery_sources
    frail, main = _Build(Life=1.0, LifeUnreserved=1.0), _skill()
    assert _pass(frail, [main], main, monkeypatch) is None
    monkeypatch.setattr(mana_curve, "STANDS", False)
    build = _Build()
    build.life_stand = 300.0
    assert _pass(build, [main], main, monkeypatch) is None and build.sacrifice_life[0] == pytest.approx(600.0)
    assert models.LIFE_MISSING not in build.recovery_sources
