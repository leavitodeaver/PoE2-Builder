"""SEARCHD3: required items come before the skeleton's weapons (THE USER, 27 Nov 2026: "the very first rule is 'use what I
tell you I want in the build'"). Their run (data/results/20261127-134254-run2.json) delivered Shankgonne and Crown of Eyes
without the required Liminal Coil (a Wand): "fits no slot of this skeleton" beside a Sceptre + Focus. No PoB here: the
skeleton chooser, the seed's re-plan, the game-rule reasons and the item-class check read the game data only."""

from __future__ import annotations

import pytest

from builder.data import GameData
from builder.request.constraints import compile_request
from builder.request.schema import BuildRequest
from builder.search import required_items
from builder.search.context import Context, make_payload
from builder.search.skeletons import enumerate_skeletons, seed_skeleton

THEIRS = dict(level=95, class_name="Ranger", ascendancies=["Pathfinder"], main_skill="Detonate Living",
              require={"uniques": ["Shankgonne", "Crown of Eyes", "Liminal Coil"]}, weapon_swap="may")


def ctx_for(**fields) -> Context:
    return Context(make_payload(BuildRequest(**{**THEIRS, **fields})))


def skeletons(**fields):
    ctx = ctx_for(**fields)
    return ctx, *enumerate_skeletons(ctx, ctx.request.require.skills[:1])


def test_the_users_three_uniques_get_a_wand_main_hand():
    ctx, found, problems = skeletons()
    labels = [s.label for s in found]
    print(labels, problems)
    assert found and all(s.weapon == "Wand" and not s.swap for s in found)  # (Sceptre + Focus, Staff: gone)
    assert not problems
    assert all(not required_items.unheld(ctx, s) for s in found)


@pytest.mark.usefixtures("old_tree")
def test_a_main_skill_that_needs_another_weapon_puts_the_wand_in_weapon_set_2_only_when_ticked():
    # (SLOTS1; THE USER 11 Dec: a required item is part of THE BUILD) set 2 only with the 'may go in weapon swap' tick
    ctx, found, problems = skeletons(main_skill="Lightning Arrow", weapon_swap_items=["Liminal Coil"])
    print([s.label for s in found], problems)
    assert found and all(s.weapon == "Bow" and s.swap and s.swap_weapon == "Wand" for s in found)
    assert not problems
    ctx, found, problems = skeletons(main_skill="Lightning Arrow")
    text = " ".join(problems)
    print([s.label for s in found], text)
    assert found and all(s.weapon == "Bow" and not s.swap for s in found)  # (the closest: the main skill's own setup)
    assert "Liminal Coil (Wand)" in text and "a Wand goes only in the main hand" in text
    assert "tick 'may go in weapon swap' on Liminal Coil" in text and "closest build is delivered" in text


@pytest.mark.usefixtures("old_tree")
def test_no_swap_allowed_says_which_game_rule_stops_it():
    ctx, found, problems = skeletons(main_skill="Lightning Arrow", weapon_swap="never")
    print(problems)
    assert [s.weapon for s in found] == ["Bow"]  # (the closest build is still delivered)
    text = " ".join(problems)
    assert "Liminal Coil (Wand)" in text and "a Wand goes only in the main hand" in text
    assert "forbids weapon swap" in text and "closest build is delivered" in text
    assert "fits no slot" not in text


def test_on_the_live_tree_a_bow_and_the_required_wand_go_together_by_arcane_archery():
    """(MISSING13, U255) The live tree has a rule the old one hasn't: Arcane Archery lets a Bow and a Wand be worn together, so a bow
    skill holds the required Liminal Coil in its own weapon set and nothing is left to report."""
    if not GameData().tree["treeVersion"].startswith("1_"):
        pytest.skip("the live tree")
    for swap in (dict(weapon_swap_items=["Liminal Coil"]), dict(weapon_swap="never")):
        ctx, found, problems = skeletons(main_skill="Lightning Arrow", **swap)
        assert found and not problems and all(s.weapon == "Bow" and "Wand (with Arcane Archery)" in s.label for s in found)
        assert all(not required_items.unheld(ctx, s) for s in found)


def test_a_two_hander_and_a_shield_take_giants_blood_or_report_the_rule():
    warrior = dict(main_skill="Boneshatter", class_name="Warrior", ascendancies=["Titan"], weapon_swap="never",
                   require={"uniques": ["Chober Chaber", "Wulfsbane"]})
    ctx, found, problems = skeletons(**warrior)
    print([s.label for s in found], problems)
    assert [(s.weapon, s.offhand, s.requires_passive) for s in found] == [("Two Hand Mace", "Shield", "Giant's Blood")]
    # (A42-7) Giant's Blood banned: The Bringer of Rain (Helmet: the passive's own line) and Treefingers (Gloves: "Giant's
    # Blood", the keystone granted) each keep the pair legal; both are offered, one skeleton each
    ctx, found, problems = skeletons(**warrior, forbid={"passives": ["Giant's Blood"]})
    print([s.label for s in found], problems)
    assert sorted((s.weapon, s.offhand, s.requires_unique) for s in found) == [
        ("Two Hand Mace", "Shield", "The Bringer of Rain"), ("Two Hand Mace", "Shield", "Treefingers")]
    assert not problems
    assert required_items.line_uniques(ctx, "Giant's Blood") == ["The Bringer of Rain", "Treefingers"]  # (not Decree of Acuity)
    # a required helmet holds the Helmet slot: Treefingers alone is offered
    ctx, found, problems = skeletons(**{**warrior, "require": {"uniques": ["Chober Chaber", "Wulfsbane", "Crown of Eyes"]}},
                                     forbid={"passives": ["Giant's Blood"]})
    assert [s.requires_unique for s in found] == ["Treefingers"] and not problems
    # a required helmet AND required gloves: neither can be worn, and the reason names each clash
    ctx, found, problems = skeletons(**{**warrior, "require": {"uniques": ["Chober Chaber", "Wulfsbane", "Crown of Eyes",
                                                                           "Grip of Winter"]}},
                                     forbid={"passives": ["Giant's Blood"]})
    text = " ".join(problems)
    print(text)
    assert "The Bringer of Rain, which carries the same line, can't be worn: the required Crown of Eyes takes its Helmet" in text
    assert "Treefingers, which carries the same line, can't be worn: the required Grip of Winter takes its Gloves" in text
    ctx, found, problems = skeletons(**warrior, forbid={"passives": ["Giant's Blood"],
                                                        "uniques": ["The Bringer of Rain", "Treefingers"]})
    text = " ".join(problems)
    print(text)
    assert "a Two Hand Mace is two-handed" in text and "Giant's Blood, which would allow it, is banned" in text
    assert "weapon set 2 would hold the rest, but the request forbids weapon swap" in text
    assert found  # (the closest: one of the two held)


def test_a_required_item_class_decides_the_off_hand_and_is_checked():
    ctx, found, problems = skeletons(class_name="Sorceress", ascendancies=["Stormweaver"], main_skill="Spark",
                                     require={"item_classes": ["Shield"]})
    assert found and all(s.offhand == "Shield" for s in found)
    compiled = compile_request(BuildRequest(**{**THEIRS, "require": {"item_classes": ["Shield"]}}), ctx.data)
    facts = {"className": "Ranger", "ascendClassName": "Pathfinder", "skillGroups": [], "passives": [], "stats": {},
             "items": [{"slot": "Weapon 1", "type": "Wand", "name": "x", "rarity": "RARE", "runes": []}]}
    rows = []
    for check in compiled.checks:  # (the other checks read more of a real build's facts than this one needs)
        try:
            rows.append(check(facts))
        except (KeyError, TypeError):
            continue
    row = next(c for c in rows if c.label == "Required item classes")
    assert not row.ok
    facts["items"].append({"slot": "Weapon 2", "type": "Shield", "name": "y", "rarity": "RARE", "runes": []})
    rows = []
    for check in compiled.checks:
        try:
            rows.append(check(facts))
        except (KeyError, TypeError):
            continue
    assert next(c for c in rows if c.label == "Required item classes").ok


def test_a_third_required_ring_needs_the_ring_slot_passive():
    rings = {"uniques": ["Andvarius", "Blackflame", "Blackheart"]}
    ctx, found, problems = skeletons(require=rings)
    text = " ".join(problems)
    print(text)
    assert "3 required rings need 3 ring slots" in text and "Unfurled Finger (Ritualist)" in text
    ctx, found, problems = skeletons(require=rings, class_name="Huntress", ascendancies=["Ritualist"],
                                     main_skill="Spark")
    assert found and not problems


def seed_facts(weapon: str, base: str, offhand: str = "Focus", offbase: str = "Runeforged Elegant Focus") -> dict:
    return {"ascendClassName": "Pathfinder", "className": "Ranger", "passives": [],
            "skillGroups": [{"enabled": True, "main": True, "fromItem": False, "set1": True,
                             "gems": [{"name": "Detonate Living", "support": False}]}],
            "items": [{"slot": "Weapon 1", "type": weapon, "base": base, "rarity": "RARE", "name": "Rare"},
                      {"slot": "Weapon 2", "type": offhand, "base": offbase, "rarity": "RARE", "name": "Rare"}]}


def test_a_seed_whose_weapons_cant_hold_the_required_wand_is_replanned():
    ctx = ctx_for()
    skeleton, notes = seed_skeleton(ctx, seed_facts("Sceptre", "Stoic Sceptre"))
    print(skeleton.label, notes)
    assert (skeleton.weapon, skeleton.offhand, skeleton.seeded) == ("Wand", "Focus", True)  # (the code's Focus kept)
    assert any("can't hold the required Liminal Coil" in n and "Wand + Focus instead" in n for n in notes)
    held, notes = seed_skeleton(ctx_for(require={"uniques": ["Shankgonne"]}), seed_facts("Sceptre", "Stoic Sceptre"))
    assert (held.weapon, held.offhand) == ("Sceptre", "Focus") and not notes  # (nothing to hold: the code's own)


def test_the_no_slot_reason_names_the_rule_not_fits_no_slot():
    class Gear:  # (Gear.slot_for found no slot: what required_items.no_slot reads)
        from builder.search.gear import SlotSpec

        def __init__(self, ctx):
            self.ctx = ctx
            self.slots = {"Weapon 1": self.SlotSpec("Sceptre"), "Weapon 2": self.SlotSpec("Focus"),
                          "Ring 1": self.SlotSpec("Ring"), "Ring 2": self.SlotSpec("Ring")}
            self.build = type("B", (), {"equipped": {}, "locked_slots": set()})()

    ctx = ctx_for()
    gear = Gear(ctx)
    text = required_items.no_slot(gear, "Liminal Coil", ctx.unique_option("Liminal Coil"))
    print(text)
    assert "Liminal Coil (Wand) can't go in this skeleton's hands" in text and "a Wand goes only in the main hand" in text
    jewel = required_items.no_slot(gear, "From Nothing", ctx.unique_option("From Nothing"))
    assert "is a Jewel" in jewel and "passive-tree socket" in jewel


def test_a_seed_on_an_ascendancy_without_a_third_ring_slot_keeps_its_weapons_and_says_why():
    ctx = ctx_for(require={"uniques": ["Andvarius", "Blackflame", "Blackheart"]})
    skeleton, notes = seed_skeleton(ctx, seed_facts("Sceptre", "Stoic Sceptre"))
    print(skeleton.label, notes)
    assert (skeleton.weapon, skeleton.offhand) == ("Sceptre", "Focus")
    assert any("3 required rings need 3 ring slots" in n for n in notes)


def run_checks(compiled, facts, label):
    rows = []
    for check in compiled.checks:  # (the other checks read more of a real build's facts than these need)
        try:
            rows.append(check(facts))
        except (KeyError, TypeError):
            continue
    return next(c for c in rows if c.label == label)


def test_a_required_mechanic_is_checked_on_the_build_and_has_carriers():
    """(MAINRULE5, FIX FOR TRAIN188 (a)) THE USER's 19 Dec ruling retires the named main (MAINRULE2 folds main_skill
    into require.skills), so a request requiring minions is always SEARCHD12's minion-damage build (THE USER 9 Dec
    ~12:00): the main group's skill carries the mechanic and its minions deal at least the player's damage
    (constraints.minion_damage_main; screen_rank.minion_main_wanted the same). Before the fold this test's named main
    (Detonate Living) made it a plain 'a minion gem is used' check; its facts had no main group, so the check raised
    and was skipped (StopIteration). The facts now carry the fields real facts carry (main, stats)."""
    ctx = ctx_for(require={"mechanics": ["minion"]})
    assert ctx.request.main_skill is None
    compiled = compile_request(ctx.request, ctx.data)
    facts = {"className": "Ranger", "ascendClassName": "Pathfinder", "passives": [], "stats": {}, "items": [],
             "skillGroups": [{"enabled": True, "main": True,
                              "gems": [{"name": "Spark", "enabled": True, "support": False}]}]}
    assert not run_checks(compiled, facts, "Required mechanics").ok
    actives, supports = required_items.mechanic_gems(ctx, "minion")
    assert actives and supports
    minions = {"enabled": True, "main": False, "gems": [{"name": actives[0], "enabled": True, "support": False}]}
    facts["skillGroups"].append(minions)
    facts["stats"] = {"CombinedDPS": 100.0, "Minion.CombinedDPS": 0.0}
    assert not run_checks(compiled, facts, "Required mechanics").ok  # (a minion gem beside a Spark main: not enough)
    facts["skillGroups"][0]["main"], minions["main"] = False, True
    facts["stats"] = {"CombinedDPS": 10.0, "Minion.CombinedDPS": 500.0}
    assert run_checks(compiled, facts, "Required mechanics").ok  # (the main's minions deal the damage)
    assert required_items.mechanics_missing(ctx, [{"enabled": True, "gems": [{"name": "Spark"}]}]) == ["minion"]
