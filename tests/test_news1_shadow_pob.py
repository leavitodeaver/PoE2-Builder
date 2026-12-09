"""NEWS1 (R10, the 1.0 Shadow lane): checks that boot PoB (real PoB, short)."""

from __future__ import annotations

import pytest

from builder import preview
from builder.request.schema import BuildRequest

DAGGER = "Rarity: Normal\nCinquedea\n"


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    made = PobEngine()
    preview.install(made, BuildRequest(preview_1_0=True))
    yield made
    made.close()


def _hit(engine, skill: str) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw=DAGGER)
    engine.call("addSkillGroup", text=skill, main=True)
    return engine.call("stats", fields=["TotalDPS", "MainHand.AverageHit", "Speed"])


def test_pob_scores_shadow_extraction_from_its_1_0_numbers(engine):
    # poe2db 8 Dec (provisional): 122% a hit, two hits a use (244% as one), 55% of base; Shadow Assault 78% at 110%
    extraction = _hit(engine, "Shadow Extraction 13/0 1")
    assault = _hit(engine, "Shadow Assault 13/0 1")
    assert extraction["TotalDPS"] > 0
    assert extraction["MainHand.AverageHit"] / assault["MainHand.AverageHit"] == pytest.approx(244 / 78, rel=0.02)
    assert extraction["Speed"] / assault["Speed"] == pytest.approx(55 / 110, rel=0.02)
