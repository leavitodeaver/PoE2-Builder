"""REQ1 (real PoB): the item rarity floor's reading, bridge.setItemRarity's ItemRarityIncrease.
- Every LootRarity source PoB applies counts: two rarity items sum (= PoB's own EffectiveLootRarityMod).
- Gravebind's "Your other Modifiers to Rarity of Items found do not apply" (PoB leaves it unparsed and keeps the other
  sources, an OVERCOUNT): only Gravebind's own rarity counts, in the committed build AND in a gear what-if (the trial's
  own items are read).
- "You cannot increase the Rarity of Items found" (unparsed in PoB): no increase counts.
- A floor's result row on a real build: met / short by how much."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData

FIELDS = ["ItemRarityIncrease", "ItemRarityExclusive", "ItemRarityBlocked", "EffectiveLootRarityMod"]
RING = "Rarity: Rare\nProbe Loop\nGold Ring\nImplicits: 0\n30% increased Rarity of Items found\n"
AMULET = "Rarity: Rare\nProbe Charm\nGold Amulet\nImplicits: 0\n25% increased Rarity of Items found\n"
BLOCK = "Rarity: Rare\nProbe Belt\nRawhide Belt\nImplicits: 0\nYou cannot increase the Rarity of Items found\n"


def unique(name: str) -> str:
    return next(u["raw"] for u in GameData().uniques if u["name"] == name)


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    engine = PobEngine()
    try:
        yield engine
    finally:
        engine.close()
        if enabled:
            faulthandler.enable()


def build(engine, items: dict[str, str]) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    for slot, raw in items.items():
        engine.call("equip", slot=slot, fields=[], raw=raw)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    return engine.call("stats", fields=FIELDS)


def test_every_source_sums_as_pob_applies_it(engine):
    stats = build(engine, {"Ring 1": RING, "Amulet": AMULET})
    assert stats["ItemRarityIncrease"] == pytest.approx(55.0)
    assert stats["ItemRarityIncrease"] == pytest.approx((stats["EffectiveLootRarityMod"] - 1) * 100)
    assert stats["ItemRarityExclusive"] == 0 and stats["ItemRarityBlocked"] == 0


def test_gravebind_counts_only_its_own_rarity(engine):
    gloves = unique("Gravebind")
    alone = build(engine, {"Gloves": gloves})["ItemRarityIncrease"]
    assert alone > 0
    stats = build(engine, {"Gloves": gloves, "Ring 1": RING, "Amulet": AMULET})
    assert stats["ItemRarityExclusive"] == 1
    assert stats["ItemRarityIncrease"] == pytest.approx(alone)
    # (PoB's own total keeps the ring and the amulet: the overcount this corrects)
    assert (stats["EffectiveLootRarityMod"] - 1) * 100 == pytest.approx(alone + 55.0)
    # a gear what-if reads its trial's own items: Gravebind tried in the gloves of the ring + amulet build
    build(engine, {"Ring 1": RING, "Amulet": AMULET})
    trial = engine.call("itemDeltas", cases=[{"slot": "Gloves", "raw": gloves}], fields=FIELDS)["results"][0]
    trial = trial.get("stats", trial)
    assert trial["ItemRarityIncrease"] == pytest.approx(alone)
    back = engine.call("stats", fields=FIELDS)
    assert back["ItemRarityIncrease"] == pytest.approx(55.0)


def test_cannot_increase_rarity_reads_no_increase(engine):
    stats = build(engine, {"Ring 1": RING, "Belt": BLOCK})
    assert stats["ItemRarityBlocked"] == 1 and stats["ItemRarityIncrease"] == 0


def test_the_floor_row_on_a_real_build(engine):
    from builder.request.constraints import RARITY_LABEL, compile_request
    from builder.request.schema import BuildRequest

    build(engine, {"Ring 1": RING, "Amulet": AMULET})
    from builder.request.constraints import FACT_FIELDS

    facts = engine.call("facts", fields=FACT_FIELDS)
    data = GameData()
    for floor, ok, delivered in ((50, True, "55"), (80, False, "55 (short by 25)")):
        compiled = compile_request(BuildRequest(main_skill="Spark", level=90, floors={"item_rarity": floor}), data)
        row = next(r for r in compiled.check(facts) if r.label == RARITY_LABEL)
        assert (row.ok, row.delivered) == (ok, delivered)
