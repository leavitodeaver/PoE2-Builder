"""MECHB106 (MECH-A's note via the manager, 5 Dec 05:49): a global 'Hits have N% chance to treat Enemy Monster Elemental
Resistance values as inverted' line is a ROW on Guided Meteoric Shrine's meteor (UNVERIFIED whether it reaches it;
R70-5: the meteor isn't scaled by your modifiers); the headline is unchanged. Engine-free."""
import pytest

from builder.search import models

SHRINE = "Grants effect of Guided Meteoric Shrine"
LINE = "Hits have 20% chance to treat Enemy Monster Elemental Resistance values as inverted"


def _shrine_texts():
    assert models.GUIDED_SHRINE.search(SHRINE)
    return [SHRINE]


def test_the_inverted_line_is_a_row_and_the_headline_stays():
    base = _shrine_texts()
    mods, notes = models.guided_meteor_model(base, 80, 50.0)
    mods2, notes2 = models.guided_meteor_model(base + [LINE], 80, 50.0)
    assert mods2 == mods and notes2[0]["value"] == notes[0]["value"]
    # c 20%, r 50%: (0.8 x 0.5 + 0.2 x 1.5) / 0.5 = 1.4
    assert "x1.400" in notes2[0]["basis"] and "UNVERIFIED" in notes2[0]["basis"]
    assert "Row (UNVERIFIED" not in notes[0]["basis"]


def test_no_row_at_zero_resistance():
    base = _shrine_texts()
    assert "Row (UNVERIFIED" not in models.guided_meteor_model(base + [LINE], 80, 0.0)[1][0]["basis"]
