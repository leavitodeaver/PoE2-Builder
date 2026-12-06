"""SEARCHB23 (the manager's 04:09 check for SEARCH65's 2.6% blind spot in SEARCH-B's paths): Gear.deltas on a flask slot
takes the slot's CURRENT item's uptime share out of the objective's factor (Gear.own_share), so re-scoring the item
already there reads the settled score exactly and a candidate isn't weighed with the old item's share. Engine-free."""
import math
from types import SimpleNamespace

import pytest

from builder.search.gear import Gear
from builder.search.inner import FLASK_VAR

ON_DPS, OFF_DPS, UP = 1000.0, 800.0, 0.5  # (the current flask: +25% DPS while up, half the fight)


CLEAR = 50.0  # (the clear score: no uptime factor in it, as Objective.clear)


class Objective:
    uptime_factor = 1.0
    goal = "boss"

    def dps(self, stats):
        return stats["dps"] * self.uptime_factor

    def clear(self, stats):
        return {"score": CLEAR}

    def value(self, stats):  # (objective.Objective.value / goal_value's rule)
        from builder.search.objective import goal_value
        return self.dps(stats) if self.goal == "boss" else goal_value(self.goal, self.dps(stats), CLEAR)

    def penalty(self, stats):
        return 0.0

    def score(self, stats):
        return math.log1p(self.value(stats)) - self.penalty(stats)


def setup(groups=None, goal="boss"):
    ratio = OFF_DPS / ON_DPS
    objective = Objective()
    objective.goal = goal
    share = UP + (1.0 - UP) * ratio
    objective.uptime_factor = share * (groups or 1.0)  # (weigh_uptimes: this slot's share, the only part-time effect)
    current = SimpleNamespace(name="Cur Flask", raw="cur")
    search = SimpleNamespace(uptime_cache={f"{FLASK_VAR}Flask 2:Cur Flask": (ratio, {})},
                             uptime_groups={frozenset({f"{FLASK_VAR}Flask 2:Cur Flask"}): groups} if groups else {},
                             resolve=lambda: None)

    class Build:
        equipped = {"Flask 2": current}

        def item_deltas(self, cases):
            dps = {"cur": ON_DPS, "better": 1100.0, "plain": 900.0}
            return [(objective.score(s), s) for c in cases
                    for s in [{"dps": dps[c["raw"]] if c.get("active", True) else OFF_DPS}]]

    Build.objective = objective
    gear = object.__new__(Gear)
    gear.build = Build()
    gear.resolve = SimpleNamespace(__self__=search)  # (a bound method's __self__, as Search.resolve gives)
    gear.flask_info = lambda raws: [{} for _ in raws]
    gear.recovery_stats = lambda replace=None, raws=None: {}
    gear.share = lambda slot, info, raw: {"cur": UP, "better": UP, "plain": 1.0}[raw]
    settled = objective.score({"dps": ON_DPS})
    return gear, settled


def test_the_current_flask_rescored_reads_the_settled_score():
    gear, settled = setup()
    (cur, _), = gear.deltas("Flask 2", ["cur"])
    assert cur == pytest.approx(settled, abs=1e-12)


def test_a_candidate_is_weighed_without_the_old_items_share():
    gear, _ = setup()
    better, plain = gear.deltas("Flask 2", ["better", "plain"])
    assert better[0] == pytest.approx(math.log1p(UP * 1100.0 + (1 - UP) * OFF_DPS))  # (its own share only)
    assert plain[0] == pytest.approx(math.log1p(900.0))  # (always up: no share at all)


def test_a_group_correction_stays_so_the_current_item_still_reads_settled():
    gear, settled = setup(groups=0.97)
    (cur, _), = gear.deltas("Flask 2", ["cur"])
    assert cur == pytest.approx(settled, abs=1e-12)


def test_no_search_state_leaves_the_old_reading():
    gear, _ = setup()
    gear.resolve = None
    (cur, _), = gear.deltas("Flask 2", ["cur"])
    share = UP + (1 - UP) * 0.8
    assert cur == pytest.approx(math.log1p((UP * ON_DPS + (1 - UP) * OFF_DPS) * share))  # (the double count, as before)


def test_switch_off_restores_the_old_reading(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_FLASK_OWN_SHARE", "0")
    gear, settled = setup()
    (cur, _), = gear.deltas("Flask 2", ["cur"])
    assert cur < settled - 0.05


@pytest.mark.parametrize("goal", ["boss", "mapping", "balanced"])
def test_every_goal_rescores_the_current_flask_at_the_settled_score(goal):
    """AUDIT64 A64-5: only the damage term (what uptime_factor multiplies) loses the slot's share, per goal."""
    from builder.search.objective import Goal

    assert {Goal.BOSS, Goal.MAPPING, Goal.BALANCED} == {"boss", "mapping", "balanced"}
    gear, settled = setup(goal=goal)
    factor = gear.build.objective.uptime_factor
    (cur, _), = gear.deltas("Flask 2", ["cur"])
    assert cur == pytest.approx(settled, abs=1e-12)
    assert gear.build.objective.uptime_factor == factor  # (put back)


def test_mapping_candidates_carry_no_share_at_all():
    gear, settled = setup(goal="mapping")
    plain, = gear.deltas("Flask 2", ["plain"])
    assert plain[0] == pytest.approx(math.log1p(CLEAR)) == pytest.approx(settled)  # (the clear score alone)


def test_balanced_candidate_divides_only_its_dps():
    gear, _ = setup(goal="balanced")
    plain, = gear.deltas("Flask 2", ["plain"])
    assert plain[0] == pytest.approx(math.log1p(math.sqrt(900.0 * CLEAR)))
