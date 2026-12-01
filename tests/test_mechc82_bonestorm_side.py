"""(MECHC82; GEM55's find) A side Bonestorm is held to its spikes, a spike a cast time (conditions.STAGE_CAST_STATS'
note), not one use time of PoB's one-spike row. Pure: no PoB."""
import pytest

from builder.search import conditions

LEVEL = {"base_number_of_allowed_bone_storm_projectiles": 20, "base_minimum_channel_time_ms": 300}


def test_a_side_bonestorm_is_held_to_its_spikes():
    row = {"speed": 1 / 0.3, "castTime": 0.125, "speedMod": 1.25}
    held, how, conf = conditions.side_channel_hold("Bonestorm", row, LEVEL)
    assert held == pytest.approx(20 * 0.125 / 1.25) and "20 spikes" in how and conf == "MEDIUM"
    # never under the minimum channel
    assert conditions.side_channel_hold("Bonestorm", row, {**LEVEL, "base_number_of_allowed_bone_storm_projectiles": 2}
                                        )[0] == pytest.approx(0.3)
    # no cast time read: the stage-a-use-time reading as before
    assert conditions.side_channel_hold("Bonestorm", {"speed": 4.0}, LEVEL)[0] == pytest.approx(20 * 0.25)
    # other stage skills unchanged
    assert conditions.side_channel_hold("Flameblast", {"speed": 2.0, "castTime": 0.25},
                                        {"flameblast_maximum_stages": 10})[0] == pytest.approx(5.0)
