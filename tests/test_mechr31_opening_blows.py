"""(MECHR31) Opening Blow damage lines read as mods under the enemy's FullLife condition; (MECHR42) only where no ledger
rewrite already reads the line (tread-b-opening-blows-damage / tree10-c's Critical Damage Bonus entry: a double model
before, real PoB POE2T34652)."""
from builder import ledger, rules10
from builder.search import mechr1


def test_lines_no_entry_covers_become_full_life_mods(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(ledger, "translate", lambda line, tree=False: None)  # (no rewrite: this model's own reading)
    mods, notes = mechr1.opening_blow_mods(["Opening Blows deal 24% increased Damage",
                                            " Opening Blows deal 60% increased Damage",
                                            "Opening Blows have 45% increased Critical Damage Bonus", "unrelated"])
    by = {m["name"]: m for m in mods}
    assert by["Damage"]["value"] == 84 and by["Damage"]["type"] == "INC"
    assert by["CritMultiplier"]["value"] == 45
    assert all(m["enemyCondition"] == "FullLife" for m in mods)
    assert notes and "84% increased Damage" in notes[0]["value"]


def test_lines_the_ledger_rewrites_are_left_to_it(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    lines = ["Opening Blows deal 24% increased Damage", "Opening Blows deal 60% increased Damage",
             "Opening Blows have 45% increased Critical Damage Bonus"]
    assert all(ledger.translate(t, tree=True) for t in lines)  # (the tree rewrites exist on main)
    mods, notes = mechr1.opening_blow_mods(lines)
    assert mods == [] and notes[0]["value"] == 0 and "ledger" in notes[0]["basis"]


def test_a_line_no_entry_matches_is_still_read(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    text = "Opening Blows deal 24.5% increased Damage"  # (the entries' patterns take whole numbers only)
    assert not ledger.translate(text, tree=True) and not ledger.translate(text)
    mods, _ = mechr1.opening_blow_mods([text, "Opening Blows deal 60% increased Damage"])
    assert [m["value"] for m in mods if m["name"] == "Damage"] == [24.5]


def test_nothing_without_a_line_or_under_0_5(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert mechr1.opening_blow_mods(["50% increased Opening Blow Threshold"]) == ([], [])
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert mechr1.opening_blow_mods(["Opening Blows deal 24% increased Damage"]) == ([], [])
