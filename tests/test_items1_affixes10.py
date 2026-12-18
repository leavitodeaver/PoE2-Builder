"""ITEMS1 (1.0.0 lines 1505-1553, in no R10 queue): 1.0's affix tier rescales, removals, the replaced Desecrated wand
line, and the belt / quiver implicits, under 1.0; 0.5 unchanged."""
import pytest

from builder.search import items10


@pytest.fixture(scope="module")
def pools():
    from builder.data import GameData

    import os

    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = "0.5"
    try:
        data = GameData()
        return {k: list(v) for k, v in data.mods.items()}, list(data.bases)
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before


@pytest.fixture(autouse=True)
def _pob_data_05(monkeypatch):
    """(FIXUP11, the manager's 18 Dec 01:29 overlay-on decision) These tests check items10's 1.0 corrections over
    PoB's OWN 0.5 pool, which apply only while models.pob_data_05() (over the approved 1.0 overlay the pool is
    1.0's already and mods_10 stands down: right; the overlay's rows are the 1.0 export's, e.g. SpellDamage6
    (39-45)%). So the pool is read under 0.5's rules (no overlay) and the 0.5-data path is pinned."""
    from builder.pob import data10
    from builder.search import models

    monkeypatch.setattr(models, "POB_DATA_05", True)
    monkeypatch.setenv(data10.VARIABLE, "off")  # (base_10 / the rune rows ask data10.active() itself)


def _by_id(rows):
    return {m["id"]: m for m in rows}


def test_each_scaled_family_spawns_only_on_its_named_classes(pools):
    """(the check AFFIX_SCALE_10's comment cites) no scaled row also rolls on a class the line doesn't name."""
    mods, _ = pools
    for line, (prefix, tags, _, _) in items10.AFFIX_SCALE_10.items():
        family = [m for m in mods["Item"] if (t := items10._TIER.match(m["id"])) and t.group(1) == prefix
                  and items10._spawns_on(m, tags)]
        assert family, line
        for m in family:
            spawn = {k for k, v in zip(m.get("weightKey") or (), m.get("weightVal") or ()) if v > 0}
            assert spawn <= tags, (line, m["id"], spawn)


def test_10_rows(pools, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, _ = pools
    item = _by_id(items10.mods_10(mods["Item"]))
    assert item["SpellDamage6"]["1"] == "(39-45)% increased Spell Damage"
    assert item["SpellDamage5"]["1"] == "(33-38)% increased Spell Damage"  # (RECHECK1: the 1.0 export row; the x 45/30 guess gave (34-39))
    assert item["FireDamagePercent6"]["1"] == "(35-40)% increased Fire Damage"
    assert item["CastSpeedJewellery6"]["1"] == "(21-24)% increased Cast Speed"
    assert item["IncreasedCastSpeedTwoHand7"]["1"] == "(43-48)% increased Cast Speed"
    assert item["DamageWithBows6"]["1"] == "(41-45)% increased Damage with Bow Skills"
    assert item["IncreasedLife13"]["1"] == "+(225-250) to maximum Life"
    # (RECHECK1: the 1.0 export's rows replace the guesses: the shared rows changed too)
    assert item["IncreasedLife12"]["1"] == "+(200-224) to maximum Life" and item["IncreasedLife11"]["1"] == "+(180-199) to maximum Life"
    assert item["IncreasedLife9"]["1"] == "+(140-159) to maximum Life"
    crit = dict(zip(item["CriticalMultiplier5"]["weightKey"], item["CriticalMultiplier5"]["weightVal"]))
    assert crit["gloves"] == 0
    fire9 = dict(zip(item["AddedFireDamage9"]["weightKey"], item["AddedFireDamage9"]["weightVal"]))
    assert fire9["quiver"] == 0 and fire9["ring"] == 1
    des = _by_id(items10.mods_10(mods["Desecrated"]))
    assert des["AbyssModWandUlamanPrefixBleedMagnitude"]["1"] == "(74-89)% increased Damage over Time"
    assert not any(v for v in des["AbyssModGlovesAmanamuSuffixDazeChance"]["weightVal"])


def test_05_rows_unchanged(pools, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    mods, _ = pools
    assert items10.mods_10(mods["Item"]) is mods["Item"]


def test_implicits(pools, monkeypatch):
    _, bases = pools
    by = {b["name"]: b for b in bases}
    monkeypatch.delenv("POE2_RULES", raising=False)
    # (ITEMS4: Wide Belt's (1-3) -> (1-2) again: the manager's 11 Dec 18:55 ruling, revised on live evidence: the live game outranks the export: RESEARCH110, 0 of 340 live 1.0 belts show 3 Charm Slots, the trade site's stat range is 1-2; the export's (1-3) is a labelled row, items10._charm_slot_rows)
    for name, (old, new) in [("Wide Belt", ("Has (1-3) Charm Slot", "Has (1-2) Charm Slot")),
                             ("Fine Belt", ("0.17 charges", "(0.25-0.33) charges")),
                             ("Rawhide Belt", ("(20-30)% increased Life", "(30-40)% increased Life")),
                             ("Serrated Quiver", ("chance to cause Bleeding", "chance to Maim on Hit")),
                             ("Toxic Quiver", ("chance to Poison", "Magnitude of Poison"))]:
        assert old in by[name]["implicit"], name  # (0.5's text is what the table names)
        assert new in items10.base_10(by[name])["implicit"] and old not in items10.base_10(by[name])["implicit"], name
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.base_10(by["Wide Belt"]) == by["Wide Belt"] and items10.base_10(by["Fine Belt"]) == by["Fine Belt"]


def test_weapon_implicits(pools, monkeypatch):
    """(lines 1460-1464, 1496-1502) crossbow and mace implicits: each 0.5 line the table swaps is the base's own; a base
    with no 0.5 implicit gets the new one."""
    _, bases = pools
    by = {b["name"]: b for b in bases}
    monkeypatch.delenv("POE2_RULES", raising=False)
    for (name, kind), swaps in items10.BASE_IMPLICITS_10.items():
        if name == "*":
            continue
        if name == "Bladed Spear":  # (RECHECK6: 1.0's name for Sword Spear, renames_1_0.yaml line 1555; both keyed)
            assert "Sword Spear" in by
            continue
        assert by[name]["type"] == kind, name
        new = items10.base_10(by[name])["implicit"]
        for old, line in swaps:
            assert old is None or old in by[name]["implicit"], name
            held, export = items10.export_implicit_10(name)
            if old is None and held:  # (ITEMS14, A67-286: the export's own wording, never a second copy)
                assert all(x in new.splitlines() for x in (export or "").splitlines() if x), name
                continue
            assert line in new and (old is None or old not in new), name
    # (RECHECK6: the 1.0 export / GGG's 11 Dec edit: Construct trades the bolt for Cooldown Recovery; Bleak keeps it)
    assert items10.base_10(by["Construct Crossbow"])["implicit"] == "(15-25)% increased Cooldown Recovery Rate"
    assert items10.base_10(by["Bleak Crossbow"])["implicit"] == "Loads an additional bolt"
    assert items10.base_10(by["Blackfire Crossbow"])["implicit"] == "20% more Ignite duration"
    assert items10.base_10(by["Artillery Bow"])["implicit"] == "Bow Rain Skills fire 50% increased number of Projectiles"


def test_crit_lines(pools, monkeypatch):
    """(AUDIT67 A67-29; 1.0.0 lines 1503, 1504, 1506) martial weapons' crit as local increased, 'of Unmaking' 35-40,
    crit chance on gloves."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, _ = pools
    item = _by_id(items10.mods_10(mods["Item"]))
    # (RECHECK1: the 1.0 export: new LocalIncreasedCriticalStrikeChance1-6 rows, the old "+%" rows weight 0)
    assert item["LocalIncreasedCriticalStrikeChance6"]["1"] == "(57-66)% increased Critical Hit Chance"
    assert item["LocalIncreasedCriticalStrikeChance5"]["1"] == "(47-56)% increased Critical Hit Chance"
    assert item["LocalIncreasedCriticalStrikeChance1"]["1"] == "(10-16)% increased Critical Hit Chance"
    assert dict(zip(item["LocalIncreasedCriticalStrikeChance1"]["weightKey"],
                    item["LocalIncreasedCriticalStrikeChance1"]["weightVal"]))["weapon"] == 1
    assert not any(any(item[f"LocalCriticalStrikeChance{n}"]["weightVal"]) for n in range(1, 7))
    assert item["CriticalStrikeChance6"]["1"] == "(35-40)% increased Critical Hit Chance"
    assert item["AttackCriticalStrikeChance6"]["1"] == "(35-38)% increased Critical Hit Chance for Attacks"
    for n in range(1, 6):
        w = dict(zip(item[f"CriticalStrikeChance{n}"]["weightKey"], item[f"CriticalStrikeChance{n}"]["weightVal"]))
        assert w["gloves"] == w["helmet"] > 0, n
    assert "gloves" not in item["CriticalStrikeChance6"]["weightKey"]
    # 0.5's rows untouched (the pool is copied, not changed)
    assert _by_id(mods["Item"])["LocalCriticalStrikeChance6"]["1"].startswith("+(4.41-5)%")
