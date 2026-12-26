"""MISSING13's small faults that need no Path of Building."""
from __future__ import annotations

import pytest

from builder import ledger


@pytest.mark.parametrize("line, right", [
    ("Leeches 5.9% of Physical Damage as Life", "Leeches 5.9% of Physical Attack Damage as Life"),
    ("Leeches 0.5% of Physical Damage as Life", "Leeches 0.5% of Physical Attack Damage as Life"),
    ("Leeches (0.5-1.3)% of Physical Damage as Mana", "Leeches (0.5-1.3)% of Physical Attack Damage as Mana"),
    ("Leeches 6% of Physical Damage as Mana", "Leeches 6% of Physical Attack Damage as Mana")])
def test_u243_a_corrected_leech_line_keeps_its_number(line, right):
    """(E2's U243) The correction rounded 5.9% to 6% and an essence's 0.5% to 0."""
    assert ledger.wrong(line)[1] == right


def test_u243_a_third_of_eleven_is_no_whole_number():
    line = "11% of Chaos Damage from Hits taken as Damage of a random Element"
    assert ledger.translate(line)[1] == [f"3.67% of Chaos Damage from Hits taken as {e} Damage" for e in ("Fire", "Cold", "Lightning")]
    assert ledger.translate(line.replace("11", "15"))[1][0].startswith("5% of ")
