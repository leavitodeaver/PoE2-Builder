"""MECHC84 (RESEARCH78 R78-5, recovery.R78_LEECH's note): PoE2's Leech limits, not PoB's PoE1 ones. PoB's 10%-a-hit cap
lifted (leech_lift_mods), no maximum Leech rate, hits over 40,000 damage leech as 40,000, and the strongest of the live
instances recovers (a crit's whenever one is alive). Pure."""
import pytest

from builder.search import recovery

LIFE = 2000.0
# 4 hits/s, Leech speed x1, an average hit's Leech 400 (PoB's duration 400 / (2% of 2,000) = 10 s), PoB's cap lifted
FAST = {"Life": LIFE, "LifeLeechInstanceRate": 40.0, "LifeLeechDuration": 10.0, "LifeLeechInstances": 40.0,
        "MaxLifeLeechRate": 400.0, "LifeLeechRate": 400.0, "LifeRecoveryRateMod": 1.0, "LifeLeechInstantRate": 0.0,
        "MaxLifeLeechInstance": LIFE * recovery.LEECH_LIFT / 100, "CritChance": 25.0, "CritMultiplier": 3.0,
        "AverageHit": 20000.0}


def test_the_strongest_instance_recovers_without_pobs_caps():
    found = recovery.leech_hits(FAST, "Life")
    # non-crit hits 13,333, crits 40,000 (no 40,000 cut): their Leech 266.7 / 800; 4 alive at a time
    none = 0.75 ** 4
    assert found["strongest"] == pytest.approx(800 * (1 - none) + 800 / 3 * none)
    assert found["average"] == pytest.approx(400.0) and found["cut"] == pytest.approx(1.0)
    # PoB's own: each pass held to 10% of Life (200), stacked 4 a second
    assert found["pob_sum"] == pytest.approx((0.25 * 200 + 0.75 * 200) * 4)
    lost, _single, how = recovery.leech_cuts(FAST, 0.0)["Life"]
    assert lost == pytest.approx(400 - found["strongest"]) and lost < 0  # (an UNDERCOUNT added back)
    assert "the strongest recovering" in how and "a crit's" in how
    rows = recovery.leech_rows(FAST, 0.9)["Life"][3]
    assert rows["strongest"] == pytest.approx(found["strongest"] * 0.1)
    assert rows["pob"] == pytest.approx(min(800 * 0.1, 400.0)) and rows["average"] == pytest.approx(40.0)


def test_hits_over_40000_damage_leech_as_40000():
    big = {**FAST, "AverageHit": 60000.0}  # (hits 40,000, crits 120,000: the crits' Leech x1/3)
    found = recovery.leech_hits(big, "Life")
    assert found["cut"] == pytest.approx(2 / 3)
    assert found["strongest"] == pytest.approx(400 * 40000 / 60000)  # (every instance alike after the cut)
    assert "40,000" in found["how"]


def test_slow_hits_run_whole_and_an_unlifted_cap_is_said():
    slow = {**FAST, "LifeLeechInstances": 5.0}  # (0.5 hits/s: each instance whole)
    found = recovery.leech_hits(slow, "Life")
    assert found["strongest"] == pytest.approx(found["average"]) == pytest.approx(400 * 0.5)
    first = {**FAST, "MaxLifeLeechInstance": 200.0}  # (the lift not yet installed: PoB's amount read as is)
    assert "still on this round" in recovery.leech_hits(first, "Life")["how"]
    assert recovery.leech_hits({**FAST, "LifeLeechDuration": 0.0}, "Life") is None


def test_the_lift_mods_and_the_switch(monkeypatch):
    mods = recovery.leech_lift_mods({**FAST, "ManaLeechInstances": 1.0, "ManaLeechInstanceRate": 5.0,
                                      "ManaLeechRate": 5.0, "MaxManaLeechRate": 50.0})
    assert [m["name"] for m in mods] == ["MaxLifeLeechInstance", "MaxManaLeechInstance"]
    assert all(m["kind"] == "Raw" and m["type"] == "BASE" and m["value"] == recovery.LEECH_LIFT for m in mods)
    assert recovery.leech_lift_mods({}) == []
    assert recovery.leech_lift_mods({**FAST, "LifeLeechRate": 900.0}) == []  # (not PoB's stacked sum: not lifted)
    monkeypatch.setattr(recovery, "R78_LEECH", False)
    assert recovery.leech_lift_mods(FAST) == []
    # MECHC69 / 83's reading: the average instance (1,600 / 4) under PoB's cap: PoB's 400 kept, nothing cut
    assert "Life" not in recovery.leech_cuts(FAST, 0.0)


def test_the_note_shows_the_three_readings():
    income = recovery.Income()
    notes = recovery.leech_income(income, FAST, 1)
    assert income.rates[recovery.LEECH_RESISTED["Life"]] == pytest.approx(recovery.leech_hits(FAST, "Life")["strongest"] - 400)
    one = next(n for n in notes if n["label"] == "One Leech instance at a time*")
    assert "the strongest instance first (with)" in one["value"] and "R78-5" in one["basis"]
    assert "PoB's reading" in one["basis"] and "400.0/s the average instance" in one["basis"]
    boss = next(n for n in notes if n["label"] == "The boss's Leech resistance*")
    assert "no maximum leech rate" in boss["basis"]


def test_a_flames_instance_displaces_the_hits_while_it_runs():
    stats = {"Life": 1000.0, "LifeLeechInstanceRate": 20.0}  # (Leech speed x1)
    gain, red = {"FlameLife": 20}, ["All Flames of Chayula that you manifest are Red"]
    income = recovery.Income()
    income.rates["LifeLeechResisted"] = -50.0
    recovery.flame_income(income, {**stats, "LifeLeechRate": 150.0}, 0.82645, gain, red, "x")
    # 0.826 flames/s x 200 each, less the hits' 100/s for the 82.6% of the fight a flame's instance runs
    assert income.rates["LifeFlameLeechRecovery"] == pytest.approx(0.82645 * 200 - 100 * 0.82645)
    fast = recovery.Income()
    recovery.flame_income(fast, {**stats, "LifeLeechRate": 0.0}, 2.0, gain, red, "x")
    assert fast.rates["LifeFlameLeechRecovery"] == pytest.approx(200.0)  # (one at a time: 200 / s at most)
    strong = recovery.Income()
    recovery.flame_income(strong, {**stats, "LifeLeechRate": 250.0}, 0.82645, gain, red, "x")
    assert strong.rates.get("LifeFlameLeechRecovery", 0.0) == 0.0 and "outruns" in strong.parts[0]
