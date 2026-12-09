"""RAMP16 (real PoB): a Gas Arrow main's cloud reaches models.cloud_growth_stay through Assumptions.cloud_stay (PoB's
Poison Cloud radius, the scored boss's walk-out), and the growing cloud keeps the boss inside longer than its landing
radius would. Needs the game-data dump."""
from __future__ import annotations

import faulthandler

import pytest


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_a_gas_arrow_cloud_grows_as_the_boss_walks(engine):
    from builder.search import bosses
    from builder.search import models
    from builder.search.assumptions import Assumptions

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Gas Arrow 20/0 1", main=True)

    class B:
        def call(self, what, **kw):
            return engine.call(what, **kw)

        def groups(self):
            return engine.call("groups")["groups"]

    a = Assumptions.__new__(Assumptions)
    a.build = B()
    index = next(g["index"] for g in a.build.groups() if any(s["name"] == models.GAS_ARROW for s in g["skills"]))
    boss = {"_boss": bosses.DEFAULT, bosses.HELD_INPUT: None}
    if bosses.relocations(boss, gain=False)[0] <= 0:
        pytest.skip("the default boss doesn't move")
    got = a.cloud_stay(index, models.GAS_ARROW, 4.0, 3.0, 0.0)
    print("cloud_stay:", got)
    assert got is not None and "GROWS 20% radius a second" in got[3]
    radius = float(got[3].split("its ")[1].split(" m cloud")[0])
    assert radius > 0
    assert got[1] > bosses.stay_share(boss, radius, 4.0)[0]
    assert got[4] < -__import__("math").log(bosses.still_there(boss, radius, 1.0)[0])
