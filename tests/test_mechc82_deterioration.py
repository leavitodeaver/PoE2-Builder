"""(MECHC82) Deterioration: "Damaging Ailments Cannot Be inflicted on you while you already have one" on the boss's
Ignite on you (boss_hits.DETERIORATION's note). Pure: no PoB."""
import math

import pytest

from builder.search import boss_hits

LINE = "Damaging Ailments Cannot Be inflicted on you while you already have one"
BASE = {"enemySkillTime": 1.0, "Life": 4000.0, "AilmentThreshold": 2000.0, "FireTakenHit": 2000.0,
        "_boss": "Arbiter of Ash"}


def test_each_ignite_blocks_the_next_for_its_own_length():
    plain = boss_hits.boss_ailments_on_you(BASE)
    deter = boss_hits.boss_ailments_on_you(BASE, texts=[LINE])
    p = plain["ignited"]
    assert 0 < p < 1
    # the plain reading is 1 - e^(-x), x = rate x length; Deterioration's x / (1 + x)
    x = -math.log(1 - p)
    assert deter["ignited"] == pytest.approx(x / (1 + x))
    assert deter["ignited"] < p and deter["ignite"] < plain["ignite"]
    assert "Deterioration" in deter["notes"][0]["basis"] and f"without it: Ignited {p:.0%}" in deter["notes"][0]["basis"]
    assert boss_hits.boss_ailments_on_you(BASE, texts=["other"])["ignited"] == pytest.approx(p)
