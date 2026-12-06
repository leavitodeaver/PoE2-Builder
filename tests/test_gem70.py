"""GEM70: pure tests (no PoB engine) for GEM70's models."""

from __future__ import annotations

from builder.search import models


def test_lamb_two_makes_a_full_life_minion_eligible_and_lamb_minions_go_first():
    others = [("Skeletal Brute", 4_000.0), ("Skeletal Warrior", 900.0), ("Skeletal Reaver", 5_000.0)]
    eligible, bigger, how = models.lamb_demise_targets(others, 1_096.0, {"Skeletal Brute": True})
    # the Lamb II Brute is eligible above the threshold and is taken before the Warrior (the 6 m preference)
    assert eligible == [("Skeletal Brute", 4_000.0)] and bigger == [("Skeletal Reaver", 5_000.0)]
    assert "Detonatable above the 1,096 threshold" in how and "without it: Skeletal Brute" not in how
    assert "picks" not in how  # (the Brute is the biggest eligible anyway: no preference row)


def test_without_lamb_the_pick_is_unchanged():
    others = [("Skeletal Warrior", 900.0), ("Skeletal Reaver", 5_000.0)]
    assert models.lamb_demise_targets(others, 1_096.0, {}) == (
        [("Skeletal Warrior", 900.0)], [("Skeletal Reaver", 5_000.0)], "")


def test_lamb_one_only_prefers_an_eligible_supported_minion():
    others = [("Skeletal Warrior", 900.0), ("Skeletal Sniper", 700.0), ("Skeletal Reaver", 5_000.0)]
    eligible, bigger, how = models.lamb_demise_targets(others, 1_096.0, {"Skeletal Sniper": False,
                                                                         "Skeletal Reaver": False})
    assert eligible == [("Skeletal Sniper", 700.0)] and bigger == [("Skeletal Reaver", 5_000.0)]
    assert "without it: Skeletal Warrior (900 Life)" in how


def test_lamb_on_a_minion_the_command_cannot_reach_is_said():
    eligible, bigger, how = models.lamb_demise_targets([("Skeletal Warrior", 900.0)], 1_096.0, {"Mist Raven": True})
    assert eligible == [("Skeletal Warrior", 900.0)] and bigger == []
    assert "none of its minions is a target" in how and "UNVERIFIED" in how


def test_lamb_stats_are_the_gem_stats():
    assert models.LAMB_ALWAYS_STAT == "sacrificial_lamb_minion_always_detonatable"
    assert models.LAMB_RADIUS_STAT == "support_sacrificial_lamb_base_radius"


def test_crystal_impale_row_is_one_impaling_hit_an_explosion_read_by_impale_parts():
    name, uses, row = models.crystal_impale_row("Glacial Bolt", 2.0, 1_000.0, 100.0, 1.5, True)
    parts = models.impale_parts(row)
    assert uses == 2.0 and "Crystalline Shards" in name
    assert parts["hits"] == 2.0 and parts["inflict"] == 1.0 and parts["extract"] == 0.0
    assert parts["magnitude"] == models.IMPALE_STORED * 1.5 * 1_000.0


def test_crystal_impales_are_extracted_by_the_attack_hits_strongest_first():
    source = models.crystal_impale_row("Frost Wall", 0.5, 2_000.0, 100.0, 1.0, True)
    attack = ("Crossbow Shot", 4.0, {"TotalDPS": 4.0, "AverageHit": 1.0, "LedgerImpaleExtract": 1.0, "speed": 4.0})
    extra, how = models.impale_others(None, [source, attack])
    assert extra == 0.5 * models.IMPALE_STORED * 2_000.0  # (every explosion's Impale Extracted: 4 extractions a second)
    assert "Frost Wall's Ice Crystal explosions" in how


def test_crystal_impale_row_is_none_without_a_stored_impale():
    assert models.crystal_impale_row("Frost Wall", 0.0, 100.0, 100.0, 1.0, True) is None
    assert models.crystal_impale_row("Frost Wall", 1.0, 100.0, 100.0, 1.0, False) is None  # (Cold can't Impale)
    assert models.crystal_impale_row("Frost Wall", 1.0, 0.0, 100.0, 1.0, True) is None


def test_ice_crystal_sets_are_the_vendored_is_ice_crystal_explosion_sets():
    import re
    from pathlib import Path

    found = {}
    for path in (Path(__file__).resolve().parents[1] / "vendor/PathOfBuilding-PoE2/src/Data/Skills").glob("*.lua"):  # (GEM72: not the cwd)
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r'skills\["(\w+)"\] = \{\s*name = "([^"]*)"', text):
            end = text.find('\nskills["', m.end())
            body = text[m.end():end if end > 0 else None]
            sets = [label for label, rest in re.findall(r'label = "([^"]*)"(.*?)(?=label = "|\Z)', body, re.S)
                    if "is_ice_crystal_explosion" in rest]
            if sets and "SkillType.IceCrystal]" in body:
                found[m.group(2)] = tuple(sets)
    assert found == models.ICE_CRYSTAL_SETS
