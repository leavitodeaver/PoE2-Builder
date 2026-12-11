"""SLOTS1 part 2 (THE USER, 11 Dec 2026: "click on a slot, add whatever piece of gear you want in that slot, and then the
optimizer builds around those choices"): the request's slot_picks, their legality (Check request) and the options a slot
offers. Pure: the real game data, no PoB."""

from __future__ import annotations

import pytest

from builder.request import slot_picks
from builder.request.schema import BuildRequest

BASE = dict(level=95, class_name="Monk", ascendancies=["Acolyte of Chayula"])


@pytest.fixture(scope="module")
def data():
    from builder.data import GameData

    return GameData()


def problems(data, *picks, **fields):
    return slot_picks.check(BuildRequest(**{**BASE, **fields, "slot_picks": list(picks)}), data)


def test_each_slot_holds_its_classes(data):
    assert "One Hand Sword" in slot_picks.slot_classes(data, "Weapon 1")
    assert "Focus" in slot_picks.slot_classes(data, "Weapon 2") and "Focus" not in slot_picks.slot_classes(data, "Weapon 1")
    assert slot_picks.slot_classes(data, "Ring 2") == ["Ring"]
    assert slot_picks.slot_classes(data, "Helmet") == ["Helmet"]
    assert all(b.get("subType") == "Life" for b in slot_picks.slot_bases(data, "Flask 1"))
    assert "Charm 1" in slot_picks.pick_slots() and "Weapon 1 Swap" in slot_picks.pick_slots()


def test_slot_options_give_bases_uniques_and_mod_groups(data):
    options = slot_picks.slot_options(data, "Weapon 1")
    assert "Benevolence" in options["uniques"]
    assert any(b["type"] == "One Hand Sword" for b in options["bases"])
    helmet = slot_picks.slot_options(data, "Helmet")
    life = [m for m in helmet["mods"] if m["group"] == "IncreasedLife"]
    assert life and "#" in life[0]["line"] and "maximum Life" in life[0]["line"]


def test_a_legal_pick_of_each_kind_passes(data):
    helmet_base = slot_picks.slot_bases(data, "Helmet")[0]["name"]
    assert problems(data, {"slot": "Weapon 1", "unique": "Benevolence"},
                    {"slot": "Helmet", "base": helmet_base},
                    {"slot": "Gloves", "mods": [{"group": "IncreasedLife", "line": "+# to maximum Life"}]}) == []


def test_illegal_picks_are_refused_with_the_reason(data):
    assert problems(data, {"slot": "Weapon 2", "unique": "Benevolence"}) == []  # (a sword may sit in the off hand)
    found = " | ".join(problems(data, {"slot": "Helmet", "unique": "Benevolence"}))
    assert "Benevolence is a One Hand Sword, and Helmet holds a Helmet" in found
    found = " | ".join(problems(data, {"slot": "Ring 1", "base": "Commander Sword"}))
    assert "Commander Sword is a One Hand Sword, and Ring 1 holds a Ring" in found
    found = " | ".join(problems(data, {"slot": "Helmet", "unique": "Benevolence", "base": "Commander Sword"}))
    assert "pick ONE" in found
    found = " | ".join(problems(data, {"slot": "Helmet", "unique": "No Such Item"}))
    assert "no unique named" in found
    found = " | ".join(problems(data, {"slot": "Weapon 1 Swap", "unique": "Benevolence"}, weapon_swap="never"))
    assert "forbids weapon swap" in found
    found = " | ".join(problems(data, {"slot": "Belt", "mods": [{"group": "NoSuchGroup", "line": "nothing"}]}))
    assert "nothing can't roll on any Belt base" in found
    found = " | ".join(problems(data, {"slot": "Neck", "unique": "Benevolence"}))
    assert "isn't one of" in found


def ctx_for(**fields):
    from builder.search.context import Context, make_payload

    return Context(make_payload(BuildRequest(**{**BASE, **fields})))


def test_compile_gives_the_search_its_picks(data):
    from builder.request.constraints import compile_request

    compiled = compile_request(BuildRequest(**BASE, slot_picks=[
        {"slot": "Weapon 1", "unique": "Benevolence", "owned": True},
        {"slot": "Gloves", "mods": [{"group": "IncreasedLife"}]}]), data)
    assert not compiled.errors, compiled.errors
    assert compiled.picks["uniques"] == {"Weapon 1": "Benevolence"} and compiled.picks["owned"]["Weapon 1"]
    assert compiled.picks["rares"] == {"Gloves": {"base": None, "groups": ["IncreasedLife"]}}
    bad = compile_request(BuildRequest(**BASE, slot_picks=[{"slot": "Helmet", "unique": "Benevolence"}]), data)
    assert any(i.field == "slot_picks" for i in bad.errors)


def test_a_weapon_pick_decides_the_hand_it_sits_in():
    from builder.search.skeletons import enumerate_skeletons

    # a spell, no weapon rule: the picked sword in the MAIN hand
    ctx = ctx_for(slot_picks=[{"slot": "Weapon 1", "unique": "Benevolence"}])
    found, problems = enumerate_skeletons(ctx, ["Enfeeble"])
    print([s.label for s in found], problems)
    assert found and not problems and all(s.weapon == "One Hand Sword" and not s.swap for s in found)
    # the same sword picked for the OFF hand: a setup with it there
    ctx = ctx_for(slot_picks=[{"slot": "Weapon 2", "unique": "Benevolence"}])
    found, problems = enumerate_skeletons(ctx, ["Enfeeble"])
    print([s.label for s in found], problems)
    assert found and not problems and all(s.offhand == "One Hand Sword" for s in found)
    # picked for weapon swap: the user's own choice, no tick needed
    ctx = ctx_for(slot_picks=[{"slot": "Weapon 1 Swap", "unique": "Benevolence"}])
    found, problems = enumerate_skeletons(ctx, ["Ice-Tipped Arrows"])
    print([s.label for s in found], problems)
    assert found and not problems and all(s.swap and s.swap_weapon == "One Hand Sword" for s in found)
    # a main skill that can't hold it in the picked hand: the closest, with the reason
    ctx = ctx_for(slot_picks=[{"slot": "Weapon 1", "unique": "Benevolence"}])
    found, problems = enumerate_skeletons(ctx, ["Ice-Tipped Arrows"])
    print([s.label for s in found], problems)
    assert found and "Benevolence (One Hand Sword)" in " ".join(problems)


def test_has_group_reads_any_tier(data):
    ctx = ctx_for()
    assert slot_picks.has_group(ctx, "Rarity: RARE\nX\nY\n+87 to maximum Life\n", "IncreasedLife")
    assert not slot_picks.has_group(ctx, "Rarity: RARE\nX\nY\n+30% to Fire Resistance\n", "IncreasedLife")
