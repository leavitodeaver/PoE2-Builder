"""ITEMS7 (12 Dec 2026; the manager 10:18): the 5 new 1.0 uniques with confirmed lines (scratch/items7/stage7.py) and
The Sands of Time's two Spirit stand-ins (ledger/entries/items-items7.yaml; real PoB: POE2T15240 / POE2T15241)."""
from builder import preview
from builder.data import tool_uniques
from builder.ledger import coverage, item_lines, translate

TOOL = {"Viper's Pledge": "Bloodletting Dagger", "Stalwart Ode": "Laminate Buckler", "Daresso's Defiance": "Gladiator Armour"}
PREVIEW = {"The Sands of Time": "Chronal Sceptre", "Seven-League Step": "Featherweight Boots"}


def test_the_five_are_staged_with_their_sources():
    tool = {r["name"]: r for r in tool_uniques()}
    for name, base in TOOL.items():
        row = tool[name]
        assert row["base"] == base and row["only_1_0"] and row["raw"].splitlines()[:2] == [name, base]
        assert any("CONFIRMED lines only" in s for s in row["sources"])
    rows = {r["name"]: r for r in preview.unique_rows()}
    for name, base in PREVIEW.items():
        assert rows[name]["base"] == base
    bases = {b["name"]: b for b in preview.base_rows()}
    # (FIXUP9: STALE: base_rows names "like" as the active PoB data does (GAP4, renames10.base_name_10); over the 1.0
    # overlay, now the default, Pious Sceptre is "Chronal Sceptre" (BaseItemTypes FourSceptre12; overlay
    # game-27464856 Data/Bases/sceptre.lua 135), over 0.5 data "Pious Sceptre")
    from builder import renames10
    assert bases["Chronal Sceptre"]["like"] == renames10.base_name_10("Pious Sceptre")
    assert bases["Featherweight Boots"]["armour"] == {"Evasion": 0}


def test_granted_levels_follow_the_users_rule():
    raw = {r["name"]: r["raw"] for r in list(tool_uniques()) + list(preview.unique_rows())}
    assert "Grants Skill: Level (1-20) Blood Sacrifice" in raw["Viper's Pledge"]
    assert "Grants Skill: Level (1-20) Suspend in Time" in raw["The Sands of Time"]
    assert "Grants Skill: Level (1-20) Transience" in raw["The Sands of Time"]
    assert raw["Seven-League Step"].splitlines()[4:] == ["40% increased Movement Speed"]


def test_the_measured_grants_are_retired_and_the_unread_lines_are_gaps():
    gaps = {**coverage.tool_unique_gaps(), **coverage.preview_unique_gaps()}
    assert not any(line.startswith("Grants Skill") for line in gaps["The Sands of Time"])  # (POE2T15240: they apply)
    assert not any(line.startswith("Grants Skill") for line in gaps["Viper's Pledge"])
    assert "Trigger Suspend in Time on casting a Spell" in gaps["The Sands of Time"]
    assert "10% increased Spell Damage per 10 Unreserved Spirit" in gaps["The Sands of Time"]  # (its stand-in needs it)
    assert "Gain 1 Magic Barrier when you inflict Parried" in gaps["Stalwart Ode"]
    assert "Gain 1 Daresso's Dance whenever you Consume a Frenzy Charge" in gaps["Daresso's Defiance"]
    assert "Seven-League Step" not in gaps


def test_the_spirit_lines_get_perstat_stand_ins():
    # (POE2T15241: 230 Unreserved Spirit, Spark 88.37 -> 291.58 DPS, x(1 + 23 x 10%))
    entry, lines = translate("10% increased Spell Damage per 10 Unreserved Spirit")
    assert entry.id == "items-spell-damage-per-unreserved-spirit" and entry.on_items
    assert item_lines(lines) == ["LedgerPerStat:SpiritUnreserved_10 10% increased Spell Damage"]
    entry, lines = translate("3% increased Mana Regeneration Rate per 10 Reserved Spirit")
    assert item_lines(lines) == ["LedgerPerStat:SpiritReserved_10 3% increased Mana Regeneration Rate"]
