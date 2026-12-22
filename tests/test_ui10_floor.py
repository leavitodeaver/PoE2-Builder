"""UI10 (the manager, 21 Dec 23:09; POE2T18949 hadn't finished after 112 minutes): the finished result is never held back for
the starting build's score, and a score the tool already has is used again only where nothing it is made of changed."""

from __future__ import annotations

import functools
from types import SimpleNamespace

import pytest

from builder.pob.pool import GaveUp, WorkerError
from builder.request.schema import BuildRequest
from builder.search import known_build
from builder.search.known_build import JUDGED, NEUTRAL, Known, broken, judged, same_score, usable, wait_seconds


def request(**more) -> BuildRequest:
    return BuildRequest(**{"class_name": "Sorceress", "require": {"skills": ["Spark"]}, **more})


# Which edits leave a finished build's numbers alone -----------------------------------------------------------------------

@pytest.mark.parametrize("edit", [
    {"floors": {"life": 3000}}, {"max_buttons": 3}, {"forbid": {"uniques": ["Mageblood"]}}, {"budget": {"divines": 3}},
    {"name": "x", "effort_minutes": 9}, {"seed_code": "eNo", "origin": {"kind": "continue"}}])
def test_an_edit_to_what_is_asked_keeps_the_score(edit):
    assert same_score(request(), request(**edit))


@pytest.mark.parametrize("edit", [
    {"level": 80}, {"boss": "Xesht, We That Are One"}, {"objective": "mapping"}, {"require": {"skills": ["Spark", "Frostbolt"]}},
    {"budget": {"ssf": True}}])
def test_an_edit_to_what_the_score_is_made_of_does_not(edit):
    assert not same_score(request(), request(**edit))


def test_a_whole_runs_score_is_no_before_of_a_one_part_run():
    part = {"focus": {"kind": "slot", "slot": "Gloves"}, "seed_code": "eNo"}
    assert not same_score(request(), request(**part)), "its finish may have been cut before the fills a one-part run's does"
    assert same_score(request(**part), request(**part)) and same_score(request(**part), request())


def test_every_other_field_counts_as_scoring():
    """A field nobody listed is scored again by the engine: the lists name real fields, and none twice."""
    fields = set(BuildRequest.model_fields)
    assert not (JUDGED | NEUTRAL) - fields and not JUDGED & NEUTRAL
    assert {"level", "boss", "assumptions"} & fields <= fields - JUDGED - NEUTRAL


# The known score under the edited request ---------------------------------------------------------------------------------

def penalty(label, stat, floor, soft=False):
    from builder.request.constraints import Penalty

    return Penalty(label, stat, floor, soft)


def as_run(req, penalties=(), checks=(), budget=100.0):
    compiled = SimpleNamespace(penalties=list(penalties), soft_penalties=[], check=lambda facts: list(checks))
    return SimpleNamespace(request=req, ctx=SimpleNamespace(compiled=compiled, budget=budget))


def finished(**stats) -> dict:
    return {"dps": 100.0, "facts": {"stats": stats}, "floor_deltas": [], "deficits": [], "evals": 50, "spent": 4.0}


def test_a_known_score_is_judged_by_the_edited_floors():
    was = as_run(request(), [penalty("Life", "Life", 1000)])
    final = finished(Life=2000)
    final["deficits"] = [{"label": "Mana sustain", "amount": 0.2, "hard": False}]
    known = Known(was.request, was.ctx.compiled, 100.0, final)
    now = as_run(request(floors={"life": 4000}), [penalty("Life", "Life", 4000)])
    found = judged(known, now)
    assert {d["label"]: d["amount"] for d in found["deficits"]} == {"Mana sustain": 0.2, "Life": 0.5}
    assert found["evals"] == 0 and final["evals"] == 50 and len(final["deficits"]) == 1, "the kept one is left as it was"
    # back to a floor it meets: no shortfall is left over from the edit before
    again = judged(Known(now.request, now.ctx.compiled, 100.0, found), was)
    assert [d["label"] for d in again["deficits"]] == ["Mana sustain"]


def test_a_known_score_isnt_used_where_it_could_differ():
    was = as_run(request())
    known = Known(was.request, was.ctx.compiled, 100.0, finished(Life=2000))
    assert judged(None, was) is None
    assert judged(known, as_run(request(level=80))) is None, "the level changes the build's numbers"
    assert judged(known, as_run(request(floors={"life": 1}), [penalty("Spirit", "Spirit", 9)])) is None, "a stat it lacks"


def test_the_part_time_effects_count_against_a_new_floor():
    was = as_run(request())
    final = {**finished(Life=2000), "floor_deltas": [{"Life": -500}]}
    now = as_run(request(floors={"life": 2000}), [penalty("Life", "Life", 2000)])
    assert judged(Known(was.request, was.ctx.compiled, 100.0, final), now)["deficits"][0]["amount"] == pytest.approx(0.25)


def test_what_a_build_breaks():
    row = lambda label, ok: SimpleNamespace(label=label, requested="none", delivered="Mageblood", ok=ok)
    run = as_run(request(), [penalty("Life", "Life", 1)], [row("Banned", False), row("Fine", True), row("Life", False)], 3.0)
    assert set(broken(finished(), run.ctx.compiled, 3.0)) == {"Banned", "Budget"}, "a floor is ranked by its shortfall, not ruled out"


def test_only_what_an_edit_newly_rules_out_needs_the_engine():
    """The first small proof (21 Dec, POE2T18956): a level 12 build over a game limit was scored again on every Continue."""
    row = lambda label: SimpleNamespace(label=label, requested="met", delivered="Str 9/20", ok=False)
    was = as_run(request(), checks=[row("Attributes")])
    known = Known(was.request, was.ctx.compiled, 100.0, finished())
    assert usable(known, was) is not None, "it missed that under its own request too"
    assert usable(known, as_run(request(), checks=[row("Attributes"), row("Banned")])) is None
    assert usable(known, as_run(request(budget={"divines": 3}), checks=[row("Attributes")], budget=3.0)) is None, "it costs 4"
    assert usable(None, was) is None


# The wait -----------------------------------------------------------------------------------------------------------------

def test_the_wait_is_short():
    assert [wait_seconds(s) for s in (0, 75, 600, 14400)] == [30, 30, 60, 120]


class Pool:
    """run_tasks with every needed task done and the spare ones never: asks give_up as time passes, up to an hour."""

    def __init__(self, *results):
        self.results, self.waited = list(results), None

    def run_tasks(self, tasks, on_progress=None, spare=(), give_up=None):
        self.tasks, spare = tasks, list(spare)
        out = [None if i in spare else self.results[i] for i in range(len(tasks))]
        self.waited = next((s for s in range(3600) if give_up is None or give_up(s, out)), None)
        return [GaveUp("late") if i in spare else r for i, r in enumerate(out)]


@pytest.fixture
def run():
    from builder.search.run import Run

    made = Run(request(), workers=1, seconds=600)
    made.told = []
    made.emit = lambda kind, **data: made.told.append(data.get("message"))
    return made


FLOOR = {"seed": ("builder.search.focus:seed_finalize_task", {"payload": {}})}


def test_the_result_waits_a_tenth_of_the_run_then_goes_out_labelled(run):
    pool = Pool({"dps": 9.0})
    assert run.finish(pool, [("m:f", {})], FLOOR, hard_end=200.0) == [{"dps": 9.0}] and pool.waited == 60
    assert pool.tasks[1][1]["hard_end"] == 30, "one worker: the floor only starts after the result, so it has to be quick"
    assert run.at_least_seed({"dps": 9.0}, run.floor_finals["seed"]) == {"dps": 9.0}
    assert run.notes[0].startswith("NOT COMPARED with your starting build") and run.floor_check["compared"] is False
    assert len(run.told) == 1 and "at most 60 s more" in run.told[0]


def test_a_stop_or_an_edit_doesnt_wait_at_all(run):
    run.should_cancel = lambda: True
    pool = Pool({"dps": 9.0})
    run.finish(pool, [("m:f", {})], FLOOR)
    assert pool.waited == 0
    run.at_least_seed({"dps": 9.0}, run.floor_finals["seed"])
    assert "stopped before" in run.notes[0]


def test_with_no_build_of_its_own_the_run_waits_for_the_start(run):
    pool = Pool(WorkerError("boom"))
    run.should_cancel = lambda: True
    run.finish(pool, [("m:f", {})], FLOOR)
    assert pool.waited is None, "partial beats empty: it's the answer"


def test_a_retry_of_the_finish_keeps_the_floors_scores(run):
    class Both:
        def run_tasks(self, tasks, on_progress=None, spare=(), give_up=None):
            return [WorkerError("boom"), {"dps": 7.0}] if len(tasks) == 2 else [{"dps": 9.0}]

    run.finish(Both(), [("m:f", {})], FLOOR)  # (the best failed; Run.execute tries it once more, alone)
    assert run.finish(Both(), [("m:f", {})], {}) == [{"dps": 9.0}] and run.floor_finals["seed"] == {"dps": 7.0}
    assert type(run).floor_finals == {}, "one run's scores are no other's"


def test_the_gates_clock_has_no_wait(run):
    run.cpu_clock = True
    pool = Pool({"dps": 9.0})
    run.finish(pool, [("m:f", {})], FLOOR)
    assert pool.waited is None


def test_without_a_floor_the_pool_is_asked_as_before(run):
    class Plain:
        def run_tasks(self, tasks, on_progress=None):
            return ["done"] * len(tasks)

    assert run.finish(Plain(), [("m:f", {}), ("m:g", {})], {}, [("m:h", {})]) == ["done", "done"]


# A page run ---------------------------------------------------------------------------------------------------------------

@pytest.fixture
def web(monkeypatch):
    """A page run whose search is replaced: execute hands at_least_seed the two finals it is given."""
    from builder.search import run as run_module
    from builder.web import runs as runs_module

    seen = {}

    def execute(self):
        seen["run"], seen["floor"], seen["more"] = self, self.floor_task(), self.more_floors()
        self.floor_finals = {"start": seen.get("start_scored")} if seen["more"] else {}
        chosen = self.at_least_seed(seen["searched"], None if seen["floor"] is None else seen["seed_scored"])
        return {"code": chosen["code"], "notes": self.notes, "floor": self.floor_check}

    monkeypatch.setattr(run_module.Run, "execute", execute)
    monkeypatch.setattr(run_module.Run, "floor_task", lambda self: ("builder.search.focus:seed_finalize_task", {}))
    monkeypatch.setattr(run_module.Run, "resolve_seed", lambda self: None)
    monkeypatch.setattr(type(compiled()), "check", lambda self, facts: [])  # (the rows need a whole build's facts)
    monkeypatch.setattr(run_module, "main_change_note", lambda *a: None)
    monkeypatch.setattr(run_module, "replaced_seed_note", lambda *a: "replaced")
    return SimpleNamespace(seen=seen, run=lambda req, **more: runs_module.web_run(req, workers=1, seconds=60, **more))


@functools.cache
def compiled():
    from builder.search.run import Run

    return Run(boss(), workers=1, seconds=60).ctx.compiled


def boss(**more) -> BuildRequest:
    return request(**{"objective": "boss", **more})


def whole(code, dps) -> dict:
    """A finished build that meets every default floor."""
    floors = {p.stat: 10 * p.floor for p in [*compiled().penalties, *compiled().soft_penalties]}
    return {**finished(**{"Life": 2000, **floors}), "code": code, "dps": dps, "seconds": 5.0}


def known(req, final) -> Known:
    return Known(req, compiled(), 100.0, final)


def test_a_known_seed_is_a_floor_without_the_engine(web):
    req = boss(seed_code="eNo", origin={"kind": "continue"})
    web.seen["searched"] = whole("SEARCHED", 50.0)
    result = web.run(req, known=known(boss(), whole("SEED", 90.0)))
    assert web.seen["floor"] is None and result["code"] == "SEED" and result["floor"]["reused"]
    assert result["_scores"]["best"].final["code"] == "SEED"
    # the level changed: scored again
    web.seen["seed_scored"] = whole("SEED", 40.0)
    result = web.run(req, known=known(boss(level=80), whole("SEED", 90.0)))
    assert web.seen["floor"] is not None and result["code"] == "SEARCHED" and "reused" not in result["floor"]


def test_the_known_start_comes_back_after_an_edit_without_the_engine(web):
    req = boss(seed_code="eNo", origin={"kind": "continue"}, max_buttons=9)
    start = {"request": {"seed_code": "START", "origin": None}, "known": known(boss(), whole("START", 70.0))}
    web.seen["searched"] = whole("SEARCHED", 50.0)
    result = web.run(req, known=known(boss(), whole("SEED", 60.0)), start=start)
    assert web.seen["more"] == {} and result["code"] == "START" and result["floor"]["start"]["reused"]
    assert result["floor"]["kept_seed"] and "started from" in result["notes"][0]


def test_a_start_with_no_score_is_an_engine_task_beside_the_finish(web):
    req = boss(seed_code="eNo", origin={"kind": "continue"}, level=80)
    web.seen.update(searched=whole("SEARCHED", 50.0), seed_scored=whole("SEED", 60.0), start_scored=GaveUp("late"))
    start = {"request": {"seed_code": "START", "origin": None}, "known": None}
    result = web.run(req, start=start)
    name, args = web.seen["more"]["start"]
    assert name.endswith(":code_finalize_task") and args["payload"]["request"]["seed_code"] == "START"
    assert args["payload"]["request"]["level"] == 80 and web.seen["run"].payload["request"]["seed_code"] == "eNo"
    assert result["code"] == "SEED" and result["floor"]["start"]["compared"] is False
    assert result["notes"][0].startswith("NOT COMPARED with the build you started from")


def test_the_start_is_loaded_then_finished_within_its_time(monkeypatch):
    from builder.search import focus, inner

    asked = []
    monkeypatch.setattr(inner, "seed_task", lambda engine, report, payload: {"skeleton": payload["skeleton"], "notes": ["Lich"]})
    monkeypatch.setattr(focus, "seed_finalize_task", lambda *a, hard_end=None: asked.append((a[3], hard_end)) or {"dps": 1.0})
    assert focus.code_finalize_task(None, None, {"skeleton": {"a": 1}}, hard_end=30.0) == {"dps": 1.0}
    assert asked[0][0] == {"a": 1} and 29.0 < asked[0][1] <= 30.0
    assert focus.code_finalize_task(None, None, {"skeleton": None}) == {"ruled_out": ["Lich"]}


def test_the_wait_shares_are_sane():
    assert 0 < known_build.WAIT_SHARE < 1 and known_build.WAIT_MIN <= known_build.WAIT_MAX
