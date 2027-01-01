"""U504: a gas cloud's Necrotic Poison takes no place under your Poison limit, and one gas cloud's Poison acts at a time
(KeywordPopups NecroticPoison, game 27643583; 1.0.0.md 552 / 553) (pure: no PoB engine)."""
import pytest

from builder.search import models

CLOUD = {"PoisonDPS": 9000.0, "PoisonStackPotential": 0.9, "PoisonStacksMax": 1, "PoisonDuration": 2.0, "Duration": 8.0}
IMPACT = {"AverageDamage": 600.0, "Cooldown": 6.0, "CastRate": 1.0}


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


def _value(mods, name):
    return next(m["value"] for m in mods if m["name"] == name) / 100


def _pool(added: dict, base=(0.0, 0.0, "none"), limit=1.0, extra=()):
    """The pools after the model: `added` {source: (one Poison's DPS, held)}, each added whole."""
    mods = [models.added_input(n, one * held) for n, (one, held) in added.items()]
    notes = [{"poison_pool": ("Added" + n, one, held)} for n, (one, held) in added.items()] + list(extra)
    out, rows = models.poison_pool_model(mods, notes, base, limit)
    return {n: _value(out, "Added" + n) for n in added}, rows


@pytest.mark.parametrize("source", ["GasArrowCloud", "SniperGasArrow", "GasGrenadeCloud", "GasCloud10"])
def test_every_gas_cloud_is_outside_your_limit(source, monkeypatch):
    """A headline Poison of 100 at the limit of 1 takes nothing off a cloud's 40; under the 0.5 rules it takes it all."""
    left, rows = _pool({source: (40.0, 1.0)}, (100.0, 1.0, "the main skill's own Poison"))
    assert left[source] == pytest.approx(40.0) and rows == []
    monkeypatch.setenv("POE2_RULES", "0.5")
    monkeypatch.setattr(models, "NECROTIC_CLOUDS", False)
    assert _pool({source: (40.0, 1.0)}, (100.0, 1.0, "the main skill's own Poison"))[0][source] == pytest.approx(0.0)


def test_two_kinds_of_cloud_give_one_poison():
    """The strongest whole; the next only while the first is gone (60% held: 40% of the weaker's own)."""
    left, rows = _pool({"GasGrenadeCloud": (100.0, 0.6), "SniperGasArrow": (50.0, 1.0)})
    assert left["GasGrenadeCloud"] == pytest.approx(60.0) and left["SniperGasArrow"] == pytest.approx(20.0)
    assert len(rows) == 1 and rows[0]["value"] == "-30.0 DPS" and "single Necrotic Poison" in rows[0]["basis"]


def test_the_snipers_hits_stay_when_its_clouds_poison_gives_way():
    """The Sniper's added line holds its arrow's hits too: only the Poison in it is taken."""
    mods = [models.added_input("SniperGasArrow", 500.0), models.added_input("GasArrowCloud", 100.0)]
    notes = [{"poison_pool": ("AddedSniperGasArrow", 50.0, 1.0)}, {"poison_pool": ("AddedGasArrowCloud", 100.0, 1.0)}]
    out, _ = models.poison_pool_model(mods, notes, (0.0, 0.0, "none"), 1.0)
    assert _value(out, "AddedSniperGasArrow") == pytest.approx(450.0) and _value(out, "AddedGasArrowCloud") == 100.0


def test_a_main_whose_scored_set_is_its_cloud_is_a_cloud_too():
    """The headline's own Poison is then the gas cloud's: it takes the one cloud place, and none under your limit."""
    mark = {"poison_pool": ("AddedGasArrowCloud", 80.0, 0.0), "cloud_scored": True}
    base = (80.0, 1.0, "the main skill's own Poison")
    left, _ = _pool({"SniperGasArrow": (50.0, 1.0), "BlockPoison": (30.0, 1.0)}, base, extra=[mark])
    assert left["SniperGasArrow"] == pytest.approx(0.0) and left["BlockPoison"] == pytest.approx(30.0)
    # a stronger Sniper's cloud adds what it beats the headline's by
    left, _ = _pool({"SniperGasArrow": (120.0, 1.0)}, base, extra=[mark])
    assert left["SniperGasArrow"] == pytest.approx(40.0)
    # PoB's Best Poison from another skill isn't the main's cloud
    left, _ = _pool({"SniperGasArrow": (50.0, 1.0)}, (80.0, 1.0, "PoB's Best Poison DPS from Spark, taken as one Poison"),
                    extra=[mark])
    assert left["SniperGasArrow"] == pytest.approx(50.0)


def test_a_regular_source_beside_a_cloud_still_meets_the_limit():
    left, rows = _pool({"GasGrenadeCloud": (40.0, 1.0), "BlockPoison": (30.0, 1.0)}, (100.0, 1.0, "main"))
    assert left == {"GasGrenadeCloud": pytest.approx(40.0), "BlockPoison": pytest.approx(0.0)}
    assert len(rows) == 1 and "Block Poison" in rows[0]["basis"]


def test_the_snipers_cloud_is_not_cut_by_your_own_poison(monkeypatch):
    args = (IMPACT, CLOUD, {}, 0.0, "", False, 0.0, 0.0, 0.0)
    alone, beside = models.sniper_gas_arrow_model(*args), models.sniper_gas_arrow_model(*args, 10 ** 6)
    assert alone[0] > 0 and beside[0] == pytest.approx(alone[0]) and "SHARED" not in beside[2][0]["basis"]
    assert "outside your Poison limit" in beside[2][0]["basis"]
    monkeypatch.setattr(models, "NECROTIC_CLOUDS", False)
    assert models.sniper_gas_arrow_model(*args, 10 ** 6)[0] < alone[0]


def test_the_snipers_clouds_hold_one_necrotic_poison_as_the_players():
    """Held while the boss is inside and its own duration after, at most one whatever the Sniper's limit."""
    one = 9000.0 / 0.9
    dps, held, each = models.sniper_cloud_poison(CLOUD, 8.0, 20.0)
    assert held == pytest.approx((8.0 + 2.0) / 20.0) and each == pytest.approx(one) and dps == pytest.approx(one / 2)
    raised = {**CLOUD, "PoisonStacksMax": 4, "PoisonStackPotential": 0.25}
    assert models.sniper_cloud_poison(raised, 8.0, 2.0)[1] == 1.0
    assert models.cloud_reading_row({**CLOUD, "PoisonDuration": 3.0}, 8.0, 20.0) == ""
