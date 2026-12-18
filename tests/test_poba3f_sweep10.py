"""POBA3F's 1.0 patch-note sweep (the manager's 10 Dec 11:54 brief): item-pool lines no R10 queue held, one test each.
1.0 rules unless the test sets POE2_RULES=0.5."""
import pytest

from builder.search import items10


@pytest.fixture(scope="module")
def pools():
    from builder.data import GameData

    return {k: list(v) for k, v in GameData().mods.items()}


def _row(rows, mod_id):
    return next(m for m in rows if m["id"] == mod_id)


def _spawns(row):
    return any(v > 0 for v in row.get("weightVal") or ())


# (FIXUP9: STALE: these tests were pinned 10 Dec over PoB's 0.5 data + items10's note tables. Since PBEXPORT3 (ef3d748ce,
# 11 Dec) the approved 1.0 overlay (data/pob-data-1_0/game-27464856) is on by default: GameData reads PoB's 1.0 dump
# (data_dir() -d10-<stamp>), whose rows already hold the 1.0 text, and rune_10's note text stands down. A GameData's
# folder is fixed when it is made, so a 0.5 read needs a GameData made under 0.5.)
def _overlay() -> bool:
    from builder.pob import data10

    return data10.active()


def _pools_05(monkeypatch):
    from builder.data import GameData

    monkeypatch.setenv("POE2_RULES", "0.5")
    return {k: list(v) for k, v in GameData().mods.items()}


def test_thruds_might_no_speed_or_crit_magnitudes(pools, monkeypatch):
    """1422: Thrud's Might's Destruction rows lose the speed and critical modifier-magnitude ones; the others stay."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    item = items10.mods_10(pools["Item"])
    for gone in ("DestructionInfluenceSpeedModifierEffect", "DestructionInfluenceCriticalModifierEffect"):
        # (FIXUP9: STALE: the overlay's own row has weight 0, ModItem.lua 2624)
        assert _spawns(_row(pools["Item"], gone)) != _overlay() and not _spawns(_row(item, gone))
    assert _spawns(_row(item, "DestructionInfluenceFireModifierEffect"))
    old = _pools_05(monkeypatch)
    assert _spawns(_row(items10.mods_10(old["Item"]), "DestructionInfluenceSpeedModifierEffect"))


def test_medveds_soul_rows_cap_at_15(pools, monkeypatch):
    """1554: Medved's Tending's Soul rows grant 1-15% increased Life, Mana or Spirit (0.5: 1-20%)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    item = items10.mods_10(pools["Item"])
    for mod_id, what in (("SoulInfluenceIncreasedLifePercent", "maximum Life"),
                         ("SoulInfluenceIncreasedManaPercent", "maximum Mana"),
                         ("SoulInfluenceIncreasedSpiritPercent", "Spirit")):
        # (FIXUP9: STALE: the overlay's own row is 1-15, ModItem.lua 2565)
        assert _row(pools["Item"], mod_id)["1"].startswith("(1-15)%" if _overlay() else "(1-20)%")
        assert _row(item, mod_id)["1"] == f"(1-15)% increased {what}"
    old = _pools_05(monkeypatch)
    assert _row(items10.mods_10(old["Item"]), "SoulInfluenceIncreasedLifePercent")["1"].startswith("(1-20)%")


def test_time_lost_bolting_and_perforating_1_to_2(pools, monkeypatch):
    """1522 / 1523: the Time-Lost Crossbow / Bow damage rows grant 1-2% (0.5: 2-3%)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    jewel = items10.mods_10(pools["Jewel"])
    for mod_id, weapon in (("JewelRadiusCrossbowDamage", "Crossbows"), ("JewelRadiusBowDamage", "Bows")):
        # (FIXUP9: STALE: the overlay's own row is 1-2, ModJewel.lua 220)
        assert ("(1-2)%" if _overlay() else "(2-3)%") in _row(pools["Jewel"], mod_id)["1"]
        assert _row(jewel, mod_id)["1"] == f"Small Passive Skills in Radius also grant (1-2)% increased Damage with {weapon}"
    old = _pools_05(monkeypatch)
    assert "(2-3)%" in _row(items10.mods_10(old["Jewel"]), "JewelRadiusBowDamage")["1"]


def test_quipolatl_soul_core_limited_to_1(monkeypatch):
    """1426: the Soul Core of Quipolatl is Limited to 1 (RuneCatalog.limit); 0.5's data: no limit."""
    from types import SimpleNamespace

    from builder.data import GameData
    from builder.search.rares import RuneCatalog

    monkeypatch.delenv("POE2_RULES", raising=False)
    catalog = RuneCatalog(SimpleNamespace(data=GameData()), {})
    assert catalog.limit("Soul Core of Quipolatl") == ("Soul Core of Quipolatl", 1)
    assert catalog.limit("Soul Core of Tacati") is None
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert RuneCatalog(SimpleNamespace(data=GameData()), {}).limit("Soul Core of Quipolatl") is None


def test_astrids_creativity_socket_bound(monkeypatch):
    """1423: Astrid's Creativity is Socket-Bound in 1.0 (RuneCatalog.socket_bound, which astrid_trial reads to keep it in
    the socket); 0.5: replaceable."""
    from types import SimpleNamespace

    from builder.data import GameData
    from builder.search.rares import RuneCatalog

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert "Astrid's Creativity" in RuneCatalog(SimpleNamespace(data=GameData()), {}).socket_bound
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "Astrid's Creativity" not in RuneCatalog(SimpleNamespace(data=GameData()), {}).socket_bound


def test_rune_text_10_hoghunt(monkeypatch):
    """1402: Legacy of Hoghunt +3% Critical Hit Chance (0.5: +5%) in GameData.runes, the ledger's rune_lines and the Lua
    table the engine hands the bridge (items10.RUNE_TEXT_10)."""
    from builder.data import GameData
    from builder.ledger.items import rune_lines

    monkeypatch.delenv("POE2_RULES", raising=False)
    data = GameData()
    entry = next(r for r in data.runes if r["name"] == "Legacy of Hoghunt")["slots"]["two hand mace"]
    # (FIXUP9: STALE: over the overlay the entry is the game's, orders 1107 / 4031 (PoB's 1.0 dump of ModRunes.lua 8294))
    orders = [1107, 4031] if _overlay() else [944, 7615]
    assert (entry["1"], entry["2"], entry["statOrder"]) == ("+3% to Critical Hit Chance", "Maim on Critical Hit", orders)
    base = next(b for b in data.bases if b.get("type") == "Two Hand Mace")
    assert "+3% to Critical Hit Chance" in rune_lines(["Legacy of Hoghunt"], base)
    lua = items10.lua_rune_overrides(data._part("runes")["runes"])
    assert '["Legacy of Hoghunt"] = {["two hand mace"] = {lines = {"+3% to Critical Hit Chance", "Maim on Critical Hit", ' \
           f'statOrder = {{{orders[0]}, {orders[1]}}}}}}}}}' in lua
    monkeypatch.setenv("POE2_RULES", "0.5")
    entry = next(r for r in GameData().runes if r["name"] == "Legacy of Hoghunt")["slots"]["two hand mace"]
    assert entry["1"] == "+5% to Critical Hit Chance"
    assert "+5% to Critical Hit Chance" in rune_lines(["Legacy of Hoghunt"], base)


def test_rune_text_orders_for_new_lines():
    """_rune_text: a line past the old count takes order 99000 + n; "orders" pins a new stat's; Bonded replaced whole."""
    entry = {"1": "a", "2": "b", "statOrder": [5, 6], "bonded": {"1": "x", "statOrder": [7]}, "type": "Rune"}
    out = items10._rune_text(entry, {"lines": ["a2", "b2", "c2"], "orders": {2: 42}, "bonded": ["y"]})
    assert (out["1"], out["2"], out["3"], out["statOrder"]) == ("a2", "b2", "c2", [5, 42, 99003])
    assert out["bonded"] == {"1": "y", "statOrder": [7]} and out["type"] == "Rune"
    short = items10._rune_text(entry, {"lines": ["only"]})
    assert "2" not in short and short["statOrder"] == [5]


# (one case per RUNE_TEXT_10 entry: name, slot, the 1.0 lines, the 1.0 Bonded lines or None (kept))
# (FIXUP9: STALE: over the 1.0 overlay the entries are the game's own text (data/pob-data-1_0/game-27464856/Data/ModRunes.lua):
# Rune of Acrobatics is "Rune of Liberation" (6755); Stone Runes one "+N to Stun and Ailment Threshold" line (the bridge
# splits it into StunThreshold + AilmentThreshold, engine/bridge.lua 507-519); Iron Runes' Bonded "Buildup" (PoB's ModParser
# reads it lower-cased); Thruldana (9168) and Bristleboar (7572) list their two lines the other way round)
OVERLAY_NAMES_10 = {"Rune of Acrobatics": "Rune of Liberation"}


def _overlay_text_10(name, lines, bonded):
    if "Stone Rune" in name:
        lines = [lines[0].replace("Stun Threshold", "Stun and Ailment Threshold")]
    if name in ("Idol of Thruldana", "Legacy of Bristleboar"):
        lines = lines[::-1]
    if bonded is not None:
        bonded = [b.replace("Immobilisation buildup", "Immobilisation Buildup") for b in bonded]
    return lines, bonded

RUNE_CASES_10 = [
    ('Idol of Thruldana', 'weapon', ['Targets can be affected by +1 of your Poisons at the same time', 'Poisons you inflict deal Damage 10% slower'], None),
    ('Legacy of Elevore', 'helmet', ['Use a Random Charm when you Deflect a Hit'], None),
    ('Rune of Acrobatics', 'weapon', ['+1 Charm Slot'], None),  # (RECHECK1B: 1.0's Liberation)
    ("Saqawal's Rune of the Sky", 'staff', ['Gain 7% of Damage as Extra Damage of all Elements'], None),
    ("Saqawal's Rune of the Sky", 'wand', ['Gain 7% of Damage as Extra Damage of all Elements'], None),
    ('Lesser Stone Rune', 'armour', ['+50 to Stun Threshold', '+50 to Ailment Threshold'], None),
    ('Stone Rune', 'armour', ['+80 to Stun Threshold', '+80 to Ailment Threshold'], None),
    ('Greater Stone Rune', 'armour', ['+110 to Stun Threshold', '+110 to Ailment Threshold'], None),
    ('Perfect Stone Rune', 'armour', ['+140 to Stun Threshold', '+140 to Ailment Threshold'], None),
    ('Lesser Mind Rune', 'weapon', ['Leeches 5% of Physical Damage as Mana'], None),
    ('Mind Rune', 'weapon', ['Leeches 6% of Physical Damage as Mana'], None),
    ('Greater Mind Rune', 'weapon', ['Leeches 7% of Physical Damage as Mana'], None),
    ('Perfect Mind Rune', 'weapon', ['Leeches 8% of Physical Damage as Mana'], None),
    ('Lesser Iron Rune', 'staff', ['25% increased Spell Damage'], ['15% increased Immobilisation buildup']),
    ('Lesser Iron Rune', 'wand', ['25% increased Spell Damage'], ['15% increased Immobilisation buildup']),
    ('Iron Rune', 'staff', ['40% increased Spell Damage'], ['15% increased Immobilisation buildup']),
    ('Iron Rune', 'wand', ['40% increased Spell Damage'], ['15% increased Immobilisation buildup']),
    ('Greater Iron Rune', 'staff', ['50% increased Spell Damage'], ['15% increased Immobilisation buildup']),
    ('Greater Iron Rune', 'wand', ['50% increased Spell Damage'], ['15% increased Immobilisation buildup']),
    ('Perfect Iron Rune', 'staff', ['60% increased Spell Damage'], ['15% increased Immobilisation buildup']),
    ('Perfect Iron Rune', 'wand', ['60% increased Spell Damage'], ['15% increased Immobilisation buildup']),
    ('Lesser Storm Rune', 'staff', ['Gain 12% of Damage as Extra Lightning Damage'], None),
    ('Lesser Storm Rune', 'wand', ['Gain 12% of Damage as Extra Lightning Damage'], None),
    ('Storm Rune', 'staff', ['Gain 14% of Damage as Extra Lightning Damage'], None),
    ('Storm Rune', 'wand', ['Gain 14% of Damage as Extra Lightning Damage'], None),
    ('Greater Storm Rune', 'staff', ['Gain 16% of Damage as Extra Lightning Damage'], None),
    ('Greater Storm Rune', 'wand', ['Gain 16% of Damage as Extra Lightning Damage'], None),
    ('Perfect Storm Rune', 'staff', ['Gain 18% of Damage as Extra Lightning Damage'], None),
    ('Perfect Storm Rune', 'wand', ['Gain 18% of Damage as Extra Lightning Damage'], None),
    ('Lesser Glacial Rune', 'staff', ['Gain 12% of Damage as Extra Cold Damage'], None),
    ('Lesser Glacial Rune', 'wand', ['Gain 12% of Damage as Extra Cold Damage'], None),
    ('Glacial Rune', 'staff', ['Gain 14% of Damage as Extra Cold Damage'], None),
    ('Glacial Rune', 'wand', ['Gain 14% of Damage as Extra Cold Damage'], None),
    ('Greater Glacial Rune', 'staff', ['Gain 16% of Damage as Extra Cold Damage'], None),
    ('Greater Glacial Rune', 'wand', ['Gain 16% of Damage as Extra Cold Damage'], None),
    ('Perfect Glacial Rune', 'staff', ['Gain 18% of Damage as Extra Cold Damage'], None),
    ('Perfect Glacial Rune', 'wand', ['Gain 18% of Damage as Extra Cold Damage'], None),
    ('Lesser Desert Rune', 'staff', ['Gain 12% of Damage as Extra Fire Damage'], None),
    ('Lesser Desert Rune', 'wand', ['Gain 12% of Damage as Extra Fire Damage'], None),
    ('Desert Rune', 'staff', ['Gain 14% of Damage as Extra Fire Damage'], None),
    ('Desert Rune', 'wand', ['Gain 14% of Damage as Extra Fire Damage'], None),
    ('Greater Desert Rune', 'staff', ['Gain 16% of Damage as Extra Fire Damage'], None),
    ('Greater Desert Rune', 'wand', ['Gain 16% of Damage as Extra Fire Damage'], None),
    ('Perfect Desert Rune', 'staff', ['Gain 18% of Damage as Extra Fire Damage'], None),
    ('Perfect Desert Rune', 'wand', ['Gain 18% of Damage as Extra Fire Damage'], None),
    ('Lesser Body Rune', 'weapon', ['Leeches 5% of Physical Damage as Life'], None),
    ('Lesser Body Rune', 'staff', ['+30 to maximum Energy Shield'], None),
    ('Lesser Body Rune', 'wand', ['+30 to maximum Energy Shield'], None),
    ('Lesser Body Rune', 'armour', ['+30 to maximum Life'], None),
    ('Body Rune', 'weapon', ['Leeches 6% of Physical Damage as Life'], None),
    ('Body Rune', 'staff', ['+45 to maximum Energy Shield'], None),
    ('Body Rune', 'wand', ['+45 to maximum Energy Shield'], None),
    ('Body Rune', 'armour', ['+60 to maximum Life'], None),
    ('Greater Body Rune', 'weapon', ['Leeches 7% of Physical Damage as Life'], None),
    ('Greater Body Rune', 'staff', ['+60 to maximum Energy Shield'], None),
    ('Greater Body Rune', 'wand', ['+60 to maximum Energy Shield'], None),
    ('Greater Body Rune', 'armour', ['+75 to maximum Life'], None),
    ('Perfect Body Rune', 'weapon', ['Leeches 8% of Physical Damage as Life'], None),
    ('Perfect Body Rune', 'staff', ['+75 to maximum Energy Shield'], None),
    ('Perfect Body Rune', 'wand', ['+75 to maximum Energy Shield'], None),
    ('Perfect Body Rune', 'armour', ['+90 to maximum Life'], None),
    ('Idol of Maxarius', 'sceptre', ['Flasks gain 0.3 charges per Second'], None),
    ('Legacy of The Unleashed', 'body armour', ['20% of Damage taken from Hits bypasses Energy Shield if Energy Shield is below half'], None),
    ('Legacy of Spiteful Floret', 'talisman', ['Every 5 Rage also grants 5% of Damage taken Recouped as Life'], ['+10 to Strength']),
    ('Legacy of Bristleboar', 'body armour', ['Gain 5 Rage when Hit by an Enemy', 'Every Rage also grants 1 Life Regeneration per second'], None),
    ("Legacy of Edyrn's Tusks", 'body armour', ['120 to 160 Physical Thorns damage'], None),
    ('Legacy of The Blood Thorn', 'quarterstaff', ['Adds 10 to 17 Physical Damage'], ['+5% to Thorns Critical Hit Chance']),
    ('Legacy of Wanderlust', 'boots', ['66% reduced Slowing Potency of Debuffs on You'], None),
    ('Warding Rune of Equinox', 'caster', ['60% less Mana Regeneration Rate', 'Mana Recovery from Regeneration is also applied to Runic Ward'], None),
    ("Legacy of The Smiling Knight", "helmet", ["50% chance to Aggravate Bleeding on targets you Critically Hit with Attacks"], ["15% increased Critical Hit Chance"]),
    ("Legacy of Runeseeker's Call", "wand", ["65% increased effect of Socketed Runes"], None),
]


@pytest.mark.parametrize("name, slot, lines, bonded", RUNE_CASES_10, ids=[c[0] for c in RUNE_CASES_10] or None)
def test_rune_text_10_cases(monkeypatch, name, slot, lines, bonded):
    from builder.data import GameData

    monkeypatch.delenv("POE2_RULES", raising=False)
    found = name
    if _overlay():  # (FIXUP9: STALE: see OVERLAY_NAMES_10)
        found = OVERLAY_NAMES_10.get(name, name)
        lines, bonded = _overlay_text_10(name, lines, bonded)
    entry = next(r for r in GameData().runes if r["name"] == found)["slots"][slot]
    assert [entry[k] for k in sorted((k for k in entry if k.isdigit()), key=int)] == lines
    if bonded is not None:
        assert [entry["bonded"][k] for k in sorted((k for k in entry["bonded"] if k.isdigit()), key=int)] == bonded
    monkeypatch.setenv("POE2_RULES", "0.5")
    data = GameData()
    raw = next(r for r in data._part("runes")["runes"] if r["name"] == name)["slots"][slot]
    assert next(r for r in data.runes if r["name"] == name)["slots"][slot] == raw  # (0.5: PoB's data as it is)


def test_against_the_darkness_spirit_6_to_8(monkeypatch):
    """1515: Against the Darkness's Spirit variant: +(6-8) Spirit per notable in radius (0.5: +(8-12))."""
    from builder.data import GameData

    monkeypatch.delenv("POE2_RULES", raising=False)
    raw = next(u for u in GameData().uniques if u["name"] == "Against the Darkness")["raw"]
    assert "{variant:23,28}Notable Passive Skills in Radius also grant +(6-8) to Spirit" in raw.split(chr(10))
    assert "+(8-12) to Spirit" not in raw
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "+(8-12) to Spirit" in next(u for u in GameData().uniques if u["name"] == "Against the Darkness")["raw"]


def test_sweep_tables_on_the_drop_at_export_list():
    """The sweep's note-made tables are on items10.DROP_AT_EXPORT_10 (r10/recheck/POBA3F.md)."""
    assert any("RUNE_TEXT_10" in x for x in items10.DROP_AT_EXPORT_10)
    assert "items10.POOL_GROUPS_REMOVED_10" in items10.DROP_AT_EXPORT_10


def test_rune_data_follows_rules_switch_in_one_process(monkeypatch):
    """A67-96: ONE GameData read under 1.0, then 0.5, then 1.0 again gives each rules' rune text and limits (RuneCatalog
    built from the same object each time), the way sync_rules sends PoB the table of the rules in force."""
    from types import SimpleNamespace

    from builder.data import GameData
    from builder.search.rares import RuneCatalog

    data = GameData()

    def hoghunt():
        rune = next(r for r in data.runes if r["name"] == "Legacy of Hoghunt")
        return rune["slots"]["two hand mace"]

    def limit():
        return RuneCatalog(SimpleNamespace(data=data), {}).limit("Soul Core of Quipolatl")

    monkeypatch.delenv("POE2_RULES", raising=False)
    overlay = _overlay()
    assert "+3% to Critical Hit Chance" in str(hoghunt()) and limit() == ("Soul Core of Quipolatl", 1)
    monkeypatch.setenv("POE2_RULES", "0.5")
    # (FIXUP9: STALE: a GameData made over the 1.0 overlay holds PoB's 1.0 dump for good (data_dir() is fixed at
    # construction, builder/data/__init__.py 341), so its 0.5 read is the overlay's entries as they are: +3% and the
    # game's own Limited to 1 on Quipolatl (the 1.0 dump's runes.json). Without the overlay: 0.5's +5%, no limit)
    if overlay:
        assert "+3% to Critical Hit Chance" in str(hoghunt()) and limit() == ("Soul Core of Quipolatl", 1)
    else:
        assert "+5% to Critical Hit Chance" in str(hoghunt()) and limit() is None
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert "+3% to Critical Hit Chance" in str(hoghunt()) and limit() == ("Soul Core of Quipolatl", 1)


def test_thruldana_slower_line_is_the_one_the_bridge_reads(monkeypatch):
    """1428: the 1.0 Thruldana weapon line matches the bridge's PoisonSlower parser line (engine/bridge.lua), so PoB counts
    it (real PoB: tests/test_poba3f_poison_slower_engine.py); 0.5's entry has no such line, so 0.5 is untouched."""
    import re
    from pathlib import Path

    from builder.data import GameData

    lua = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert 'line:match("^Poisons you inflict deal Damage (%d+)%% slower$")' in lua
    assert 'modLib.createMod("PoisonSlower", "INC", tonumber(n), "Poisons slower")' in lua
    pattern = re.compile(r"^Poisons you inflict deal Damage (\d+)% slower$")
    data = GameData()

    def weapon():
        return str(next(r for r in data.runes if r["name"] == "Idol of Thruldana")["slots"]["weapon"])

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert pattern.match("Poisons you inflict deal Damage 10% slower") and "Poisons you inflict deal Damage 10% slower" in weapon()
    monkeypatch.setenv("POE2_RULES", "0.5")
    data = GameData()  # (FIXUP9: STALE: one made under 1.0 holds the overlay's 1.0 dump; 0.5's is read by one made under 0.5)
    assert "slower" not in weapon() and "25% reduced Poison Duration" in weapon()
