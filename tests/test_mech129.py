"""MECH129: the tamed beasts' grounds reach MECH-A's other ground readers (beast_ground_with, beast_ground_you)."""
import math

from builder.search import conditions


def test_the_boss_side_share_joins_the_beasts_ground_to_yours():
    assert conditions.beast_ground_with((0.5, "yours"), {}, "Chilled") == (0.5, "yours")
    share, how = conditions.beast_ground_with((0.5, "yours"), {"_beast_chill": (0.5, "Frosted")}, "Chilled")
    assert abs(share - 0.75) < 1e-9 and "a tamed beast's Chilled Ground at the boss 50% (Frosted)" in how
    share, _ = conditions.beast_ground_with(None, {"_beast_ground": (0.4, 30.0, "Electrocuting")}, "Shocked")
    assert abs(share - 0.4) < 1e-9
    assert abs(conditions.beast_ground_with(None, {"_beast_ignite": (0.2, "x")}, "Ignited")[0] - 0.2) < 1e-9


def test_you_stand_in_the_beasts_circle_by_the_angles_round_the_boss(monkeypatch):
    monkeypatch.setattr(conditions, "beast_ground_share", lambda stats, grounds, kind, variant="": (1.0, 0.0, ""))
    ground = {"type": "Shocked", "beast": "Bear", "label": "Electrocuting", "radius": 1.8, "reach": (2.0, True)}
    monkeypatch.setattr(conditions, "_boss_metres", lambda stats: 2.0)
    share, how, best = conditions.beast_ground_you({}, [ground], "Shocked")
    assert abs(share - math.acos((4 + 4 - 1.8 ** 2) / 8) / math.pi) < 1e-9 and best == 1.0
    assert conditions.beast_ground_you({}, [ground], "Chilled")[0] == 0.0  # (another kind: not counted)
    monkeypatch.setattr(conditions, "_boss_metres", lambda stats: 6.0)
    assert conditions.beast_ground_you({}, [ground], "Shocked")[::2] == (0.0, 0.0)  # (too far from the beast)
    near = {**ground, "reach": None}
    monkeypatch.setattr(conditions, "_boss_metres", lambda stats: 1.0)
    assert conditions.beast_ground_you({}, [near], "Shocked")[::2] == (1.0, 1.0)  # (taken at the boss)


def test_on_shocked_ground_takes_the_beasts_ground_when_you_have_none(monkeypatch):
    monkeypatch.setattr(conditions, "beast_ground_you", lambda stats, grounds, kind: (0.3, "the bear's", 0.6))
    line = ["Gain 15% of Damage as Extra Lightning Damage while on Shocked Ground"]
    on, basis = conditions._on_shocked_ground(line, {"_shocked_ground": (0.0, "")})
    # (THE USER's 2 Dec ruling: an ally's ground gives 0; the old reading is the 'if it counted' row)
    assert on == 0 and "if it counted" in basis and "on 30% of the fight" in basis and "standing by the beast 60%" in basis
    assert conditions._on_shocked_ground([], {}) == (0.0, "")  # (no line: nothing)
    monkeypatch.setattr(conditions, "beast_ground_you", lambda stats, grounds, kind: (0.0, "", 0.0))
    assert conditions._on_shocked_ground(line, {"_shocked_ground": (0.0, "")})[0] == 0.0  # (no beast: as before)


def test_the_wind_gains_read_the_beasts_ground():
    stats = {"_beast_ground": (0.5, 30.0, "the bear's")}
    gains = conditions.element_gain_shares("Twister", stats, [])
    assert abs(gains["Lightning"][0] - 0.5) < 1e-9 and "a tamed beast's Shocked Ground" in gains["Lightning"][1]


def test_a_side_tempest_caller_storm_takes_its_storms_a_second_from_storm_rates(monkeypatch):
    from types import SimpleNamespace
    from builder.search import models
    monkeypatch.setattr(conditions, "lingering_hits", lambda name, got, uses, stats, metres: (20.0, "20 pulses a storm"))
    build = SimpleNamespace(call=lambda *a, **k: {"sets": [{"label": "Lightning", "HitSpeed": 4.0}]},
                            press_choices={}, **{models.STORM_RATES_ATTR: {3: (0.2, 1.0, 4.0, "crits past the Cooldown")}})
    rows = {3: {"index": 3, "name": "Elemental Storm", "speed": 0.0, "triggered": True},
            4: {"index": 4, "name": "Elemental Storm", "speed": 0.0, "triggered": True}}
    conditions.Conditions._lingering_rows(SimpleNamespace(build=build), rows, {}, 1)
    assert abs(rows[3]["speed"] - 0.2 * 20.0) < 1e-9 and "storm_rates" in rows[3]["how"]
    assert rows[4]["speed"] == 0.0  # (no rate for its group: none, as before)


def test_a_storm_main_takes_its_pulses_from_storm_rates():
    rates = {1: (0.25, 1.25, 5.0, "x")}
    assert abs(conditions.storm_main_hits_per_use("Elemental Storm", rates, 1, None) - 20.0) < 1e-9
    assert abs(conditions.storm_main_hits_per_use("Elemental Storm", rates, 1, 2.0) - 40.0) < 1e-9
    assert conditions.storm_main_hits_per_use("Elemental Storm", rates, 2, None) is None  # (another group's)
    assert conditions.storm_main_hits_per_use("Spark", rates, 1, None) is None
    assert conditions.storm_main_hits_per_use("Elemental Storm", {1: (0.0, 0.0, 0.0, "none")}, 1, None) is None
