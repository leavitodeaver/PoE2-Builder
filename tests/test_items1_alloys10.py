"""R10 ITEMS1: Alloys in 1.0 (1.0.0 lines 1390-1391) and the legality check under 1.0's rows."""
from __future__ import annotations

import pytest

from builder.search import alloys


@pytest.fixture(scope="module")
def mods():
    from builder.data import GameData

    try:
        return {m["id"]: m for m in GameData().mods["Item"] if m["id"] in alloys.ALLOYS}
    except FileNotFoundError:
        pytest.skip("no game-data dump")


def lines(row):
    return [row[k] for k in sorted((k for k in row if k.isdigit()), key=int)]


def test_swift_alloy_no_longer_on_belts_and_celestial_gives_crit_on_martial(mods, monkeypatch):
    belt, spear = {"type": "Belt"}, {"type": "Spear"}
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert "AlloyFlaskChargesPerSecond1" not in {r["id"] for _, r in alloys.rows_for(belt, 100, mods)}
    celestial = next(r for a, r in alloys.rows_for(spear, 100, mods) if r["id"] == "AlloyAccuracyAttackSpeedHybrid1")
    assert lines(celestial)[1] == "(5-8)% increased Critical Hit Chance" and "Accuracy" in lines(celestial)[0]
    assert mods["AlloyAccuracyAttackSpeedHybrid1"]["2"] == "(5-8)% increased Attack Speed"  # (the data untouched)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "AlloyFlaskChargesPerSecond1" in {r["id"] for _, r in alloys.rows_for(belt, 100, mods)}


def test_legality_reads_10s_rows(monkeypatch):
    """1.0: a staff's +Spell level line is a prefix, so beside three other prefixes it is one too many."""
    from builder.search import legality

    monkeypatch.delenv("POE2_RULES", raising=False)
    check = legality.Checker()
    reads = check.index["Item"][(legality.template("+4 to Level of all Spell Skills"),)]
    staff = [r for r in reads if r.kind == "natural" and dict(r.weights).get("staff", 0) > 0]
    assert staff and all(r.type == "Prefix" for r in staff)  # (an Essence's, an amulet's or a Genesis row stays a suffix)
    staff = {"name": "Rare Staff", "base": "Chiming Staff", "type": "Staff", "unique": False, "rare": True, "runes": [],
             "affixes": ["+2 to Level of all Fire Spell Skills", "200% increased Fire Damage", "+120 to maximum Mana",
                         "Gain 30% of Damage as Extra Fire Damage"], "price": 1.0}
    # (FIXUP9: STALE: PoB's 1.0 overlay, now the default, gives staves no "% increased Fire Damage" prefix:
    # FireDamagePrefixOnTwoHandWeapon1-8 weigh 0 for "staff" (game-27464856 Data/ModItem.lua 675-682; the same in the
    # 27353744 / 27404403 / 27434897 overlays), so that line is a base_allowed finding of its own; a 1.0 staff prefix
    # (SpellDamageGainedAsColdTwoHand*, "Gain N% of Damage as Extra Cold Damage") stands in for it there; "N% more Spell
    # Damage" would not: the checker may read it with "+120 to maximum Mana" as one MoreSpellDamageAndMana hybrid)
    from builder.pob import data10
    staff10 = ({**staff, "affixes": [staff["affixes"][0], "Gain 30% of Damage as Extra Cold Damage", *staff["affixes"][2:]]}
               if data10.active() else staff)
    assert [(f.rule, f.status) for f in check.check(staff10)] == [("affix_count", legality.ILLEGAL)]
    assert check.check({**staff10, "affixes": staff10["affixes"][:3]}) == []
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert legality.Checker().check(staff) == []  # (0.5: the level line is a suffix)
