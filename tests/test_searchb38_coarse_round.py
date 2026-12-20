"""SEARCHB38: the coarse pass as its own round before the focus rounds (THE USER, 18 Dec: "a coarse pass that goes thru
each part of the build and fills in everything ... after that's done, then the fine pass starts"). Pure: no PoB."""
from __future__ import annotations

import types

from builder.search import coarse_fill, run as run_mod


def _row(whole=False, filled=None, cut=None, steps=None, before=None, after=None):
    return {"where": "round", "seconds": 1.0, "before": before or {"sockets": 5}, "after": after or {"sockets": 0},
            "filled": filled or {}, "whole": whole, "cut": cut or [], "steps": steps or {"sweep": 1.0},
            "rows": [["a row", 0.0]]}


def _passes(monkeypatch, rows):
    calls = []

    def fake(search, end, where="task", later=False):
        calls.append(where)
        return rows[min(len(calls), len(rows)) - 1]

    monkeypatch.setattr(coarse_fill, "coarse_pass", fake)
    return calls


def test_round_switch_needs_the_coarse_pass(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_COARSE_FILL", "0")
    assert not coarse_fill.round_on()
    monkeypatch.setenv("POE2_SEARCH_COARSE_FILL", "1")
    assert coarse_fill.round_on()
    monkeypatch.setenv("POE2_SEARCH_COARSE_ROUND", "0")
    assert not coarse_fill.round_on()


def test_until_whole_stops_once_the_build_is_whole(monkeypatch):
    calls = _passes(monkeypatch, [_row(filled={"supports": {"2": ["A"]}}, cut=["gear"]),
                                  _row(whole=True, filled={"supports": {"2": ["B"]}, "gear": ["Gloves"]})])
    row = coarse_fill.until_whole(object(), 1e12)
    assert len(calls) == 2 and row["whole"] and row["passes"] == 2
    assert row["filled"] == {"supports": {"2": ["A", "B"]}, "gear": ["Gloves"]}
    assert row["steps"] == {"sweep": 2.0} and row["where"] == "round"


def test_until_whole_stops_when_a_pass_gains_nothing_and_nothing_was_cut(monkeypatch):
    calls = _passes(monkeypatch, [_row(filled={"gear": ["Ring 1"]}), _row(), _row(filled={"gear": ["x"]})])
    row = coarse_fill.until_whole(object(), 1e12)
    assert len(calls) == 2 and not row["whole"] and row["filled"] == {"gear": ["Ring 1"]}


def test_a_cut_pass_with_no_gain_gets_another_pass(monkeypatch):
    calls = _passes(monkeypatch, [_row(cut=["sweep"]), _row(whole=True)])
    assert coarse_fill.until_whole(object(), 1e12)["whole"] and len(calls) == 2


def test_until_whole_is_held_to_its_pass_guard(monkeypatch):
    calls = _passes(monkeypatch, [_row(filled={"gear": ["x"]}, cut=["sweep"])])
    row = coarse_fill.until_whole(object(), 1e12)
    assert len(calls) == coarse_fill.ROUND_PASSES and row["passes"] == coarse_fill.ROUND_PASSES


class _Run:
    """The bits of run.Run that coarse_round reads."""

    def __init__(self, raw_of):
        self.payload, self.statuses, self.recorded, self.task_close = {}, [], [], 7.5
        self.raw_of, self.t = raw_of, 0.0
        self.tasks_seen = []
        self.request = types.SimpleNamespace(objective="dps")

    def elapsed(self):
        return self.t

    def should_cancel(self):
        return False

    def task_seed(self, seed):
        return seed

    def emit(self, kind, **data):
        self.statuses.append(data.get("message"))

    def _tasks(self, pool, tasks):
        self.tasks_seen = tasks
        self.t += 40.0
        self.task_close = 0.0  # (a coarse task that ended early)
        return [self.raw_of(args) for _, args in tasks]

    def _record(self, raw):
        self.recorded = list(raw)
        return [r for r in raw if isinstance(r, dict)]

    line_state = run_mod.Run.line_state
    state_for = run_mod.Run.state_for
    coarse_round = run_mod.Run.coarse_round

    def keep_states(self, states, results):
        for r in results:
            states[(r["label"], "dps")] = r["state"]


class _Skel:
    def __init__(self, label):
        self.label = label

    def as_dict(self):
        return {"label": self.label}


def test_the_coarse_round_runs_one_coarse_only_task_per_skeleton_and_goal_and_feeds_every_replica():
    run = _Run(lambda args: {"label": args["skeleton"]["label"], "state": {"filled": args["skeleton"]["label"]},
                             "coarse": {"seconds": 12.0, "whole": True}})
    states = {("A", "dps"): {"x": 1}, ("B", "dps"): {"x": 2}}
    lines: dict = {}
    assert run.coarse_round(None, [_Skel("A"), _Skel("B")], 3, ["dps", "dps", "dps"], lines, states, 300.0)
    assert len(run.tasks_seen) == 2
    args = run.tasks_seen[0][1]
    assert args["coarse_only"] is True and args["seconds"] == 300.0 and args["state"] == {"x": 1}
    assert {lines[("A", r, "dps")]["filled"] for r in range(3)} == {"A"}
    assert lines[("B", 2, "dps")] == {"filled": "B"}
    assert [r["round"] for r in run.coarse_rows] == ["coarse", "coarse"]
    assert run.coarse_round_seconds == 40.0
    assert run.task_close == 7.5  # (the focus rounds' measured close-out stays theirs)


def test_the_coarse_round_skips_when_no_time_is_left():
    run = _Run(lambda args: None)
    run.t = 298.0
    assert not run.coarse_round(None, [_Skel("A")], 1, ["dps"], {}, {("A", "dps"): {}}, 300.0)
    assert run.tasks_seen == []


def test_a_failed_coarse_task_leaves_its_line_as_it_was():
    run = _Run(lambda args: None)
    lines = {("A", 0, "dps"): {"old": True}}
    assert run.coarse_round(None, [_Skel("A")], 1, ["dps"], lines, {}, 300.0)
    assert lines == {("A", 0, "dps"): {"old": True}}


def test_optimize_task_takes_the_coarse_only_switch():
    import inspect

    from builder.search import inner

    assert "coarse_only" in inspect.signature(inner.optimize_task).parameters


# The speed cuts (POE2T35026) -------------------------------------------------------------------------------------------

from tests.test_searchb34_coarse_fill import FakeSearch, search  # noqa: E402,F401  (the stand-in and its fixture)


class _Exported:
    """A stand-in build that exports: its XML is its gems and gear, so a change shows."""

    def __init__(self, build):
        self.build = build

    def __call__(self, name, **kw):
        if name == "exportXml":
            return {"xml": repr((sorted(self.build.gems.items()), sorted((k, getattr(v, "raw", v))
                                                                         for k, v in self.build.equipped.items())))}
        if name == "getConfig":
            return {"input": {"conditionX": True}}
        raise KeyError(name)


def test_a_weigh_on_an_unchanged_build_is_skipped_inside_the_coarse_pass(search):
    s = search
    s.build.call = _Exported(s.build)
    count = {"n": 0}
    type(s).weigh_uptimes = lambda self: count.__setitem__("n", count["n"] + 1)
    try:
        real = coarse_fill._memo_weigh(s)
        assert real is not None
        s.weigh_uptimes()
        s.weigh_uptimes()  # (nothing changed: skipped)
        assert count["n"] == 1 and s.coarse_weighs_skipped == 1
        s.build.gems[1] = ["Sandblast", "A"]  # (the build moved: weighed again)
        s.weigh_uptimes()
        assert count["n"] == 2
        s.build.score = 2.0  # (the score moved: weighed again)
        s.weigh_uptimes()
        assert count["n"] == 3
        coarse_fill._unmemo_weigh(s, real)
        s.weigh_uptimes()
        s.weigh_uptimes()  # (outside the coarse pass: every call weighs)
        assert count["n"] == 5
    finally:
        type(s).weigh_uptimes = FakeSearch.weigh_uptimes


def test_no_memo_on_a_build_that_cant_export(search):
    s = search
    count = {"n": 0}
    type(s).weigh_uptimes = lambda self: count.__setitem__("n", count["n"] + 1)
    try:
        coarse_fill._memo_weigh(s)
        s.weigh_uptimes()
        s.weigh_uptimes()
        assert count["n"] == 2
    finally:
        coarse_fill._unmemo_weigh(s, None)
        type(s).weigh_uptimes = FakeSearch.weigh_uptimes


def test_the_memo_switch_turns_it_off(search, monkeypatch):
    monkeypatch.setattr(coarse_fill, "WEIGH_MEMO", False)
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 60)
    assert "weigh_uptimes" not in vars(search)


def test_a_state_step_is_not_rerun_on_an_unchanged_build(search, monkeypatch):
    search.build.call = _Exported(search.build)
    ran = []
    real = coarse_fill._run_step

    def run_step(s, name, end, found, rows):
        ran.append(name)
        return real(s, name, end, found, rows)

    monkeypatch.setattr(coarse_fill, "_run_step", run_step)
    monkeypatch.setattr(coarse_fill, "_open_for", lambda step, found: True)
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 600)
    first = [n for n in ran if n in coarse_fill.STATE_STEPS]
    assert first == list(coarse_fill.STATE_STEPS)
    ran.clear()
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 600)
    assert not [n for n in ran if n in coarse_fill.STATE_STEPS]  # (the same build: none of them again)
    search.build.score = 9.0  # (the build moved: they run again)
    ran.clear()
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 600)
    assert [n for n in ran if n in coarse_fill.STATE_STEPS] == list(coarse_fill.STATE_STEPS)


def test_a_spirit_step_cut_short_is_tried_again(search, monkeypatch):
    search.build.call = _Exported(search.build)
    search.spirit_stop = "time"
    monkeypatch.setattr(coarse_fill, "_open_for", lambda step, found: True)
    ran = []
    real = coarse_fill._run_step
    monkeypatch.setattr(coarse_fill, "_run_step", lambda s, name, *a: (ran.append(name), real(s, name, *a))[1])
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 600)
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 600)
    assert ran.count("spirit") == 2 and ran.count("flasks") == 1


def test_a_later_pass_skips_ascendancy_flasks_and_spirit_unless_something_was_filled(search, monkeypatch):
    monkeypatch.setattr(coarse_fill, "_open_for", lambda step, found: True)
    ran, fills = [], {"gear": None}
    monkeypatch.setattr(coarse_fill, "_run_step", lambda s, name, *a: (ran.append(name), fills.get(name))[1])
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 600, later=True)
    assert not set(ran) & set(coarse_fill.LATER_SKIP) and "supports" in ran
    ran.clear()
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 600)  # (the first pass runs them all)
    assert set(coarse_fill.LATER_SKIP) <= set(ran)
    ran.clear()
    fills["gear"] = ["Helmet"]  # (a later pass whose gear step filled a slot: they run)
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 600, later=True)
    assert set(coarse_fill.LATER_SKIP) <= set(ran)


def test_until_whole_marks_its_later_passes(monkeypatch):
    seen = []

    def fake(search, end, where="task", later=False):
        seen.append(later)
        return _row(filled={"gear": ["x"]} if len(seen) < 3 else None)

    monkeypatch.setattr(coarse_fill, "coarse_pass", fake)
    coarse_fill.until_whole(object(), 1e12)
    assert seen == [False, True, True]


def test_the_flask_step_weighs_before_its_kept_stop_reads_the_start(search, monkeypatch):
    order = []
    search.build.equipped["Flask 1"] = None
    search.gear.slots = ["Helmet", "Gloves", "Flask 1"]
    search.gear.flask_fill = lambda reweigh, stop: order.append("flask_fill")
    monkeypatch.setattr(coarse_fill, "_is_flask_slot", lambda slot: slot.startswith("Flask"))
    type(search).weigh_uptimes = lambda self: order.append("weigh")
    try:
        coarse_fill._run_step(search, "flasks", coarse_fill.clock.now() + 60, {}, [])
    finally:
        type(search).weigh_uptimes = FakeSearch.weigh_uptimes
    assert order == ["weigh", "flask_fill"]


def test_a_socket_a_culprit_freed_is_swept_again_by_the_next_pass(search):
    from tests.test_searchb34_coarse_fill import _two_routes

    _two_routes(search, resolved_of=lambda gems: -1e6 if "A" in gems else 1.0)
    first = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",))
    assert first == {1: ["B", "C", "D", "E"]}
    again = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",))
    assert again == {1: ["F"]} and search.build.gems[1] == ["Sandblast", "B", "C", "D", "E", "F"]
    assert coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",)) == {}  # (whole: nothing more)
