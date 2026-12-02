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
    on, basis, up = conditions._on_shocked_ground(line, {"_shocked_ground": (0.0, "")})
    assert on is True and abs(up - 0.3) < 1e-9 and "standing by the beast 60%" in basis and "UNVERIFIED" in basis
    assert conditions._on_shocked_ground([], {}) == (0.0, "")  # (no line: nothing)
    monkeypatch.setattr(conditions, "beast_ground_you", lambda stats, grounds, kind: (0.0, "", 0.0))
    assert conditions._on_shocked_ground(line, {"_shocked_ground": (0.0, "")})[0] == 0.0  # (no beast: as before)


def test_the_wind_gains_read_the_beasts_ground():
    stats = {"_beast_ground": (0.5, 30.0, "the bear's")}
    gains = conditions.element_gain_shares("Twister", stats, [])
    assert abs(gains["Lightning"][0] - 0.5) < 1e-9 and "a tamed beast's Shocked Ground" in gains["Lightning"][1]
