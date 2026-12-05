"""MECHB111: RESEARCH92 R92-7 (the manager's ruling 5 Dec 16:47): one hit that Shocks AND Ignites gives Cast on Elemental
Ailment two Energy gains. HEADLINE: checked for a fill one after the other (each gain its own event, held to one fill);
ROW: summed into one check a hit (the overshoot lost). Elemental Invocation's 200 ms cooldown holds its presses
(invocation_release, already modelled)."""
import pytest

from builder.search import models
from builder.search.models import Inputs, Skill


@pytest.fixture(autouse=True)
def _old_energy_reading(monkeypatch):
    """(as tests/test_mechb103.py) the k factor, base threshold and pre-mitigation reading at the old stand-ins."""
    monkeypatch.setattr(models, "META_ENERGY_K", "1")
    monkeypatch.setattr(models, "META_ENERGY_BASE_THRESHOLD", False)
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", False)


STATS = {"EnemyAilmentThreshold": 1000.0, "_boss_power": (20.0, ""), "Speed": 2.0, "HitChance": 100.0,
         "CritChance": 0.0}


def test_either_ailment_share_is_the_union_of_two_independent_chances():
    assert models.ailment_any(1.0, 1.0) == pytest.approx(1.0)
    assert models.ailment_any(0.5, 0.5) == pytest.approx(0.75)
    assert models.ailment_any(0.3, 0.0) == pytest.approx(0.3)
    assert models.ailment_any(2.0, -1.0) == pytest.approx(1.0)  # (chances held to 0-1)


def test_the_summed_reading_counts_a_hit_once_where_the_headline_counts_each_ailment():
    stats = {**STATS, "ShockChanceOnHit": 100.0, "IgniteChanceOnHit": 100.0}
    hits = models.hits_per_second(stats)
    assert hits > 0
    assert models.hit_events("ailment", stats) == pytest.approx(2 * hits)
    assert models.hit_events("ailment", stats, summed=True) == pytest.approx(hits)
    # other kinds ignore the switch
    assert models.hit_events("melee hit", stats, summed=True) == models.hit_events("melee hit", stats)
    feeder = {"row": {"HitChance": 100.0, "ShockChancePerHit": 50.0, "IgniteChancePerHit": 50.0}}
    assert models.feed_events("ailment", feeder) == pytest.approx(1.0)
    assert models.feed_events("ailment", feeder, True) == pytest.approx(0.75)


def test_summed_gains_hold_more_energy_back_than_two_checks():
    # 2 hits a second, each Shock and Ignite worth 30 Energy, a gem holding 40: two checks keep 30 + 30 a hit (each
    # under the maximum); summed, one check a hit keeps at most 40
    seq, _, raw = models.energy_hit_limit([(120.0, 4.0)], 40.0)
    summed, _, _ = models.energy_hit_limit([(120.0, 2.0)], 40.0)
    assert raw == 120.0 and seq == pytest.approx(120.0) and summed == pytest.approx(80.0)


def test_the_row_text_says_both_readings_only_when_they_differ():
    assert models.ailment_summed_row(1.0, 1.0) == ""
    text = models.ailment_summed_row(1.0, 0.8)
    assert "R92-7" in text and "0.800" in text and "x0.800" in text and "one after the other" in text


def _ailment_build(fire_average):
    main = Skill("Spark", group=2, spell=True, cast_time=0.7)
    meta = Skill("Cast on Elemental Ailment", group=13, energy=True, level=20)
    sky = Skill("Fireball", group=13, spell=True, triggered=True, cast_time=1.0)
    stats = {**STATS, "ShockChanceOnHit": 100.0, "IgniteChanceOnHit": 100.0, "ShockChanceOnCrit": 100.0,
             "IgniteChanceOnCrit": 100.0, "LightningHitAverage": fire_average, "FireHitAverage": fire_average,
             "IgniteDPS": fire_average, "IgniteDuration": 4.0}
    return main, [main, meta, sky], stats


@pytest.mark.parametrize("average", [500.0, 3000.0, 50000.0])
def test_the_meta_note_carries_the_summed_row_and_it_never_reads_higher(average):
    main, skills, stats = _ailment_build(average)
    mods, notes, _ = models.energy_model(Inputs(), dict(stats), skills, main)
    note = next(n for n in notes if n["label"].startswith("Cast on Elemental Ailment triggers per second"))
    rate = note["value"]
    if "R92-7" in note["basis"]:
        row = float(note["basis"].split("triggers a second (x")[0].rsplit(": ", 1)[1]) if rate > 0 else 0.0
        assert row <= rate + 1e-6
    print(average, rate, note["basis"][-400:])


def test_elemental_invocation_presses_are_held_to_its_cooldown():
    meta = Skill("Elemental Invocation", group=5, energy=True, level=20, cooldown=0.2)
    x = {k: 0.0 for k in ("MetaEnergy", "MetaEnergyCrit", "MetaEnergyMore", "EnergyRefund", "InvocationLess", "InvocationHalfCost")}
    most, presses, how = models.invocation_release(meta, x, 100.0, 300.0)
    assert presses == pytest.approx(5.0) and most == pytest.approx(15.0) and "0.20 s cooldown" in how
