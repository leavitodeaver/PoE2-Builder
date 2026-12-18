"""MECHR22: "N% increased Magnitude of Critical Weakness inflicted" scales each Critical Weakness stack's Critical Hit
Chance (PoB parses none). Pure: no PoB."""
from builder import rules10
from builder.search import models


def test_reads_the_lines():
    assert models.critical_weakness_magnitude(["50% increased Magnitude of Critical Weakness inflicted",
                                               "10% reduced Magnitude of Critical Weakness"]) == 40.0
    assert models.critical_weakness_magnitude(["Inflicts Critical Weakness on Hit"]) == 0.0


def test_each_stack_scaled(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    plain, _ = models.critical_weakness_mods((5.0, "test"), 2.0)
    more, notes = models.critical_weakness_mods((5.0, "test"), 2.0, 50.0)
    assert abs(plain[0]["value"] - 2.5) < 1e-9 and abs(more[0]["value"] - 3.75) < 1e-9  # (5 x 1% x 1.5 / 2.0)
    assert "x1.50" in notes[0]["value"]
