"""SEARCH57 (SEARCHB17's find via the manager): a side group's idle sweep is repeated once the score moves 5% on the
score's own scale (log1p(DPS) - penalty: a DPS move of x1.05), not 5% of the absolute score, with
POE2_SEARCH_RESWEEP_LOG=1 (opt-in until gated); the default keeps the old reading. Pure."""
import math

from builder.search import gems


def test_a_five_percent_dps_move_counts_at_any_score(monkeypatch):
    monkeypatch.setattr(gems, "SIDE_RESWEEP_LOG", True)
    for dps, penalty in ((160_000.0, 0.0), (13_110.0, 101.83), (1.0, 0.7)):
        idle = math.log1p(dps) - penalty
        assert gems.side_unmoved(math.log1p(dps * 1.04) - penalty, idle)
        assert not gems.side_unmoved(math.log1p(dps * 1.10) - penalty, idle)


def test_the_old_reading_was_scale_bound(monkeypatch):
    monkeypatch.setattr(gems, "SIDE_RESWEEP_LOG", False)
    idle = math.log1p(160_000.0)  # (~12.0: 5% of it is 0.6, a DPS move of x1.82)
    assert gems.side_unmoved(math.log1p(160_000.0 * 1.5), idle)
    idle = math.log1p(13_110.0) - 101.83  # (a penalised -92.3: even x10 DPS reads unmoved)
    assert gems.side_unmoved(math.log1p(131_100.0) - 101.83, idle)


def test_the_default_is_the_old_reading():
    assert gems.SIDE_RESWEEP_LOG is False  # (POE2_SEARCH_RESWEEP_LOG unset in the test run)
