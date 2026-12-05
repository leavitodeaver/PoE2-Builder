"""RAMP13 (coverage, GEM66's gem-stat "behaviour" slice shared): each stat the RAMP13 entries close is covered for its
skills, and each model-read stat moves its reader's number. Engine-free (the bridge half: test_engine_ramp13.py)."""
import pytest

from builder.ledger import coverage
from builder.search import models

BATCH1 = [
    ("lightning_storm_max_number_of_storms", "Thunderstorm", "model"),
    ("solar_orb_base_maximum_number_of_orbs", "Solar Orb", "model"),
    ("ritual_of_power_maximum_number_of_rituals", "Profane Ritual", "model"),
    ("number_of_allowed_firewalls", "Flame Wall", "model"),
    ("toxic_pustule_burst_1%_more_damage_per_x_stored_poison", "Toxic Growth", "model"),
    ("toxic_pustule_burst_1%_more_damage_per_x_stored_poison", "Poison Spores", "model"),
    ("toxic_pustule_burst_1%_more_damage_per_x_stored_poison", "Toxic Domain", "model"),
]


@pytest.mark.parametrize("stat, skill, status", BATCH1)
def test_ramp13_batch1_covered(stat, skill, status):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and got[0] == status and "ramp13" in got[1], got


def test_a_limit_moves_the_chosen_presses():
    """models.duration_press_rate reads the bridge's instanceLimit (now Thunderstorm's / Solar Orb's / Profane Ritual's /
    Flame Wall's Limit stat too): the chosen presses count up to Limit / duration."""
    storm = {"name": "Thunderstorm", "duration": 12.0, "speed": 1.5}
    one = models.duration_press_rate({**storm, "instanceLimit": 1}, 0.5)[0]
    two = models.duration_press_rate({**storm, "instanceLimit": 2}, 0.5)[0]
    walls = models.duration_press_rate({**storm, "name": "Flame Wall", "duration": 6.0, "instanceLimit": 3}, 2.0)[0]
    assert two == pytest.approx(2 / 12.0) and walls == pytest.approx(3 / 6.0)
    assert one == pytest.approx(0.5)  # (one instance: MECHB74's on-use presses, not a Limit cap)


def test_the_stored_poison_per_percent_moves_the_burst():
    """models.pustule_stored reads toxic_pustule_burst_1%_more_damage_per_x_stored_poison (bridge storedPoisonPerPercent)."""
    low = models.pustule_stored([{"storedPoisonPerPercent": 969, "storedPoisonMaxMore": 300}], 10.0, 15.0)[0]
    high = models.pustule_stored([{"storedPoisonPerPercent": 2, "storedPoisonMaxMore": 300}], 10.0, 15.0)[0]
    assert low == pytest.approx(150 / 969) and high == pytest.approx(75.0)
