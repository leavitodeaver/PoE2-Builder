"""ITEMS10 (13 Dec 2026; the manager 03:07): Hinekora's Will, Makoto and Reins of the Lord with confirmed lines
(scratch/items10/stage10.py), and Makoto's Sword conversion stand-in (ledger/entries/items-items10.yaml; real PoB:
POE2T24120 / POE2T24121)."""
from builder import preview
from builder.data import tool_uniques
from builder.ledger import coverage, item_lines, translate


def test_the_three_are_staged_with_their_sources_and_bases():
    tool = {r["name"]: r for r in tool_uniques()}
    row = tool["Hinekora's Will"]
    assert row["base"] == "Stellar Amulet" and row["only_1_0"] and row["raw"].splitlines()[:2] == ["Hinekora's Will", "Stellar Amulet"]
    assert "Grants Skill: Level (1-20) Future-Past" in row["raw"]
    rows = {r["name"]: r for r in preview.unique_rows()}
    assert rows["Makoto"]["base"] == "Cursed Blade" and rows["Reins of the Lord"]["base"] == "Scarlet Pendant"
    assert "Grants Skill: Level (1-20) Perfect Draw" in rows["Makoto"]["raw"]
    bases = {b["name"]: b for b in preview.base_rows()}
    blade = bases["Cursed Blade"]
    assert blade["weapon"] == {"PhysicalMin": 62, "PhysicalMax": 104, "CritChanceBase": 5, "AttackRateBase": 1.25, "Range": 16}
    assert blade["req"] == {"level": 65, "str": 79, "dex": 57} and bases["Scarlet Pendant"]["req"] == {"level": 60}


def test_the_unread_lines_are_gaps():
    gaps = {**coverage.tool_unique_gaps(), **coverage.preview_unique_gaps()}
    assert "Skills have 33% chance to not expend their Cooldowns when used" in gaps["Hinekora's Will"]
    assert "Losing Life causes you to gain that much Corrupted Blood" in gaps["Reins of the Lord"]
    assert any("Entropic Wasting" in line for line in gaps["Makoto"])


def test_makotos_conversion_gets_its_sword_stand_in():
    # (POE2T24121: Perfect Draw with Makoto 144.54 DPS raw, 169.56 with the stand-in)
    entry, lines = translate("Sword Skills Convert 73% of Physical Damage to Chaos Damage")
    assert entry.id == "items-sword-skills-convert-physical-to-chaos" and entry.on_items
    assert item_lines(lines) == ["Sword Attacks have 73% of Physical Damage Converted to Chaos Damage"]
