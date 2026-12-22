"""MECHR64 (AUDIT108's A67-546, a build lost): the item a granted skill comes from needs a free slot beside everything else
the request puts on the build. Required Spark, a Wand, Impurity and Wanderlust (Boots), with a pasted build wearing
Duskblight (Boots, grants Impurity): MECHR63's order took Duskblight, which had no slot, and the build had no Impurity; the
list's Palm of the Dreamer, a Sceptre, sits in the off hand."""

from __future__ import annotations

import pytest

from builder.request.schema import BuildRequest
from builder.search import context as context_module
from builder.search.context import Context, make_payload
from builder.search.required_items import sources_fit
from builder.search.skeletons import enumerate_skeletons, required_holders
from tests.test_mechr63_granted_source import pasted

PALM, DUSK = "Palm of the Dreamer", "Duskblight"
BOOTS = "Item Class: Boots\nRarity: RARE\nDoom Track\nRawhide Boots\n--------\nItem Level: 80\n--------\n+30 to maximum Life"


@pytest.fixture(autouse=True, scope="module")
def _one_read_of_the_data():
    """Every request here is on the same level and rules, so they share one copy of the game data (3-5 s a read)."""
    patch, data, gone = pytest.MonkeyPatch(), context_module.preview_data(BuildRequest(level=90)), context_module.gone_gems()
    patch.setattr(context_module, "preview_data", lambda request: data)
    patch.setattr(context_module, "gone_gems", lambda: gone)
    yield
    patch.undo()


def ctx_for(skills, uniques=(), worn=(), **fields) -> Context:
    code = {"seed_code": pasted(*worn, spare="Benevolence")} if worn else {}
    return Context(make_payload(BuildRequest(**{"level": 90, "require": {"skills": list(skills), "uniques": list(uniques)},
                                                **code, **fields})))


def test_a_worn_source_gives_way_to_the_requests_own_item_in_its_slot():
    ctx = ctx_for(["Spark", "Impurity"], ["Wanderlust"], [DUSK], weapon_type="Wand")
    assert ctx.pasted_uniques == {DUSK}
    assert [s for _, s, _ in ctx.skill_sources("Impurity")] == [DUSK, PALM]
    assert ctx.skill_source("Impurity") == ("unique", PALM, None)
    found, _ = enumerate_skeletons(ctx, ["Spark"])
    assert found and all((s.weapon, s.offhand) == ("Wand", "Sceptre") for s in found)


def test_with_the_slot_free_the_worn_source_stays():
    assert ctx_for(["Spark", "Impurity"], (), [DUSK], weapon_type="Wand").skill_source("Impurity")[1] == DUSK
    assert ctx_for(["Spark", "Impurity"], ["Goldrim"], [DUSK], weapon_type="Wand").skill_source("Impurity")[1] == DUSK
    named = ctx_for(["Spark", "Impurity"], [DUSK], [DUSK], weapon_type="Wand")  # (the request's own: its place is its own)
    assert named.skill_source("Impurity")[1] == DUSK


@pytest.mark.parametrize("fields", [
    {"slot_picks": [{"slot": "Boots", "unique": "Wanderlust"}]}, {"slot_picks": [{"slot": "Boots", "base": "Rawhide Boots"}]},
    {"owned_items": [{"text": BOOTS, "slot": "Boots"}]}], ids=["unique pick", "base pick", "own item"])
def test_a_pick_or_your_own_item_takes_its_slot_too(fields):
    ctx = ctx_for(["Spark", "Impurity"], (), [DUSK], weapon_type="Wand", **fields)
    assert ctx.skill_source("Impurity")[1] == PALM


def test_the_hands_count_as_well():
    """No worn build: the list's first is the Sceptre. A Bow holds none beside it, and a persistent skill's item can't go in
    weapon set 2."""
    assert ctx_for(["Lightning Arrow", "Impurity"], weapon_type="Bow").skill_source("Impurity")[1] == DUSK
    assert ctx_for(["Lightning Arrow", "Impurity"], weapon_swap="never").skill_source("Impurity")[1] == DUSK
    assert ctx_for(["Spark", "Impurity"], weapon_type="Wand", offhand="shield").skill_source("Impurity")[1] == DUSK
    assert ctx_for(["Spark", "Impurity"], weapon_type="Wand").skill_source("Impurity")[1] == PALM


def test_two_granted_skills_never_share_one_slot():
    """Impurity from Duskblight and Decompose from Corpsewade are both Boots: one of them comes from a hand item."""
    ctx = ctx_for(["Spark", "Impurity", "Decompose"], (), [DUSK], weapon_type="Wand")
    assert ctx.skill_sources("Decompose")[0][1] == "Corpsewade"
    chosen = dict(required_holders(ctx))
    assert set(chosen) == {"Impurity", "Decompose"} and set(chosen.values()) != {DUSK, "Corpsewade"}
    assert sources_fit(ctx, [(chosen["Impurity"], True), (chosen["Decompose"], False)])
    assert not sources_fit(ctx, [(DUSK, True), ("Corpsewade", False)])


def test_nothing_fits_keeps_the_first_so_the_run_can_name_its_slot():
    ctx = ctx_for(["Lightning Arrow", "Impurity"], ["Wanderlust"], [DUSK], weapon_type="Bow")
    assert ctx.skill_source("Impurity")[1] == DUSK


def test_a_banned_source_stays_out_and_the_switch_gives_the_lists_order(monkeypatch):
    ctx = ctx_for(["Spark", "Impurity"], (), [DUSK], weapon_type="Wand", forbid={"uniques": [DUSK]})
    assert ctx.skill_source("Impurity")[1] == PALM
    monkeypatch.setattr(context_module, "SOURCE_THE_BUILD_HAS", False)
    assert ctx_for(["Lightning Arrow", "Impurity"], weapon_type="Bow").skill_source("Impurity")[1] == PALM
