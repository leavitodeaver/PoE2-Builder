"""GEMR25 row 1 (an OVERCOUNT x2; real PoB POE2T31388): with two daggers PoB adds its own "Default Attack" group, a
Dagger Stab of the same name as the search's Dagger Stab group, and the name-keyed press rate rated BOTH in the Impale
readers. r10_gemr1.unpaid_press_copies: the Default Attack copy out of Full DPS counts 0 beside the search's own group.
Pure: stand-ins, no PoB (the rows are POE2T31388's)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import vortex
from builder.search import models, r10_gemr1

ROW = {"HitChance": 61, "LedgerImpaleChance": 100, "LedgerImpaleChanceCrit": 100, "LedgerImpaleCount": 1,
       "LedgerImpaleEffect": 1, "LedgerImpaleExtract": 0, "LedgerImpaleExtractEach": 1, "name": "Dagger Stab"}
OWN = {"index": 2, "label": "stab", "enabled": True, "fullDPS": False, "source": None, "gems": [{"name": "Dagger Stab"}]}
COPY = {"index": 3, "label": "", "enabled": True, "fullDPS": False, "source": "Default Attack",
        "gems": [{"name": "Dagger Stab"}]}
MAIN = {"index": 1, "label": "", "enabled": True, "fullDPS": True, "source": None, "gems": [{"name": "Blade Vortex"}]}


def _rates(groups):
    speeds = {2: 1.0601064, 3: 1.37813832}
    return [{**ROW, "index": g["index"], "speed": speeds[g["index"]]} for g in groups if g["index"] in speeds]


def _build(groups, choices):
    def call(what, **kw):
        if what == "groups":
            return {"groups": groups}
        if what == "useRates":
            return {"rates": [r for r in _rates(groups) if r["index"] in kw["indices"]]}
        raise KeyError(what)
    return SimpleNamespace(call=call, main_group=lambda: MAIN,
                           objective=SimpleNamespace(**{models.PRESS_CHOICES: choices}))


def test_the_default_copy_beside_the_own_group_counts_once():
    groups = [MAIN, OWN, COPY]
    unpaid = r10_gemr1.unpaid_press_copies(_rates(groups), {"Dagger Stab": 0.5}, groups)
    assert set(unpaid) == {3} and "Default Attack" in unpaid[3]
    total, parts = vortex.impale_inflow(_build(groups, {"Dagger Stab": 0.5}))
    assert total == pytest.approx(0.5 * 0.61) and len(parts) == 1  # (was 0.61: 0.30 + 0.30)


def test_a_default_copy_alone_keeps_the_press():
    groups = [MAIN, COPY]
    assert r10_gemr1.unpaid_press_copies(_rates(groups), {"Dagger Stab": 0.5}, groups) == {}
    total, _ = vortex.impale_inflow(_build(groups, {"Dagger Stab": 0.5}))
    assert total == pytest.approx(0.5 * 0.61)


def test_a_default_copy_in_full_dps_is_charged_so_it_counts():
    copy = {**COPY, "fullDPS": True}
    groups = [MAIN, OWN, copy]
    assert r10_gemr1.unpaid_press_copies(_rates(groups), {"Dagger Stab": 0.5}, groups) == {}


def test_no_press_no_copy_dropped():
    groups = [MAIN, OWN, COPY]
    assert r10_gemr1.unpaid_press_copies(_rates(groups), {}, groups) == {}
    assert r10_gemr1.unpaid_press_copies(_rates(groups), {"Dagger Stab": 0.0}, groups) == {}


def test_triggered_or_cooldown_rows_keep_their_own_rate():
    groups = [MAIN, OWN, COPY]
    rates = _rates(groups)
    rates[1]["triggered"] = True
    assert r10_gemr1.unpaid_press_copies(rates, {"Dagger Stab": 0.5}, groups) == {}
    rates = _rates(groups)
    rates[1]["cooldown"] = 4.0
    assert r10_gemr1.unpaid_press_copies(rates, {"Dagger Stab": 0.5}, groups) == {}


def test_two_own_groups_of_one_name_both_count():
    other = {**OWN, "index": 3, "label": "stab 2"}
    groups = [MAIN, OWN, other]
    assert r10_gemr1.unpaid_press_copies(_rates(groups), {"Dagger Stab": 0.5}, groups) == {}
