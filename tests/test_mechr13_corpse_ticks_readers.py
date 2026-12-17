"""(MECHR13; MECHR12's named UNDERCOUNT) The 'Consumed a corpse Recently' box and its fight-ramp events count the
periodic corpse ticks (Briskwrap's; the Diadem's / Crypt Keeper's, ASSUMED LOW), not the corpse skills alone."""
import math

import pytest

from builder.search import conditions, fight_ramp, flasks, models

DIADEM = "Every 3 seconds, Consume a nearby Corpse to Recover 20% of maximum Life"
BRISK = "Consume a Corpse in your Presence every 3 seconds"


def _flow(texts, skills=(), supply=2.0):
    rows = [(n, u, 1.0) for n, u in skills]
    asked = sum(u for _, u in skills)
    tick = flasks.brisk_consumes(texts, supply, asked)
    others = [t for t in texts if flasks._brisk_every(t) is None]
    assumed = models.assumed_ticks(others, max(supply - asked, 0.0) - tick[0])
    return models.corpse_flow(rows, supply, supply, tick, "test", assumed)


def _box(stats):
    """(uptime, basis) of the box: _box's (on, basis, uptime), or the (0.0, basis) of no source."""
    got = conditions._corpse_consumed_recently([], stats)
    return (float(got[2]), got[1]) if len(got) == 3 else (float(got[0]), got[1])


def test_corpse_ticks_sum_briskwrap_and_the_assumed(monkeypatch):
    rate, how = models.corpse_ticks(_flow([BRISK, DIADEM]))
    assert rate == pytest.approx(2 / 3) and "Briskwrap" in how and "ASSUMED" in how
    monkeypatch.setattr(models, "CORPSE_TICKS_ASSUMED", False)
    assert models.corpse_ticks(_flow([BRISK, DIADEM]))[0] == pytest.approx(1 / 3)
    assert models.corpse_ticks(None) == (0.0, "")


def test_recently_box_with_ticks_and_no_corpse_skill():
    stats = {"_corpses_consumed": (0.0, "no corpse skill"), "_corpse_demand": 0.0,
             "_corpse_ticks": models.corpse_ticks(_flow([DIADEM]))}
    up, how = _box(stats)
    # one evenly spaced consume every 3 s covers the whole 4 s window
    assert up == pytest.approx(fight_ramp.window_share([fight_ramp.Events(1 / 3, True)], conditions.RECENTLY))
    assert up > 0.99 and "without the ticks 0%" in how
    # before: 0
    stats.pop("_corpse_ticks")
    assert _box(stats)[0] == 0.0


def test_recently_box_skills_plus_ticks():
    stats = {"_corpses_consumed": (0.1, "skills"), "_corpse_demand": 0.1,
             "_corpse_ticks": (0.05, "Briskwrap's tick")}
    up, _ = _box(stats)
    both = fight_ramp.window_share([fight_ramp.Events(0.1, True, chance=1.0), fight_ramp.Events(0.05, True)],
                                   conditions.RECENTLY)
    assert up == pytest.approx(both)
    assert both > fight_ramp.window_share([fight_ramp.Events(0.1, True, chance=1.0)], conditions.RECENTLY)


def test_ramp_events_take_the_ticks_as_boss_driven():
    stats = {"_corpses_consumed": (0.0, ""), "_corpse_demand": 0.0, "_corpse_ticks": (1 / 3, "x")}
    boss, mine, _ = conditions.corpse_recent_events([], stats)
    assert len(boss) == 1 and boss[0].rate == pytest.approx(1 / 3) and mine == []
    assert conditions.corpse_recent_events([], {"_corpses_consumed": (0.0, ""), "_corpse_demand": 0.0}) is None
