"""SEARCHB49 (AUDIT110 A67-562): a unique Sceptre that grants a skill sits in the off hand beside a named one-handed weapon."""
from __future__ import annotations

import pytest

from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.skeletons import enumerate_skeletons, unique_off_hand


def setups(skill, source, **request):
    ctx = Context(make_payload(BuildRequest(ascendancies=["Stormweaver"], **request)))
    found, problems = enumerate_skeletons(ctx, [skill])
    return {(s.weapon, s.offhand) for s in found if s.granted_by == f"unique:{source}"}, problems


@pytest.mark.parametrize("weapon", ["Spear", "One Hand Mace", "Wand"])
def test_a_granting_sceptre_beside_the_named_weapon(weapon):
    assert setups("Azmerian Wolf", "Sylvan's Effigy", weapon_type=weapon) == ({(weapon, "Sceptre")}, [])


def test_where_the_pair_is_not_legal_or_not_asked_for():
    got, problems = setups("Azmerian Wolf", "Sylvan's Effigy", weapon_type="Bow")
    assert got == set() and any("can't be used with a Bow" in p for p in problems)
    for request in ({}, {"weapon_type": "Sceptre"}):  # (as before: the main hand holds it)
        got, _ = setups("Azmerian Wolf", "Sylvan's Effigy", **request)
        assert got and {w for w, _ in got} == {"Sceptre"}
    got, problems = setups("Azmerian Wolf", "Sylvan's Effigy", weapon_type="Spear", offhand="shield")
    assert got == set() and any("a second weapon (Sceptre) in the off hand" in p for p in problems)


def test_a_two_hand_mace_holds_it_with_giants_blood_when_the_pair_is_named():
    """(RESEARCH64 R64-7: Chober Chaber, a Two Hand Mace, beside Sylvan's Effigy)"""
    assert setups("Azmerian Wolf", "Sylvan's Effigy", weapon_type="Two Hand Mace", offhand="weapon") == ({("Two Hand Mace", "Sceptre")}, [])


def test_a_unique_worn_elsewhere_has_no_hand():
    ctx = Context(make_payload(BuildRequest(ascendancies=["Stormweaver"], weapon_type="Spear")))
    assert unique_off_hand(ctx, "Siren's Scales", "Nightscale") is None and unique_off_hand(ctx, "Azmerian Wolf", None) is None
