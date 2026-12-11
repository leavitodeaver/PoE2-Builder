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
    assert "Weapon swap to 'never'" in found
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


# (SLOTS1 phase 2; THE USER 11 Dec: "that needs to account for the alterations to that screen as well, like ritualist
# having 3 ring slots and master at arms having 3 weapon swaps and any others I'm forgetting")
def layout(data, **fields):
    return {s["slot"]: s for s in slot_picks.slot_layout(BuildRequest(**{**BASE, **fields}), data)["slots"]}


def test_ring_3_exists_only_with_a_ring_slot_passive_the_request_allows(data):
    ritualist = dict(class_name=None, ascendancies=["Ritualist"])
    assert layout(data, **ritualist)["Ring 3"]["state"] == "if" and "Unfurled Finger" in layout(data, **ritualist)["Ring 3"]["why"]
    assert problems(data, {"slot": "Ring 3", "base": slot_picks.slot_bases(data, "Ring 3")[0]["name"]}, **ritualist) == []
    assert layout(data)["Ring 3"]["state"] == "no"  # (a Monk: no Ritualist)
    found = " | ".join(problems(data, {"slot": "Ring 3", "base": slot_picks.slot_bases(data, "Ring 3")[0]["name"]}))
    assert "this build has no such slot" in found and "Unfurled Finger" in found
    banned = layout(data, **ritualist, forbid={"passives": ["Unfurled Finger"]})["Ring 3"]
    assert banned["state"] == "no"


def test_the_third_weapon_set_is_shown_but_refused_until_pob_has_it(data):
    third = layout(data, class_name=None, ascendancies=[])["Weapon 1 Set 3"]
    assert third["state"] == "if" and not third["calculated"] and "Manifold Master" in third["why"]
    found = " | ".join(problems(data, {"slot": "Weapon 1 Set 3", "unique": "Benevolence"}, class_name=None,
                                ascendancies=[]))
    assert "PoB can't score a third weapon set yet" in found and "pick it in weapon set 1 or 2" in found
    assert layout(data)["Weapon 1 Set 3"]["state"] == "no"  # (a Monk: no Master at Arms)
    assert layout(data, class_name=None, ascendancies=[], weapon_swap="never")["Weapon 2 Set 3"]["state"] == "no"


def test_body_armour_charm_flask_and_ring_changes_refuse_picks_with_the_reason(data):
    body = slot_picks.slot_bases(data, "Body Armour")[0]["name"]
    # The Bringer of Rain: "Can't use Body Armour"
    rain = dict(require={"uniques": ["The Bringer of Rain"]})
    assert layout(data, **rain)["Body Armour"]["state"] == "no"
    assert "Can't use Body Armour" in " | ".join(problems(data, {"slot": "Body Armour", "base": body}, **rain))
    # Smith's Masterwork required: a Normal body armour only (a base pick passes, a rare / unique pick doesn't)
    smith = dict(class_name="Warrior", ascendancies=["Smith of Kitava"], require={"passives": ["Smith's Masterwork"]})
    assert problems(data, {"slot": "Body Armour", "base": body}, **smith) == []
    found = " | ".join(problems(data, {"slot": "Body Armour", "base": body,
                                       "mods": [{"group": "IncreasedLife"}]}, **smith))
    assert "a Normal Body Armour only" in found
    # Oasis: 'Cannot use Charms'
    oasis = dict(require={"passives": ["Oasis"]})
    assert all(s["state"] == "no" for n, s in layout(data, **oasis).items() if n.startswith("Charm"))
    charm = slot_picks.slot_bases(data, "Charm 1")[0]["name"]
    assert "Cannot use Charms" in " | ".join(problems(data, {"slot": "Charm 1", "base": charm}, **oasis))
    # Thief's Torment in Ring 1: 'Can't use other Rings' turns Ring 2 off
    ring = slot_picks.slot_bases(data, "Ring 2")[0]["name"]
    found = " | ".join(problems(data, {"slot": "Ring 1", "unique": "Thief's Torment"}, {"slot": "Ring 2", "base": ring}))
    assert "Can't use other Rings" in found


def test_a_ring_3_pick_needs_three_ring_slots():
    from builder.search.required_items import rings_needed

    ctx = ctx_for(class_name=None, ascendancies=["Ritualist"],
                  slot_picks=[{"slot": "Ring 3", "base": "Gold Ring"}])
    assert not ctx.compiled.errors, ctx.compiled.errors
    assert rings_needed(ctx) == 3


RING_PASTE = """Rarity: RARE
Woe Loop
Amethyst Ring
Item Level: 80
+30% to Cold Resistance"""


def test_a_pasted_pick_is_owned_by_default_and_unticked_is_priced(data):
    """(THE USER 11 Dec 15:16) the 'owned' box is ticked by default for a pasted item (free); unticked, the item is
    priced from the market. A unique / base pick isn't owned unless ticked."""
    from builder.request.constraints import compile_request

    def owned(*picks):
        compiled = compile_request(BuildRequest(**BASE, slot_picks=list(picks)), data)
        assert not compiled.errors, compiled.errors
        return compiled.picks["owned"]

    assert owned({"slot": "Ring 1", "text": RING_PASTE}) == {"Ring 1": True}
    assert owned({"slot": "Ring 1", "text": RING_PASTE, "owned": False}) == {"Ring 1": False}
    assert owned({"slot": "Weapon 1", "unique": "Benevolence"}) == {"Weapon 1": False}


def test_a_pasted_rare_reads_its_affixes_for_the_price_model():
    from builder.search.rares import AffixPools, mod_lines, rare_price

    ctx = ctx_for()
    pool = AffixPools(ctx).pool("Amethyst Ring")
    affixes = slot_picks.paste_affixes(pool, RING_PASTE, slot_picks.mods_by_id(ctx.data))
    assert len(affixes) == 1 and "Cold" in " ".join(affixes[0].lines)
    # (its tier: the one whose range holds the rolled 30)
    ranges = mod_lines(slot_picks.mods_by_id(ctx.data)[affixes[0].id])
    assert any(slot_picks._within(line, "+30% to Cold Resistance") for line in ranges), ranges
    assert rare_price("Ring 1", affixes) > 0
