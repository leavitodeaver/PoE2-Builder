"""SEARCHB33 row 4 (FIXUP11's search33, POE2T31749): with SIDE_SUPPORTS on, a kept move's settle dropped the build to
the infeasible score between rounds and the side pass's later rounds lifted it back only part way; nothing restored the
start. Gems.optimize_supports now goes back to a non-main group pass's start (snapshot after its opening settle) when the
pass ends lower. Pure: SEARCH68's stand-in Gems with a stand-in build."""
from __future__ import annotations

from builder.search import gems as gems_module
from tests.test_search68_meta_support_settle import _gems


class Build:
    def __init__(self):
        self.score, self.restored = -100.09, []

    def snapshot(self):
        return {"score": self.score}

    def restore(self, snap):
        self.restored.append(snap["score"])
        self.score = snap["score"]


def _run(monkeypatch, scores, switch=True):
    monkeypatch.setattr(gems_module, "SIDE_SUPPORTS", True)
    monkeypatch.setattr(gems_module, "SUPPORT_PASS_RESTORE", switch)
    g, log = _gems(kept_rounds=len(scores))
    g.build = Build()
    steps = iter(scores)
    inner = g.supports_round

    def supports_round(full_sweep=False, meta=False, granted=None):
        kept = inner(full_sweep, meta, granted)
        if kept and meta:
            g.build.score = next(steps)
        return kept

    g.supports_round = supports_round
    g.optimize_supports(float("inf"), rounds=5, allow_sweep=False)
    return g


def test_a_pass_ending_lower_goes_back_to_its_start(monkeypatch):
    g = _run(monkeypatch, [-1_000_108.76, -106.69])
    assert g.build.score == -100.09 and g.build.restored == [-100.09]
    assert g.pass_restored == [(None, -100.09)]


def test_a_pass_ending_higher_is_kept(monkeypatch):
    g = _run(monkeypatch, [-1_000_108.76, -99.5])
    assert g.build.score == -99.5 and g.build.restored == []


def test_the_switch_off_is_as_before(monkeypatch):
    g = _run(monkeypatch, [-1_000_108.76, -106.69], switch=False)
    assert g.build.score == -106.69 and g.build.restored == []
