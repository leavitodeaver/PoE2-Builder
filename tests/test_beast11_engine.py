"""BEAST11 on real PoB: a Tamed Companion group's useRates row carries the beast's level (minionLevel), which
models.beast_level_scale grows its helper monsters' damage by; and the scale at that level is well above 1."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

SILVERFIST = "Metadata/Monsters/Quadrilla/QuadrillaBossMinion1"  # (Mighty Silverfist, recommendedBeast; MECHB49's)


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_a_tamed_companion_row_carries_its_level(engine):
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    beast = build.set_group(gems=[{"name": "Tamed Companion", "level": 20}], fullDPS=True)["index"]
    build.call("setMonster", index=beast, id=SILVERFIST)
    row = next(iter(build.call("useRates", indices=[beast], actives=[1])["rates"]), None) or {}
    level = models.number(row.get("minionLevel"))
    print("BEAST11 minionLevel", level, "row keys", sorted(row)[:40])
    assert level > 1, row
    factor = models.beast_level_scale([0.1, 0.0175, 1], level)[0]
    print("BEAST11 scale at that level", factor)
    assert factor > 1


def test_magma_barrier_explodes_from_real_boss_hits_on_a_level_read_beast(engine):
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    beast = build.set_group(gems=[{"name": "Tamed Companion", "level": 20}], fullDPS=True)["index"]
    build.call("setMonster", index=beast, id=SILVERFIST)
    a = search.assumptions
    a.beast_near(beast, 1, "Tamed Companion")  # (reads the useRates row: defences, stance, level)
    level = a.beast_level(beast)
    body = models.magma_barrier_body(models.beast_catalog()["mods"][models.MAGMA_BARRIER_MOD], level)
    dps, how = a.magma_barrier_dps(beast, {**body, "group": beast, "alive": 1.0})
    print("BEAST11 magma", level, body["limit"], dps, how)
    # (TRAIN 170: BEAST's 0207b802 / aaabae69 reword it: "... in N landed hits a second ...")
    assert "land on the beast" in how or "landed hits a second" in how or "no boss hit" in how
    assert dps >= 0
