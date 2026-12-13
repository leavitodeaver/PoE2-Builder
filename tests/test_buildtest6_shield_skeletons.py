"""BUILDTEST6 (bt3, POE2T20602): a skill that needs a Shield gets only skeletons with a Shield in the off hand, whether or
not the request names a weapon. Before, an open Shield Charge request got 9 skeletons, 7 of them unable to use it (a Focus,
a Sceptre or a mace in the off hand; a Warstaff or a Two Hand Mace alone), and bt3 was delivered on a Warstaff with its
main skill at 0 DPS and every check passed."""
from __future__ import annotations

import pytest

from builder.data.prices import PriceFeed
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.skeletons import enumerate_skeletons


def context(**request) -> Context:
    return Context(make_payload(BuildRequest(name="t", level=90, **request), PriceFeed().table(None, refresh=False)))


@pytest.mark.parametrize("skill, ascendancy", [("Shield Charge", "Warbringer"), ("Shield Wall", "Smith of Kitava")])
def test_an_open_shield_skill_request_gets_only_shield_skeletons(skill, ascendancy):
    skeletons, problems = enumerate_skeletons(context(main_skill=skill, ascendancies=[ascendancy]), [skill])
    assert skeletons and not problems
    assert all(s.offhand == "Shield" for s in skeletons)
    assert {s.weapon for s in skeletons} >= {"One Hand Mace", "Spear"}  # (the one-handed melee fallbacks stay)


def test_a_shield_skill_with_a_banned_shield_has_no_skeleton_and_says_why():
    ctx = context(main_skill="Shield Charge", ascendancies=["Warbringer"], forbid={"item_classes": ["Shield"]})
    skeletons, problems = enumerate_skeletons(ctx, ["Shield Charge"])
    assert not skeletons
    assert problems


def test_a_skill_without_the_shield_rule_keeps_its_off_hands():
    skeletons, _ = enumerate_skeletons(context(main_skill="Boneshatter", ascendancies=["Warbringer"]), ["Boneshatter"])
    assert any(s.offhand != "Shield" for s in skeletons)
