"""COV80 (coverage list B, continuing COV79 on cov-r10d): pure tests, no PoB."""


def test_boss_scaling_innates_are_no_effect_rulings_with_a_life_row():
    """RESEARCH101 R101-86: the boss per-level curve selectors and the boss reward tag move nothing on a player minion."""
    from builder.ledger.coverage import INNATE_RULINGS
    for stat in ("set_use_boss_incremental_stats", "set_additional_life_scaling_index", "i_am_boss_of_tier"):
        status, kind, _, why = INNATE_RULINGS[stat]
        assert status == "ledger" and why.startswith("no effect on a player minion")
        assert "R101-86" in why and "checked" in why
    # the one alternative reading kept as a row: the boss Life curve, Life only
    assert "Life only" in INNATE_RULINGS["set_use_boss_incremental_stats"][3]
    assert "RE-CHECK at 1.0" in INNATE_RULINGS["set_additional_life_scaling_index"][3]
