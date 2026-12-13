"""ITEMS1 (1.0.0 line 1387; AUDIT67 A67-18, the manager's 20:02 ruling): staves' / wands' / foci's increased Spell /
element damage prefixes become MORE at unpublished lower values. The headline keeps 0.5's line, labelled; the assumption
row's text turns each into MORE at half its value (LOW). 0.5: no label, no row."""
from builder.search import items10

RAW = "\n".join(["Rarity: Rare", "Doom Song", "Attuned Wand", "Item Level: 82", "Implicits: 1",
                 "12% increased Spell Damage", "80% increased Fire Damage", "61% increased Spell Physical Damage",
                 "+30 to maximum Mana", "20% increased Cast Speed"])


def test_10_label_and_assumption_text(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    explicits = RAW.split("\n")[6:]
    label = items10.more_spell_label_10("Wand", explicits)
    assert label.startswith("80% increased Fire Damage; 61% increased Spell Physical Damage: 0.5 value; 1.0 makes this")
    assert "1.0.0 line 1387" in label and "40% more Fire Damage" in label and "LOW" in label
    text = items10.more_spell_text_10("Wand", RAW)
    lines = text.split("\n")
    assert lines[5] == "12% increased Spell Damage"  # (the implicit stays)
    assert "40% more Fire Damage" in lines and "30% more Spell Physical Damage" in lines
    assert "80% increased Fire Damage" not in lines and "20% increased Cast Speed" in lines
    assert items10.more_spell_label_10("Bow", explicits) is None
    assert items10.more_spell_text_10("Staff", RAW.replace("80% increased Fire Damage", "+5 to Strength")
                                      .replace("61% increased Spell Physical Damage", "+5 to Dexterity")) is None


def test_05_no_label_no_row(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.more_spell_label_10("Wand", RAW.split("\n")[6:]) is None
    assert items10.more_spell_text_10("Wand", RAW) is None


def test_result_rows_score_the_assumption_and_label_fists_of_stone(monkeypatch):
    """(AUDIT67 A67-24) the rows inner.finalize adds: the wand's MORE row scored by an item what-if, Fists of Stone's
    PROVISIONAL label; none under 0.5."""
    from types import SimpleNamespace

    from builder.search import stonefist

    seen = []

    class Build:
        stats = {"dps": 1000.0}
        objective = SimpleNamespace(dps=lambda stats: stats["dps"])

        def item_deltas(self, cases):
            seen.extend(cases)
            return [(0.0, {"dps": 900.0})]

        def _has_stonefist(self):
            return True

    wand = SimpleNamespace(type="Wand", raw=RAW)
    gloves = SimpleNamespace(type="Gloves", raw="Rarity: Rare\nG\nGauze Wraps\nImplicits: 0\n+5 to Strength")
    monkeypatch.setattr(stonefist, "transform", lambda raw, mods: ("x\n(5-7)% increased Area of Effect for Attacks", []))
    monkeypatch.delenv("POE2_RULES", raising=False)
    rows = items10.result_rows_10(Build(), {"Weapon 1": wand, "Gloves": gloves, "Ring 1": None}, {})
    # (RECHECK1B) no Fists of Stone PROVISIONAL row any more: its 1.0 lines are the export's (stonefist.lines_10)
    assert [r["label"] for r in rows] == ["Weapon 1: 1.0 MORE damage prefixes (assumption)"]
    assert rows[0]["value"].startswith("-10.0% DPS") and rows[0]["confidence"] == "LOW"
    assert seen[0]["slot"] == "Weapon 1" and "40% more Fire Damage" in seen[0]["raw"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.result_rows_10(Build(), {"Weapon 1": wand, "Gloves": gloves}, {}) == []


def test_doedres_added_cast_time_is_a_labelled_row(monkeypatch):
    """(AUDIT67 A67-25) PoB reads no "Total Cast Time" line: the row says what it costs at the main skill's speed."""
    from types import SimpleNamespace

    gloves = SimpleNamespace(type="Gloves", raw="Rarity: UNIQUE\nDoedre's Tenure\nStitched Gloves\nImplicits: 0\n"
                                                 "100% increased Spell Damage\nSpells have +0.1 second to Total Cast Time")
    build = SimpleNamespace(stats={"Speed": 2.0}, _has_stonefist=lambda: False)
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder.search import models

    # (TRAIN 171: r10-mechb2's models.item_use_time_1_0 is merged, so the headline reads the line and this row steps
    # aside, as _cast_time_rows says; the fallback row is pinned with that mechanism patched away)
    assert hasattr(models, "item_use_time_1_0") and items10.result_rows_10(build, {"Gloves": gloves}, {}) == []
    monkeypatch.delattr(models, "item_use_time_1_0")
    rows = items10.result_rows_10(build, {"Gloves": gloves}, {})
    assert [r["label"] for r in rows] == ["Gloves: +0.1 s to Total Cast Time (1.0)"]
    assert rows[0]["value"].startswith("-16.7% DPS if the main skill is a Spell (2.00 -> 1.67")
