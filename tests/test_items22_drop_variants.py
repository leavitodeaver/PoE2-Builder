"""ITEMS22 (16 Dec 2026): bases the game drops in several versions under one name (27404403 BaseItemTypes: Tournament /
Shrouded Mail and their Runeforged copies with Fire / Cold / Lightning Resistance, Two-Stone Ring's three pairs,
Runeforged Sacrificial Regalia's four), where PoB's base table keeps only the last row written. The rare builder puts on
the version that scores best for the build; PoB's own row on a tie. Pure: no PoB."""
from __future__ import annotations

import os

import pytest

from builder.data import GameData
from builder.search import items10
from builder.search.gear import Gear


def _base(name: str) -> dict:
    try:
        return next(b for b in GameData().bases if b["name"] == name)
    except FileNotFoundError:
        pytest.skip("no game-data dump")


@pytest.mark.parametrize("name", sorted(items10.DROP_VARIANTS_10))
def test_each_listed_base_holds_one_of_its_versions(name, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    base = _base(name)
    assert items10.drop_variants_10(base) == items10.DROP_VARIANTS_10[name], (name, base.get("implicit"))


def test_versions_follow_the_game_rows():
    assert items10.DROP_VARIANTS_10["Tournament Mail"] == (
        "+(20-25)% to Fire Resistance", "+(20-25)% to Cold Resistance", "+(20-25)% to Lightning Resistance")
    assert "+(12-16)% to Fire and Lightning Resistances" in items10.DROP_VARIANTS_10["Two-Stone Ring"]
    regalia = items10.DROP_VARIANTS_10["Runeforged Sacrificial Regalia"]
    assert len(regalia) == 4 and all(t.startswith("+1 to Level of all Corrupted Skill Gems") for t in regalia)


def test_0_5_and_other_bases_are_as_they_are(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.drop_variants_10({"name": "Tournament Mail", "implicit": "+(20-25)% to Lightning Resistance"}) == ()
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert items10.drop_variants_10({"name": "Plate Vest", "implicit": None}) == ()
    # (the data moved on: a base whose own implicit is none of the listed versions is left alone)
    assert items10.drop_variants_10({"name": "Tournament Mail", "implicit": "something else"}) == ()


def _gear(scores: dict[str, float]):
    gear = object.__new__(Gear)
    seen = []

    def deltas(slot, raws):
        seen.append(raws)
        return [(next((v for k, v in scores.items() if k in raw), 0.0), None) for raw in raws]

    gear.deltas = deltas
    return gear, seen


def test_the_rare_builder_takes_the_best_scoring_version(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    base = {"name": "Tournament Mail", "type": "Body Armour", "implicit": "+(20-25)% to Lightning Resistance"}
    gear, seen = _gear({"Fire Resistance": 2.0, "Cold Resistance": 1.0, "Lightning Resistance": 1.0})
    chosen = gear.drop_variant("Body Armour", base, 82)
    assert chosen["implicit"] == "+(20-25)% to Fire Resistance" and len(seen) == 1 and len(seen[0]) == 3
    assert base["implicit"] == "+(20-25)% to Lightning Resistance"  # (the shared base dict isn't changed)


def test_a_tie_keeps_pobs_row(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    base = {"name": "Tournament Mail", "type": "Body Armour", "implicit": "+(20-25)% to Lightning Resistance"}
    gear, _ = _gear({})
    assert gear.drop_variant("Body Armour", base, 82) is base


def test_a_base_with_one_version_scores_nothing_extra(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    gear, seen = _gear({})
    base = {"name": "Plate Vest", "type": "Body Armour", "implicit": None}
    assert gear.drop_variant("Body Armour", base, 82) is base and not seen
