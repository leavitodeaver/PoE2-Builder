"""GEM68: Molten Fissure Aftershocks read from real PoB (Assumptions.molten_aftershock): Volcanic Fissure as the main
skill, Earthquake pressed beside it at a chosen rate, each press Aftershocking the Fissures under the boss."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest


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


def test_volcanic_fissure_with_a_pressed_earthquake_adds_aftershocks(engine):
    from builder.search import models
    from builder.search.assumptions import Assumptions
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Volcanic Fissure", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Volcanic Fissure"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    build = search.build
    main = Assumptions(build).main_skill()
    assert main == "Volcanic Fissure", main
    texts = [e["text"] for e in build.call("sourceLines")["lines"]]
    mods, notes = Assumptions(build).molten_aftershock(main, texts)
    print("no other Slam:", notes)
    assert mods == [] and notes and notes[0]["value"] == "0"
    build.call("setGroup", gems=[{"name": "Earthquake"}], main=False, fullDPS=False, fields=["Speed"])
    setattr(build.objective, models.PRESS_CHOICES, {"Earthquake": 1.0})
    mods, notes = Assumptions(build).molten_aftershock(main, texts)
    print("Earthquake pressed 1/s:", notes)
    added = models.added_total(mods)
    hit = build.call("stats", fields=["AverageDamage"])["AverageDamage"]
    assert added > 0 and notes[0]["entry"] == models.MOLTEN_ENTRY
    # 1 slam a second x the Fissures under the boss (at most the Limit, 8) x one Fissure hit
    assert added <= 8.0 * hit * 1.0001
