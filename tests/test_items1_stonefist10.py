"""R10 ITEMS1: Way of the Stonefist's Fists of Stone in 1.0 (1.0.0 lines 797-801; RECHECK1B: the export's rows). No engine."""
from __future__ import annotations

import pytest

from builder.search import stonefist


@pytest.fixture(scope="module")
def data():
    from builder.data import GameData

    try:
        found = GameData()
        found.mods
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    return found


def test_per_level_lines_become_per_two_levels_in_10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert [stonefist.per_level_10(line) for line in stonefist.IMPLICITS] == [
        "+3 to Evasion Rating per 2 player levels", "+1 to maximum Energy Shield per 2 player levels"]
    assert stonefist.per_level_10("+43% to Fire Resistance") == "+43% to Fire Resistance"


def test_05_keeps_per_level_lines_and_the_old_ranges(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert [stonefist.per_level_10(line) for line in stonefist.IMPLICITS] == stonefist.IMPLICITS
    row = {"id": "HandWrapsCriticalMultiplier5", "1": "+(2.5-3)% to Critical Hit Chance"}
    assert stonefist.lines_10(row) == ["+(2.5-3)% to Critical Hit Chance"]
    assert stonefist.unique_line_10("(18-24)% increased Area of Effect for Attacks") == \
        "(18-24)% increased Area of Effect for Attacks"


def test_each_row_takes_its_1_0_lines_from_the_export(monkeypatch):
    """(RECHECK1B) 1.0.0 lines 798-801 gave only the tops; the export has every tier (handwraps_rows_10.json), and the
    lower tiers aren't the tops' ratio (ES recharge T1 (26-30) -> (10-14), the old x33/55 gave 16-18). A row already
    1.0's (the 1.0 PoB data, on by default) is as it is: never cut twice."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    rows = {"HandWrapsCriticalMultiplier5": ("+(2.5-3)% to Critical Hit Chance", "+(1.7-2)% to Critical Hit Chance"),
            "HandWrapsStrength8": ("(29-32)% increased Area of Effect for Attacks",
                                   "(21-22)% increased Area of Effect for Attacks"),
            "HandWrapsStrength1": ("(7-10)% increased Area of Effect for Attacks",
                                   "(7-8)% increased Area of Effect for Attacks"),
            "HandWrapsEnergyShieldRechargeRate6": ("(51-55)% faster start of Energy Shield Recharge",
                                                   "(31-33)% faster start of Energy Shield Recharge"),
            "HandWrapsEnergyShieldRechargeRate1": ("(26-30)% faster start of Energy Shield Recharge",
                                                   "(10-14)% faster start of Energy Shield Recharge")}
    for mod_id, (old, new) in rows.items():
        assert stonefist.lines_10({"id": mod_id, "1": old}) == [new], mod_id
        assert stonefist.lines_10({"id": mod_id, "1": new}) == [new], mod_id  # (already 1.0's: kept)
    other = {"id": "HandWrapsAlloyAttackAreaOfEffect1", "1": "1% increased Area of Effect for Attacks per 10 Intelligence"}
    assert stonefist.lines_10(other) == [other["1"]]


def test_the_1_0_per_level_rows_read_as_pob_parses_them(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert stonefist.per_level_10("Has +3 to Evasion Rating per 2 player levels") == \
        "+3 to Evasion Rating per 2 player levels"


def test_a_rare_transformed_in_10_and_05(data, monkeypatch):
    raw = "\n".join(["Rarity: Rare", "G", "Gauze Wraps", "Item Level: 82", "Implicits: 0", "+33 to Strength",
                     "+20 to maximum Energy Shield"])
    monkeypatch.delenv("POE2_RULES", raising=False)
    text10, _ = stonefist.transform(raw, data.mods)
    monkeypatch.setenv("POE2_RULES", "0.5")
    text05, _ = stonefist.transform(raw, stonefist_pools_05())
    assert "per player level" not in text10 and "+1 to maximum Energy Shield per 2 player levels" in text10
    assert "Has " not in text10.split("Implicits:")[1]
    assert "Has +1 to maximum Energy Shield per player level" in text05
    aoe10 = next(line for line in text10.split("\n") if "Area of Effect for Attacks" in line)
    aoe05 = next(line for line in text05.split("\n") if "Area of Effect for Attacks" in line)
    assert int(aoe10.split("%")[0]) < int(aoe05.split("%")[0])


def stonefist_pools_05():
    from builder.data import GameData

    return GameData().mods  # (POE2_RULES=0.5 set by the caller: PoB's own 0.5 dump)


def test_a_uniques_lines_take_their_1_0_rows(data, monkeypatch):
    """(RECHECK1B; AUDIT67 A67-5) a unique's poe2db text (0.5) takes the 1.0 row of each line; lines 1.0 kept stay."""
    if stonefist.unique_texts().get("Empire's Grasp") is None:
        pytest.skip("no stonefist_uniques.json")
    monkeypatch.delenv("POE2_RULES", raising=False)
    grasp = "\n".join(["Rarity: Unique", "Empire's Grasp", "Leather Bracers", "Item Level: 82", "Implicits: 0", "+10 to Strength"])
    killjoy = grasp.replace("Empire's Grasp", "Killjoy")
    dread = grasp.replace("Empire's Grasp", "Dreadfist")
    assert "(15-22)% increased Area of Effect for Attacks" in stonefist.transform(grasp, data.mods)[0]
    text = stonefist.transform(killjoy, data.mods)[0]
    assert "+(50-70) to maximum Runic Ward" in text and "+(1-2)% to Critical Hit Chance" in text
    assert "+(1.5-2)% to Critical Hit Chance" in stonefist.transform(dread, data.mods)[0]  # (unchanged in 1.0)
    assert stonefist.unique_line_10("+1% to Maximum Fire Resistance") == "+1% to Maximum Fire Resistance"  # (ambiguous)
    # (RECHECK2, A80-31) Blueflame Bracers' own row HandWrapsUniqueFireResist7 (both of its 0.5 lines together) settles
    # it: +2% maximum and +(20-30)% Fire Resistance in 1.0, not the per-line map's +1%
    blue = stonefist.transform(grasp.replace("Empire's Grasp", "Blueflame Bracers"), data.mods)[0]
    assert "+2% to Maximum Fire Resistance" in blue and "+(20-30)% to Fire Resistance" in blue
    assert "+1% to Maximum Fire Resistance" not in blue
    assert stonefist.unique_lines_10(["+1% to Maximum Fire Resistance"]) == ["+1% to Maximum Fire Resistance"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "+1% to Maximum Fire Resistance" in stonefist.transform(grasp.replace("Empire's Grasp", "Blueflame Bracers"),
                                                                   data.mods)[0]
    assert "(18-24)% increased Area of Effect for Attacks" in stonefist.transform(grasp, data.mods)[0]
    assert not hasattr(stonefist, "scale_10") and not hasattr(stonefist, "provisional_10")
