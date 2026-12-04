"""(SEARCHB18) The coarse-to-fine floors (builder/search/coarse.py; POE2_SEARCH_COARSE_FLOORS, OFF by default): the held
price, the closing step's keep rule, the late-bloomer guard, the wrapper's per-task held floors. Pure: no PoB."""
from __future__ import annotations

import json
import math
from types import SimpleNamespace

import pytest

from builder.search import coarse, objective
from builder.search.objective import FLOOR_OFFSET, FLOOR_WEIGHT, GRADE_SMALL, HELD_SWITCH, grade_cost, search_floor_cost


@pytest.fixture
def graded(monkeypatch):
    monkeypatch.setenv(objective.GRADED_SWITCH, "1")
    monkeypatch.delenv(HELD_SWITCH, raising=False)


def test_switch_is_off_by_default(monkeypatch):
    monkeypatch.delenv(coarse.SWITCH, raising=False)
    assert not coarse.on()
    monkeypatch.setenv(coarse.SWITCH, "1")
    assert coarse.on()


def test_a_held_floor_costs_todays_full_price_and_others_keep_the_curve(graded, monkeypatch):
    gap = 1 / 75  # one point of a resistance
    free = search_floor_cost(gap, False, 1.0, "Fire resistance")
    assert free == pytest.approx(grade_cost(gap))  # ~1% DPS
    monkeypatch.setenv(HELD_SWITCH, json.dumps(["Fire resistance"]))
    assert search_floor_cost(gap, False, 1.0, "Fire resistance") == pytest.approx(FLOOR_OFFSET + FLOOR_WEIGHT * gap)
    assert search_floor_cost(gap, False, 1.0, "Cold resistance") == pytest.approx(free)
    assert search_floor_cost(gap, None, 1.0, "Fire resistance") == pytest.approx(objective.gentle_cost(gap))  # soft: never held
    assert search_floor_cost(0.0, False, 1.0, "Fire resistance") == 0.0


def test_unset_or_bad_held_setting_holds_nothing(monkeypatch):
    monkeypatch.delenv(HELD_SWITCH, raising=False)
    assert objective.held_floors() == frozenset()
    monkeypatch.setenv(HELD_SWITCH, "not json")
    assert objective.held_floors() == frozenset()


def test_closing_a_point_for_3pct_dps_is_kept_and_for_10pct_is_not():
    gap = 1 / 75
    before = {"Movement speed": (gap, False), "Survives": (0.1, None)}
    after = {"Survives": (0.1, None)}
    kept, cost, credit = coarse.accept(before, after, 1000.0, 970.0, ["Movement speed"])
    assert kept and credit == pytest.approx(GRADE_SMALL[1]) and cost == pytest.approx(math.log1p(1000) - math.log1p(970))
    assert not coarse.accept(before, after, 1000.0, 900.0, ["Movement speed"])[0]


def test_a_big_gap_closed_is_credited_its_curve_price():
    before = {"Life": (0.10, False)}
    kept, _, credit = coarse.accept(before, {}, 1000.0, 300.0, ["Life"])
    assert credit == pytest.approx(grade_cost(0.10)) and kept  # 4.3x DPS is worth more than 10% of a Life floor


def test_a_closing_that_opens_another_floor_pays_for_it():
    gap = 1 / 75
    before = {"Fire resistance": (gap, False)}
    after = {"Cold resistance": (0.05, False)}
    kept, _, credit = coarse.accept(before, after, 1000.0, 1000.0, ["Fire resistance"])
    assert credit == pytest.approx(GRADE_SMALL[1] - grade_cost(0.05)) and not kept


def test_a_closing_that_breaks_a_game_limit_is_never_kept():
    before = {"Fire resistance": (0.01, False)}
    after = {"Spirit": (0.01, True)}
    assert not coarse.accept(before, after, 1000.0, 2000.0, ["Fire resistance"])[0]


def _r(asc, main, weapon, score):
    return {"skeleton": {"ascendancy": asc, "main_skill": main, "weapon": weapon}, "score": score}


def test_the_guard_keeps_the_best_of_each_kind_and_still_shrinks():
    ranked = [_r("A", "X", "Staff", 5), _r("A", "X", "Staff", 4), _r("A", "Y", "Staff", 3), _r("A", "X", "Bow", 2),
              _r("A", "Y", "Staff", 1)]
    kept = coarse.guard(ranked, 2)
    assert [r["score"] for r in kept] == [5, 4, 3, 2]
    assert len(coarse.guard(ranked[:2], 1)) == 1


def test_request_labels_and_met():
    penalties = [SimpleNamespace(label="Fire resistance", stat="FireResist"),
                 SimpleNamespace(label="Life", stat="Life"),
                 SimpleNamespace(label="Survives the boss", stat="X", soft=True)]
    labels = coarse.request_labels(penalties)
    assert labels == ["Fire resistance", "Maximum Fire resistance", "Life"]
    deficits = [{"label": "Life", "amount": 0.1, "hard": False}, {"label": "Survives the boss", "amount": 1, "hard": None}]
    assert coarse.met_labels(deficits, labels) == ["Fire resistance", "Maximum Fire resistance"]


def test_wrapped_sets_the_tasks_held_floors_and_clears_them(monkeypatch):
    seen = {}

    def fake(engine, report, state=None):
        seen["held"] = sorted(objective.held_floors())
        return {"state": {"xml": "x"}}

    monkeypatch.setattr(coarse, "_fake", fake, raising=False)
    out = coarse.wrapped(None, None, "builder.search.coarse:_fake", state={"coarse_held": ["Life"]})
    assert seen["held"] == ["Life"] and out["state"]["coarse_held"] == ["Life"]
    assert objective.held_floors() == frozenset()
    out = coarse.wrapped(None, None, "builder.search.coarse:_fake", held=[], state={"coarse_held": ["Life"]})
    assert seen["held"] == []
    name, kwargs = coarse.wrap(("m:f", {"state": {}, "seconds": 3}))
    assert name == "builder.search.coarse:wrapped" and kwargs["target"] == "m:f" and kwargs["held"] is None
