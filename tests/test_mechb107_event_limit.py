"""MECHB107: the fill limit ("loses all Energy on reaching maximum Energy", HIGH) on the EVENT kinds (block, minion death,
melee kill, dodge, Energy Shield lost): one event fills the gem at most once (models.META_ENERGY_EVENT_LIMIT). Engine-free."""
import pytest

from builder.search import models
from builder.search.models import Inputs, Skill


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setattr(models, "META_ENERGY_EVENT_LIMIT", True)
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", True)


def _rate(mods, name):
    return next(m["value"] for m in mods if m.get("kind") == "SkillData" and m.get("key") == "triggerRate"
                and m.get("skill") == name)


def _note(notes, start):
    return next(n for n in notes if n["label"].startswith(start))


def test_event_hits_reads_each_kind_from_its_gain():
    assert models.event_hits("block", {}, 50.0) == pytest.approx(2.0)  # (25 a block)
    assert models.event_hits("minion death", {}, 100.0) == pytest.approx(2.0)  # (50 a death)
    assert models.event_hits("melee kill", {}, 30.0 * models.ADD_POWER) == pytest.approx(1.0)
    assert models.event_hits("dodge", {}, 5.0) == pytest.approx(1.0 / models.DODGE_EVERY)
    assert models.event_hits("charm", {}, 10.0) == 0.0  # (no uses read: no limit; MISSING1 O5 reads them)
    assert models.event_hits("block", {}, 0.0) == 0.0


def test_feed_events_counts_one_roll_a_use():
    roll = {"name": models.DODGE_ROLL_FEEDER, "row": {}}
    assert models.feed_events("dodge", roll) == 1.0


def _minion_death_side(rate=1.0, cast=0.3):
    main = Skill("Spark", group=2, spell=True, cast_time=0.7)
    meta = Skill("Cast on Minion Death", group=13, energy=True, level=20)
    spell = Skill("Skyfall", group=13, spell=True, triggered=True, cast_time=cast)
    stats = {"_boss_power": (20.0, ""), "Speed": 2.0, "HitChance": 100.0, "CritChance": 0.0,
             "_minion_deaths": (rate, "test deaths")}
    return main, [main, meta, spell], stats


def test_a_minion_death_past_the_round_cost_triggers_once(monkeypatch):
    main, skills, stats = _minion_death_side()
    mods, notes, _ = models.energy_model(Inputs(), dict(stats), skills, main)
    # 1 death a second x 50 Energy x1.57 (the gem's level 20) = 78.5, past the 30 a 0.3 s round costs: one trigger a death
    assert _rate(mods, "Skyfall") == pytest.approx(1.0)
    assert "one minion death fills Cast on Minion Death at most once" in _note(
        notes, "Cast on Minion Death triggers per second")["basis"]
    monkeypatch.setattr(models, "META_ENERGY_EVENT_LIMIT", False)  # (the old reading: 78.5 / 30 a second)
    old, _, _ = models.energy_model(Inputs(), dict(stats), skills, main)
    assert _rate(old, "Skyfall") == pytest.approx(50 * 1.57 / 30, abs=1e-3)


def test_a_round_takes_whole_events(monkeypatch):
    main, skills, stats = _minion_death_side(cast=1.0)  # (a 100-Energy round: 78.5 a death, so 2 deaths a round)
    mods, _, _ = models.energy_model(Inputs(), dict(stats), skills, main)
    assert _rate(mods, "Skyfall") == pytest.approx(0.5)  # (the second death's 57 past the maximum lost)
    monkeypatch.setattr(models, "META_ENERGY_EVENT_LIMIT", False)
    old, _, _ = models.energy_model(Inputs(), dict(stats), skills, main)
    assert _rate(old, "Skyfall") == pytest.approx(50 * 1.57 / 100, abs=1e-3)
