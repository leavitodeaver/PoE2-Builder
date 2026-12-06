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


# (TRAIN 159's readers, the manager 29 Nov 01:50) each line / stat marked, and its reader still in the landed code
T159_LINES = {
    "model-read-cov65-guided-meteoric-shrine": ["Grants effect of Guided Meteoric Shrine"],
    "model-read-cov65-bond-of-the-wolf-onslaught": ["Companions have 50% chance to gain Onslaught on Kill"],
    "model-read-cov65-lord-of-the-squall": ["Grant Elemental Archon to your Minions for 5 seconds when they Revive"],
    "model-read-cov65-aftershock-area": ["Slam Skills you use yourself have 30% increased Aftershock Area of Effect"],
    "model-read-cov65-the-natural-order": [
        "Unique Tamed Beasts are Possessed by random Azmeri Spirits, changing every 20 seconds"],
    "model-mechc72-finality": ["Gain Finality for 0.5 seconds per Combo expended when using Skills",
                               "Gain Finality for 0.2 seconds per Combo expended when using Skills"],
    "model-read-cov65-pyromantic-pact-flame-rules": [
        "Lose all Infernal Flame on reaching maximum Infernal Flame",
        "25% of Infernal Flame lost per second if none was gained in the past 2 seconds"],
    "model-read-cov65-maximum-quality-is": ["Maximum Quality is 40%"],
}


def test_cov65_train159_lines_are_marked_and_their_readers_match():
    from builder.ledger import coverage, model_entry
    from builder.search import assumptions, context, models, rares
    for entry, lines in T159_LINES.items():
        for line in lines:
            assert model_entry(line).id == entry, line
            assert coverage.ignored_line_status(line, True)[0] == "model", line
    # the readers, as landed (ac2ff770)
    assert models.GUIDED_SHRINE.search("Grants effect of Guided Meteoric Shrine").group(1) == "Meteoric"
    assert models.guided_meteor_model(["Grants effect of Guided Meteoric Shrine"], 90, 0)[0]
    assert models.guided_meteor_model(["Grants effect of Guided Tempest Shrine"], 90, 0) == ([], [])
    assert models.COMPANION_KILL_ONSLAUGHT.match(T159_LINES["model-read-cov65-bond-of-the-wolf-onslaught"][0])
    assert models.LORD_SQUALL.match(T159_LINES["model-read-cov65-lord-of-the-squall"][0])
    assert models.aftershock_area_increase(T159_LINES["model-read-cov65-aftershock-area"], True)[0] > 0
    assert models.NATURAL_ORDER_LINE == T159_LINES["model-read-cov65-the-natural-order"][0]
    assert models.FINALITY.match(T159_LINES["model-mechc72-finality"][0]) and models.FINALITY_ENTRY == "model-mechc72-finality"
    assert callable(assumptions.finality_share_of)
    pact = T159_LINES["model-read-cov65-pyromantic-pact-flame-rules"]
    assert models.PACT_RESET.match(pact[0]) and models.PACT_DECAY.match(pact[1])
    assert context.MAXIMUM_QUALITY_IS.match("Maximum Quality is 40%") and rares.MAX_QUALITY_RUNE.match("Maximum Quality is 40%")
    # the other two Guided Shrines: left open here (a labelled 0), modelled since by COVU1 (guided_tempest_freezing_model)
    for line in ("Grants effect of Guided Freezing Shrine", "Grants effect of Guided Tempest Shrine"):
        assert model_entry(line).id == "model-covu1-guided-tempest-freezing-shrines", line


def test_cov65_train159_stats_are_marked():
    from builder.ledger import coverage
    from builder.search import models
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "ancestral_cry_non_skill_physical_to_fire_convert_%", "Ancestral Cry") == (
        "model", "model-read-cov65-kaom-physical-to-fire")
    assert models.KAOM_CONVERT_TO_FIRE == 100.0
    for stat, skill in (("support_ice_bite_base_buff_duration", "Ice Bite I"),
                        ("support_ice_bite_base_buff_duration", "Ice Bite II"),
                        ("support_innervate_buff_base_duration_ms", "Innervate")):
        assert coverage.stat_covered(covered, stat, skill) == ("model", "model-read-cov65-support-buff-seconds"), stat
    # Flame Wall's projectile damage is MECHB55's (counted), not this file's
    assert coverage.stat_covered(covered, "flame_wall_minimum_added_fire_damage", "Flame Wall") == (
        "model", "model-mechb55-flame-wall-projectiles")
