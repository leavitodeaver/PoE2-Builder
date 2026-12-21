"""MECHR57 row 3 on real PoB: a Grim Feast group carries its granted Grim Resurrection active, and
persist_press.grim_resurrection_press reads its cast time from PoB's row (its castRate with the build's cast speed),
not the 0.4 s fallback; the Assumptions pass records the button and charges the time where minions die. Real PoB."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import persist_press
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def build():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    engine = PobEngine()
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    b = search.build
    b.set_group(gems=[{"name": "Grim Feast"}], fullDPS=False, main=False)
    yield b
    if enabled:
        faulthandler.enable()


def test_the_granted_active_is_in_the_group_and_its_cast_is_read(build):
    group = next(g for g in build.groups() if any(x.get("name") == "Grim Feast" for x in g.get("gems") or []))
    names = [s.get("name") for s in group.get("skills") or []]
    ids = [s.get("id") for s in group.get("skills") or []]
    print("Grim Feast group skills:", list(zip(names, ids)))
    assert persist_press.GRIM_RESURRECTION in names or persist_press.GRIM_RESURRECTION_ID in ids
    rate, share, how = persist_press.grim_resurrection_press(build, 0.2)
    print("press:", rate, share, how)
    assert rate == pytest.approx(0.2)
    assert "PoB's row" in how  # (read from PoB, not the 0.4 s fallback)
    position = names.index(persist_press.GRIM_RESURRECTION) + 1
    row = build.call("useRates", indices=[group["index"]], actives=[position])["rates"][0]
    print("row:", {k: row.get(k) for k in ("name", "speed", "castRate", "castTime", "cooldown", "time")})
    from builder.search import models
    assert share / rate == pytest.approx(models.press_action(row))  # (PoB's own use time for it, this build's)
    assert share / rate > 0
