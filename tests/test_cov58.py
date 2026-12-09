"""COV58 turn 1: Twister's hit interval, Entangle's vine cap and Raise Shield's bash reach marked as read (readers found in the blind probe's ranking)."""
from builder.ledger import coverage
from builder.search import assumptions, models, recovery


def test_cov58_readers_are_marked():
    assert recovery.TWISTER_INTERVAL == 0.66  # (twister_hit_interval_ms 660 at every level)
    assert models.FISSURE_VINES["Entangle"][1] == 3.0  # (3 vines / 1 s each)
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "twister_hit_interval_ms", "Twister") == (
        "model", "model-read-cov58-twister-hit-interval")
    for stat in ("entangle_vines_maximum_number_of_vines_allowed", "entangle_vine_duration_ms"):
        assert coverage.stat_covered(covered, stat, "Entangle") == ("model", "model-read-cov58-entangle-vine-cap")
    assert models.SHIELD_BASH_RANGE == 22.0  # (0.8 m unarmed + Raise Shield's melee_strike_bonus_attack_distance 14)
    assert coverage.stat_covered(covered, "melee_strike_bonus_attack_distance", "Raise Shield") == (
        "model", "model-read-cov58-raise-shield-bash-reach")
    # (TRAIN 170 merge: COVP2's 0523f388d records Parry's strike reach as no effect)
    assert coverage.stat_covered(covered, "melee_strike_bonus_attack_distance", "Parry") == (
        "ledger", "gem-covp2-parry-raise-shield-strike-reach")
    for stat in ("twister_hit_interval_ms", "entangle_vines_maximum_number_of_vines_allowed", "entangle_vine_duration_ms"):
        assert sum(len(v) for s, v in covered.items() if s == stat) == 1  # one entry per stat
    # (TRAIN 170 merge: GEM67 settles Entangle's vine interval: model-gem67-settled-geometry-and-rates)
    assert coverage.stat_covered(covered, "entangle_apply_vines_every_X_ms", "Entangle") == (
        "model", "model-gem67-settled-geometry-and-rates")
    # (COV60: TRAIN 150's MECHB65 takes the Overgrown +3 into the headline and settles the slower expiry as moving no
    # number: items-cov60.yaml; the Overgrown pair was open here before)
    assert coverage.stat_covered(covered, "entangle_duration_speed_+%_when_wet", "Entangle") == (
        "ledger", "gem-cov60-entangle-slower-expiry")


def test_cov58_second_wind_life_is_marked():
    assert assumptions.SECOND_WIND_PCT == 1.0  # (restore_%_life_on_skill_use_per_1000_ms_cooldown 1 at every level)
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "restore_%_life_on_skill_use_per_1000_ms_cooldown", "Second Wind III") == (
        "model", "model-read-cov58-second-wind-life")
    # (the manager, TRAIN 149: GEM43's 65cb036b, in the same train, closes the doubled uses with RESEARCH60 R60-13: they refill
    # one at a time, so PoB's steady rate is right; the pin written before it said "open")
    assert coverage.stat_covered(covered, "support_double_number_of_cooldown_uses", "Second Wind III") == ("ledger", "gem-gem43-second-wind-doubled-uses")
