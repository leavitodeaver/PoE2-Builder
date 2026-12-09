"""R10 MECHBB4 (MECH-B2): the MECHB2 queue's 1.0 rows and RESEARCH101's R101-66..69 readings, each with its 0.5 path."""
from __future__ import annotations

import pytest

from builder.search import models


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


# ---- R101-66: Shattering Roar deals no damage without a Frozen target (HIGH) ----
def test_r101_66_roar_hits_only_through_a_freeze(rules10):
    roar = {"AverageDamage": 1000.0, "Cooldown": 8.0}
    assert models.shattering_roar_hit_model(roar, 0.0, 0.0, 0.0, "", 20)[0] == 0.0
    dps, _, notes = models.shattering_roar_hit_model(roar, 0.0, 0.0, 0.25, "", 20)
    assert dps == pytest.approx(1000 * 815 / 470 * 0.25 / 3.0)  # only the Frozen share of the presses
    basis = notes[0]["basis"]
    assert "R101-66" in basis and "UNVERIFIED reading of 'Consuming" not in basis


# ---- R101-69: Earthshatter's pillars 6 / 7 / 8 / 9 at levels 7-11 / 12-15 / 16-19 / 20 (MEDIUM-LOW) ----
@pytest.mark.parametrize("level, pillars", [(7, 6), (11, 6), (12, 7), (15, 7), (16, 8), (19, 8), (20, 9), (21, 9), (3, 6)])
def test_r101_69_earthshatter_pillars_by_level(rules10, level, pillars):
    assert models.earthshatter_1_0(6, 6.0, level)[0] == pillars


def test_r101_69_earthshatter_0_5_keeps_six(rules05):
    assert models.earthshatter_1_0(6, 6.0, 20)[:2] == (6, 6.0)


# ---- R101-68 / 1.0.0 line 917: Gas Grenade's 1.8 m cloud growing +30% a second to +80..100% (LOW) ----
def test_r101_68_gas_grenade_cloud_radius(rules10):
    radius, how = models.gas_grenade_cloud_radius_1_0(2.0, 20, 6.0)  # PoB's 0.5 2 m at 20, no area modifiers
    assert radius == pytest.approx(3.1)  # 1.8 x mean(1 + min(0.3 t, 1)) over 6 s = 1.8 x 1.7222
    assert "917" in how and "RE-CHECK at 1.0" in how and "3.24" not in how
    # the build's area modifiers ride along (PoB's radius / 0.5's base); level 1: 1.4 m base, cap +80%
    assert models.gas_grenade_cloud_radius_1_0(2.8, 1, 6.0)[0] == pytest.approx(2 * 1.8 * models.mean_growth(0.3, 0.8, 6))
    # a short-lived cloud doesn't reach its cap: mean 1 + 0.3 x 2 / 2
    assert models.gas_grenade_cloud_radius_1_0(2.0, 20, 2.0)[0] == pytest.approx(1.8 * 1.3)


def test_r101_68_gas_grenade_0_5_unchanged(rules05):
    assert models.gas_grenade_cloud_radius_1_0(2.0, 20, 6.0) == (2.0, "")


def test_mean_growth_edges():
    assert models.mean_growth(0.3, 1.0, 0.0) == 1.0
    assert models.mean_growth(0.2, 0.8, 4.0) == pytest.approx(1.4)  # reaches its cap exactly at 4 s
    assert models.mean_growth(0.2, 0.8, 8.0) == pytest.approx(1 + 0.8 - 0.8 * 4 / 16)


# ---- 1.0.0 lines 871 / 872: Molten Fissure Aftershocks (0.5 s gap, 70% less, a Fissure + its branches one Fissure) ----
def test_871_872_molten_aftershock_rules(rules10):
    for name in ("Volcanic Fissure", "Molten Crash", "Fury of the Mountain", "Forge Hammer", "Starborn Onslaught"):
        gap, less, branches, how = models.molten_aftershock_1_0(name)
        assert (gap, less, branches) == (0.5, 0.3, False) and "871" in how and "RE-CHECK at 1.0" in how
    assert models.molten_aftershock_1_0("Sunder")[:3] == (0.2, 1.0, True)


def test_871_872_molten_aftershock_rules_0_5(rules05):
    assert models.molten_aftershock_1_0("Volcanic Fissure") == (0.2, 1.0, True, "")


def test_872_a_makers_slam_aftershocks_deal_70_less(rules10):
    from dataclasses import replace
    slam = {"Attack", "Slam", "Melee", "Area"}
    hymn = ["Slam Skills you use yourself cause an additional Aftershock"]
    fissure = models.Skill("Volcanic Fissure", group=1, attack=True)
    mods, notes = models.aftershock_model(hymn, {}, fissure, slam, [], {"Two Hand Mace"})
    # the ledger's x2 (Hymn) -> 1 + 0.3: the DPS correction 1.3 / 2; the hits a use stay 2 for the hit readers
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 100 * (1.3 / 2 - 1), "Volcanic Fissure"), 2.0)]
    assert "872" in notes[0]["basis"]
    # a non-maker slam: as before
    sunder = replace(fissure, name="Sunder")
    assert models.aftershock_model(hymn, {}, sunder, slam, [], {"Two Hand Mace"})[0] == [
        models.with_per_use(models.raw_mod("DPS", "MORE", 0.0, "Sunder"), 2.0)]


def test_872_makers_slam_aftershocks_0_5_unchanged(rules05):
    slam = {"Attack", "Slam", "Melee", "Area"}
    hymn = ["Slam Skills you use yourself cause an additional Aftershock"]
    fissure = models.Skill("Volcanic Fissure", group=1, attack=True)
    assert models.aftershock_model(hymn, {}, fissure, slam, [], {"Two Hand Mace"})[0] == [
        models.with_per_use(models.raw_mod("DPS", "MORE", 0.0, "Volcanic Fissure"), 2.0)]


# ---- 1.0.0 line 925: Galvanic Rounds (PoB 0.5's Shockburst Rounds): 30-190%, Shock again, 400% more chance ----
def test_925_galvanic_rounds_damage_by_level(rules10):
    def ratio(level, stat_set="Projectile"):
        skill = models.Skill("Shockburst Rounds", group=2, attack=True, gem_level=level, stat_set=stat_set)
        mods, notes = models.gem_damage_1_0(skill)
        assert not mods or "925" in notes[0]["basis"]
        return 1 + mods[0]["value"] / 100 if mods else 1.0
    assert ratio(20) == pytest.approx(190 / 36, abs=1e-4)  # (raw_mod keeps 2 places of the percent)
    assert ratio(1) == pytest.approx(3.0, abs=1e-4)
    assert 3.0 < ratio(10) < 190 / 36
    assert ratio(20, "Pulse") == pytest.approx(0.0)  # (R101-83: 1.0's Galvanic Rounds has no pulse)
    # the 1.0 name isn't keyed (PoB 0.5's "Galvanic Shards" is 1.0's Shockburst Shards: the names swap)
    assert models.gem_damage_1_0(models.Skill("Galvanic Shards", group=2, attack=True, gem_level=20)) == ([], [])


def test_925_galvanic_rounds_shock(rules10):
    skill = models.Skill("Shockburst Rounds", group=2, attack=True, gem_level=20)
    mods, notes = models.galvanic_rounds_1_0(skill)
    assert mods == [{**models.raw_mod("EnemyShockChance", "MORE", 400.0, "Shockburst Rounds", tag="Galvanic10"),
                     "group": 2}]
    assert "R101-57" in notes[0]["basis"] and "RE-CHECK at 1.0" in notes[0]["basis"]
    assert models.galvanic_rounds_1_0(models.Skill("Galvanic Shards", group=2, attack=True)) == ([], [])


def test_925_galvanic_rounds_0_5(rules05):
    skill = models.Skill("Shockburst Rounds", group=2, attack=True, gem_level=20)
    assert models.galvanic_rounds_1_0(skill) == ([], []) and models.gem_damage_1_0(skill) == ([], [])


# ---- 1.0.0 line 960 (attack part): Molten Blast at 100% of base attack speed and 0.2 s Added Attack Time ----
def test_960_molten_blast_speed_and_added_time(rules10):
    sk = models.Skill(name="Molten Blast", attack=True, speed_mult=1.25, group=2, attack_speed_multiplier=-25)
    mods, notes = models.added_attack_time_1_0(sk)
    assert {"kind": "SkillData", "skill": "Molten Blast", "key": "attackSpeedMultiplier", "value": 0} in [
        {k: m.get(k) for k in ("kind", "skill", "key", "value")} for m in mods]
    # the Added time as PoB's additional_weapon_base_attack_time (Speed BASE, before the speed division)
    assert any(m.get("name") == "Speed" and m.get("type") == "BASE" and m.get("value") == pytest.approx(0.2)
               for m in mods)
    assert "0.2 s Added Attack Time" in notes[0]["basis"] and all(m.get("group") == 2 for m in mods)


def test_960_molten_blast_0_5(rules05):
    sk = models.Skill(name="Molten Blast", attack=True, speed_mult=1.25, group=2, attack_speed_multiplier=-25)
    assert models.added_attack_time_1_0(sk) == ([], [])


# ---- SEARCH68's what-if over-promises (POE2T16922 / 16923): Fiery Death and Mana Flare read at their settled rates ----
def test_mana_flare_standing_rate():
    rows = [{"name": "Fireball", "spell": True, "speed": 0.5, "critChance": 10.0},
            {"name": "Spark", "spell": True, "speed": 4.0, "critChance": 50.0, "hitChanceUse": 100.0},
            {"name": "Mana Flare", "spell": True, "speed": 9.0, "critChance": 100.0},  # (its own row: never a source)
            {"name": "Boneshatter", "speed": 3.0, "critChance": 90.0}]  # (not a spell)
    assert models.mana_flare_standing(rows[:1]) == pytest.approx(0.05)
    assert models.mana_flare_standing(rows) == pytest.approx(1.0)  # (Spark's 2 crits a second, the 1 s cooldown)
    assert models.mana_flare_standing([rows[3]]) == 0.0 and models.mana_flare_standing([]) == 0.0


def test_fiery_death_standing_rate():
    boneshatter = models.Skill("Boneshatter", group=1, attack=True)
    assert models.whatif_corpse_rates([boneshatter], {}) == models.trigger_rate("Fiery Death", 0.0)  # (a lone boss)
    fiery = models.Skill("Fiery Death", group=2, spell=True, triggered=True, corpses=True)
    assert models.whatif_corpse_rates([boneshatter, fiery], {}) == []  # (present: corpse_model rates it)


def test_meta_model_leaves_support_triggered_spells_alone():
    assert {"Mana Flare", "Fiery Death"} <= models.SUPPORT_TRIGGERED_SPELLS


def test_meta_model_skips_every_inbuilt_trigger_spell(monkeypatch):
    # (the manager 05:03) no meta gem triggers an InbuiltTrigger skill (game GrantedEffects ExcludedActiveSkillTypes 49)
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", False)
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", False)
    raw = models.Skill.of({"name": "Elemental Discharge", "group": 2, "spell": True, "triggered": True,
                           "inbuiltTrigger": True})
    assert raw.inbuilt_trigger and models.meta_excluded(raw)
    assert not models.meta_excluded(models.Skill("Comet", group=2, spell=True, triggered=True))
    spark = models.Skill("Spark", group=1, spell=True, cast_time=0.7)
    coc = models.Skill("Cast on Critical", group=2, energy=True)
    comet = models.Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.2)
    stats = {"Speed": 2, "HitChance": 100, "CritChance": 50, "LightningCritAverage": 50000,
             "EnemyAilmentThreshold": 100000}
    alone, _, _ = models.energy_model(models.Inputs(), stats, [spark, coc, comet], spark)
    beside, notes, _ = models.energy_model(models.Inputs(), stats, [spark, coc, comet, raw], spark)
    rate = [m["value"] for m in alone if m.get("key") == "triggerRate"]
    assert [m["value"] for m in beside if m.get("key") == "triggerRate"] == rate  # (Comet's rate kept, not halved)
    assert not any(m.get("skill") == "Elemental Discharge" for m in beside)
    assert all("Elemental Discharge" not in n["label"] for n in notes)


def test_whatif_standing_runs_the_spells_own_model():
    hex_ = models.Skill("Despair", group=3, spell=True)
    curse = models.CurseUse("Despair", 1.0, "cast by hand", by_hand=True, duration=8.0)
    run = lambda s_: models.doom_blast_model(s_, [curse])[0]  # noqa: E731
    standing = models.whatif_standing(models.DOOM_BLAST, [hex_], [3], run, spell=True)
    assert standing == models.trigger_rate(models.DOOM_BLAST, 1 / 8.0)  # (an expiry each 8 s duration)
    assert models.whatif_standing(models.DOOM_BLAST, [hex_], [], run) == models.trigger_rate(models.DOOM_BLAST, 0.0)
    blast = models.Skill(models.DOOM_BLAST, group=3, spell=True, triggered=True)
    assert models.whatif_standing(models.DOOM_BLAST, [hex_, blast], [3], run) == []  # (present: its model's own rate)


# ---- COV76 bt2 (an OVERCOUNT up to x9): Ancestral Spirits from the totems kept up, not the Totem Limit ----
BT2 = {"ManaCost": 91.0, "ManaPerSecondCost": 154.767, "TotemDuration": 10.032, "Speed": 0.6138}


def test_totem_place_rate_is_the_rate_pob_charges_its_cost_at():
    rate, how = models.totem_place_rate(BT2)
    assert rate == pytest.approx(154.767 / 91.0) and "ManaPerSecondCost" in how  # (not its Speed, 0.6138)
    assert models.totem_place_rate({"Speed": 0.6})[0] == 0.0


def test_totems_kept_by_limit_placements_and_charges():
    rate = 154.767 / 91.0
    up, placed, how = models.totems_kept(10, rate, 10.032)
    assert up == pytest.approx(10.0) and placed == pytest.approx(10 / 10.032)  # (re-placed as they expire)
    assert models.totems_kept(10, 0.4, 10.0)[0] == pytest.approx(4.0)  # (placements x duration)
    charged = models.totems_kept(10, rate, 10.0, (0.6, "a timed source"), 3)
    assert charged[0] == pytest.approx(2.0) and "a timed source" in charged[2]  # (0.6 Endurance a second / 3 x 10 s)
    assert models.totems_kept(10, rate, 10.0, (0.0, "none"), 3)[0] == 0.0  # (no source: none raised)
    assert models.totems_kept(10, rate, 0.0)[0] == 10  # (no duration read: kept, labelled)


def test_totem_cost_paid_at_the_replacement_rate():
    rate = models.totem_place_rate(BT2)[0]
    share = models.totem_cost_share(rate, 10 / 10.032)
    assert share == pytest.approx((10 / 10.032) / (154.767 / 91.0))  # (x0.586: not placing nonstop)
    assert models.totem_cost_share(0.0, 0.1) == 1.0
    assert models.totem_place_rate({**BT2, "TotemPlacementSpeed": 1.5})[0] == 1.5  # (PoB's own cost rate first)


def test_totem_count_kept_up_not_the_full_limit():
    shock = models.Skill("Shockwave Totem", group=1, totem_limit=3, totem_limit_own=2)
    old_mods, _ = models.totem_count_model([shock], shock)
    assert old_mods[0]["scale"] == pytest.approx(200.0)  # (3 totems kept up: the old reading)
    mods, notes = models.totem_count_model([shock], shock, (), {}, (3.0, 0.5, "3.00 totems kept up"))
    assert notes[0]["value"] == pytest.approx(1.5) and "the full limit, 3 totems" in notes[0]["basis"]
    assert mods[0]["scale"] == pytest.approx(50.0)  # (1.5 totems on average: 50% more speed)
    none, _ = models.totem_count_model([shock], shock, (), {}, (0.0, 1.0, "no placements"))
    assert none[0]["scale"] == pytest.approx(-100.0) and "Damage" in none[0]["line"]  # (none kept up: no damage)
    one, _ = models.totem_count_model([shock], shock, (), {}, (2.0, 0.5, "2 kept"))
    assert one == []  # (one on average: PoB's own count)
    assert models.totem_count_limit([shock], shock)[1] == 3
    awt = models.Skill("Ancestral Warrior Totem", group=1, totem_limit=10)
    assert models.totem_count_limit([awt], awt) is None  # (its own model: Ancestral Spirits' count)


def test_ancestral_spirits_count_the_totems_kept_up():
    awt = models.Skill("Ancestral Warrior Totem", group=1, totem_limit=10)
    types = [{"name": "Turtle", "CombinedDPS": 3000.0}, {"name": "Hulk", "CombinedDPS": 5000.0}]
    old, _ = models.ancestral_spirits_model(types, awt)
    assert old == pytest.approx(40000.0)  # (the Totem Limit kept up: the old reading, still the None path)
    dps, notes = models.ancestral_spirits_model(types, awt, (), (10.0, 0.31, "10.00 totems kept up"))
    assert dps == pytest.approx(10 * 0.31 * 4000.0)  # (the share its Mana pays)
    assert "40,000 DPS" in notes[0]["basis"] and "x0.310" in notes[0]["basis"]
    assert models.ancestral_spirits_model(types, awt, (), (0.0, 1.0, "no charges"))[0] == 0.0
