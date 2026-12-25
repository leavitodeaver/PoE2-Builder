"""(MISSING6, U104) Balanced searches see both halves (builder/search/both_halves.py): the boss's numbers and the map's side by
side, each with its own state, neither leaking into the other. Pure: a made-up build whose numbers differ on the two sides."""
from __future__ import annotations

import copy
import json
import math
import types

import pytest

from builder.request.schema import BuildRequest
from builder.search import both_halves, inner, state
from builder.search.both_halves import BOSS, MAP
from builder.search.objective import Objective
from builder.search.state import Build

# A gem's factors: (boss DPS, map DPS, map clear). The clear score beside the boss follows the boss DPS alone
GEMS = {"Boss Mark": (1.20, 1.0, 1.0), "Map Mark": (0.99, 1.0, 1.5), "Boss Seller": (0.5, 1.1, 1.1), "Both": (1.1, 1.1, 1.1)}


class ToyBuild(Build):
    """The real snapshot / restore on a PoB of a few lines: gems, the configuration and the enemy resetConfig sets."""

    def __init__(self, ctx, objective):
        super().__init__(None, ctx, objective)
        self.gems: list[str] = []  # (what the XML holds)
        self.config: dict = {"questX": "None"}
        self.calls: list[str] = []
        self.log: list[tuple] = []

    # (the toy's own fields are the stand-in's PoB, not values a model carries)
    OWN_FIELDS = Build.OWN_FIELDS | {"gems", "config", "calls", "log"}

    def call(self, method, **kwargs):
        self.calls.append(method)
        if method == "exportXml":
            return {"xml": json.dumps([self.gems, self.config])}
        if method == "loadXml":
            self.gems, self.config = json.loads(kwargs["xml"])
        elif method == "resetConfig":
            self.config = {**{k: v for k, v in self.config.items() if k.startswith("quest")}, **kwargs.get("boss", {})}
        elif method == "setConfig":
            for k, v in kwargs["vars"].items():
                self.config.pop(k, None) if v in (False, "nil") else self.config.__setitem__(k, v)
        return {"input": dict(self.config)}

    def refresh(self):
        self.tick()
        on_map = self.config.get("enemyIsBoss") == "None"
        dps, clear = 1000.0, (4000.0 if on_map else 0.0)
        for name in self.gems:
            boss, there, clears = GEMS[name]
            dps, clear = dps * (there if on_map else boss), clear * clears
        dps *= 2.0 if on_map else 1.0  # (a map monster's Armour and resistances are lower)
        dps *= 1.0 + float(self.config.get("conditionPressed") or 0)
        self.stats = {"dps": dps, "clear": clear if on_map else dps * 3.0, "short": float("Boss Seller" in self.gems)}
        self.score = self.objective.score(self.stats)
        self.log.append((self.enemy_side, self.ctx.request.objective, self.ctx.request.boss, dict(self.boss_stats)))
        return self.score


class ToyObjective:
    goal, half, involvement, fields = "balanced", None, None, []
    penalty_each = 0.0
    value, score = Objective.value, Objective.score

    def __init__(self, goal="balanced"):
        self.goal, self.half = goal, None

    def dps(self, stats):
        return stats["dps"]

    def clear(self, stats):
        return {"score": stats["clear"], "damage": stats["dps"]}

    def penalty(self, stats):
        return self.penalty_each * stats["short"]


class ToySearch:
    def __init__(self, goal="balanced", boss=None):
        self.ctx = types.SimpleNamespace(request=BuildRequest(objective="balanced", boss=boss, level=90))
        self.build = ToyBuild(self.ctx, ToyObjective(goal))
        self.assumptions = types.SimpleNamespace(minion_cache=(None, {}), monster_short={})
        self.tree = types.SimpleNamespace(candidates={"kept": 1}, round=0)
        self.press = {"Spark": 1.0}
        self.halves = None
        self.weighs = 0
        self.build.snapshot_state = (self._scoring_state, self._put_scoring_state)
        self.build.call("resetConfig", **inner.boss_config(self.ctx.request) or {"boss": {"enemyFireResist": 45}})
        self.build.boss_stats = inner.boss_stats(self.ctx.request)
        self.build.refresh()

    def _scoring_state(self):
        return copy.deepcopy({"play": self.press, "extra_groups": list(self.build.gems)})

    def _put_scoring_state(self, saved):
        self.press = copy.deepcopy(saved["play"])

    def resolve(self):
        self.build.refresh()
        return False

    def weigh_life(self):
        pass

    def weigh_uptimes(self):
        self.weighs += 1

    def put(self, *gems):
        self.build.gems = list(gems)
        self.build.refresh()


@pytest.fixture(autouse=True)
def switched_on(monkeypatch):
    monkeypatch.setattr(both_halves, "ON", True)
    monkeypatch.setattr(state, "CARRY", True)


def begin(first=BOSS, passes=True, **kw):
    search = ToySearch(**kw)
    halves = both_halves.begin(search, first, passes)
    return search, search.build, halves


def true(dps, clear, penalty=0.0):
    return math.log1p(math.sqrt(dps * clear)) - penalty


def test_switched_off_nothing_changes(monkeypatch):
    monkeypatch.setattr(both_halves, "ON", False)
    search = ToySearch()
    assert both_halves.begin(search, BOSS) is None and search.halves is None
    snap = search.build.snapshot()
    assert "side" not in snap and "half" not in snap
    search.build.restore(snap)
    assert search.build.objective.half is None and search.build.enemy_side is None
    assert search.build.score == pytest.approx(true(1000.0, 3000.0))  # (both halves from the boss's state, as before)


def test_other_goals_are_left_alone():
    for goal in ("boss", "mapping"):
        assert not both_halves.on(BuildRequest(objective=goal, level=90))
    assert both_halves.on(BuildRequest(objective="balanced", level=90))
    # a balanced run's boss-DPS line: its map side is read at its end, its passes and its score are as they were
    search, build, halves = begin(MAP, goal="boss")
    halves.before_pass()
    assert halves.now is None and build.enemy_side == BOSS and halves.after_pass(True) is True
    search.put("Boss Mark")
    assert halves.after_step("marks", 100.0, 5, True) is False
    halves.finish()
    assert halves.now["clear"] == pytest.approx(4000.0) and build.score == pytest.approx(math.log1p(1200.0))


def test_each_half_comes_from_its_own_side_and_the_build_is_put_back():
    search, build, halves = begin(boss="The Bodach")
    given, config, facts = search.ctx.request, dict(build.config), dict(build.boss_stats)
    build.log.clear()
    halves.start()
    assert halves.now["dps"] == pytest.approx(1000.0) and halves.now["clear"] == pytest.approx(4000.0)
    assert halves.now["boss_clear"] == pytest.approx(3000.0) and halves.now["map_dps"] == pytest.approx(2000.0)
    assert build.score == pytest.approx(true(1000.0, 4000.0)) == pytest.approx(halves.now["score"])
    assert search.ctx.request is given and build.config == config and build.boss_stats == facts and build.enemy_side == BOSS
    assert both_halves.OWN_REQUEST not in vars(search.ctx)
    on_map = [row for row in build.log if row[0] == MAP]
    # nothing on the map side still names the boss: not the request, not the build
    assert on_map and all(goal == "mapping" and boss is None and "_boss" not in stats and stats["_mapping_level"] == 80.0
                          for _, goal, boss, stats in on_map)


def test_a_try_costs_one_calculation_and_reads_the_other_side_through_the_ratio():
    search, build, halves = begin()
    halves.start()
    calls = len(build.calls)
    case = {"dps": 1100.0, "clear": 3300.0, "short": 0.0}
    assert build.objective.score(case) == pytest.approx(true(1100.0, 4400.0))
    assert len(build.calls) == calls
    halves._go(MAP)
    case = {"dps": 2200.0, "clear": 4400.0, "short": 0.0}  # (the same try on the map side: the same true score)
    assert build.objective.score(case) == pytest.approx(true(1100.0, 4400.0))


def test_a_boss_pass_cannot_throw_out_what_pays_on_maps():
    search, build, halves = begin(BOSS)
    search.put("Map Mark")
    halves.before_pass()
    held = halves.now["score"]
    search.put()  # (beside the boss the build scores higher without it)
    assert build.score > held
    assert halves.after_step("marks", 1000.0, 3, True) is True
    assert build.gems == ["Map Mark"] and build.score == pytest.approx(held) and halves.undone[0]["steps"] == ["marks"]


def test_a_map_pass_cannot_sell_the_boss_dps_and_finds_what_pays_on_maps():
    search, build, halves = begin(MAP)
    halves.before_pass()
    assert build.enemy_side == MAP
    before = build.score
    search.put("Boss Seller")
    assert build.score > before  # (on the map alone it looks good)
    assert halves.after_step("gear", 1000.0, 3, True) is True and build.gems == [] and build.enemy_side == MAP
    search.put("Map Mark")
    assert halves.after_step("marks", 1000.0, 3, True) is False
    assert halves.after_pass() is True
    assert build.gems == ["Map Mark"] and build.enemy_side == BOSS
    assert build.score == pytest.approx(true(990.0, 6000.0))


def test_the_requirements_are_read_beside_the_boss():
    search, build, halves = begin(MAP)
    ToyObjective.penalty_each = 5.0
    try:
        halves.before_pass()
        search.put("Boss Seller")
        halves.after_step("gear", 1000.0, 1, True)
        assert halves.undone[0]["to"] == pytest.approx(true(500.0, 4400.0, 5.0), abs=1e-3)
    finally:
        ToyObjective.penalty_each = 0.0


def test_a_snapshot_goes_back_to_its_own_side():
    search, build, halves = begin()
    halves.start()
    beside = build.snapshot()
    halves._go(MAP)
    there = build.snapshot()
    assert (beside["side"], there["side"]) == (BOSS, MAP) and there["half"] != beside["half"]
    build.restore(beside)
    assert build.enemy_side == BOSS and search.ctx.request.objective == "balanced" and build.stats["dps"] == 1000.0
    build.restore(there)
    assert build.enemy_side == MAP and search.ctx.request.objective == "mapping" and build.stats["dps"] == 2000.0
    assert halves.snap_score(beside) == pytest.approx(halves.snap_score(there)) == pytest.approx(true(1000.0, 4000.0))
    assert build.objective.half == there["half"]


def test_each_side_keeps_its_own_play_and_shares_the_builds_choices():
    search, build, halves = begin()
    halves.start()
    halves._go(MAP)
    search.press = {"Spark": 0.2}  # (chosen on the map)
    build.call("setConfig", vars={"conditionPressed": 0.5, "questX": "Venom Draught"})
    search.assumptions.monster_short["a"] = 1
    halves._go(BOSS)
    assert search.press == {"Spark": 1.0} and "conditionPressed" not in build.config
    assert build.config["questX"] == "Venom Draught"  # (a reward is the character's, on both sides)
    assert search.assumptions.monster_short == {}
    halves._go(MAP)
    assert search.press == {"Spark": 0.2} and build.config["conditionPressed"] == 0.5
    assert search.assumptions.monster_short == {"a": 1}
    assert search.tree.candidates == {} and search.tree.round == 3


def test_the_enemys_own_inputs_never_cross():
    search, build, halves = begin()
    halves.start()
    assert build.config.get("enemyIsBoss") != "None" and "enemyArmour" not in build.config
    build.call("setConfig", vars={"enemyFireResist": 10, "conditionPressed": 0.1})  # (a model moved the boss's resistance)
    halves._go(MAP)
    assert build.config["enemyFireResist"] == 24.93 and build.config["enemyArmour"] == 5644


def test_readings_wait_until_the_steps_have_paid_for_them():
    search, build, halves = begin()
    halves.before_pass()
    halves.cost, reads = 1.0, halves.reads
    search.put("Both")
    assert halves.after_step("supports", 5.0, 1, True) is False and halves.reads == reads  # (5% of 5 s is no reading)
    assert halves.after_step("tree", 5.0, 1, False) is False and halves.reads == reads
    assert halves.after_step("jewels", 10.0, 1, True) is False and halves.reads == reads + 1  # (20 s of steps pay for it)
    assert halves.since == [] and halves.owed == 0.0
    halves.after_step("tree", 99.0, 1, False)
    assert halves.reads == reads + 1  # (nothing changed: nothing to read)


def test_the_search_kicks_once_neither_side_gains():
    search, build, halves = begin(BOSS)
    halves.before_pass()
    assert halves.after_pass() is True and halves.turn == MAP  # (the boss side is done, the map side hasn't had its pass)
    halves.before_pass()
    assert build.enemy_side == MAP
    assert halves.after_pass() is False and build.enemy_side == BOSS
    halves.changed()  # (the kick)
    assert halves.now is None
    search.put("Both")
    halves.before_pass()
    assert halves.last["now"]["score"] == pytest.approx(true(1100.0, 4400.0))  # (nothing older to be held to)


def test_a_polish_that_only_guards_stays_beside_the_boss():
    search, build, halves = begin(BOSS, passes=False)
    for _ in range(2):
        halves.before_pass()
        assert build.enemy_side == BOSS
        assert halves.after_pass() is False


def test_a_stop_or_a_cancel_never_lands_inside_a_crossing():
    search, build, halves = begin()

    def report(_):
        raise AssertionError("reported inside a crossing")

    build.stop_at, build.report = 0.0, report  # (due long ago)
    halves.measure()
    assert build.stop_at == 0.0 and build.report is report and build.enemy_side == BOSS
    with pytest.raises(state.OutOfTime):
        build.refresh()


def test_a_task_cut_on_the_map_side_leaves_no_map_request_behind():
    search, build, halves = begin()
    given = search.ctx.request
    halves._go(MAP)
    assert search.ctx.request is not given
    both_halves.clean(search.ctx)  # (what the next task's Search does first)
    assert search.ctx.request is given
    halves.start()
    halves.close()
    assert build.enemy_side == BOSS and search.ctx.request is given


def test_the_delivered_clear_is_the_map_sides():
    search, build, halves = begin(BOSS, passes=False)
    search.put("Map Mark")
    halves.start()
    snap = build.snapshot()
    search.put("Boss Mark")  # (the reload checks moved the build)
    out = halves.delivered(snap, 990.0, 1.0)
    assert out["clear"] == pytest.approx(6000.0) == pytest.approx(out["clear_estimate"]["score"])
    assert out["value"] == pytest.approx(math.sqrt(990.0 * 6000.0)) and out["halves"]["read"] == "the delivered build"
    halves.close()
    assert build.enemy_side == BOSS
    cut = halves.delivered(snap, 990.0, 5000.0, cut=True)
    assert cut["clear"] == 5000.0 and "time limit" in cut["halves"]["read"]

    def broken(*_, **__):
        raise RuntimeError("no PoB")

    build.restore = broken
    failed = halves.delivered(snap, 990.0, 5000.0)
    assert failed["clear"] == 5000.0 and "RuntimeError" in failed["halves"]["read"]


def test_a_progress_row_shows_the_boss_dps_and_the_map_clear_on_both_sides():
    search, build, halves = begin()
    halves.start()
    assert build._shown() == {"dps": pytest.approx(1000.0), "clear": pytest.approx(4000.0)}
    halves._go(MAP)
    assert build._shown() == {"dps": pytest.approx(1000.0), "clear": pytest.approx(4000.0)}
    build.objective.half = None
    assert build._shown() == {"dps": 2000.0, "clear": 4000.0}


def test_neighbouring_lines_start_on_different_sides_and_swap_each_round():
    goals = [None, "boss", None, None, "boss"]  # (run.replica_goals for five searches)
    assert both_halves.line_sides(goals, 0) == [BOSS, None, MAP, BOSS, None]
    assert both_halves.line_sides(goals, 1) == [MAP, None, BOSS, MAP, None]


def test_a_ratio_never_blinds_the_search():
    assert both_halves.ratio(300.0, 100.0) == 3.0
    assert both_halves.ratio(0.0, 100.0) == 1e-4  # (nothing clears on the map: low, not 0, so a try can still climb)
    assert both_halves.ratio(100.0, 0.0) == 1.0 and both_halves.ratio(0.0, 0.0) == 1.0
    assert both_halves.ratio(1e9, 1.0) == 1e4


def test_the_step_that_was_undone_gained_nothing():
    """inner.Search.step's answer (the pass's "improved") and its boundary after a reading undid it."""
    search, build, halves = begin(BOSS)
    search.put("Map Mark")
    halves.before_pass()
    halves.cost = 0.0
    host = types.SimpleNamespace(build=build, halves=halves, held_limits=None, timing={}, overrun={}, task_steps=0,
                                 deadline=None, boundary=None, ctx=search.ctx)
    assert inner.Search.step(host, "marks", lambda: search.put()) is False
    assert build.gems == ["Map Mark"]
    assert inner.Search.step(host, "supports", lambda: search.put("Map Mark", "Both")) is True
