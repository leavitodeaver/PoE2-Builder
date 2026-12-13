"""ITEMS14 (13 Dec 2026; the manager 06:24, scratch/manager/r10/recheck/UNIQUES_STALE.md): uniques whose PoB text lags
1.0, set to their live text (poe.ninja's Conquerors of Wraeclast overviews, 13 Dec, scratch/items14/ninja)."""
from builder.ledger import coverage
from builder.search.unique_lines10 import unique_lines_10

# PoB's text (data/pob-data-1_0/game-27335028/Data/Uniques/helmet.lua and the vendored PoB: the same)
ELEVORE = ("Elevore\nHunter Hood\nVariant: Pre 0.1.1\nVariant: Pre 0.5.0\nVariant: Current\n"
           "(50-80)% increased Evasion Rating\n{variant:1}+(10-20) to Dexterity\n{variant:2,3}+(20-30) to Dexterity\n"
           "{variant:2}+1 Charm Slot\n{variant:3}+(1-2) Charm Slot\n{variant:1,2}Charms gain 0.5 charges per Second\n"
           "{variant:3}Charms gain 1 charge per Second\n")


def test_elevore_loses_its_charm_slots_and_charge_gain_under_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    raw = unique_lines_10({"name": "Elevore", "raw": ELEVORE})["raw"]
    assert "Charm Slot" not in raw and "charge" not in raw.replace("Charges", "")  # (the OVERCOUNT: both gone)
    for line in ("+(30-50) to maximum Life per Charm", "Use a Random Charm when you Deflect a Hit", "Charms use no Charges"):
        assert line in raw.splitlines()
    assert "(50-80)% increased Evasion Rating" in raw and "{variant:2,3}+(20-30) to Dexterity" in raw


def test_elevore_unchanged_under_0_5(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    row = {"name": "Elevore", "raw": ELEVORE}
    assert unique_lines_10(row) is row


def test_elevore_unread_lines_are_gap_rows():
    gaps = coverage.tool_unique_gaps()["Elevore"]
    assert "+(30-50) to maximum Life per Charm" in gaps
    assert "Charms use no Charges" not in gaps  # (PoB parses it: CharmsUseNoCharges; flasks.CHARMS_FREE reads it)


PRAGMATISM = ("Pragmatism\nExplorer Armour\nImplicits: 0\n{range:0.5}(200-260)% increased Armour and Evasion\n"
              "{range:0.5}+(10-20)% to all Elemental Resistances\n-17% to Chaos Resistance\nCharms use no Charges\n")


def test_pragmatism_bans_charms_under_1_0(monkeypatch):
    # (poe.ninja 13 Dec + poe2db's 1.0.0 history: "No longer has Charms use no Charges")
    monkeypatch.setenv("POE2_RULES", "1.0")
    raw = unique_lines_10({"name": "Pragmatism", "raw": PRAGMATISM})["raw"].splitlines()
    assert "Charms use no Charges" not in raw and "Charms cannot be Used" in raw
    assert "+17% to Chaos Resistance" in raw and "+(1-3) Charm Slots" in raw
    assert "Grants Wildwood Empowerment Bonuses based on your Charms" in coverage.tool_unique_gaps()["Pragmatism"]


def test_charms_cannot_be_used_zeroes_every_charm():
    from dataclasses import replace

    from builder.search.flasks import CHARMS_BANNED, Charges, charm_charges_used, uptime, uses_per_second

    assert CHARMS_BANNED.search("Pragmatism\nMaji Platemail\nCharms cannot be Used")
    info = {"kind": "Charm", "chargesUsed": 40, "duration": 2.0}
    hit = "Some Charm\nUsed when you take Fire damage from a Hit"
    gain = Charges(boss_hits=0.25, boss_types=("Fire",), charm=0.5)
    banned = replace(gain, charms_banned=True)
    assert uses_per_second(info, gain, hit, None)[0] > 0 and uptime(info, gain, None, hit) > 0
    assert uses_per_second(info, banned, hit, None)[0] == 0.0 and uptime(info, banned, None, hit) == 0.0
    assert charm_charges_used([(info, hit)], banned)[0] == 0.0
    both = replace(banned, charms_free=True)  # (a build with Elevore too: still none)
    assert uses_per_second(info, both, hit, None)[0] == 0.0 and uptime(info, both, None, hit) == 0.0
    flask = {"kind": "Life", "chargesUsed": 10, "duration": 3.0}
    assert uptime(flask, banned, "Life", "Life Flask") == uptime(flask, gain, "Life", "Life Flask")  # (flasks untouched)


def test_caster_uniques_take_their_1_0_more_lines(monkeypatch):
    from builder.search.items10 import more_spell_text_10

    monkeypatch.setenv("POE2_RULES", "1.0")
    raw = ("Cursecarver\nAcrid Wand\nImplicits: 1\nGrants Skill: Level (1-20) Decompose\n(80-100)% increased Spell Damage\n"
           "(10-20)% increased Cast Speed\n")
    out = unique_lines_10({"name": "Cursecarver", "raw": raw})["raw"]
    assert "(34-44)% more Spell Damage" in out and "increased Spell Damage" not in out
    assert more_spell_text_10("Wand", out) is None  # (no half-value assumption row left for it)
    fire = unique_lines_10({"name": "The Searing Touch", "raw": "The Searing Touch\nPyrophyte Staff\n"
                            "(80-120)% increased Fire Damage\n"})["raw"]
    assert "(51-62)% more Spell Fire Damage" in fire
    assert "The Searing Touch" not in coverage.tool_unique_gaps()  # (POE2T26001: PoB reads it, x1.50)


def test_preview_rows_carry_the_live_spans():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "builder" / "preview" / "uniques.json"
    rows = {r["name"]: r for r in json.loads(path.read_text(encoding="utf-8"))["uniques"]}
    assert "(30-40)% increased Critical Hit Chance" in rows["Abyssus"]["raw"]  # (the card's 50%: an OVERCOUNT)
    assert "50% increased Critical Hit Chance" not in rows["Abyssus"]["raw"]
    assert "(49-58)% more Spell Fire Damage" in rows["Ashcaller"]["raw"]
    assert "Gain (20-30)% of Damage as Extra Lightning Damage" in rows["Windripper"]["raw"]
    assert any(s.startswith("ITEMS14") for s in rows["Hiltless"]["sources"])


def test_second_batch_under_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    grasp = ("Grasp of Undeath\nGalvanic Wand\nImplicits: 1\nGrants Skill: Level (1-20) Galvanic Field\n"
             "Grants Skill: Level (1-20) Mana Drain\n+2 to Level of all Spell Skills\n")
    out = unique_lines_10({"name": "Grasp of Undeath", "raw": grasp})["raw"]
    assert "Galvanic Field" not in out and "Mana Drain" in out
    fallen = ("The Fallen Formation\nLamellar Mail\n(100-200)% increased Armour and Evasion\n+(20-30) to Strength\n"
              "+(20-30) to Dexterity\n(8-12) Life Regeneration per second\n-20 to maximum Valour\n"
              "Banners always have maximum Valour\n")
    out = unique_lines_10({"name": "The Fallen Formation", "raw": fallen})["raw"]
    assert "Valour" not in out and "+(10-20) to Strength and Dexterity" in out and "+60 to Spirit" in out
    assert "(8-12) Life Regeneration per second" in out and "Dexterity\n+(20-30)" not in out
    unleashed = "The Unleashed\nRevered Vestments\nImplicits: 1\n{base:1,2}+1% to all Maximum Elemental Resistances\n"
    assert "{base:1,2}Immune to Curses" in unique_lines_10({"name": "The Unleashed", "raw": unleashed})["raw"]
