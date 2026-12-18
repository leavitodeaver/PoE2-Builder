"""FIXUP9 (the manager 17 Dec 07:46, from FIXUP8): Arcane Archery's open Bow + Wand row gave every Bow skill a twin setup
up front (Lightning Arrow 27 -> 54 setups, POE2_TREE=1.0). The row is now `lazy`: enumerate_skeletons builds it only when
the request names the pair (a Bow with a weapon off hand, a required Wand, Arcane Archery required); otherwise run.py adds
the twins of the Bow setups that survive the first probe round (skeletons.lazy_twins), where the keystone is in reach of
the level's points. Measured (scratch/fixup9/measure.py, 1.0 tree): 54 -> 27 up front for Lightning Arrow, Rain of
Arrows and Ice Shot at levels 95 / 20 / 10; the twins of all 27 are 27 (the keystone is 11-26 nodes from every start)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.data.prices import PriceFeed
from builder.request.schema import BuildRequest
from builder.search import skeletons
from builder.search.context import Context, make_payload
from builder.search.skeletons import Skeleton, enumerate_skeletons, lazy_twins

WAND = ("Bow", "Wand", "Arcane Archery")


def context(**request) -> Context:
    request.setdefault("level", 90)
    return Context(make_payload(BuildRequest(name="t", **request), PriceFeed().table(None, refresh=False)))


@pytest.fixture
def tree_1_0(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    real = skeletons.passive_names
    monkeypatch.setattr(skeletons, "passive_names", lambda ctx: real(ctx) | {"Arcane Archery"})
    # (on PoB's 0_5 tree the keystone has no node: in reach by default, passive_in_reach's "not on the tree")


def pairs(found) -> set:
    return {(s.weapon, s.offhand, s.requires_passive) for s in found if s.weapon == "Bow"}


def test_an_open_bow_search_has_no_wand_twin_up_front(tree_1_0):
    ctx = context(main_skill="Lightning Arrow")
    found = enumerate_skeletons(ctx, ["Lightning Arrow"])[0]
    assert WAND not in pairs(found) and ("Bow", "Quiver", None) in pairs(found)
    # ... and lazy_twins builds one per plain Bow setup, same ascendancy, not twice
    twins = lazy_twins(ctx, found)
    assert twins and all((t.weapon, t.offhand, t.requires_passive) == WAND for t in twins)
    assert {t.ascendancy for t in twins} == {s.ascendancy for s in found if s.weapon == "Bow"}
    assert lazy_twins(ctx, found, {t.label for t in twins}) == []
    assert lazy_twins(ctx, found[:1]) and len(lazy_twins(ctx, found[:1])) == 1


@pytest.mark.parametrize("request_fields", [
    {"offhand": "weapon", "weapon_type": "Bow"},
    {"require": {"passives": ["Arcane Archery"]}},
])
def test_a_request_naming_the_pair_gets_it_up_front(tree_1_0, request_fields):
    ctx = context(main_skill="Lightning Arrow", **request_fields)
    assert WAND in pairs(enumerate_skeletons(ctx, ["Lightning Arrow"])[0])


def test_the_reach_gate_counts_level_quest_and_extra_points(monkeypatch):
    ctx = SimpleNamespace(level=1, request=SimpleNamespace(extra_passive_points=0),
                          data=SimpleNamespace(tree={"nodes": [{"id": 7, "name": "Far"}, {"id": 8, "name": "Near"}]}),
                          main_tree_distances=lambda c: {7: 30, 8: 11})
    assert skeletons.QUEST_POINTS_MAX == 24
    assert skeletons.passive_in_reach(ctx, "Warrior", "Near")  # 0 + 24 >= 11
    assert not skeletons.passive_in_reach(ctx, "Warrior", "Far")  # 0 + 24 < 30
    ctx.level = 7
    assert skeletons.passive_in_reach(ctx, "Warrior", "Far")  # 6 + 24
    ctx.level, ctx.request.extra_passive_points = 1, 6
    assert skeletons.passive_in_reach(ctx, "Warrior", "Far")
    assert skeletons.passive_in_reach(ctx, "Warrior", "Not on this tree")


def test_out_of_reach_no_twin(tree_1_0, monkeypatch):
    ctx = context(main_skill="Lightning Arrow")
    found = enumerate_skeletons(ctx, ["Lightning Arrow"])[0]
    monkeypatch.setattr(skeletons, "passive_in_reach", lambda ctx, class_name, passive: False)
    assert lazy_twins(ctx, found) == []


def test_run_adds_twins_after_the_first_probe_round_only(monkeypatch):
    from builder.search import run

    parent = Skeleton("Ranger", "Deadeye", "Lightning Arrow", "Bow", None, "Quiver")
    twin = Skeleton("Ranger", "Deadeye", "Lightning Arrow", "Bow", None, "Wand", requires_passive="Arcane Archery")
    seen = []
    monkeypatch.setattr(run, "lazy_twins", lambda ctx, alive, have: seen.append((alive, have)) or [twin])
    stub = SimpleNamespace(ctx=None, notes=[])
    assert run.Run.lazy_twins(stub, [parent], [parent], 0) == [twin]
    assert seen == [([parent], {parent.label})] and "Arcane Archery" in stub.notes[0]
    assert run.Run.lazy_twins(stub, [parent], [parent], 1) == []
