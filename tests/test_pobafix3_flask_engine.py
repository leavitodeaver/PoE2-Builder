"""POBAFIX3 on real PoB (POBA2D ranks 103 / 385 / 421, POBA3E's #966): the build's "reduced / less Flask Charges used"
(and "from Life / Mana Flasks") reach a Life / Mana flask's own uses, and "increased Life / Mana Flask Charges gained"
its charges (flasks.Charges.life_used_inc's note); PoB shows them in its item tooltip only."""
from __future__ import annotations

import faulthandler

import pytest

LINES = ["20% reduced Flask Charges used", "10% reduced Flask Charges used from Mana Flasks", "50% less Flask Charges used",
         "30% increased Life Flask Charges gained", "20% increased Mana Flask Charges gained"]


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


def test_the_flask_charge_lines_reach_the_flasks(engine):
    from test_engine_models import spark_with  # (tests/ is on sys.path under pytest)

    from builder.search import flasks

    build = spark_with(engine, []).build
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Plate Belt", "Item Level: 82", "Implicits: 1", "+160 to Armour",
                         *LINES])
    bare = build.call("chargeGain")
    build.call("equip", slot="Belt", raw=belt, fields=[])
    lined = build.call("chargeGain")
    print("FLASK CHARGES bare", {k: bare.get(k) for k in ("lifeChargesUsedInc", "lifeChargesUsedMore", "manaChargesUsedInc",
                                                          "manaChargesUsedMore", "lifeFlaskGainInc", "manaFlaskGainInc")},
          "lined", {k: lined.get(k) for k in ("lifeChargesUsedInc", "lifeChargesUsedMore", "manaChargesUsedInc",
                                              "manaChargesUsedMore", "lifeFlaskGainInc", "manaFlaskGainInc")})
    assert lined["lifeChargesUsedInc"] == pytest.approx(bare["lifeChargesUsedInc"] - 20)
    assert lined["manaChargesUsedInc"] == pytest.approx(bare["manaChargesUsedInc"] - 30)
    assert lined["lifeChargesUsedMore"] == pytest.approx(bare["lifeChargesUsedMore"] * 0.5)
    assert lined["manaChargesUsedMore"] == pytest.approx(bare["manaChargesUsedMore"] * 0.5)
    assert lined["lifeFlaskGainInc"] == pytest.approx(bare["lifeFlaskGainInc"] + 30)
    assert lined["manaFlaskGainInc"] == pytest.approx(bare["manaFlaskGainInc"] + 20)
    gain = flasks.Charges.from_bridge(lined)
    life = {"kind": "Flask", "pool": "Life", "chargesUsed": 10}
    assert flasks.charges_per_use(life, gain) == pytest.approx(
        10 * (1 + lined["lifeChargesUsedInc"] / 100) * lined["lifeChargesUsedMore"]
        * (1 - min(lined.get("flaskNotConsume") or 0, 100) / 100))
