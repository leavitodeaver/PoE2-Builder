"""(MECHR60, FRESH_AUDIT B3; real PoB on tree 1_0) A Pathfinder who takes Path of the Sorceress / Path of the Warrior has 4
more passive points: PoB's ExtraPoints, bridge.pointBudget and PassivePointsOver all count them. Before, a code with the
node and its points spent read 4 over."""
from __future__ import annotations

import faulthandler
import os

import pytest

from builder.data import GameData

OVER = "PassivePointsOver"
PATHS = [12795, 57253]  # Path of the Sorceress, Path of the Warrior


@pytest.fixture(scope="module")
def engine10():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob import tree10
    from builder.pob.engine import PobEngine

    if tree10.ensure() is None:
        pytest.skip("no 1.0 tree")
    old = os.environ.get("POE2_TREE")
    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    eng = None
    try:
        os.environ["POE2_TREE"] = "1.0"
        eng = PobEngine()
        yield eng
    finally:
        if eng is not None:
            eng.close()
        if old is None:
            os.environ.pop("POE2_TREE", None)
        else:
            os.environ["POE2_TREE"] = old
        if enabled:
            faulthandler.enable()


@pytest.mark.parametrize("path", PATHS)
def test_a_path_node_grants_four_passive_points(engine10, path):
    assert engine10.call("newBuild")["treeVersion"] == "1_0"
    engine10.call("setLevel", level=20)
    engine10.call("setClass", className="Ranger", ascendancy="Pathfinder")
    engine10.call("setExtraPoints", points=0)
    engine10.call("allocate", add=[path], fields=[])
    budget = engine10.call("pointBudget")["passives"]
    # (the way there takes one small "Passive Points" node, +1, which PoB counted before too: 5 with the Path, 1 without)
    with_path = engine10.call("stats", fields=["ExtraPoints"])["ExtraPoints"]
    without = engine10.call("allocate", remove=[path], fields=["ExtraPoints"])["stats"]["ExtraPoints"]
    assert (with_path, without) == (5, 1)
    assert budget == engine10.call("pointBudget")["passives"] + 4


def spend_one(engine) -> int:
    """Allocate one frontier node that costs one main-tree point (as test_search38.add_main_node); what is over after it."""
    used = engine.call("pointBudget")["used"]
    for node in engine.call("frontier", maxDistance=1)["nodes"]:
        stats = engine.call("allocate", add=[node["id"]], fields=[OVER])["stats"]
        if engine.call("pointBudget")["used"] == used + 1:
            return stats.get(OVER) or 0
        engine.call("allocate", remove=[node["id"]], fields=[OVER])
    raise AssertionError("no frontier node costs one point")


def test_the_four_points_can_be_spent(engine10):
    engine10.call("newBuild")
    engine10.call("setLevel", level=5)
    engine10.call("setClass", className="Ranger", ascendancy="Pathfinder")
    engine10.call("setExtraPoints", points=0)
    # (level 5: the ascendancy points themselves read over; only the main tree's points are compared)
    base = engine10.call("allocate", add=[PATHS[0]], fields=[OVER])["stats"].get(OVER) or 0
    budget = engine10.call("pointBudget")
    spare = budget["passives"] - budget["used"]
    assert spare >= 4
    assert [spend_one(engine10) for _ in range(spare)] == [base] * spare
    assert spend_one(engine10) == base + 1
