"""(SEARCHT2, POBA3B's jewel-socket item) Jewels.fill's put-back reloads when the jewel it takes out lets the tree take
nodes without a connection: a class start (Split Personality), a leap-like radius or From Nothing's keystone radius, as
well as when radiusJewels says the tree holds nodes through it. Equipping such a jewel again re-allocates nothing in PoB
(probe POE2T17574: 2b75b's tree went 114 -> 0 nodes). Pure: a fake build; the real-PoB check is
test_jewel_swap_fix_engine.py."""
from __future__ import annotations

import pytest

from builder.search.context import ItemOption
from builder.search.jewels import Jewels


def option(name: str, raw: str) -> ItemOption:
    return ItemOption(name=name, base="Ruby", type="Jewel", sub_type=None, raw=raw, unique=True, price=1.0,
                      confidence="high", level=1)


class FakeBuild:
    def __init__(self, radius: list[dict]) -> None:
        self.radius, self.equipped = radius, {}

    def call(self, method, **_):
        assert method == "radiusJewels"
        return {"jewels": self.radius}


def jewels(build: FakeBuild, traits: dict[str, dict]) -> Jewels:
    j = object.__new__(Jewels)
    j.build, j._traits = build, dict(traits)
    return j


@pytest.mark.parametrize("traits, expected", [
    ({"classStart": "Ranger"}, True),  # Split Personality
    ({"unconnected": True, "radius": 2}, True),  # a leap-like jewel
    ({"keystones": [123], "radius": 2}, True),  # From Nothing
    ({"radius": 2}, False),  # a plain radius jewel
    ({}, False),  # a rare
])
def test_a_jewel_that_lets_the_tree_skip_connections_is_put_back_by_a_reload(traits, expected):
    jewel = option("J", "Rarity: UNIQUE\nJ\nRuby")
    build = FakeBuild([])
    build.equipped["Jewel 61834"] = jewel
    assert jewels(build, {jewel.raw: traits}).reload_to_put_back(61834, jewel) is expected


def test_nodes_held_through_the_socket_still_mean_a_reload():
    build = FakeBuild([{"socket": 7960, "unconnected": [1, 2]}])
    assert jewels(build, {}).reload_to_put_back(7960, None) is True


def test_an_empty_socket_needs_no_reload():
    assert jewels(FakeBuild([]), {}).reload_to_put_back(7960, None) is False
