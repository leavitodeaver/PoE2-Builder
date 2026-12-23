"""SEARCHB48 row 2 (THE USER's own request): a required skill the weapon set can't use is no setup for it. Gladiator's Prowess strikes
with both Swords; the search delivered it beside a Sceptre, where PoB disables it, and it read 0 presses. A shield skill the same."""
from __future__ import annotations

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.skeletons import enumerate_skeletons, off_hand_needed, usable_with, weapon_archetypes

SWORD, SCEPTRE = "One Hand Sword", "Sceptre"
PROWESS = {"name": "Gladiator's Prowess", "skillTypes": ["Attack", "DualWieldOnly", "Melee"], "weaponTypes": [SWORD, "Two Hand Sword"]}
CHARGE = {"name": "Shield Charge", "skillTypes": ["Attack", "RequiresShield"], "weaponTypes": []}


@pytest.fixture(scope="module", autouse=True)
def data() -> GameData:
    try:
        return GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")


def test_what_the_off_hand_must_hold():
    assert usable_with(PROWESS, SWORD, (SWORD,)) and not usable_with(PROWESS, SWORD, (SCEPTRE,)) and not usable_with(PROWESS, SWORD, ())
    assert not usable_with(PROWESS, "One Hand Mace", (SWORD,))  # (the main hand still decides too)
    assert usable_with(CHARGE, SWORD, ("Shield",)) and not usable_with(CHARGE, SWORD, (SWORD,)) and not usable_with(CHARGE, "Bow", ("Quiver",))
    # the off hand not said (screen_rank.weapon_filter reads one weapon kind): only the main hand is judged
    assert usable_with(PROWESS, SWORD) and usable_with(CHARGE, SWORD)
    assert off_hand_needed({"skillTypes": ["Attack"], "weaponTypes": [SWORD]}) is None


def skeletons_of(**request):
    ctx = Context(make_payload(BuildRequest(ascendancies=["Acolyte of Chayula"], weapon_type=SWORD, offhand="weapon", **request)))
    found, problems = enumerate_skeletons(ctx, ["Cyclone"])
    return ctx, found, problems


def test_a_required_prowess_gets_two_swords():
    ctx, found, problems = skeletons_of(require={"skills": ["Cyclone", "Gladiator's Prowess"]})
    assert found, problems
    for s in found:  # held in set 1, or two swords in weapon set 2
        assert s.offhand == SWORD or (s.swap and s.swap_weapon == SWORD and s.swap_offhand == SWORD), (s.label, s.offhand, s.swap)
    assert any(s.offhand == SWORD and not s.swap for s in found)
    _, plain, _ = skeletons_of(require={"skills": ["Cyclone"]})
    assert {s.offhand for s in plain} == {SWORD} and not any(s.swap for s in plain)  # (AUDIT110 A67-570: a Sceptre can't hold Cyclone)


def test_with_no_weapon_swap_only_the_two_swords_are_left():
    _, found, problems = skeletons_of(require={"skills": ["Cyclone", "Gladiator's Prowess"]}, weapon_swap="never")
    assert found and {s.offhand for s in found} == {SWORD}, problems


def test_prowess_as_the_main_skill():
    ctx, _, _ = skeletons_of(require={"skills": ["Cyclone"]})
    archetypes, problems = weapon_archetypes(ctx, "Gladiator's Prowess")
    assert archetypes and {a[2] for a in archetypes} == {SWORD}, problems
