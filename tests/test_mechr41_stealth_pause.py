"""MECHR41 row 1 (RESEARCH128 F1(a), HIGH; KeywordPopups Stealth 1098): Skill Cooldowns don't recover for the WHOLE
time in Stealth, and Traps don't break it. A Trap main's Stealth lasts its throws made in it, then the wait for a
breaker; the pause cuts every cooldown skill's recovery by the Stealth share of the fight, and the regain adds a whole
use an entry over PoB's cut rate. Pure tests (mechr1.stealth_trap_time / stealth_breaker / stealth_cooldown_pause /
stealth_trap_regain)."""
import pytest

from builder.search import mechr1

# (real PoB POE2T32807: Fire Trap's row, cooldown 6 s, 3 stored uses; its throw skill's cast rate 1.091/s)
FIRE = {"name": "Fire Trap", "speed": 1 / 6, "castRate": 1.091286, "cooldown": 6.0, "storedUses": 3}
THROW = 1 / 1.091286


def test_breaker_skips_traps_marks_and_non_breaking_skills():
    assert mechr1.stealth_breaker([("Gas Trap", ["ThrowsTrap", "Spell"], False),
                                   ("Sniper's Mark", ["Mark", "Spell"], False),
                                   ("Parry", ["Attack", "DoesNotBreakStealth"], False),
                                   ("Herald of Ice", ["Persistent", "Buff"], False)]) is None
    assert mechr1.stealth_breaker([("Parry", ["Attack", "DoesNotBreakStealth"], False),
                                   ("Spark", ["Spell", "Projectile"], False)]) == "Spark"
    assert mechr1.stealth_breaker([("Raging Spirit", [], True)]) == "Raging Spirit"  # (a minion's Hit breaks it)


def test_stealth_time_from_the_throws_and_the_break():
    sec, how = mechr1.stealth_trap_time(1, THROW, "Spark", 0.0)
    assert sec == pytest.approx(THROW) and "broken by using Spark" in how
    sec, how = mechr1.stealth_trap_time(3, THROW, None, 0.25, "boss cadence")
    assert sec == pytest.approx(3 * THROW + 4.0) and "landing Hit" in how
    sec, how = mechr1.stealth_trap_time(2, THROW, None, 0.0)
    assert sec == pytest.approx(2 * THROW) and "UNVERIFIED" in how


def test_pause_cuts_every_cooldown_but_shadowstep():
    mods, (note,), share = mechr1.stealth_cooldown_pause(0.1, 2.0, "x", ["Shadowstep"])
    assert share == pytest.approx(0.2)
    glob, back = mods
    assert glob["name"] == "CooldownRecovery" and glob["type"] == "MORE" and "skill" not in glob
    assert glob["value"] == pytest.approx(-20.0)
    assert back["skill"] == "Shadowstep" and (1 - 0.2) * (1 + back["value"] / 100) == pytest.approx(1.0, abs=1e-3)
    assert note["value"] == "x0.800 recovery"
    assert mechr1.stealth_cooldown_pause(0.0, 2.0, "x", []) == ([], [], 0.0)


def test_regain_matches_mechr37_for_one_throw_and_shrinks_with_a_longer_stealth():
    k37 = (1 / 6 + 0.1 * (1 - THROW / 6)) / (1 / 6)
    mods, (note,) = mechr1.stealth_trap_regain("Fire Trap", True, FIRE, 0.1, "Shroud", seconds=THROW)
    assert mods[0]["value"] == pytest.approx(100 * (k37 - 1), abs=0.01)
    # (three throws banked for the sequence + the boss's Hit 4 s later: the cooldown paused 6.75 s an entry)
    long = 3 * THROW + 4.0
    mods, (note,) = mechr1.stealth_trap_regain("Fire Trap", True, FIRE, 0.1, "Shroud", seconds=long)
    k = (1 / 6 * (1 - 0.1 * long) + 0.1) / (1 / 6)
    assert 1 + mods[0]["value"] / 100 == pytest.approx(k, abs=1e-4) and k < k37


def test_regain_over_the_paused_speed_any_round():
    # (the pause mod applied this round: PoB's Speed = raw x (1 - S); whether last round held it or not, the throws a
    # second come out the same: MECHR37's raw x its factor for one throw)
    s = 0.1 * THROW
    k37 = (1 / 6 + 0.1 * (1 - THROW / 6)) / (1 / 6)
    for held, row in ((0.0, FIRE), (s, {**FIRE, "speed": (1 / 6) * (1 - s)})):
        mods, _ = mechr1.stealth_trap_regain("Fire Trap", True, row, 0.1, "Shroud", seconds=THROW, held=held,
                                             paused=True)
        k = 1 + mods[0]["value"] / 100
        assert (1 / 6) * (1 - s) * k == pytest.approx((1 / 6) * k37, rel=1e-4)


def test_a_long_stealth_can_cost_throws():
    # (no pause mod this round: the factor goes below 1 when the paused recovery outweighs the regained use)
    long = 3 * THROW + 4.0
    mods, _ = mechr1.stealth_trap_regain("Fire Trap", True, FIRE, 0.1, "Shroud", seconds=long)
    assert mods[0]["value"] < 0
