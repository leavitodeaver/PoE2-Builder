"""(MISSING6, U104) Balanced searches see both halves (builder/search/both_halves.py): the boss's numbers and the map's side by
side, each with its own state, neither leaking into the other. Pure: a made-up build whose numbers differ on the two sides."""
from __future__ import annotations

import copy
import json
import math
import pickle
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
        self.stat_set = 1  # (the main skill's calculated set, in the XML too; 2: a wide one, better on a map)
        self.config: dict = {"questX": "None"}
        self.calls: list[str] = []
        self.log: list[tuple] = []

    # (the toy's own fields are the stand-in's PoB, not values a model carries)
    OWN_FIELDS = Build.OWN_FIELDS | {"gems", "stat_set", "config", "calls", "log"}

    def main_group(self):
        return {"index": 1, "mainActiveSkill": 1, "skills": [{"name": "Spark", "part": None, "statSet": self.stat_set}]}

    def set_group(self, index, mainActiveSkill, skillPart, statSet):
        self.stat_set = statSet
        self.refresh()

    def call(self, method, **kwargs):
        self.calls.append(method)
        if method == "exportXml":
            return {"xml": json.dumps([self.gems, self.config, self.stat_set])}
        if method == "loadXml":
            self.gems, self.config, self.stat_set = json.loads(kwargs["xml"])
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
        if self.stat_set == 2:
            dps, clear = dps * 0.5, clear * 1.25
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
        self.press, self.mods, self.groups = {"Spark": 1.0}, ["the boss's"], []
        self.halves = None
        self.weighs = self.settles = self.resolves = 0
        self.best_set = {BOSS: 1, MAP: 1}
        self.build.snapshot_state = (self._scoring_state, self._put_scoring_state)
        self.build.call("resetConfig", **inner.boss_config(self.ctx.request) or {"boss": {"enemyFireResist": 45}})
        self.build.boss_stats = inner.boss_stats(self.ctx.request)
        self.build.refresh()

    def _scoring_state(self):
        return copy.deepcopy({"play": self.press, "assumptions": {"mods": self.mods, "extra_groups": self.build.gems}})

    def _put_scoring_state(self, saved):
        self.press, self.mods = copy.deepcopy(saved["play"]), list(saved["assumptions"]["mods"])
        self.groups = list(saved["assumptions"]["extra_groups"])

    def settle(self):
        self.settles += 1
        self.build.refresh()
        return True

    def resolve(self):  # (it chooses the calculated set again, as Gems.choose_active_skill)
        self.resolves += 1
        self.build.stat_set = self.best_set[self.build.enemy_side or BOSS]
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


def test_each_side_keeps_its_own_calculated_set():
    """The set PoB calculates sits in the XML the sides share: a reading that took the other side's would sell the map short."""
    search, build, halves = begin()
    search.best_set = {BOSS: 1, MAP: 2}
    halves.start()
    assert halves.now["dps"] == pytest.approx(1000.0) and halves.now["clear"] == pytest.approx(5000.0) and build.stat_set == 1
    halves.measure()
    assert halves.now["clear"] == pytest.approx(5000.0) and build.stat_set == 1
    halves._go(MAP)
    assert build.stat_set == 2
    halves._go(BOSS)
    assert build.stat_set == 1 and build.stats["dps"] == pytest.approx(1000.0)


def test_a_better_state_put_back_at_the_end_is_the_one_the_result_reads():
    search, build, halves = begin()
    search.put("Both")
    older = build.snapshot()
    search.put()
    halves.start()
    build.restore(older)  # (Search.run's best-of, or keep_feasible, after the last reading)
    halves.finish()
    assert halves.now["dps"] == pytest.approx(1100.0) and halves.now["clear"] == pytest.approx(4400.0)
    assert build.score == pytest.approx(true(1100.0, 4400.0))
    reads = halves.reads
    halves.finish()
    assert halves.reads == reads  # (the same build: known already)


def test_a_floors_new_weighing_at_the_end_costs_no_second_reading(monkeypatch):
    """Search.run weighs the found build's part-time effects again before it is held to its floor: the build is the one
    that was read, so only its own side's numbers move. A build that did change is read again."""
    monkeypatch.setattr(both_halves, "build_shape", lambda build: tuple(build.gems))
    search, build, halves = begin()
    halves.start()
    build.call("setConfig", vars={"conditionPressed": -0.2})  # (the weighing: an effect up for less of the time)
    build.refresh()
    reads, calls = halves.reads, build.calls.count("resetConfig")
    halves.finish()
    assert halves.reads == reads and build.calls.count("resetConfig") == calls and build.enemy_side == BOSS
    assert halves.now["dps"] == pytest.approx(800.0) and halves.now["clear"] == pytest.approx(4000.0)
    assert build.score == pytest.approx(true(800.0, 4000.0))
    search.put("Both")
    halves.finish()
    assert halves.reads == reads + 1 and halves.now["clear"] == pytest.approx(4400.0)


def test_what_tells_that_a_build_changed():
    xml = '<PoB><Build level="90"><PlayerStat stat="DPS" value="1"/></Build><Tree activeSpec="1"><Spec nodes="1,2"/></Tree><Skills><Skill/></Skills>'
    build = types.SimpleNamespace(coins=[], text=xml + '<Items><Item id="1"/></Items><Config><Input name="a"/></Config></PoB>')
    build.call = lambda method: {"xml": build.text}
    before = both_halves.build_shape(build)
    build.text = build.text.replace('value="1"', 'value="2"').replace('name="a"', 'name="b"')
    assert both_halves.build_shape(build) == before  # (its numbers and its side's choices)
    for old, new in (("1,2", "1,2,3"), ("<Skill/>", "<Skill/><Skill/>"), ('id="1"', 'id="2"')):
        kept, build.text = build.text, build.text.replace(old, new)
        assert both_halves.build_shape(build) != before
        build.text = kept
    build.coins = [{"name": "a coin"}]
    assert both_halves.build_shape(build) != before


def test_a_side_starts_from_its_own_models_and_the_builds_groups():
    search, build, halves = begin()
    halves._go(MAP)
    search.mods = ["the map's"]
    halves._go(BOSS)
    assert search.mods == ["the boss's"]
    search.put("Both")
    halves._go(MAP)
    assert search.mods == ["the map's"] and search.groups == ["Both"]  # (the groups are the build's, as they are now)


def test_what_the_models_leave_on_the_build_is_a_sides_own():
    """Build.carried (kills, trigger rates, about 300): a look at the map side began with the boss side's, and settled
    again to where it had been."""
    search, build, halves = begin()
    halves._go(MAP)
    build.kills, build.recovery_sources, build.capped_flasks = {"a second": 2.0}, {"LifeLeech": 9.0}, {}
    halves._go(BOSS)
    build.kills, build.boss_only, build.recovery_sources, build.capped_flasks = {"a second": 0.1}, 1, {"LifeLeech": 1.0}, {"Flask 1": "x"}
    halves._go(MAP)
    assert build.kills == {"a second": 2.0} and build.recovery_sources == {"LifeLeech": 9.0} and not hasattr(build, "boss_only")
    assert build.capped_flasks == {"Flask 1": "x"}  # (the build's own: as it is now)
    halves._go(BOSS)
    assert build.kills == {"a second": 0.1} and build.boss_only == 1 and build.recovery_sources == {"LifeLeech": 1.0}


def test_the_map_sides_whole_state_goes_to_the_lines_next_task(monkeypatch):
    from builder.search import play_state

    monkeypatch.setattr(play_state, "read", lambda search: {"press": dict(search.press)})
    search, build, halves = begin(MAP)
    search.conditions = types.SimpleNamespace()
    halves.before_pass()
    search.mods, search.press = ["the map's"], {"Spark": 0.2}
    build.kills, build.shares = types.MappingProxyType({"a second": 2.0}), lambda: "this search's"
    build.call("setConfig", vars={"conditionPressed": 0.5})
    halves.home()
    handed = pickle.loads(pickle.dumps(halves.carried()))
    later, next_build, going = begin(MAP)
    next_build.kills, next_build.shares = {"a second": 0.1}, lambda: "the next one's"
    going.resume(handed)
    going._go(MAP)
    assert later.mods == ["the map's"] and later.press == {"Spark": 0.2} and next_build.config["conditionPressed"] == 0.5
    assert next_build.kills == {"a second": 2.0} and next_build.shares() == "the next one's"  # (a hook can't cross)
    assert (later.resolves, later.settles) == (0, 1)
    # a task that never looked at the map hands on what it was given
    third = begin()[2]
    third.resume(handed)
    assert third.carried()["map"]["own"] == handed["map"]["own"]


def test_the_map_side_leaves_the_floors_alone():
    search, build, halves = begin(MAP)
    held, real = [], search.settle
    search.resolve = search.settle = lambda: (held.append((build.enemy_side, bool(getattr(search, "floors_held", False)))), real())[1]
    halves.start()
    halves._go(MAP)
    halves.measure()
    order = [row for i, row in enumerate(held) if i == 0 or held[i - 1] != row]
    assert order == [(MAP, True), (BOSS, False)] and search.floors_held is True
    halves.home()
    assert search.floors_held is False  # (whichever way the search leaves the map side: Build.restore enters too)


def test_a_step_the_deadline_stopped_still_counts_as_that_sides_work():
    search, build, halves = begin(MAP)
    halves.before_pass()
    halves.before_step("jewels")
    build.evals += 40  # (then OutOfTime: after_step is never reached)
    halves.home()
    assert halves.report()["sides"][MAP]["evals"] == 40 and halves.report()["sides"][BOSS]["evals"] == 0
    halves.before_step("tree")
    build.evals += 5
    halves.after_step("tree", 1.0, 5, False)
    halves.home()
    assert halves.report()["sides"][BOSS]["evals"] == 5


@pytest.mark.parametrize("on, limit", [(True, False), (False, False), (True, True)])
def test_a_one_part_search_finds_what_pays_on_maps_too(monkeypatch, on, limit):
    """focus.run_focus: its passes take turns on the sides, and it ends beside the boss. `limit`: the map pass's find breaks
    a limit of the game, so the pass is undone, and the build is still left beside the boss."""
    from builder import clock
    from builder.search import focus

    monkeypatch.setattr(both_halves, "ON", on)
    search = ToySearch()
    build, halves = search.build, both_halves.begin(search, BOSS)

    def marks():  # (keeps a gem that raises the score)
        for gem in ("Boss Mark", "Map Mark"):
            before = build.snapshot()
            if gem not in build.gems:
                search.put(*build.gems, gem)
                if build.score <= before["score"]:
                    build.restore(before)

    def step(phase, fn):
        before = build.score
        fn()
        if halves is not None and halves.after_step(phase, 1.0, 2, build.score != before):
            return False
        return build.score > before + 1e-6

    search.step, search.shortfall, search.current_step = step, lambda stats: 0.0, None
    monkeypatch.setattr(focus, "focus_steps", lambda *_: [("marks", marks, ())])
    monkeypatch.setattr(focus, "fingerprint", lambda *_: {})
    monkeypatch.setattr(focus, "held_changes", lambda *_: [])
    monkeypatch.setattr(focus, "game_limits_short", lambda *_: {"Spirit"} if limit and "Map Mark" in build.gems else set())
    report = focus.run_focus(search, {"kind": "slot", "slot": "Gloves"}, clock.now() + 60.0)
    assert build.gems == (["Boss Mark", "Map Mark"] if on and not limit else ["Boss Mark"])
    if limit:
        assert report["broke"] == ["Spirit"] and build.enemy_side == BOSS
        return
    assert report["converged"]
    if on:
        assert build.enemy_side == BOSS and halves.now["clear"] == pytest.approx(6000.0)


def test_a_known_side_is_read_with_one_settle():
    search, build, halves = begin()
    halves.start()
    assert (search.settles, search.resolves, search.weighs) == (0, 1, 0)  # (first there: its calculated skill chosen)
    halves.measure()
    assert (search.settles, search.resolves, search.weighs) == (1, 1, 0)  # (the numbers stood still at once)
    halves.delivered(build.snapshot(), 1000.0, 1.0)
    assert search.weighs == 1  # (the finished build's own reading is the weighed one)


def test_a_weighing_moves_its_own_sides_numbers_and_undoes_nothing():
    search, build, halves = begin(MAP)
    halves.before_pass()
    halves.cost, reads, before = 0.0, halves.reads, dict(halves.now)
    build.call("setConfig", vars={"conditionPressed": -0.2})  # (an effect turned out to be up for less of the time)
    build.refresh()
    build.stats["clear"] = 3000.0
    halves.before_step("conditions")
    assert halves.after_step("conditions", 5.0, 4, True) is False and halves.reads == reads and not halves.undone
    assert halves.now["clear"] == 3000.0 and halves.now["dps"] == before["dps"]
    assert halves.last["now"] is halves.now and build.score == pytest.approx(true(1000.0, 3000.0))
    assert halves.pass_score == pytest.approx(halves.now["score"])  # (the pass isn't said to have lost by it)


def test_what_ran_before_a_weighing_is_judged_first():
    search, build, halves = begin(MAP)
    halves.before_pass()
    halves.cost = 1e9  # (no reading is due yet)
    search.put("Boss Seller")
    assert halves.after_step("gear", 5.0, 1, True) is False
    halves.before_step("supports")
    assert build.gems == ["Boss Seller"]
    halves.before_step("conditions")
    assert build.gems == [] and halves.undone[0]["steps"] == ["gear"]


def test_small_falls_are_kept_but_add_up(monkeypatch):
    monkeypatch.setitem(GEMS, "Hair", (0.997, 1.0, 1.0))  # (0.15% of the score each)
    search, build, halves = begin(MAP)
    halves.before_pass()
    halves.cost = 0.0
    search.put("Hair")
    assert halves.after_step("tree", 5.0, 1, True) is False and build.gems == ["Hair"] and halves.since == ["tree"]
    search.put("Hair", "Hair")
    assert halves.after_step("jewels", 5.0, 1, True) is True and build.gems == []
    assert halves.undone[0]["steps"] == ["tree", "jewels"]


def test_a_lines_next_task_starts_from_the_last_ones_reading():
    search, build, halves = begin()
    halves.start()
    handed = pickle.loads(pickle.dumps(halves.carried()))  # (it crosses to a worker)
    assert handed["now"]["clear"] == pytest.approx(4000.0)
    later, next_build, going = begin()
    going.resume(handed)
    going.start()
    assert going.reads == 0 and next_build.score == pytest.approx(true(1000.0, 4000.0))
    # another build by now (the coarse pass filled it): read again
    later, next_build, going = begin()
    going.resume(handed)
    later.put("Both")
    going.start()
    assert going.reads == 1 and next_build.score == pytest.approx(true(1100.0, 4400.0))


def test_the_map_sides_choices_go_to_the_lines_next_task(monkeypatch):
    from builder.search import play_state

    monkeypatch.setattr(play_state, "read", lambda search: {"press": dict(search.press)})
    monkeypatch.setattr(play_state, "put", lambda search, play: search.press.update(play["press"]))
    search, build, halves = begin(MAP)
    search.conditions, search.best_set = types.SimpleNamespace(), {BOSS: 1, MAP: 2}
    halves.before_pass()
    search.press = {"Spark": 0.2}
    build.call("setConfig", vars={"conditionPressed": 0.5, "questX": "Venom Draught"})
    search.uptime_cache = {"conditionShocked": (0.8, {})}
    halves.home()
    assert search.press == {"Spark": 1.0}
    handed = json.loads(json.dumps({"map": {k: v for k, v in halves.carried()["map"].items() if k != "own"}}))
    later, next_build, going = begin(MAP)  # (the choices alone: its whole state is the next test's)
    going.resume(handed)
    going._go(MAP)
    assert later.press == {"Spark": 0.2} and next_build.config["conditionPressed"] == 0.5 and next_build.stat_set == 2
    assert later.uptime_cache == {"conditionShocked": (0.8, {})}
    assert next_build.config["questX"] == "None" and (later.resolves, later.settles) == (0, 1)  # (a reward is the build's own)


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
    search.build.phase = ""
    assert inner.Search.step(host, "marks", lambda: search.put()) is False
    assert build.gems == ["Map Mark"]
    assert inner.Search.step(host, "supports", lambda: search.put("Map Mark", "Both")) is True
