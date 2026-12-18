"""GEMR25 row 1: the charge spenders' press order is the search's play (models.CONSUME_FIRST), both orders scored."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions, models
from builder.search.inner import Search
from builder.search.models import CONSUME_FIRST, PRESS_CHOICES


def test_default_order_one_a_use_first():
    alt: dict = {}
    out = conditions.consume_all_split({"Echoing Strikes": 0.5, "Bloodied Blade": 2.0}, "Frenzy", 3.0, 4.0, alt=alt)
    assert out["Echoing Strikes"][0] == pytest.approx(1.0)  # 3 made - 2 spent first
    assert alt["Echoing Strikes"] == pytest.approx(2.0)  # the other order: 0.5 presses x 4 held


def test_first_order_consume_all_takes_first():
    alt: dict = {}
    out = conditions.consume_all_split({"Echoing Strikes": 0.5, "Bloodied Blade": 2.0}, "Frenzy", 3.0, 4.0,
                                       first=True, alt=alt)
    assert out["Echoing Strikes"][0] == pytest.approx(2.0)
    assert "BEFORE" in out["Echoing Strikes"][2]
    assert alt["Echoing Strikes"] == pytest.approx(1.0)


def test_first_order_capped_by_made():
    out = conditions.consume_all_split({"Echoing Strikes": 2.0, "Bloodied Blade": 2.0}, "Frenzy", 3.0, 4.0, first=True)
    assert out["Echoing Strikes"][0] == pytest.approx(3.0)


def test_vile_communion_is_no_press_choice():
    assert conditions.VILE_COMMUNION not in conditions.CONSUME_FIRST_SKILLS
    assert "Echoing Strikes" in conditions.CONSUME_FIRST_SKILLS
    out = conditions.consume_all_split({conditions.VILE_COMMUNION: 0.1, "Other": 1.0}, "Power", 3.0, 3.0, first=True)
    assert out[conditions.VILE_COMMUNION][0] == pytest.approx(0.3)  # after the 1.0/s spent first, at most 0.1 x 3


def _build(first: bool):
    objective = SimpleNamespace(**{PRESS_CHOICES: {CONSUME_FIRST: 1.0} if first else {}})
    return SimpleNamespace(objective=objective,
                           charge_wanted={"Frenzy": {"Echoing Strikes": 2.0, "Bloodied Blade": 2.0}},
                           charge_flow={"Frenzy": (3.0, "3.00/s made")},
                           consume_all={"Frenzy": {"Echoing Strikes": (2.0, 0.5, "")}})


def test_charges_reaching_follows_the_order():
    rate, how = conditions.charges_reaching(_build(True), "Frenzy", "Bloodied Blade")
    assert rate == pytest.approx(1.0) and "pressed first" in how
    rate, _ = conditions.charges_reaching(_build(True), "Frenzy", "Echoing Strikes")
    assert rate == pytest.approx(2.0)
    rate, _ = conditions.charges_reaching(_build(False), "Frenzy", "Bloodied Blade")
    assert rate == pytest.approx(1.5)  # pro rata, as before


class _Build:
    def __init__(self):
        self.objective = SimpleNamespace(**{PRESS_CHOICES: {"Bloodied Blade": 2.0}})
        self.consume_all = {"Frenzy": {"Echoing Strikes": (1.0, 0.5, "")}}
        self.charge_wanted = {"Frenzy": {"Echoing Strikes": 1.0, "Bloodied Blade": 2.0}}

    def snapshot(self):
        return dict(models.press_choices(self))

    def restore(self, snap):
        setattr(self.objective, PRESS_CHOICES, dict(snap))


def _search(scores: dict[bool, float]):
    search = Search.__new__(Search)
    search.build = _Build()
    search._rest_rescore = lambda *a, **k: (scores[bool(models.press_choices(search.build).get(CONSUME_FIRST))], 0.0)
    return search


@pytest.mark.parametrize("scores, first", [({False: 1.0, True: 2.0}, True), ({False: 2.0, True: 1.0}, False),
                                           ({False: 1.0, True: 1.0}, False)])
def test_round_keeps_the_better_order(scores, first):
    search = _search(scores)
    search.consume_order_round(None)
    assert bool(models.press_choices(search.build).get(CONSUME_FIRST)) is first
    assert search.consume_order_rows["first"] is first
    assert models.press_choices(search.build)["Bloodied Blade"] == 2.0


def test_round_skips_without_a_second_consumer():
    search = _search({False: 1.0, True: 2.0})
    search.build.charge_wanted = {"Frenzy": {"Echoing Strikes": 1.0}}
    search.consume_order_round(None)
    assert CONSUME_FIRST not in models.press_choices(search.build)
    assert not hasattr(search, "consume_order_rows")
