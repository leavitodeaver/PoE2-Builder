"""ITEMS9 (12 Dec 2026; the manager 11:51, the coverage sweep scratch/items9/sweep.md): the reworked uniques' 1.0 lines
the pool still lacked (builder/search/unique_lines10.py) and Blueflame Bracers' 1.0 ranges (builder/preview)."""
import pytest

from builder import preview
from builder.ledger import coverage
from builder.search import unique_lines10
from builder.search.unique_lines10 import UNIQUE_LINES_10, unique_lines_10

LIFESPRIG = ("Lifesprig\nAttuned Wand\nImplicits: 1\nGrants Skill: Level (1-20) Mana Drain\n+(10-20) to maximum Mana\n"
             "{tags:life}Leeches 1% of maximum Life when you Cast a Spell\n\n"
             "After spending 200 Mana your next plant skill will be Overgrown\n")


def test_under_1_0_the_lines_are_added_and_the_removed_one_dropped(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    raw = unique_lines_10({"name": "Lifesprig", "raw": LIFESPRIG})["raw"].splitlines()
    assert "Leeches 1% of maximum Life when you Cast a Spell" not in "\n".join(raw)  # (1.0.0 line 283)
    assert raw[-1] == "Regenerate (5-10) Life per second if you have cast a Spell Recently"  # (line 284)
    assert "After spending 200 Mana your next plant skill will be Overgrown" in raw  # (items10's line kept)


def test_under_0_5_nothing_changes(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    row = {"name": "Lifesprig", "raw": LIFESPRIG}
    assert unique_lines_10(row) is row


def test_a_line_already_there_is_not_added_twice(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    raw = "Keelhaul\nLinen Belt\nGrants Skill: Level (1-20) Geyser\nTrigger Geyser Skill when you use a Flask\n"
    assert unique_lines_10({"name": "Keelhaul", "raw": raw})["raw"].count("Geyser Skill") == 1
    assert unique_lines_10({"name": "Keelhaul", "raw": raw})["raw"].count("Grants Skill") == 1


def test_every_grant_rolls_to_20_and_names_a_1_0_skill():
    for name, (notes, _, added) in UNIQUE_LINES_10.items():
        assert notes, name
        for line in added:
            if line.startswith("Grants Skill"):
                assert line.startswith("Grants Skill: Level (1-20) "), line  # (THE USER's rule, 8 Dec)


def test_the_unread_lines_are_gap_rows():
    gaps = coverage.tool_unique_gaps()
    assert "Gain 1 Reaper's Touch per Power of slain Rare or Unique Enemies" in gaps["Deathblow"]
    assert "Skills which leap into the air grant Agility when you land" in gaps["Surefooted Sigil"]
    assert "Trigger Anchor Drop Skill when you Heavy Stun Rare and Unique Enemies" in gaps["Tidebreaker"]
    assert "Evasion Rating is doubled while Sprinting" in gaps["Gloomform"]
    assert "20% chance when you spawn a Remnant for it to be a Power Charge Remnant instead" in gaps["Powertread"]
    assert "+(50-60) to maximum Life" not in gaps.get("Apron of Emiran", frozenset())  # (PoB reads it)
    assert set(unique_lines10.ignored_lines()) <= set(UNIQUE_LINES_10)


def test_the_measured_lines_are_retired():
    # (POE2T24106, scratch/items9/probe9.py, 1.0 overlay: every grant adds its skill; Lifesprig's line LifeRegen 0 -> 7.5)
    ignored = unique_lines10.ignored_lines()
    assert not any(line.startswith("Grants Skill") for lines in ignored.values() for line in lines)
    assert "Lifesprig" not in ignored
    assert set(ignored) == {"Deathblow", "Elevore", "Geofri's Sanctuary", "Gloomform", "Pragmatism", "Powertread", "Reverie",
                            "Surefooted Sigil", "The Fallen Formation", "The Unleashed", "Tidebreaker"}


def test_blueflame_bracers_take_the_notes_ranges():
    row = next(r for r in preview.unique_rows() if r["name"] == "Blueflame Bracers")
    lines = row["raw"].splitlines()
    for line in ("(120-160)% increased Armour and Energy Shield", "+(10-20) to Intelligence",
                 "+(20-30)% to Fire Resistance", "+(20-30)% to Cold Resistance"):
        assert line in lines, line  # (1.0.0 lines 224, 227)
    assert not any(line.startswith(("134%", "+23%", "+21%")) for line in lines)


@pytest.mark.parametrize("name", ["Apron of Emiran", "Ashrend", "Tidebreaker", "Lifesprig", "Titanrot Cataphract"])
def test_the_pool_carries_them_under_1_0(monkeypatch, name):
    monkeypatch.setenv("POE2_RULES", "1.0")
    from builder.data import GameData, data_dir

    data = GameData(data_dir())
    raw = next(u["raw"] for u in data.uniques if u["name"] == name)
    for line in UNIQUE_LINES_10[name][2]:
        assert line in raw.splitlines(), (name, line)
