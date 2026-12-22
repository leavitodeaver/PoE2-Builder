"""(UI10, 21 Dec 2026) FRESH_AUDIT's findings on the web page and its server, lost work first. One section per finding.
No PoB: the search is a stand-in (as in test_web.py), and the page runs in headless Edge (no window)."""

import json
import pathlib
import threading
import time
from types import SimpleNamespace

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
    stop, except the last one and any marked "at_once"."""

    def __init__(self, monkeypatch, tmp_path, *ends):
        self.ends, self.calls = list(ends), []
        monkeypatch.setattr(runs_module, "web_run", self.run)
        monkeypatch.setattr(runs_module, "RESULTS_DIR", tmp_path)
        self.manager = RunManager(NoPrices())

    def run(self, request, prices=None, workers=1, seconds=None, on_event=None, should_cancel=None, start=None,
            known=None, **more):
        self.calls.append({"request": request, "start": start, "seconds": seconds, "known": known, **more})
        index = len(self.calls) - 1
        end = self.ends[index]
        if index < len(self.ends) - 1 and not (isinstance(end, dict) and end.get("at_once")):
            while not should_cancel():
                time.sleep(0.01)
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


class FloorRun:
    """What at_least_start reads of a run: its rank (short, then DPS), its requirement rows and its notes."""

    start_judged = None
    before: tuple = ()  # the requirements the start broke before the edit too

    def __init__(self, **rows):
        self.notes, self.floor_check = [], {"kept_seed": False}
        self.start_build = {"request": {"seed_code": "START", "origin": {"kind": "continue"}}}
        checks = [SimpleNamespace(label=label, requested="none", delivered=of, ok=False) for label, of in rows.items()]
        self.ctx = SimpleNamespace(budget=50.0, compiled=SimpleNamespace(
            penalties=[], soft_penalties=[], check=lambda facts: [c for c in checks if c.delivered in facts["has"]]))

    def not_compared(self, what, why=None):
        self.notes.insert(0, f"NOT COMPARED with {what}: {why or 'late'}")
        return {"compared": False, "why": why or "late"}

    def newly_broken(self, breaks):
        return {label: why for label, why in breaks.items() if label not in self.before}

    floor_key = staticmethod(lambda final: (final["short"], -final["dps"]))


def built(dps, short=0.0, has=(), spent=1.0) -> dict:
    return {"dps": dps, "short": short, "facts": {"has": list(has)}, "spent": spent}


def test_the_starting_build_comes_back_when_the_edit_makes_it_the_better_one():
    run, start, found = FloorRun(), built(100.0), built(900.0, short=0.4)
    assert runs_module.at_least_start(run, found, start) is start and start["floor_kept"] and "started from" in run.notes[0]
    assert run.floor_check["start"]["kept"] and run.floor_check["kept_seed"] is False, "the search's own floor stays noted"
    run, better = FloorRun(), built(101.0)
    assert runs_module.at_least_start(run, better, built(100.0)) is better and not run.notes
    assert run.floor_check["start"]["compared"] and not run.floor_check["start"]["kept"]


def test_a_starting_build_the_edit_rules_out_is_said_not_lost():
    found = built(5.0)
    run = FloorRun()
    assert runs_module.at_least_start(run, found, {"ruled_out": ["your PoB code's ascendancy (Lich) isn't one the request allows"]}) is found
    assert "Lich" in run.notes[0] and "saved result" in run.notes[0]
    # one the edited request bans something in: far more DPS doesn't bring it back
    run = FloorRun(Banned="Mageblood")
    assert runs_module.at_least_start(run, found, built(900.0, has=["Mageblood"])) is found and "Mageblood" in run.notes[0]
    # ... nor one over the edited budget
    run = FloorRun()
    assert runs_module.at_least_start(run, found, built(900.0, spent=80.0)) is found and "Budget" in run.notes[0]
    # one it missed before the edit too was no reason then and is none now (real PoB, POE2T18958: a 30-DPS build lost to 1.63)
    run, start = FloorRun(Buttons="6"), built(900.0, has=["6"])
    run.before = ("Buttons",)
    assert runs_module.at_least_start(run, found, start) is start
    # a requirement both break rules out neither
    run, start = FloorRun(Buttons="6"), built(900.0, has=["6"])
    assert runs_module.at_least_start(run, built(5.0, has=["6"]), start) is start and "doesn't meet" not in run.notes[0]


def test_a_result_is_never_held_back_for_the_starting_build():
    from builder.pob.pool import GaveUp, WorkerError

    found = built(5.0)
    for late in (None, GaveUp("late")):
        run = FloorRun()
        assert runs_module.at_least_start(run, found, late) is found
        assert run.notes[0].startswith("NOT COMPARED with the build you started from") and run.floor_check["start"]["compared"] is False
        assert not runs_module.start_compared({"floor": run.floor_check})
    run = FloorRun()
    assert runs_module.at_least_start(run, found, WorkerError("boom")) is found and "failed" in run.notes[0]
    # no build of its own: the starting build is the answer, whatever it misses (partial beats empty)
    run, start = FloorRun(Banned="Mageblood"), built(9.0, has=["Mageblood"])
    assert runs_module.at_least_start(run, WorkerError("boom"), start) is start and "Mageblood" in run.notes[0]


# The scores this server already has -----------------------------------------------------------------------------------

def test_scores_go_from_search_to_search_and_to_the_next_continue(monkeypatch, tmp_path):
    ends = [{"code": "ONE", "_scores": {"seed": "start's score", "best": "ONE's score"}},
            {"code": "TWO", "_scores": {"seed": "ONE's score", "best": "TWO's score"}}]
    script = Script(monkeypatch, tmp_path, *ends)
    record = script.manager.start(continued(), source=form())
    wait(lambda: len(script.calls) == 1)
    script.manager.update(record.id, form(max_buttons=3), form())
    wait(lambda: record.status != "running")
    first, second = script.calls
    assert first["known"] is None and first["start"] is None
    assert second["known"] == "ONE's score" and second["request"].seed_code == "ONE"
    assert second["start"]["known"] == "start's score" and second["start"]["request"]["seed_code"] == "START"
    # the saved result holds no score, and a Continue from it begins with the one kept in memory
    name = record.result["saved_as"]
    assert "_scores" not in record.result and "_scores" not in json.loads((tmp_path / name).read_text(encoding="utf-8"))
    script.ends.append({"code": "THREE"})
    again = continued(seed_code="TWO", origin={"kind": "continue", "result": name})
    record = script.manager.start(again, source=form())
    wait(lambda: record.status != "running")
    assert script.calls[2]["known"] == "TWO's score"
    # (a request that only names that result, not made by the Continue route, may hold another code)
    script.ends.append({"code": "FOUR"})
    record = script.manager.start(again)
    wait(lambda: record.status != "running")
    assert script.calls[3]["known"] is None


def test_a_search_ended_before_its_check_leaves_it_to_the_next_one(monkeypatch, tmp_path):
    # only the minutes changed, so builds rank as before; but the first search never held its build against the start
    for floor, asked in (({"compared": False}, True), ({"kept_seed": False}, False)):
        script = Script(monkeypatch, tmp_path, {"code": "ONE", "floor": floor}, {"code": "TWO"})
        record = script.manager.start(continued(effort_minutes=30), source=form())
        wait(lambda: len(script.calls) == 1)
        script.manager.update(record.id, form(effort_minutes=1), form())
        wait(lambda: record.pending is None and (record.status != "running" or len(script.calls) == 2))
        wait(lambda: record.status != "running")
        if len(script.calls) == 2:
            assert (script.calls[1]["start"] is not None) is asked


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

def test_an_items_label_doesnt_grow_with_every_run():
    """AUDIT107: "kept from your earlier result (this run, before your edit) (yours (from your PoB code))", once more per edit."""
    from builder.search.gear import SEED_YOURS, seed_item_label

    def origin(confidence, price=3.0):
        items = {"Ring 1": {"name": "X", "base": "Ring", "price": price, "confidence": confidence}}
        return SimpleNamespace(result="b.json", items=items)

    assert seed_item_label("Ring 1", "Ring", "RARE", origin("rare model"))[1] == "kept from your earlier result b.json (rare model)"
    for label in (SEED_YOURS, "kept from your earlier result a.json (rare model)"):
        assert seed_item_label("Ring 1", "Ring", "RARE", origin(label)) == (3.0, label)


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
