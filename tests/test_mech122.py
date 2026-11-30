"""MECH122 (MECH-A): Bloodhound's Mark's Blood Loss buildup reads the boss's Heavy Stun bar a point of damage from PoB's
own threshold (the bridge's HeavyStunPerDamage), not back from the main skill's hits, so a main skill whose own hits
build no stun (Boneshatter's Initial Strike, Wing Blast: -100%; Conditions.evidence's 0 for their Shockwave) still
fills the bar with Blood Loss; and Conditions' evidence fetches the fields the Blood Loss reader needs (Charged Mark's
ground at a Bloodhound's Mark's Activations read none for ANY main skill); the Heavy Stun readers take out only the Cold
PoB itself counted (none: ColdCannotHeavyStun), not Cold a second time; Repulsion Wave's own Shocks. Pure: no engine."""

from __future__ import annotations

import pytest

from builder.search import conditions, models


def _stats(**over) -> dict:
    s = {"BleedDPS": 10_000.0, "HeavyStunBuildupAvg": 2.0, "CritChance": 0.0, "PhysicalHitAverage": 1_000.0,
         "HeavyStunHitMult": 1.0, "Speed": 2.0, "HitChance": 100.0}
    s.update(over)
    return s


def test_the_fill_reads_pobs_bar_per_damage():
    # 10,000 Bleed DPS x 300% x 0.001% of the bar a point = 30% of the bar a second
    fill, how = models.bloodhound_fill(_stats(HeavyStunPerDamage=0.001))
    assert fill == pytest.approx(10_000 * 3.0 * 0.001 / 100)
    assert "isn't a Hit" in how


def test_a_main_skill_whose_hits_build_no_stun_still_fills_by_blood_loss():
    # Boneshatter's Initial Strike: PoB's HeavyStunBuildupAvg 0 (its -100%); before, no Blood Loss buildup at all
    s = _stats(HeavyStunBuildupAvg=0.0, HeavyStunHitMult=0.0)
    assert models.bloodhound_fill(s)[0] == 0.0  # (the old derivation, the field absent)
    assert models.bloodhound_fill({**s, "HeavyStunPerDamage": 0.001})[0] == pytest.approx(0.3)


def test_without_the_field_the_old_derivation_stands():
    s = _stats()
    weight = 1_000.0 * models.HEAVY_STUN_PHYSICAL
    assert models.bloodhound_fill(s)[0] == pytest.approx(10_000 * 3.0 * (2.0 / 100) / weight)


def test_no_bleed_no_fill():
    assert models.bloodhound_fill(_stats(BleedDPS=0.0, HeavyStunPerDamage=0.001))[0] == 0.0


def test_blood_loss_is_the_whole_bar_under_a_stun_set_main():
    # OWN_STUN_ZERO (a STUN_SETS main): the main skill's own hits count none, so Blood Loss builds all of the bar
    s = _stats(HeavyStunPerDamage=0.001, **{models.OWN_STUN_ZERO: True})
    share, _ = models.blood_loss_share(s)
    assert share == pytest.approx(1.0)


def test_evidence_fetches_the_blood_loss_fields():
    for field in ("BleedDPS", "HeavyStunPerDamage", "HeavyStunHitMult"):
        assert field in conditions.EVIDENCE_FIELDS
    assert "HeavyStunPerDamage" in models.MODEL_FIELDS


def test_the_wave_shocks_at_its_detonations():
    # 6a7a3e26b8's wave (probe POE2T6844): 0.56% Shock a hit at 0.32 waves a second
    row = {"name": "Repulsion Wave", "HitChance": 100, "ShockChancePerHit": 0.5585, "ShockDuration": 4.0,
           "ShockEffectMod": 1.0}
    got = conditions.repulsion_wave_shock(row, 0.317, "the curse's share x the hits on the boss")
    assert got is not None
    name, hits, chance, duration, mag, how = got
    assert name == conditions.REPULSION_WAVE
    assert hits == pytest.approx(0.317) and chance == pytest.approx(0.005585)
    assert duration == 4.0 and mag == pytest.approx(conditions.SHOCK_BASE_MAGNITUDE)
    assert "0.32 hits/s" in how


def test_no_shock_chance_or_no_waves_no_source():
    row = {"HitChance": 100, "ShockChancePerHit": 0.0}
    assert conditions.repulsion_wave_shock(row, 0.3, "") is None
    assert conditions.repulsion_wave_shock({**row, "ShockChancePerHit": 1.0}, 0.0, "") is None


def test_the_wave_shock_caps_at_the_shock_maximum():
    row = {"HitChance": 50, "ShockChancePerHit": 10.0, "ShockEffectMod": 10.0}
    _, hits, _, duration, mag, _ = conditions.repulsion_wave_shock(row, 0.4, "", top=50.0)
    assert hits == pytest.approx(0.2) and mag == 50.0
    assert duration == conditions.AILMENT_DURATION["Shock"]


def test_no_second_cold_cut_when_pob_counted_no_cold():
    # a spell (top-level averages there): 40% of its hit Cold, which PoB's buildup already left out (ColdCannotHeavyStun:
    # its HeavyStunColdShare 0); the old weighting took the 40% out again (an UNDERCOUNT)
    spell = {"HeavyStunBuildupAvg": 1.0, "Speed": 2.0, "HitChance": 100.0, "ColdHitAverage": 400.0,
             "LightningHitAverage": 600.0, "HeavyStunColdShare": 0.0}
    assert models.stun_uncold(spell) == 1.0
    assert models.stun_uncold({k: v for k, v in spell.items() if k != "HeavyStunColdShare"}) == pytest.approx(0.6)
    full = models.heavy_stun_rate({**spell, "_main_share": None})[0]
    cut = models.heavy_stun_rate({**spell, "HeavyStunColdShare": 0.4, "_main_share": None})[0]
    assert 0 < cut < full


def test_a_thorns_row_takes_pobs_cold_share():
    row = {"HeavyStunBuildupAvg": 10.0, "PhysicalHitAverage": 100.0, "HeavyStunColdShare": 0.5}
    half = models.thorns_fills(row, 1.0, "")["HeavyStun"]
    whole = models.thorns_fills({**row, "HeavyStunColdShare": 0.0}, 1.0, "")["HeavyStun"]
    assert half == pytest.approx(whole / 2)


def test_an_attacks_armour_break_reads_its_hands():
    # an attack: no top-level per-type averages (PoB's passes write MainHand / OffHand); before, 0 damage to break with
    attack = {"CritChance": 50.0, "MainHand.PhysicalHitAverage": 1000.0, "MainHand.PhysicalCritAverage": 2000.0,
              "OffHand.PhysicalHitAverage": 600.0, "OffHand.PhysicalCritAverage": 1200.0,
              "MainHand.ColdHitAverage": 400.0}
    assert conditions._hit_average(attack, ("Physical",)) == pytest.approx(0.5 * 800.0 + 0.5 * 1600.0)
    assert conditions._hit_average(attack, ("Physical",), crit_only=True) == pytest.approx(1600.0)
    # a useRates row carries no hand crit: its hand hit stands for the crit (the lower reading)
    row = {"CritChance": 100.0, "MainHand.PhysicalHitAverage": 1000.0}
    assert conditions._hit_average(row, ("Physical",)) == pytest.approx(1000.0)


def test_a_spells_top_level_stands():
    spell = {"CritChance": 0.0, "PhysicalHitAverage": 300.0, "FireHitAverage": 700.0, "MainHand.PhysicalHitAverage": 9e9}
    assert conditions._hit_average(spell, ("Physical",)) == pytest.approx(300.0)
    assert conditions._hit_average(spell, conditions.BREAK_DAMAGE["hit"]) == pytest.approx(1000.0)
    assert conditions._hit_average({}, ("Physical",)) == 0.0


def test_an_armour_break_line_breaks_on_an_attack():
    attack = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 0.0, "MainHand.PhysicalHitAverage": 1000.0}
    per_second, _, _, how = conditions._armour_break_source("Break Armour equal to 10% of Physical Damage dealt", attack)
    assert per_second == pytest.approx(0.1 * 1000.0 * 2.0)
    assert "evidence" not in how
    for field in ("MainHand.PhysicalHitAverage", "OffHand.PhysicalCritAverage"):
        assert field in conditions.EVIDENCE_FIELDS


def test_typed_averages_read_an_attacks_hands():
    attack = {"MainHand.FireHitAverage": 1000.0, "MainHand.FireCritAverage": 3000.0, "OffHand.FireHitAverage": 600.0}
    fire = models.typed_averages(attack)["Fire"]
    assert fire == (pytest.approx(800.0), pytest.approx((3000.0 + 600.0) / 2))
    spell = {"FireHitAverage": 500.0, "MainHand.FireHitAverage": 9e9}
    assert models.typed_averages(spell)["Fire"] == (500.0, 0.0)
    assert conditions._typed_averages(attack) == models.typed_averages(attack)


def test_spectral_fire_reads_an_attacks_fire_hit():
    # Fairgraves' Curse is for Attack Hits: the ramp row read "no Fire hit read" on every attack before (top level empty)
    stats = {"IgniteDPS": 1000.0, "IgniteDuration": 4.0, "IgniteEffMult": 0.5, "CombinedDPS": 10_000.0,
             "MainHand.FireHitAverage": 20_000.0}
    line = next(t for t in ("Attack Hits inflict Spectral Fire for 8 seconds",) if models.SPECTRAL_FIRE.match(t))
    _, notes = models.spectral_fire_mods([line], stats, True)
    assert "no Fire hit read" not in notes[0]["basis"]
    assert "x1.11 on the Ignite" in notes[0]["basis"]  # (k = 1000 x 4 / 20000 = 0.2, x0.5 = 0.1: 1 / 0.9)

def test_aggravates_crit_bleed_reads_an_attacks_hands():
    # an attack's Physical hit and crit live on its hands; before, k (crit Bleed over a hit's) read 1 there
    texts = ["9% chance to Aggravate Bleeding on targets you Hit with Attacks"]
    base = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 50.0, "BleedChancePerHit": 60.0, "BleedDuration": 5.0}
    top = models.aggravate_model(texts, {**base, "PhysicalHitAverage": 1000.0, "PhysicalCritAverage": 3000.0}, {"Attack"})
    hands = models.aggravate_model(texts, {**base, "MainHand.PhysicalHitAverage": 1000.0,
                                           "MainHand.PhysicalCritAverage": 3000.0}, {"Attack"})
    flat = models.aggravate_model(texts, {**base, "MainHand.PhysicalHitAverage": 1000.0,
                                          "MainHand.PhysicalCritAverage": 1000.0}, {"Attack"})
    assert top[0] and hands[0] == top[0]
    assert flat[0] != hands[0]  # (k = 1: the crit Bleed's extra gone, as every attack read it before)
