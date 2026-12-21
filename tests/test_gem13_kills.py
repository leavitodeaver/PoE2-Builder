"""R10 GEM13 (16 Dec 2026): Sharpened Blades' Honed Edge and Combustion's Fire, both from the build's own kills
(build.kills: the boss preset's adds or the build's clear; a lone boss 0) (r10_gem13)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import r10_gem13

MAIN = SimpleNamespace(name="Cleave", group=1)


def test_honed_edge_stacks_and_weapon_gate():
    assert r10_gem13.honed_edge_stacks(0.0, 8.0, 3) == 0.0
    assert r10_gem13.honed_edge_stacks(0.0344, 8.0, 3) == pytest.approx(0.2752)
    assert r10_gem13.honed_edge_stacks(1.0, 8.0, 3) == 3
    mods, notes = r10_gem13.sharpened_10(MAIN, 0.05, "adds", (10.0, 8000.0, 3.0))
    # (GEMR37, A67-331 (a): ONE mod under any of the three, so an Axe + Dagger pair counts once)
    assert [m.get("anyCondition") for m in mods] == [["UsingSword", "UsingAxe", "UsingDagger"]]
    assert all(m["value"] == pytest.approx(4.0) for m in mods)
    mods, notes = r10_gem13.sharpened_10(MAIN, 0.0, "", (10.0, 8000.0, 3.0))
    assert mods == [] and notes[0]["value"] == "+0% as Physical"


def test_combustion_uptime_from_ignited_kills():
    mods, notes = r10_gem13.combustion_10(MAIN, 0.05, "adds", 0.5, 20.0, 30.0, 8.0)
    assert {m["name"]: m["value"] for m in mods} == {"FireMin": pytest.approx(4.0), "FireMax": pytest.approx(6.0)}
    assert all(m.get("modFlags") == ["Attack"] for m in mods)
    mods, notes = r10_gem13.combustion_10(MAIN, 0.05, "adds", 0.0, 20.0, 30.0, 8.0)
    assert mods == []
