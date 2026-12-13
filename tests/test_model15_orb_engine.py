"""MODEL15 (BUILDTEST9 F4) through a real PoB engine: a main Orb of Storms is played as the build's Mana and Spells
allow (models.orb_main_plan): the cost cap charges its Orb casts, its DPS line carries its bolts, the time ledger
reads it as cast at a set rate, and a pressed side Spell's casts feed its bolts."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

COSTLY = chr(10).join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                       "300% increased Mana Cost of Skills"])
LABEL = "Orb of Storms (the main skill): bolts per second*"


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


def _orb(engine) -> Search:
    payload = make_payload(BuildRequest(main_skill="Orb of Storms", ascendancies=["Stormweaver"], level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Orb of Storms"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    return search


def test_a_main_orb_of_storms_is_played_as_its_mana_allows(engine):
    search = _orb(engine)
    build, a = search.build, search.assumptions
    plan = a.orb_plan
    print("PROBE plan (as built)", plan and {k: plan[k] for k in ("play", "bolts", "casts", "dps", "cost")})
    assert plan, "no plan for a main Orb of Storms"
    assert any(n.get("label") == LABEL for n in a.active)
    build.call("equip", slot="Amulet", raw=COSTLY, fields=[])
    search.settle()
    search.settle()  # (the time ledger reads the installed line a round behind)
    plan = a.orb_plan
    stats = build.call("stats", fields=["ManaPerSecondCost", "ManaRegenRecovery", "Speed", "TotalDPS"])
    print("PROBE plan (costly)", {k: plan[k] for k in ("play", "bolts", "casts", "dps", "cost")}, stats)
    print("PROBE note", next(n for n in a.active if n.get("label") == LABEL))
    assert plan["play"] in ("cycle", "recast") and plan["cost"] < 1
    line = next(m for m in a.mods if m.get("tag") == models.ORB_MAIN_TAG)
    assert line["value"] == pytest.approx(100 * (plan["dps"] - 1), abs=0.01)
    assert build.main_cost_share == pytest.approx(plan["cost"])
    main = build.call("groups")["mainSocketGroup"]
    assert "set rate" in (a.main_free(main, models.ORB_OF_STORMS) or "")


def test_a_pressed_side_spell_feeds_the_main_orbs_bolts(engine):
    search = _orb(engine)
    build, a = search.build, search.assumptions
    build.call("equip", slot="Amulet", raw=COSTLY, fields=[])
    search.settle()
    before = dict(a.orb_plan)
    build.call("setGroup", gems=[{"name": "Frost Bomb", "level": 20}], fullDPS=True)
    search.settle()
    plan = a.orb_plan
    note = next(n for n in a.active if n.get("label") == LABEL)
    print("PROBE before", {k: before[k] for k in ("play", "bolts", "casts")}, "after",
          {k: plan[k] for k in ("play", "bolts", "casts")}, note["basis"][:600])
    assert "Frost Bomb" in note["basis"]
    assert plan["bolts"] >= before["bolts"]
