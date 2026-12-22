"""(UI10, 21 Dec 2026) FRESH_AUDIT's findings on the web page and its server, lost work first. One section per finding.
No PoB: the search is a stand-in (as in test_web.py), and the page runs in headless Edge (no window)."""

import json
import pathlib
import threading
import time

import pytest

from builder.request.schema import BuildRequest
from builder.web import runs as runs_module
from builder.web.runs import EditRefused, RunManager, edited

ROOT = pathlib.Path(__file__).resolve().parents[1]
HELMET = {"kind": "slot", "slot": "Helmet"}


class NoPrices:
    def table(self, league, refresh=False):
        return None


def wait(condition, seconds=10.0):
    end = time.time() + seconds
    while time.time() < end:
        if condition():
            return
        time.sleep(0.02)
    raise AssertionError("timed out")


class Script:
    """Stand-in searches: each entry of `ends` is a result (or an exception to raise). A search waits until it is told to
    stop, except the last one, which ends at once."""

    def __init__(self, monkeypatch, tmp_path, *ends):
        self.ends, self.calls = list(ends), []
        monkeypatch.setattr(runs_module, "web_run", self.run)
        monkeypatch.setattr(runs_module, "RESULTS_DIR", tmp_path)
        self.manager = RunManager(NoPrices())

    def run(self, request, prices=None, workers=1, seconds=None, on_event=None, should_cancel=None, start=None):
        self.calls.append({"request": request, "start": start, "seconds": seconds})
        index = len(self.calls) - 1
        if index < len(self.ends) - 1:
            while not should_cancel():
                time.sleep(0.01)
        end = self.ends[index]
        if isinstance(end, Exception):
            raise end
        return {"status": "ok", "feasible": True, "evaluations": 10, "notes": [], "request": request.model_dump(mode="json"), **end}


def continued(**more) -> BuildRequest:
    """What app.continued_request makes: a request with the build it continues."""
    return BuildRequest(**{"name": "mine (continued)", "effort_minutes": 5, "require": {"skills": ["Spark"]}, "seed_code": "START",
                           "origin": {"kind": "continue", "result": "r.json", "central_skill": "Spark",
                                      "items": {"Helmet": {"name": "Old", "base": "Cap", "price": 3.0}}}, **more})


def form(**more) -> BuildRequest:
    """What the page's form sends: no focus, no origin, no starting build, its own minutes and name."""
    return BuildRequest(**{"name": "mine", "effort_minutes": 10, "require": {"skills": ["Spark"]}, **more})


# A1: an edit during a Continue / one-part run --------------------------------------------------------------------------

def test_an_edit_of_a_one_part_run_keeps_its_part_its_build_and_its_floor(monkeypatch, tmp_path):
    script = Script(monkeypatch, tmp_path, {}, {"code": "AFTER"})  # (the first search had no build yet when it stopped)
    record = script.manager.start(continued(focus=HELMET, origin={"kind": "focus", "result": "r.json"}))
    wait(lambda: len(script.calls) == 1)
    answer = script.manager.update(record.id, form(max_buttons=3), form())
    assert answer == {"restarting": True, "changed": ["max_buttons"]}
    wait(lambda: record.status != "running")
    again = script.calls[1]["request"]
    assert again.max_buttons == 3
    assert again.focus is not None and again.focus.slot == "Helmet", "the edit turned it into a whole-build search"
    assert again.seed_code == "START" and again.origin.result == "r.json", "the build being worked on was thrown away"
    assert again.effort_minutes == 5 and record.request.name == "mine (continued)", "the form's own minutes / name are no edit"
    assert record.result["request"]["focus"]["slot"] == "Helmet"


def test_an_older_pages_whole_form_keeps_them_too(monkeypatch, tmp_path):
    # (the audit's focus_edit.py: the form alone, no 'was')
    script = Script(monkeypatch, tmp_path, {}, {"code": "AFTER"})
    record = script.manager.start(continued(focus=HELMET))
    wait(lambda: len(script.calls) == 1)
    script.manager.update(record.id, form(max_buttons=3))
    wait(lambda: record.status != "running")
    again = script.calls[1]["request"]
    assert (again.focus.slot, again.seed_code, again.origin.kind, again.max_buttons) == ("Helmet", "START", "continue", 3)


def test_an_edit_goes_on_from_the_best_build_and_still_checks_the_starting_one(monkeypatch, tmp_path):
    best = {"code": "BEST", "skeleton": {"main_skill": "Arc"}, "gear": {"Helmet": {"name": "New", "base": "Hood", "price": 7.0}}}
    script = Script(monkeypatch, tmp_path, best, {"code": "AFTER"})
    record = script.manager.start(continued())
    wait(lambda: len(script.calls) == 1)
    script.manager.update(record.id, form(floors={"life": 4000}), form())
    wait(lambda: record.status != "running")
    again = script.calls[1]
    assert again["request"].seed_code == "BEST"
    # the carried build's own central skill: with "Spark" the search refused a build that had moved to Arc, floor and all
    assert again["request"].origin.central_skill == "Arc" and again["request"].origin.items["Helmet"]["price"] == 7.0
    # the build it STARTED from is judged under the edited request as well (WebRun.at_least_seed)
    assert again["start"]["request"]["seed_code"] == "START" and again["start"]["request"]["origin"]["central_skill"] == "Spark"
    assert record.result["request"]["seed_code"] == "START" and record.result["request"]["floors"]["life"] == 4000


def test_more_time_alone_needs_no_second_check_of_the_start(monkeypatch, tmp_path):
    script = Script(monkeypatch, tmp_path, {"code": "BEST"}, {"code": "AFTER"})
    record = script.manager.start(continued())
    wait(lambda: len(script.calls) == 1)
    record.segment_end = 10_000  # (so the change of minutes stops the search in progress)
    script.manager.update(record.id, form(effort_minutes=12), form())
    wait(lambda: record.status != "running")
    assert record.request.effort_minutes == 12
    assert len(script.calls) == 1 or script.calls[1]["start"] is None


@pytest.mark.parametrize("change, words", [({"seed_code": "OTHER"}, "another PoB code"), ({"focus": HELMET, "seed_code": "START"}, "PoB code")])
def test_a_continue_run_refuses_another_build(change, words):
    with pytest.raises(EditRefused, match=words):
        edited(continued(), form(**change), form())
    with pytest.raises(EditRefused, match="one part"):
        edited(continued(focus=HELMET), form(seed_code="START"), form(seed_code="START", focus=HELMET))


def test_an_ordinary_runs_edit_is_unchanged():
    current = form(max_buttons=5)
    assert edited(current, form(max_buttons=4)) == form(max_buttons=4)
    assert edited(current, form(max_buttons=4, seed_code="MINE"), current) == form(max_buttons=4, seed_code="MINE")
    # two tabs on one run: the second tab's edit no longer takes back the first one's
    assert edited(form(max_buttons=4), form(level=90), form()) == form(max_buttons=4, level=90)


def test_which_forms_show_a_runs_request(monkeypatch, tmp_path):
    script = Script(monkeypatch, tmp_path, {"code": "x"}, {"code": "x"})
    manager = script.manager
    record = manager.start(continued(focus=HELMET), source=form(seed_code="USERS"))
    wait(lambda: len(script.calls) == 1)
    same = [form(), form(seed_code="USERS"), form(seed_code="START"), continued(focus=HELMET), form(notes="x")]
    assert [manager.form_differs(record.id, f) for f in same] == [[]] * len(same)
    assert manager.form_differs(record.id, form(level=90, class_name="Witch")) == ["level", "class_name"]
    assert manager.form_differs(record.id, form(seed_code="OTHER")) == ["seed_code"]
    assert manager.form_differs(record.id, continued(focus={"kind": "slot", "slot": "Boots"})) == ["focus"]
    record.cancel = True
    wait(lambda: record.status != "running")


class FakePool:
    """run_tasks' answers by task name."""

    def __init__(self, **answers):
        self.answers, self.asked = answers, []

    def run_tasks(self, tasks):
        self.asked += tasks
        return [self.answers[name.split(":")[1]] for name, _ in tasks]


class FloorRun:
    def __init__(self, pool, final):
        self.web_pool, self.notes, self.final, self.events = pool, [], final, []
        self.payload = {"request": {"seed_code": "BEST", "level": 95, "origin": None}, "prices": 1}
        self.start_build = {"request": {"seed_code": "START", "origin": {"central_skill": "Spark"}}, "skip": lambda: False}

    def emit(self, kind, **data):
        self.events.append((kind, data))

    floor_key = staticmethod(lambda final: (final["short"], -final["dps"]))


def test_the_starting_build_comes_back_when_the_edit_makes_it_the_better_one():
    start = {"dps": 100.0, "short": 0.0}
    pool = FakePool(seed_task={"skeleton": {"main_skill": "Spark"}, "notes": []}, seed_finalize_task=start)
    run = FloorRun(pool, {"dps": 900.0, "short": 0.4})
    assert runs_module.at_least_start(run, run.final) is start and start["floor_kept"] and "started from" in run.notes[0]
    asked = pool.asked[0][1]["payload"]
    assert asked["request"]["seed_code"] == "START" and asked["request"]["level"] == 95 and run.payload["request"]["seed_code"] == "BEST"
    better = FloorRun(pool, {"dps": 101.0, "short": 0.0})
    assert runs_module.at_least_start(better, better.final) is better.final and not better.notes


def test_a_starting_build_the_edit_rules_out_is_said_not_lost():
    pool = FakePool(seed_task={"skeleton": None, "notes": ["your PoB code's ascendancy (Lich) isn't one the request allows"]})
    run = FloorRun(pool, {"dps": 5.0, "short": 0.0})
    assert runs_module.at_least_start(run, run.final) is run.final
    assert "Lich" in run.notes[0] and "saved result" in run.notes[0]


# A2: the best build found before an edit outlives the search after it ----------------------------------------------------

def test_a_crash_after_an_edit_delivers_the_best_build_before_it(monkeypatch, tmp_path):
    good = {"code": "GOOD", "dps": {"full": 123456}, "notes": ["Your PoB code measured 5."]}
    script = Script(monkeypatch, tmp_path, good, RuntimeError("worker died (simulated)"))
    record = script.manager.start(form(name="first"))
    wait(lambda: len(script.calls) == 1)
    script.manager.update(record.id, form(name="renamed", max_buttons=3), form(name="first"))
    wait(lambda: record.status != "running")
    view = record.view()
    assert view["status"] == "error" and "worker died" in view["error"], "the failure is still said"
    result = view["result"]
    assert result["code"] == "GOOD" and result["dps"]["full"] == 123456
    assert result["notes"][0].startswith("WARNING: the search failed after your edit (RuntimeError: worker died (simulated))")
    assert result["rescued"]["crashed"] and result["rescued"]["changed"] == ["max_buttons"]
    # its rows were judged by the request before the edit, so that's the request it names (with the latest name)
    assert result["request"]["max_buttons"] is None and result["request"]["name"] == "renamed"
    assert result["evaluations"] == 10
    assert json.loads((tmp_path / result["saved_as"]).read_text(encoding="utf-8"))["code"] == "GOOD", "and it is saved"


def test_no_build_after_an_edit_delivers_the_one_before_it(monkeypatch, tmp_path):
    none = {"status": "infeasible", "feasible": False, "reasons": ["no legal weapon"], "code": None}
    script = Script(monkeypatch, tmp_path, {"code": "GOOD"}, none)
    record = script.manager.start(form())
    wait(lambda: len(script.calls) == 1)
    script.manager.update(record.id, form(max_buttons=1), form())
    wait(lambda: record.status != "running")
    assert record.status == "done" and record.result["code"] == "GOOD"
    assert "no legal weapon" in record.result["notes"][0] and record.result["rescued"]["crashed"] is False
    assert not any("edited 1 time" in n for n in record.result["notes"])


def test_two_edits_in_a_row_keep_the_first_searchs_build(monkeypatch, tmp_path):
    # the second search was stopped by the next edit before it had a build: the third goes on from the first one's
    script = Script(monkeypatch, tmp_path, {"code": "GOOD"}, {"code": None, "status": "stopped"}, {"code": "LAST"})
    record = script.manager.start(form())
    wait(lambda: len(script.calls) == 1)
    script.manager.update(record.id, form(max_buttons=3), form())
    wait(lambda: len(script.calls) == 2)
    script.manager.update(record.id, form(max_buttons=4), form(max_buttons=3))
    wait(lambda: record.status != "running")
    assert [c["request"].seed_code for c in script.calls] == [None, "GOOD", "GOOD"] and record.result["code"] == "LAST"


def test_a_crash_with_another_edit_waiting_goes_on_with_it(monkeypatch, tmp_path):
    script = Script(monkeypatch, tmp_path, {"code": "GOOD"}, RuntimeError("boom"), {"code": "LAST"})
    record = script.manager.start(form())
    wait(lambda: len(script.calls) == 1)
    script.manager.update(record.id, form(max_buttons=3), form())
    wait(lambda: len(script.calls) == 2)
    script.manager.update(record.id, form(max_buttons=4), form(max_buttons=3))
    wait(lambda: record.status != "running")
    assert record.status == "done" and record.error is None and record.result["code"] == "LAST"
    assert script.calls[2]["request"].seed_code == "GOOD" and script.calls[2]["request"].max_buttons == 4


def test_a_first_search_that_crashes_is_still_an_error(monkeypatch, tmp_path):
    script = Script(monkeypatch, tmp_path, RuntimeError("boom"))
    record = script.manager.start(form())
    wait(lambda: record.status != "running")
    assert record.status == "error" and record.result is None and "boom" in record.error


# After an edit, the budget still counts what the search bought ------------------------------------------------------------

def test_an_ordinary_runs_carried_items_keep_their_price(monkeypatch, tmp_path):
    from builder.search.gear import SEED_YOURS, seed_item_label

    rare = {"name": "Doom Loop", "base": "Sapphire Ring", "price": 12.0, "confidence": "rare model", "rare": True}
    script = Script(monkeypatch, tmp_path, {"code": "GOOD", "gear": {"Ring 1": rare}, "skeleton": {"main_skill": "Arc"}}, {"code": "LAST"})
    record = script.manager.start(form(budget={"divines": 20}))
    wait(lambda: len(script.calls) == 1)
    script.manager.update(record.id, form(budget={"divines": 20}, max_buttons=3), form(budget={"divines": 20}))
    wait(lambda: record.status != "running")
    carried = script.calls[1]["request"].origin
    price, label = seed_item_label("Ring 1", "Sapphire Ring", "RARE", carried)
    assert price == 12.0 and "before your edit" in label and label != SEED_YOURS, "the search's own rare counted as the user's, free"
    assert carried.central_skill is None, "the search still chooses the central skill"
    assert record.result["request"]["origin"] is None, "it is the search's own bookkeeping, not the user's request"
