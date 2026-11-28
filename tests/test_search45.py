"""SEARCH45: the press round offers a side skill kept up by its duration (no cooldown) press rates from once per its
duration upward (MECHB74's spec; MECH117's POE2T6776, b16 x0.9979 with +8% duration; THE USER's 12 Nov "search picks the
rate"). Fake engine, no PoB."""
from __future__ import annotations

import math

from builder.search.inner import PRESS_RATES, duration_press_floor, press_trial_rates

from tests.test_press_round import FakeBuild, fake_search

SIPHON, MAIN = "Power Siphon", "Spark"


class DurationBuild(FakeBuild):
    """Group 2: a skill kept up by its 5 s duration, up to 3 at once (no cooldown; 10 uses/s). Kept up it gives x`up`;
    each press a second above its floor (0.2/s) adds `extra` (on-use stacks, its hits). Group 3: a 2 s cooldown skill."""

    def __init__(self, up: float = 1.2, extra: float = 0.5):
        self.up, self.extra = up, extra
        super().__init__(gain=0.0)
        self.groups_list[1]["gems"] = [{"name": SIPHON, "support": False}]

    def recalc(self):
        on = self.groups_list[1]["enabled"] is not False if hasattr(self, "groups_list") else True
        rate = self.objective.press_choices.get(SIPHON, 0.2)
        presses = min(rate, 3 / 5.0)
        factor = (self.up + self.extra * max(presses - 0.2, 0.0)) if on else 1.0
        self.stats = {"CombinedDPS": 100.0 * factor}

    def call(self, name, **kw):
        if name == "useRates":
            rows = {2: {"index": 2, "name": SIPHON, "speed": 10.0, "duration": 5.0, "instanceLimit": 3},
                    3: {"index": 3, "name": "Lightning Bolt", "speed": 2.0, "cooldown": 2.0}}
            return {"rates": [rows[i] for i in kw["indices"] if i in rows]}
        return super().call(name, **kw)


def test_trial_rates_start_at_the_floor_and_keep_the_current_rate():
    row = {"duration": 5.0}
    assert duration_press_floor(row) == 0.2
    assert press_trial_rates(row) == (0.2, 0.25, 0.5, 1.0, 2.0)
    assert press_trial_rates(row, start=0.3) == (0.2, 0.25, 0.3, 0.5, 1.0, 2.0)
    assert press_trial_rates(row, start=0.1) == (0.2, 0.25, 0.5, 1.0, 2.0)  # (below the floor: never fewer presses)
    assert press_trial_rates({"duration": 5.0, "cooldown": 3.0}) == PRESS_RATES  # (a cooldown: upkeep_round's)
    assert press_trial_rates({}) == PRESS_RATES and duration_press_floor({}) == 0.0


def test_a_duration_skill_is_a_press_candidate():
    search = fake_search(DurationBuild())
    assert set(search.press_candidates()) == {SIPHON}


def test_a_duration_skill_whose_presses_pay_is_pressed_above_its_floor():
    build = DurationBuild(extra=0.5)
    search = fake_search(build)
    search.press_round(float("inf"))
    # 1/s, held to 3 per 5 s = 0.6/s: 100 x (1.2 + 0.5 x 0.4) x (1 - 0.06) = 131.6 beats the floor 0.2/s (120 x 0.98 =
    # 117.6), 0.25/s (119.4) and 0.5/s (128.25); 2/s ties it (the lower rate kept)
    assert build.objective.press_choices == {SIPHON: 1.0}
    assert abs(build.objective.press_busy - 0.06) < 1e-9
    assert SIPHON not in (search.upkeep_rows or {})  # (charged once, by press_sync)
    rows = search.press_guide_rows()
    assert len(rows) == 1 and "once per its 5.00 s duration" in rows[0]["play"]
    assert abs(rows[0]["dps_without"] - 117.6) < 1e-9 and abs(rows[0]["dps_with"] - 131.6) < 1e-9


def test_a_duration_skill_whose_presses_buy_nothing_goes_back_to_its_floor():
    build = DurationBuild(extra=0.0)
    search = fake_search(build)
    search.press_round(float("inf"))
    assert build.objective.press_choices == {}  # (no choice: upkeep_round keeps it up once per its duration)
    assert search.press_guide_rows() == []


def test_pressing_above_the_floor_must_also_beat_the_skill_switched_off():
    # kept up it costs x0.8 (up 0.8): 1/s (100 x 1.0 x 0.94 = 94) beats the floor (78.4) but not the skill off (100): no
    # choice, and upkeep_round's own off check (upkeep_drop_losers) decides the floor
    build = DurationBuild(up=0.8, extra=0.5)
    search = fake_search(build)
    seen = []
    press = search._press
    search._press = lambda name, rate: seen.append((rate, build.groups_list[1]["enabled"])) or press(name, rate)
    search.press_round(float("inf"))
    assert (0.0, False) in seen  # (the off trial ran)
    assert build.objective.press_choices == {}
    assert search.press_guide_rows() == []


def test_upkeep_sync_leaves_a_chosen_skill_to_the_press_charge():
    build = DurationBuild()
    search = fake_search(build)
    search.upkeep_rows = {SIPHON: {"row": {"index": 2}, "uses": 0.2, "seconds": 0.1, "how": "x"}}
    build.objective.press_choices = {SIPHON: 0.5}
    build.objective.upkeep_busy, build.objective.upkeep_rates = 0.02, {SIPHON: 0.2}
    assert search.upkeep_sync() is True
    assert search.upkeep_rows == {} and build.objective.upkeep_busy == 0.0
    assert math.isclose(duration_press_floor({"duration": 4.0}), 0.25)
