"""POBAFIX4 (the manager, 10 Dec 20:48): the PoB-audit's remaining wrong readings (scratch/manager/pobaudit/OPEN_10DEC.tsv)."""

from __future__ import annotations

import pytest

from builder.search import recovery


def test_lose_life_on_kill_counts_once_and_doesnt_net_a_gain_down():
    """POBA4 rank 449 (an OVERCOUNT before): "Lose N% of maximum Life on Kill" is PoB's NEGATIVE LifeOnKill (ModCache
    8519 / 8524), which on_kill clamped at 0, so the loss counted 0 (and netted a positive gain down). Now the gain is
    PoB's sum with the loss added back, and the loss is its own NEGATIVE field, LifeLostOnKill, at all the build's Kills."""
    line = "Lose 2% of maximum Life on Kill"
    adds = (0.25, 0.25, "adds")
    # a loss alone: PoB's LifeOnKill -2% of 3000 = -60
    income = recovery.Income()
    stats = {"Life": 3000.0, "LifeOnKill": -60.0, "Mana": 500.0, "ManaOnKill": 0.0}
    recovery.on_kill(income, stats, [line], adds[0])
    rows = recovery.kill_loss_income(income, [line], 500.0, 0.0, adds, life=3000.0)
    assert income.rates["LifeOnKillRecovery"] == 0.0
    assert income.rates["LifeLostOnKill"] == pytest.approx(-60.0 * 0.25)
    assert "LifeLostOnKill" in recovery.FIELDS["Life"] and "LifeLostOnKill" in recovery.NEGATIVE_FIELDS
    assert income.pool("Life") == 0.0  # (a loss, not event income)
    assert len(rows) == 1 and "Life sustain" in rows[0]["basis"]
    # with a gain beside it ("Recover 3% of maximum Life on Kill" = +90): PoB nets 30; ours 90 gained, 60 lost
    both = recovery.Income()
    recovery.on_kill(both, {**stats, "LifeOnKill": 30.0}, [line, "Recover 3% of maximum Life on Kill"], adds[0])
    recovery.kill_loss_income(both, [line], 500.0, 0.0, adds, life=3000.0)
    assert both.rates["LifeOnKillRecovery"] == pytest.approx(90.0 * 0.25)
    assert both.rates["LifeOnKillRecovery"] + both.rates["LifeLostOnKill"] == pytest.approx(30.0 * 0.25)
    # the Mana twin is unchanged (PoB's ManaOnKill doesn't hold it: ModCache 8520 is a Mana BASE)
    mana = recovery.Income()
    recovery.on_kill(mana, {**stats, "LifeOnKill": 0.0, "ManaOnKill": 20.0}, ["Lose 1% of maximum Mana on Kill"], 0.25)
    assert mana.rates["ManaOnKillRecovery"] == pytest.approx(5.0)
    # no Kills: 0
    none = recovery.Income()
    recovery.kill_loss_income(none, [line], 500.0, 0.0, (0.0, 0.0, ""), life=3000.0)
    assert none.rates["LifeLostOnKill"] == 0.0


def test_cannot_leech_lines_stop_the_flames_leech_of_that_pool():
    """POBA4 rank 478 (an OVERCOUNT before): "Cannot Leech Mana" (and "Cannot Leech or Regenerate Mana", "Cannot Leech")
    stopped PoB's hit Leech only; a Blue Flame of Chayula's Mana Leech (and Mana Drain's, through the same reader) went on."""
    assert recovery.cannot_leech(["Cannot Leech Mana"], "Mana") == "Cannot Leech Mana"
    assert recovery.cannot_leech(["Cannot Leech or Regenerate Mana"], "Mana")
    assert recovery.cannot_leech(["Cannot Leech"], "Mana") and recovery.cannot_leech(["Cannot Leech"], "Life")
    assert not recovery.cannot_leech(["Cannot Leech Mana"], "Life")
    assert not recovery.cannot_leech(["Cannot Leech when on Low Life", "Cannot Leech Life from Critical Hits"], "Life")
    stats = {"Life": 2000.0, "Mana": 1000.0, "LifeLeechInstanceRate": 0.0, "ManaLeechInstanceRate": 0.0,
             "MaxLifeLeechRate": 400.0, "MaxManaLeechRate": 200.0}
    gain = {"FlameLife": 5.0, "FlameMana": 5.0}
    colours = ["All Flames of Chayula that you manifest are Red", "All Flames of Chayula that you manifest are Blue"]
    free = recovery.Income()
    recovery.flame_income(free, stats, 1.0, gain, colours, "test")
    assert free.rates["ManaFlameLeechRecovery"] > 0 and free.rates["LifeFlameLeechRecovery"] > 0
    stopped = recovery.Income()
    recovery.flame_income(stopped, stats, 1.0, gain, [*colours, "Cannot Leech Mana"], "test")
    assert stopped.rates["ManaFlameLeechRecovery"] == 0.0
    assert stopped.rates["LifeFlameLeechRecovery"] == pytest.approx(free.rates["LifeFlameLeechRecovery"])
    assert any("Cannot Leech Mana" in p for p in stopped.parts)


def test_immune_to_maim_stops_the_bosss_maims_feeding_the_slow_charms():
    """POBA4 rank 452 (an OVERCOUNT before): "Immune to Maim" is PoB's MaimImmune, read for display only; the boss's
    Maims still counted as Slows on you (boss_hits.slow_rate, the Slow charms' trigger)."""
    from builder.search import boss_hits, flasks

    assert "MaimImmune" in flasks.deflect_stops(["Immune to Maim"])
    assert "MaimImmune" not in flasks.deflect_stops(["Immune to Maim while Shapeshifted"])
    assert boss_hits.deflect_kept({"_deflect_stops": ("MaimImmune",)}, "Maim")[0] == 0.0
    assert boss_hits.deflect_kept({"_deflect_stops": ("MaimImmune",)}, "Bleed")[0] == 1.0
    stats = {"_boss": "Olroth, Origin of the Fall", "enemySkillTime": 2.0, "EvadeChance": 0.0,
             "EffectiveBlockChance": 0.0}
    plain, plain_how = boss_hits.slow_rate(stats, 0.5)
    immune, immune_how = boss_hits.slow_rate({**stats, "_deflect_stops": ("MaimImmune",)}, 0.5)
    assert plain is not None and immune is not None and immune < plain
    assert "Immune to Maim" in immune_how


def test_crit_only_ailment_magnitude_is_taken_off_the_non_crit_ailments():
    """POBA4 rank 647 (an OVERCOUNT before): PoB's one ailment Magnitude carries Condition:CriticalStrike for crits and
    non-crits alike, so "with Critical Hits" counted on every Poison; the twins (Bleeding, Damaging Ailments) the same."""
    from builder.search import pobafix4

    stats = {"CritChance": 25.0, "CritMultiplier": 2.0, "BleedStackPotential": 2.0, "IgniteStackPotential": 1.0}
    assert pobafix4.noncrit_share("Poison", stats) == pytest.approx(0.75 / (0.75 + 0.5))
    p = 1 - 0.75 ** 2
    assert pobafix4.noncrit_share("Bleed", stats) == pytest.approx((1 - p) / ((1 - p) + 2 * p))
    mods, notes = pobafix4.crit_magnitude_lines(["35% increased Magnitude of Poison you inflict with Critical Hits",
                                                 "15% increased Magnitude of Damaging Ailments you inflict with Critical Hits"],
                                                stats)
    by = {m["keywordFlags"][0]: m["value"] for m in mods}
    assert by["Poison"] == pytest.approx(-50 * 0.6, abs=0.01)
    assert set(by) == {"Poison", "Bleed", "Ignite"} and all(m["name"] == "AilmentMagnitude" for m in mods)
    assert len(notes) == 3
    # all crits: nothing taken back; no crits: all of it
    assert pobafix4.crit_magnitude_lines(["35% increased Magnitude of Poison you inflict with Critical Hits"],
                                         {"CritChance": 100.0, "CritMultiplier": 2.0}) == ([], [])
    none, _ = pobafix4.crit_magnitude_lines(["35% increased Magnitude of Poison you inflict with Critical Hits"], {})
    assert none[0]["value"] == pytest.approx(-35.0)
    assert not pobafix4.crit_magnitude_readers(["35% increased Magnitude of Poison you inflict"])


def test_flat_taken_from_attacks_at_the_bosss_own_mix():
    """POBA4 ranks 139 / 456: PoB counts "N Physical Damage taken from Attack Hits" at 1/2 and "... from Projectile
    Attacks" at 1/4 of every hit (its "Average" enemy damage type); here at the boss's own attack / projectile shares."""
    from builder.search import pobafix4

    lines = ["-40 Physical Damage taken from Attack Hits", "-20 Physical damage taken from Projectile Attacks"]
    mods, notes = pobafix4.attack_flat_lines(lines, "Olroth, Origin of the Fall")
    # Olroth: 86% attacks, 19% projectile attacks
    assert mods[0]["name"] == "PhysicalDamageTakenWhenHit"
    assert mods[0]["value"] == pytest.approx(-40 * (0.86 - 0.5) - 20 * (0.19 - 0.25), abs=0.01)
    # Xesht: 33% attacks, no projectile attacks: the reductions are worth less than PoB's half / quarter
    xesht, _ = pobafix4.attack_flat_lines(lines, "Xesht, We That Are One")
    assert xesht[0]["value"] == pytest.approx(-40 * (0.33 - 0.5) - 20 * (0.0 - 0.25), abs=0.01)
    # the worst case: a reduction at the lowest share, an increase at the highest
    worst, _ = pobafix4.attack_flat_lines(["-40 Physical Damage taken from Attack Hits"], "Pinnacle (worst case)")
    assert worst[0]["value"] == pytest.approx(-40 * (0.28 - 0.5), abs=0.01)
    worse, _ = pobafix4.attack_flat_lines(["+10 Physical Damage taken from Attack Hits"], "Pinnacle (worst case)")
    assert worse[0]["value"] == pytest.approx(10 * (0.86 - 0.5), abs=0.01)
    assert pobafix4.attack_flat_lines(["+10 to Armour"], "The Bodach") == ([], [])
    from builder.search import bosses
    assert set(pobafix4.ATTACK_SHARE) <= set(bosses.PRESETS)


def test_fully_broken_10_raise_scales_with_the_builds_own_effect_lines(monkeypatch):
    """POBA4 rank 78: the game's 1.0 Fully Broken is 25 x (1 + i); PoB's 20 x (1 + X), so X = 0.25 + 1.25 i: our raise
    is 25 + 0.25 i (it was a flat 25: the line counted 20/25 of its value)."""
    from builder.search import models

    monkeypatch.delenv("POE2_RULES", raising=False)  # (1.0, the default)
    assert models.fully_broken_mods() == [models.raw_mod("FullyBrokenArmourEffect", "INC", 25.0)]
    mods = models.fully_broken_mods(["40% increased effect of Fully Broken Armour"])
    assert mods[0]["value"] == pytest.approx(35.0)
    # PoB then gives 20 x (1 + (40 + 35) / 100) = 35 = the game's 25 x 1.4
    assert 20 * (1 + (40 + mods[0]["value"]) / 100) == pytest.approx(25 * 1.4)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.fully_broken_mods(["40% increased effect of Fully Broken Armour"]) == []
