"""MECHR22: "N% chance to Crush on Hit" (PoB parses none): the boss Crushed 1 - e^(-4 s x chance x hits a second) of the
fight, handed to PoB as EnemyPhysicalDamageReduction -15 x that share. Pure: no PoB."""
import math

from builder import rules10
from builder.search import mechr1


def _on(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


def test_reads_and_sums_the_line(monkeypatch):
    assert mechr1.crush_chance(["25% chance to Crush on Hit", "15% chance to Crush on Hit"]) == 40.0
    assert mechr1.crush_chance(["80% chance to Crush on Hit", "50% chance to Crush on Hit"]) == 100.0
    assert mechr1.crush_chance(["Crushes Enemies on Hit"]) == 0.0  # (PoB's own always-on line: not this model's)


def test_uptime_from_the_builds_hits(monkeypatch):
    _on(monkeypatch)
    pdr, notes = mechr1.crush_chance_model(["25% chance to Crush on Hit"], 2.0, "test")
    up = 1 - math.exp(-4.0 * 0.25 * 2.0)
    assert abs(pdr + 15 * up) < 1e-9 and notes[0]["value"] == f"{up:.0%}"


def test_no_hits_no_crush_and_no_line_nothing(monkeypatch):
    _on(monkeypatch)
    pdr, notes = mechr1.crush_chance_model(["25% chance to Crush on Hit"], 0.0, "test")
    assert pdr == 0.0 and "no hits" in notes[0]["basis"]
    assert mechr1.crush_chance_model([], 5.0, "test") == (0.0, [])


def test_always_crushed_adds_nothing_and_styrn_joins_independent(monkeypatch):
    _on(monkeypatch)
    pdr, notes = mechr1.crush_chance_model(["25% chance to Crush on Hit"], 2.0, "t", always="Styrn's on the main")
    assert pdr == 0.0 and "adds nothing" in notes[0]["basis"]
    alone, _ = mechr1.crush_chance_model(["25% chance to Crush on Hit"], 2.0, "t")
    beside, _ = mechr1.crush_chance_model(["25% chance to Crush on Hit"], 2.0, "t", other_up=0.5)
    assert abs(beside - alone * 0.5) < 1e-9
