"""SEARCHD4 (the manager, 28 Nov): the Giant's Blood route reads the WORN copy, not the unique's name. Treefingers'
Runemastered copy carries Hollow Palm Technique instead of Giant's Blood (poe2db; game mod HandWrapsUniqueGiantsBlood1,
stat keystone_hollow_palm_technique), though our data layer's copies (Base Variant lines PoB's own file lacks) give every copy the keystone; so a Runemastered Treefingers never
holds the Two-Hander + Shield pair, whether a pasted code holds it or a round ever tries the unique's copies (today none
does: the route unique's slot is locked, Gear.slot_for and the gear rounds skip locked slots, and Context.unique_option
builds the plain unique)."""

from __future__ import annotations

import dataclasses
import faulthandler

import pytest

from builder.request.schema import BuildRequest
from builder.search import required_items
from builder.search.context import Context, make_payload

WARRIOR = dict(main_skill="Boneshatter", class_name="Warrior", ascendancies=["Titan"], weapon_swap="never",
               require={"uniques": ["Chober Chaber", "Wulfsbane", "Crown of Eyes"]}, forbid={"passives": ["Giant's Blood"]})


def ctx_for(**fields) -> Context:
    return Context(make_payload(BuildRequest(**{**WARRIOR, **fields})))


def copies(ctx, name):
    unique = next(u for u in ctx.data.uniques if u["name"] == name)
    # (every copy PoB's data offers, priced or not: the check must not depend on a price existing)
    ctx.__dict__["copy_prices"] = {k: [1.0, 1, "test", "test"] for k in _keys(ctx, unique)}
    return {o.version.split(",")[0]: o for o in ctx.copy_options(unique, set())}


def _keys(ctx, unique):
    from builder.search import base_variants
    from builder.search.context import copy_key

    return [copy_key(unique["name"], c["base"], c.get("row"))
            for c in base_variants.offered_copies(unique, set(ctx.bases_by_name))]


def test_the_route_unique_is_the_plain_copy_and_a_runemastered_treefingers_is_not_the_route():
    ctx = ctx_for()
    plain = ctx.unique_option("Treefingers")
    assert plain is not None and not plain.version  # (the route is built from the plain unique)
    assert required_items.wears_route(ctx, "Treefingers", plain)
    found = copies(ctx, "Treefingers")
    print(sorted(found))
    assert "Runemastered" in found
    assert not required_items.wears_route(ctx, "Treefingers", found["Runemastered"])
    if "Runeforged" in found:  # (a Runeforged copy keeps the unique's lines)
        assert required_items.wears_route(ctx, "Treefingers", found["Runeforged"])
    # a pasted code's item carries only its base name: the base's prefix tells the copy
    pasted = dataclasses.replace(plain, base="Runemastered Riveted Mitts", version=None)
    assert not required_items.wears_route(ctx, "Treefingers", pasted)
    # The Bringer of Rain's copies keep the line (no game source says otherwise)
    assert all(required_items.wears_route(ctx, "The Bringer of Rain", o) for o in copies(ctx, "The Bringer of Rain").values())
    assert required_items.copy_lacks("Treefingers", found["Runemastered"], "Giant's Blood")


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


def test_a_runemastered_treefingers_in_the_locked_gloves_goes_back_to_the_plain_one(engine):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(**WARRIOR))
    ctx = Context(payload)
    skeleton = enumerate_skeletons(ctx, ["Boneshatter"])[0][0]
    assert skeleton.requires_unique == "Treefingers"  # (Crown of Eyes holds the Helmet: no Bringer of Rain)
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    assert search.build.equipped["Gloves"].name == "Treefingers" and "Gloves" in search.build.locked_slots
    # any round (today none) that put the Runemastered copy in: the route unique is put back as the plain one
    search.gear.put("Gloves", copies(search.ctx, "Treefingers")["Runemastered"])
    assert search.ensure_required_items(after_search=True)
    worn = search.build.equipped["Gloves"]
    print(worn.name, worn.version, search.problems)
    assert worn.name == "Treefingers" and not worn.version
    assert any("went back in" in p and "Treefingers" in p for p in search.problems)
