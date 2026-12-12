"""SLOTS1 (THE USER, 11 Dec 2026, of a 1.0 run with Benevolence required and no main skill named: "it put it in as a
weapon swap instead of the primary"): a required hand item goes in WEAPON SET 1, where the main skill uses it. Weapon
set 2 holds one only when the user ticked 'may go in weapon swap' on it (request.weapon_swap_items), or when it is the
unique a required skill comes from. Pure: the skeleton chooser and the request rules on the real data, no PoB."""

from __future__ import annotations

import os

import pytest

from builder.request.schema import BuildRequest
from builder.search import required_items
from builder.search.context import Context, make_payload
from builder.search.skeletons import Skeleton, enumerate_skeletons
from tests.test_ui5 import _rules

# THE USER's request shape (their run 20261211-114543-run1.json): Acolyte of Chayula, no main skill, Benevolence required
THEIRS = dict(level=95, class_name="Monk", ascendancies=["Acolyte of Chayula"], main_skill=None,
              require={"uniques": ["Benevolence"]}, weapon_swap="may")

# (SLOTS2; the manager 11 Dec 21:08, AUDIT84 pass 377) these tests use a One Hand Sword (Benevolence, a 1.0 unique, or a
# Commander Sword base): the 0.5 rules list One Hand Swords as unreleased (game_rules.yaml 'unreleased', line 15) and
# 0.5's PoB data has no sword unique (checked: GameData under POE2_RULES=0.5: 15 One Hand Sword bases, 0 sword uniques,
# no Benevolence), so they run under the 1.0 rules only
needs_swords = pytest.mark.skipif((os.environ.get("POE2_RULES") or "1.0").strip() == "0.5",
                                  reason="the 0.5 rules have no One Hand Swords (unreleased) and no Benevolence")



def ctx_for(**fields) -> Context:
    return Context(make_payload(BuildRequest(**{**THEIRS, **fields})))


@needs_swords
def test_a_spell_with_no_weapon_rule_holds_the_required_sword_in_set_1():
    ctx = ctx_for()
    assert ctx.unique_option("Benevolence").type == "One Hand Sword"
    found, problems = enumerate_skeletons(ctx, ["Enfeeble"])
    print([s.label for s in found], problems)
    assert found and not problems
    assert all(s.weapon == "One Hand Sword" and not s.swap for s in found)  # (before: Sceptre + Focus, swap: the sword)
    assert all(not required_items.unheld(ctx, s) for s in found)


@needs_swords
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


@needs_swords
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


def test_the_pages_tick_reaches_check_request_and_the_search():  # (SLOTS2; AUDIT82 A67-169: UI12 ui-inv cbad36ac1)
    """End to end with UI12's tick: the JSON the page sends (readForm: weapon_swap_items = the ticked names) parsed the
    way the server parses it (app.parse_request: BuildRequest.model_validate), then Check request (compile_request) and
    the search's own rule (required_items.swap_ok / unheld) on that same request."""
    from builder.data import GameData
    from builder.request.constraints import compile_request

    def page(ticks):
        return BuildRequest.model_validate({
            "level": 100, "class_name": None, "main_skill": None, "weapon_swap": "may", "slot_picks": [],
            "require": {"uniques": ["Liminal Coil", "Cursecarver", "Rathpith Globe"]}, "weapon_swap_items": ticks})

    data = GameData()
    for ticks, blocked in (([], True), (["Rathpith Globe"], False)):
        request = page(ticks)
        assert request.weapon_swap_items == ticks
        rules = {(i.field, i.level) for i in compile_request(request, data).issues}
        assert (("rules.hands_set1", "error") in rules) is blocked, rules
        ctx = Context(make_payload(request))
        assert required_items.swap_ok(ctx, "Rathpith Globe", "Focus") is not blocked
        assert not required_items.swap_ok(ctx, "Liminal Coil", "Wand")
        two_wands = Skeleton("Witch", "Infernalist", "Chaos Bolt", "Wand", None, "Wand", swap=True, swap_offhand="Focus")
        left = [n for n, _, _ in required_items.unheld(ctx, two_wands)]
        assert left == (["Rathpith Globe"] if blocked else []), left


@needs_swords
def test_the_free_main_screen_keeps_setups_for_a_ticked_item():  # (SLOTS2; AUDIT82 A67-170)
    """Screen setups have no weapon set 2: an item ticked 'may go in weapon swap' must not cut the screen to setups
    holding it in set 1 (before: a ticked Benevolence still kept only sword setups)."""
    from types import SimpleNamespace

    from builder.search.run import Run

    bow = Skeleton("Ranger", "Deadeye", "Lightning Arrow", "Bow", None, "Quiver")
    sword = Skeleton("Monk", "Acolyte of Chayula", "Enfeeble", "One Hand Sword", None, "Focus")
    for ticks, kept in (([], [sword]), (["Benevolence"], [bow, sword])):
        ctx = ctx_for(weapon_swap_items=ticks)
        run = SimpleNamespace(ctx=ctx, notes=[])
        assert Run.set_one_screen(run, [bow, sword], required_items.required_hand_items(ctx)) == kept, run.notes
