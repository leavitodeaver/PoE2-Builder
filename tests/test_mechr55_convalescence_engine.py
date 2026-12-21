"""MECHR55 row 2 on real PoB (boots an engine): a Spark build that requires Convalescence; the upkeep round's candidates
read its pressable half (ConvalescenceActivePlayer, the group's 2nd active: cooldown 30 s, waits for its buff), where
before they read the selected Persistent half (no use) and dropped it (MECHR52 / MECHR53, POE2T36000 / 36036)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest, Choices
from builder.search import inner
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


def test_the_upkeep_candidates_read_convalescences_press(engine):
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"],
                                        require=Choices(skills=["Convalescence"])))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    assert "Convalescence" in search.gems.buttons()
    row = search.upkeep_candidates().get("Convalescence")
    assert row is not None and row["skillId"] == "ConvalescenceActivePlayer"
    assert float(row["cooldown"]) == pytest.approx(30.0, abs=0.5) and row.get("cooldownWaitsBuff")
    uses, how, seconds = inner.hit_gated_use(row, 1.0, "test", 1000.0)
    assert uses == pytest.approx(1 / (float(row["cooldown"]) + float(row["duration"])))
    assert 0 < seconds < 2.0
