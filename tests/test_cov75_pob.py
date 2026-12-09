"""COV75 (R10) real-PoB checks: boots PoB, so it runs through the probe server or the queue only (tests/conftest.py's guard).

Fox Idol (1.0.0 line 1427): under the 1.0 rules (the default; the PoB worker reads POE2_RULES) PoB no longer applies the
Fox Idol's own Bonded "+5% to Quality of all Skills" in a Body Armour, while the other Idols' Bonded lines still count
(engine/bridge.lua installFoxIdolOwnBonded). bridge.sourceLines lists a Bonded line only while PoB applies it.
"""
from __future__ import annotations

import faulthandler
import os

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, ItemOption, make_payload, normal_item


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_the_fox_idols_own_bonded_line_is_off_at_1_0_and_other_idols_stay_on(engine):
    from builder.search.objective import Objective
    from builder.search.rares import with_runes
    from builder.search.state import Build

    ctx = Context(make_payload(BuildRequest(main_skill="Spark")))
    engine.call("newBuild")
    build = Build(engine, ctx, Objective(ctx))
    base = ctx.bases_by_name["Austere Garb"]
    raw = with_runes(normal_item(base), ["Fox Idol", "Rabbit Idol"])
    print("PROBE raw", raw.replace("\n", " | "))
    build.equip("Body Armour", ItemOption(name="Austere Garb", base="Austere Garb", type="Body Armour", sub_type=None,
                                          raw=raw, unique=False, price=0.0, confidence="found", level=1))
    texts = [line["text"] for line in build.call("sourceLines")["lines"]]
    rules = os.environ.get("POE2_RULES", "1.0")
    print("PROBE rules", rules, "lines", [t for t in texts if "Quality" in t or "Idol" in t or "Bonded" in t])
    fox_own = [t for t in texts if "to Quality of all Skills" in t]
    assert "10% increased Quantity of Gold Dropped by Slain Enemies" in texts, "the Rabbit Idol's Bonded line still counts"
    if rules.strip() == "0.5":
        assert fox_own, "0.5: PoB applies the Fox Idol's own Bonded line"
    else:
        assert not fox_own, "1.0: the Fox Idol's own Bonded line no longer counts"
