"""R10 MODEL20 on real PoB, end to end, on the 1.0 overlay: a Fireball main with Ancestral Inferno / Ngamahu's Fire in
its group carries r10_models10's Ancestral Boost note (a share of its casts at 30% more Damage). The env is set inside
each test (monkeypatch). Skipped without the overlay or the game-data dump."""
from __future__ import annotations

import faulthandler
from pathlib import Path

import pytest

from builder.search import r10_models10

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27335028"


@pytest.mark.parametrize("support", [r10_models10.ANCESTRAL_INFERNO, r10_models10.NGAMAHUS_FIRE])
def test_a_fire_spell_with_the_support_is_ancestrally_boosted(monkeypatch, support):
    if not (OVERLAY / "Data" / "Skills" / "other.lua").exists():
        pytest.skip("no 1.0 PoB data overlay")
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setenv("POE2_POB_DATA", "1.0")
    monkeypatch.setenv("POE2_POB_DATA_DIR", str(OVERLAY))
    from builder.pob.engine import PobEngine
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    engine = PobEngine()
    try:
        skill = "Fireball"
        payload = make_payload(BuildRequest(main_skill=skill, level=90))
        skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
        search = Search(engine, None, payload, skeleton.as_dict(), 0)
        search.setup(quests=False)
        group = search.build.main_group()
        gems = [{"name": g["name"], "level": g.get("level") or 20, "quality": g.get("quality") or 0, "enabled": True}
                for g in group["gems"]] + [{"name": support, "level": 20, "quality": 0, "enabled": True}]
        engine.call("setGroup", index=group["index"], gems=gems, main=True, fullDPS=True)
        search.settle()
        _, notes = search.assumptions.wanted()
        found = [n for n in notes if n.get("entry") == r10_models10.BOOST_SUPPORT_ENTRY]
        print("PROBE boost", support, [g["name"] for g in search.build.main_group()["gems"]],
              [(n["value"], n["basis"][:500]) for n in found])
        assert found
        if support == r10_models10.ANCESTRAL_INFERNO:
            assert found[0]["value"] != "x1.000"  # (one cast every 6 s: a share above 0)
    finally:
        engine.close()
        if enabled:
            faulthandler.enable()
