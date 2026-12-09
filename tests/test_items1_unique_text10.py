"""ITEMS1 (1.0.0 lines 190-194, 264-265, 290-292, 307-309, 400): delta-specified unique text changes under 1.0."""
import pytest

from builder.search import items10

POWERTREAD = "\n".join(["Rarity: UNIQUE", "Powertread", "Hunting Shoes", "Implicits: 0",
                        "{variant:3}{range:0.5}(15-20)% increased Movement Speed", "+1 to Maximum Power Charges",
                        "{variant:1}8% increased Critical Damage Bonus per Power Charge",
                        "{variant:2,3}12% increased Critical Damage Bonus per Power Charge"])
AERISVANE = "\n".join(["Rarity: UNIQUE", "Aerisvane's Wings", "Burnished Gauntlets", "Implicits: 0",
                       "{range:0.5}(50-70)% increased Armour and Evasion", "{range:0.5}(5-10)% increased Attack Speed",
                       "{range:0.5}+(20-30) to Intelligence", "Decimating Strike"])


def test_10_text(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    p = items10.unique_10({"name": "Powertread", "raw": POWERTREAD})["raw"].split("\n")
    assert "Critical Damage Bonus per Power Charge" not in "\n".join(p) and "+1 to Maximum Power Charges" in p
    a = items10.unique_10({"name": "Aerisvane's Wings", "raw": AERISVANE})["raw"].split("\n")
    assert "{range:0.5}(80-120)% increased Armour and Evasion" in a and "{range:0.5}(8-14)% increased Attack Speed" in a
    assert "Decimating Strike" not in a and not any("Intelligence" in x for x in a)
    assert a[-3:] == ["Gain Deflection Rating equal to 100% of Missing Armour", "(80-100)% increased Armour Break Duration",
                      "Break your Armour equal to 1% of Physical Damage you deal with Hits"]
    other = {"name": "Rope Belt", "raw": "x"}
    assert items10.unique_10(other) is other


def test_05_unchanged(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    u = {"name": "Powertread", "raw": POWERTREAD}
    assert items10.unique_10(u) is u


@pytest.mark.parametrize("rules", ["1.0", "0.5"])
def test_game_data_carries_it_and_every_swap_finds_its_line(monkeypatch, rules):
    from builder.data import GameData

    monkeypatch.setenv("POE2_RULES", rules)
    data = GameData()
    by = {u["name"]: u for u in data.uniques}
    if rules == "0.5":
        for name, (_, swaps, _) in items10.UNIQUE_TEXT_10.items():
            texts = {items10._TAGS.match(line).group(2) for line in by[name]["raw"].split("\n")}
            assert {old for old, _ in swaps} <= texts, name  # (each 0.5 line the table names is in PoB's text)
    else:
        assert "Doedre's Tenure" not in items10.UNIQUE_TEXT_10  # (A67-36: COV75's text; the cast-time row stays mine)
        assert "Cannot Regenerate Mana" not in by["Nightscale"]["raw"]
        assert "12% increased Skill Speed while on Full Mana" in by["Idle Hands"]["raw"]


@pytest.mark.parametrize("rules", ["1.0", "0.5"])
def test_base_moves(monkeypatch, rules):
    """(1.0.0 lines 206, 364, 433, 442) Beetlebite, Zerphi's Serape, Irongrasp, Killjoy on their 1.0 bases."""
    from builder.data import GameData

    monkeypatch.setenv("POE2_RULES", rules)
    data = GameData()
    by = {u["name"]: u for u in data.uniques}
    bases = {b["name"] for b in data.bases}
    for name, (moves, level) in items10.BASE_MOVES_10.items():
        lines = by[name]["raw"].split("\n")
        texts = {items10._TAGS.match(line).group(2) for line in lines}
        if rules == "0.5":
            assert set(moves) & texts, name
        else:
            assert not set(moves) & texts and set(moves.values()) & texts, name
            assert (level is None or f"LevelReq: {level}" in lines) and set(moves.values()) <= bases, name
            assert by[name]["base"] in moves.values(), name
    if rules == "1.0":
        assert "Ignore Strength requirements of main hand Weapon" in by["Treefingers"]["raw"]
        # (AUDIT67 A67-28) the five value swaps are COV75's: not done here
        # (the manager 23:24) ONE entry per unique: Killjoy's 442 lives in COV75's entry, not this table
        assert not {"Beetlebite", "Candlemaker", "Quatl's Molt", "Irongrasp", "Killjoy"} & set(items10.UNIQUE_TEXT_10)
        # (line 459) Midnight Braid on Linen Belt with the Linen Belt's 1.0 implicit and belts' 1-2 Charm Slots
        braid = by["Midnight Braid"]["raw"].split("\n")
        assert by["Midnight Braid"]["base"] == "Linen Belt" and "Linen Belt" in braid
        assert "(30-40)% increased Mana Recovery from Flasks" in braid and "Has (1-2) Charm Slot" in braid
        assert not any("Life Recovery from Flasks" in x or "(1-3) Charm" in x for x in braid)
        assert "After spending 200 Mana your next plant skill will be Overgrown" in by["Lifesprig"]["raw"].split("\n")
    else:
        assert by["Midnight Braid"]["base"] == "Rawhide Belt" and "Has (1-3) Charm Slot" in by["Midnight Braid"]["raw"]
        assert "Overgrown" not in by["Lifesprig"]["raw"]


def test_an_added_line_already_held_is_not_added_again(monkeypatch):
    """(AUDIT67's guard, the manager 9 Dec 00:04) Lifesprig's added line on a text that already holds it (an overlay's
    copy, tagged or not) appears once; on a text without it, once."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    line = "After spending 200 Mana your next plant skill will be Overgrown"
    head = ["Rarity: UNIQUE", "Lifesprig", "Attuned Wand", "Implicits: 0", "+1 to Level of all Spell Skills"]
    for raw in (head, head + [line], head + ["{variant:2}" + line]):
        out = items10.unique_10({"name": "Lifesprig", "raw": chr(10).join(raw)})["raw"].split(chr(10))
        assert sum(1 for x in out if x.endswith(line)) == 1, raw
