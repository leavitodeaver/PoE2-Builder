"""(FINALIZE4, A67-167) The finished build's gem relevel is never cut by finalize's hard end (THE USER's 4 Dec rule:
every gem at the highest level the build can pay for): past it, the main group goes first and the uptime weigh is
skipped; POE2_SEARCH_RELEVEL_ALWAYS=0 gives FINALIZE3's cut. Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import gems as gems_module
from builder.search import inner


class Now:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _search():
    calls = []
    gems = SimpleNamespace(relevel_notes=[])

    def relevel_added(every=None, main_first=False):
        calls.append(("relevel", every, main_first))
        gems.relevel_notes.append({"gem": "Arc"})
        return True
    gems.relevel_added = relevel_added
    search = SimpleNamespace(build=SimpleNamespace(score=2.0), gems=gems,
                             weigh_uptimes=lambda: calls.append(("weigh",)))
    return search, calls


def test_relevel_runs_past_the_hard_end_main_first_without_the_weigh(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    monkeypatch.setattr(inner, "RELEVEL_FINISH", True)
    monkeypatch.setattr(inner, "RELEVEL_ALWAYS", True)
    hard = inner.FinalizeClock(10.0)
    now.t = 2000.0
    search, calls = _search()
    trace = []
    inner.finish_relevel(search, hard, trace)
    assert calls == [("relevel", True, True)]
    assert hard.cuts == [] and not getattr(search.build, "unfinished", None)
    assert "raised" in trace[0][0] and "past the time limit" in trace[0][0]
    assert search.gems.relevel_notes[0]["where"] == "finish"


def test_relevel_in_time_weighs_first_in_plain_order(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    monkeypatch.setattr(inner, "RELEVEL_FINISH", True)
    search, calls = _search()
    trace = []
    inner.finish_relevel(search, inner.FinalizeClock(30.0), trace)
    assert calls == [("weigh",), ("relevel", True, False)]
    assert "past the time limit" not in trace[0][0]


def test_relevel_always_off_gives_the_old_cut(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    monkeypatch.setattr(inner, "RELEVEL_FINISH", True)
    monkeypatch.setattr(inner, "RELEVEL_ALWAYS", False)
    hard = inner.FinalizeClock(10.0)
    now.t = 2000.0
    search, calls = _search()
    trace = []
    inner.finish_relevel(search, hard, trace)
    assert calls == [] and hard.cuts == ["gem levels"]
    assert search.build.unfinished[0]["part"] == "gem levels"


def test_relevel_both_switches_off_runs_nothing(monkeypatch):
    monkeypatch.setattr(inner, "RELEVEL_FINISH", False)
    monkeypatch.setattr(gems_module, "RELEVEL_ALL", False)
    search, calls = _search()
    trace = []
    inner.finish_relevel(search, inner.FinalizeClock(None), trace)
    assert calls == [] and trace == []


def test_main_first_orders_the_main_group_first(monkeypatch):
    seen = []
    groups = [{"index": 1, "main": False, "fromItem": False, "label": "x", "gems": [{"name": "A", "support": False}]},
              {"index": 2, "main": True, "fromItem": False, "label": "y", "gems": [{"name": "B", "support": False}]}]
    g = gems_module.Gems.__new__(gems_module.Gems)
    g.build = SimpleNamespace(groups=lambda: groups)
    g.ctx = SimpleNamespace(request=SimpleNamespace(floors=SimpleNamespace(spare_spirit=0)))
    monkeypatch.setattr(gems_module.Gems, "_relevel_paid",
                        lambda self, group, raise_, floor: seen.append(group["index"]) or False)
    g.relevel_added(every=True, main_first=True)
    assert seen == [2, 1]
    seen.clear()
    g.relevel_added(every=True)
    assert seen == [1, 2]


class StaleBuild:
    """(BUILDTEST6 bt9 (c)) A build whose stats as handed over read 5,603 and whose every re-score (set_config) reads
    5,644, whatever the condition: no condition moves it."""

    def __init__(self):
        self.config, self.fresh = {}, False
        self.objective = SimpleNamespace(dps=lambda stats: stats["dps"])

    @property
    def stats(self):
        return {"dps": 5644.0 if self.fresh else 5603.0}

    def set_config(self, values):
        self.config.update(values)
        self.fresh = True

    def call(self, method, **kwargs):
        assert method == "getConfig"
        return {"input": dict(self.config)}


def _guide_rows(monkeypatch, fresh):
    from builder.search import play_guide

    monkeypatch.setenv(play_guide.FRESH_BASE_SWITCH, "1" if fresh else "0")
    from builder.search import fight_ramp

    none = lambda *a, **k: None  # noqa: E731
    empty = lambda *a, **k: []  # noqa: E731
    for name in ("seething_pause", "alignment_row", "sigil_row", "raised_row", "orb_near_row", "curse_lapse_row",
                 "last_stand_row", "boss_moving_row", "heavy_stunned_row", "consecrated_row"):
        monkeypatch.setattr(play_guide, name, none)  # (rows reading models this fake doesn't have)
    for name in ("bank_rows", "time_rows", "kept_flask_rows", "curse_zone_rows"):
        monkeypatch.setattr(play_guide, name, empty)
    monkeypatch.setattr(fight_ramp, "steady_rows", empty)
    monkeypatch.setattr(play_guide, "_own_low_readers", lambda build: set())
    active = {"conditionBeenHitRecently": {"label": "Been hit", "value": True},
              "conditionAtCloseRange": {"label": "Close range", "value": True}}
    search = SimpleNamespace(build=StaleBuild(), conditions=SimpleNamespace(active=active),
                             assumptions=SimpleNamespace(apply=lambda: False))
    return play_guide.guide(search)


def test_the_play_guide_reads_its_headline_as_the_trials_do(monkeypatch):
    rows = _guide_rows(monkeypatch, fresh=True)
    assert rows == []  # (nothing moves the build: no condition row, no restore-check row)


def test_the_play_guide_fresh_base_off_gives_the_old_drift_rows(monkeypatch):
    rows = _guide_rows(monkeypatch, fresh=False)
    labels = {r["label"] for r in rows}
    assert "(restore check)" in labels and any(r["var"] == "conditionBeenHitRecently" for r in rows)


def test_a_dot_main_is_not_relabelled_by_pobs_pooled_dot_row(monkeypatch):
    from builder.search import run as run_module

    monkeypatch.setattr(run_module, "POOLED_SPLIT", True)
    label = "Lich · Essence Drain · Wand + Focus"
    final = {"dps": 7266.0, "dps_sources": [{"name": "Full DoT DPS", "dps": 7266.0, "share": 1.0}]}
    assert run_module.damage_source(label, "Essence Drain", final) == (None, label)  # (BUILDTEST6 bt10)
    final = {"dps": 1000.0, "dps_sources": [{"name": "Full DoT DPS", "dps": 900.0, "share": 0.9},
                                            {"name": "Essence Drain", "dps": 100.0, "share": 0.1}]}
    assert run_module.damage_source(label, "Essence Drain", final) == (None, label)  # (its own hit: all its DoT split in)


def test_a_pooled_row_split_by_the_named_rows_still_relabels_a_main_that_deals_little(monkeypatch):
    from builder.search import run as run_module

    monkeypatch.setattr(run_module, "POOLED_SPLIT", True)
    final = {"dps": 1000.0, "dps_sources": [{"name": "Full DoT DPS", "dps": 500.0, "share": 0.5},
                                            {"name": "Contagion", "dps": 450.0, "share": 0.45},
                                            {"name": "Arc", "dps": 50.0, "share": 0.05}]}
    note, label = run_module.damage_source("Stormweaver · Arc", "Arc", final)
    assert label == "Stormweaver · Arc · damage mostly from Contagion (90%)"  # (never "from Full DoT DPS")
    assert "Arc (10%)" in note


def test_pooled_split_off_gives_the_old_label(monkeypatch):
    from builder.search import run as run_module

    monkeypatch.setattr(run_module, "POOLED_SPLIT", False)
    final = {"dps": 7266.0, "dps_sources": [{"name": "Full DoT DPS", "dps": 7266.0, "share": 1.0}]}
    _, label = run_module.damage_source("Lich · Essence Drain", "Essence Drain", final)
    assert label.endswith("damage mostly from Full DoT DPS (100%)")


class PressBuild:
    """A build whose score rises with Poisonburst Arrow's press rate, the named main's time falling to 0 at rate 2."""

    def __init__(self):
        self.rate = 0.0
        self.objective = SimpleNamespace(full=False, involvement=None)
        self.stats = {}

    @property
    def score(self):
        return 1.0 + self.rate

    def groups(self):
        return [{"index": 2, "fullDPS": True}]


def _press_search(monkeypatch, named):
    search = inner.Search.__new__(inner.Search)
    build = PressBuild()
    search.build = build
    search.ctx = SimpleNamespace(request=SimpleNamespace(main_skill="Plague Bearer" if named else None))
    search.press_rows = {"Poisonburst Arrow": {}}
    search.last_press_over = 0.0
    monkeypatch.setattr(inner, "press_trial_rates", lambda row, start, fed=0.0: (0.0, 1.0, 2.0))  # (ROLES4: fed)
    monkeypatch.setattr(inner, "duration_press_floor", lambda row: 0.0)

    def press(self, name, rate):
        build.rate = rate
        return build.score, 100.0 * (1 + rate)
    monkeypatch.setattr(inner.Search, "_press", press)
    share = {0.0: 0.7, 1.0: 0.3, 2.0: 0.0}
    monkeypatch.setattr(inner.Search, "ledger_note",
                        lambda self: {"shares": {"main": share[build.rate], "free": False}})
    return search, build


@pytest.fixture
def no_confirm(monkeypatch):
    """(SEARCHB48's PRESS_CONFIRM settles the pick once more; `_press_search`'s stand-in has nothing to settle)"""
    monkeypatch.setattr(inner, "PRESS_CONFIRM", False)


def test_a_press_rate_that_leaves_a_named_main_no_time_is_not_kept(monkeypatch, no_confirm):
    """(MAINRULE5, FIX FOR TRAIN188 (f)) THE USER's 19 Dec ruling (no share requirement of any kind): MAINRULE2 keeps the
    named-main press rules only under the A/B floor (POE2_SEARCH_MAIN_RULE=half|outdamage, involvement.floor_on). By
    default the best rate is kept; with the floor on, the FINALIZE4 guard holds as before (the required skill first)."""
    monkeypatch.setattr(inner, "NAMED_MAIN_TIME", True)
    monkeypatch.delenv("POE2_SEARCH_MAIN_RULE", raising=False)
    search, build = _press_search(monkeypatch, named=True)
    search._press_one("Poisonburst Arrow", {"index": 2}, 0.0)
    assert build.rate == 2.0 and "starves_main" not in search.press_rows["Poisonburst Arrow"]
    monkeypatch.setenv("POE2_SEARCH_MAIN_RULE", "half")
    search, build = _press_search(monkeypatch, named=True)
    search._press_one("Poisonburst Arrow", {"index": 2}, 0.0)
    assert build.rate == 1.0  # (2.0 scores higher but gives Plague Bearer 0% of the player's time: MODEL15's bt32)
    assert search.press_rows["Poisonburst Arrow"]["starves_main"] == [2.0]


def test_with_no_main_named_or_the_switch_off_the_best_rate_is_kept(monkeypatch, no_confirm):
    monkeypatch.setattr(inner, "NAMED_MAIN_TIME", True)
    search, build = _press_search(monkeypatch, named=False)
    search._press_one("Poisonburst Arrow", {"index": 2}, 0.0)
    assert build.rate == 2.0
    monkeypatch.setattr(inner, "NAMED_MAIN_TIME", False)
    search, build = _press_search(monkeypatch, named=True)
    search._press_one("Poisonburst Arrow", {"index": 2}, 0.0)
    assert build.rate == 2.0


def test_a_short_bare_fill_with_nothing_wearable_falls_back_to_the_rest(monkeypatch):
    """(AUDIT82 A67-166; BUILDTEST6 bt12: every base of the short list needed attributes the build lacked)"""
    from test_finalize3 import _bare_gear, _option

    from builder.search import gear

    monkeypatch.setattr(gear, "BARE_SHORT_FALLBACK", True)
    options = [_option(f"b{i}", i) for i in range(40)]
    g = _bare_gear(options)
    shortlisted = {o.name for o in gear.bare_short_list(options)}
    g.build.objective = SimpleNamespace(deficits=lambda stats: stats.get("short", []), dps=lambda stats: 0.0)
    g.deltas = lambda slot, raws: (g.scored.append(len(raws)) or [
        (1.0 + i * 0.001, {"short": [("Str", 10.0, True)]} if raw in shortlisted else {}) for i, raw in enumerate(raws)])
    out = g.bare_fill(short=True)
    assert g.scored == [gear.BARE_SHORT, 40 - gear.BARE_SHORT]  # (the short list, then the rest)
    assert g.build.equipped["Belt"] is not None and g.build.equipped["Belt"].name not in shortlisted
    assert g.bare_fallback == ["Belt"] and "short" not in out[0] and g.empty_left == {}
    monkeypatch.setattr(gear, "BARE_SHORT_FALLBACK", False)
    g2 = _bare_gear(options)
    g2.build.objective = g.build.objective
    g2.deltas = g.deltas
    g2.bare_fill(short=True)
    assert g2.build.equipped["Belt"] is None and "Belt" in g2.empty_left  # (as before: left empty, said)


class FillBuild:
    """A tree of 10 points: targets 1-6 (cost 1 each, then 7 at cost 2); target 3 makes the build worse."""

    def __init__(self):
        self.nodes, self.score, self.budget = set(), 1.0, 10

    def call(self, method, **kwargs):
        if method == "allocatedNodes":
            return {"nodes": [{"id": n} for n in self.nodes]}
        if method == "pointBudget":
            return {"passives": self.budget, "used": len(self.nodes) + (1 if 7 in self.nodes else 0)}
        raise AssertionError(method)

    def allocate(self, add=(), remove=(), attribute=None):
        self.nodes |= set(add)
        self.nodes -= set(remove)
        self.score = 1.0 + 0.1 * len(self.nodes - {3}) - (0.5 if 3 in self.nodes else 0.0)

    def worse(self, before, tolerance=None):
        return self.score < before - 1e-9


def _fill_tree():
    from builder.search import tree as tree_module

    t = tree_module.Tree.__new__(tree_module.Tree)
    t.build, t.attribute, t.round, t.enforce, t.checkpoint = FillBuild(), None, 0, None, None
    t.evaluated = []

    def frontier(limit, lines=False):
        return [tree_module.Candidate(i, (i,) if i != 7 else (7, 70)) for i in range(1, 8)
                if i not in t.build.nodes]
    t.frontier = frontier

    def evaluate(cands):
        t.evaluated.append(len(cands))
        for c in cands:
            c.value, c.stamp = (-0.5 if c.id == 3 else 0.1) / c.cost, t.round
    t.evaluate = evaluate
    t.grow = lambda deadline: False  # (the refinement: nothing more here)
    t.reclaim_rows = []
    return t


def test_quick_fill_spends_the_points_greedily_and_skips_a_loser(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    t = _fill_tree()
    spent = t.quick_fill(deadline=2000.0)
    assert spent == 7 and t.points_left() == 3 and 3 not in t.build.nodes  # (1, 2, 4, 5, 6 + 7's 2 points)
    assert t.evaluated[0] == 7  # (one batch, then greedy commits)


def test_the_spend_runs_the_quick_fill_first_without_the_extra_weigh(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    monkeypatch.setattr(inner, "QUICK_FILL", True)
    monkeypatch.setattr(inner, "TREE_SPEND_FIRST", False)  # (FINALIZE5, A67-180: FINALIZE4's order, its switch)
    t = _fill_tree()
    calls = []
    search = SimpleNamespace(tree=t, build=t.build, weigh_uptimes=lambda: calls.append("weigh"),
                             step=lambda phase, fn, *a: calls.append(phase) or fn(*a))
    trace = []
    inner.spend_points_round(search, 20.0, trace)
    assert calls[0] == "quick point fill" and "weigh" not in calls  # (no uptime weigh before the fill or the grow)
    assert trace[0][0].startswith("quick point fill") and "points left 10 -> 3" in trace[0][0]
    t2 = _fill_tree()
    search2 = SimpleNamespace(tree=t2, build=t2.build, weigh_uptimes=lambda: None,
                              step=lambda phase, fn, *a: fn(*a))
    inner.spend_points_round(search2, 0.0, [])  # (no window: the quick fill still runs)
    assert t2.points_left() == 3


def test_a_build_that_moves_on_one_re_settle_says_so(monkeypatch):
    monkeypatch.setattr(inner, "SETTLE_NOTE", True)
    build = SimpleNamespace()
    assert inner.settle_note(build, {"delivered": 65.68, "after": [218.45, 63.93]})  # (POE2T20726)
    row = build.unfinished[0]
    assert row["part"] == "settled reading" and "65.7" in row["detail"] and "218.4" in row["detail"]
    quiet = SimpleNamespace()
    assert not inner.settle_note(quiet, {"delivered": 100.0, "after": [100.4, 100.0]})  # (within 0.5%)
    assert not getattr(quiet, "unfinished", None)
    monkeypatch.setattr(inner, "SETTLE_NOTE", False)
    assert not inner.settle_note(SimpleNamespace(), {"delivered": 65.68, "after": [218.45]})
