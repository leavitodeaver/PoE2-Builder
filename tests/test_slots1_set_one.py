"""SLOTS1 (THE USER, 11 Dec 2026, of a 1.0 run with Benevolence required and no main skill named: "it put it in as a
weapon swap instead of the primary"): a required hand item goes in WEAPON SET 1, where the main skill uses it. Weapon
set 2 holds one only when the user ticked 'may go in weapon swap' on it (request.weapon_swap_items), or when it is the
unique a required skill comes from. Pure: the skeleton chooser and the request rules on the real data, no PoB."""

from __future__ import annotations

import pytest

from builder.request.schema import BuildRequest
from builder.search import required_items
from builder.search.context import Context, make_payload
from builder.search.skeletons import Skeleton, enumerate_skeletons
from tests.test_ui5 import _rules

# THE USER's request shape (their run 20261211-114543-run1.json): Acolyte of Chayula, no main skill, Benevolence required
THEIRS = dict(level=95, class_name="Monk", ascendancies=["Acolyte of Chayula"], main_skill=None,
              require={"uniques": ["Benevolence"]}, weapon_swap="may")


def ctx_for(**fields) -> Context:
    return Context(make_payload(BuildRequest(**{**THEIRS, **fields})))


def test_a_spell_with_no_weapon_rule_holds_the_required_sword_in_set_1():
    ctx = ctx_for()
    assert ctx.unique_option("Benevolence").type == "One Hand Sword"
    found, problems = enumerate_skeletons(ctx, ["Enfeeble"])
    print([s.label for s in found], problems)
    assert found and not problems
    assert all(s.weapon == "One Hand Sword" and not s.swap for s in found)  # (before: Sceptre + Focus, swap: the sword)
    assert all(not required_items.unheld(ctx, s) for s in found)


def test_a_main_skill_that_cant_hold_it_keeps_it_out_of_swap_and_says_how_to_allow_it():
    ctx = ctx_for()
    found, problems = enumerate_skeletons(ctx, ["Ice-Tipped Arrows"])
    text = " ".join(problems)
    print([s.label for s in found], text)
    assert found and not any(s.swap for s in found)
    assert "Benevolence (One Hand Sword)" in text and "tick 'may go in weapon swap' on Benevolence" in text
    assert "does nothing for the main skill" in text
    # ticked: weapon set 2 holds it (the result's first line then says so: Search.swap_notes -> swap_first)
    ctx = ctx_for(main_skill="Ice-Tipped Arrows", weapon_swap_items=["Benevolence"])
    found, problems = enumerate_skeletons(ctx, ["Ice-Tipped Arrows"])
    print([s.label for s in found], problems)
    assert found and all(s.swap and s.swap_weapon == "One Hand Sword" for s in found) and not problems


def test_set_2_hands_hold_only_a_ticked_item():
    ctx = ctx_for()
    parked = Skeleton("Monk", "Acolyte of Chayula", "Enfeeble", "Sceptre", None, "Focus", swap=True,
                      swap_weapon="One Hand Sword", swap_offhand="Focus")
    assert required_items.unheld(ctx, parked) == [("Benevolence", "One Hand Sword", None)]
    assert not required_items.unheld(ctx_for(weapon_swap_items=["Benevolence"]), parked)
    by_class = ctx_for(require={"uniques": ["Benevolence"], "item_classes": ["One Hand Sword"]},
                       weapon_swap_items=["One Hand Sword"])  # (the required class ticked: its unique counts once)
    assert not required_items.unheld(by_class, parked)
    found, why = required_items.fit(ctx, Skeleton("Monk", "Acolyte of Chayula", "Enfeeble", "Sceptre", None, "Focus"))
    assert found is None and "a required item goes in weapon set 1" in why


def test_the_tick_must_name_a_required_item_and_needs_swap_allowed():
    with pytest.raises(ValueError, match="isn't a required unique or item class"):
        BuildRequest(**{**THEIRS, "weapon_swap_items": ["Liminal Coil"]})
    with pytest.raises(ValueError, match="forbids weapon swap"):
        BuildRequest(**{**THEIRS, "weapon_swap": "never", "weapon_swap_items": ["Benevolence"]})
    BuildRequest(**{**THEIRS, "require": {"item_classes": ["Shield"]}, "weapon_swap_items": ["Shield"]})


def test_check_request_blocks_when_set_1_cant_hold_the_unticked_items():  # (THE USER 11 Dec 15:16: BLOCK)
    three = {"uniques": ["Liminal Coil", "Cursecarver", "Rathpith Globe"]}  # (two Wands and a Focus: 3 hands)
    found, _ = _rules(require=three, level=100)
    assert ("hands_set1", "error") in found
    found, _ = _rules(require=three, level=100, weapon_swap_items=["Rathpith Globe"])
    assert not any(rule == "hands_set1" for rule, _ in found)
    found, _ = _rules(require={"uniques": ["Liminal Coil", "Rathpith Globe"]}, level=100)
    assert not any(rule == "hands_set1" for rule, _ in found)
