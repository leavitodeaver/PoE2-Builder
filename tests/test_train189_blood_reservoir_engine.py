"""TRAIN189 (AUDIT107 A67-520) on real PoB (boots an engine): a Blood Mage with Sanguine Tides that Leeches Life. Before
the fix every pass of its assumptions stopped with an AttributeError (persist_press.time_mods read `.name` off the main
skill's name). Blood Reservoir's press is charged to the main exactly once, whether the skill is only granted, added to
the build (in or out of Full DPS) or required."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models, persist_press, r10_mechc2
from builder.search.assumptions import named_main_groups
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

def sanguine_tides_node() -> int:
    """Its number on the tree in use (65518 on PoB's old one, 52703 on the live one, where 65518 is Dominion of Blood)."""
    return next(node["id"] for node in GameData().tree["nodes"] if node.get("name") == r10_mechc2.SANGUINE_TIDES)

LEECH = ("Leech 10% of Physical Attack Damage as Life\nAdds 200 to 300 Physical Damage to Attacks\n"
         "Regenerate 500 Mana per second\nRegenerate 5000 Life per second")  # (its skills cost Life, and the boss takes ~2,400 a second of a bare build's)
NAME = persist_press.BLOOD_RESERVOIR


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    try:
        engine = PobEngine()
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if enabled:
            faulthandler.enable()


def group_of(build) -> dict | None:
    return next((g for g in build.groups() if any(x["name"] == NAME for x in g.get("gems") or [])), None)


def _settled(engine, how: str) -> Search:
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Blood Mage"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    if not any(p.get("name") == r10_mechc2.SANGUINE_TIDES for p in build.call("facts", fields=[])["passives"]):
        build.call("allocate", add=[sanguine_tides_node()], fields=[])
    assert any(p.get("name") == r10_mechc2.SANGUINE_TIDES for p in build.call("facts", fields=[])["passives"])
    if how != "granted" and group_of(build) is None:
        build.call("addSkillGroup", text=f"{NAME} 20/0 1")
    if how == "required":
        # (a request can't ask for it yet: enumerate_skeletons finds no source, "isn't a gem, and no allowed passive ...
        # grants it", as PoB's 0.5 tree has no grant on the node; so it is made required on the built search)
        build.ctx.request.require.skills.append(NAME)
        assert group_of(build)["index"] in named_main_groups(build, build.call("activeSkills")["skills"])
    if how == "full":
        build.set_group(index=group_of(build)["index"], fullDPS=True)
    build.call("setConfig", vars={"customMods": LEECH}, fields=[])
    for _ in range(10):
        if not search.settle():
            break
    return search


@pytest.mark.parametrize("how", ["granted", "added", "full", "required"])
def test_blood_reservoirs_press_is_charged_once(engine, how):
    search = _settled(engine, how)
    build, a = search.build, search.assumptions
    leech = build.call("stats", fields=["LifeLeechRate"])["LifeLeechRate"]
    rate = (getattr(build, persist_press.PRESSES, None) or {}).get(NAME, (0.0, ""))[0]
    charged = [m for m in a.mods if m.get(models.PLAYER_TIME_KEY) == f"{NAME} presses"]
    upkeep = [k for k in getattr(search, "upkeep_rows", None) or {} if NAME in k]
    pressed = [k for k in getattr(build.objective, "press_scales", None) or {} if NAME in str(k)]
    print(how, "leech", leech, "presses", rate, "charged", charged, "upkeep", upkeep, "press model", pressed,
          "scales", getattr(build.objective, "press_scales", None), "busy", build.objective.busy(),
          "groups", [(g["index"], g.get("fullDPS"), [x["name"] for x in g["gems"]]) for g in build.groups()])
    assert leech > 0 and rate > 0
    assert len(charged) == 1 and charged[0]["skill"] == "Boneshatter"
    assert charged[0]["value"] == pytest.approx(-100.0 * min(1.0, rate * persist_press.BLOOD_RESERVOIR_CAST_S), abs=1e-3)
    assert upkeep == [] and NAME not in search.upkeep_candidates()  # (no second charge: the upkeep round's)
    assert pressed == []  # (nor the press model's, for a group in Full DPS)
