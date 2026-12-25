"""SEARCHB50, FRESH1's D54: Continue threw a delivered build away and began from nothing, and "optimize one part" refused it, when the
earlier search had named a skill the build doesn't hold (a Lightning Arrow build set up around Purity of Lightning: D21)."""

from __future__ import annotations

from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.skeletons import seed_skeleton

FACTS = {"ascendClassName": "Deadeye", "className": "Ranger", "passives": [],
         "skillGroups": [{"enabled": True, "main": True, "fromItem": False, "set1": True,
                          "gems": [{"name": "Lightning Arrow", "support": False}]}],
         "items": [{"slot": "Weapon 1", "type": "Bow", "base": "Gemini Bow", "rarity": "RARE", "name": "Rare"},
                   {"slot": "Weapon 2", "type": "Quiver", "base": "Visceral Quiver", "rarity": "RARE", "name": "Rare"}]}


def start(central=None, chosen=None):
    origin = {"seed_code": "x", "origin": {"kind": "continue", "result": "x.json", "central_skill": central}} if central else {}
    ctx = Context(make_payload(BuildRequest(level=90, ascendancies=["Deadeye"], **origin)))
    return seed_skeleton(ctx, FACTS, chosen)


def test_a_continue_run_falls_back_to_the_skill_the_code_was_saved_on():
    found, notes = start(central="Purity of Lightning")
    assert found is not None and found.main_skill == "Lightning Arrow" and found.seeded
    assert any("Purity of Lightning" in n and "goes on from Lightning Arrow" in n for n in notes)


def test_a_central_skill_the_build_holds_stays():
    found, notes = start(central="Lightning Arrow")
    assert found.main_skill == "Lightning Arrow" and not notes


def test_a_skill_the_search_picks_for_a_start_of_its_own_is_never_swapped():
    """(SEARCHD4) free_main_skills starts the same code on another skill, which setup_seed then adds."""
    found, _ = start(chosen="Ice Shot")
    assert found.main_skill == "Ice Shot"
