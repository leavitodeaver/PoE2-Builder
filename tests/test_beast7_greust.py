"""BEAST7: Idol of Greust's "N% more Damage for each different type of dead Companion" (models.companion_dead_type_model)."""
from builder.search import models

LINE = "Companions deal 10% more Damage for each different type of dead Companion you have"


def test_no_line_no_mods():
    assert models.companion_dead_type_model(["Companions deal 10% increased damage"], [(1, "A", ["A"], 0.5)]) == ([], [])


def test_each_type_gets_the_others_dead_share_not_its_own():
    kept = [(1, "Companion: A", ["Companion: A"], 0.8), (2, "Companion: B", ["Companion: B"], 0.6),
            (3, "Wolf Pack", ["Wolf Pack"], 1.0)]
    mods, notes = models.companion_dead_type_model([LINE], kept)
    by_group = {m["group"]: m["scale"] for m in mods}
    assert by_group[1] == 4.0   # 10 x B's 0.4 dead (+ the wolves' 0)
    assert by_group[2] == 2.0   # 10 x A's 0.2
    assert by_group[3] == 6.0   # 10 x (0.2 + 0.4)
    assert all(m["line"] == "Minions deal 1% more Damage" for m in mods)
    assert "0.60 of 3 kept" in notes[0]["basis"] and "+20%" in notes[0]["basis"]


def test_one_companion_never_pays_and_lines_add():
    mods, notes = models.companion_dead_type_model([LINE], [(1, "A", ["A"], 0.5)])
    assert mods == [] and "second Companion type" in notes[0]["play"]
    mods, _ = models.companion_dead_type_model([LINE, LINE], [(1, "A", ["A"], 0.5), (2, "B", ["B"], 0.5)])
    assert {m["group"]: m["scale"] for m in mods} == {1: 10.0, 2: 10.0}


def test_shield_text_is_not_matched():
    assert not models.GREUST_LINE.match("+25% of Armour also applies to Elemental Damage")
    assert models.GREUST_LINE.match(LINE)
