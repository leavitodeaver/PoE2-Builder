"""(UI10; the manager 22 Dec 02:14) The build a run starts from is scored beside the search, an edit hands the search's best
build on without finishing it first, and a score that isn't whole is never a comparison. No PoB."""

import threading
import time
from types import SimpleNamespace

import pytest

from builder.pob import pool as pools
from builder.pob.pool import GaveUp, WorkerError
from builder.request.schema import BuildRequest
from builder.web import runs as runs_module
from builder.web import start_check
from builder.web.start_check import StartCheck
from test_ui10 import Script, continued, form, wait


# The start scored on an engine of its own ----------------------------------------------------------------------------------

class OnePool:
    """EnginePool(1) for StartCheck: its task ends when `gate` opens, with `result`; dropped, its engine is gone."""

    made: list = []
    result: object = None

    def __init__(self, workers=None):
        self._conns, self._procs, self.size, self.closed = ["engine"], [None], 1, False
        self.gate = threading.Event()
        self.tasks: list = []
        OnePool.made.append(self)

    def run_tasks(self, tasks, spare=(), give_up=None):
        self.tasks += tasks
        while not self.gate.wait(0.01):
            if give_up(0.0, [None]):
                self._conns = []
                return [GaveUp("dropped")]
        self.gate.clear()
        return [OnePool.result]

    def close(self):
        self.closed = True


@pytest.fixture
def engines(monkeypatch):
    monkeypatch.setattr(pools, "EnginePool", OnePool)
    monkeypatch.setattr(OnePool, "made", [])
    monkeypatch.setattr(OnePool, "result", {"facts": {}, "dps": 7.0})
    return OnePool


def asked(**more):
    """What StartCheck reads of a run, and the payload its start is scored with."""
    request = BuildRequest(**{"seed_code": "START", **more})
    run = SimpleNamespace(request=request, ctx=SimpleNamespace(compiled="rows", budget=9.0))
    return run, {"request": request.model_dump(mode="json")}


def test_the_start_is_scored_in_full_and_its_engine_is_free_then(engines):
    check = StartCheck()
    one = check.want(*asked())
    wait(lambda: engines.made and engines.made[0].tasks)
    name, args = engines.made[0].tasks[0]
    assert name.endswith("focus:code_finalize_task") and args["score_only"] and "hard_end" not in args, "no time limit of its own"
    assert check.release() is None and check.has_engine and not one.over and one.known is None
    engines.made[0].gate.set()
    wait(lambda: one.over)
    assert one.known.final["dps"] == 7.0 and one.known.budget == 9.0 and "7 DPS" in check.news()
    wait(lambda: check.thread is None)
    assert check.release() is engines.made[0] and check.release() is None and not check.has_engine


def test_a_one_part_runs_start_is_finished_as_its_result_is(engines):
    # (a one-part result is finished with no time limit, its empty support sockets filled too: a start scored without that
    # made focus_report say that a held part changed)
    check = StartCheck()
    check.want(*asked(focus={"kind": "slot", "slot": "Gloves"}))
    wait(lambda: engines.made and engines.made[0].tasks)
    assert engines.made[0].tasks[0][1]["score_only"] is False and "hard_end" not in engines.made[0].tasks[0][1]
    check.close()


def test_an_edit_to_what_is_asked_goes_on_with_the_same_score(engines):
    check = StartCheck()
    one = check.want(*asked())
    assert check.want(*asked(floors={"life": 4000}, max_buttons=3)) is one and not one.dropped
    # the level changes the score: begun again on the same engine
    other = check.want(*asked(level=80))
    assert other is not one and one.dropped
    wait(lambda: engines.made and engines.made[0].tasks and engines.made[0].tasks[-1][1]["payload"]["request"]["level"] == 80)
    engines.made[0].gate.set()
    wait(lambda: other.over)
    assert len(engines.made) == 1 and check.find("START", asked(level=80)[0].request) is other
    assert check.find("START", asked()[0].request) is None and check.find("OTHER", asked(level=80)[0].request) is None
    check.close()


def test_the_end_of_the_run_ends_the_score(engines):
    check = StartCheck()
    check.want(*asked())
    wait(lambda: engines.made and engines.made[0].tasks)
    check.close()
    assert check.thread is None and engines.made[0].closed


def test_no_engine_to_be_had_is_a_failed_score_not_a_crash(engines, monkeypatch):
    def none(workers):
        raise RuntimeError("no LuaJIT slot is free")

    monkeypatch.setattr(pools, "EnginePool", none)
    check = StartCheck()
    one = check.want(*asked())
    wait(lambda: one.over)
    assert isinstance(one.final, WorkerError) and one.known is None and "couldn't" in check.news()
    check.close()


# The search's part -----------------------------------------------------------------------------------------------------------

def web_run_of(request=None, workers=3, seconds=60, **more):
    """A page run that isn't started: runs_module.web_run's own object."""
    made = {}

    def keep(self):
        made["run"] = self
        return {}

    from builder.search.run import Run

    held = Run.execute
    Run.execute = keep
    try:
        runs_module.web_run(request or BuildRequest(objective="boss"), workers=workers, seconds=seconds, **more)
    finally:
        Run.execute = held
    return made["run"]


def scored(name="START", request=None, final=None, over=True):
    """A StartCheck that holds one score (made, or still under way)."""
    run, payload = asked()
    run.request = request or run.request
    payload["request"]["seed_code"] = name
    check, one = StartCheck(), start_check.Check(run, payload)
    if over:
        one.state, one.final, one.seconds = start_check.DONE, final or {"facts": {}, "dps": 7.0}, 3.0
    check.checks.append(one)
    return check, one


def test_the_search_leaves_the_start_an_engine_and_gets_it_back(engines, monkeypatch):
    from builder.search.run import Run

    monkeypatch.setattr(Run, "resolve_seed", lambda self: None)
    told = []
    check = StartCheck()
    run = web_run_of(BuildRequest(objective="boss", seed_code="START"), check=check, on_event=told.append)
    run.resolve_seed()
    assert run.workers == 2 and "one engine while the others search" in told[-1]["message"]
    pool = SimpleNamespace(size=2, adopt=lambda other: setattr(pool, "size", 3) or 1)
    assert not run.more_engines(pool) and run.workers == 2
    wait(lambda: engines.made and engines.made[0].tasks)
    engines.made[0].gate.set()
    wait(lambda: check.thread is None)
    assert run.more_engines(pool) and run.workers == 3 and "joins the search" in told[-1]["message"]
    assert not run.more_engines(pool)


def test_a_start_with_a_score_needs_no_engine_of_its_own(engines, monkeypatch):
    from builder.search import known_build
    from builder.search.run import Run

    monkeypatch.setattr(Run, "resolve_seed", lambda self: None)
    monkeypatch.setattr(known_build, "judged", lambda known, run: known)
    runs_module._web_run_class = None  # (it holds the functions it was made with)
    try:
        run = web_run_of(BuildRequest(objective="boss", seed_code="START"), check=StartCheck(), known="its score")
        run.resolve_seed()
        assert run.workers == 3 and not engines.made
    finally:
        runs_module._web_run_class = None


class Pool:
    """run_tasks that gives `results`, and holds what it was asked."""

    def __init__(self, *results):
        self.results, self.asked = list(results), None

    def run_tasks(self, tasks, on_progress=None, **more):
        self.tasks, self.asked = tasks, more
        return self.results[:len(tasks)]


def test_the_result_waits_a_little_for_a_score_under_way_never_scoring_it_twice(monkeypatch):
    from builder.search.run import Run

    monkeypatch.setattr(Run, "floor_task", lambda self: ("m:f", {}))
    run = web_run_of(BuildRequest(objective="boss", seed_code="START"))
    run.start_check, one = scored(over=False)
    assert run.floor_task() is None and run.waiting == {"seed": one}
    threading.Timer(0.3, lambda: (setattr(one, "final", {"facts": {}, "dps": 7.0}), setattr(one, "state", start_check.DONE))).start()
    run.finish(Pool({"dps": 9.0}), [("m:g", {})], {})
    assert run.floor_finals["seed"]["dps"] == 7.0
    # one that isn't ready in time leaves the result labelled
    monkeypatch.setattr("builder.search.known_build.wait_seconds", lambda seconds: 0.3)
    run.start_check, one = scored(over=False)
    run.waiting = {}
    run.floor_task()
    run.finish(Pool({"dps": 9.0}), [("m:g", {})], {})
    assert isinstance(run.floor_finals["seed"], GaveUp)
    # one that failed there is scored beside the finish instead
    one.state, one.final = start_check.FAILED, WorkerError("boom")
    run.waiting = {}
    assert run.floor_task() == ("m:f", {}) and not run.waiting


def test_a_score_nobody_waited_for_is_still_told(monkeypatch):
    # (SEARCHB46: a failed finish with no engine for a second try ends without the wait)
    from builder.search.run import Run

    monkeypatch.setattr(Run, "floor_task", lambda self: ("m:f", {}))
    run = web_run_of(BuildRequest(objective="boss", seed_code="START"))
    run.start_check, one = scored(over=False)
    run.floor_task()
    run.finish(Pool(WorkerError("boom")), [("m:g", {})], {}, last=False)
    assert "seed" not in run.floor_finals and isinstance(run.awaited("seed"), GaveUp)
    one.state, one.final = start_check.DONE, {"ruled_out": ["Lich"]}
    assert run.awaited("seed") == {"ruled_out": ["Lich"]}


def test_a_stop_hurries_the_finish_and_an_edit_ends_it():
    run = web_run_of()
    answer = [""]
    run.should_cancel = lambda: answer[0]
    pool = Pool({"dps": 9.0})
    run.finish(pool, [("m:f", {})], {})
    assert not pool.asked["hurry"]() and not pool.asked["should_cancel"]()
    answer[0] = "stop"
    assert pool.asked["hurry"]() and not pool.asked["should_cancel"](), "a Stop never cancels the finish: it is the result"
    answer[0] = "edit"
    assert pool.asked["should_cancel"]() and run.edited()
    # stopped before the finish began: its hard end was set for that already
    answer[0] = "stop"
    run.finish(pool, [("m:f", {})], {})
    assert not pool.asked["hurry"]()


def best_state(**more):
    return {"label": "Spark", "skeleton": {"main_skill": "Spark"}, "dps": 1234.0, "main_dps": 1000.0, "deficits": [],
            "state": {"xml": "<PathOfBuilding2/>", "press_choices": {"Haste": 0.5}, "active": {"enemyDistance": {"value": 20}},
                      "equipped": {"Helmet": SimpleNamespace(describe=lambda: {"name": "Hood", "base": "Cap", "price": 2.0}),
                                   "Boots": None}}, **more}


def test_an_edit_hands_the_best_build_on_as_it_stands():
    from builder.pob import codes
    from builder.request.schema import origin_items

    run = web_run_of()
    run.best = best_state()
    result = run.result_handed()
    assert codes.decode(result["code"]) == "<PathOfBuilding2/>" and result["status"] == "handed over" and result["feasible"] is None
    assert origin_items(result)["Helmet"]["price"] == 2.0 and result["skeleton"]["main_skill"] == "Spark"
    assert result["press_choices"] == {"Haste": 0.5} and result["conditions"] == [{"var": "enemyDistance", "value": 20}]
    assert run.handed is run.best and "floor" not in result
    run.from_seed = True
    assert not runs_module.start_compared(run.result_handed()), "the next search holds its result against the start"


# A score that isn't whole ----------------------------------------------------------------------------------------------------

def finished(dps, **more):
    return {"dps": dps, "deficits": [], "clear": 0.0, "seconds": 1.0, **more}


@pytest.fixture
def plain(monkeypatch):
    from builder.search import run as run_module

    monkeypatch.setattr(run_module, "main_change_note", lambda *a: None)
    monkeypatch.setattr(run_module, "replaced_seed_note", lambda *a: "replaced")
    return web_run_of()


def test_a_start_whose_score_crashed_is_not_compared(plain):
    # (AUDIT107's A67-533)
    better = finished(9.0)
    assert plain.at_least_seed(better, WorkerError("Traceback\nValueError: boom")) is better
    assert plain.floor_check["compared"] is False and plain.notes[0].startswith("NOT COMPARED") and "boom" in plain.notes[0]
    assert not runs_module.start_compared({"floor": plain.floor_check})


def test_a_score_cut_short_is_never_a_comparison(plain):
    # (AUDIT107's A67-531) it may read low: the result above it proves nothing ...
    result = finished(9.0)
    assert plain.at_least_seed(result, finished(5.0, score_cut=["press rates"])) is result
    assert plain.floor_check["compared"] is False and "press rates cut short" in plain.notes[0]
    assert "may be worse than that build" in plain.notes[0]
    # ... and a start above the result even so is delivered, as not compared too
    start = finished(12.0, score_cut=["press rates"])
    assert plain.at_least_seed(result, start) is start and plain.floor_check["kept_seed"]
    assert plain.floor_check["compared"] is False and plain.floor_check["kept"] and plain.notes[0].startswith("NOT COMPARED")
    assert "may be too low" in plain.notes[0] and "may be worse" not in plain.notes[0]
    assert not runs_module.start_compared({"floor": plain.floor_check}), "the next search of the run holds its result against it"


def test_an_edited_runs_start_cut_short_is_never_a_comparison_either(plain, monkeypatch):
    from builder.search import known_build

    monkeypatch.setattr(known_build, "broken", lambda *a: {})
    plain.start_build = {"request": {"seed_code": "START", "origin": None}, "first": None}
    result, low = finished(9.0), finished(5.0, score_cut=["press rates"])
    assert runs_module.at_least_start(plain, result, low) is result
    assert plain.floor_check["start"]["compared"] is False and "kept" not in plain.floor_check["start"]
    high = finished(12.0, score_cut=["press rates"])
    assert runs_module.at_least_start(plain, result, high) is high and high["floor_kept"]
    assert plain.floor_check["start"]["compared"] is False and plain.floor_check["start"]["kept"] is True
    assert plain.notes[0].startswith("NOT COMPARED") and "nothing beat the build you started from" in plain.notes[1]


def test_an_edited_run_says_why_a_build_with_less_dps_replaced_its_start(monkeypatch):
    # (real PoB, POE2T18965: 283,248 DPS delivered for a start of 331,222, for 11 more Life of an edited floor, and no word of it)
    from builder.search import known_build

    monkeypatch.setattr(known_build, "broken", lambda *a: {})
    run = web_run_of()
    run.start_build = {"request": {"seed_code": "START", "origin": None}, "first": None}
    life = lambda short: [{"label": "Life", "amount": short, "hard": False}]
    start, result = {**finished(331222.0), "deficits": life(0.109771)}, {**finished(283248.0), "deficits": life(0.105198)}
    assert runs_module.at_least_start(run, result, start) is result and run.floor_check["start"]["compared"]
    assert "283,248 DPS instead of 331,222" in run.notes[0] and "The build you started from was" in run.notes[0]
    assert "even at lower DPS" in run.notes[0] and "you gave" not in run.notes[0]
    run.notes.clear()
    assert runs_module.at_least_start(run, {**result, "dps": 400000.0}, start) and not run.notes, "more DPS needs no reason"


def test_a_score_that_took_too_long_says_how_long(monkeypatch):
    # (THE USER's build: half an hour; the manager 22 Dec 03:00)
    from builder import clock
    from builder.search.run import Run

    monkeypatch.setattr(Run, "floor_task", lambda self: ("m:f", {}))
    monkeypatch.setattr("builder.search.known_build.wait_seconds", lambda seconds: 0.3)
    run = web_run_of(BuildRequest(objective="boss", seed_code="START"))
    run.start_check, one = scored(over=False)
    one.begun = clock.now() - 1560.0
    run.floor_task()
    run.finish(Pool({"dps": 9.0}), [("m:g", {})], {})
    result = finished(9.0)
    assert run.at_least_seed(result, None) is result and not runs_module.start_compared({"floor": run.floor_check})
    assert "Scoring it had taken 26 min by then; a longer search leaves it more time" in run.notes[0], run.notes[0]


# The whole run -----------------------------------------------------------------------------------------------------------------

HANDED = {"code": "HANDED", "status": "handed over", "feasible": None, "skeleton": {"main_skill": "Spark"}, "dps": {"full": 5.0},
          "floor": {"compared": False}, "_left": {"state": "as it was"}}


def edited_run(monkeypatch, tmp_path, *ends, request=None, stop=False):
    script = Script(monkeypatch, tmp_path, *ends)
    record = script.manager.start(request or continued())
    wait(lambda: len(script.calls) == 1)
    script.manager.update(record.id, form(max_buttons=3), form())
    if stop:
        record.cancel = True
    wait(lambda: record.status != "running")
    return script, record


def test_the_next_search_goes_on_from_an_unfinished_build_and_only_the_start_is_its_floor(monkeypatch, tmp_path):
    monkeypatch.setattr(runs_module.settings, "workers", lambda: 3)
    script, record = edited_run(monkeypatch, tmp_path, HANDED, {"code": "AFTER"})
    again = script.calls[1]
    assert again["request"].seed_code == "HANDED" and again["unfinished"] and again["known"] is None
    assert again["start"]["request"]["seed_code"] == "START" and again["start"]["first"].seed_code == "START" and again["start"]["edited"]
    assert again["check"] is script.calls[0]["check"], "the start's score goes on through the edit"
    assert record.result["code"] == "AFTER" and "_left" not in record.result and len(script.calls) == 2


def test_with_one_engine_there_is_none_to_spare(monkeypatch, tmp_path):
    monkeypatch.setattr(runs_module.settings, "workers", lambda: 1)
    script, _ = edited_run(monkeypatch, tmp_path, HANDED, {"code": "AFTER"})
    assert "check" not in script.calls[0] and "check" not in script.calls[1]


def test_an_unfinished_build_is_finished_when_no_later_search_finds_one(monkeypatch, tmp_path):
    script, record = edited_run(monkeypatch, tmp_path, HANDED, {"reasons": ["nothing fits"], "at_once": True},
                                {"code": "FINISHED", "notes": []})
    last = script.calls[2]
    assert last["left"] == {"state": "as it was"} and last["request"].max_buttons == continued().max_buttons, "under its own settings"
    assert last["start"]["edited"] is False
    assert record.result["code"] == "FINISHED" and record.result["rescued"]["changed"] == ["max_buttons"]
    assert record.result["evaluations"] == 30


def test_a_build_that_cant_be_finished_still_goes_out_with_its_code(monkeypatch, tmp_path):
    script, record = edited_run(monkeypatch, tmp_path, HANDED, {"reasons": ["nothing fits"], "at_once": True},
                                RuntimeError("engine gone"))
    assert record.result["code"] == "HANDED" and "engine gone" in record.result["reasons"][0] and "5 DPS" in record.result["reasons"][0]
    assert record.result["rescued"] and record.status == "done"


def test_a_stop_before_the_edit_was_taken_up_says_so(monkeypatch, tmp_path):
    # (the result was shown under the edited settings, which no search had used)
    script, record = edited_run(monkeypatch, tmp_path, {"code": "OWN"}, {"code": "NEVER"}, stop=True)
    assert len(script.calls) == 1 and record.status == "cancelled" and record.result["code"] == "OWN"
    assert record.result["rescued"]["changed"] == ["max_buttons"] and record.result["request"]["max_buttons"] != 3


def test_why_a_search_ends(monkeypatch, tmp_path):
    record = SimpleNamespace(cancel=False, pending=None, total_seconds=600.0, started=time.time())
    ended = lambda: runs_module.RunManager._ended(record, form())
    assert ended() == ""
    record.pending = form(max_buttons=3)
    assert ended() == "edit"
    record.pending = form(effort_minutes=1)
    assert ended() == "edit"
    record.total_seconds = 30.0  # (nothing left to search with: this search's result is the answer, so it is finished)
    assert ended() == "stop"
    record.pending, record.cancel = form(max_buttons=3), True
    assert ended() == "stop"


def test_a_pasted_code_the_search_began_from_is_a_floor_after_an_edit_too(monkeypatch, tmp_path):
    pasted = form(seed_code="PASTED")
    script = Script(monkeypatch, tmp_path, HANDED, {"code": "AFTER"})
    record = script.manager.start(pasted)
    wait(lambda: len(script.calls) == 1)
    script.manager.update(record.id, pasted.model_copy(update={"max_buttons": 3}), pasted)
    wait(lambda: record.status != "running")
    assert script.calls[1]["start"]["request"] == {"seed_code": "PASTED", "origin": None}
    # one it couldn't begin from is none
    script = Script(monkeypatch, tmp_path, {k: v for k, v in HANDED.items() if k != "floor"}, {"code": "AFTER"})
    record = script.manager.start(pasted)
    wait(lambda: len(script.calls) == 1)
    script.manager.update(record.id, pasted.model_copy(update={"max_buttons": 3}), pasted)
    wait(lambda: record.status != "running")
    assert script.calls[1]["start"] is None
