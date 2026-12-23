"""(SEARCHB50 row 17, FRESH1's D55) Press rates below 0.25 a second, tried only where the cost is what holds a skill back. No PoB."""
from __future__ import annotations

from builder.search import inner


# Row 17 ------------------------------------------------------------------------------------------------------------------------

def tried(score, dps, first=0.25, fits=lambda r: True):
    trials = {0.0: (score(0.0), dps(0.0)), first: (score(first), dps(first))}
    rates = inner.finer_rates(trials, 0.0, first, lambda r: (score(r), dps(r)), fits)
    return rates, trials


def test_lower_rates_are_tried_where_the_cost_is_what_holds_the_skill_back():
    """FRESH1's level 30 build: 0.08 presses a second is the best, 0.25 is worse than none though it deals more."""
    rates, trials = tried(lambda r: min(r, 0.1) - 4 * max(0.0, r - 0.1), lambda r: 1212 + 1000 * min(r, 0.2))
    best = max(trials, key=lambda r: trials[r][0])
    assert rates[:2] == [0.125, 0.0625] and best == 0.0625 and trials[best][0] > trials[0.0][0]


def test_a_skill_that_brings_no_damage_or_already_pays_gets_no_further_trial():
    assert tried(lambda r: -r, lambda r: 1000.0) == ([], {0.0: (0.0, 1000.0), 0.25: (-0.25, 1000.0)})
    assert tried(lambda r: r, lambda r: 1000 + r)[0] == []


def test_the_trials_stop_when_halving_no_longer_helps_and_never_keep_a_rate_that_does_not_fit():
    rates, _ = tried(lambda r: -1.0 if r else 0.0, lambda r: 1000 * (1 + r))
    assert rates == [0.125]
    rates, trials = tried(lambda r: -r, lambda r: 1000 * (1 + r), fits=lambda r: r < 0.1)
    assert rates == [0.0625, 0.0312] and 0.125 in trials


def test_the_switch_turns_it_off(monkeypatch):
    monkeypatch.setattr(inner, "FINER_PRESS", False)
    assert tried(lambda r: min(r, 0.1) - 4 * max(0.0, r - 0.1), lambda r: 1212 + 1000 * r)[0] == []


def test_a_required_skill_goes_below_the_lowest_rate_only_when_it_must_and_as_often_as_it_can(monkeypatch):
    """THE USER, 22 Dec: a required skill that is never used fails the request. So the finer rates must not turn it into a token press:
    where an ordinary rate works they aren't tried; where none does, the most often that works is taken, not the cheapest."""
    from tests.test_press_round import MARK
    from tests.test_searchb48_required_press import Required, required_search

    monkeypatch.setattr(inner, "charge_fed_rate", lambda *a: (0.0, ""))
    build = Required(gain=0.0)
    required_search(build).press_round(float("inf"))
    assert build.objective.press_choices == {MARK: 0.25}
    build = Required(gain=0.0)
    build.used = lambda: 0.0 < build.objective.press_choices.get(MARK, 0.0) <= 0.125 and MARK in (build.ledger_first or ())
    required_search(build).press_round(float("inf"))  # (its Mana pays for one use every 8 s at most)
    assert build.objective.press_choices == {MARK: 0.125}
