"""COV74: R95-4 on COV72's Haemocrystals model (engine-free; no PoB boot)."""
import math

import pytest

from builder.search import models


def test_haemocrystals_keep_their_old_reading_with_nothing_set():
    """With no modifiers and no Armour the model is COV72's (test_cov72 pins the numbers)."""
    dps, notes = models.haemocrystals_model(2.0, 5.0, 10000.0, 0.3)
    consumes, each = 1 / 1.5, 0.08 * 10000.0 * 4.5
    assert dps == pytest.approx(consumes * 4 * (1.3 / 2.5) ** 2 * each)


def test_haemocrystals_scale_with_your_modifiers_and_area_and_lose_to_the_bosss_armour():
    """(R95-4) generic Damage / Physical modifiers x the crystal's base; Area of Effect grows the 1 m radius
    (sqrt of the area factor); each Physical hit loses A / (A + 10 x hit) to the boss's Armour, at most 75%."""
    consumes, base = 1 / 1.5, 0.08 * 10000.0 * 4.5
    dps, notes = models.haemocrystals_model(2.0, 5.0, 10000.0, 0.3, scale=2.0, area_inc=44.0, armour=5000.0)
    radius = 1.0 * math.sqrt(1.44)
    raw = base * 2.0
    cut = 5000.0 / (5000.0 + 10 * raw)
    assert dps == pytest.approx(consumes * 4 * ((radius + 0.3) / 2.5) ** 2 * raw * (1 - cut))
    basis = notes[0]["basis"]
    unarmoured = consumes * 4 * ((radius + 0.3) / 2.5) ** 2 * raw
    assert f"without the boss's Armour +{unarmoured:,.1f} DPS" in basis
    unscaled = consumes * 4 * (1.3 / 2.5) ** 2 * base * (1 - 5000.0 / (5000.0 + 10 * base))
    assert f"unscaled by your modifiers (the 'equal to' read as fixed) +{unscaled:,.1f}" in basis
    assert "R95-4" in basis


def test_haemocrystals_armour_cut_is_capped_at_the_monster_cap():
    dps, _ = models.haemocrystals_model(2.0, 5.0, 10.0, 2.0, armour=1e12)  # (every crystal reaches: reach 1)
    assert dps == pytest.approx((1 / 1.5) * 4 * 0.08 * 10.0 * 4.5 * (1 - models.HAEMO_ARMOUR_CAP))
    assert models.HAEMO_ARMOUR_CAP == 0.75


def test_the_haemocrystals_hook_reads_modsums_and_the_bosss_armour(monkeypatch):
    """assumptions.haemocrystals_crystals passes PoB's unflagged Damage / Physical / Area sums and the config's Armour
    (0 under a Full Break box; less a set Armour Break). (PBEXPORT8: the 0.5 model, under the 0.5 rules; 1.0's is
    haemocrystals_model_10, tests/test_pbexport8_haemocrystals_10.py)"""
    from builder.search import assumptions

    monkeypatch.setenv("POE2_RULES", "0.5")

    class Fake:
        def __init__(self, config):
            self.config = config
            self.stats = {"SkillDPS": [{"name": "Best Bleed DPS", "dps": 10000.0}]}

        def call(self, name, **kw):
            if name == "getConfig":
                return {"input": self.config}
            if name == "sourceLines":
                return {"lines": [{"text": "30% increased Area Damage"}, {"text": "20% increased Damage with Hits"},
                                  {"text": "40% increased Attack Area Damage"},
                                  {"text": "50% increased Damage with Hits against Ignited Enemies"}]}
            assert name == "stats"
            return {"Speed": 2.0, "HitChance": 100.0, "BleedDuration": 5.0, "ModSum:INC:Damage": 60.0,
                    "ModSum:INC:PhysicalDamage": 40.0, "ModSum:MORE:Damage": 0.0, "ModSum:MORE:PhysicalDamage": 10.0,
                    "ModSum:INC:AreaOfEffect": 44.0, "ModSum:MORE:AreaOfEffect": 0.0}

    got, _ = assumptions.haemocrystals_crystals(Fake({"enemyArmour": 5000.0}), {})
    want, _ = models.haemocrystals_model(2.0, 5.0, 10000.0, assumptions_radius({}), scale=2.5 * 1.1, area_inc=44.0,
                                         armour=5000.0)
    assert got == pytest.approx(want)
    broken, _ = assumptions.haemocrystals_crystals(
        Fake({"enemyArmour": 5000.0, "conditionEnemyArmourBroken": True}), {})
    assert broken == pytest.approx(models.haemocrystals_model(
        2.0, 5.0, 10000.0, assumptions_radius({}), scale=2.75, area_inc=44.0, armour=0.0)[0])
    part, _ = assumptions.haemocrystals_crystals(
        Fake({"enemyArmour": 5000.0, "conditionEnemyArmourBroken": True, "multiplierArmourBreak": 2000}), {})
    assert part == pytest.approx(models.haemocrystals_model(
        2.0, 5.0, 10000.0, assumptions_radius({}), scale=2.75, area_inc=44.0, armour=3000.0)[0])
    assert broken > part > got


def assumptions_radius(stats):
    from builder.search import bosses
    return bosses.hit_radius(stats)[0]


def test_a_charge_of_one_of_several_kinds_gives_each_kind_its_share():
    """(COV74) "a Power, Frenzy, or Endurance Charge" is ONE charge: each kind 1/3 of the events; "and" lists all."""
    kill = "13% chance to gain a Power, Frenzy, or Endurance Charge on kill"
    still = "Gain a Frenzy, Endurance, or Power Charge once per second while you are Stationary"
    for kind in models.CHARGE_KINDS:
        assert models.one_of_charge_share(kill, kind) == pytest.approx(1 / 3)
        assert models.one_of_charge_share(still, kind) == pytest.approx(1 / 3)
        assert models.one_of_charge_share("Steal Power, Frenzy, and Endurance Charges on Hit", kind) == 1.0
    assert models.one_of_charge_share("Gain a Frenzy or Power Charge on Hit", "Frenzy") == 0.5
    assert models.one_of_charge_share("Gain a Frenzy or Power Charge on Hit", "Endurance") == 1.0  # (not named)
    assert models.one_of_charge_share("10% chance to gain an Endurance Charge on kill", "Endurance") == 1.0


def test_an_enemys_charge_gain_is_not_yours():
    assert models.enemy_gains_charge("Enemies Hitting you have 10% chance to gain an Endurance,  Frenzy or Power Charge")
    assert not models.enemy_gains_charge("Nearby Allies and Enemies Share Charges with you Enemies Hitting you have 10% "
                                         "chance to gain an Endurance,  Frenzy or Power Charge")
    assert not models.enemy_gains_charge("13% chance to gain a Power, Frenzy, or Endurance Charge on kill")


def test_the_charge_reader_still_overcounts_until_mech_c_takes_the_hook():
    """Pins TODAY's conditions._charge_rate (MECH-C's): each kind reads the whole chance. When MECH-C takes the routed
    hook (scratch/cov74/charge_hook.patch) this test flips to 1/3 (and the enemy line to None)."""
    from builder.search import conditions
    stats = {"_kills": (1.0, 1.0, "1 kill/s"), "Speed": 2.0}
    got = conditions._charge_rate("13% chance to gain a Power, Frenzy, or Endurance Charge on kill", "Power", stats)
    assert got is not None and got[0] in (pytest.approx(0.13), pytest.approx(0.13 / 3))


def test_a_charms_own_charge_on_kill_follows_the_adds_killed():
    from builder.search import flasks

    raw = "Beira's Anguish\nDousing Charm\nUsed when you become Ignited\n25% Chance to gain a Charge when you kill an enemy"
    assert flasks.local_kill_charges(raw, flasks.Charges(add_kills=0.4)) == pytest.approx(0.1)
    assert flasks.local_kill_charges(raw, flasks.Charges()) == 0.0  # (a lone boss: no kills)
    assert flasks.local_kill_charges("Dousing Charm\nUsed when you become Ignited", flasks.Charges(add_kills=1.0)) == 0.0


def test_the_crystals_read_the_builds_unconditional_area_and_hit_damage_lines():
    """(COV74) PoB flags 'Area Damage' / 'Damage with Hits', which the unflagged ModSum misses: the plain lines are read;
    Attack / Spell Area Damage and conditional forms are not."""
    total, how = models.haemo_flagged_inc(["30% increased Area Damage", "10% reduced Area Damage",
                                           "20% increased Damage with Hits", "40% increased Attack Area Damage",
                                           "50% increased Damage with Hits against Ignited Enemies", "12% increased Damage"])
    assert total == pytest.approx(40.0)
    assert "+20% Area Damage" in how and "+20% Damage with Hits" in how
    assert models.haemo_flagged_inc([]) == (0.0, "no Area Damage / Damage with Hits lines")
