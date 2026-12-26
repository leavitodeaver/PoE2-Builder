"""R10 MECHBB4 (MECH-B2): the MECHB2 queue's 1.0 rows and RESEARCH101's R101-66..69 readings, each with its 0.5 path."""
from __future__ import annotations

import pytest
from types import SimpleNamespace

from builder.search import models


@pytest.fixture(autouse=True)
def _pob_data_05(monkeypatch):
    """(MAINFIX1, AUDIT96 403p) This file pins its 1.0 corrections over PoB's 0.5 numbers: models.pob_data_05() and
    data10.active() say which PoB data is in force, and the corrections step aside over PoB's approved 1.0 data overlay
    (on by default since 14 Dec), whose numbers are 1.0's already. So every test here sets the 0.5 data; a test that
    sets models.POB_DATA_05 itself still wins. (checked for Earthshatter: the overlay's act_str.lua spike_slam_max_spikes
    by level, 5 / 6 / 7 / ... / 9 at 20, equals models.EARTHSHATTER_SPIKES_1_0; AUDIT96 checked the cast times. The
    overlay side of the other corrections here is pinned by no test: UNVERIFIED per model.)"""
    from builder.pob import data10

    monkeypatch.setattr(models, "POB_DATA_05", True)
    monkeypatch.setattr(data10, "active", lambda *a, **k: False)


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


@pytest.fixture
def data05(monkeypatch):
    """(FIXUP9: STALE: these 1.0 corrections apply over PoB's 0.5 data only (models.pob_data_05, GAP3 e1c57ff43); over
    the approved 1.0.0c overlay data/pob-data-1_0/game-27464856 the data holds the 1.0 numbers itself (Skills/act_str.lua
    4379-4400: Earthshatter's spike_slam_max_spikes 5 at 1-4 ... 7 at 9), so the code stands down there: right. The
    tests pin the 0.5-data path they test; each also checks the stand-down over the 1.0 data.)"""
    monkeypatch.setattr(models, "POB_DATA_05", True)


# ---- R101-66: Shattering Roar deals no damage without a Frozen target (HIGH) ----
def test_r101_66_roar_hits_only_through_a_freeze(rules10, data05, monkeypatch):
    roar = {"AverageDamage": 1000.0, "Cooldown": 8.0}
    assert models.shattering_roar_hit_model(roar, 0.0, 0.0, 0.0, "", 20)[0] == 0.0
    dps, _, notes = models.shattering_roar_hit_model(roar, 0.0, 0.0, 0.25, "", 20)
    assert dps == pytest.approx(1000 * 815 / 470 * 0.25 / 3.0)  # only the Frozen share of the presses
    basis = notes[0]["basis"]
    assert "R101-66" in basis and "UNVERIFIED reading of 'Consuming" not in basis
    # (FIXUP9) over the 1.0 data PoB's Roar is 1.0's (minion.lua): no rescale, its own cooldown read
    monkeypatch.setattr(models, "POB_DATA_05", False)
    roar10 = {"AverageDamage": 1000.0, "Cooldown": 3.0}
    assert models.shattering_roar_hit_model(roar10, 0.0, 0.0, 0.25, "", 20)[0] == pytest.approx(1000 * 0.25 / 3.0)


# ---- R101-69 (RECHECK4: the 1.0 data's spike_slam_max_spikes): 5 at 1-4, 6 at 5-8, 7 at 9-12, 8 at 13-16, 9 at 17-20,
# 10 at 21-28 ----
@pytest.mark.parametrize("level, pillars", [(1, 5), (4, 5), (5, 6), (8, 6), (9, 7), (12, 7), (13, 8), (16, 8), (17, 9),
                                            (20, 9), (21, 10), (29, 11), (40, 12)])
def test_r101_69_earthshatter_pillars_by_level(rules10, data05, monkeypatch, level, pillars):
    assert models.earthshatter_1_0(6, 6.0, level)[0] == pillars
    monkeypatch.setattr(models, "POB_DATA_05", False)  # (FIXUP9: the 1.0 data's own limit: PoB's, as given)
    assert models.earthshatter_1_0(pillars, 8.0, level) == (pillars, 8.0, "")


def test_r101_69_earthshatter_0_5_keeps_six(rules05):
    assert models.earthshatter_1_0(6, 6.0, 20)[:2] == (6, 6.0)


# ---- R101-68 / 1.0.0 line 917: Gas Grenade's 1.8 m cloud; its growth by gem level from the 1.0 files (GAP3) ----
def test_r101_68_gas_grenade_cloud_radius(rules10, monkeypatch):
    # (MECHBB5, A66-49: the 1.8 m base and its growth, for RAMP16's cloud_growth_stay to grow once)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    radius, grow, how = models.gas_grenade_cloud_1_0(2.0, 20)  # PoB's 0.5 2 m at 20, no area modifiers
    assert radius == pytest.approx(1.8) and grow == (pytest.approx(35.0), pytest.approx(140.0), "radius")
    assert "917" in how and "27312575" in how and "4.32 m" in how
    # the build's area modifiers ride along (PoB's radius / 0.5's base); level 1: 1.4 m base, +20%/s to +80%
    radius, grow, _ = models.gas_grenade_cloud_1_0(2.8, 1)
    assert radius == pytest.approx(2 * 1.8) and grow[:2] == (pytest.approx(20.0), pytest.approx(80.0))
    assert models.gas_grenade_growth_10(14) == (25.0, 100.0) and models.gas_grenade_growth_10(40) == (50.0, 200.0)
    # over the 1.0 PoB overlay PoB's radius is 1.0's already: not rescaled, still grown
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert models.gas_grenade_cloud_1_0(2.0, 20)[:2] == (2.0, (35.0, 140.0, "radius"))
    assert models.cloud_grown_radius(1.8, 10.0, 30.0, 100.0, "radius") == pytest.approx(3.6)
    assert models.cloud_grown_radius(1.8, 2.0, 30.0, 100.0, "radius") == pytest.approx(1.8 * 1.6)


def test_r101_68_gas_grenade_0_5_unchanged(rules05):
    assert models.gas_grenade_cloud_1_0(2.0, 20) == (2.0, None, "")


def test_mean_growth_edges():
    assert models.mean_growth(0.3, 1.0, 0.0) == 1.0
    assert models.mean_growth(0.2, 0.8, 4.0) == pytest.approx(1.4)  # reaches its cap exactly at 4 s
    assert models.mean_growth(0.2, 0.8, 8.0) == pytest.approx(1 + 0.8 - 0.8 * 4 / 16)


# ---- 1.0.0 lines 871 / 872: Molten Fissure Aftershocks (0.5 s gap, 70% less, a Fissure + its branches one Fissure) ----
def _less(name: str) -> float:
    """(REL11) x on a maker's Fissure Aftershocks in the live build's files: 0.3 in 1.0.0 (70% less), 0.6 from 1.0.1."""
    from builder.search import live_stats

    less = round(1 + live_stats.value(models.MOLTEN_AFTERSHOCK_SETS_1_0[name], "active_skill_aftershock_damage_+%_final", -70) / 100, 4)
    assert less == 0.3 or live_stats.since_1_0_1()
    return less


def test_871_872_molten_aftershock_rules(rules10):
    for name in ("Volcanic Fissure", "Molten Crash", "Fury of the Mountain", "Forge Hammer", "Starborn Onslaught"):
        gap, less, branches, how = models.molten_aftershock_1_0(name)
        assert (gap, less, branches) == (0.5, _less(name), False) and "871" in how and "the 1.0 export" in how  # (RECHECK3D)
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
    paid = 1 + _less("Volcanic Fissure")
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 100 * (paid / 2 - 1), "Volcanic Fissure"), 2.0)]
    assert "872" in notes[0]["basis"]
    # a non-maker slam: as before
    sunder = replace(fissure, name="Sunder")
    assert models.aftershock_model(hymn, {}, sunder, slam, [], {"Two Hand Mace"})[0] == [
        models.with_per_use(models.raw_mod("DPS", "MORE", 0.0, "Sunder"), 2.0)]
    # (RECHECK4, the 1.0 files, R101-84) Molten Crash / Forge Hammer hold the -70 on their Fissure sets only: their own
    # slam Aftershocks deal full damage
    for name in ("Molten Crash", "Forge Hammer"):
        assert models.aftershock_model(hymn, {}, replace(fissure, name=name), slam, [], {"Two Hand Mace"})[0] == [
            models.with_per_use(models.raw_mod("DPS", "MORE", 0.0, name), 2.0)]
    starborn = replace(fissure, name="Starborn Onslaught")
    assert models.aftershock_model(hymn, {}, starborn, slam, [], {"Two Hand Mace"})[0] == [
        models.with_per_use(models.raw_mod("DPS", "MORE", 100 * ((1 + _less("Starborn Onslaught")) / 2 - 1),
                                           "Starborn Onslaught"), 2.0)]


def test_872_makers_slam_aftershocks_0_5_unchanged(rules05):
    slam = {"Attack", "Slam", "Melee", "Area"}
    hymn = ["Slam Skills you use yourself cause an additional Aftershock"]
    fissure = models.Skill("Volcanic Fissure", group=1, attack=True)
    assert models.aftershock_model(hymn, {}, fissure, slam, [], {"Two Hand Mace"})[0] == [
        models.with_per_use(models.raw_mod("DPS", "MORE", 0.0, "Volcanic Fissure"), 2.0)]


# ---- 1.0.0 line 925: Galvanic Rounds (PoB 0.5's Shockburst Rounds): 30-190%, Shock again, 400% more chance ----
def test_925_galvanic_rounds_damage_by_level(rules10, data05):
    def ratio(level, stat_set="Projectile"):
        skill = models.Skill("Shockburst Rounds", group=2, attack=True, gem_level=level, stat_set=stat_set)
        mods, notes = models.gem_damage_1_0(skill)
        assert not mods or "925" in notes[0]["basis"]
        return 1 + mods[0]["value"] / 100 if mods else 1.0
    # (RECHECK3: the 1.0 export's GalvanicRoundsPlayer reads 109% at 20, not the note's 190%: x3.0 at every level)
    assert ratio(20) == pytest.approx(109 / 36, abs=1e-4)  # (raw_mod keeps 2 places of the percent)
    assert ratio(1) == pytest.approx(3.0, abs=1e-4)
    assert 3.0 <= ratio(10) <= 109 / 36
    assert ratio(20, "Pulse") == pytest.approx(0.0)  # (R101-83: 1.0's Galvanic Rounds has no pulse)
    # the 1.0 name isn't keyed (PoB 0.5's "Galvanic Shards" is 1.0's Shockburst Shards: the names swap)
    assert models.gem_damage_1_0(models.Skill("Galvanic Shards", group=2, attack=True, gem_level=20)) == ([], [])


def test_925_galvanic_rounds_shock(rules10, data05, monkeypatch):
    skill = models.Skill("Shockburst Rounds", group=2, attack=True, gem_level=20)
    mods, notes = models.galvanic_rounds_1_0(skill)
    assert mods == [{**models.raw_mod("EnemyShockChance", "MORE", 400.0, "Shockburst Rounds", tag="Galvanic10"),
                     "group": 2}]
    assert "R101-57" in notes[0]["basis"] and "RE-CHECK at 1.0" in notes[0]["basis"]
    assert models.galvanic_rounds_1_0(models.Skill("Galvanic Shards", group=2, attack=True)) == ([], [])
    monkeypatch.setattr(models, "POB_DATA_05", False)  # (FIXUP9: over the 1.0 data: PoB's own skill, nothing added)
    assert models.galvanic_rounds_1_0(skill) == ([], []) and models.gem_damage_1_0(skill) == ([], [])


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


def test_whatif_standing_runs_the_spells_own_model(rules05):  # (0.5: the expiry rate; 1.0 reads cursed kills)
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


# ---- TRAIN171's Flammability under 1.0 (probes POE2T14335 / 14336: Rolling Slam + 20-30 added Fire) ----
def test_flammability_stacks_on_pobs_own_hit_chance():
    from builder.search import conditions

    def read(speed, potential):
        return conditions.flammability_ignite_scale({"Speed": speed, "HitChance": 76, "IgniteDuration": 4,
                                                     "IgniteChancePerHit": 0.019798325456152,
                                                     "IgniteStackPotential": potential})[0]
    ten, five = read(0.3924375, 0.00083318139890495), read(0.45943902439024, 0.00097543188164482)
    assert ten > 1.0 and five > 1.0  # (a raise under both: was x0.96 / x1.08, the non-crit chance against PoB's)
    assert ten == pytest.approx(3.385, rel=0.01) and five == pytest.approx(3.791, rel=0.01)
    assert ten < five  # (1.0's Rolling Slam is slower: less stacking)


# ---- A65-121's risk (the manager 06:15): Hexblast's pick counts the curse's effect on the build's other damage ----
def test_a65_121_the_curses_uptime_counts_in_hexblasts_pick(rules10):
    import dataclasses
    curse = models.CurseUse("Vulnerability", 1.0, "x", False, 9.0, hexblast=True, delay=1.5)
    # put back by itself: early 0.353 / 1.5 = 0.235 PoB hits' worth a second against waiting 1.058 / 6.0 = 0.176
    # (RECHECK6: the 1.0 game files' shares of PoB's 0.5 hit, models.hexblast_shares_10)
    # (FIXUP9: STALE: the shares follow the data in force (hexblast_shares_10 reads data10.active(), RECHECK6
    # 9a4981430); the numbers below are PoB 0.5 data's (base 7.8 -> 2.75), pinned with level stats {} = no 1.0 stat)
    shares05 = models.hexblast_shares_10({})
    assert models.hexblast_play(curse, 0.0, shares05)[2]
    # the curse raises other damage by hex_other PoB hits a second while on; waiting carries it 4.5 s of 6.0:
    # 0.176 + 0.75 x hex_other beats 0.235 above hex_other = 0.078
    assert models.hexblast_play(dataclasses.replace(curse, hex_other=0.07), 0.0, shares05)[2]
    cycle, value, early = models.hexblast_play(dataclasses.replace(curse, hex_other=0.09), 0.0, shares05)
    assert not early and value == pytest.approx(3 * 2.75 / 7.8) and cycle == pytest.approx(6.0)
    # (FIXUP9) over the 1.0 overlay (data/pob-data-1_0/game-27464856: PoB's hit is 1.0's cut base): shares (1, 3);
    # early 1 / 1.5 = 0.667 against waited 3 / 6 = 0.5 + 0.75 x hex_other: the switch at hex_other = 0.222
    shares10 = (1.0, 1 + models.HEXBLAST_WAITED_MORE_1_0 / 100)
    assert models.hexblast_play(dataclasses.replace(curse, hex_other=0.2), 0.0, shares10)[2]
    cycle, value, early = models.hexblast_play(dataclasses.replace(curse, hex_other=0.25), 0.0, shares10)
    assert not early and value == pytest.approx(3.0) and cycle == pytest.approx(6.0)


# ---- A65-152's nit (the manager 06:15): Gas Grenade's 1.0 / 0.5 ratio at the build's gem level ----
@pytest.mark.parametrize("set_label, level, ratio", [
    ("Poison Cloud", 5, 232 / 218), ("Poison Cloud", 20, 779 / 612), ("Explosion", 5, 261 / 218),
    # (RECHECK3B: the 1.0 export's ratio at every level: 13 reads 1.1283, not the ends' line; 40 x1.9304, not 20's)
    ("Poison Cloud", 12.5, (1.1143 + 1.1283) / 2), ("Poison Cloud", 1, 1.0667), ("Poison Cloud", None, 779 / 612),
    ("Poison Cloud", 13, 1.1283), ("Poison Cloud", 40, 1.9304)])
def test_a65_152_gas_grenade_ratio_by_gem_level(rules10, data05, monkeypatch, set_label, level, ratio):
    from builder.search.models import Skill
    mods, notes = models.gem_damage_1_0(Skill(name="Gas Grenade", group=3, stat_set=set_label, gem_level=level))
    assert mods[0]["value"] == pytest.approx(100 * (ratio - 1), abs=0.01)
    assert "1.0.0 line 917" in notes[0]["basis"] and "1.0 export" in notes[0]["basis"]  # (RECHECK3C: read at every level)
    monkeypatch.setattr(models, "POB_DATA_05", False)  # (FIXUP9: over the 1.0 data PoB's base damage is 1.0's already)
    assert models.gem_damage_1_0(Skill(name="Gas Grenade", group=3, stat_set=set_label, gem_level=level)) == ([], [])


# ---- TRAIN171's Eye of Winter item (the manager 06:15): 1.0's 20 base shards under the build's ProjectileCount MORE ----
def test_eye_of_winter_shards_cut_the_base_under_pobs_more(rules10):
    from builder.search.models import Skill
    eye = Skill(models.EYE, 1, spell=True, projectile_more=1.5)
    # PoB 45 = 30 base x 1.5 more: 1.0's 20 x 1.5 = 30 (not 45 - 10 = 35)
    assert models.eye_shard_rate(eye, 45.0) == pytest.approx(30.0)
    # 32 x 1.5 = 48 (a "+2" line and 1.5x more): (20 + 2) x 1.5 = 33
    assert models.eye_shard_rate(eye, 48.0) == pytest.approx(33.0)
    assert models.eye_shard_rate(Skill(models.EYE, 1, spell=True), 32.0) == pytest.approx(22.0)  # (no more: a flat 10)
    assert Skill.of({"name": models.EYE, "projectileMore": 1.5}).projectile_more == 1.5
    assert Skill.of({"name": models.EYE}).projectile_more == 1.0


def test_eye_of_winter_05_rules_keep_pobs_count(rules05):
    from builder.search.models import Skill
    assert models.eye_shard_rate(Skill(models.EYE, 1, spell=True, projectile_more=1.5), 45.0) == 45.0


# ---- the manager 06:56: a totem main's cost cut is its headline, ONCE (MECHD24's cap; the placement spend) ----
def _totem_cap_build(stats):
    from types import SimpleNamespace

    def call(method, **kw):
        if method == "sourceLines":
            return {"lines": []}
        if method == "stats":
            return {f: stats.get(f, 0.0) for f in kw.get("fields", [])}
        return {}
    from builder.search.assumptions import Assumptions

    me = SimpleNamespace(build=SimpleNamespace(stats=stats, call=call, groups=lambda: []), mods=[])
    me.totem_use_spend = lambda *a: Assumptions.totem_use_spend(me, *a)
    return me


_TOTEM_STATS = {"ManaCost": 100.0, "ManaPerSecondCost": 200.0, "TotemPlacementSpeed": 2.0, "TotemDuration": 8.0,
                "ManaRegenRecovery": 10.0}


def test_a_one_totem_supports_main_takes_the_cap_on_its_placements(rules05):
    from builder.search.assumptions import Assumptions
    from builder.search.models import Skill
    # the main is its own totem (Totem Limit 3) with a one-totem support: 1 totem, re-placed every 8 s: 1/8 a second at
    # 100 Mana = 12.5 Mana a second (PoB's 200: placing nonstop); 10 income: x0.8, the headline (a DPS line)
    main = Skill("Some Totem", group=1, attack=True, totem_limit=3)
    one = Skill("Splinter Totem I", group=1, support_stats={models.TOTEM_ONE_STAT: 1})
    me = _totem_cap_build(dict(_TOTEM_STATS))
    mods, notes = Assumptions.mana_cap(me, main, {}, [main, one])
    assert me.totem_cut == "cap" and mods and mods[0]["value"] == pytest.approx(-20.0, abs=0.01), (mods, notes)
    assert "the cut the headline" in notes[0]["basis"] and me.build.totem_upkeep is None


def test_a_counted_totem_main_takes_its_cut_once_through_the_count(rules05):
    from builder.search.assumptions import Assumptions
    from builder.search.models import Skill
    # the same totem with no one-totem support: totem_count_model counts it (3 kept up a duration needs 3/8 a second:
    # 37.5 Mana a second against 10: x0.267): no DPS line here, the share handed to the count
    main = Skill("Some Totem", group=1, attack=True, totem_limit=3)
    me = _totem_cap_build(dict(_TOTEM_STATS))
    mods, notes = Assumptions.mana_cap(me, main, {}, [main])
    assert me.totem_cut == "count" and mods == [], mods
    up, paid, _ = me.build.totem_upkeep
    assert up == pytest.approx(3.0) and paid == pytest.approx(10 / 37.5, abs=1e-3)
    assert "no second cut" in notes[0]["value"]
    kept = models.totem_count_model([main], main, [], {}, me.build.totem_upkeep)[1][0]["value"]
    assert kept == pytest.approx(3 * 10 / 37.5, abs=0.01)


def test_totem_other_finds_spell_totem_and_one_totem_groups():
    from builder.search.models import Skill
    spell = Skill("Fireball", group=2, spell=True, by_totem=True)
    totem = Skill("Spell Totem", group=2, totem_limit=2)
    assert models.totem_other([spell, totem], spell) == (totem, 2)
    assert models.totem_other([Skill("Fireball", group=2, spell=True)], Skill("Fireball", group=2, spell=True)) is None


def test_a_splinter_totem_is_placed_again_each_cycle(rules05):
    from builder.search.assumptions import Assumptions
    from builder.search.models import Skill
    # Speed 2 (0.5 s an action), -10% speed a splinter, 2 splinters (1, 2, 4 totems acting in turn) + 0.6 s placing:
    # 0.5 + 1.111 + 2.469 + 0.6 = 4.68 s a cycle, under the 8 s duration: placed 0.214 times a second
    main = Skill("Some Totem", group=1, attack=True, totem_limit=3, cast_time=0.6)
    split = Skill("Splinter Totem I", group=1, support_stats={models.TOTEM_ONE_STAT: 1, models.TOTEM_SPLINTER_STAT: 2})
    cycle, _ = models.splinter_cycle([main, split], 2.0)
    assert cycle == pytest.approx(0.5 + 1 / 0.9 + 2 / 0.81 + 0.6, abs=1e-3)
    me = _totem_cap_build({**_TOTEM_STATS, "Speed": 2.0})
    mods, notes = Assumptions.mana_cap(me, main, {}, [main, split])
    # 100 Mana x 1 / 4.68 = 21.4 a second against 10: x0.468, the headline
    assert mods[0]["value"] == pytest.approx(100 * (10 / (100 / cycle) - 1), abs=0.05), (mods, notes)
    assert "placed again every" in notes[0]["basis"]


def test_a_spell_totems_spell_cost_goes_at_the_replacement_rate(rules05):
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions
    from builder.search.models import Skill
    # POE2T14350's numbers: Fireball 104 Mana charged by PoB at 1.495 placements a second (155.48), the Spell Totem
    # 121 a placement, 8.019 s, Limit 2: 0.249 placements a second -> 104 x 0.249 + 121 x 0.249 = 56.1 a second
    stats = {"ManaCost": 104.0, "ManaPerSecondCost": 155.48, "TotemPlacementSpeed": 1.495, "TotemDuration": 0.0,
             "ManaRegenRecovery": 17.0}
    spell = Skill("Fireball", group=1, spell=True, by_totem=True)
    totem = Skill("Spell Totem", group=1, totem_limit=2)
    me = _totem_cap_build(stats)
    me.build.groups = lambda: [{"index": 1, "skills": [{"name": "Fireball"}, {"name": "Spell Totem"}]}]
    base_call = me.build.call
    me.build.call = lambda method, **kw: ({"rates": [{"totemPlacementTime": 0.0, "totemDuration": 8.019, "manaCost": 121}]}
                                          if method == "useRates" else base_call(method, **kw))
    mods, notes = Assumptions.mana_cap(me, spell, {}, [spell, totem])
    per = 2 / 8.019
    spend = 104 * per + 121 * per
    assert mods[0]["value"] == pytest.approx(100 * (17 / spend - 1), abs=0.3), (mods, notes)
    assert "likely not the game" in notes[0]["basis"]


def test_ancestral_warrior_totem_takes_the_cut_on_its_own_attacks_and_its_spirits_count(rules05, monkeypatch):
    from builder.search import bank
    from builder.search.assumptions import Assumptions
    from builder.search.models import Skill
    monkeypatch.setattr(bank, "fight_on", lambda build, stats: 0.0)
    # 1 Endurance Charge a second / 3 a totem x 9 s = 3 totems (Limit 4), re-placed 1/3 a second: PoB's 200 a second
    # (100 at 2 placements a second) x 1/6 = 33.3 against 10: x0.3, once on each damage: the totem's own attacks (the
    # DPS line) and its Ancestral Spirits (through totem_upkeep's paid share), neither reaching the other
    main = Skill("Ancestral Warrior Totem", group=1, attack=True, totem_limit=4)
    stats = {**_TOTEM_STATS, "TotemDuration": 9.0, "EnduranceChargesMax": 3.0}
    me = _totem_cap_build(stats)
    base_call = me.build.call
    me.build.call = lambda method, **kw: ({"lines": [{"text": "Gain 1 Endurance Charge every second"}]}
                                          if method == "sourceLines" else base_call(method, **kw))
    mods, notes = Assumptions.mana_cap(me, main, {}, [main])
    assert me.totem_cut == "both"
    assert mods[0]["value"] == pytest.approx(-70.0, abs=0.1), (mods, notes)
    up, paid, _ = me.build.totem_upkeep
    assert up == pytest.approx(3.0) and paid == pytest.approx(0.3, abs=1e-3)
    assert "its Ancestral Spirits through their count" in notes[0]["basis"]



# ---- the manager 07:21: under 1.0 (line 868) every use of a totem's skill costs you: read once, uncut ----
def test_1_0_a_spell_totems_spell_costs_each_use_and_placing_is_free(rules10, data05):
    # (FIXUP9: STALE: the useRates stub's manaCost 121 is PoB 0.5 data's Spell Totem cost, so this pins the 0.5-data
    # path; the 1.0-data path is test_1_0_spell_totem_free_placing_over_the_1_0_data below)
    from builder.search.assumptions import Assumptions
    from builder.search.models import Skill
    # POE2T14350's build under 1.0: Fireball 104 a use at Speed 0.4667 (one totem: no count line), 1 totem
    # (totem_model's line absent): 48.5 a second for the uses; (RECHECK3D) placing costs nothing in 1.0: the Spell
    # Totem's 121 x0 (the 1.0 export: no cost) and Fireball's own cost no longer charged a placement
    stats = {"ManaCost": 104.0, "ManaPerSecondCost": 155.48, "TotemPlacementSpeed": 1.495, "TotemDuration": 0.0,
             "ManaRegenRecovery": 17.0, "Speed": 0.4667}
    spell = Skill("Fireball", group=1, spell=True, by_totem=True)
    totem = Skill("Spell Totem", group=1, totem_limit=2)
    me = _totem_cap_build(stats)
    me.build.groups = lambda: [{"index": 1, "skills": [{"name": "Fireball"}, {"name": "Spell Totem"}]}]
    base_call = me.build.call
    me.build.call = lambda method, **kw: ({"rates": [{"totemPlacementTime": 0.0, "totemDuration": 8.019, "manaCost": 121}]}
                                          if method == "useRates" else base_call(method, **kw))
    mods, notes = Assumptions.mana_cap(me, spell, {}, [spell, totem])
    per = 2 / 8.019
    assert per > 0
    spend = 104 * 0.4667
    assert mods[0]["value"] == pytest.approx(100 * (17 / spend - 1), abs=0.3), (mods, notes)
    assert "line 868" in notes[0]["basis"] and "places for no cost in 1.0" in notes[0]["basis"]
    ratio = me.build.totem_cost_ratio["Mana"]
    assert ratio == pytest.approx(104 * 0.4667 / 155.48, abs=1e-3)
    assert me.build.main_cost_share == 1.0  # (objective reads PoB's figure with the ratio's MORE: whole)
    # recovery.totem_cost_10 gives PoB that ratio as a MORE on the cost
    from builder.search import recovery
    got, rows = recovery.totem_cost_10(stats, "Fireball", me.build.totem_cost_ratio)
    # (MECHBB6, A66-99: rounded to 2 decimals, the factor PoB applies: ModList.lua 187)
    assert got[0]["name"] == "ManaCost" and got[0]["value"] == pytest.approx(100 * (recovery.pob_round(ratio) - 1),
                                                                             abs=0.01)


def test_1_0_spell_totem_free_placing_over_the_1_0_data(rules10, monkeypatch):
    # (FIXUP9) over the 1.0 overlay PoB's Spell Totem has no cost (manaCost 0); placing stays free (a 1.0 RULE, not a
    # 0.5-data correction): Fireball's cost is paid only at its uses (line 868), the same cut as on the 0.5 data
    from builder.search.assumptions import Assumptions
    from builder.search.models import Skill
    monkeypatch.setattr(models, "POB_DATA_05", False)
    stats = {"ManaCost": 104.0, "ManaPerSecondCost": 155.48, "TotemPlacementSpeed": 1.495, "TotemDuration": 0.0,
             "ManaRegenRecovery": 17.0, "Speed": 0.4667}
    spell = Skill("Fireball", group=1, spell=True, by_totem=True)
    totem = Skill("Spell Totem", group=1, totem_limit=2)
    me = _totem_cap_build(stats)
    me.build.groups = lambda: [{"index": 1, "skills": [{"name": "Fireball"}, {"name": "Spell Totem"}]}]
    base_call = me.build.call
    me.build.call = lambda method, **kw: ({"rates": [{"totemPlacementTime": 0.0, "totemDuration": 8.019, "manaCost": 0}]}
                                          if method == "useRates" else base_call(method, **kw))
    mods, notes = Assumptions.mana_cap(me, spell, {}, [spell, totem])
    assert mods[0]["value"] == pytest.approx(100 * (17 / (104 * 0.4667) - 1), abs=0.3), (mods, notes)


def test_1_0_a_counted_totems_uses_are_read_before_the_mana_cut(rules10):
    from builder.search.assumptions import Assumptions
    from builder.search.models import Skill
    # a totem main counted by totem_count_model (Limit 3, 3 kept up) whose own skill costs 10 a use; last pass's count
    # line held 1.5 totems (x0.5 Mana-paid) as +50% speed and a x2 TotemCost10 MORE on its cost: one totem's uses
    # = 3.0 / 1.5 = 2 a second, x 3 totems (uncut) = 6 a second x 10 (20 / 2) = 60 a second
    main = Skill("Some Totem", group=1, attack=True, totem_limit=3)
    stats = {**_TOTEM_STATS, "ManaCost": 20.0, "ManaPerSecondCost": 40.0, "TotemPlacementSpeed": 2.0, "Speed": 3.0}
    me = _totem_cap_build(stats)
    me.mods = [models.line("1% more Attack and Cast Speed", 50.0, skill=main.name, tag=models.TOTEM_COUNT_TAG),
               models.raw_mod("ManaCost", "MORE", 100.0, main.name, tag="TotemCost10")]
    mods, notes = Assumptions.mana_cap(me, main, {}, [main])
    assert mods == [] and me.totem_cut == "count"
    # spend: the placements 20 / 2 = 10 a placement x 3 / 8 a second (3.75) + the uses 60 = 63.75 against 10
    up, paid, how = me.build.totem_upkeep
    assert up == pytest.approx(3.0) and paid == pytest.approx(10 / 63.75, abs=1e-3), how
    assert "2.000 uses a second a totem x 3.00 totems" in how


def test_1_0_totems_share_your_cooldown(rules10):
    from builder.search.assumptions import Assumptions
    from builder.search.models import Skill
    # line 869: 3 totems of a skill with a 2 s cooldown use it 0.5 times a second together, not 1.5
    main = Skill("Some Totem", group=1, attack=True, totem_limit=3, cooldown=2.0)
    stats = {**_TOTEM_STATS, "ManaCost": 10.0, "ManaPerSecondCost": 20.0, "Speed": 0.5}
    me = _totem_cap_build(stats)
    spend, held, how = Assumptions.totem_use_spend(SimpleNamespace(mods=[], totem_cut="count"), main, stats, 3.0)
    assert spend["Mana"] == pytest.approx(5.0) and "your cooldown" in how


@pytest.mark.usefixtures("old_tree")
def test_1_0_harmony_within_cheapens_totem_skills(rules10):
    class Inp:
        def has(self, name):
            return True

        def condition(self, name, default):
            return []
    mods, notes = models.harmony_model(Inp(), {"ManaUnreserved": 10, "Life": 100}, "Fireball")
    eff = [m for m in mods if m.get("line") == "1% increased Cost Efficiency"]
    assert eff and eff[0]["scale"] == 50.0 and eff[0]["skill"] == "Fireball"
    assert not [m for m in models.harmony_model(Inp(), {"ManaUnreserved": 10, "Life": 100})[0]
                if m.get("line") == "1% increased Cost Efficiency"]
