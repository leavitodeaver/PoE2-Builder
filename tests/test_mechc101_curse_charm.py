"""(MECHC101; the manager 6 Dec 04:25 from RAMP17) "Used when you become Cursed" charms fire from the curses the build
lays on itself (Soul Mantle's totem deaths, reflected curses), not 0 (flasks.self_curse_events' note)."""
import math
from dataclasses import replace

import pytest

from builder.search import flasks

TRIGGER = "Used when you become Cursed"


def test_self_curse_events_count_new_curses_only():
    rate, how = flasks.self_curse_events([("Vulnerability", 0.9, 6.0)], 0.0, False)
    assert rate == pytest.approx(0.15) and "Vulnerability reflected onto you once a recast" in how
    rate, how = flasks.self_curse_events([], 0.5, False)
    assert rate == pytest.approx(0.5 * math.exp(-0.5 * 6 / 5)) and "Soul Mantle" in how
    assert flasks.self_curse_events([("Vulnerability", 0.9, 6.0)], 0.5, True) == (0.0, "immune to Curses")
    assert flasks.self_curse_events([], 0.0, False) == (0.0, "")


def test_a_become_cursed_charm_fires_at_the_builds_own_curses():
    gain = flasks.Charges()
    none, none_how = flasks.trigger_rate(TRIGGER, gain)
    assert none == 0.0 and "no pinnacle boss curses you" in none_how
    cursed = replace(gain, self_curses=0.15, self_curses_how="Vulnerability reflected onto you once a recast, 0.150/s")
    rate, how = flasks.trigger_rate(TRIGGER, cursed)
    assert rate == pytest.approx(0.15) and "lay on yourself" in how



def test_charges_of_reads_the_builds_self_curses(monkeypatch):
    """(MECHC102) Charges.of carries build.self_curses (set by Assumptions.models before its first Charges.of)."""
    monkeypatch.setattr(flasks, "banner_flask", lambda build, data: {})
    monkeypatch.setattr(flasks.Charges, "from_bridge", classmethod(lambda cls, *a, **k: cls()))

    class B:
        self_curses = (0.2, "Soul Mantle")

        def call(self, *a, **k):
            return {}

    got = flasks.Charges.of(B())
    assert got.self_curses == pytest.approx(0.2) and got.self_curses_how == "Soul Mantle"
