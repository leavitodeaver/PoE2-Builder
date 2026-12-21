"""(MECHR56 row 1) A Banner on real PoB: the gem's selected active is its Persistent reservation half, its placing the
second effect (WarBannerPlayer). With persist_press on, the Banner is a button (constraints.PRESSED_PERSISTENT) and its
placing time is charged off the main (Assumptions.glory_uses_capped rates the placing active: objective.glory_busy);
with the switch off (and the Banner out of PRESSED_PERSISTENT) it reads as before."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request import constraints
from builder.request.schema import BuildRequest
from builder.search import persist_press
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

BANNERS = {"War Banner", "Defiance Banner", "Dread Banner"}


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


def _read(engine):
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="War Banner 20/0 1")
    search.settle()
    group = next(g for g in build.groups() if any(x.get("name") == "War Banner" for x in g.get("gems") or []))
    skills = [(s.get("id"), s.get("name")) for s in group.get("skills") or []]
    rows = build.call("useRates", indices=[group["index"]])["rates"]
    place = next((i for i, s in enumerate(group.get("skills") or [], start=1)
                  if s.get("id") in persist_press.BANNER_PLACE_IDS), None)
    placed = (build.call("useRates", indices=[group["index"]], actives=[place])["rates"] if place else [])
    return {"busy": float(getattr(build.objective, "glory_busy", 0.0) or 0.0), "buttons": search.gems.buttons(),
            "skills": skills, "selected": [{k: r.get(k) for k in ("name", "speed", "cooldown")} for r in rows],
            "placing": [{k: r.get(k) for k in ("name", "speed", "cooldown")} for r in placed],
            "dps": build.objective.dps(build.stats)}


def test_war_banner_is_a_button_and_its_placing_is_charged(engine, monkeypatch):
    on = _read(engine)
    print("PROBE banner on", on)
    assert "War Banner" in on["buttons"]
    assert any(i in persist_press.BANNER_PLACE_IDS for i, _n in on["skills"])
    assert on["placing"] and float(on["placing"][0]["speed"] or 0) > 0
    assert on["busy"] > 0, "the placed Banner's presses take time from the main"
    monkeypatch.setattr(persist_press, "PERSIST_PRESS", False)
    monkeypatch.setattr(constraints, "PRESSED_PERSISTENT", constraints.PRESSED_PERSISTENT - BANNERS)
    off = _read(engine)
    print("PROBE banner off", off)
    assert "War Banner" not in off["buttons"]
    assert off["busy"] <= on["busy"]
