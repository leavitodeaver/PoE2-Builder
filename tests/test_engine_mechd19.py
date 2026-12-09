"""MECHD19 (real PoB): Amanamu's Tithe and Persistent Ground III reach a real build's assumption notes."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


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


def _with_support(engine, main: str, support: str, extra: str | None = None) -> Search:
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = next(x for x in build.groups() if any(y["name"].startswith(main) for y in x["gems"]))
    gems = [{k: y.get(k) for k in ("name", "support", "level", "quality", "enabled")} for y in group["gems"]]
    gems.append({"name": support, "support": True, "level": 20, "quality": 0, "enabled": True})
    build.call("setGroup", index=group["index"], gems=gems, fields=[])
    if extra:
        build.call("addSkillGroup", text=extra)
    search.settle()
    return search


def test_amanamus_tithe_note_on_a_skeleton_build(engine):
    search = _with_support(engine, "Skeletal Warrior", models.AMANAMU, "Pain Offering 20/0 1")
    note = next(n for n in search.assumptions.active if n["label"].startswith("Amanamu's Tithe"))
    print("PROBE", note)
    # (R10 MECHD22, 1.0.0 line 1170: under the 1.0 rules Tithe feeds on Culls, 0.5's on the minions' deaths)
    from builder import rules10

    assert note["entry"] == models.AMANAMU_ENTRY and ("Cull" if rules10.on() else "die") in note["basis"]


def test_persistent_ground_three_note_on_a_gas_arrow_build(engine):
    search = _with_support(engine, "Gas Arrow", models.PG_SLOW_GEM)
    note = next(n for n in search.assumptions.active if n["label"].startswith("Persistent Ground III"))
    print("PROBE", note, getattr(search.build, "boss_cooldown_slow", None))
    assert note["entry"] == models.PG_SLOW_ENTRY


def test_an_oil_grenade_main_slows_the_boss(engine):
    payload = make_payload(BuildRequest(main_skill="Oil Grenade", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Oil Grenade"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle_still()
    note = next(n for n in search.assumptions.active if n["label"].startswith("Oil Grenade: the boss Slowed"))
    print("PROBE", note)
    assert note["value"] == "-20% movement speed"
