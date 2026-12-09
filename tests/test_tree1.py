"""(R10 TREE1) Pure tests for the TREE lane's 1.0 changes (the passive tree overhaul and jewels): no PoB."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import jewels as module


def fake_jewels(ssf: bool = True) -> SimpleNamespace:
    return SimpleNamespace(ctx=SimpleNamespace(ssf=ssf, payload={}), pools=SimpleNamespace(item_level=82))


def test_1_0_fractured_contempt_line_closes_the_time_lost_four_mod_craft_shapes(monkeypatch):
    """(1.0.0 line 1521, OVERCOUNT) Ancient Potent Liquid Contempt's "+1 ... Allowed" line is Fractured in 1.0: it can't be
    removed, so the 1 + 3 + radius and 3 + 1 + resist shapes are no longer offered or priced; the emotion-alone shapes stay.
    0.5 rules keep every shape."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert module.RADIUS_SHAPES[0] == {"Prefix": 1, "Suffix": 3} and module.RESIST_SHAPES[0] == {"Prefix": 3, "Suffix": 1}
    assert module.contempt_route_shapes(module.RADIUS_SHAPES) == ({"Prefix": 1, "Suffix": 2},)
    assert module.contempt_route_shapes(module.RESIST_SHAPES) == ({"Prefix": 2, "Suffix": 1},)
    base = {"name": "Time-Lost Sapphire"}
    assert module.Jewels.radius_rare(fake_jewels(), base, module.RADIUS_SHAPES[0], (0.0, [], [])) is None
    assert module.Jewels.radius_rare(fake_jewels(), base, module.RESIST_SHAPES[0], (0.0, [], []), "resist") is None
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert module.contempt_route_shapes(module.RADIUS_SHAPES) == module.RADIUS_SHAPES
    assert module.contempt_route_shapes(module.RESIST_SHAPES) == module.RESIST_SHAPES
