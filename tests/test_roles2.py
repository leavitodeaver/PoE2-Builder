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


# --- (ROLES2 row 4; PARSE5's find) the Mana cap charges the main's cost at the time the presses leave it ---------------
import json  # noqa: E402
from types import SimpleNamespace  # noqa: E402

from builder.search import assumptions, models  # noqa: E402

CAP_STATS = {"ManaPerSecondCost": 24.3, "ManaRegenRecovery": 19.4}  # (POE2T28916's Ice Strike: x0.798 at full pace)


def _cap(press_scales=None, busy=0.0):
    objective = SimpleNamespace(press_scales=press_scales or {}, busy=lambda: busy)
    build = SimpleNamespace(stats=dict(CAP_STATS), call=lambda method, **kw: {"lines": []}, objective=objective)
    out, _ = assumptions.Assumptions.mana_cap(SimpleNamespace(build=build, mods=[]),
                                              models.Skill("Ice Strike", group=1, attack=True), {})
    return 1 + (out[0]["value"] / 100 if out else 0.0)


def test_the_time_the_presses_leave_and_the_mana_cap_give_the_binding_cut_not_their_product():
    full = 19.4 / 24.3
    assert _cap() == pytest.approx(full, rel=1e-3)  # (no presses: as before)
    # in Full DPS the press model leaves it 70% of the fight: its Mana then pays 70% of the full pace, x1 cap
    assert 0.7 * _cap({"Ice Strike": 0.7}) == pytest.approx(min(0.7, full), rel=1e-3)
    # outside Full DPS, chosen presses take 10% (objective.busy): the Mana binds, 0.9 x cap = what the Mana pays
    assert 0.9 * _cap(busy=0.1) == pytest.approx(min(0.9, full), rel=1e-3)


def test_the_mana_cap_time_share_switch_restores_the_product(monkeypatch):
    monkeypatch.setattr(assumptions, "MANA_CAP_TIME_SHARE", False)
    assert _cap({"Ice Strike": 0.7}) == pytest.approx(19.4 / 24.3, rel=1e-3)


# --- (ROLES2, the manager 06:42 item 1) a press whose own Mana outruns the income is held to what the Mana pays --------
def _fit(monkeypatch, pressed, rows):
    monkeypatch.setattr(assumptions.Assumptions, "press_mana", lambda self, main, found=None, skip=None: (pressed, "p"))
    objective = SimpleNamespace(press_scales={}, busy=lambda: 0.0)
    build = SimpleNamespace(stats=dict(CAP_STATS), call=lambda method, **kw: {"lines": []}, objective=objective,
                            press_mana_rows=rows)
    out, notes = assumptions.Assumptions.mana_cap(SimpleNamespace(build=build, mods=[]),
                                                  models.Skill("Ice Strike", group=1, attack=True), {})
    return build.press_mana_fit, out, notes


def test_presses_asking_more_mana_than_the_income_are_held_to_it(monkeypatch):
    fit, out, notes = _fit(monkeypatch, 31.5, [("Glacial Cascade", 31.5)])
    assert fit == {"Glacial Cascade": pytest.approx(19.4 / 31.5)}
    assert out and out[0]["value"] == pytest.approx(-100.0)  # (the main: no Mana left, as before)
    assert "held to Glacial Cascade x0.616" in json.dumps(notes)  # (ROLES17: no damage read for it: paid first)


def test_presses_the_income_pays_are_not_held(monkeypatch):
    fit, _, _ = _fit(monkeypatch, 12.6, [("Glacial Cascade", 12.6)])
    assert fit == {}


def test_the_press_mana_fit_switch(monkeypatch):
    monkeypatch.setattr(assumptions, "PRESS_MANA_FIT", False)
    fit, _, _ = _fit(monkeypatch, 31.5, [("Glacial Cascade", 31.5)])
    assert fit == {}
