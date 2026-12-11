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
