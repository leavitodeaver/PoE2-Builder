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


# (MECH123 item 2, for GEM: riven_armour / broken_stance read the boss's Physical mitigation off the main skill's hit;
# an attack's per-type averages sit on its hands only, probe POE2T6878)
def test_an_attacks_physical_hit_is_read_from_its_hands():
    from builder.search import assumptions

    # (POE2T6878's High Velocity Rounds: MainHand only, CritChance and the stored average at the top level)
    hvr = {"CritChance": 12.32, "PhysicalStoredCombinedAvg": 11418.3992, "MainHand.PhysicalHitAverage": 7660.4019,
           "MainHand.PhysicalCritAverage": 33351.6704}
    after, before = assumptions.main_physical_hit(hvr)
    assert after == pytest.approx(7660.4019 * 0.8768 + 33351.6704 * 0.1232) and before == pytest.approx(11418.3992)
    assert after / before == pytest.approx(0.948, abs=0.001)  # (was "no Physical hit": x1.00)
    # dual wielding: the hands' mean
    two = dict(hvr, **{"OffHand.PhysicalHitAverage": 5000.0, "OffHand.PhysicalCritAverage": 20000.0})
    assert assumptions.main_physical_hit(two)[0] == pytest.approx(
        (7660.4019 + 5000) / 2 * 0.8768 + (33351.6704 + 20000) / 2 * 0.1232)
    # a spell's top level stands; no Physical hit anywhere reads 0 (the readers' labelled x1.00)
    spell = {"CritChance": 0, "PhysicalStoredCombinedAvg": 100.0, "PhysicalHitAverage": 80.0,
             "MainHand.PhysicalHitAverage": 999.0}
    assert assumptions.main_physical_hit(spell) == (pytest.approx(80.0), pytest.approx(100.0))
    assert assumptions.main_physical_hit({"CritChance": 5, "FireHitAverage": 50.0})[0] == 0
    assert all(f in assumptions.PHYSICAL_TAKEN_FIELDS for f in ("MainHand.PhysicalHitAverage",
                                                               "OffHand.PhysicalCritAverage", "PhysicalCritAverage"))


def test_the_curse_uptime_line_carries_its_tag():
    from builder.search import models

    mod = models.line("1% more Effect of your Curses", -50, skill="Repulsion", tag=models.CURSE_UPTIME_TAG)
    assert mod["tag"] == "CurseUptime" and "tag" not in models.line("1% more Effect of your Curses", -50)
    uses = [models.CurseUse(models.REPULSION, 0.25, "x")]
    mods, _ = models.curse_model(uses, [models.Skill(models.REPULSION)], None)
    assert [m.get("tag") for m in mods if "Effect of your Curses" in str(m)] == ["CurseUptime"]


def test_each_hand_uses_its_own_crit_and_stored_hit():
    from builder.search import assumptions

    # (a skill combining dual-wield hits: PoB's top-level stored average is the hands' SUM, so each hand's own is read)
    stats = {"CritChance": 50, "PhysicalStoredCombinedAvg": 300.0,
             "MainHand.PhysicalHitAverage": 100.0, "MainHand.PhysicalCritAverage": 200.0, "MainHand.CritChance": 0,
             "MainHand.PhysicalStoredCombinedAvg": 125.0,
             "OffHand.PhysicalHitAverage": 80.0, "OffHand.CritChance": 100, "OffHand.PhysicalStoredCombinedAvg": 175.0}
    after, before = assumptions.main_physical_hit(stats)
    assert after == pytest.approx((100.0 + 80.0) / 2)  # (the off hand's crit average missing: its hit, the lower reading)
    assert before == pytest.approx((125.0 + 175.0) / 2)


def test_light_stuns_read_an_attacks_hands():
    from builder.search import bosses, models

    life = bosses.of({}).life
    attack = {"Speed": 2.0, "HitChance": 100, "CritChance": 0, "MainHand.PhysicalHitAverage": life * 0.2}
    rate, how = models.light_stun_rate(attack)
    assert rate == pytest.approx(2.0 * min(0.2 * 1.5, 1.0)) and "Light Stun chance" in how
    # (before: the empty top level read a 0 hit, "under the 15% floor")
    assert models.light_stun_rate({**attack, "MainHand.PhysicalHitAverage": 0})[0] == 0
    assert all(f in models.MODEL_FIELDS for f in ("MainHand.PhysicalHitAverage", "OffHand.ColdCritAverage"))


def test_an_attacks_average_hit_comes_from_its_hands():
    from builder.search import models

    # (Moment of Vulnerability's visage dies after Life / hit hits: an attack read no hit, so it lived its whole duration)
    assert models.average_hit({"AverageHit": 500.0, "MainHand.AverageHit": 9.0}) == 500.0
    assert models.average_hit({"MainHand.AverageHit": 10825.5661}) == pytest.approx(10825.5661)  # (POE2T6878's HVR)
    assert models.average_hit({"MainHand.AverageHit": 100.0, "OffHand.AverageHit": 300.0}) == pytest.approx(200.0)
    assert models.average_hit({}) == 0.0
    lasts = models.mov_visage_life(5000.0, models.average_hit({"MainHand.AverageHit": 20000.0}), 2.0, 4.0)
    assert lasts[0] == pytest.approx(0.5)  # (was 4.0: "the main skill's hit not read")


def test_esh_prowess_reads_an_attacks_hand_hit():
    from builder.search import models

    # (an attack: the Lightning figures and AverageHit on MainHand only; before, the top-level AverageHit read 0 and
    # the Lucky gain was dropped)
    lo, hi, lucky = 10.0, 110.0, 1.0
    avg = (lo + hi) / 2 + lucky * (hi - lo) / 6
    hand = {"MainHand.LightningStoredHitMin": lo, "MainHand.LightningStoredHitMax": hi,
            "MainHand.LightningStoredHitAvg": avg, "MainHand.LightningHitAverage": avg, "CritChance": 0.0,
            "MainHand.AverageHit": avg}
    twister = models.Skill(name="Twister", group=1, attack=True)
    mods, _ = models.esh_lucky_model(twister, hand)
    assert 1 + mods[0]["value"] / 100 == pytest.approx(85 / (10 + 200 / 3), rel=1e-4)
    assert "MainHand.AverageHit" in models.ESH_FIELDS
