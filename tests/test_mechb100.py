"""MECHB100: a meta-triggered main's feeders lose the player's other presses' time too (RAMP10's note, models.FEED_OTHER_BUSY)."""
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search.assumptions import Assumptions


def _feed(stats_extra=None):
    stats = {"EnemyAilmentThreshold": 1000.0, "_boss_power": (20.0, ""), **(stats_extra or {})}
    spike = {"HitChance": 100.0, "CritChance": 50.0, "PhysicalCritAverage": 2000.0}
    feeder = {"name": "Bonestorm", "uses": 0.0, "speed": 8.0, "why": "", "final": 0.0, "row": spike}
    return models.energy_feed("crit", [dict(feeder)], stats)


def test_energy_feed_takes_the_other_presses_time_off_the_filler():
    full, _, _ = _feed()
    less, _, how = _feed({"_warcry_busy": 0.25, "_other_busy": 0.25, "_other_busy_how": "Glory skills 25.0%"})
    assert less == pytest.approx(0.5 * full)
    assert "Warcries take 25.0%" in how and "your other presses take 25.0% of the time (Glory skills 25.0%)" in how


def _assumptions(press_scales, shares, objective_extra=None, choices=None):
    objective = SimpleNamespace(**{"press_scales": press_scales, "press_busy": 0.0, "glory_busy": 0.0,
                                   "upkeep_busy": 0.0, "upkeep_rates": {}, **(objective_extra or {})})
    if choices:
        setattr(objective, models.PRESS_CHOICES, choices)
    build = SimpleNamespace(objective=objective, player_time_shares=shares)
    a = Assumptions.__new__(Assumptions)
    a.build = build
    return a


FEEDERS = {3: [{"name": "Spark", "uses": 0.0, "speed": 2.0, "row": {"index": 5}},
               {"name": "Frost Bomb", "uses": 0.25, "speed": 1.0, "row": {"index": 6}}]}
MAIN = SimpleNamespace(name="Comet")


def test_feed_other_busy_counts_the_ledger_shares_once():
    shares = {"lines": 0.05, "objective": 0.3, "main": 0.0, "deducted": {"Command": 0.02}, "charged": {},
              "presses": {"Frost Bomb (group 6)": 0.25, "Tornado (group 7)": 0.1}}
    a = _assumptions({models.MAIN_SHARE: 1.0}, shares,
                     {"press_busy": 0.1 + 0.25, "glory_busy": 0.08, "upkeep_busy": 0.12 + 0.05,
                      "upkeep_rates": {"Spark": 0.1}}, choices={"Frost Bomb": 0.25, "Snipe": 1.0})
    busy, how = a.feed_other_busy(FEEDERS, MAIN)
    # lines 0.05 + chosen presses 0.35 (Frost Bomb is a pressed ledger group: not taken back here) + Glory 0.08
    # + kept-up 0.17 - Spark's own 0.1 / 2 + Tornado 0.1 (Frost Bomb's group is a feeder's: skipped) + Command 0.02
    assert busy == pytest.approx(0.05 + 0.35 + 0.08 + 0.12 + 0.1 + 0.02)
    assert "Tornado (group 7) 10.0%" in how and "Frost Bomb (group 6)" not in how


def test_a_chosen_press_feeder_outside_the_ledger_is_taken_back_out_of_press_busy():
    a = _assumptions({models.MAIN_SHARE: 1.0}, {"lines": 0.0, "presses": {}},
                     {"press_busy": 0.25 + 0.2}, choices={"Frost Bomb": 0.25})
    busy, _ = a.feed_other_busy(FEEDERS, MAIN)
    assert busy == pytest.approx(0.2)


def test_no_cut_where_the_ledger_kept_the_busy_on_the_main_or_the_switch_is_off(monkeypatch):
    shares = {"lines": 0.1, "presses": {}}
    assert _assumptions({models.MAIN_SHARE: 0.6}, shares, {"glory_busy": 0.3}).feed_other_busy(FEEDERS, MAIN) == (0.0, "")
    assert _assumptions({}, shares, {"glory_busy": 0.3}).feed_other_busy(FEEDERS, MAIN) == (0.0, "")
    assert _assumptions({models.MAIN_SHARE: 1.0}, None, {"glory_busy": 0.3}).feed_other_busy(FEEDERS, MAIN) == (0.0, "")
    monkeypatch.setattr(models, "FEED_OTHER_BUSY", False)
    assert _assumptions({models.MAIN_SHARE: 1.0}, shares, {"glory_busy": 0.3}).feed_other_busy(FEEDERS, MAIN) == (0.0, "")


def test_keep_time_shares_reads_the_ledger_note():
    a = _assumptions({}, None)
    a.keep_time_shares([{"label": "x"}, {"label": "The player's time, shared out*", "shares": {"lines": 0.1}}])
    assert a.build.player_time_shares == {"lines": 0.1}
    a.keep_time_shares([])
    assert a.build.player_time_shares is None


def test_timed_feeders_take_the_time_left_the_best_first(monkeypatch):
    stats = {"EnemyAilmentThreshold": 1000.0, "_boss_power": (20.0, ""), "_other_busy": 0.5, "_other_busy_how": "x"}
    hit = {"HitChance": 100.0, "CritChance": 50.0, "PhysicalCritAverage": 2000.0}
    slow = {"name": "Frost Bomb", "uses": 0.4, "speed": 0.8, "why": "cooldown", "final": 0.0, "row": dict(hit)}
    fast = {"name": "Spark", "uses": 2.0, "speed": 2.0, "why": "chosen", "final": 0.0, "row": dict(hit)}
    gain, _, how = models.energy_feed("crit", [dict(slow), dict(fast)], stats)
    one = models.energy_feed("crit", [dict(fast)], {**stats, "_other_busy": 0.0})[0] / 2.0  # (Energy a use)
    # Spark gives the most Energy a second of time (2.0 x e vs 0.8 x e): it takes the 50% left (1.0 use/s); Frost Bomb 0
    assert gain == pytest.approx(1.0 * one) and "held to the time left: 1.00 of 2.00 asked" in how
    assert f"row, the old reading (every timed feeder at its asked rate, only the Warcries' time taken off): {2.4 * one:.2f}" in how
    monkeypatch.setattr(models, "FEED_OTHER_BUSY", False)
    old, _, _ = models.energy_feed("crit", [dict(slow), dict(fast)], {**stats, "_other_busy": 0.0})
    assert old == pytest.approx(2.4 * one)


def test_a_triggered_remnant_source_costs_no_press():
    """(MECHB100, on loan) 37c4038d1c's Living Bomb, triggered by Cast on Elemental Ailment, was charged as 74-85% of
    the player's time in re-plants (POE2T11441 / 11443): a triggered source costs the player no press."""
    class Build:
        ctx = SimpleNamespace(gems={})

        def __init__(self, stats):
            self.stats = stats

        def call(self, method, **kw):
            return self.stats

        def main_group(self):
            return {"index": 1}

        def groups(self):
            return []

    skills = [{"name": "Frost Bomb", "disabled": False, "group": 3, "castTime": 1.0, "cooldownRecovery": 1.0,
               "triggered": True}]
    a = Assumptions(Build({"Speed": 2.0, "HitChance": 100}))
    assert a.remnant_presses(skills, "Transmutation Explosion") == ([], [])
    skills[0]["triggered"] = False
    assert a.remnant_presses(skills, "Transmutation Explosion")[0]


def test_a_cooldown_feeder_takes_its_cast_time_not_its_cooldown():
    """(MECHB100) Frost Bomb's PoB Speed is its cooldown rate (0.433/s); one use takes its cast time (castRate 0.88/s:
    1.14 s), so its 0.433 uses a second take 49% of the fight, not 100% (models.feed_use_time, press_action)."""
    row = {"speed": 0.4333, "castRate": 0.88, "cooldown": 4.615}
    f = {"name": "Frost Bomb", "uses": 0.4333, "speed": 0.4333, "row": row}
    assert models.feed_use_time(f) == pytest.approx(1 / 0.88)
    assert models.feed_use_time({"speed": 2.0, "row": {}}) == pytest.approx(0.5)
