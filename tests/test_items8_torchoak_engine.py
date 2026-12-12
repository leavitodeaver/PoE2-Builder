"""ITEMS8 (real PoB): Torchoak Step on a Shockwave Totem build: the totem Ignite and Fire Thorns notes and their added
DPS (models.torchoak_model through assumptions.torchoak; PoB alone reads neither line: BUILDTEST9 bt43 F19)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, ItemOption, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

OAK = ("Rarity: Unique\nTorchoak Step\nReefsteel Greaves\n18% increased Movement Speed\n70% increased Armour\n"
       "+20% to Fire Resistance\n25% increased Totem Placement speed\n"
       "Totems gain Fire Thorns damage equal to 90% of their maximum Life\n"
       "Your Totems Ignite Enemies within a radius of 2 metres as though dealing Base Fire Damage equal to 180% of "
       "their maximum Life\n")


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


def oak_notes(search) -> dict:
    return {n["label"]: n for n in search.assumptions.active if str(n.get("label", "")).startswith("Torchoak Step")}


def test_torchoak_totems_ignite_and_thorns(engine):
    payload = make_payload(BuildRequest(main_skill="Shockwave Totem", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Shockwave Totem"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    assert not oak_notes(search)
    build.call("equip", slot="Boots", raw=OAK, fields=[])
    build.equipped["Boots"] = ItemOption("Torchoak Step", "Reefsteel Greaves", "Boots", None, OAK, False, None,
                                         "found", 45)
    build.refresh()
    search.resolve()
    notes = oak_notes(search)
    print("NOTES", {k: (v.get("value"), v.get("basis")) for k, v in notes.items()})
    group = build.main_group()
    rows = build.call("useRates", indices=[group["index"]], actives=[1])["rates"]
    print("ROW", rows[0].get("name"), rows[0].get("totemLife"), rows[0].get("totemDuration"))
    ignite = next(v for k, v in notes.items() if "Ignite" in k)
    thorns = next(v for k, v in notes.items() if "Thorns" in k)
    life = rows[0]["totemLife"]
    assert life > 0 and f"{life:,.0f} Life" in ignite["basis"]
    assert f"{1.8 * life:,.0f} base Fire" in ignite["basis"]
    resist = build.call("getConfig")["input"].get("enemyFireResist") or 0
    assert f"= {0.2 * 1.8 * life * (1 - resist / 100):,.1f} DPS" in ignite["basis"]  # ungated, before the gate
    assert ignite["value"] >= 0 and "Flammability gate" in ignite["basis"]
    assert "Retaliates" in thorns["basis"]
    added = models.added_total(search.assumptions.mods) if hasattr(search.assumptions, "mods") else None
    print("ADDED", added)
