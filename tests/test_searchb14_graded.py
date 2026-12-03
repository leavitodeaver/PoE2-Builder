"""SEARCHB14: GRADED FLOOR PRICING (POE2_SEARCH_GRADED_FLOORS=1, OFF by default), from THE USER's ruling of 30 Nov ~08:45:
"2 points away from meeting a resistance number or EHP value or mana value or whatever isn't a big deal, don't sacrifice
large amounts of DPS to get those extra 2 points. but coming up 1000 HP short of what was asked isn't acceptable either,
so any trade-offs need to be weighted accordingly". Today (switch off) a floor short at all costs FLOOR_OFFSET (e^3 = 20x
DPS); graded, a floor's cost grows with its gap (objective.grade_cost) and game limits are priced as before. Pure."""
from __future__ import annotations

import math

import pytest

from builder.request.constraints import Penalty
from builder.request.schema import DefenceStyle
from builder.search import objective as obj
from builder.search.objective import GRADED_SWITCH, Objective, grade_cost, rank_key


@pytest.fixture
def graded(monkeypatch):
    monkeypatch.setenv(GRADED_SWITCH, "1")


def bare(penalties=()) -> Objective:
    o = Objective.__new__(Objective)
    o.penalties, o.multipliers, o.floor_deltas = list(penalties), {}, []
    o.points_slack, o.groups_enforced, o.style = 0.0, True, DefenceStyle.ANY
    return o


def test_the_curve_meets_the_users_two_examples():
    # a couple of points (2.5% of the floor) costs at most 5% DPS to close; 20% short (1,000 of ~5,000 Life) costs e^8
    assert grade_cost(0.025) == pytest.approx(math.log(1.05))
    assert grade_cost(0.20) == pytest.approx(8.0)
    assert grade_cost(0.0) == 0.0 and grade_cost(-1.0) == 0.0
    gaps = [0.001, 0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0]
    costs = [grade_cost(g) for g in gaps]
    assert costs == sorted(costs) and len(set(costs)) == len(costs)  # (grows with the gap)
    # past the whole floor it goes on straight (its slope at 1), so a far-out gap stays finite
    assert grade_cost(3.0) - grade_cost(2.0) == pytest.approx(grade_cost(2.0) - grade_cost(1.0))
    assert grade_cost(20.0) < obj.NO_DAMAGE_OFFSET


def test_off_by_default_the_pricing_is_todays(monkeypatch):
    monkeypatch.delenv(GRADED_SWITCH, raising=False)
    o = bare()
    found = [("Fire resistance", 0.02, False), ("Survives the boss's Physical hit", 0.1, None)]
    assert o._weight(found) == pytest.approx(obj.FLOOR_WEIGHT * 0.12 + 2 * obj.FLOOR_OFFSET)
    tanky = {"dps": 100.0, "deficits": []}
    short = {"dps": 1e9, "deficits": [{"label": "Fire resistance", "amount": 0.001, "hard": False}]}
    assert rank_key(tanky) < rank_key(short)  # (a request floor ranks first, whatever the DPS)


def test_a_small_gap_never_costs_a_large_amount_of_dps(graded):
    # 2 points of a 75% resistance: a build x1.10 the DPS but 2 points short outranks the one that meets it
    tanky = {"dps": 100_000, "deficits": []}
    short = {"dps": 110_000, "deficits": [{"label": "Fire resistance", "amount": 2 / 75, "hard": False}]}
    assert rank_key(short) < rank_key(tanky)
    o = bare()
    assert o._weight([("Fire resistance", 2 / 75, False)]) < math.log(1.10)


def test_a_large_gap_is_not_acceptable(graded):
    # 1,000 Life short of 5,000: even x1,000 the DPS doesn't buy it back
    tanky = {"dps": 100_000, "deficits": []}
    short = {"dps": 1e8, "deficits": [{"label": "Life", "amount": 0.2, "hard": False}]}
    assert rank_key(tanky) < rank_key(short)


def test_game_limits_still_rank_first_and_escalate(graded):
    limit = {"dps": 1e9, "deficits": [{"label": "Spirit", "amount": 0.01, "hard": True}]}
    floor = {"dps": 1.0, "deficits": [{"label": "Life", "amount": 0.5, "hard": False}]}
    assert rank_key(floor) < rank_key(limit)
    o = bare()
    o.deficits = lambda stats: [("Spirit", 0.1, True), ("Life", 0.1, False), ("Survives the boss's Fire hit", 0.3, None)]
    assert o.escalate({}) is True
    # every short requirement's multiplier rises (so the search's escalation step still restarts its moves for a floor)
    assert o.multipliers == {"Spirit": obj.ESCALATION, "Life": obj.ESCALATION,
                             "Survives the boss's Fire hit": obj.ESCALATION}
    assert o._weight([("Spirit", 0.1, True)]) == pytest.approx(obj.HARD_WEIGHT * obj.ESCALATION * 0.1 + obj.HARD_OFFSET)
    # ... but a floor's price stays its curve
    assert o._weight([("Life", 0.1, False)]) == pytest.approx(grade_cost(0.1))
    for _ in range(5):
        o.escalate({})
    assert max(o.multipliers.values()) == obj.MAX_MULTIPLIER and o.escalate({}) is False  # (capped as before)


def test_graded_floors_carry_no_flat_offset(graded):
    o = bare()
    assert o._weight([]) == 0.0
    assert o._weight([("Fire resistance", 0.001, False)]) == pytest.approx(grade_cost(0.001))
    assert o._weight([("Fire resistance", 0.001, False), ("Survives the boss's Fire hit", 0.05, None)]) == pytest.approx(
        grade_cost(0.001) + obj.gentle_cost(0.05))
    assert obj.soft_cost([{"label": "s", "amount": 0.05, "hard": None}]) == pytest.approx(obj.gentle_cost(0.05))


def test_a_percent_floor_counts_its_gap_in_points(graded, monkeypatch):
    # 2 points short of a 25% movement speed floor read as 2 of 75 (2.7%), not 8% of 25
    o = bare([Penalty("Movement speed (% increased)", "MovementSpeedIncrease", 25.0)])
    found = dict((label, amount) for label, amount, _ in o._deficits({"MovementSpeedIncrease": 23.0}))
    assert found["Movement speed (% increased)"] == pytest.approx(2 / 75)
    monkeypatch.delenv(GRADED_SWITCH)
    found = dict((label, amount) for label, amount, _ in o._deficits({"MovementSpeedIncrease": 23.0}))
    assert found["Movement speed (% increased)"] == pytest.approx(2 / 25)  # (off: as today)
    life = bare([Penalty("Life", "Life", 5000.0)])
    assert dict((l, a) for l, a, _ in life._deficits({"Life": 4000.0}))["Life"] == pytest.approx(0.2)


def test_a_gap_within_the_tolerance_is_no_shortfall_when_graded(graded, monkeypatch):
    from builder.search.objective import GRADE_TOLERANCE, deficit_shortfall, shortfall

    small = [{"label": "Fire resistance", "amount": 0.02, "hard": False}]
    large = [{"label": "Life", "amount": 0.2, "hard": False}]
    limit = [{"label": "Spirit", "amount": 0.01, "hard": True}]
    soft = [{"label": "Survives the boss's Fire hit", "amount": 0.5, "hard": None}]
    assert GRADE_TOLERANCE == pytest.approx(0.025)
    assert shortfall(small) == 0.0  # (keep_feasible never undoes a trade for "a couple of points")
    assert shortfall(large) == pytest.approx(0.2 - GRADE_TOLERANCE)
    assert shortfall(limit) == pytest.approx(0.1) and shortfall(soft) == 0.0
    assert deficit_shortfall([("Life", 0.2, False), ("Spirit", 0.01, True)]) == pytest.approx(0.175 + 0.1)
    monkeypatch.delenv(GRADED_SWITCH)
    assert shortfall(small) == pytest.approx(0.02)  # (off: as today)
    assert deficit_shortfall([("Life", 0.2, False), ("Spirit", 0.01, True), ("s", 0.5, None)]) == pytest.approx(0.3)


def test_the_default_pinnacle_floor_is_priced_gently_dps_first(graded):
    """THE USER (30 Nov ~15:02, "Gentler: DPS first"): the DEFAULT survive floor (soft) costs GENTLE_WEIGHT x its gap,
    not the asked-for floors' steep curve. MECHC77's Rite of Restoration on ea626b4bac narrowed the soft Physical max hit
    15.3% -> 12.2% for -8% DPS: kept today (6 x 0.031 = 0.186 > 0.077) and under the strict curve, dropped gently."""
    from builder.search.objective import GENTLE_WEIGHT, gentle_cost

    assert GENTLE_WEIGHT == 1.0
    rite = gentle_cost(0.153) - gentle_cost(0.122)
    assert rite < math.log(1 / 0.919)  # (Rite dropped: DPS first)
    assert grade_cost(0.153) - grade_cost(0.122) > math.log(1 / 0.919)  # (an asked-for floor would keep it)
    assert gentle_cost(0.02) > math.log(1.01)  # (a defence costing 1% DPS for 2 points is still taken)
    soft = "Survives the boss's Physical hit"
    o = bare()
    assert o._weight([(soft, 0.5, None)]) == pytest.approx(0.5)
    with_rite = {"dps": 412_324, "deficits": [{"label": soft, "amount": 0.122, "hard": None}]}
    without = {"dps": 448_793, "deficits": [{"label": soft, "amount": 0.153, "hard": None}]}
    assert rank_key(without) < rank_key(with_rite)
    asked = {"dps": 448_793, "deficits": [{"label": "Physical max hit", "amount": 0.153, "hard": False}]}
    asked_rite = {"dps": 412_324, "deficits": [{"label": "Physical max hit", "amount": 0.122, "hard": False}]}
    assert rank_key(asked_rite) < rank_key(asked)


def test_far_from_a_floor_the_search_pays_no_more_than_today(graded, monkeypatch):
    """(SEARCHB17) In the search (the score, the play choices) a request floor far short costs at most today's escalated
    price, so a support that costs a sliver of a floor 50% short isn't undone for hundreds of log-DPS units; near the
    floor (the trades THE USER priced) and in the results' ranking the curve is untouched."""
    from builder.search.objective import GRADED_CAP_SWITCH, search_floor_cost

    o = bare()
    far = obj.FLOOR_OFFSET + obj.FLOOR_WEIGHT * 0.5
    assert o._weight([("Life", 0.5, False)]) == pytest.approx(far) and far < grade_cost(0.5)
    o.multipliers["Life"] = obj.ESCALATION  # (the escalation still raises the far price)
    assert o._weight([("Life", 0.5, False)]) == pytest.approx(obj.FLOOR_OFFSET + obj.FLOOR_WEIGHT * obj.ESCALATION * 0.5)
    for gap in (0.001, 0.025, 0.05, 0.10, 0.14):  # (the curve itself wherever a trade is ever taken)
        assert search_floor_cost(gap, False) == pytest.approx(grade_cost(gap))
    assert search_floor_cost(0.5, None) == pytest.approx(obj.gentle_cost(0.5))  # (soft: gentle, below the cap)
    assert math.exp(search_floor_cost(0.15, False)) > 45  # (where the cap starts, both prices are past x45 DPS)
    # the results keep the pure curve: 20% short never outranks a build that meets the floor
    tanky = {"dps": 100_000, "deficits": []}
    short = {"dps": 1e8, "deficits": [{"label": "Life", "amount": 0.2, "hard": False}]}
    assert rank_key(tanky) < rank_key(short)
    monkeypatch.setenv(GRADED_CAP_SWITCH, "0")  # (v2's uncapped in-search price, the A/B arm)
    assert o._weight([("Life", 0.5, False)]) == pytest.approx(grade_cost(0.5))
