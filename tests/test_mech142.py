"""MECH142: Opening Move's Daze on a boss at full Life (conditions.opening_move_dazed, read in _dazed)."""
import pytest

from builder.search import conditions as c


def test_opening_move_dazed_window_plus_tail():
    up, how = c.opening_move_dazed(0.10, 100.0, 8.0)
    assert up == pytest.approx(0.18)
    assert "18%" in how


def test_opening_move_dazed_no_shield_is_the_opening_hit_only():
    up, how = c.opening_move_dazed(0.0, 80.0, 8.0)
    assert up == pytest.approx(0.1)
    assert "before your first hit" in how


def test_opening_move_dazed_caps_and_zero_fight():
    assert c.opening_move_dazed(0.5, 10.0, 8.0)[0] == 1.0
    assert c.opening_move_dazed(0.5, 0.0, 8.0)[0] == 0.0


def _stats(**extra):
    base = {"Speed": 2.0, "HitChance": 100.0, "_main_skill": "Leap Slam", "_enemy_full_life": (0.10, "x"),
            "_daze_fight_seconds": 100.0}
    base.update(extra)
    return base


def test_dazed_box_reads_opening_move_on_the_main_skill():
    got = c._dazed([], _stats(_daze={"opening": True}))
    assert got[0] is True and got[2] == pytest.approx(0.18)
    assert "Opening Move on Leap Slam" in got[1]


def test_dazed_box_reads_opening_move_on_a_side_skill():
    side = [{"name": "Shield Charge", "uses": 0.2, "types": [], "chance": 0.0, "cannot": False, "opening": True}]
    got = c._dazed([], _stats(_daze={}, _daze_others=side))
    assert got[2] == pytest.approx(0.18)
    assert "Shield Charge" in got[1]


def test_dazed_box_without_opening_move_unchanged():
    assert c._dazed([], _stats(_daze={})) == (0.0, "")


def test_opening_move_template_is_model_read():
    from builder.ledger import coverage

    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "daze_on_hit_vs_enemies_at_full_life", "Opening Move") == (
        "model", "model-mech142-opening-move-daze")


def _skill(name="Lightning Arrow"):
    from builder.search import models
    return models.Skill(name, 1)


def test_primal_bounty_speed_averaged_over_empowered_uses():
    from builder.search import models
    mods, notes = models.primal_bounty_speed_mods(_skill(), {"Projectile", "Attack"},
                                                  ["Gain a Primal Owl Feather every 4 seconds, up to a maximum of 3"],
                                                  2.5, 68.0)
    assert len(mods) == 1 and mods[0]["name"] == "ProjectileSpeed" and mods[0]["type"] == "INC"
    assert mods[0]["value"] == pytest.approx(0.1 * 68.0, abs=0.01)  # (1 / 4 s over 2.5 uses a second: 10%)
    assert notes[0]["entry"] == models.PRIMAL_SPEED_ENTRY


def test_primal_bounty_speed_needs_the_feather_line_a_projectile_main_and_the_stat():
    from builder.search import models
    line = ["Gain a Primal Owl Feather every 4 seconds, up to a maximum of 3"]
    assert models.primal_bounty_speed_mods(_skill(), {"Projectile"}, [], 2.0, 68.0) == ([], [])
    assert models.primal_bounty_speed_mods(_skill(), {"Melee"}, line, 2.0, 68.0) == ([], [])
    mods, notes = models.primal_bounty_speed_mods(_skill(), {"Projectile"}, line, 2.0, 0.0)
    assert mods == [] and "not read" in notes[0]["label"]


def test_primal_bounty_speed_template_is_model_read():
    from builder.ledger import coverage

    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "multishot_empowered_projectile_speed_+%", "Primal Bounty") == (
        "model", "model-mech142-primal-bounty-speed")


def test_conductive_runes_explosion_is_a_delayed_hit():
    from builder.ledger import coverage
    from builder.search import models

    assert models.DELAYED_LANDING["Conductive Runes"] == 0.3
    stats = {"_boss": models.bosses.DEFAULT}
    mods, notes = models.delayed_landing_model(models.Skill("Conductive Runes", 1), stats, 1.4)
    still = models.bosses.still_there(stats, 1.4, 0.3)[0]
    assert still < 1 and mods and mods[0]["value"] == pytest.approx(100 * (still - 1), abs=0.01)
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "rune_hazard_detonate_time_ms", "Conductive Runes") == (
        "model", "model-mech142-conductive-runes-delay")


def test_ruzhans_trap_tornadoes_take_the_boss_walking_out():
    from builder.search import models
    boss = {"_boss": models.bosses.DEFAULT}
    still, _, _ = models.ruzhan_trap_hits(1.0)
    hits, how, rows = models.ruzhan_trap_hits(1.0, boss)
    stay = models.bosses.stay_share(boss, models.RUZHAN_TORNADO_RADIUS, models.RUZHAN_TORNADO)[0]
    assert hits == pytest.approx(still * stay)
    if stay < 1:
        assert "the boss standing still" in rows and "tornado" in how
    trap = next(c for c in models.DJINN_COMMANDS if c.name == "Ruzhan's Trap")
    tornado = {3: {"AverageHit": 500.0, "Cooldown": 8.0}}
    dps, _, _, _ = models.djinn_commands_model([(trap, tornado)], 0.0, radius=(1.0, "a 1 m boss"), boss=boss)
    assert dps == pytest.approx(500.0 * hits / 8.0, rel=1e-3)
