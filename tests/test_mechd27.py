"""MECHD27: UNVERIFIED notes settled (pure tests)."""
import math

import pytest

from builder.search import conditions, fight_ramp, models


def test_expiring_minions_are_deaths_for_minion_dies_lines():
    # (KeywordPopups MinionDeath: minions whose durations expire are considered to have died)
    stats = {"_minion_deaths": (0.0, "none Killed"), "_minion_expiries": (0.5, "Wardbound 0.5/s")}
    up, how = conditions._minion_death_uptime(stats, 1.0, 4.0)
    want = fight_ramp.window_share([fight_ramp.Events(0.5, True)], 4.0)
    assert up == pytest.approx(want) and up > 0 and "expiring" in how
    # with none expiring: unchanged (no Killed deaths: 0)
    assert conditions._minion_death_uptime({"_minion_deaths": (0.0, "")}, 1.0, 4.0)[0] == 0.0
    # the "died Recently" box and the ramp's events read them too
    assert conditions._minion_died_recently([], stats)[0] > 0
    boss, mine, _ = conditions.minion_recent_events([], stats)
    assert not boss and mine and mine[0].rate == pytest.approx(0.5)


def test_expiries_add_to_killed_deaths_independently():
    killed = {"_minion_deaths": (0.1, "Sacrifice"), "_minion_death_own_share": (1.0, "")}
    both = {**killed, "_minion_expiries": (0.2, "temporary")}
    k, _ = conditions._minion_death_uptime(killed, 1.0, 4.0)
    b, how = conditions._minion_death_uptime(both, 1.0, 4.0)
    e = fight_ramp.window_share([fight_ramp.Events(0.2, True)], 4.0)
    assert b == pytest.approx(1 - (1 - k) * (1 - e)) and "Killed ones alone" in how


def test_living_lightning_dispersal_is_no_minion_death():
    # (RESEARCH34 R34-4: dispersal is neither expiry nor despawn, MEDIUM-LOW)
    ll = models.Skill(models.LIVING_LIGHTNING, group=2, triggered=True, minion={"duration": 6.0})
    other = models.Skill("Some Temporary Minion", group=3, triggered=True, minion={"duration": 6.0})
    total, how = models.minion_died_rate([ll, other], None, {}, {}, 0.0,
                                         {models.LIVING_LIGHTNING: 2.0, "Some Temporary Minion": 0.25})
    assert total == pytest.approx(0.25) and "R34-4" in how


def test_shattering_palm_every_other_strike_past_the_threshold():
    palm = [{"label": "Melee", "AverageDamage": 30000.0, "Speed": 1.0}]
    blast = [{"label": "Explosion", "AverageDamage": 10000.0, "Speed": 1.0}]
    mods, notes = models.shattering_palm_model("Shattering Palm", palm, blast, 12788.0)
    assert mods[0]["value"] == pytest.approx(100 * ((30000.0 + 10000.0 / 2) / 30000.0 - 1), abs=0.01)
    # below the threshold: one coating Strike, then threshold / hit Strikes
    mods, _ = models.shattering_palm_model("Shattering Palm", [{**palm[0], "AverageDamage": 1000.0}], blast, 12000.0)
    assert mods[0]["value"] == pytest.approx(100 * ((1000.0 + 10000.0 / 13) / 1000.0 - 1), abs=0.01)
