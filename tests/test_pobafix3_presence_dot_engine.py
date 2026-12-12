"""POBAFIX3 on real PoB (POBA4C rank 800, RESEARCH105 R105-5): Sacred Flame's "Enemies in your Presence Resist Elemental
Damage based on their Lowest Resistance" reaches the main skill's own elemental damage over time (PoB: hits only):
models.presence_lowest_ignite reads PoB's per-type FireDot / TotalDot / TotalDotInstance on a Flame Wall build."""
from __future__ import annotations

import pytest

from tests.test_gem41 import engine  # noqa: F401

LINE = "Enemies in your Presence Resist Elemental Damage based on their Lowest Resistance"


def test_the_lowest_resistance_reaches_flame_walls_burning(engine):
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Flame Wall"))
    skeleton = enumerate_skeletons(Context(payload), ["Flame Wall"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.set_config({"enemyFireResist": 50, "enemyColdResist": 20, "enemyLightningResist": 40})
    dots = build.call("stats", fields=models.PRESENCE_LOWEST_DOT_FIELDS)
    resists = build.call("enemyResists")
    print("PRESENCE LOWEST DOT", dots, resists)
    assert models.number(dots.get("FireDot")) > 0 and models.number(dots.get("TotalDot")) > 0
    assert resists["found"] and resists["Cold"] < resists["Fire"]
    inside = {"_boss_in_presence": True, "_boss_presence_how": "test"}
    mods, notes = models.presence_lowest_ignite([LINE], resists, inside, "Flame Wall", dots=dots)
    ratio = (1 - resists["Cold"] / 100) / (1 - resists["Fire"] / 100)
    per = models.number(dots["TotalDot"]) / models.number(dots["TotalDotInstance"])
    added = [m for m in mods if "PresenceLowestDot" in str(m)]
    assert models.added_total(added) == pytest.approx(models.number(dots["FireDot"]) * per * (ratio - 1), rel=1e-3)
    assert any("damage over time" in n["label"] for n in notes)
