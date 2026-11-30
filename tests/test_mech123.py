"""MECH123 (MECH-A): Repulsion's Fragility on the boss is the curse's 20 x its curse effect there (RESEARCH73 R73-7,
MEDIUM-LOW): the Unique boss's "50% less Curse effect" (PoB's Boss preset, CurseEffectOnSelf MORE -50) leaves 10
Fragility, so the wave's Heavy Stun is x2, not MECH121's x3 (an OVERCOUNT before). Pure Python."""
import pytest

from builder.search import conditions

WAVE_ROW = {"name": conditions.REPULSION_WAVE, "HitChance": 100, "HeavyStunBuildupAvg": 2.0, "PinBuildupAvg": 1.0,
            "FreezeBuildupAvg": 0, "ElectrocuteBuildupAvg": 0, "PhysicalHitAverage": 1000, "CritChance": 0}
BOSS = {"found": True, "inc": 0, "more": 1, "bossInc": 0, "bossMore": 0.5}


def test_the_unique_boss_halves_the_fragility():
    count, how = conditions.repulsion_fragility(BOSS)
    assert count == pytest.approx(10.0) and "10 Fragility" in how and "Unique" in how


def test_curse_effect_modifiers_scale_it_as_pobs_curse_formula():
    # (1 + (INC 50 + boss INC 0) / 100) x MORE 1.2 x the boss's 0.5 = 0.9: 18 Fragility
    count, _ = conditions.repulsion_fragility(dict(BOSS, inc=50, more=1.2))
    assert count == pytest.approx(20 * 1.5 * 1.2 * 0.5)
    # the boss's own INC adds to the curse's INC (CalcPerform 2422)
    assert conditions.repulsion_fragility(dict(BOSS, inc=20, bossInc=10))[0] == pytest.approx(20 * 1.3 * 0.5)
    # no boss halving (a normal monster preset): the full 20
    assert conditions.repulsion_fragility(dict(BOSS, bossMore=1))[0] == pytest.approx(20.0)


def test_no_answer_keeps_the_base_20():
    assert conditions.repulsion_fragility(None) == (20.0, "20 Fragility (its curse effect not read)")
    assert conditions.repulsion_fragility({})[0] == pytest.approx(20.0)


def test_the_wave_takes_x2_on_the_boss_with_the_20_flat_row():
    fill = conditions.repulsion_wave_fill(WAVE_ROW, 0.5, "x", fragility=conditions.repulsion_fragility(BOSS))
    assert fill["HeavyStun"] == pytest.approx(0.5 * 0.02 * 2)  # (1 + 10% x 10)
    assert fill["Pin"] == pytest.approx(0.5 * 0.01)
    assert "x2:" in fill["how"] and "MEDIUM-LOW (R73-7)" in fill["how"]
    assert "row: 20 flat Fragility (the count not a magnitude) x3, 6.00% a hit" in fill["how"]
    # under Pin I-III the x2 goes to the wave's Pin
    pinned = conditions.repulsion_wave_fill(dict(WAVE_ROW, HeavyStunBuildupAvg=0), 0.5, "x", True,
                                            conditions.repulsion_fragility(BOSS))
    assert pinned["Pin"] == pytest.approx(0.5 * 0.01 * 2) and "HeavyStun" not in pinned


def test_at_the_full_20_no_duplicate_row():
    fill = conditions.repulsion_wave_fill(WAVE_ROW, 0.5, "x")
    assert fill["HeavyStun"] == pytest.approx(0.5 * 0.02 * 3) and "row: 20 flat" not in fill["how"]


def test_the_curse_uptime_line_carries_its_tag():
    from builder.search import models

    mod = models.line("1% more Effect of your Curses", -50, skill="Repulsion", tag=models.CURSE_UPTIME_TAG)
    assert mod["tag"] == "CurseUptime" and "tag" not in models.line("1% more Effect of your Curses", -50)
    uses = [models.CurseUse(models.REPULSION, 0.25, "x")]
    mods, _ = models.curse_model(uses, [models.Skill(models.REPULSION)], None)
    assert [m.get("tag") for m in mods if "Effect of your Curses" in str(m)] == ["CurseUptime"]
