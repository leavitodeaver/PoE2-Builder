"""U425 (AUD1, an OVERCOUNT of survival): the Mana that has paid for your casts no longer stands in full in the pool that a hit has to go
through. Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import lived_hits, mana_curve, models, objective
from builder.search.assumptions import Assumptions

FLOW = {"top": 1000.0, "free": 1000.0, "low": 0.35, "off": 60.0, "on": 60.0, "asks": 100.0, "taken": 0.0, "back": 40.0, "cost": 50.0,
        "low_cost": 50.0, "uses": 2.0, "hit_size": 0.0, "hits": 0.0, "spend": 100.0, "income": 40.0, "own": 0.0, "pace_income": 40.0,
        "pace_own": 0.0, "ratio": 1 / 60, "main": 1.0, "regen": 30.0, "phases": [], "breaks": 0.0}


def test_the_average_is_the_curve_without_your_casts_less_the_curve_with_them():
    pace = 40 / (100 - 1000 / 60)  # (cost_pace: 1,000 Mana spread over the fight)
    whole, dry = 60 / pace, 1000 / 60
    mean, last, how = mana_curve.spent(FLOW)
    assert mean == pytest.approx(1000 - (1000 * dry / 2 + (whole - dry) * 25) / whole)
    assert last == pytest.approx(1000) and "125.0 s" in how


def test_a_fight_shorter_than_the_pool_spends_part_of_it():
    mean, last, _ = mana_curve.spent({**FLOW, "ratio": 1 / 10})  # (10 s at 60 a second, every cast paid)
    assert mean == pytest.approx(300) and last == pytest.approx(600)


def test_what_the_hits_took_is_not_the_casts():
    hit = {**FLOW, "taken": 20.0, "off": 80.0, "on": 80.0, "ratio": 1 / 10}  # (40 back pays the hits: without casts it stays full)
    mean, last, _ = mana_curve.spent(hit)
    assert mean == pytest.approx(400) and last == pytest.approx(800 - 200)
    drained = {**FLOW, "taken": 60.0, "off": 120.0, "on": 120.0, "ratio": 1 / 5}  # (the hits alone take 20 a second more than comes back)
    mean, last, _ = mana_curve.spent(drained)
    assert mean == pytest.approx((120 - 20) * 5 / 2) and last == pytest.approx(600 - 300)


def test_mana_that_refills_in_time_misses_one_casts_dip():
    mean, last, how = mana_curve.spent({**FLOW, "back": 200.0, "off": -100.0, "on": -100.0})
    assert mean == pytest.approx(50 ** 2 * 2 / (2 * 200)) and last == 0.0 and "refills" in how


def test_no_length_of_the_fight_and_the_settled_middle():
    assert mana_curve.spent({**FLOW, "ratio": 0.0})[:2] == pytest.approx((975, 975))
    assert mana_curve.spent({**FLOW, "ratio": 0.0, "on": -10.0})[0] == pytest.approx(650)  # (it stays about the line)
    mean, last, _ = mana_curve.spent({**FLOW, "on": -10.0, "ratio": 1 / 60})
    assert last == pytest.approx(650) and mean == pytest.approx(650 - 650 * (650 / 60) / 2 / 60)


def test_phases_refill_the_pool_between_them():
    mean, last, _ = mana_curve.spent({**FLOW, "phases": [(0.5, 100.0), (0.5, None)]})
    assert last == pytest.approx(1000) and 700 < mean < 1000
    assert mean < mana_curve.spent(FLOW)[0]


def test_the_area_under_a_curve_with_a_bend_and_a_climb():
    assert mana_curve.area(1000, 60, 1000, 350, 65, 10) == pytest.approx(675 * 10 + 175 * 35)
    assert mana_curve.area(0, 50, 1000, 350, 65, -10) == pytest.approx(175 * 35 + 350 * 15)


@pytest.mark.parametrize("share, lost", [(100, 500.0), (50, 500.0), (25, 0.0), (0, 0.0)])
def test_only_the_mana_that_stood_in_the_pool_comes_off(share, lost):
    stats = {"Life": 1000.0, "Mana": 1200.0, "ManaUnreserved": 1000.0, "sharedMindOverMatter": share, models.MANA_MISSING: 500.0}
    assert models.mana_missing(stats, "Fire", models.MANA_MISSING) == pytest.approx(lost)


def test_a_share_of_one_damage_type_alone_and_the_carried_shares():
    stats = {"Life": 1000.0, "Mana": 1000.0, "sharedMindOverMatter": 0, "FireMindOverMatter": 50, models.MANA_MISSING: 500.0}
    assert models.mana_missing(stats, "Fire", models.MANA_MISSING) == pytest.approx(500.0)
    assert models.mana_missing(stats, "Cold", models.MANA_MISSING) == 0.0
    carried = {"Life": 1000.0, "Mana": 1000.0, models.MANA_MISSING: 500.0, f"{models.MANA_MISSING}:Fire": 50.0}
    assert models.mana_missing(carried, "Fire", models.MANA_MISSING) == pytest.approx(500.0)
    assert models.mana_missing(carried, "Cold", models.MANA_MISSING) == 0.0


def test_it_comes_off_the_biggest_hit_and_off_what_you_can_lose(monkeypatch):
    stats = {"FireMaximumHitTaken": 4000.0, "FireTotalHitPool": 2000.0, "Life": 1000.0, "Mana": 1000.0, "ManaUnreserved": 1000.0,
             "sharedMindOverMatter": 100, models.MANA_MISSING: 500.0, models.MANA_SPENT: 800.0}
    seen = models.with_darkness(dict(stats))
    assert seen["FireMaximumHitTaken"] == pytest.approx(3000.0) and seen["PoBFireMaximumHitTaken"] == 4000.0
    assert models.with_darkness(dict(seen))["FireMaximumHitTaken"] == pytest.approx(3000.0)  # (never twice)
    monkeypatch.setattr(objective, "boss_taken", lambda s: ({"Fire": 100.0}, 1.0, 1.0))
    assert lived_hits.pool(stats) == pytest.approx(1200.0)
    assert lived_hits.pool({**stats, models.MANA_SPENT: 0.0}) == pytest.approx(2000.0)


def _rows(shares, curve=FLOW):
    build = SimpleNamespace(mana_curve=curve, recovery_sources={}, call=lambda what, fields: {f: shares.get(f) for f in fields})
    return Assumptions.mana_spent_rows(SimpleNamespace(build=build)), build.recovery_sources


def test_the_row_and_what_the_build_carries():
    rows, sources = _rows({"sharedMindOverMatter": 100})
    assert len(rows) == 1 and rows[0]["value"].startswith("-9") and "stop casting" in rows[0]["play"]
    assert sources[models.MANA_SPENT] == pytest.approx(1000) and sources[f"{models.MANA_MISSING}:Chaos"] == 100
    rows, sources = _rows({"FireMindOverMatter": 40})
    assert "(Fire)" in rows[0]["basis"] and f"{models.MANA_MISSING}:Cold" not in sources


def test_a_pool_kept_full_misses_half_a_cast_and_is_never_low():
    held = mana_curve.kept(FLOW, 0.4)
    assert held["off"] == held["on"] == 0.0
    mean, last, _ = mana_curve.spent(held)
    assert mean == pytest.approx(25) and last == 0.0
    assert mana_curve.low_share(held, 0.35)[0] == 0.0 < mana_curve.low_share(FLOW, 0.35)[0]


def test_low_life_reads_the_curve_of_the_life_that_skills_cost(monkeypatch):
    """(U425) Skill costs beyond what comes back held Low Life all fight; the curve says when it gets there."""
    from builder.search import poba4
    pools = {"Life": FLOW["top"], "LifeUnreserved": FLOW["free"], "LifePerSecondCost": FLOW["asks"], "LifeRegenRecovery": 0.0, "Speed": 1.0}
    monkeypatch.setattr("builder.search.recovery.refill_rate", lambda read, pool: (0.0, "nothing comes back"))
    before, how = poba4.pool_low_share({poba4.POOLS_KEY: pools}, "Life", 0.35)
    assert before == 1.0 and "all fight" in how
    share, how = poba4.pool_low_share({poba4.POOLS_KEY: {**pools, mana_curve.LIFE_COST_KEY: FLOW}}, "Life", 0.35)
    assert share == mana_curve.low_share(FLOW, 0.35)[0] < 1.0 and " Life the casts take" in how and "Mana" not in how
    monkeypatch.setattr(mana_curve, "SPENT", False)
    assert poba4.pool_low_share({poba4.POOLS_KEY: {**pools, mana_curve.LIFE_COST_KEY: FLOW}}, "Life", 0.35)[0] == 1.0


def _search(scores, offered=True, mana=True):
    from builder.search.inner import Search

    ob = SimpleNamespace(dps=lambda stats: stats["dps"])
    build = SimpleNamespace(objective=ob, pool_keep_offered=offered, score=0.0, stats={},
                            recovery_sources={models.MANA_MISSING: 1.0} if mana else {})
    s = SimpleNamespace(build=build, play_notes={})

    def settle(label=""):
        at = bool(getattr(ob, mana_curve.KEEP, False))
        build.score, build.stats = scores[at], {"dps": scores[at] * 10}
        return build.score, build.stats["dps"]
    s.settle = s._guarded_rest = settle
    settle()
    return s, Search


def test_the_search_keeps_the_pool_full_where_that_scores_better():
    s, search = _search({False: 100.0, True: 120.0})
    assert search.choose_pool_keep(s) is True and s.build.objective.pool_keep is True
    note = s.play_notes[mana_curve.KEEP]
    assert note["label"].startswith("Cast only") and "1,000 DPS" in note["basis"] and "1,200 DPS" in note["basis"]
    s, search = _search({False: 130.0, True: 120.0})
    assert search.choose_pool_keep(s) is False and s.build.objective.pool_keep is False and s.build.score == 130.0
    for offered, mana in ((False, True), (True, False)):  # (the casts are paid, or Mana takes no part of a hit)
        s, search = _search({False: 100.0, True: 120.0}, offered, mana)
        assert search.choose_pool_keep(s) is False and not s.play_notes
        s.build.objective.pool_keep = True
        assert search.choose_pool_keep(s) is True and s.build.objective.pool_keep is False


def test_the_cap_reads_the_choice(monkeypatch):
    from tests.test_fix3_mana_curve import _stats

    from builder.search import bosses, flasks, recovery
    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", False)
    monkeypatch.setattr(bosses, "gates", lambda name: ())
    monkeypatch.setattr(flasks, "fight_length", lambda *a, **k: (60.0, "a test's fight"))
    stats = _stats(ManaRegenRecovery=40.0)

    def cap(**held):
        build = SimpleNamespace(stats=stats, objective=SimpleNamespace(**held), call=lambda what, **kw: (
            {"lines": []} if what == "sourceLines" else {f: stats.get(f) for f in kw["fields"]}))
        mods, notes = Assumptions.mana_cap(SimpleNamespace(build=build), models.Skill("Comet", group=1, spell=True, triggered=True), {})
        return 1 + mods[0]["value"] / 100, build, notes[0]["basis"]
    free, build, _ = cap()
    assert free == pytest.approx(0.48, abs=2e-3) and build.pool_keep_offered and build.mana_curve["off"] > 0
    full, build, how = cap(pool_keep=True)
    assert full == pytest.approx(0.4, abs=2e-3) and build.pool_keep_offered and build.mana_curve["off"] <= 0 and "comes back" in how
    monkeypatch.setattr(mana_curve, "SPENT", False)
    assert cap(pool_keep=True)[0] == pytest.approx(free) and not cap()[1].pool_keep_offered


def test_the_life_that_skills_cost_goes_the_same_way(monkeypatch):
    from tests.test_fix3_mana_curve import _stats

    from builder.search import bosses, flasks, recovery
    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", False)
    monkeypatch.setattr(bosses, "gates", lambda name: ())
    monkeypatch.setattr(flasks, "fight_length", lambda *a, **k: (60.0, "a test's fight"))
    stats = _stats(ManaPerSecondCost=0.0, ManaCost=0.0, LifePerSecondCost=100.0, LifeCost=50.0, LifeRegenRecovery=40.0, LifeUnreserved=1000.0, PhysicalTakenHit=0.0)

    def cap(**held):
        build = SimpleNamespace(stats=stats, objective=SimpleNamespace(**held), recovery_sources={}, call=lambda what, **kw: (
            {"lines": []} if what == "sourceLines" else {f: stats.get(f) for f in kw["fields"]}))
        mods, _ = Assumptions.mana_cap(SimpleNamespace(build=build), models.Skill("Comet", group=1, spell=True, triggered=True), {})
        rows = Assumptions.mana_spent_rows(SimpleNamespace(build=build))
        return (1 + mods[0]["value"] / 100 if mods else 1.0), build, rows
    free, build, rows = cap()
    assert free == pytest.approx(0.48, abs=2e-3) and build.pool_keep_offered and build.mana_curve["off"] <= 0
    assert rows[0]["label"].startswith("Life your casts") and build.recovery_sources[models.LIFE_MISSING] == pytest.approx(911.7, abs=2)
    assert build.recovery_sources[models.LIFE_SPENT] == pytest.approx(1000, abs=2)
    stats["PhysicalTakenHit"] = 400.0  # (the boss takes his part of the same Life: that isn't the casts')
    hit, build, _ = cap()
    assert hit < free and build.life_curve["taken"] > 100 and build.recovery_sources[models.LIFE_SPENT] < 500
    stats["PhysicalTakenHit"] = 0.0
    full, build, rows = cap(pool_keep=True)
    assert full == pytest.approx(0.4, abs=2e-3) and build.pool_keep_offered
    assert build.recovery_sources[models.LIFE_MISSING] == pytest.approx(25) and "play" not in rows[0]
    monkeypatch.setattr(mana_curve, "SPENT", False)
    free, build, rows = cap(pool_keep=True)
    assert free == pytest.approx(0.48, abs=2e-3) and rows == [] and build.life_curve is None


def test_spent_life_comes_off_the_biggest_hit_and_the_fight(monkeypatch):
    stats = {"FireMaximumHitTaken": 4000.0, "FireTotalHitPool": 2000.0, "Life": 1500.0, "EnergyShield": 500.0, models.LIFE_MISSING: 500.0,
             models.LIFE_SPENT: 1500.0}
    assert models.with_darkness(dict(stats))["FireMaximumHitTaken"] == pytest.approx(3000.0)
    monkeypatch.setattr(objective, "boss_taken", lambda s: ({"Fire": 100.0}, 1.0, 1.0))
    assert lived_hits.pool(stats) == pytest.approx(500.0)  # (the Energy Shield)
    assert models.pool_missing({**stats, models.MAIN_LIFE_MISSING: 800.0}) == pytest.approx(800.0)  # (the larger, never both)


def test_nothing_without_such_a_share_a_curve_or_with_the_switch(monkeypatch):
    assert _rows({}) == ([], {}) and _rows({"sharedMindOverMatter": 100}, None) == ([], {})
    monkeypatch.setattr(mana_curve, "SPENT", False)
    assert _rows({"sharedMindOverMatter": 100}) == ([], {}) and mana_curve.spent(FLOW)[0] == 0.0
