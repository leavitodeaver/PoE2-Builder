"""(FIX5, U604) One use, two hits on the boss: Siege Cascade, Explosive Spear, Phantasmal Arrow and Stormcaller Arrow; Coiling Bolts as a row."""
from __future__ import annotations

import pytest

from builder.search import models
from builder.search.models import HIT_CUT_PER_USE, Skill


def sets(first: str, second: str, a: float, b: float) -> list[dict]:
    return [{"label": first, "TotalDPS": a}, {"label": second, "TotalDPS": b}]


@pytest.mark.parametrize("name, first, second, a, b", [
    ("Siege Cascade", "Impact", "Explosion", 145.0, 543.0), ("Explosive Spear", "Spear", "Explosion", 156.0, 489.0),
    ("Phantasmal Arrow", "Arrow", "Explosion", 62.0, 374.0), ("Stormcaller Arrow", "Arrow", "Bolt", 62.0, 367.0)])
def test_both_hits_of_a_use_count(name, first, second, a, b):
    mods, notes = models.both_parts_model(Skill(name, 1, attack=True), second, sets(first, second, a, b), stats={})
    assert mods[0]["value"] == pytest.approx(100 * a / b, abs=0.01) and mods[0][HIT_CUT_PER_USE] == 2
    assert f"{first} {a:,.1f} + {second} {b:,.1f}" in notes[0]["basis"] and "{" not in notes[0]["basis"] + notes[0]["play"]
    assert ("in the ground" in notes[0]["basis"]) == (name in models.EMBEDDED_ARROWS)
    # the weaker part scored: a little less, so the search keeps the stronger
    less, _ = models.both_parts_model(Skill(name, 1, attack=True), first, sets(first, second, a, b), stats={})
    assert less[0]["value"] == pytest.approx(100 * ((a + b) / a * models.PART_STEER - 1), abs=0.01)


def test_coiling_bolts_are_a_row_and_no_line():
    mods, notes = models.both_parts_model(Skill("Coiling Bolts", 1, spell=True), "Physical", sets("Physical", "Chaos", 300.0, 300.0))
    assert mods == [] and "x2.000 (UNVERIFIED)" in notes[0]["basis"]


def test_the_sets_carry_the_games_labels():
    from builder import ROOT

    files = sorted((ROOT / "data" / "pob-data-1_0").glob("game-*/Data/Skills"))
    if not files:
        pytest.skip("no 1.0 data here")
    text = "".join((files[-1] / f"act_{x}.lua").read_text(encoding="utf-8") for x in ("str", "dex", "int"))
    ids = {"Siege Cascade": "SiegeCascadePlayer", "Explosive Spear": "ExplosiveSpearPlayer", "Phantasmal Arrow": "PhantasmalArrowPlayer",
           "Stormcaller Arrow": "StormcallerArrowPlayer", "Coiling Bolts": "CoilingBoltsPlayer"}
    for name, (labels, _) in models.TWO_HIT_SETS.items():
        start = text.index(f'skills["{ids[name]}"]')
        block = text[start:text.index('\nskills["', start + 10)]
        assert all(f'label = "{label}"' in block for label in labels), name
