"""GAP2 G2-04 on real PoB: under 1.0 a Targe in the off hand grants Parry, not Raise Shield (1.0.0 line 1432); a Tower /
Crest shield still grants Raise Shield. Needs a real engine (probe server / queue)."""
import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload, normal_item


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


def _granted(engine, base: dict) -> set[str]:
    engine.call("newBuild")
    engine.call("equip", slot="Weapon 1", raw="Rarity: Normal\nPlated Mace", fields=[])
    engine.call("equip", slot="Weapon 2", raw=normal_item(base), fields=[])
    groups = engine.call("groups")["groups"]
    return {g["name"] for grp in groups if grp.get("fromItem") for g in grp["gems"]}


def test_a_targe_grants_parry_and_a_tower_shield_raise_shield(engine, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    ctx = Context(make_payload(BuildRequest(main_skill="Boneshatter")))
    shields = [b for b in ctx.data.bases if b["type"] == "Shield" and not b.get("hidden")]
    targe = next(b for b in shields if b["name"] == "Stratified Targe")
    tower = next(b for b in shields if "Raise Shield" in (b.get("implicit") or "") and not b["name"].endswith("Targe"))
    assert targe["implicit"] == "Grants Skill: Parry"  # GameData's 1.0 base (items10.implicit_10)
    got = _granted(engine, targe)
    assert "Parry" in got and "Raise Shield" not in got, got
    assert "Raise Shield" in _granted(engine, tower)
