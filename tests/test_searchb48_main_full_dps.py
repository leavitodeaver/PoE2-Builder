"""SEARCHB48 row 4 (THE USER's Ice Shot request, POE2T37277): a run delivered 2,126 DPS that settles at 503. Its setup was built around
Malice from Font of Power, a Sceptre, on a Bow: the item can't be worn there, so a side skill became the main group without the
Full DPS flag, and the DPS fell back to a triggered skill used nonstop."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import inner
from builder.search.context import Context, make_payload
from builder.search.skeletons import enumerate_skeletons, main_hands


@pytest.fixture(scope="module", autouse=True)
def data() -> GameData:
    try:
        return GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")


def search_with(*groups):
    groups = [{"index": i, "enabled": True, "fromItem": False, "gems": [{"name": "Ice Shot"}], **g} for i, g in enumerate(groups, 1)]
    set_ = []

    def set_group(index, **what):
        set_.append((index, what))
        groups[index - 1].update(what)

    build = SimpleNamespace(groups=lambda: groups, set_group=set_group, stats={}, main_group=lambda: next((g for g in groups if g["main"]), None),
                            objective=SimpleNamespace(value=lambda stats: 1.0, entry_scales={}))
    s = SimpleNamespace(build=build, play_notes={}, assumptions=SimpleNamespace(rate_presses=lambda: None), press_sync=lambda: None,
                        required_damage_group=lambda g: False)
    return s, groups, set_


def test_the_main_group_is_put_in_full_dps():
    s, groups, set_ = search_with({"main": True, "fullDPS": False})
    inner.Search.include_in_full_dps(s)
    assert groups[0]["fullDPS"] is True
    s, groups, set_ = search_with({"main": True, "fullDPS": True})
    inner.Search.include_in_full_dps(s)
    assert set_ == []  # (already in: not touched)
    s, groups, set_ = search_with({"main": True, "fullDPS": False, "enabled": False})
    inner.Search.include_in_full_dps(s)
    assert set_ == []  # (a main group that is off stays as it is)


def test_an_items_skill_is_only_set_up_where_the_item_can_be_worn():
    ctx = Context(make_payload(BuildRequest(weapon_type="Bow")))
    assert ctx.unique_option("Font of Power").type == "Sceptre"
    mains, problems = main_hands(ctx, "Malice", "Font of Power")
    assert mains == [] and problems == ["Malice can't be used with a Bow"]
    found, _ = enumerate_skeletons(ctx, ["Malice", "Sigil of Power"])
    assert not [s.label for s in found if (s.granted_by or "").startswith("unique:")]
    # a skill with no weapon rule of its own still takes the named weapon, and an item worn elsewhere still gives its skill
    assert main_hands(ctx, "Malice", None)[0] == [("Bow", None)]
    worn = enumerate_skeletons(ctx, ["Siren's Scales"])[0]  # (Nightscale: Gloves)
    assert worn and {s.weapon for s in worn} == {"Bow"}


def test_the_item_itself_named_as_the_weapon_still_works():
    ctx = Context(make_payload(BuildRequest(weapon_type="Sceptre")))
    found = [s for s in enumerate_skeletons(ctx, ["Malice"])[0] if s.granted_by == "unique:Font of Power"]
    assert found and {s.weapon for s in found} == {"Sceptre"}


def test_a_source_no_setup_holds_is_only_a_problem_when_no_other_source_works():
    ctx = Context(make_payload(BuildRequest(ascendancies=["Stormweaver"])))
    found, problems = enumerate_skeletons(ctx, ["Parry"])  # (a Shield gives it; a Dagger and a Two Hand Sword would too)
    assert found and problems == []
    ctx = Context(make_payload(BuildRequest(ascendancies=["Stormweaver"], weapon_type="Bow")))
    found, problems = enumerate_skeletons(ctx, ["Parry"])
    assert not found and any("which no allowed weapon setup holds" in p for p in problems)
