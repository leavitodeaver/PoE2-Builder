"""(MECHR31) Opening Blow damage lines: PoB parses none; read as mods under the enemy's FullLife condition."""
from builder import rules10
from builder.search import mechr1


def test_lines_become_full_life_mods(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    mods, notes = mechr1.opening_blow_mods(["Opening Blows deal 24% increased Damage",
                                            " Opening Blows deal 60% increased Damage",
                                            "Opening Blows have 45% increased Critical Damage Bonus", "unrelated"])
    by = {m["name"]: m for m in mods}
    assert by["Damage"]["value"] == 84 and by["Damage"]["type"] == "INC"
    assert by["CritMultiplier"]["value"] == 45
    assert all(m["enemyCondition"] == "FullLife" for m in mods)
    assert notes and "84% increased Damage" in notes[0]["value"]


def test_nothing_without_a_line_or_under_0_5(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert mechr1.opening_blow_mods(["50% increased Opening Blow Threshold"]) == ([], [])
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert mechr1.opening_blow_mods(["Opening Blows deal 24% increased Damage"]) == ([], [])
