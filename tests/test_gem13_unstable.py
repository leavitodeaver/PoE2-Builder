"""R10 GEM13 (16 Dec 2026): Unstable Ground: the boss takes 20% increased Damage while on the supported Slam's Jagged
Ground, at the build's Jagged Ground share (r10_gem13)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import r10_gem13

MAIN = SimpleNamespace(name="Earthquake", group=1)


def test_damage_taken_at_the_jagged_share():
    mods, notes = r10_gem13.unstable_10(MAIN, 0.4, "Earthquake's patches", 20.0)
    assert mods[0]["name"] == "DamageTaken" and mods[0]["type"] == "INC" and mods[0]["enemy"]
    assert mods[0]["value"] == pytest.approx(8.0)
    mods, notes = r10_gem13.unstable_10(MAIN, 0.0, "", 20.0)
    assert mods == [] and "no Jagged Ground source" in notes[0]["basis"]
