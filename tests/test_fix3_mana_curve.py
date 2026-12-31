"""U286 with U264: the casts that your Mana pays and the time on Low Mana come from one curve of your Mana over the fight
(builder/search/mana_curve.py). Before, a build that could pay for a fifth of its casts was "never on Low Mana". Pure."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import mana_curve, models, objective, poba4, recovery
from builder.search.assumptions import Assumptions

LOW_LINE = "25% increased Mana Cost Efficiency while on Low Mana"


@pytest.fixture(autouse=True)
def _defence_cadence(monkeypatch):
    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", False)  # (the boss's hits as test_model13_mom_cap reads them)


def _stats(mom=0, **extra):
    return {"ManaPerSecondCost": 100.0, "ManaCost": 50.0, "ManaRegenRecovery": 130.0, "sharedMindOverMatter": mom, "enemySkillTime": 1.0,
            "PhysicalTakenHit": 400.0, "Life": 1000.0, "Mana": 1000.0, "ManaUnreserved": 1000.0, "Speed": 2.0, **extra}


def _cap(stats, flips=None, lines=(LOW_LINE,), fight=0.0, monkeypatch=None):
    """(the pace mana_cap gives, the curve it leaves, its notes) on a stand-in build; `fight`: the fight's seconds at the full pace."""
    def call(what, **kw):
        if what == "sourceLines":
            return {"lines": [{"text": t} for t in lines]}
        if what == "regenFlips" and flips is not None:
            return flips
        if what == "stats":
            return {f: stats.get(f) for f in kw.get("fields") or ()}
        raise KeyError(what)
    build = SimpleNamespace(stats=stats, call=call)
    if fight:
        from builder.search import bosses, flasks
        monkeypatch.setattr(bosses, "gates", lambda name: ())  # (one stretch: the closed forms below; the phases have their own test)
        monkeypatch.setattr(flasks, "fight_length", lambda *a, **k: (fight, "a test's fight"))
    main = models.Skill("Comet", group=1, spell=True, triggered=True)
    mods, notes = Assumptions.mana_cap(SimpleNamespace(build=build), main, {})
    return (1 + mods[0]["value"] / 100 if mods else 1.0), build.mana_curve, notes


def _low(stats, curve, lines=(LOW_LINE,)):
    return poba4.low_mana_share(list(lines), {**stats, poba4.POOLS_KEY: {**stats, mana_curve.KEY: curve}})


def test_time_to_a_level_with_two_speeds():
    assert mana_curve.time_to(1000, 350, 350, 65, 10) == pytest.approx(10)
    assert mana_curve.time_to(1000, 0, 350, 65, 10) == pytest.approx(45)
    assert mana_curve.time_to(1000, 0, 350, 65, -10) == float("inf") == mana_curve.time_to(1000, 350, 350, 0, 10)
    assert mana_curve.time_to(300, 350, 350, 65, 10) == 0.0
    assert mana_curve.level_after(1000, 5, 1000, 350, 65, 10) == pytest.approx(675)
    assert mana_curve.level_after(1000, 15, 1000, 350, 65, 10) == pytest.approx(300)
    assert mana_curve.level_after(1000, 99, 1000, 350, 65, -10) == 350  # (it stays around the line)


def test_a_build_whose_mana_is_empty_all_fight_is_on_low_mana():
    """U286: before, 130 a second back against 100 spent read "never on Low Mana", though the boss's hits take 400."""
    stats = _stats(mom=100)
    assert sum(objective.boss_taken(stats)[0].values()) > 130
    pace, curve, _ = _cap(stats)
    share, how = _low(stats, curve)
    assert curve["off"] == pytest.approx(100 + curve["taken"] - 130) and curve["off"] > 0
    assert share == 1.0, how  # (a hit takes all that is there, and 30 a second is too little to climb back: low, though every cast is paid)
    assert pace == 1.0 and "100% of the casts" in how
    before = poba4.low_mana_share([LOW_LINE], {**stats, poba4.POOLS_KEY: stats})
    assert before[0] == 0.0  # (the rule without the curve: what stood there)


def test_a_little_mana_recoup_doesnt_take_you_off_low_mana():
    """U264: 100 back a second for 100 spent was all fight, 101.5 back was never."""
    shares = []
    for back in (95.0, 100.0, 101.5, 105.0):
        stats = _stats(mom=60, ManaRegenRecovery=back)
        pace, curve, _ = _cap(stats)
        shares.append((_low(stats, curve)[0], pace))
    assert all(s == 1.0 and p < 1.0 for s, p in shares), shares


def test_both_numbers_are_one_curves(monkeypatch):
    """Full pace until the pool is empty, then what the income pays: the pace and the time on Low Mana of a 60 s fight."""
    stats = _stats(ManaRegenRecovery=40.0)  # (falls 60 a second: at 350 after 10.83 s, empty after 16.67 s)
    pace, curve, _ = _cap(stats, fight=60.0, monkeypatch=monkeypatch)
    got = mana_curve.walk(curve, 0.35)
    seconds = 60.0 / pace  # (the whole damage is the main skill's: the fight is as much longer)
    assert got["seconds"] == pytest.approx(seconds, rel=1e-4)
    assert pace == pytest.approx((1000 / 60 + (seconds - 1000 / 60) * 0.4) / seconds, rel=1e-4)  # (the line holds five digits)
    assert got["casts"] / got["seconds"] == pytest.approx(pace, rel=1e-4)
    share, how = _low(stats, curve)
    assert share == pytest.approx(1 - (650 / 60) / seconds, rel=1e-4) and "10.8 s" in how


def test_the_pool_shared_with_the_hits_pays_the_casts_it_really_pays(monkeypatch):
    stats = _stats(mom=30)
    pace, curve, notes = _cap(stats, fight=60.0, monkeypatch=monkeypatch)
    got = mana_curve.walk(curve, 0.35)
    assert curve["off"] == pytest.approx(100 + curve["taken"] - 130) and curve["taken"] > 30
    assert got["casts"] / got["seconds"] == pytest.approx(pace, rel=1e-4)
    assert 0 < pace <= 1


@pytest.mark.parametrize("on", [False, True])
def test_a_state_that_feeds_itself_settles_in_the_middle(on, monkeypatch):
    """With 25 % cheaper casts on Low Mana: 100 a second above the line, 80 under it, 88 back. It stays around the line: 12 down above it,
    8 up under it, so 12 / 20 of the time on it, and every cast is paid, whichever state PoB holds now."""
    stats = _stats(ManaRegenRecovery=88.0, ManaPerSecondCost=80.0 if on else 100.0, ManaCost=40.0 if on else 50.0)
    flips = {"state": {"LowMana": on}, "flips": [], "cost": {"LowMana": 1.25 if on else 0.8}, "mom": {"LowMana": 0}}
    pace, curve, _ = _cap(stats, flips, fight=600.0, monkeypatch=monkeypatch)
    assert pace == 1.0 and curve["off"] == pytest.approx(12) and curve["on"] == pytest.approx(-8)
    share, how = _low(stats, curve)
    assert share == pytest.approx((600 - 650 / 12) * 0.6 / 600) and "settled middle" in how


@pytest.mark.parametrize("on", [False, True])
def test_where_it_runs_dry_both_states_are_cut_alike(on, monkeypatch):
    stats = _stats(ManaRegenRecovery=40.0, ManaPerSecondCost=80.0 if on else 100.0, ManaCost=40.0 if on else 50.0)
    flips = {"state": {"LowMana": on}, "flips": [], "cost": {"LowMana": 1.25 if on else 0.8}, "mom": {"LowMana": 0}}
    pace, curve, _ = _cap(stats, flips, fight=100.0, monkeypatch=monkeypatch)
    dry = 650 / 60 + 350 / 40  # (60 a second down to the line, 40 a second under it)
    seconds = 100 / pace
    assert pace == pytest.approx((dry + (seconds - dry) * 0.5) / seconds, rel=1e-4)
    assert _low(stats, curve)[0] == pytest.approx(1 - (650 / 60) / seconds, rel=1e-4)


def test_mind_over_matter_that_ends_on_low_mana_is_read_on_both_sides():
    line = "25% of Damage is taken from Mana before Life while not on Low Mana"
    stats = _stats(mom=25, ManaRegenRecovery=120.0)
    taken = recovery.mom_mana_drain(stats)[0]
    assert taken > 20
    off = _cap(stats, {"state": {"LowMana": False}, "cost": {"LowMana": 1}, "mom": {"LowMana": -25}}, lines=(line,))[1]
    on = _cap({**stats, "sharedMindOverMatter": 0}, {"state": {"LowMana": True}, "cost": {"LowMana": 1}, "mom": {"LowMana": 25}}, lines=(line,))[1]
    for curve in (off, on):
        assert curve["off"] == pytest.approx(taken - 20) and curve["on"] == pytest.approx(-20)
        assert _low(stats, curve, (line,))[0] == pytest.approx((taken - 20) / taken)


def test_mana_that_refills_in_time_counts_the_dips():
    """A 700-Mana cast from 1,000 every 2 s with 500 back a second: 50 short of the line, so 0.1 s of each 2 s."""
    stats = _stats(ManaCost=700.0, ManaPerSecondCost=350.0, ManaRegenRecovery=500.0)
    pace, curve, _ = _cap(stats)
    assert pace == 1.0 and _low(stats, curve)[0] == pytest.approx(0.05)
    assert _low(_stats(), _cap(_stats())[1])[0] == 0.0


def test_your_own_threshold_and_a_reserved_pool():
    lines = (LOW_LINE, "You are considered on Low Mana while at 50% of maximum Mana or below instead")
    stats = _stats(ManaRegenRecovery=40.0)
    assert _cap(stats, lines=lines)[1]["low"] == 0.5
    reserved = _stats(ManaUnreserved=300.0, ManaRegenRecovery=40.0)
    assert _low(reserved, _cap(reserved)[1])[0] == 0.0  # (PoB's own Low Mana: never counted twice)


def test_phase_by_phase_is_the_caps_own_walk():
    phases = [(0.45, 6.0), (0.55, None)]
    flow = {"top": 1000.0, "free": 1000.0, "low": 0.35, "off": 60.0, "on": 60.0, "asks": 100.0, "taken": 0.0, "back": 40.0, "cost": 50.0,
            "low_cost": 50.0, "uses": 2.0, "hit_size": 0.0, "hits": 0.0, "spend": 100.0, "income": 40.0, "own": 0.0, "pace_income": 40.0,
            "pace_own": 0.0, "ratio": 1 / 60, "main": 1.0, "regen": 30.0, "phases": phases, "breaks": 0.0}
    got = mana_curve.walk(flow, 0.35)
    pace, _ = models.phase_pace(40.0, 100.0, 1000.0, 1 / 60, phases, 30.0)
    assert got["casts"] / got["seconds"] == pytest.approx(pace)
    assert 0.5 < got["low"] / got["seconds"] < 1.0
    held = mana_curve.at_pace(flow, 0.5)  # (Life pays half the casts: 50 a second against 40 back)
    assert held["off"] == pytest.approx(10.0) and mana_curve.walk(held, 0.35)["low"] < got["low"]


def test_switched_off_reads_as_before(monkeypatch):
    monkeypatch.setattr(mana_curve, "ON", False)
    stats = _stats(mom=100)
    _, curve, _ = _cap(stats)
    assert curve is None and _low(stats, curve)[0] == 0.0
