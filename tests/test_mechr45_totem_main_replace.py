"""MECHR45 row 1 (an UNDERCOUNT; real PoB POE2T34875): a totem MAIN's re-placing rate is a choice the search makes for its
"summoned a Totem" lines (inner.TOTEM_MAIN_ROUND's note): the rates tried, the play guide's row, the Mana cap's count."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import inner, models

SLAM = {"name": "Shockwave Slam", "totemLife": 2490, "totemDuration": 16.005, "totemDurationFrom": "Shockwave Totem",
        "speed": 0.432, "cooldown": 0, "totemPlacementTime": 0.69}


def test_the_rates_tried_start_at_the_floor_and_stop_at_the_rows_speed():
    assert inner.totem_main_rates(SLAM) == [0.0, 0.25]  # (0.5 a second is past its 0.432 speed)
    assert inner.totem_main_rates({**SLAM, "speed": 1.2}) == [0.0, 0.25, 0.5]


def test_no_rates_for_a_row_its_data_already_paces():
    assert inner.totem_main_rates({**SLAM, "cooldown": 4}) == []
    assert inner.totem_main_rates({**SLAM, "duration": 6}) == []
    assert inner.totem_main_rates({**SLAM, "totemPlacementTime": 0}) == []  # (not a totem the player places)
    assert inner.totem_main_rates({**SLAM, "totemDuration": 0}) == []  # (no floor read)
    assert inner.totem_main_rates({**SLAM, "totemDuration": 2.0}) == []  # (its floor, 0.5 a second, is past them)


def test_the_round_runs_only_for_a_summoned_a_totem_line():
    pattern = inner.TOTEM_PLACED_LINE
    assert pattern.search("25% increased Attack and Cast Speed if you've summoned a Totem Recently")
    assert pattern.search("Gain 3 Rage when you Summon a Totem")
    assert pattern.search("Trigger Ancestral Spirits when you Summon a Totem")
    assert not pattern.search("+1 to maximum number of Summoned Totems")
    assert not pattern.search("Totems gain +20% to all Elemental Resistances")


def test_the_choice_is_read_by_the_rows_name():
    choices = {"Shockwave Slam": 0.25}
    assert models.press_choice(SLAM, choices) == 0.25
    assert models.press_choice({"name": "Shockwave Slam"}, choices) == 0.25  # (Assumptions.mana_cap's lookup)


def test_the_play_guide_says_how_the_build_feeds_it():
    me = SimpleNamespace(press_rows={}, build=None, totem_main_rows={"Shockwave Slam": {
        "row": SLAM, "rate": 0.25, "without": 11.925, "with": 14.122}})
    rows = inner.Search.press_guide_rows(me)
    assert len(rows) == 1
    row = rows[0]
    assert row["label"] == "Shockwave Totem: re-placed 0.25 times a second*"
    assert "every 4.0 s" in row["play"] and "16.0 s Totem Duration" in row["play"]
    assert row["dps_with"] == pytest.approx(14.122) and row["dps_without"] == pytest.approx(11.925)
    me.totem_main_rows["Shockwave Slam"]["rate"] = 0.0  # (the floor kept: no row)
    assert inner.Search.press_guide_rows(me) == []
