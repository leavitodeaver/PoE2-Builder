"""(MECHD34; the manager 10 Dec 13:35 (4)) POBAFIX3's Doryani's Prototype row (5738faf63) with the boss IN your Presence
and Exposure on it, on real PoB (POBAFIX3's smoke ran without the flag): PoB takes your Lightning resistance as an
override of the boss's, so its Exposure moves no DPS (the headline, x1.000), and models.equal_resist_rows' row gives
the other reading (Exposure applied after the override)."""
from __future__ import annotations

import pytest

from tests.test_gem41 import engine  # noqa: F401
from tests.test_pobafix3_mutable_engine import _amulet

DORYANI = "Enemies in your Presence have Lightning Resistance equal to yours"
EXPOSE = "100% chance to inflict Lightning Exposure on Hit"


def test_doryanis_row_with_the_boss_in_presence_and_exposed(engine):  # noqa: F811
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark"))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Amulet", raw=_amulet(DORYANI, EXPOSE), fields=[])
    build.set_config({"enemyDistance": 10})  # (1 m: the boss in your Presence, PoB's EnemyInPresence)
    fields = ["TotalDPS", "LightningResist"]
    plain = build.call("stats", fields=fields)
    plain_parts = build.call("equalResistParts")
    build.set_config({"conditionEnemyLightningExposure": True})
    exposed = build.call("stats", fields=fields)
    parts = build.call("equalResistParts")
    rows = models.equal_resist_rows([DORYANI], parts)
    print("PROBE plain", plain, plain_parts, "| exposed", exposed, parts, "| rows", rows)
    assert "Lightning" in parts["elements"], "the boss in your Presence sets PoB's flag"
    got = parts["elements"]["Lightning"]
    assert got["yours"] == pytest.approx(models.number(exposed["LightningResist"]))
    assert exposed["TotalDPS"] == pytest.approx(plain["TotalDPS"], rel=1e-6)  # (PoB: the override, Exposure moves nothing)
    assert models.number(got["debuff"]) < models.number(plain_parts["elements"]["Lightning"]["debuff"]) + 1e-9
    if models.number(got["debuff"]) < 0:
        own, alt = got["yours"], max(got["yours"] + got["debuff"], got["floor"])
        assert len(rows) == 1 and f"x{(1 - alt / 100) / (1 - own / 100):.3f}" in rows[0]["basis"]
        assert rows[0]["value"].startswith("x1.000")
