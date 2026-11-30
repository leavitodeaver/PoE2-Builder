"""MECHC81 (R74-8's check of Azmeri Brew's Mana): a flask that "Cannot be Used manually" recovers only at its trigger's
rate in flasks.recovery_per_second, as uses_per_second already caps it (an OVERCOUNT before)."""
from dataclasses import replace

import pytest

from builder.search import flasks

RAW = ("Opportunity\nUltimate Life Flask\nCannot be Used manually\n"
       "Used when you release a skill with Perfect Timing")
INFO = {"kind": "Flask", "lifeTotal": 1000.0, "duration": 4.0, "chargesMax": 60, "chargesUsed": 5}


def test_no_perfect_timing_skill_recovers_nothing():
    gain = replace(flasks.Charges(), life_flask=5.0, fight=60.0, life_degen=1.0)
    assert flasks.recovery_per_second(INFO, gain, "Life", RAW, own=True) == 0.0
    assert flasks.recovery_per_second(INFO, gain, "Life", RAW.replace("Cannot be Used manually\n", ""), own=True) > 0


def test_capped_at_the_trigger_rate():
    gain = replace(flasks.Charges(), life_flask=5.0, fight=60.0, life_degen=1.0, perfect_main_rate=0.1)
    capped = flasks.recovery_per_second(INFO, gain, "Life", RAW, own=True)
    free = flasks.recovery_per_second(INFO, gain, "Life", RAW.replace("Cannot be Used manually\n", ""), own=True)
    assert 0 < capped < free
    assert capped == pytest.approx(1000.0 * 0.1, rel=1e-6)
