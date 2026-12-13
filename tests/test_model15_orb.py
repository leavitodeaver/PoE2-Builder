"""MODEL15 (BUILDTEST9 F4, bt31): Orb of Storms as the MAIN skill from the build's own casts (models.orb_main_plan)."""
import pytest

from builder.search import models

# bt31's figures (POE2T16267): PoB's Speed 0.97 casts/s, 157.6 Mana/s at that Speed, 22.0 Mana/s income
ORB = {"index": 1, "name": "Orb of Storms", "speed": 0.97, "orbMaxHits": 6, "orbBoltFrequency": 4000, "duration": 12.0,
       "spell": True}


def test_bt31_mana_poor_recasts_just_after_a_timer_bolt():
    plan = models.orb_main_plan(ORB, 22.0, 157.6)
    # each cast 162.5 Mana; 22/s pays one every 7.39 s: recasting at 8 s (after the 8 s timer bolt) fires 3 bolts
    assert plan["play"] == "recast"
    assert plan["bolts"] == pytest.approx(3 / 8)
    assert plan["casts"] == pytest.approx(1 / 8)
    assert plan["cost"] == pytest.approx((1 / 8) / 0.97)
    assert plan["cost"] * 157.6 <= 22.0  # (the Mana pays it: the cap won't cut it)
    assert plan["dps"] == pytest.approx(0.375 / 0.97)
    assert plan["mods"][0]["tag"] == models.ORB_MAIN_TAG and plan["mods"][0]["skill"] == "Orb of Storms"
    assert plan["notes"][0]["confidence"] == "UNVERIFIED"  # (the recast bolt, R26-56 (b))
    # better than before: PoB's count held by the cap, 0.97 x 22 / 157.6 bolts a second
    assert plan["bolts"] > 0.97 * 22.0 / 157.6


def test_no_mana_left_plays_one_orb_a_life_on_its_timer():
    plan = models.orb_main_plan(ORB, 0.0, 157.6)
    assert plan["play"] == "cycle"
    # 3 timer bolts per 12 s Orb plus one cast (1 / Speed)
    assert plan["bolts"] == pytest.approx(3 / (12 + 1 / 0.97), rel=1e-3)
    assert plan["notes"][0]["confidence"] == "MEDIUM"


def test_a_feeder_spell_fires_the_bolts_one_orb_a_life():
    # Spark 0.3 casts/s near the Orb: 6 bolts an Orb at 0.3 + 0.25 a second, an Orb every 10.9 s + its cast
    life = 6 / (0.3 + 0.25)
    plan = models.orb_main_plan(ORB, 10.0, 157.6, {"Spark": 0.3}, (1.0, ""))
    assert plan["play"] == "cycle"  # (10 Mana/s pays no recast under its 12 s duration)
    assert plan["casts"] == pytest.approx(1 / (life + 1 / 0.97), rel=1e-3)
    assert plan["bolts"] == pytest.approx(6 * plan["casts"], rel=1e-6)
    alone = models.orb_main_plan(ORB, 10.0, 157.6)
    assert plan["bolts"] > alone["bolts"] * 1.5
    # standing out of the Orb's radius: the feeder's casts fire nothing
    away = models.orb_main_plan(ORB, 10.0, 157.6, {"Spark": 0.3}, (0.0, "far"))
    assert away["bolts"] == pytest.approx(alone["bolts"])


def test_mana_to_spare_recasts_with_the_feeder():
    # 60 Mana/s: recasting every 4 s fires 1 + 0.3 x 4 + 1 = 3.2 bolts an Orb (UNVERIFIED recast bolt), 0.8/s
    plan = models.orb_main_plan(ORB, 60.0, 157.6, {"Spark": 0.3}, (1.0, ""))
    assert plan["play"] == "recast"
    assert plan["bolts"] == pytest.approx(3.2 / 4)
    cycle = models.orb_main_plan(ORB, 10.0, 157.6, {"Spark": 0.3}, (1.0, ""))
    assert plan["bolts"] > cycle["bolts"]


def test_mana_rich_keeps_pobs_count():
    plan = models.orb_main_plan(ORB, 1000.0, 157.6)
    assert plan["play"] == "at will" and plan["dps"] == 1.0 and plan["cost"] == 1.0 and plan["mods"] == []


def test_no_speed_no_plan():
    assert models.orb_main_plan({**ORB, "speed": 0}, 22.0, 157.6) == {}
