"""RAMP16 (coverage, the whole ranking's top unclaimed templates): each stat the RAMP16 entries close is covered for its
skill by RAMP16's entry, and the models it names read the skill. Engine-free."""
import pytest

from builder.ledger import coverage
from builder.search import models


@pytest.mark.parametrize("stat, skill", [("is_hazard", "Permafrost Bolts")])
def test_ramp16_covered(stat, skill):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and "ramp16" in got[1], got


def test_permafrost_bolts_is_read_as_a_hazard_skill():
    assert "Permafrost Bolts" in models.HAZARD_SKILLS and "Permafrost Bolts" in models.HAZARD_CHILLERS
    assert callable(models.escalating_mayhem_model) and callable(models.hazard_slow_mods)
