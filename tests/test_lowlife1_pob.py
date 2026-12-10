"""LOWLIFE1 end to end through REAL PoB + our layer: the player's Low Life / Low Mana held all fight (lowlife.py).
Boots one PoB engine for the module. Each case equips a belt carrying the lines on the Spark test build and compares
PoB alone (the belt equipped, our assumptions not yet re-applied) with PoB + our layer (Assumptions.apply)."""

from __future__ import annotations

import faulthandler

import pytest

from builder.request.schema import BuildRequest, Choices, Floors
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons
from builder.search import lowlife

FIELDS = ["Life", "LifeUnreserved", "LowLifePercentage", "Mana", "ManaUnreserved", "Speed", "CombinedDPS",
          "PhysicalTotalHitPool", "PhysicalMaximumHitTaken"]
CAST = "35% increased Cast Speed when on Low Life"
TAKEN = "7% more damage taken while on Low Life"
COWARD_05 = "You are considered on Low Life while at 75% of maximum Life or below instead"
SERPENT_LIFE = "You count as on Low Life while at 35% of maximum Mana or below"
SERPENT_MANA = "You count as on Low Mana while at 35% of maximum Life or below"
DAMAGE = "40% increased Damage when on Low Life"  # (the Spark build is Mana-capped: Speed moves no DPS)
PEN = "Damage Penetrates 10% Lightning Resistance if on Low Mana"


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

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


@pytest.fixture
def search(engine):
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"],
                                        require=Choices(skills=["Mana Tempest"])))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    s = Search(engine, None, payload, skeleton.as_dict(), 0)
    s.setup(quests=False)
    return s


def belt(search, *lines) -> dict:
    raw = "\n".join(["Rarity: Rare", "Lowlife Test", "Utility Belt", "+200 to maximum Life", *lines])
    search.build.call("equip", slot="Belt", raw=raw, fields=[])
    return search.build.call("stats", fields=FIELDS)


def settle(search) -> dict:
    for _ in range(4):
        if not search.assumptions.apply():
            break
    return search.build.call("stats", fields=FIELDS)


def test_reserved_life_counts_payoff_downside_and_smaller_pool(search):
    base = settle(search) if belt(search, CAST, TAKEN) else None
    held = belt(search, "Reserves 66% of Life", CAST, TAKEN)
    assert held["LifeUnreserved"] <= 0.35 * held["Life"] + 1
    assert held["Speed"] == pytest.approx(base["Speed"] * 1.35, rel=0.05)  # (PoB's own reserved-pool rule)
    assert held["PhysicalTotalHitPool"] < base["PhysicalTotalHitPool"]
    assert held["PhysicalMaximumHitTaken"] < base["PhysicalMaximumHitTaken"]
    after = settle(search)
    assert after["Speed"] == pytest.approx(held["Speed"], rel=1e-3)  # (our layer adds nothing twice)


def test_instead_plus_cross_pool_no_longer_sums_to_always(search):
    base = settle(search) if belt(search, CAST) else None
    pob = belt(search, COWARD_05, SERPENT_LIFE, CAST)
    assert pob["LowLifePercentage"] == pytest.approx(110)  # (PoB: 0.75 + 0.35)
    assert pob["Speed"] > base["Speed"] * 1.2  # Low Life at full Life: the OVERCOUNT
    fixed = settle(search)
    assert fixed["LowLifePercentage"] == pytest.approx(75)
    assert fixed["Speed"] == pytest.approx(base["Speed"], rel=0.02)


def test_plain_count_as_line_counts_without_capping_the_pool(search):
    base = settle(search) if belt(search, CAST) else None
    pob = belt(search, "You count as on Low Life", CAST)
    assert pob["Speed"] == pytest.approx(base["Speed"], rel=0.02)  # (PoB reads the line as nothing)
    ours = settle(search)
    assert ours["Speed"] == pytest.approx(base["Speed"] * 1.35, rel=0.05)
    assert ours["PhysicalTotalHitPool"] == pytest.approx(base["PhysicalTotalHitPool"], rel=0.02)


def test_serpents_lesson_low_mana_on_a_reserved_life_build(search):
    belt(search, "Reserves 66% of Life", PEN)
    base = settle(search)
    pob = belt(search, "Reserves 66% of Life", SERPENT_MANA, PEN)
    assert pob["CombinedDPS"] == pytest.approx(base["CombinedDPS"], rel=0.01)  # (the Low Mana side missed)
    ours = settle(search)
    assert ours["CombinedDPS"] > base["CombinedDPS"] * 1.02


def test_guide_shows_low_life_with_and_without(search, monkeypatch):
    from builder.search import play_guide

    monkeypatch.setattr(play_guide, "whatifs_on", lambda: True)
    belt(search, DAMAGE)
    settle(search)
    rows = {r["var"]: r for r in play_guide.guide(search)}
    row = rows.get("conditionLowLife")
    assert row and not row["counted"] and row["dps_with"] > row["dps_without"] * 1.1, rows
    assert "conditionLowMana" not in rows  # (no line reads Low Mana: no trial)
    belt(search, "Reserves 66% of Life", DAMAGE)
    settle(search)
    assert "conditionLowLife" not in {r["var"] for r in play_guide.guide(search)}  # (held already: no row)


def test_beidat_reserve_33_in_pob_and_its_whatifs(engine):
    """1.0.0 line 761 through the bridge's node patch: two Beidat notables reserve 66% (PoB's tree: 25% each), in a
    what-if too, so PoB's own rule puts the build on Low Life."""
    payload = make_payload(BuildRequest(main_skill="Detonate Dead", ascendancies=["Infernalist"], level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Detonate Dead"])[0][0]
    s = Search(engine, None, payload, skeleton.as_dict(), 0)
    s.setup(quests=False)
    ids = [i for i, n in s.ctx.nodes.items() if n.get("name") in ("Beidat's Gaze", "Beidat's Will")]
    assert len(ids) == 2
    fields = ["Life", "LifeUnreserved"]
    held = {p["id"] for p in s.build.call("facts", fields=[])["passives"]}
    s.build.allocate(remove=[i for i in ids if i in held])
    whatif = s.build.call("nodeDeltas", cases=[{"add": ids, "addPaths": True}], fields=fields)["results"][0]
    assert whatif["LifeUnreserved"] == pytest.approx(0.34 * whatif["Life"], abs=2)
    s.build.allocate(add=ids)
    stats = s.build.call("stats", fields=fields)
    assert stats["LifeUnreserved"] == pytest.approx(0.34 * stats["Life"], abs=2)


@pytest.mark.xfail(strict=False, reason="TRAIN 175 (FOR LOWLIFE1): on the merged train tree the bundle trial keeps "
                   "nothing (score -31.07 unchanged, POE2T18805); POE2_SEARCH_LOWLIFE_BUNDLE is OFF by default")
def test_bundle_round_pursues_low_life_on_an_infernalist(engine, monkeypatch):
    """LOWLIFE1's bundle (POE2_SEARCH_LOWLIFE_BUNDLE): with a big Low Life payoff on the belt and Life not reserved, one
    round takes the Beidat pair (1.0: 66% reserved) and holds Low Life all fight, or leaves the build as it was."""
    from builder import clock
    from builder.search import lowlife_bundle

    monkeypatch.setattr(lowlife_bundle, "BUNDLE", True)
    payload = make_payload(BuildRequest(main_skill="Fireball", ascendancies=["Infernalist"], level=90,
                                        floors=Floors(resists={}, movement_speed=None, survive_boss_hits=False)))  # (DPS alone: the floors are the defence cost, measured by the gate pair)
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    s = Search(engine, None, payload, skeleton.as_dict(), 0)
    s.setup(quests=False)
    ids = [i for i, n in s.ctx.nodes.items() if n.get("name") in lowlife.BEIDAT_NODES]
    held = {p["id"] for p in s.build.call("facts", fields=[])["passives"]}
    s.build.allocate(remove=[i for i in ids if i in held])
    raw = "\n".join(["Rarity: Rare", "Lowlife Test", "Utility Belt", "+200 to maximum Life",
                     "100% increased Damage when on Low Life"])
    s.build.call("equip", slot="Belt", raw=raw, fields=[])
    settle(s)
    before = s.build.score
    assert not lowlife_bundle.held(s.build)
    kept = lowlife_bundle.bundle_round(s, clock.now() + 240)
    print("bundle kept:", kept, s.sources.kept, before, s.build.score)
    assert kept and lowlife_bundle.held(s.build) and s.build.score > before
    assert s.sources.kept[-1].startswith("Low Life all fight (LOWLIFE1 bundle)")
    assert not s.build.call("getConfig")["input"].get("conditionLowLife")
