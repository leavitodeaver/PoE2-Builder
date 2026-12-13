"""(GGG1) Without POE2_TREE an engine's new builds stay on PoB's own 0_5 tree, even where the 1_0 tree is there to load
(registered by engine/bridge.lua's GGG1 block). Its own module: its own replay store (tests/test_ggg1_tree10_engine.py
records 1_0 answers)."""
from __future__ import annotations

import os

import pytest


@pytest.fixture(scope="module")
def engine05():
    import faulthandler

    from builder.pob.engine import PobEngine

    old = os.environ.pop("POE2_TREE", None)
    faulthandler.disable()
    # (TRAIN176E) the engine boots INSIDE the try (as TRAIN176D's fix of engine10): a refused boot (no-PoB run) skipped
    # before the try and left POE2_TREE unset for the rest of the process
    eng = None
    try:
        eng = PobEngine()
        yield eng
    finally:
        if eng is not None:
            eng.close()
        if old is not None:
            os.environ["POE2_TREE"] = old


def test_without_poe2_tree_new_builds_stay_on_0_5(engine05):
    assert engine05.call("newBuild")["treeVersion"] == "0_5"
    assert "Duelist" not in engine05.call("classes")
    assert engine05.call("treeVersion10").get("prompt") is None
