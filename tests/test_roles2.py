"""ROLES2 (pure, no PoB): AUDIT97 A67-316 (LIGHT_FULL_SET's forced pick: a free support before a priced one, then the best
score; the fallback keeps the best fit, not the first) and A67-317 (a forced pick that didn't take its socket is never
named as put in)."""
from __future__ import annotations

import pytest

from builder.search import gems as gems_module
from builder.search import roles as roles_mod
from tests.test_finalize12 import _light_gems

FULL = ["Sandblast", "X1", "X2", "X3", "X4"]  # (one support socket open: SUPPORT_SLOTS 5)


def one_socket(monkeypatch, values, walls=()):
    monkeypatch.setattr(roles_mod, "ROLES_ON", False)  # (FINALIZE12's side order: free first, then PoB's)
    log = {(1, tuple(FULL)): {"kind": "side", "tried": {}, "spirit": [], "dropped": {}, "cut": True, "untried_sockets": 1}}
    g, build, state, _ = _light_gems(monkeypatch, {**{x: 0.0 for x in FULL[1:]}, **values}, {1: ("side", FULL)}, log)
    build.objective.deficits = lambda stats: [("Int", 10.0, "")] if any(
        x["name"] in walls for x in state["groups"][1]["gems"]) else []
    return g, build, state


def test_a_forced_pick_takes_a_free_support_over_a_priced_one_scoring_a_hair_higher(monkeypatch):
    g, build, state = one_socket(monkeypatch, {"Priced": -0.010, "Free": -0.011})
    g.gem_cost = lambda n: 2.5 if n == "Priced" else 0.0
    assert g.light_fill() == {1: ["Free"]}
    assert g.fill_log[(1, (*FULL, "Free"))]["light_forced"] == {"Free": pytest.approx(-0.011)}
    monkeypatch.setattr(gems_module, "LIGHT_FORCED_BEST", False)  # (before: the best score, money not weighed)
    g, build, state = one_socket(monkeypatch, {"Priced": -0.010, "Free": -0.011})
    g.gem_cost = lambda n: 2.5 if n == "Priced" else 0.0
    assert g.light_fill() == {1: ["Priced"]}


def test_among_free_forced_picks_the_best_score_goes_in(monkeypatch):
    g, build, state = one_socket(monkeypatch, {"Aa": -0.3, "Bb": -0.1, "Cc": -0.2})
    assert g.light_fill() == {1: ["Bb"]}


def test_the_fallback_keeps_the_best_fit_of_the_rest_not_the_first(monkeypatch):
    # (the 3 ranked trials all grow a shortfall; the rest, in order: Dd -0.05, Ee -0.01, Ff -0.02)
    values = {"Aa": 0.0, "Bb": 0.0, "Cc": 0.0, "Dd": -0.05, "Ee": -0.01, "Ff": -0.02}
    g, build, state = one_socket(monkeypatch, values, walls=("Aa", "Bb", "Cc"))
    assert g.light_fill() == {1: ["Ee"]}
    assert g.fill_log[(1, (*FULL, "Ee"))]["light_forced"] == {"Ee": pytest.approx(-0.01)}
    monkeypatch.setattr(gems_module, "LIGHT_FORCED_BEST", False)  # (before: the first that fits)
    g, build, state = one_socket(monkeypatch, values, walls=("Aa", "Bb", "Cc"))
    assert g.light_fill() == {1: ["Dd"]}


def test_the_fallback_stops_at_a_fit_that_scores_no_lower_and_it_is_not_forced(monkeypatch):
    values = {"Aa": 0.0, "Bb": 0.0, "Cc": 0.0, "Dd": -0.05, "Ee": 0.0, "Ff": 0.5}
    g, build, state = one_socket(monkeypatch, values, walls=("Aa", "Bb", "Cc"))
    assert g.light_fill() == {1: ["Ee"]}  # (Ff, past it, never tried)
    entry = g.fill_log[(1, (*FULL, "Ee"))]
    assert entry["light_forced"] == {} and "Ff" not in entry["light_tried"]


def test_the_fallback_tries_at_most_light_support_tries_more_after_the_first_fit(monkeypatch):
    values = {"Aa": 0.0, "Bb": 0.0, "Cc": 0.0, "Dd": -0.5, "Ee": -0.4, "Ff": -0.3, "Gg": -0.2, "Hh": -0.1}
    g, build, state = one_socket(monkeypatch, values, walls=("Aa", "Bb", "Cc"))
    assert g.light_fill() == {1: ["Gg"]}  # (Dd fits; then Ee, Ff, Gg: 3 more; Hh never tried)
    assert "Hh" not in g.fill_log[(1, (*FULL, "Gg"))]["light_tried"]


def test_a_forced_pick_undone_for_not_taking_a_socket_is_not_named_as_put_in(monkeypatch):
    g, build, state = one_socket(monkeypatch, {"Ghost": -0.1})
    kept_commit = g.commit

    def dropping_commit(index, names, group=None, resolve=True):  # (set_group drops "Ghost": the group as it was)
        kept_commit(index, [n for n in names if n != "Ghost"], group, resolve)

    g.commit = dropping_commit
    assert g.light_fill() == {1: []}
    entry = g.fill_log[(1, tuple(FULL))]
    assert entry["light_stuck"] == "Ghost" and entry["light_forced"] == {}
    reasons = " ".join(r for o in g.open_sockets() for r in o["reasons"])
    assert "Ghost didn't take a socket" in reasons and "it put in Ghost" not in reasons
