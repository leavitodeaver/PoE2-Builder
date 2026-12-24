"""GAP3 (11 Dec 2026): fixes from GAP2's 1.0 code sweep (scratch/manager/r10/gaps10/gap2-27312575)."""
from __future__ import annotations

import math

from builder.search import models


def test_pob_data_05_follows_the_overlay(monkeypatch):
    """The 0.5-PoB-data corrections apply only while no 1.0 overlay is active (else they'd apply twice)."""
    from builder.pob import data10

    monkeypatch.setattr(models, "POB_DATA_05", None)
    models._pob_data_05_auto.cache_clear()
    monkeypatch.setattr(data10, "active", lambda: True)
    assert models.pob_data_05() is False
    models._pob_data_05_auto.cache_clear()
    monkeypatch.setattr(data10, "active", lambda: False)
    assert models.pob_data_05() is True
    monkeypatch.setattr(models, "POB_DATA_05", False)  # a test's explicit choice wins
    assert models.pob_data_05() is False
    models._pob_data_05_auto.cache_clear()


def test_sniper_cooldown_not_scaled_twice_over_1_0_data(monkeypatch):
    """Gas Arrow: PoB's 0.5 6 s x 4/6 = 4 s; over the 1.0 overlay (already 4 s) no second scale."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    assert models.sniper_cooldown_scale() * 6.0 == 4.0
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert models.sniper_cooldown_scale() == 1.0


def test_queens_procession_1_0_rows_use_the_weapon_swarm(monkeypatch):
    """1.0 (27312575): self damage 39-59 at level 20, a 0.3 s tick, the main-hand weapon's damage x0.78; still 0."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    # level 20: self-hit 49; 0.65 x 49 x 1.5 x 2 / 1105 = 8.65% a tick -> stun at tick 12, 11 ticks a bout. (REL11: the x2 is
    # the live build's own: 1.0.1's self-hits stun more, so its bouts are shorter)
    from builder.search import live_stats

    more = 1 + live_stats.value("QueensProcessionReservationPlayer", "locust_dash_self_hit_stun_multiplier_+%_final", 100) / 100
    low, high, multiplier = models.queens_procession_row_10(20)  # (39-59 and -22% in 1.0.0)
    ticks = math.ceil(1105 / (0.65 * (low + high) / 2 * 1.5 * more)) - 1
    assert ticks == 11 or live_stats.since_1_0_1()
    row = models.queens_procession_model(92, {"StunThreshold": 1105.0}, 50_000.0)[0]
    assert row["value"] == 0
    assert f"x{1 + multiplier / 10000:.2f}" in row["basis"] and "every 0.30 s" in row["basis"] and f"{ticks} ticks" in row["basis"]
    assert "UNDERCOUNT" in row["basis"] and f"{ticks * 0.3:.1f} s" in row["play"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    old = models.queens_procession_model(92, {"StunThreshold": 1105.0}, 50_000.0)[0]
    assert "171-256 Physical" in old["basis"] and "every 0.50 s" in old["basis"]


def test_ignite_on_you_lasts_5_s_under_1_0(monkeypatch):
    from builder.search import boss_hits

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert boss_hits.ignite_seconds() == 5.0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert boss_hits.ignite_seconds() == 4.0


def test_lightning_conduit_scale_follows_the_pob_data(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    assert models.conduit_bolts(6.0) == 4.0  # PoB 0.5: 2 own + 4 alt -> 2 + 4 x 2/4
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert models.conduit_bolts(4.0) == 4.0  # the 1.0 overlay: 2 own + 2 alt already


def test_mini_flask_share_reads_the_1_0_table(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert abs(models.mini_flask_share(20) - 3.27 / 4.08) < 1e-9 and abs(models.mini_flask_share(1) - 0.8) < 1e-9
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert abs(models.mini_flask_share(20) - 1.45 / 1.85) < 1e-9


def test_herald_of_ash_1_0_ignite_from_the_overkill_hit(monkeypatch):
    """1.0: an Ignite as though from a Fire hit of (29 + level)% of the Overkill: 20% a second for 5 s (was 23% for 3 s)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    per_minute, seconds, how = models.hoa_burn_10(20)
    assert per_minute == 49 * 0.2 * 60 and seconds == 5.0 and "1058" in how and "UNVERIFIED" in how
    assert models.hoa_burn_10(1)[0] == 30 * 0.2 * 60 and models.hoa_burn_10(None)[0] == per_minute
    plain, _ = models.herald_of_ash_model(1.0, 10_000.0, 1_000.0, True, models.HOA_BURN, 20.0, 0.0, 0.0)
    ten, notes = models.herald_of_ash_model(1.0, 10_000.0, 1_000.0, True, per_minute, 20.0, 0.0, 0.0, seconds=seconds)
    assert 0 < ten < plain and "5 s an Ignite" in notes[0]["basis"]


def test_channel_end_reads_the_1_0_stat_id_too():
    assert models.channel_end_pct({"channel_end_duration_as_%_of_attack_time": 35}) == 35
    assert models.channel_end_pct({"channel_end_duration_as_%_of_use_time": 35}) == 35
    assert models.channel_end_pct({}) == 0


def test_kalguur_ward_reads_the_1_0_stat_ids(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    old = {"ward_remnants_gain_per_globe": 205, "ward_remnants_chance_to_spawn_remnant_on_stun_%": 50,
           "ward_remnants_spawn_remnant_on_stun_cooldown_ms": 3000}
    new = {"ward_remnants_gain_per_globe": 205, "ward_remnants_chance_to_spawn_remnant_on_immobilise_%": 50,
           "ward_remnants_spawn_remnant_on_immobilise_cooldown_ms": 3000}
    a = models.ward_income(0.0, 1000.0, [], kalguur=old, stuns=1.0)
    b = models.ward_income(0.0, 1000.0, [], kalguur=new, stuns=1.0)
    assert a[0] == b[0] > 0 and "Immobilise" in " ".join(b[1])


def test_rename_table_uses_the_games_names():
    from builder import renames10

    assert renames10.new_name("Elemental Armament III") == "Elemental Confluence"  # (not the skill gem Elemental Conflux)
    assert renames10.new_name("The Dancing Mirage") == "Vow of Naoma"
    assert renames10.new_name("Horns of Bynden") == "Horns of Brynden"
    assert renames10.new_name("Freezefork") == "Sin's Lament" and renames10.old_name("Ballistics") == "Projectile Acceleration III"
    assert renames10.new_name("Blink") is None and renames10.new_name("Cold Penetration") is None  # (collision / merge: out)
    assert "Elemental Confluence" in models.ELEMENTAL_CONFLUX
