"""R10 MODEL20 on real PoB, end to end (the manager 12 Dec 08:52 (3)): a search on the 1.0 overlay with Poison Trap /
Pestilent Volley as the main skill never scores the cloud's fake hit and carries models.detonated_set_model's note (the
cloud's Poison added as AddedGasCloud10, the Explosion at the share Detonated). The env is set inside each test
(monkeypatch), so no other module sees the 1.0 data forced on. Skipped without the overlay or the game-data dump."""
from __future__ import annotations

import faulthandler
from pathlib import Path

import pytest

from builder.search import models

_OVERLAYS = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0"  # (E0: the live overlay, was game-27335028)
OVERLAY = _OVERLAYS / ((_OVERLAYS / "current.txt").read_text(encoding="utf-8").strip()
                       if (_OVERLAYS / "current.txt").is_file() else "none")


@pytest.mark.parametrize("skill", ["Poison Trap", "Pestilent Volley"])
def test_the_cloud_is_never_the_scored_hit_and_its_note_lands(monkeypatch, skill):
    if not (OVERLAY / "Data" / "Skills" / "other.lua").exists():
        pytest.skip("no 1.0 PoB data overlay")
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.delenv("POE2_DATA10_PATCH", raising=False)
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
        payload = make_payload(BuildRequest(main_skill=skill, level=90))
        skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
        search = Search(engine, None, payload, skeleton.as_dict(), 0)
        search.setup(quests=False)
        print("PROBE skeleton", skeleton.as_dict())
        search.settle()
        main = search.assumptions.main_skill() if hasattr(search.assumptions, "main_skill") else None
        rows = engine.call("activeSkills")["skills"]
        scored = [r.get("statSet") for r in rows if r.get("name") == skill and r.get("main")]
        _, notes = search.assumptions.wanted()
        entry = models.DETONATED_SETS[skill][4]
        found = [n for n in notes if n.get("entry") == entry]
        print("PROBE gas10", skill, scored, main, found[:1])
        assert "Gas Cloud" not in scored
        assert found and "1.0 gas cloud" in found[0]["basis"]
    finally:
        engine.close()
        if enabled:
            faulthandler.enable()
