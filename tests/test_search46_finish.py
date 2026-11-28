"""(SEARCH46) THE MANAGER'S INTERIM RULING 28 Nov 03:45: a finish that does not come to rest within its cap takes the
LOWER of its last two readings, labelled "the finish did not settle: two states, the lower shown" with both (2b75e's
finish oscillates: 143,558 -> 174,402 -> 149,041 -> 146,310, POE2T9381). Pure: a fake build with snapshot / restore."""
import math
from types import SimpleNamespace

from builder.search import inner


class FakeBuild:
    def __init__(self, dps):
        self.dps, self.score, self.stats, self.restores = dps, math.log(dps), {}, 0
        self.objective = SimpleNamespace(dps=lambda stats: self.dps)

    def snapshot(self):
        return {"dps": self.dps, "score": self.score}

    def restore(self, snap):
        self.dps, self.score = snap["dps"], snap["score"]
        self.restores += 1


def _search(start, readings):
    build = FakeBuild(start)
    seq = list(readings)

    def one_pass():
        build.dps = seq.pop(0)
        build.score = math.log(build.dps)
    return SimpleNamespace(build=build), one_pass


def test_an_unsettled_finish_goes_back_to_the_lower_state_when_the_last_pass_read_higher():
    search, one_pass = _search(143_558.0, [174_402.0, 146_310.0, 149_041.0])  # (finalize: one pass already run)
    assert inner.finish_to_rest(search, one_pass, done=1) == [174_402.0, 146_310.0, 149_041.0]
    assert not search.finish_at_rest and search.finish_passes == inner.FINISH_PASSES
    assert search.build.dps == 146_310.0 and search.build.restores == 1  # (the state before the last pass, put back)
    assert search.finish_note.startswith("the finish did not settle: two states, the lower shown")
    assert "146,310 shown" in search.finish_note and "149,041" in search.finish_note


def test_an_unsettled_finish_keeps_the_last_state_when_it_is_the_lower():
    search, one_pass = _search(100.0, [143_558.0, 174_402.0, 149_041.0, 146_310.0])  # (gate4: done=0, the real order)
    inner.finish_to_rest(search, one_pass)
    assert search.build.dps == 146_310.0 and search.build.restores == 0
    assert "the lower shown (DPS 146,310 shown; the other state read 149,041" in search.finish_note


def test_a_settled_finish_has_no_note_and_takes_no_snapshot_back():
    search, one_pass = _search(100.0, [143.6, 174.4, 174.45])
    inner.finish_to_rest(search, one_pass)
    assert search.finish_at_rest and search.finish_note is None and search.build.restores == 0


def test_without_a_snapshot_the_note_says_the_last_state_is_shown():
    build = SimpleNamespace(score=math.log(100.0), stats={}, dps=100.0)
    build.objective = SimpleNamespace(dps=lambda stats: build.dps)
    seq = [120.0, 110.0, 130.0]

    def one_pass():
        build.dps = seq.pop(0)
        build.score = math.log(build.dps)
    search = SimpleNamespace(build=build)
    inner.finish_to_rest(search, one_pass, done=1)
    assert build.dps == 130.0 and "the LAST (the lower could not be put back) shown" in search.finish_note
