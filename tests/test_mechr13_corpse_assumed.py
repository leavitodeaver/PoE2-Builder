"""(MECHR13, AUDIT100 A67-395) The Devouring Diadem's / Crypt Keeper's ticks and Kelari's passive consume are counted
for 'when you Consume a Corpse' gains as a labelled LOW assumption, not 0; the lower reading is in the note and behind
POE2_CORPSE_TICKS_ASSUMED=0."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, flasks, models

FRENZY = "(10-15)% chance to gain a Frenzy Charge when you Consume a Corpse"
DIADEM = "Every 3 seconds, Consume a nearby Corpse to Recover 20% of maximum Life"
CRYPT = "Every 3 seconds, Consume a Corpse in your Presence to gain 1 Defiler"
BRISK = "Consume a Corpse in your Presence every 3 seconds"
KILLS = (2.0, 2.0, "adds")


def _flow(rows, texts, supply=2.0, kelari=False):
    asked = sum(u * e for _, u, e in rows)
    tick = flasks.brisk_consumes(texts, supply, asked)
    others = [t for t in texts if flasks._brisk_every(t) is None]
    assumed = models.assumed_ticks(others, max(supply - asked, 0.0) - tick[0])
    return models.corpse_flow(rows, supply, supply, tick, "test", assumed,
                              frozenset({models.KELARI}) if kelari else frozenset())


def test_tick_regex_takes_the_diadem_and_crypt_keeper_not_briskwrap():
    assert models.CORPSE_TICK.match(DIADEM) and models.CORPSE_TICK.match(CRYPT)
    assert flasks._brisk_every(CRYPT) is None and flasks._brisk_every(DIADEM) is None
    assert flasks._brisk_every(BRISK) == 3.0


def test_diadem_alone_is_counted_low_not_zero():
    flow = _flow([], [DIADEM, FRENZY])
    total, how = models.corpse_consume_events(flow)
    assert total == pytest.approx(1 / 3)
    assert "ASSUMED (LOW" in how and "without them 0.000/s" in how
    rate, _ = conditions._charge_rate_uncapped(FRENZY.replace("(10-15)", "10"), "Frenzy",
                                               {"_kills": KILLS, "_corpse_flow": flow})
    assert rate == pytest.approx(0.1 / 3)


def test_ticks_share_what_the_skills_and_briskwrap_leave():
    flow = _flow([("Bone Offering", 1.5, 1.0)], [BRISK, DIADEM, CRYPT], supply=2.0)
    # skills 1.5, Briskwrap 1/3, then 0.1667 left: the Diadem takes it, Crypt Keeper finds none
    assert flow["assumed"][0] == pytest.approx(2.0 - 1.5 - 1 / 3)
    assert models.corpse_consume_events(flow)[0] == pytest.approx(2.0)


def test_lone_boss_still_zero():
    flow = _flow([], [DIADEM], supply=0.0)
    assert models.corpse_consume_events(flow)[0] == 0.0


def test_kelari_is_assumed_and_the_switch_gives_the_lower_reading(monkeypatch):
    flow = _flow([(models.KELARI, 1 / 0.9, 1.0), ("Profane Ritual", 0.5, 1.0)], [DIADEM], supply=1.0, kelari=True)
    total, how = models.corpse_consume_events(flow)
    assert total == pytest.approx(1.0) and "Kelari" in how
    monkeypatch.setattr(models, "CORPSE_TICKS_ASSUMED", False)
    low, _ = models.corpse_consume_events(flow)
    assert low == pytest.approx(flow["taken"]["Profane Ritual"])
    # Profane Ritual's own gain reads its own take either way
    assert models.corpse_consume_events(flow, "Profane Ritual")[0] == pytest.approx(flow["taken"]["Profane Ritual"])


def test_assumptions_reads_kelari_at_its_interval_not_its_use_rate():
    kelari = models.Skill(models.KELARI, 3, corpses=True, level_stats={"base_secondary_skill_effect_duration": 900})
    fake = SimpleNamespace()
    stats = {}
    texts = [FRENZY]
    real = models.corpse_supply, models.add_corpse_rate, models.add_corpses_note
    try:
        models.corpse_supply = lambda present, st: 2.0
        models.add_corpse_rate = lambda st: 2.0
        models.add_corpses_note = lambda st: "adds"
        flow = assumptions.Assumptions.corpse_flow(fake, [kelari], None, stats, texts, [(models.KELARI, 0.0)])
    finally:
        models.corpse_supply, models.add_corpse_rate, models.add_corpses_note = real
    assert flow["uses"][models.KELARI] == pytest.approx(1 / models.kelari_interval(kelari)[0])
    assert models.kelari_interval(kelari)[0] == pytest.approx(0.9)
    assert models.KELARI in flow["assumed_skills"]
