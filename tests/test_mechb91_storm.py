"""MECHB91: Elemental Storm's rate exposed for MECH-A's bar readers (models.STORM_RATES_ATTR; MECH127's fix 4). Pure."""
import pytest

from builder.search import models


def test_the_storm_entry_gives_storms_up_and_hits_a_second():
    rate, up, hits, how = models.storm_rate_entry(0.25, 5.0, "x")
    assert (rate, up, how) == (0.25, 1.25, "x") and hits == pytest.approx(1.25 / models.STORM_INTERVAL)
    assert models.storm_rate_entry(-1.0, 5.0, "none")[:3] == (0.0, 0.0, 0.0)
