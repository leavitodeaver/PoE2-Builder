"""RAMP5 (family 13's player side, RAMP4's (5) 3): 'gained a Power Charge / consumed a corpse / a minion died Recently'
over the real fight: boss-driven events count from the fight's start, self-driven ones are fed during the boss's
arrival gap (fight_ramp.split_recent_mean; conditions.*_recent_events). Pure: no PoB."""
import pytest

from builder.search import conditions, fight_ramp
from builder.search.fight_ramp import Events


def test_boss_driven_events_ramp_from_the_fights_start():
    boss = [Events(1.0, True, chance=0.2)]
    mean, steady = fight_ramp.split_recent_mean(boss, [], 4.0, 3.0, 10.0)
    assert steady == pytest.approx(fight_ramp.window_share(boss, 4.0))
    assert mean < steady - 0.05  # (a 3 s fight: the window never fills)
    long, _ = fight_ramp.split_recent_mean(boss, [], 4.0, 600.0, 10.0)
    assert long == pytest.approx(steady, abs=0.01)


def test_self_driven_events_fed_in_the_arrival_gap_stay_steady():
    own = [Events(0.5, True)]  # (a use every 2 s: covers every moment once fed)
    mean, steady = fight_ramp.split_recent_mean([], own, 4.0, 3.0, 5.0)
    assert steady == pytest.approx(1.0) and mean == pytest.approx(1.0)
    # with no gap the first use lands at the fight's start: still covered from it
    assert fight_ramp.split_recent_mean([], own, 4.0, 3.0, 0.0)[0] == pytest.approx(1.0)
    # a use every 8 s fed from a 10 s gap (uses at -10, -2, 6): covered [0, 2] and [6, 8] of an 8 s fight
    assert fight_ramp.split_recent_mean([], [Events(1 / 8, True)], 4.0, 8.0, 10.0)[0] == pytest.approx(0.5)


def test_power_charge_sources_split_by_kind(monkeypatch):
    lines = ["10% increased Damage if you've gained a Power Charge Recently", "crit line", "timed line"]
    rates = {"crit line": (0.5, "0.50 crits/s x 100%"), "timed line": (0.1, "one every 10 s")}
    monkeypatch.setattr(conditions, "_charge_rate", lambda t, kind, stats: rates.get(t))
    stats = {"Speed": 2.0, "HitChance": 100.0, "_main_share": 1.0}
    boss, own, words = conditions.power_recent_events(lines, stats)
    assert len(boss) == 1 and len(own) == 1 and "timed" in own[0].how and "fed during the arrival gap" in words
    assert conditions.power_recent_events(["no such line"], stats) is None


def test_corpses_split_between_sacrifice_and_the_adds():
    stats = {"_corpses_consumed": (1.0, "how"), "_corpse_demand": 2.0, "_corpse_own_share": 0.25}
    boss, own, _ = conditions.corpse_recent_events([], stats)
    assert boss[0].chance == pytest.approx(0.5 * 0.75) and own[0].chance == pytest.approx(0.5 * 0.25)
    only_adds = conditions.corpse_recent_events([], {**stats, "_corpse_own_share": 0.0})
    assert only_adds[1] == [] and only_adds[0][0].chance == pytest.approx(0.5)
    assert conditions.corpse_recent_events([], {"_corpses_consumed": (0.0, ""), "_corpse_demand": 1.0}) is None


def test_minion_deaths_are_self_driven():
    boss, own, words = conditions.minion_recent_events([], {"_minion_deaths": (0.3, "Sacrifice")})
    assert boss == [] and own[0].rate == pytest.approx(0.3) and "arrival gap" in words
    assert conditions.minion_recent_events([], {}) is None


class _Owner:
    def __init__(self):
        self.build = None
        self.alt_uptimes = {}


def test_ramp_boxes_lowers_an_adds_only_corpse_box_on_a_short_fight(monkeypatch):
    monkeypatch.setattr(fight_ramp, "real_fight", lambda build: (3.0, "a 3 s fight"))
    monkeypatch.setattr(fight_ramp, "boss_name", lambda build: "x")
    monkeypatch.setattr(fight_ramp, "build_gap", lambda name: (6.0, "a 6 s gap"))
    var = "conditionConsumedCorpseRecently"
    stats = {"_corpses_consumed": (0.2, "how"), "_corpse_demand": 1.0, "_corpse_own_share": 0.0}
    steady = fight_ramp.window_share([Events(1.0, True, chance=0.2)], 4.0)
    owner = _Owner()
    found = {var: (True, "a corpse consumed")}
    out = fight_ramp.ramp_boxes(owner, stats, found, {var: steady}, [])
    assert out[var] < steady and owner.steady_uptimes[var][0] == pytest.approx(steady)
    assert "the boss's adds'" in found[var][1] and var in owner.alt_uptimes
    # all Sacrifice's own corpses: fed in the gap, no change
    owner, found = _Owner(), {var: (True, "a corpse consumed")}
    out = fight_ramp.ramp_boxes(owner, {**stats, "_corpse_own_share": 1.0}, found, {var: steady}, [])
    assert out[var] == pytest.approx(steady)


def test_infusions_split_between_verisium_and_the_remnants():
    stats = {"_infusion_consumed": (0.5, "how"), "_infusion_tries": (1.0, 0.5), "_infusion_own_share": 0.4}
    boss, own, words = conditions.infusion_recent_events([], stats)
    assert boss[0].chance == pytest.approx(0.3) and own[0].chance == pytest.approx(0.2) and "Verisium" in words
    only_remnants = conditions.infusion_recent_events([], {**stats, "_infusion_own_share": 0.0})
    assert only_remnants[1] == [] and only_remnants[0][0].chance == pytest.approx(0.5)
    assert conditions.infusion_recent_events([], {"_infusion_consumed": (0.0, "")}) is None


def test_infusion_supply_marks_the_verisium_share():
    from builder.search import assumptions
    supply, _ = assumptions.infusion_supply({}, ["Every 4 seconds, gain a Verisium Infusion"], set())
    assert supply["_self"] == pytest.approx(0.25) and supply["Any"] == pytest.approx(0.25)
    supply, _ = assumptions.infusion_supply({}, [], set())
    assert "_self" not in supply
