"""GEM12 (UI14's sweep, the manager 16 Dec 04:00): "N% increased / reduced Broken Stance Magnitude" scales the
magnitude models.broken_stance_model deals (before, nothing read it: an UNDERCOUNT on a Smooth / Dreaming Quarterstaff)."""

from __future__ import annotations

import pytest

from builder.search import models, r10_gem12


def test_the_lines_are_summed_by_meaning():
    inc, how = r10_gem12.stance_magnitude_inc(["50% increased Broken Stance Magnitude", "10% reduced Broken Stance Magnitude",
                                               "20% increased Daze Buildup"])
    assert inc == 40.0 and "+50%" in how and "-10%" in how
    assert r10_gem12.stance_magnitude_inc(["20% increased Daze Buildup"]) == (0.0, "")


def test_fifty_percent_increased_scales_the_dps_by_one_and_a_half():
    plain, _ = models.broken_stance_model(10_000.0, 1.0, 0.5, 2.0, 0.8)
    more, notes = models.broken_stance_model(10_000.0, 1.0, 0.5, 2.0, 0.8,
                                             magnitude_inc=(50.0, "Broken Stance Magnitude +50% (the build's lines)"))
    assert plain > 0 and more == pytest.approx(plain * 1.5)
    assert "x1.50" in notes[0]["basis"]


def test_no_daze_still_means_zero_whatever_the_magnitude():
    dps, _ = models.broken_stance_model(10_000.0, 1.0, 0.0, 2.0, 0.8, magnitude_inc=(50.0, "x"))
    assert dps == 0.0
