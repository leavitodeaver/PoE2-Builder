"""COV65: an item's "Allocates X" grants a notable whose PoB tree name carries a stray space (Inherited Strength,
node 46683, "Inherited Strength " in TreeData 0_5). PoB trims the line's name but keys tree.notableMap on the untrimmed
name, so the anoint / Megalomaniac line granted nothing (probe POE2T1581); engine/bridge.lua's installDerived wraps
PassiveSpec.ResolveGrantedPassiveNodes to match the trimmed key on a complete miss (probe POE2T1582)."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData

AMULET = "Rarity: Normal\nStellar Amulet\nImplicits: 1\n{enchant}Allocates %s"


def untrimmed_notables() -> list[str]:
    return sorted(n["name"] for n in GameData().tree["nodes"]
                  if n.get("type") == "Notable" and isinstance(n.get("name"), str) and n["name"] != n["name"].strip())


def test_the_tree_still_has_a_notable_named_with_a_stray_space():
    # If a tree refresh trims it, the bridge wrap is idle (harmless) and this test says so
    assert "Inherited Strength " in untrimmed_notables()


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def granted(engine, name: str) -> set[str]:
    engine.call("newBuild")
    engine.call("equip", slot="Amulet", raw=AMULET % name)
    src = engine.call("sourceLines")
    lines = src["lines"] if isinstance(src, dict) else src
    return {line["source"] for line in lines if line["source"].startswith("passive:")}


def test_an_anoint_grants_a_notable_whose_tree_name_has_a_stray_space(engine):
    assert granted(engine, "Paragon") == {"passive:Paragon"}  # a plain name, as PoB always did
    for written in ["Inherited Strength", "Inherited Strength "]:
        assert granted(engine, written) == {"passive:Inherited Strength "}, written
    for name in untrimmed_notables():
        assert granted(engine, name.strip()) == {f"passive:{name}"}, name
    assert granted(engine, "No Such Notable") == set()  # a miss stays a miss


# (ledger/entries/items-cov65.yaml) GEM53's Flame Wall look stat, and the Aldur runes' transform line in an import
def test_cov65_flame_wall_projectile_look_is_no_effect_and_its_damage_stays_open():
    from builder.ledger import coverage
    covered = coverage.stat_entries()
    hit = coverage.stat_covered(covered, "firewall_attached_projectile_effect_mtx", "Flame Wall")
    found = hit or coverage.gem_stat_pattern_entry("firewall_attached_projectile_effect_mtx", "Flame Wall")
    assert found and "no-effect-cov65-firewall-projectile-mtx" in str(found), found
    for stat in ("firewall_minimum_added_fire_damage", "firewall_maximum_added_fire_damage", "firewall_applies_%_fire_exposure"):
        assert not coverage.gem_stat_pattern_entry(stat, "Flame Wall"), stat  # the real damage is not marked


def test_cov65_aldur_transform_lines_are_no_effect_in_imports():
    from builder.ledger import coverage
    for line in ("Transforms all Cold and Lightning modifiers on the item into equivalent Fire modifiers",
                 "Transforms all Fire and Lightning modifiers on the item into equivalent Cold modifiers",
                 "Transforms all Fire and Cold modifiers on the item into equivalent Lightning modifiers",
                 "Transforms all Fire, Cold and Lightning modifiers on the item into equivalent Chaos modifiers",
                 "When socketed, transforms all Fire and Lightning modifiers to equivalent Cold modifiers"):
        assert coverage.ignored_line_status(line, True)[:2] == ("ledger", "no-effect-cov65-aldur-transform-in-imports"), line
    # the Resistance runes' line is a different text
    assert coverage.ignored_line_status(
        "Transforms all Fire and Cold Resistance modifiers on an item to equivalent Lightning Resistance modifiers",
        True)[1] != "no-effect-cov65-aldur-transform-in-imports"
