"""COVP1 on real PoB: Pinpoint Shot's line reaches the build's hit chance through models.pinpoint_accuracy_model
(before / after on one carrier: an Attack main skill under 100% hit chance)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.pob.engine import PobError
from builder.search import models

PINPOINT_SHOT = 16816


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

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


def _search(engine, skill: str):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill=skill))
    skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    return search


def test_pinpoint_shot_raises_an_attacks_hit_chance(engine):
    search = _search(engine, "Lightning Arrow")
    build = search.build
    before = build.call("stats", fields=["HitChance", "CritChance", "FullDPS"])
    try:
        build.call("allocate", add=[PINPOINT_SHOT], remove=[], attribute=1, fields=[])
    except PobError as error:  # (MISSING13: 1.0's tree has no Pinpoint Shot, nor its line on another passive; the rule reads the text)
        assert "unknown passive node" in str(error)
        build.call("addItem", raw="Rarity: Rare\nCOVP1 Test\nGold Ring\nAttacks gain increased Accuracy Rating equal to their "
                                  "Critical Hit Chance\n")
    search.settle()
    after = build.call("stats", fields=["HitChance", "CritChance", "FullDPS"])
    _, notes = search.assumptions.wanted()
    found = [n for n in notes if n.get("entry") == models.PINPOINT_ENTRY]
    print("PINPOINT", before, after, found)
    assert found and "Critical Hit Chance" in found[0]["basis"]
    assert found[0]["value"].endswith("increased Accuracy Rating") and not found[0]["value"].startswith("0.0")
    if before["HitChance"] < 100:
        assert after["HitChance"] > before["HitChance"] and after["FullDPS"] > before["FullDPS"]
