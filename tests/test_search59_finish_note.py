"""(SEARCH59; JEWEL14's POE2T0345 via the manager 3 Dec 19:29) A finish that does not settle must not crash writing the
result: SEARCH46's note went into the result's "assumptions" as a plain string, and Run.result read every entry by key
(TypeError: string indices must be integers): the gate's whole run was lost. Pure: an unsettled finish on a fake build
(test_search46_finish's), its note through every reader of "assumptions" that writes the result."""
import json
import math
from types import SimpleNamespace

from builder.report.checklist import checklist
from builder.search import inner
from builder.search.run import Run, assumption_notes


class FakeBuild:
    def __init__(self, dps):
        self.dps, self.score, self.stats = dps, math.log(dps), {}
        self.objective = SimpleNamespace(dps=lambda stats: self.dps)

    def snapshot(self):
        return {"dps": self.dps, "score": self.score}

    def restore(self, snap):
        self.dps, self.score = snap["dps"], snap["score"]


def _unsettled_search():
    build = FakeBuild(143_558.0)
    seq = [174_402.0, 149_041.0, 146_310.0, 174_000.0, 149_000.0, 174_100.0, 149_100.0, 174_200.0]

    def one_pass():
        build.dps = seq.pop(0)
        build.score = math.log(build.dps)
    search = SimpleNamespace(build=build)
    inner.finish_to_rest(search, one_pass)
    return search


def _run() -> Run:
    run = Run.__new__(Run)
    run.unfinished, run.best = [], None
    run.should_cancel = lambda: False
    run.request = SimpleNamespace(focus=None)
    return run


def test_an_unsettled_finish_writes_its_result():
    search = _unsettled_search()
    assert search.finish_at_rest is False and search.finish_note  # (the case that crashed)
    entry = inner.finish_note_entry(search.finish_note)
    assert set(entry) >= {"label", "value", "basis", "confidence"}
    final = {"assumptions": [{"label": "Standing still", "value": "not counted", "basis": "b", "confidence": "MEDIUM"},
                             entry]}
    notes = assumption_notes(final["assumptions"])  # (Run.result's own loop)
    assert len(notes) == 2 and "The finish did not settle" in notes[1] and search.finish_note in notes[1]
    _run().unfinished_rows(final)  # (reads every entry's label)
    items = checklist({"assumptions": final["assumptions"], "play_guide": []})
    assert any(i["title"].startswith("The finish did not settle") for i in items)
    json.dumps({"assumptions": final["assumptions"], "notes": notes})  # (the result file is written as JSON)


def test_a_plain_string_assumption_is_kept_as_a_note_not_a_crash():
    assert assumption_notes(["the finish did not settle: two states"]) == ["* the finish did not settle: two states"]
