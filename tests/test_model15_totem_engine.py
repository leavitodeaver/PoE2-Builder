"""MODEL15 (BUILDTEST9 F2, bt30) through a real PoB engine on PoB's 0.5 data under the 1.0 rules: a Shockwave Totem build's
slams cost x0.3 of PoB's 0.5 reading each use (models.TOTEM_USE_COST_1_0: 1.0 gives Shockwave Slam its own cut cost, PoB's
0.5 data the placer's)."""
from __future__ import annotations

import faulthandler
import re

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
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_shockwave_slams_cost_their_own_1_0_cost_each_use(engine, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(models, "POB_DATA_05", True)
    payload = make_payload(BuildRequest(main_skill="Shockwave Totem", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Shockwave Totem"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    notes = [n for n in search.assumptions.active if "1.0 (line 868)" in str(n.get("basis"))]
    print("PROBE notes", [(n["label"], n["value"], n["basis"][-700:]) for n in notes])
    assert notes, "no 1.0 per-use cost read"
    basis = notes[0]["basis"]
    assert "Shockwave Slam costs x0.3" in basis
    each = float(re.search(r"Mana ([\d,.]+) a use", basis).group(1).replace(",", ""))
    placer = re.search(r"its placer's ([\d,.]+) a placement x0.3", basis)
    if placer:  # (the main is Shockwave Slam: PoB reads no cost on it, so the placer's x0.3)
        expected = 0.3 * float(placer.group(1).replace(",", ""))
    else:  # (the main is Shockwave Totem: PoB reads its placement cost on it, x0.3)
        from builder.search import recovery
        own = search.build.call("stats", fields=["ManaCost", "ManaCostRaw", "ManaPerSecondCost", "LifeCost",
                                                 "LifePerSecondCost"])
        expected = 0.3 * recovery.totem_own_cost(own, search.assumptions.mods, "Shockwave Totem")["Mana"][0]
    print("PROBE each use", each, "expected", expected, "placer", placer and placer.group(1))
    assert each > 0 and each == pytest.approx(expected, rel=0.02)
