"""MECHC74: a Glory skill as the main skill gains nothing from its own hits, only from what the build's other sources do
(models.GLORY_OWN_SELF; MECH120's Boyfist: Hammer of the Gods' Speed cut to 0 settle by settle)."""
import math

import pytest

from builder.search import models

STUN = {"HeavyStunBuildupAvg": 10.0, "Speed": 2.0, "HitChance": 100, "PhysicalHitAverage": 1000, "CritChance": 0}
HAMMER = models.Skill(name="Hammer of the Gods", group=1, attack=True)
PRIMED = {"_primed_stun": (0.5, "Boneshatter 0.500 uses/s (Crushing Blows)")}


def test_a_glory_main_skill_is_not_paid_by_the_heavy_stuns_it_lands_itself():
    alone, how = models.glory_plan(["Hammer of the Gods"], STUN, HAMMER, texts=[])
    assert "Hammer of the Gods" not in alone and "never" in how
    others = {"HeavyStun": 0.05, "how": "another group"}  # (5% of the bar a second from another group)
    fed, how = models.glory_plan(["Hammer of the Gods"], {**STUN, "_buildup_others": others}, HAMMER, texts=[])
    assert fed["Hammer of the Gods"][0] > 0 and "its own hits never feed it" in how
    # a side skill's Crushing Blows land the stuns its hits Prime the boss for (Boyfist's Boneshatter): credited
    primed, _ = models.glory_plan(["Hammer of the Gods"], {**STUN, **PRIMED}, HAMMER, texts=[])
    assert primed["Hammer of the Gods"][0] > 0
    # another main skill's Heavy Stuns still feed a side Hammer of the Gods in full
    side, _ = models.glory_plan(["Hammer of the Gods"], {**STUN, **PRIMED},
                                models.Skill(name="Boneshatter", group=2, attack=True), texts=[])
    assert side["Hammer of the Gods"][0] > primed["Hammer of the Gods"][0]


def test_the_share_of_stuns_the_other_sources_land():
    assert models.stun_landed_by_others(STUN) == 0.0
    assert models.stun_landed_by_others({**STUN, "Speed": 0.0, "_buildup_others": {"HeavyStun": 0.1}}) == 1.0
    half = models.stun_landed_by_others({**STUN, "_buildup_others": {"HeavyStun": 0.2}})  # (own 10% x 2/s = 0.2)
    assert half == pytest.approx(0.5)
    with_side = models.stun_landed_by_others({**STUN, **PRIMED})
    window = 0.3 / (0.2 * models.bosses.threshold_scale(STUN))
    assert with_side == pytest.approx(1 - math.exp(-0.5 * window))


def test_its_uses_are_solved_with_the_stuns_they_make():
    """uses_at(u) = 0.2 + 0.5 u: the fixed point 0.4 from a cap of 2; a skill that pays less than it uses: 0."""
    assert models.glory_main_fixed_point(lambda u: 0.2 + 0.5 * u, 2.0) == pytest.approx(0.4, rel=1e-2)
    assert models.glory_main_fixed_point(lambda u: 0.5 * u, 2.0) == pytest.approx(0.0, abs=1e-6)
    assert models.glory_main_fixed_point(lambda u: 5.0, 2.0) == 2.0
