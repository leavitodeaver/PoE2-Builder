"""R10 GEM10 (13 Dec 2026): 1.0's Ethereal Knives. Its Standard set's knives fly in an even 60-degree fan (the 1.0
data's total_projectile_spread_angle_override): how many reach a boss depends on the build's distance (builder/preview/
knives.py fan_hits), not every knife; its Stealth set's knives never hit (conditions.NO_HIT_STAT_SETS). Pure: no PoB."""
from __future__ import annotations

import math
from pathlib import Path

import pytest

from builder.preview import knives
from builder.search import conditions, models

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27353744"


def test_an_even_fan_lands_the_knives_whose_angle_is_within_the_boss():
    # 15 knives over 60 degrees: a 4.29-degree gap. A 0.3 m boss from 5 m spans asin(0.06) = 3.44 degrees either side.
    half, gap = math.degrees(math.asin(0.3 / 5)), 60 / 14
    assert knives.fan_hits(15, 60, 0.3, 5, offset=0.0) == 1  # (the centre knife only)
    assert knives.fan_hits(15, 60, 0.3, 5) == pytest.approx(2 * half / gap)  # (expected over the aim: 1.60)
    assert knives.fan_hits(15, 60, 1.0, 1.0) == 15  # (standing inside its radius: every knife)
    assert knives.fan_hits(15, 60, 3.0, 3.1) == pytest.approx(15)  # (the boss wider than the fan: every knife)
    assert knives.fan_hits(20, 60, 0.3, 5, offset=0.0) == 2  # (an even count straddles the centre)
    # the expected count never exceeds the knives and grows as the build stands closer
    near = [knives.fan_hits(15, 60, 0.5, d) for d in (6, 4, 2, 1)]
    assert near == sorted(near) and near[-1] <= 15
    assert knives.fan_hits(1, 60, 0.3, 5) == 1 and knives.fan_hits(12, 0, 0.3, 5) == 12


@pytest.fixture
def overlay(monkeypatch):
    if not (OVERLAY / "Data" / "Skills" / "act_dex.lua").is_file():
        pytest.skip("no 1.0 overlay here")
    monkeypatch.setenv("POE2_POB_DATA", "1.0")
    monkeypatch.setenv("POE2_POB_DATA_DIR", str(OVERLAY))


def test_the_fan_angle_is_read_from_the_data_in_use(overlay, monkeypatch):
    assert knives.fan_angles("Ethereal Knives") == {"Standard": 60.0, "Stealth": 20.0}
    monkeypatch.setenv("POE2_POB_DATA_DIR", "off")
    assert knives.fan_angles("Ethereal Knives") == {}  # (the vendored 0.5 PoB: no such skill)


class _Build:
    def __init__(self, metres: float):
        self.metres = metres

    def call(self, name, **_):
        assert name == "getConfig"
        return {"input": {"enemyDistance": self.metres * 10}}


def _main(stat_set="Standard"):
    return models.Skill(name="Ethereal Knives", stat_set=stat_set)


def test_the_knife_model_counts_the_fan_at_the_builds_distance(overlay):
    stats = {"ProjectileCount": 15, "OffHand.AverageHit": 0}
    radius = models.number(__import__("builder.search.bosses", fromlist=["x"]).hit_radius(stats)[0])
    far_mods, far_notes = knives.knife_model(_Build(5.0), _main(), dict(stats))
    near_mods, near_notes = knives.knife_model(_Build(radius), _main(), dict(stats))
    expected_far = knives.fan_hits(15, 60, radius, 5.0)
    if expected_far > 1:
        assert far_mods[0]["value"] == pytest.approx(100 * (expected_far - 1), abs=0.01)
        assert far_mods[0][models.HIT_CUT_PER_USE] == pytest.approx(expected_far, abs=0.01)
    else:
        assert far_mods == []
    assert "60-degree fan" in far_notes[0]["basis"] and "from 5 m" in far_notes[0]["basis"]
    assert near_mods[0]["value"] == pytest.approx(1400)  # (inside the boss's radius: all 15)
    assert far_notes[0]["confidence"] == "MEDIUM-LOW"
    # two daggers: 35% more knives, rounded down, over the same 60 degrees
    dual_mods, dual_notes = knives.knife_model(_Build(radius), _main(), {"ProjectileCount": 15, "OffHand.AverageHit": 5})
    assert dual_mods[0]["value"] == pytest.approx(1900) and "x1.35 dual wielding" in dual_notes[0]["basis"]


def test_the_knife_model_reads_the_stealth_angle_on_the_stealth_set(overlay):
    stats = {"ProjectileCount": 15, "OffHand.AverageHit": 0}
    _, notes = knives.knife_model(_Build(5.0), _main("Stealth"), dict(stats))
    assert "20-degree fan" in notes[0]["basis"]


def test_the_stealth_set_is_never_scored_as_hits():
    assert conditions.NO_HIT_STAT_SETS["Stealth"] == {"Ethereal Knives"}

    class _Conditions:
        active: dict = {}

        class build:
            @staticmethod
            def main_group():
                return {"skills": [{"name": "Ethereal Knives", "statSets": ["Standard", "Stealth"]}]}

    assert conditions.Conditions.allows(_Conditions(), "Stealth") is False
    assert conditions.Conditions.allows(_Conditions(), "Standard") is True
