"""SEARCHB49 (POE2T37390, THE USER's Ice Shot request: 110 Spirit unspent): a round's winning trial took 20.7 s, was taken back, and was cut 8 s
into being resolved all over again. Its settled state is put back instead; a trial is priced by what whole trials took; the Spirit step gets a
trial's time, or starts none and says so. No PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import gems as gems_module, inner, state
from tests.test_finalize1 import _spirit_search
from tests.test_searchb49_first_fill import spirit_shop


def shop(monkeypatch, worth_settled):
    """spirit_shop, whose modelled skill shows its worth only once settled."""
    g, build = spirit_shop(monkeypatch, [], settled=worth_settled)
    build.snapshot = lambda: (tuple(build.held), build.score, build.stats)
    g.ctx.request = SimpleNamespace(floors=SimpleNamespace(spare_spirit=0))
    g.soul_crystal_option = lambda groups: None
    g.blasphemy_option = g.corpse_pair_option = lambda *a: None
    return g, build


@pytest.mark.parametrize("keep, resolves", [(True, 1), (False, 2)])
def test_the_winning_trial_is_put_back_not_made_again(monkeypatch, keep, resolves):
    monkeypatch.setattr(gems_module, "KEEP_WINNER", keep)
    g, build = shop(monkeypatch, lambda held: 2.0 if "Modelled" in held else 0.0)
    assert g.persistent_round() is True
    assert build.held == ["Modelled"] and build.score == pytest.approx(3.4) and build.settled == resolves
    assert g._held is None  # (nothing of this round is left for the next)


def test_only_the_very_pick_is_put_back(monkeypatch):
    g, build = shop(monkeypatch, lambda held: 0.0)
    g._held = None
    g._hold(("a",), 1.0, 1.5)
    assert g._put_held(("b",)) is False and g._held is not None
    g._hold(("c",), 1.0, 1.2)  # (a worse trial doesn't take the place)
    assert g._held["key"] == ("a",)
    g._hold(("d",), 1.0, None)
    build.held.append("Big")
    assert g._put_held(("a",)) is True and build.held == [] and g._held is None and g._put_held(("a",)) is False


def test_marks_and_meta_skills_keep_their_winner_too(monkeypatch):
    g, build = shop(monkeypatch, lambda held: 0.0)
    g._held, g.buttons = None, lambda: []
    place = {"gems": [{"name": "Red", "level": 20, "quality": 20}]}
    score = g.trial_mark(place, None)
    assert score == pytest.approx(1.3) and build.held == [] and g._put_held(gems_module._place_key(place)) and build.held == ["Red"]
    assert gems_module._place_key({**place, "index": 2}) != gems_module._place_key(place)


def test_a_trials_price_is_the_whole_resolves(monkeypatch):
    b = SimpleNamespace(settle_log=[], trial_log=[], stop_at=None)
    state.note_settle(b, 1.0, False)  # (nothing else known)
    state.note_settle(b, 12.0)
    for s in (0.4, 3.7, 0.3, 0.3):  # (the skill choice's own settles, which changed nothing: POE2T37390)
        state.note_settle(b, s, False)
    assert b.settle_log == [1.0, 12.0] and state.trial_price(b) == 12.0
    state.note_trial(b, 20.0)
    assert state.trial_price(b) == 20.0 and state.settle_price(b) == 12.0
    assert state.trials_that_fit(b, 45.0, gems=True) == 2 and state.trials_that_fit(b, 45.0) == 2
    monkeypatch.setattr(state.clock, "now", lambda: 100.0)
    assert state.tries_end(b, 150.0) == 126.0 and state.tries_end(b, 110.0) == 100.0
    assert state.can_resolve(b) and state.can_resolve(SimpleNamespace(stop_at=101.0))
    b.stop_at = 119.0
    assert not state.can_resolve(b)
    assert state.tries_end(SimpleNamespace(settle_log=[]), 150.0) == 125.0  # (no price: half the time)


def test_the_spirit_step_gets_a_trials_time_or_starts_none(monkeypatch):
    s, trace = _spirit_search(110), []
    s.build.trial_log, asked = [20.0], []
    real = s.gems.persistent_round
    s.gems.persistent_round = lambda until=None: asked.append(s.build.stop_at - inner.clock.now()) or real(until)
    assert inner.spend_spirit_round(s, 28.0, trace, 200.0) == 0.0  # (over at once: nothing past its window)
    assert asked[0] == pytest.approx(20.0 * inner.SPIRIT_TRIALS + inner.SPIRIT_WHATIFS + inner.LEFTOVER_GRACE, abs=1.0)
    s, trace = _spirit_search(110), []
    s.build.trial_log = [40.0]
    assert inner.spend_spirit_round(s, 28.0, trace, 30.0) == 0.0 and s.gems.calls == 0 and s.spirit_stop == "time"
    assert "one trial takes 40 s here, it had 30 s: none started" in trace[0][0]
    assert "110 Spirit" in inner.spent_spirit_row(s, None)["detail"]


def test_a_pick_that_would_be_cut_is_not_put_in(monkeypatch):
    g, build = shop(monkeypatch, lambda held: 0.0)
    build.trial_log, build.stop_at = [20.0], 10.0
    monkeypatch.setattr(gems_module, "SPIRIT_FILL", False)
    assert g.persistent_round(0.0) is False and build.held == [] and build.settled == 0 and g.spirit_unpaid is True
    monkeypatch.setattr(gems_module, "SPIRIT_FILL", True)
    assert g.persistent_round(0.0) is False and build.held == [] and build.settled == 0 and g.spirit_unpaid is True
