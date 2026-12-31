"""(OLD1, U278 (5)) Two notables share the name Devastation, two Strike True: the one whose emotions are priced is the one that
Path of Building grants."""
from __future__ import annotations

import collections
import json
from types import SimpleNamespace

import pytest

from builder import ENGINE_DIR, POB_DIR
from builder.pob import tree10
from builder.search import anoints
from builder.search.gear import Gear

_RUN = """
local source = ...
bridge = { }
assert(loadstring(source, "=shared"))()
local function node(id, name, more)
    local n = { id = id, dn = name, type = "Notable", g = 1 }
    for k, v in pairs(more or { }) do n[k] = v end
    return n
end
local nodes = { }
for _, n in ipairs({ node(1155, "Devastation"), node(48006, "Devastation"), node(45177, "Strike True "), node(19183, "Strike True"),
        node(31356, "Avalanche"), node(26959, "Avalanche", { ascendancyName = "Master at Arms" }), node(7, "Paragon"),
        node(8, "Loose"), node(9, "Loose", { g = false }), node(10, "Small"), node(11, "Small", { type = "Normal" }) }) do
    nodes[n.id] = n
end
local out = { }
for _, name in ipairs({ "devastation", " Devastation ", "Strike True", "avalanche", "paragon", "loose", "small", "nothing" }) do
    local n = bridge.sharedNotable({ nodes = nodes }, name)
    out[#out + 1] = tostring(n and n.id)
end
return table.concat(out, ",")
"""


def test_the_bridge_takes_the_higher_id_of_a_shared_name():
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    source = text[text.index("function bridge.sharedNotable("):text.index("local wrappedInitEnv\n")]
    lua = LuaState(POB_DIR / "runtime")
    try:
        got = lua.run(_RUN, "=test", source)[0].decode().split(",")
    finally:
        lua.close()
    assert got == ["48006", "48006", "45177", "nil", "nil", "nil", "nil", "nil"]


def test_the_price_is_of_the_same_passive(monkeypatch):
    names = {1155: "Devastation", 48006: "Devastation", 45177: "Strike True", 19183: "Strike True", 7: "Paragon"}
    for order in (sorted(names), sorted(names, reverse=True)):
        monkeypatch.setattr(anoints, "recipes", lambda _version, order=order: {i: (str(i),) * 3 for i in order})
        ctx = SimpleNamespace(data=SimpleNamespace(tree={}), nodes={i: {"name": n} for i, n in names.items()})
        got = Gear.anoint_recipes(SimpleNamespace(ctx=ctx))
        assert {n: i for n, (i, _) in got.items()} == {"Devastation": 48006, "Strike True": 45177, "Paragon": 7}
        assert got["Devastation"][1] == ("48006",) * 3


def test_the_live_tree_has_these_two_shared_names():
    by_id = anoints.recipes("1_0")
    if not by_id:
        pytest.skip("no 1.0 tree here")
    nodes = json.loads((tree10.ensure() / "tree.json").read_text(encoding="utf-8"))["nodes"]
    shared = collections.Counter(nodes[str(i)]["name"].strip() for i in by_id)
    assert {n for n, k in shared.items() if k > 1} == {"Devastation", "Strike True"}
    assert {48006, 45177} <= set(by_id)
