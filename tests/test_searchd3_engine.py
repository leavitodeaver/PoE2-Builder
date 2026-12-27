"""SEARCHD3 on PoB: a required unique sits in the skeleton the chooser gives (THE USER's Liminal Coil in the Wand main hand),
a required unique Jewel goes into a passive-tree socket, and a required item a round takes out goes back (it is LOCKED)."""

from __future__ import annotations

import faulthandler

import pytest

from dataclasses import replace

from builder import clock
from builder.search.rares import with_runes
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.skeletons import enumerate_skeletons

THEIRS = dict(level=95, class_name="Ranger", ascendancies=["Pathfinder"], main_skill="Detonate Living",
              require={"uniques": ["Shankgonne", "Crown of Eyes", "Liminal Coil"]}, weapon_swap="may")


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def search_for(engine, **fields):
    from builder.search.inner import Search

    payload = make_payload(BuildRequest(**{**THEIRS, **fields}))
    ctx = Context(payload)
    skeleton = enumerate_skeletons(ctx, ctx.request.require.skills[:1])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def worn(search) -> dict[str, str]:
    return {o.name: slot for slot, o in search.build.equipped.items() if o is not None}


def test_the_users_three_uniques_are_worn_and_locked(engine):
    search = search_for(engine)
    print(search.skeleton.label, worn(search), search.problems)
    held = worn(search)
    assert held.get("Liminal Coil") == "Weapon 1" and held.get("Shankgonne") == "Boots"
    assert held.get("Crown of Eyes") == "Helmet"
    assert {"Weapon 1", "Boots", "Helmet"} <= search.build.locked_slots
    assert not [p for p in search.problems if "Liminal Coil" in p]
    facts = search.build.call("facts", fields=[])
    names = {i["name"] for i in facts["items"] if i["rarity"] == "UNIQUE"}
    assert {"Liminal Coil", "Shankgonne", "Crown of Eyes"} <= names  # (PoB holds them, not only our record)


def test_a_required_jewel_goes_into_a_socket_and_stays(engine):
    search = search_for(engine, require={"uniques": ["Controlled Metamorphosis"]})
    held = worn(search)
    print(held, search.problems)
    slot = held.get("Controlled Metamorphosis")
    assert slot is not None and slot.startswith("Jewel ") and slot in search.build.locked_slots
    socket = int(slot.split()[1])
    assert socket in search.tree.required
    # a jewel round has no lock of its own (jewels.py): what it takes out, the search puts back
    search.build.equip(slot, None)
    assert search.ensure_required_items(after_search=True)
    assert worn(search).get("Controlled Metamorphosis", "").startswith("Jewel ")
    assert any("went back in" in p and "Controlled Metamorphosis" in p for p in search.problems)


def test_a_short_search_keeps_every_required_unique(engine):
    search = search_for(engine)
    search.run(clock.now() + 20.0)
    held = worn(search)
    print(held, search.problems)
    assert {"Liminal Coil", "Shankgonne", "Crown of Eyes"} <= set(held)


def test_a_required_augment_is_socketed_kept_and_put_back(engine):
    search = search_for(engine, require={"uniques": ["Liminal Coil"], "augments": ["Adept Rune"]})
    search.run(clock.now() + 10.0)
    runes = {s: o.runes for s, o in search.build.equipped.items() if o is not None and "Adept Rune" in o.runes}
    print(runes, search.problems)
    assert runes
    slot = next(iter(runes))
    option = search.build.equipped[slot]
    search.gear.put(slot, replace(option, runes=(), raw=with_runes(option.raw, [])))  # (a round that dropped it)
    assert search.ensure_required_items(after_search=True)
    assert any("Adept Rune" in o.runes for o in search.build.equipped.values() if o is not None)
    assert any("went back in" in p and "Adept Rune" in p for p in search.problems)
    facts = search.build.call("facts", fields=[])
    assert any("Adept Rune" in (i.get("runes") or []) for i in facts["items"])  # (PoB holds it)


def test_a_required_mechanic_puts_a_gem_that_carries_it_in_the_build(engine):
    from builder.search import required_items

    search = search_for(engine, require={"mechanics": ["minion"]})
    print(search.mechanic_notes, search.problems)
    assert not required_items.mechanics_missing(search.ctx, search.build.groups())
    assert "minion" in search.mechanic_notes


def test_a_required_wand_on_weapon_set_2_says_what_it_adds(engine):
    # (SLOTS1) set 2 only with the user's 'may go in weapon swap' tick; then the note is the result's first line
    # (Search.swap_first -> run.py), not an unmet requirement. (MISSING13: on the live tree Arcane Archery holds the wand beside the
    # bow, so no second set is needed; banned here, as Giant's Blood is below)
    from builder.data import GameData

    banned = [n["name"] for n in GameData().tree["nodes"] if n.get("name") == "Arcane Archery"][:1]
    search = search_for(engine, main_skill="Lightning Arrow", require={"uniques": ["Liminal Coil"]},
                        weapon_swap_items=["Liminal Coil"], forbid={"passives": banned})
    assert search.skeleton.swap and search.build.equipped["Weapon 1 Swap"].name == "Liminal Coil"
    search.swap_notes()
    print(search.problems, getattr(search, "swap_first", None))
    assert any("Liminal Coil is worn on weapon set 2" in p for p in search.swap_first)
    assert not any("Liminal Coil is worn on weapon set 2" in p for p in search.problems)


def test_the_pairs_helmet_is_worn_when_giants_blood_is_banned(engine):
    search = search_for(engine, main_skill="Boneshatter", class_name="Warrior", ascendancies=["Titan"],
                        weapon_swap="never", require={"uniques": ["Chober Chaber", "Wulfsbane"]},
                        forbid={"passives": ["Giant's Blood"]})
    held = worn(search)
    print(search.skeleton.label, held, search.problems)
    assert search.skeleton.requires_unique == "The Bringer of Rain"
    assert held.get("The Bringer of Rain") == "Helmet" and "Helmet" in search.build.locked_slots
    assert held.get("Chober Chaber") == "Weapon 1" and held.get("Wulfsbane") == "Weapon 2"


def test_treefingers_holds_the_pair_when_the_helmet_is_taken(engine):
    # (A42-7) Giant's Blood banned and a required helmet: Treefingers (the keystone granted) is worn in the Gloves, locked
    search = search_for(engine, main_skill="Boneshatter", class_name="Warrior", ascendancies=["Titan"],
                        weapon_swap="never", require={"uniques": ["Chober Chaber", "Wulfsbane", "Crown of Eyes"]},
                        forbid={"passives": ["Giant's Blood"]})
    held = worn(search)
    print(search.skeleton.label, held, search.problems)
    assert search.skeleton.requires_unique == "Treefingers"
    assert held.get("Treefingers") == "Gloves" and "Gloves" in search.build.locked_slots
    assert held.get("Chober Chaber") == "Weapon 1" and held.get("Wulfsbane") == "Weapon 2"
