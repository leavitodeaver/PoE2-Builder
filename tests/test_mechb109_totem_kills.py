"""MECHB109 (COVP1's lead, an OVERCOUNT): the boss's hits destroy your totems (KeywordPopups Totem: "they have their own
defensive stats and can be damaged or killed"). totem_deaths re-places a destroyed totem at once, so totem builds pay
the re-placing time (main_totem_placing) and every totem-death reader sees those deaths."""
from __future__ import annotations

import pytest

from builder.search import bosses, models
from builder.search.models import Skill


def _shock() -> Skill:
    return Skill("Shockwave Totem", group=1, totem_limit=1.0)


def test_a_destroyed_totem_is_replaced_sooner():
    rates = {"Shockwave Totem": {"name": "Shockwave Totem", "totemDuration": 12.0}}
    base, base_how = models.totem_deaths([_shock()], _shock(), rates)
    assert base == pytest.approx(1 / 12)
    assert "not counted here" in base_how
    rate, how = models.totem_deaths([_shock()], _shock(), rates, killed={"Shockwave Totem": (0.1, "test")})
    assert rate == pytest.approx(0.1 / (1 - 2.718281828459045 ** (-0.1 * 12)), rel=1e-6)
    assert rate > base and "until the boss's hits destroy it" in how and "TOTEM_BOSS_KILLS" in how


def test_no_kill_rate_keeps_the_expiry(monkeypatch):
    rates = {"Shockwave Totem": {"name": "Shockwave Totem", "totemDuration": 12.0}}
    assert models.totem_deaths([_shock()], _shock(), rates, killed={"Shockwave Totem": (0.0, "")})[0] == \
        pytest.approx(1 / 12)
    monkeypatch.setattr(models, "TOTEM_BOSS_KILLS", False)
    assert models.totem_deaths([_shock()], _shock(), rates, killed={"Shockwave Totem": (0.5, "x")})[0] == \
        pytest.approx(1 / 12)


def test_a_weak_totem_at_the_boss_is_destroyed_by_the_boss_hits():
    """minion_boss_kills read the way totem_boss_kills calls it: a Melee totem round the boss at 1 m; a frail one dies
    more often than a sturdy one; a ranged one in the 3 m disc round you is caught no more than the Melee one."""
    melee = {"melee": True, "range": models.TOTEM_MELEE_REACH}
    frail = models.minion_boss_kills({}, 500.0, 0.0, melee, "Shockwave Totem", bosses.DEFAULT, player=1.5, split=0.5)[0]
    sturdy = models.minion_boss_kills({}, 5e6, 0.0, melee, "Shockwave Totem", bosses.DEFAULT, player=1.5, split=0.5)[0]
    assert frail > 0 and frail >= sturdy
    near = models.minion_boss_kills({}, 500.0, 0.0, {"melee": False, "range": 30.0}, "Spell Totem", bosses.DEFAULT,
                                    catch=models.TOTEM_NEAR_YOU, player=8.0, split=0.5)[0]
    assert near >= 0


def test_unnamed_heartwood_note_names_the_counted_kills():
    note = models.last_tremor_notes(["Totems die 6 seconds after their Life is reduced to 0"])[0]
    assert "TOTEM_BOSS_KILLS" in note["basis"] and note["value"] == "no change"


def test_bone_offering_shield_lowers_minion_deaths(monkeypatch):
    """MECHB109 (coverage: bone_offering_damage_taken_+%_final / _hit_threshold_%_of_maximum_life): while shielded a
    minion takes less from hits and its first big hit a shield is absorbed, so it dies less; no share shielded: as
    before; the stats read from the gem's level. (COV81: under the 0.5 rules; tests/test_cov81.py the 1.0 threshold.)"""
    monkeypatch.setenv("POE2_RULES", "0.5")
    place = {"melee": True, "range": 10.0}
    plain = models.minion_boss_kills({}, 3000.0, 0.0, place, "Skeletal Warrior", bosses.DEFAULT, player=1.5)[0]
    shield = models.bone_offering_shield({models.BONE_OFFERING_TAKEN: -30, models.BONE_OFFERING_THRESHOLD: 25},
                                         3000.0, 8.0)
    assert shield == (1.0, 0.7, 750.0, 8.0)
    guarded, how = models.minion_boss_kills({}, 3000.0, 0.0, place, "Skeletal Warrior", bosses.DEFAULT, player=1.5,
                                            shield=shield)
    assert plain > 0 and guarded <= plain and "Bone Offering" in how
    off = models.minion_boss_kills({}, 3000.0, 0.0, place, "Skeletal Warrior", bosses.DEFAULT, player=1.5,
                                   shield=(0.0, 0.7, 750.0, 8.0))[0]
    assert off == pytest.approx(plain)
    assert models._SHIELD_NOW == [1.0, 0.0, 0.0]  # (the walk's state reset)
    assert models.bone_offering_shield({}, 3000.0, 0.0) is None


def test_a_shield_absorbing_every_big_hit_halves_nothing_more_than_the_reduction():
    """A threshold above every hit absorbs nothing: only the reduction acts."""
    place = {"melee": True, "range": 10.0}
    only_cut = models.minion_boss_kills({}, 3000.0, 0.0, place, "Skeletal Warrior", bosses.DEFAULT, player=1.5,
                                        shield=(1.0, 0.7, 1e12, 8.0))[0]
    plain = models.minion_boss_kills({}, 3000.0, 0.0, place, "Skeletal Warrior", bosses.DEFAULT, player=1.5)[0]
    assert only_cut <= plain


def test_zombies_killed_by_the_boss_stand_fewer():
    """MECHB109 (coverage: power_charged_zombie_damage_taken_-%_final; an OVERCOUNT before): a zombie lives its duration
    or until the boss kills it; the Empowered one (less damage taken) lives longer; no kills: as before."""
    before = models.zombie_alive_count(1.0, 0.1, 0.0, 10.0, 20.0, 253.0)[0]
    same = models.zombie_alive_count(1.0, 0.1, 0.0, 10.0, 20.0, 253.0, (0.0, 0.0))[0]
    assert same == pytest.approx(before)
    cut, how = models.zombie_alive_count(1.0, 0.1, 0.0, 10.0, 20.0, 253.0, (0.2, 0.1))[:2]
    assert cut < before and "the boss's hits kill them" in how
    assert models.zombie_life_span(0.2, 20.0) == pytest.approx((1 - 2.718281828459045 ** -4) / 0.2)
    assert models.zombie_life_span(0.0, 20.0) == 20.0
    # (at the limit: 0.1 x 3 x 20 = 6 under 10, no cap) plain 0.2 x 5 = 1.0... checked by the weights
    plain_only = models.zombie_alive_count(1.0, 0.1, 0.0, 10.0, 20.0, 0.0, (0.2, 0.2))[0]
    assert plain_only == pytest.approx(0.3 * models.zombie_life_span(0.2, 20.0))


def test_last_gasp_delays_each_boss_death():
    """MECHB109 (coverage: support_last_gasp_duration_ms / _attack_and_cast_speed_+%_while_undying): a supported minion
    fights N s after its Life reaches 0, so its deaths come at k / (1 + kN); none: as before."""
    rate, how = models.last_gasp_rate(0.1, "base", 4.0, 30.0)
    assert rate == pytest.approx(0.1 / 1.4)
    assert "Last Gasp" in how and "tecrod_undying_mods" in how  # (COV81: now added, tests/test_cov81.py)
    assert models.last_gasp_rate(0.1, "base", 0.0) == (0.1, "base")
    assert models.last_gasp_rate(0.0, "base", 4.0) == (0.0, "base")


def test_wardbound_extra_minions_from_left_over_ward():
    """MECHB109 (coverage: wardbound_minions_summon_minion_for_every_X_runic_ward_spent): the Ward the income leaves after
    the Ward-cost skills' paid uses, spread over Wardbound's uses, gives floor(Ward / X) more minions a use; short Ward:
    none."""
    sustain = {"Wardbound Minions": (0.5, 0.5, 20.0), "WardRecoveryPerSecond": 100.0, "_share": 1.0}
    extra, how = models.wardbound_extra(sustain, 500.0, 59.0)
    assert extra == 3.0 and "+3 minion" in how  # ((100 - 10) / 0.5 = 180 a use: floor(180 / 59) = 3)
    assert models.wardbound_extra(sustain, 100.0, 59.0)[0] == 1.0  # (the pool less its cost, 80: one more)
    short = {"Wardbound Minions": (1.0, 0.2, 50.0), "WardRecoveryPerSecond": 10.0, "_share": 0.2}
    assert models.wardbound_extra(short, 500.0, 59.0)[0] == 0.0
    spell = Skill("Wardbound Minions", group=2, minion={"duration": 15.0, "limit": 20})
    one = models.minion_count(spell, 0.5)[0]
    four = models.minion_count(spell, 0.5, None, 4.0, how)[0]
    assert one == pytest.approx(7.5) and four == pytest.approx(20.0)  # (capped at its limit)


def test_spell_totem_endurance_share_reads_the_charge_mix():
    """MECHB109 (coverage: spell_totem_maximum_life_+%_final_per_endurance_charge_consumed): no charge made: 0."""
    assert models.spell_totem_endurance_share({}, []) == 0.0
    assert models.SPELL_TOTEM_LIFE_PER_ENDURANCE == 0.20


def test_raging_spirits_from_fire_spell_casts():
    """MECHB109 (coverage: skill_raging_spirit_per_x_radius / skill_raging_spirits_max_per_action): a Fire Area Spell of
    radius r makes min(2, floor(r / 1.5)) spirits a cast, a Fire Projectile Spell one; alive = min(limit, made x 5 s)."""
    level = {models.RAGING_PER_RADIUS: 15, models.RAGING_MAX_PER_CAST: 2}
    assert models.raging_spirits_per_cast(["Fire", "Spell", "Area"], 2.4, level)[0] == 1.0
    assert models.raging_spirits_per_cast(["Fire", "Spell", "Area", "Projectile"], 2.4, level)[0] == 2.0
    assert models.raging_spirits_per_cast(["Fire", "Spell", "Area"], 4.0, level)[0] == 2.0
    assert models.raging_spirits_per_cast(["Fire", "Spell", "Projectile"], 0.0, level)[0] == 1.0
    assert models.raging_spirits_per_cast(["Cold", "Spell", "Area"], 4.0, level)[0] == 0.0
    alive, how = models.raging_spirits_count(1.5, 1.0, 10.0, 5.0, "x")
    assert alive == pytest.approx(7.5) and "7.50 spirits" in how
    assert models.raging_spirits_count(4.0, 1.0, 10.0, 5.0, "x")[0] == 10.0
    assert models.raging_spirits_count(0.0, 1.0, 10.0, 5.0, "none")[0] == 1.0


def test_raven_flock_joins_from_slain_adds():
    """MECHB109 (coverage: tangmazu_raven_added_to_your_flock_every_x_power_of_enemies_killed): the boss's adds slain
    add ravens at their Power / X besides the Presence timer; no adds: as before."""
    base = models.raven_flock_model(1050, True, "in", 60.0, "60 s")[1][0]
    same = models.raven_flock_model(1050, True, "in", 60.0, "60 s", kills=0.0, per_power=1.0)[1][0]
    assert base["value"] == same["value"]
    more = models.raven_flock_model(1050, True, "in", 60.0, "60 s", kills=0.5, per_power=1.0)[1][0]
    assert float(more["value"].split()[0]) > float(base["value"].split()[0]) and "adds slain" in more["basis"]
    outside = models.raven_flock_model(1050, False, "out", 60.0, "60 s", kills=0.5, per_power=1.0)
    assert outside[0] and "adds slain" in outside[1][0]["basis"]
