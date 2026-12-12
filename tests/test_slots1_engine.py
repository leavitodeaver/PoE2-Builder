"""SLOTS1 on real PoB: a slot pick is worn in its slot and kept (a unique locked there; a rare pick's mod groups in every
rare built for it, and back after anything takes them out), and a required charm past the belt's charm limit moves to a
counted slot (part 3)."""

from __future__ import annotations

import dataclasses

from builder import clock
from builder.request.slot_picks import has_group
from builder.search.gear import CHARM_SLOTS
from tests.test_searchd3_engine import engine, search_for  # noqa: F401  (the module's PoB engine fixture)

SPARK = dict(class_name="Sorceress", ascendancies=["Stormweaver"], main_skill="Spark", require={"uniques": []})


def test_a_unique_pick_sits_in_its_own_slot_and_a_rare_pick_keeps_its_mods(engine):  # noqa: F811
    search = search_for(engine, **SPARK, slot_picks=[
        {"slot": "Weapon 1", "unique": "Benevolence"},
        {"slot": "Gloves", "mods": [{"group": "IncreasedLife", "line": "+# to maximum Life"}]}])
    build, gear = search.build, search.gear
    print(search.skeleton.label, search.problems)
    assert search.skeleton.weapon == "One Hand Sword"
    assert build.equipped["Weapon 1"].name == "Benevolence" and "Weapon 1" in build.locked_slots
    rare = gear.build_rare("Gloves", clock.now() + 60)
    assert rare is not None and not rare.unique and has_group(search.ctx, rare.raw, "IncreasedLife")
    assert gear.candidates("Gloves") == []  # (a plain base lacks the picked mod)
    gear.put("Gloves", None)  # (something took it out: the end check builds it again)
    back = search.ensure_picks()
    print(back, build.equipped.get("Gloves"))
    assert back and has_group(search.ctx, build.equipped["Gloves"].raw, "IncreasedLife")


def test_a_required_charm_past_the_belts_limit_moves_to_a_counted_slot(engine):  # noqa: F811
    charm = next(u["name"] for u in search_for(engine, **SPARK).ctx.data.uniques if u.get("type") == "Charm")
    search = search_for(engine, **{**SPARK, "require": {"uniques": [charm]}})
    build, gear = search.build, search.gear
    where = next(s for s, o in build.equipped.items() if o is not None and o.name == charm)
    last = CHARM_SLOTS[len(CHARM_SLOTS) - 1]
    option = build.equipped[where]
    gear.put(where, None)
    build.locked_slots.discard(where)
    gear.put(last, option)
    build.locked_slots.add(last)
    gear.charges = dataclasses.replace(gear.charges, charm_limit=1)
    assert search.counted_charms()
    assert build.equipped[CHARM_SLOTS[0]].name == charm and CHARM_SLOTS[0] in build.locked_slots
    assert last not in build.locked_slots


def test_the_bringer_of_rain_leaves_the_body_armour_slot_empty(engine):  # noqa: F811
    """(SLOTS1 phase 2) "Can't use Body Armour": PoB scores a body armour as nothing, and the search no longer wears one."""
    search = search_for(engine, **{**SPARK, "require": {"uniques": ["The Bringer of Rain"]}})
    gear = search.gear
    assert search.build.equipped["Helmet"].name == "The Bringer of Rain"
    assert gear.restriction("Body Armour") == "empty"
    assert gear.options("Body Armour") == [] and gear.candidates("Body Armour") == []  # (nothing offered for it)
    assert search.build.equipped.get("Body Armour") is None


def test_a_ring_3_pick_makes_the_build_ritualist_with_unfurled_finger(engine):  # noqa: F811
    search = search_for(engine, **{**SPARK, "class_name": None, "ascendancies": ["Ritualist"],
                                   "slot_picks": [{"slot": "Ring 3", "base": "Gold Ring"}]})
    print(search.skeleton.label, search.problems)
    assert search.skeleton.ascendancy == "Ritualist" and "Ring 3" in search.gear.slots
    search.require_ring_passive()
    assert "Unfurled Finger" in search.tree.required_names


def test_an_unowned_pasted_pick_is_priced_and_an_owned_one_is_free(engine):  # noqa: F811
    ring = "\n".join(("Rarity: RARE", "Woe Loop", "Amethyst Ring", "Item Level: 80", "+30% to Cold Resistance"))
    free = search_for(engine, **SPARK, slot_picks=[{"slot": "Ring 1", "text": ring}])
    assert free.build.equipped["Ring 1"].price == 0.0 and "Ring 1" in free.build.locked_slots
    bought = search_for(engine, **SPARK, slot_picks=[{"slot": "Ring 1", "text": ring, "owned": False}])
    option = bought.build.equipped["Ring 1"]
    print(option.price, option.confidence)
    assert option.price > 0 and "rare price model (1 affixes read)" in option.confidence


def test_empty_charm_trials_run_only_with_an_empty_slot_line_and_keep_a_charm_that_pays(engine, monkeypatch):  # noqa: F811
    """(SLOTS1) Sacred Flow / Magnum Opus: a seeded charm is tried off for real; kept off only if the score rises. Here
    the line is faked (no Sacred Flow allocated), so taking the charm off gains nothing and it goes back on."""
    search = search_for(engine, **SPARK)
    gear, build = search.gear, search.build
    charm = gear.options("Charm 1")[0]
    gear.put("Charm 1", charm)
    gear.settle()
    assert gear.empty_charm_trials() == []  # (no empty-slot line on the build: not tried)
    texts = build._build_texts()
    monkeypatch.setattr(build, "_build_texts", lambda: [*texts, "+40 to Spirit for each of your empty Charm slots"])
    before = build.score
    notes = gear.empty_charm_trials()
    print(notes, before, build.score)
    if notes:  # (the score rose without it: then it stays off, as the rule says)
        assert build.equipped.get("Charm 1") is None and build.score > before
    else:
        assert build.equipped["Charm 1"].name == charm.name and abs(build.score - before) < 1e-6
