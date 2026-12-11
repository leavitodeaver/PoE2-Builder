"""SYNERGY8 (THE USER, 11 Dec: "synergy was meant to find mechanics and tactics that could boost each other"): the
complement table's two SUM states (builder/search/complements.py): Immobilised (Frozen, Pinned, Heavy Stunned or
Electrocuted) and Elemental Ailments (Ignite, Chill, Freeze, Shock, Electrocute), read by game data. Pure: the game tables
and PoB's gems.json, no PoB engine."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder.search import complements

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def gems() -> dict[str, dict]:
    path = next((ROOT / "data").glob("pob-*/gems.json"), None)
    if path is None or complements._tables() is None:
        pytest.skip("no PoB export / extracted game tables in this checkout (data/)")
    return {g["name"]: g for g in json.loads(path.read_text(encoding="utf-8"))["gems"] if not g.get("legacy")}


def test_the_sum_states_are_listed_after_the_old_ones():
    names = complements.STATE_NAMES
    assert names[-2:] == ("Immobilised", "Elemental Ailments")
    assert names.index("Heavy Stun") == 0  # (model_order's state order: the old states keep their turns)


def test_a_per_ailment_support_reads_elemental_ailments_and_each_element_builds_them(gems):
    reads = complements.main_reads([gems["Elemental Armament III"]])
    assert "Elemental Ailments" in reads
    for name in ("Ice Nova", "Fireball", "Spark"):
        assert "Elemental Ailments" in complements.builds(gems[name], set(reads)), name
    # (an explicit ailment stat outranks a plain elemental hit)
    assert complements.builds(gems["Fireball"], {"Elemental Ailments"})["Elemental Ailments"][0] == complements.EXPLICIT
    assert complements.builds(gems["Spark"], {"Elemental Ailments"})["Elemental Ailments"][0] == complements.GENERIC


def test_a_skill_that_cannot_inflict_elemental_ailments_builds_none(monkeypatch):
    # (1.0.0 line 1233: Elemental Conflux's "Cannot inflict Elemental Ailments"; the game's stat id)
    ids = {"X": frozenset({"cannot_inflict_elemental_ailments"}), "Y": frozenset()}
    monkeypatch.setattr(complements, "effect_stat_ids", lambda e: ids.get(e, frozenset()))
    gem = {"name": "a Lightning spell", "skillTypes": ["Spell", "Damage", "Lightning"]}
    assert "Elemental Ailments" not in complements.builds({**gem, "grantedEffectId": "X"}, {"Elemental Ailments"})
    assert "Elemental Ailments" in complements.builds({**gem, "grantedEffectId": "Y"}, {"Elemental Ailments"})


def test_immobilised_is_read_by_stat_and_by_a_build_line_and_built_by_its_four_parts(gems):
    assert "Immobilised" in complements.main_reads([gems["Pin II"]])
    # (the Tactician's Siege Ballista aura: "25% more Damage against Immobilised Enemies", a build line)
    assert "Immobilised" in complements.main_reads([gems["Siege Ballista"]],
                                                   ["25% more Damage against Immobilised Enemies"])
    built = {name: complements.builds(gems[name], {"Immobilised"}).get("Immobilised") for name in
             ("Ice Nova", "Leap Slam", "Glacial Cascade")}
    assert built["Ice Nova"][0] == complements.EXPLICIT  # (its freeze multiplier)
    assert built["Leap Slam"][0] == complements.EXPLICIT  # (its stun multiplier)
    assert built["Glacial Cascade"][0] == complements.GENERIC  # (its Cold hits fill the Freeze bar)


def test_an_elemental_main_finds_the_ailment_builders_as_payoff_partners(gems):
    # the reverse direction: a main that BUILDS ailments finds a payoff that reads their count
    built = complements.main_builds([gems["Ice Nova"]])
    assert "Elemental Ailments" in built and "Immobilised" in built
    payoffs = {r.name for r in complements.payoff_relevance({"Elemental Armament III": gems["Elemental Armament III"],
                                                             "Pin II": gems["Pin II"]}, built)}
    assert payoffs == {"Elemental Armament III", "Pin II"}


@pytest.mark.parametrize("text, state", [
    # (1.0.0 line 587: "Enemy" became "Target" in most skill text; the 1.0 preview Haemorrhage's own description)
    ("Three extended slashes; Bleeding targets are Ruptured; a gore explosion on Bleeding targets", "Bleed"),
    ("40% more Damage against Stunned Targets", "Heavy Stun"),
    ("20% more Damage against Burning Targets", "Ignite"),
    ("25% more Damage against Immobilised Targets", "Immobilised"),
    ("40% more Damage against Bleeding Enemies", "Bleed"),  # (0.5's wording still reads)
])
def test_the_text_reads_take_targets_as_well_as_enemies(text, state):
    assert state in complements.main_reads([{"name": "x", "description": text}])
