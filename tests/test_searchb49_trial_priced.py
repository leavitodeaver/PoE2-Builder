"""SEARCHB49 row 2 (THE USER's Ice Shot request, POE2T37298 / 37376): a real trial of an item what-if is priced before it starts and cut at its step's
end. One amulet trial took 47 s in a 4 s slot, so the gear step never reached the rings, belt, bow and quiver. Pure: the stand-in engine of
test_search65_item_trial_settle on a set clock; every settle takes `cost` seconds and asks the clock as Build.tick does."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder import clock
from builder.search import coarse_fill, rest_skip, state
from builder.search.gear import Gear
from tests.test_search65_item_trial_settle import _build

CASES = [{"slot": "Flask 1", "raw": "Opportunity"}, {"slot": "Flask 1", "raw": "Blood of the Warrior"}]


def timed(monkeypatch, cost, log=(), end=4.0, stop_at=None):
    b, engine = _build(monkeypatch)
    now = [0.0]
    monkeypatch.setattr(clock, "now", lambda: now[0])
    b.settle_log, b.trials_unpaid, b.trials_cut = list(log), 0, 0
    b.item_trial_deadline, b.stop_at, b.stopped, b.promise_end, b.report = end, stop_at, False, None, None
    b.settles = 0

    def settle():
        began, b.settles, engine.m = now[0], b.settles + 1, -0.3
        for _ in range(10):  # (a settle's evaluations: each asks the clock)
            now[0] += cost / 10
            if b.stop_at is not None and now[0] > b.stop_at:
                b.stop_at, b.stopped = None, True
                raise state.OutOfTime()
        engine.m = 0.0
        state.note_settle(b, now[0] - began)

    b.gem_settle = settle
    return b, engine, now


def trials(b):
    return b._rescore_model_items([dict(c) for c in CASES], [(0.5, {}), (0.4, {})])


def test_a_trial_that_cannot_end_in_the_steps_time_does_not_start(monkeypatch):
    b, engine, now = timed(monkeypatch, 47.0, log=[20.0, 0.2, 20.0, 20.0])
    assert [s for s, _ in trials(b)] == [0.5, 0.4]  # (the what-ifs stand)
    assert now[0] == 0.0 and b.settles == 0 and b.trials_unpaid == 2


def test_as_many_trials_as_fit_with_the_put_back_counted(monkeypatch):
    b, engine, now = timed(monkeypatch, 1.5, log=[1.5])
    assert trials(b)[0][0] == pytest.approx(1.01) and b.settles == 2 and b.trials_unpaid == 1  # (one, and the settle back: 3.0 of 4 s)
    assert engine.item == "Ultimate Life Flask" and b.score == 1.0
    b, engine, now = timed(monkeypatch, 0.1, log=[0.1])
    assert [s for s, _ in trials(b)] == pytest.approx([1.01, 0.99]) and b.trials_unpaid == 0


def test_a_trial_of_unknown_price_is_cut_and_the_build_put_straight_back(monkeypatch):
    b, engine, now = timed(monkeypatch, 47.0)
    settled = b.score
    assert [s for s, _ in trials(b)] == [0.5, 0.4]
    assert now[0] < 4.0 + state.TRIAL_GRACE + 4.8 and b.settles == 1 and b.trials_cut == 1  # (not 94 s: no settle back)
    assert engine.item == "Ultimate Life Flask" and engine.m == 0.0 and b.score == settled
    assert b.stop_at is None and b.stopped is False  # (the step goes on)
    assert state.settle_price(b) > 4.0 and trials(b) and b.settles == 1  # (the next what-if knows the price)


def test_a_cut_in_the_settle_back_keeps_the_trials_made(monkeypatch):
    b, engine, now = timed(monkeypatch, 4.0)
    got = trials(b)
    assert got[0][0] == pytest.approx(1.01) and engine.item == "Ultimate Life Flask" and b.score == 1.0 and b.trials_cut == 1


def test_the_tasks_own_stop_still_ends_the_step(monkeypatch):
    b, engine, now = timed(monkeypatch, 47.0, stop_at=6.0)
    with pytest.raises(state.OutOfTime):
        trials(b)
    assert engine.item == "Ultimate Life Flask" and b.score == 1.0 and b.stopped is True and b.stop_at is None
    # both ends passed in one evaluation: the task's stop is the one that counts
    b, engine, now = timed(monkeypatch, 200.0, stop_at=12.0)
    with pytest.raises(state.OutOfTime):
        trials(b)
    assert b.stopped is True and b.stop_at is None


def test_no_end_no_price_or_the_switch_off_is_as_before(monkeypatch):
    b, engine, now = timed(monkeypatch, 47.0, log=[47.0], end=None)
    assert [s for s, _ in trials(b)] == pytest.approx([1.01, 0.99]) and b.settles == 3
    b, engine, now = timed(monkeypatch, 47.0, log=[47.0], end=math.inf)
    assert [s for s, _ in trials(b)] == pytest.approx([1.01, 0.99]) and b.settles == 3
    monkeypatch.setattr(state, "TRIAL_PRICED", False)
    b, engine, now = timed(monkeypatch, 47.0, log=[47.0])
    assert [s for s, _ in trials(b)] == pytest.approx([1.01, 0.99]) and b.settles == 3


def test_one_slow_settle_doesnt_set_the_price():
    b = SimpleNamespace(settle_log=[], trials_refused_at=0.0)
    for s in (14.3, 0.6, 0.6, 1.3):  # (POE2T37396's "choices" step; by their mean, 4.2 s, a 7.6 s step had room for none of three trials)
        state.note_settle(b, s)
    assert state.settle_price(b) == 1.3 and state.trials_that_fit(b, 7.6) == 4 and b.trials_refused_at == 0.0
    b.settle_log = [12.0, 14.0, 0.5, 13.0]
    assert state.settle_price(b) == 13.0 and state.trials_that_fit(b, 7.6) == 0 and b.trials_refused_at == 13.0


def test_the_price_is_the_middle_of_the_last_settles():
    b = SimpleNamespace(settle_log=[])
    assert state.settle_price(b) == 0.0 and state.trials_that_fit(b, 10.0) is None
    for s in (90.0, 1.0, 2.0, 3.0, 2.0):
        state.note_settle(b, s)
    assert b.settle_log == [1.0, 2.0, 3.0, 2.0] and state.settle_price(b) == 2.0
    assert state.trials_that_fit(b, 10.0) == 4 and state.trials_that_fit(b, 1.0) == 0 and state.trials_that_fit(b, -5.0) == 0
    assert state.trials_that_fit(SimpleNamespace(), 1.0) is None
    state.note_settle(SimpleNamespace(), 1.0)  # (a stand-in build without the list)


def test_build_rare_and_the_quick_check_hand_their_end_to_the_trials(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: 100.0)
    seen = []
    g = Gear.__new__(Gear)
    g.build, g.pick_mins, g.lam = SimpleNamespace(item_trial_deadline=None), {}, 0.0
    g._build_rare = lambda slot, deadline, *a: seen.append(g.build.item_trial_deadline)
    g.build_rare("Belt", 104.0)
    g.build.item_trial_deadline = 102.0
    g.build_rare("Belt", 104.0)
    assert seen == [104.0, 102.0] and g.build.item_trial_deadline == 102.0  # (the nearer end; put back after)

    build = SimpleNamespace(item_trial_deadline=None, equipped={}, stats={}, score=1.0, objective=SimpleNamespace(deficits=lambda s: []))
    ends = []
    gear = SimpleNamespace(left_caps=None, build_rare=lambda slot, end: SimpleNamespace(raw="x", price=0.0), adjusted=lambda s, o: s, put=lambda s, o: None,
                           deltas=lambda slot, raws: ends.append(build.item_trial_deadline) or [(2.0, {})])
    monkeypatch.setattr(coarse_fill, "_budget", lambda s: (None, 0.0))
    coarse_fill.quick_gear(SimpleNamespace(gear=gear, build=build), 102.0, ["Belt"])
    coarse_fill.quick_gear(SimpleNamespace(gear=gear, build=build), 900.0, ["Belt"])
    assert ends == [102.0, 100.0 + coarse_fill.QUICK_RARE_SECONDS] and build.item_trial_deadline is None


def _bare_step(monkeypatch, cost, give=lambda slot, seconds, worn: seconds > 0):
    """quick_gear over stand-ins: `cost` seconds a rare (never past its end); `give` says whether the slot gets one."""
    now, asked = [100.0], []
    monkeypatch.setattr(clock, "now", lambda: now[0])
    monkeypatch.setattr(coarse_fill, "_budget", lambda s: (None, 0.0))
    build = SimpleNamespace(item_trial_deadline=None, equipped={}, stats={}, score=1.0, objective=SimpleNamespace(deficits=lambda s: []))

    def build_rare(slot, end):
        asked.append((slot, round(end - now[0], 2)))
        now[0] = min(now[0] + cost, max(end, now[0]))
        return SimpleNamespace(raw="x", price=0.0) if give(slot, asked[-1][1], build.equipped) else None

    gear = SimpleNamespace(left_caps=None, build_rare=build_rare, adjusted=lambda s, o: s, put=lambda s, o: build.equipped.__setitem__(s, "rare"),
                           deltas=lambda slot, raws: [(2.0, {})])
    return SimpleNamespace(gear=gear, build=build), asked


SLOTS = ["Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Ring 1", "Ring 2", "Belt", "Weapon 1", "Weapon 2"]


def test_a_short_gear_step_reaches_every_bare_slot_the_weapons_first(monkeypatch):
    """(POE2T37384: 20 s for ten slots went on seven pieces of armour and jewellery; the bow and quiver stayed white)"""
    search, asked = _bare_step(monkeypatch, 4.0)
    assert sorted(coarse_fill.quick_gear(search, 120.0, SLOTS)) == sorted(SLOTS)
    assert [s for s, _ in asked] == ["Weapon 1", "Weapon 2", *SLOTS[:8]] and {t for _, t in asked} == {2.0}
    monkeypatch.setattr(coarse_fill, "QUICK_GEAR_SHARED", False)
    search, asked = _bare_step(monkeypatch, 4.0)
    assert len(coarse_fill.quick_gear(search, 120.0, SLOTS)) == 5 and "Weapon 1" not in search.build.equipped  # (as before)


def test_a_slot_that_got_nothing_is_tried_once_more_after_the_others(monkeypatch):
    # the bow needs Dexterity the gloves bring
    search, asked = _bare_step(monkeypatch, 0.5, give=lambda slot, seconds, worn: slot != "Weapon 1" or "Gloves" in worn)
    assert sorted(coarse_fill.quick_gear(search, 120.0, SLOTS)) == sorted(SLOTS)
    assert [s for s, _ in asked] == ["Weapon 1", "Weapon 2", *SLOTS[:8], "Weapon 1"]
    assert max(t for _, t in asked) <= coarse_fill.QUICK_RARE_SECONDS
    # nothing at all: no second round (nothing changed that could help)
    search, asked = _bare_step(monkeypatch, 0.5, give=lambda *a: False)
    assert coarse_fill.quick_gear(search, 120.0, SLOTS) == [] and len(asked) == len(SLOTS)


def test_a_dear_trial_still_runs_where_the_step_has_the_time_for_it(monkeypatch):
    """(AUDIT110 A67-569) support trials get 15 s a call: a build whose settle takes 12 s would never have had one again"""
    monkeypatch.setattr(clock, "now", lambda: 100.0)
    b = SimpleNamespace(settle_log=[12.0], stop_at=None)
    assert state.trials_that_fit(b, 15.0) == 0 and state.first_trial_fits(b, 15.0)  # (no end known: as before)
    b.stop_at = 100.0 + 200.0
    assert state.first_trial_fits(b, 15.0)
    b.stop_at = 100.0 + 20.0  # (the trial and the settle back take 24 s)
    assert not state.first_trial_fits(b, 15.0)
    b.stop_at, b.gem_trial_deadline = None, 100.0 + 20.0  # (ROLES15's support window, once both are joined)
    assert not state.first_trial_fits(b, 15.0)
    b.settle_log = [1.0]
    assert state.first_trial_fits(b, 15.0)


def test_the_commands_notes_on_the_objective_do_not_hide_a_repeated_pass():
    """(AUDIT110 A67-568) Objective.assumed is the Assumptions itself: read through the objective it brought in the build, caches and all"""
    build = SimpleNamespace(score=1.0, objective=SimpleNamespace(kind="dps"), _model_texts=(1, ["a"]))
    assumptions = SimpleNamespace(build=build, active={"Command": 5.0})
    build.objective.assumed = assumptions
    first = rest_skip.state(assumptions)
    build._model_texts = (2, ["a"])  # (a cache refilled under a new key: the same words)
    second = rest_skip.state(assumptions)
    assert {k for k in first if first[k] != second[k]} == {"build._model_texts.key"}
    assumptions.active = {"Command": 6.0}  # (what the notes say still counts, as the assumptions' own)
    assert rest_skip.state(assumptions)["assumptions.active"] != first["assumptions.active"]
