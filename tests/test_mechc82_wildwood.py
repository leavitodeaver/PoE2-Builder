"""(MECHC82) Wildwood Persistence (recovery.wildwood_persistence) and the player's Full Life fields kept apart from
MECH97's enemy list (conditions.PLAYER_FULL_LIFE_FIELDS). Pure: no PoB."""
import pytest

from builder.search import conditions, objective, recovery

LINE = "10% increased Life Recovery rate per 5% missing Unreserved Life"
STATS = {"enemySkillTime": 1.0, "EvadeChance": 0, "EffectiveBlockChance": 0, "PhysicalTakenHit": 200, "Life": 2000,
         "LifeRegenRecovery": 300.0}


def test_the_bonus_follows_each_hits_missing_share_in_whole_steps():
    """The preset's Physical hits take 200 (10% of 2,000): the missing share runs 10% -> 0, two whole 5% steps for the
    second half: 10% x 0.5 = 5%; averaging the types first (81 a hit, 4%) would have read 0."""
    mods, notes = recovery.wildwood_persistence([LINE], STATS)
    assert mods and mods[0]["scale"] == pytest.approx(10 * recovery.warden_chunks(10.0, 5), abs=1e-4) == 5.0
    assert "below Full Life" in notes[0]["value"] and notes[0]["confidence"] == "MEDIUM"
    # a smaller Unreserved pool: the same hit is 20%: steps 0..4 over 0..20%: 1.5 on average
    smaller = recovery.wildwood_persistence([LINE], {**STATS, "LifeUnreserved": 1000})[0][0]["scale"]
    assert smaller == pytest.approx(10 * recovery.warden_chunks(20.0, 5), abs=1e-4) == pytest.approx(15.0)
    # a hit under one step: 0
    assert recovery.wildwood_persistence([LINE], {**STATS, "PhysicalTakenHit": 90})[0] == []


def test_no_bonus_without_missing_life_or_with_chaos_inoculation():
    assert recovery.wildwood_persistence([LINE], {**STATS, "PhysicalTakenHit": 0})[0] == []
    assert recovery.wildwood_persistence([LINE], {**STATS, "ChaosInoculation": True})[0] == []
    assert recovery.wildwood_persistence(["other"], STATS) == ([], [])
    off = recovery.wildwood_persistence([LINE], STATS, {recovery.WILDWOOD_ENTRY})
    assert off[0] == [] and off[1][0]["value"] == "not counted"


def test_the_players_full_life_fields_keep_chaos_inoculation():
    """MECH97's enemy FULL_LIFE_FIELDS replaced the player's list at import: the player readers lost ChaosInoculation."""
    assert "ChaosInoculation" in conditions.PLAYER_FULL_LIFE_FIELDS
    assert "ChaosInoculation" not in objective.RECOVERY_INPUTS  # (why the player readers need it from this list)
    assert "AverageHit" in conditions.FULL_LIFE_FIELDS  # (MECH97's enemy list, untouched)
