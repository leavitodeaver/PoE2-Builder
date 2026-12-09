"""R10 MECHBC1: the 1.0 rules through a real PoB engine (booked through the probe server / the queue, never locally)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest, Choices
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


def spark(engine) -> Search:
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"],
                                        require=Choices(skills=["Mana Tempest"])))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def test_unbound_1_0_buff_reaches_pob_only_while_unbound(engine, monkeypatch):
    """1.0.0 line 807: 50% more Elemental Damage and the Can<Ailment> flags under Condition:Unbound; no 80% more Shock
    chance: an all-Lightning Spark's Shock chance rises only with its damage (x1.5), not x1.8 x 1.5."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    search = spark(engine)
    build = search.build
    mods, _ = models.unbound_model(["Grants Skill: Unbound Avatar"])
    assert len(mods) == 5
    fields = ["CombinedDPS", "ShockChancePerHit"]
    plain = build.call("stats", fields=fields)
    build.call("setAssumptions", mods=search.assumptions.mods + mods, fields=[])
    off = build.call("stats", fields=fields)
    assert off["CombinedDPS"] == pytest.approx(plain["CombinedDPS"])
    build.set_config({"Unbound": True})
    on = build.call("stats", fields=fields)
    assert on["CombinedDPS"] > off["CombinedDPS"] * 1.4
    if 0 < off.get("ShockChancePerHit", 0) < 40:
        assert on["ShockChancePerHit"] == pytest.approx(off["ShockChancePerHit"] * 1.5, rel=0.02)
    build.set_config({"Unbound": False})
    build.call("setAssumptions", mods=search.assumptions.mods, fields=[])
