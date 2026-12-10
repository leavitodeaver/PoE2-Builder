"""(MECHD34; the manager 10 Dec 13:35 (3)) Sacred Flame's lowest-resistance line on real PoB reaches a dropped Burning
Ground: PoB's BurningGroundDPS (Fire, resisted with the boss's Fire resistance) x the Fire ratio - 1, an added source."""
from __future__ import annotations

import pytest

from tests.test_gem41 import engine  # noqa: F401

LINE = "Enemies in your Presence Resist Elemental Damage based on their Lowest Resistance"
GROUND = "Drops Burning Ground while moving, dealing 500 Fire Damage per second for 4 seconds"


def test_the_lowest_resistance_reaches_a_dropped_burning_ground(engine):  # noqa: F811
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
    plain = build.call("stats", fields=models.PRESENCE_LOWEST_DOT_FIELDS)
    build.call("setConfig", vars={"customMods": GROUND}, fields=[])
    try:
        dots = build.call("stats", fields=models.PRESENCE_LOWEST_DOT_FIELDS)
        resists = build.call("enemyResists")
    finally:
        build.call("setConfig", vars={"customMods": "nil"}, fields=[])
    print("PROBE ground", plain, "->", dots, resists)
    ground = models.number(dots.get("BurningGroundDPS"))
    assert ground > models.number(plain.get("BurningGroundDPS")) and not dots.get("BurningGroundFromIgnite")
    inside = {"_boss_in_presence": True, "_boss_presence_how": "test"}
    mods, notes = models.presence_lowest_ignite([LINE], resists, inside, "Flame Wall", dots=dots)
    ratio = (1 - resists["Cold"] / 100) / (1 - resists["Fire"] / 100)
    added = [m for m in mods if "PresenceLowestGround" in str(m)]
    print("PROBE added", added, [n["value"] for n in notes])
    assert models.added_total(added) == pytest.approx(ground * (ratio - 1), rel=1e-3)
    assert any("Burning Ground" in n["basis"] for n in notes)
