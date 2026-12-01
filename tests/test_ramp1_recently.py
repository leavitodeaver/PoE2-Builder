"""(RAMP1; AUDIT45 A45-32 / A45-2) the "Recently" readers read their events' own timing (fight_ramp.window_share):
the build's own presses / uses / cooldowns / timers evenly spaced, chance-on-hit events as evenly spaced tries, only
boss-decided events random. Pure: no PoB."""
import math

import pytest

from builder.search import conditions as C
from builder.search import fight_ramp as fr
from builder.search import models as M


def test_minion_deaths_from_presses_are_evenly_spaced():
    # one death every 4 s from the build's own presses covers the whole fight; random in time read 63%
    on, how, up = C._minion_died_recently([], {"_minion_deaths": (0.25, "Sacrifice 0.25/s")})
    assert up == pytest.approx(1.0) and "evenly spaced" in how
    up, how = C._minion_death_uptime({"_minion_deaths": (0.1, "x")}, 1.0, 5.0)
    assert up == pytest.approx(0.5)  # (one every 10 s, 5 s each)


def test_corpses_and_infusions_are_the_consumers_tries():
    on, how, up = C._corpse_consumed_recently([], {"_corpses_consumed": (0.2, "x"), "_corpse_demand": 0.4})
    assert up == pytest.approx(1 - C.periodic_absent(0.5, 1.6))
    on, how, up = C._corpse_consumed_recently([], {"_corpses_consumed": (0.2, "x")})  # (no demand read: random)
    assert up == pytest.approx(1 - math.exp(-0.8))
    on, how, up = C._infusion_recently([], {"_infusion_consumed": (0.25, "x"), "_infusion_tries": (0.25, 1.0)})
    assert up == pytest.approx(1.0)
    on, how, up = C._infusion_recently([], {"_infusion_consumed": (0.25, "x")})
    assert up == pytest.approx(1 - math.exp(-1.0))


def test_power_gain_events_by_their_own_words():
    stats = {"Speed": 2.0, "HitChance": 100}
    hit = C.power_gain_events((0.5, "25% x 2.00 hits/s"), stats)
    assert hit.periodic and hit.rate == pytest.approx(2.0) and hit.chance == pytest.approx(0.25)
    assert C.power_gain_events((0.25, "one every 4 s"), stats).periodic
    assert not C.power_gain_events((0.1, "100% x 0.100/s (kills of the boss's adds)"), stats).periodic
    assert not C.power_gain_events((0.1, "100% x 0.5 blocks/s"), stats).periodic


def test_applied_recently_reads_slow_hitters_evenly_spaced():
    # one 100% Shock hit every 10 s: the count reading read it as always applied Recently, evenly spaced it's 40%
    share, how = C.applied_recently({"Speed": 0.1, "HitChance": 100, "ShockChancePerHit": 100}, "Shock")
    assert share == pytest.approx(0.4)
    share, _ = C.applied_recently({"Speed": 2.0, "HitChance": 100, "ShockChancePerHit": 50}, "Shock")
    assert share == pytest.approx(1 - 0.5 ** 8)


def test_triggered_recently_periodic_per_skill():
    mods, notes = M.triggered_recently_model(["40% increased Damage if you've Triggered a Skill Recently"],
                                             {"Comet": 0.25})
    assert notes[0]["value"] == pytest.approx(1.0)
    mods, notes = M.triggered_recently_model(["40% increased Damage if you've Triggered a Skill Recently"],
                                             {"Comet": 0.1, "Spark": 0.1})
    assert notes[0]["value"] == pytest.approx(round(1 - 0.6 * 0.6, 3))


def test_endurance_consumed_recently_from_the_consumers_presses():
    line = "30% increased Armour if you've consumed an Endurance Charge Recently"
    # Infernal Cry on its cooldown, one every 4.3 s, always finding a charge: 4 / 4.3 (A45-2's own example), not 61%
    mods, notes = M.endurance_recent_model([line], 1 / 4.3, "Infernal Cry", 0.0, wanted=1 / 4.3)
    assert "93%" in notes[0]["value"]
    mods, notes = M.endurance_recent_model([line], 1 / 4.3, "Infernal Cry", 0.0)  # (no asked rate: random as before)
    assert "61%" in notes[0]["value"]


def test_presence_entries_rolls_periodic_forced_random(monkeypatch):
    monkeypatch.setattr(M, "presence_reentries", lambda texts, stats, metres: (0.25 + 0.1, "rolls + forced"))
    monkeypatch.setattr(M, "presence_forced_moves", lambda stats: (0.2, "forced"))
    texts = ["20% increased Damage against Enemies that have entered your Presence Recently"]
    if not C.PRESENCE_RECENTLY.match(texts[0]):
        pytest.skip("the line's wording isn't PRESENCE_RECENTLY's")
    mods, notes = C.presence_recently_mods(texts, {}, 2.0)
    assert notes[0]["value"] == f"{1 - (1 - 1.0) * math.exp(-0.4):.0%}"
