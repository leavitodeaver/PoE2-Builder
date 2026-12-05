"""MECHB108: coverage batch 1 (Static Shocks / Coursing Current links; Coursing Current's R60-8 origin row). Pure."""
import pytest

from builder.ledger import entries
from builder.search import models


def test_origin_row_one_hit_a_shock_while_drenched():
    parts = [{"group": "Spark", "sources": [("Spark", 4.0, 0.5), ("Arc", 2.0, 0.25)], "hit": 1000.0}]
    (row,) = models.coursing_current_origin_row(parts, 0.6, "Thunderstorm's own row: 60% uptime")
    # Shocks a second 4 x 0.5 + 2 x 0.25 = 2.5; x 1,000 a hit x 60% Drenched = 1,500
    assert row["value"] == "1,500.0 DPS"
    assert row["confidence"] == "LOW" and "0 in the headline" in row["label"]
    assert row["entry"] == models.COURSING_ORIGIN_ENTRY


def test_origin_row_zero_without_drenched_and_none_without_parts():
    parts = [{"group": "Spark", "sources": [("Spark", 4.0, 0.5)], "hit": 1000.0}]
    assert models.coursing_current_origin_row(parts, 0.0, "no Thunderstorm")[0]["value"] == "0.0 DPS"
    assert models.coursing_current_origin_row([], 1.0, "x") == []
    # clamps: Drenched share and Shock chance held to 0-1
    assert models.coursing_current_origin_row([{"sources": [("a", 1.0, 3.0)], "hit": 10.0}], 5.0, "x")[0]["value"] == "10.0 DPS"


@pytest.mark.parametrize("stat, entry_id", [
    ("triggered_by_grounding_shocks_support_on_shock_%", "model-mech112-static-shocks"),
    ("grounding_shocks_pulse_delay_ms", "model-mech112-static-shocks"),
    ("grounding_shocks_maximum_targets_per_aoe", "model-mech112-static-shocks"),
    ("triggered_by_deadly_current_support", "model-mechb108-coursing-current"),
    ("support_%_chance_to_trigger_deadly_current_on_shock", "model-mechb108-coursing-current"),
])
def test_entries_name_the_stats(stat, entry_id):
    entry = next(e for e in entries() if e.id == entry_id)
    assert stat in entry.raw["stats"]
    assert entry.id in (models.STATIC_SHOCKS_ENTRY, models.COURSING_ORIGIN_ENTRY)


def test_frozen_spite_headline_zero_upper_row():
    notes = models.frozen_spite_model(0.2, 5000.0, None, "test")
    assert notes[0]["value"] == "0.0 DPS" and "no Freeze share" in notes[0]["basis"]
    # 0.2 kills/s near the boss x one fragment hit x 10% of 5,000 Life = 100 DPS
    assert notes[1]["value"] == "100.0 DPS" and notes[1]["confidence"] == "LOW"
    assert models.frozen_spite_model(0.2, 5000.0, 0.5)[0]["value"] == "50.0 DPS"


def test_frozen_spite_no_adds():
    (note,) = models.frozen_spite_model(0.0, 5000.0, None)
    assert note["value"] == "0" and "no killable adds" in note["basis"]
    (note,) = models.frozen_spite_model(0.3, 0.0, None)
    assert "no add Life" in note["basis"]


@pytest.mark.parametrize("stat", ["triggered_by_frozen_spite_support_%",
                                  "support_frozen_spite_%_enemy_maximum_life_dealt_as_cold_damage",
                                  "trigger_ballistic_ice_chunks_on_killing_frozen_enemy"])
def test_frozen_spite_entry(stat):
    entry = next(e for e in entries() if e.id == models.FROZEN_SPITE_ENTRY)
    assert stat in entry.raw["stats"]


def test_frozen_spite_presets_feed_it():
    from builder.search import bosses
    for name in bosses.PRESETS:
        near, share, how = bosses.adds_near(name, models.FROZEN_SPITE_REACH)
        life = bosses.add_life(name)[0]
        notes = models.frozen_spite_model(near, life, None, how)
        assert notes[0]["value"] in ("0", "0.0 DPS")  # the headline never counts it until a Freeze share exists


def test_plague_burst_reads_one_poison_held_to_the_cap():
    stats = {"PoisonChancePerHit": 50.0, "PoisonDPS": 1000.0, "PoisonStackPotential": 1.0, "PoisonStacksMax": 2.0,
             "PoisonDuration": 2.0}
    # one Poison: 1,000 / 2 stacks x 2 s = 1,000; cap 20% of 10,000 = 2,000: stored 1,000; 0.1 near kills x 50% = 50 DPS
    mods, notes = models.plague_burst_model(0.1, 0.4, 10000.0, stats)
    assert notes[0]["value"] == "50.0 DPS" and mods and mods[0]["name"] == "AddedPlagueBurst"
    assert "every add killed beside the boss 200.0 DPS" in notes[0]["basis"]
    # the cap binds: add Life 2,000 -> 400 a burst
    assert models.plague_burst_model(0.1, 0.4, 2000.0, stats)[1][0]["value"] == "20.0 DPS"


def test_plague_burst_zero_without_adds_or_on_a_side_group():
    assert models.plague_burst_model(0.0, 0.0, 10000.0, {})[1][0]["value"] == "0"
    mods, notes = models.plague_burst_model(0.1, 0.4, 10000.0, None)
    assert not mods and "side group" in notes[0]["basis"]
    entry = next(e for e in entries() if e.id == models.PLAGUE_BURST_ENTRY)
    assert "plague_burst_triggered_by_bursting_plague_death" in entry.raw["stats"]


def test_wind_wave_no_effect_entry():
    entry = next(e for e in entries() if e.id == "gem-mechb108-wind-wave")
    assert entry.raw["replace"] == []
    assert entry.matches("trigger_on_stunned_while_performing_supported_skill") or entry.pattern.search(
        "trigger_on_stunned_while_performing_supported_skill")


def test_guiding_palm_grants_half_your_base_regen_to_minions():
    base = models.own_base_regen({"LifeRegen": 300.0, "LifeRegenInc": 50.0})
    assert base == pytest.approx(200.0)
    line = "50% of your Base Life Regeneration is granted to Allies in your Presence"
    regen, how = models.minion_regen(10.0, 1000.0, 5000.0, [line], base)
    assert regen == pytest.approx(110.0) and "base Life regeneration" in how
    assert models.minion_regen(10.0, 1000.0, 5000.0, [], base)[0] == pytest.approx(10.0)
    assert models.minion_regen(10.0, 1000.0, 5000.0, [line])[0] == pytest.approx(10.0)  # no base read: nothing added
    entry = next(e for e in entries() if e.id == "model-read-guiding-palm-ally-regen")
    assert entry.matches(line)


def test_aftershock_entries():
    rev = next(e for e in entries() if e.id == "model-mechb108-reverberate-aftershock-time")
    assert rev.raw["stats"] == ["chance_to_aftershock_+%_per_250_ms_attack_time"]
    assert set(models.AFTERSHOCK_PER_QUARTER) == {"Reverberate", "Aftershock III"}
    cas = next(e for e in entries() if e.id == "gem-mechb108-cascade-placement-furious-slam")
    assert cas.raw["replace"] == [] and "Stampede" not in cas.raw["skill"]  # (MECHB80's entry keeps Stampede's)


def test_lifelong_friend_entry_is_the_models_id():
    entry = next(e for e in entries() if e.id == models.LIFELONG_ENTRY)
    assert entry.matches("Minions Revive 35% faster if all your Minions are Companions")


def test_melee_projectiles_entry():
    entry = next(e for e in entries() if e.id == "model-read-mechb59-melee-projectiles")
    for line in ("Melee Attacks fire an additional Projectile", "Melee Attacks fire 2 additional Projectiles"):
        assert entry.matches(line) and models.MELEE_PROJECTILES.match(line)
