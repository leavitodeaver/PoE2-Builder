"""R10 MECHBB1 (MECH-B2): the 1.0 rules of the MECHB2 queue's rows, each with its 0.5 path (POE2_RULES=0.5)."""
from __future__ import annotations

import pytest

from builder.search import models
from tests.test_usage import fresh_rules  # noqa: F401 (a fixture: line 1019)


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


def _impale_row(chance=100.0, crit_chance=None, critc=0.0, extract=1.0, hits=2.0):
    return {"LedgerImpaleChance": chance, "LedgerImpaleChanceCrit": chance if crit_chance is None else crit_chance,
            "LedgerImpaleEffect": 1.0, "LedgerImpaleCount": 1.0, "LedgerImpaleExtract": extract,
            "AverageHit": 100.0, "TotalDPS": 100.0 * hits, "CritChance": critc, "PhysicalHitAverage": 1000.0,
            "PhysicalCritAverage": 2000.0, "speed": hits, "HitChance": 100.0}


# ---- 1.0.0 line 565: hits that can inflict Impale can't Extract it (OVERCOUNT before) ----

def test_565_a_skill_that_impales_every_hit_no_longer_extracts_its_own(rules10):
    dps, how = models.impale_model(_impale_row())
    assert dps == 0 and "can't Extract" in how and "1.0" in how


def test_565_the_05_path_keeps_self_extraction(rules05):
    assert models.impale_model(_impale_row())[0] == pytest.approx(2.0 * 0.3 * 1000.0)


def test_565_crit_only_impales_leave_the_non_crits_to_extract(rules10):
    # Dreadfist's crit line: 25% crits Impale, the 75% non-crits Extract (the old "cannot Extract" line now automatic)
    row = _impale_row(chance=0.0, crit_chance=100.0, critc=25.0, extract=1.0)
    assert models.impale_parts(row)["extract"] == pytest.approx(0.75)
    assert models.impale_model(row)[0] == pytest.approx(2.0 * 0.25 * 0.3 * 2000.0)


def test_565_a_small_chance_still_stops_extraction_the_lower_reading(rules10):
    assert models.impale_parts(_impale_row(chance=6.0))["extract"] == 0


def test_565_an_attack_beside_a_spell_still_extracts_its_impales(rules10):
    spell = _impale_row(extract=0.0)
    attack = _impale_row(chance=0.0, extract=1.0, hits=1.0)
    extra, _ = models.impale_others(spell, [("Attack", 1.0, attack)])
    assert extra == pytest.approx(1.0 * 0.3 * 1000.0)
    # an Impaling Attack beside it has no spare Extractions any more
    both = _impale_row(extract=1.0, hits=1.0)
    assert models.impale_others(spell, [("Impaling attack", 1.0, both)])[0] == 0


def test_565_extract_share_is_idempotent_on_the_bridges_capped_field(rules10):
    once = models.impale_extract_share(1.0, 0.0, 1.0, 0.25)
    assert models.impale_extract_share(once, 0.0, 1.0, 0.25) == pytest.approx(once) == pytest.approx(0.75)


# ---- 1.0.0 line 564: Extracting from a Poisoned target explodes for the stored damage again (UNDERCOUNT before) ----

def test_564_the_explosion_doubles_an_extraction_on_a_poisoned_boss(rules10):
    # (RECHECK6: GGG's 11 Dec edit / 1.0 KeywordPopups: the eruption is 20% of the stored damage, was 100%)
    assert models.impale_explosion_factor(1.0) == pytest.approx(1.2)
    assert models.impale_explosion_factor(0.4) == pytest.approx(1.08)
    assert models.impale_explosion_factor(0.0) == pytest.approx(1.0)


def test_564_no_explosion_in_05(rules05):
    assert models.impale_explosion_factor(1.0) == 1.0


def test_564_the_poisoned_share_reads_the_resolvers_published_one_first():
    from types import SimpleNamespace

    from builder.search import assumptions

    build = SimpleNamespace(ailment_uptimes={"Ignited": 0.2, "Poisoned": (0.6, "x")})
    assert assumptions.impale_poisoned_share(build)[0] == pytest.approx(0.6)


def test_564_the_poisoned_share_from_the_main_skills_poison(monkeypatch):
    from types import SimpleNamespace

    from builder.search import assumptions

    class FakeBuild(SimpleNamespace):
        def call(self, what, fields=None):
            return {"Speed": 2.0, "HitChance": 100.0, "PoisonChancePerHit": 0.0, "PoisonDuration": 2.0}

    up, how = assumptions.impale_poisoned_share(FakeBuild(ailment_uptimes={}))
    assert up == 0 and "no Poison" in how


def test_564_a_poisoning_main_skill_keeps_the_boss_poisoned():
    from types import SimpleNamespace

    from builder.search import assumptions

    class FakeBuild(SimpleNamespace):
        def call(self, what, fields=None):
            return {"Speed": 2.0, "HitChance": 100.0, "PoisonChancePerHit": 100.0, "PoisonDuration": 2.0}

    up, how = assumptions.impale_poisoned_share(FakeBuild())
    assert up > 0.9 and "Poisoned" in how


# ---- 1.0.0 lines 867 / 1054 / 1055: threshold-share Energy capped at 100%, no hidden k (OVERCOUNT before) ----

BASE_82 = 71303.0  # (PoB's monsterAilmentThresholdTable at 82)


def _energy_switches(monkeypatch):
    # the 0.5 headline's switches all ON: under 1.0 none of the uncapped share or k may come through
    monkeypatch.setattr(models, "META_ENERGY_K", "headline")
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", True)
    monkeypatch.setattr(models, "META_ENERGY_BASE_THRESHOLD", True)
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", True)


def _crit_stats(**extra):
    return {"LedgerEnemyLevel": 82, "EnemyAilmentThreshold": BASE_82, "_boss_power": (20.0, ""), "Speed": 2.0,
            "HitChance": 100.0, "CritChance": 50.0, "FireCritAverage": 3565.15, "FireStoredCritAvg": 7130.3,
            "FireHitAverage": 1782.6, "FireStoredHitAvg": 3565.15, **extra}


def test_867_the_share_is_capped_at_100_percent(rules10, monkeypatch):
    _energy_switches(monkeypatch)
    assert models.threshold_share(5.0, 1.0) == 1.0
    assert models.threshold_share(0.5, 1.0) == pytest.approx(0.5)
    assert "capped at 100%" in models.share_words()


def test_867_the_05_switch_still_uncaps_it(rules05, monkeypatch):
    _energy_switches(monkeypatch)
    assert models.threshold_share(5.0, 1.0) == pytest.approx(5.0)


def test_1054_cast_on_critical_has_no_hidden_factor(rules10, monkeypatch):
    _energy_switches(monkeypatch)
    k, how = models.energy_k("crit", {"LedgerEnemyLevel": 82})
    assert k == 1.0 and "1054" in how
    assert models.energy_k_reading(82) == 1.0
    gain, how = models.energy_gain("Cast on Critical", _crit_stats(), "Fireball")
    # 1 crit/s x Power 20 x (7,130.3 / 71,303) x 1 (0.5's headline: x2.5)
    assert gain == pytest.approx(1.0 * 20 * 0.1)
    assert "uncapped" not in how


def test_1054_a_crit_past_the_threshold_gives_its_power_once(rules10, monkeypatch):
    _energy_switches(monkeypatch)
    gain, _ = models.energy_gain("Cast on Critical", _crit_stats(FireStoredCritAvg=BASE_82 * 4), "Fireball")
    assert gain == pytest.approx(1.0 * 20 * 1.0)


def test_867_spell_on_hit_loses_k_too(rules10, monkeypatch):
    _energy_switches(monkeypatch)
    gain, _ = models.energy_gain("Thundergod's Wrath", _crit_stats(CritChance=0.0), "Boneshatter", None)
    # 2 hits/s x 3 per Power x 20 x (3,565.15 / 71,303), no k
    assert gain == pytest.approx(2 * 3 * 20 * 0.05)


def test_1055_an_ignites_energy_reads_the_whole_ignite_capped_without_pattomans_row(rules10, monkeypatch):
    _energy_switches(monkeypatch)
    base = {"Speed": 2.0, "HitChance": 100, "CritChance": 0, "EnemyAilmentThreshold": 10000.0,
            "IgniteChanceOnHit": 100, "IgniteDPS": 500.0, "IgniteDuration": 4.0, "IgniteEffMult": 0.5}
    gain, how = models.energy_gain("Cast on Elemental Ailment", base, "Fireball")
    assert gain == pytest.approx(2.0 * 0.2 * models.BOSS_POWER) and "Pattoman" not in how
    big = {**base, "IgniteDPS": 50000.0}
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", False)
    assert models.energy_gain("Cast on Elemental Ailment", big, "Fireball")[0] == pytest.approx(2.0 * models.BOSS_POWER)


# ---- 1.0.0 line 910: one cooldown use a grenade fired (OVERCOUNT before) ----

def test_910_a_cooldown_capped_throw_gets_one_grenade_a_cooldown_use(rules10):
    # PoB: 2 throws/s uncapped, 1 use / 2 s cooldown -> 0.5 throws/s; 3 grenades a throw
    rate = {"speed": 0.5, "castRate": 2.0, "cooldown": 2.0, "repeats": 1}
    share, how = models.grenade_cooldown_share(3, rate)
    assert share == pytest.approx(0.5 / (3 * 0.5)) and "910" in how
    # an uncapped skill: the cooldown never binds (6 grenades/s needed, 10 uses/s given)
    assert models.grenade_cooldown_share(3, {"speed": 2.0, "castRate": 2.0, "cooldown": 0.1, "repeats": 1})[0] == 1.0
    # part-way: 3 x 1 throw/s = 3 grenades/s wanted, 2 uses / 1 s = 2 given, PoB 1 throw/s
    assert models.grenade_cooldown_share(3, {"speed": 1.0, "castRate": 1.0, "cooldown": 1.0, "repeats": 2})[0] == \
        pytest.approx(2 / 3)


def test_910_the_05_path_and_one_grenade_keep_x1(rules05):
    rate = {"speed": 0.5, "castRate": 2.0, "cooldown": 2.0, "repeats": 1}
    assert models.grenade_cooldown_share(3, rate) == (1.0, "")


def test_910_one_grenade_is_never_cut(rules10):
    assert models.grenade_cooldown_share(1, {"speed": 0.5, "castRate": 2.0, "cooldown": 2.0, "repeats": 1})[0] == 1.0


def test_910_the_throw_model_takes_the_share(rules10):
    from builder.search.models import Skill

    eg = Skill("Explosive Grenade", 1, attack=True)
    sets = [{"label": "Explosive Grenade", "TotalDPS": 100.0, "ProjectileCount": 3, "AreaOfEffectRadius": 24}]
    capped = {"speed": 0.5, "castRate": 2.0, "cooldown": 2.0, "repeats": 1}
    mods, notes = models.grenade_count_model(eg, "Explosive Grenade", sets, {}, rate=capped)
    # all 3 bursts reach the boss, but 1 grenade a cooldown use: x1 of PoB's one burst a throw -> no mod
    assert mods == [] and notes == []
    half = {"speed": 1.0, "castRate": 1.0, "cooldown": 1.0, "repeats": 2}
    mods, notes = models.grenade_count_model(eg, "Explosive Grenade", sets, {}, rate=half)
    assert mods[0]["value"] == pytest.approx(100.0) and mods[0][models.HIT_CUT_PER_USE] == pytest.approx(2.0)
    assert "910" in notes[0]["basis"] and "cooldown use" in notes[0]["play"]
    # no rate given: as 0.5 (x3)
    assert models.grenade_count_model(eg, "Explosive Grenade", sets, {})[0][0]["value"] == pytest.approx(200.0)


def test_910_cluster_grenades_primaries_spend_uses_its_minis_dont(rules10):
    from builder.search.models import Skill

    sets = [{"label": "Primary Grenade", "TotalDPS": 10.89, "ProjectileCount": 2, "AreaOfEffectRadius": 25},
            {"label": "Mini Grenades", "TotalDPS": 7.24}]
    cg = Skill("Cluster Grenade", 1, attack=True)
    stats = {"AreaOfEffectMod": 1.0, "_boss": "The Bodach", "_held": (1.0, "held")}
    free, _ = models.cluster_grenade_model(cg, "Primary Grenade", sets, stats, fuse=2.0)
    capped = {"speed": 0.5, "castRate": 2.0, "cooldown": 2.0, "repeats": 1}
    cut, notes = models.cluster_grenade_model(cg, "Primary Grenade", sets, stats, fuse=2.0, rate=capped)
    assert (1 + cut[0]["value"] / 100) == pytest.approx((1 + free[0]["value"] / 100) * 0.5, rel=1e-6)
    assert cut[0][models.HIT_CUT_PER_USE] == pytest.approx(free[0][models.HIT_CUT_PER_USE] * 0.5)
    assert "910" in notes[0]["basis"]


# ---- 1.0.0 line 903: Toxic Growth fires 4 Pustules (was 5), Limit 12 (was 5) ----

def test_903_toxic_growths_count_and_limit(rules10):
    assert models.toxic_pustules() == 4.0
    # the bridge's 0.5 base with quality 5 plus one "+1 to Limit" line: 12 + 1
    assert models.toxic_growth_limit("Toxic Growth", [{"pustuleLimit": 6, "pustuleLimitBase": 5}]) == 13.0
    # an older row without the base: the 0.5 base 5 taken off
    assert models.toxic_growth_limit("Toxic Growth", [{"pustuleLimit": 5}]) == 12.0
    assert models.toxic_growth_limit("Toxic Growth", []) == 12.0
    assert models.plants_upper("Toxic Growth")[0] == 4.0


def test_903_the_05_path(rules05):
    assert models.toxic_pustules() == 5.0
    assert models.toxic_growth_limit("Toxic Growth", [{"pustuleLimit": 6, "pustuleLimitBase": 5}]) == 6.0
    assert models.toxic_growth_limit("Toxic Growth", []) == 5.0
    assert models.plants_upper("Toxic Growth")[0] == 5.0


# ---- 1.0.0 line 892: Ice Fragments once per enemy per skill use (each Empowered attack one use: R101-47) ----

def test_892_one_burst_per_empowered_attack(rules10):
    bursts, how = models.ice_tipped_bursts(0.4, 4.0)
    assert bursts == pytest.approx(0.4) and "892" in how and "R101-47" in how and "0.100/s" in how


def test_892_the_05_path(rules05):
    assert models.ice_tipped_bursts(0.4, 4.0) == (0.4, "")


# ---- 1.0.0 line 935: Eye of Winter's numbers over PoB's 0.5 gem data ----

def _eye(first=None):
    from builder.search.models import Skill

    return Skill(models.EYE, 1, spell=True, level_stats={} if first is None else {models.EYE_FIRST_STAT: first})


def test_935_the_notes_numbers_over_05_data(rules10):
    assert models.eye_first_more(_eye()) == 400.0 and models.eye_first_more(_eye(900.0)) == 400.0
    assert models.eye_shard_rate(_eye(900.0), 30.0) == 20.0 and models.eye_shard_rate(_eye(), 0.0) == 20.0
    assert models.eye_shard_rate(_eye(), 32.0) == 22.0  # (a "+2" line kept)
    mods, notes = models.eye_of_winter_1_0_mods(_eye(900.0))
    assert {m["name"]: round(m["value"], 2) for m in mods} == {"Damage": round(100 * (54 / 99 - 1), 2)}
    assert not any(m["name"] == "Speed" for m in mods)  # (the cast time is CAST_TIME_10's: cut once, MECHBB3)
    assert "935" in notes[0]["basis"]


def test_935_no_double_cut_once_the_data_is_10s(rules10):
    eye = _eye(400.0)
    assert models.eye_first_more(eye) == 400.0 and models.eye_shard_rate(eye, 20.0) == 20.0
    assert models.eye_of_winter_1_0_mods(eye) == ([], [])


def test_935_the_05_path(rules05):
    assert models.eye_first_more(_eye()) == 900.0 and models.eye_shard_rate(_eye(), 30.0) == 30.0
    assert models.eye_of_winter_1_0_mods(_eye(900.0)) == ([], [])


# ---- 1.0.0 line 945: Spark's re-hit interval 0.66 -> 1 s (rows only; the headline is one hit a cast) ----

def test_945_spark_rehit(rules10):
    assert models.spark_rehit() == 1.0


def test_945_spark_rehit_05(rules05):
    assert models.spark_rehit() == 0.66


# ---- 1.0.0 line 1021: Twister's re-hit interval 0.66 -> 1 s (the cap k and the pass term) ----

def test_1021_twister_hits_cap_falls(rules10):
    from builder.search import recovery

    stats = {"Duration": 3.0, "ProjectileCount": 50.0, "ProjectileSpeedMod": 1.0, "AreaOfEffectRadiusMetres": 0.5}
    head, open_row, how = recovery.twister_hits(stats, 1.0)
    assert recovery.twister_interval() == 1.0 and head <= 4.0 + 1e-9 and "at most 4" in how


def test_1021_twister_05(rules05):
    from builder.search import recovery

    stats = {"Duration": 3.0, "ProjectileCount": 50.0, "ProjectileSpeedMod": 1.0, "AreaOfEffectRadiusMetres": 0.5}
    assert "at most 5" in recovery.twister_hits(stats, 1.0)[2]


# ---- 1.0.0 line 954: Earthquake's eruption delay is a detonation time ----

def test_954_the_fuse_is_the_detonation_time(rules10):
    assert models.earthquake_fuse_1_0(0.0) == models.EARTHQUAKE_FUSE_1_0 == 4.0
    assert models.earthquake_fuse_1_0(3.0) == 3.0
    # (R101-48: the build's Detonation Time lines scale the 4 s; PoB's own DetonationTime, where it has one, already does)
    assert models.earthquake_fuse_1_0(0.0, 0.75) == pytest.approx(3.0) and models.earthquake_fuse_1_0(3.0, 0.5) == 3.0
    from builder.search.models import Skill

    eq = Skill(models.EARTHQUAKE, 1, attack=True)
    mods, notes = models.earthquake_limit_model(eq, models.EARTHQUAKE_SET, 3.0, 6.0, 4.0, None)
    assert mods[0]["value"] == pytest.approx(100 * (1.5 / 3.0 - 1)) and "954" in notes[0]["basis"]
    assert "can't overlap" not in notes[0]["basis"]


def test_954_05_keeps_the_overlap_row(rules05):
    from builder.search.models import Skill

    eq = Skill(models.EARTHQUAKE, 1, attack=True)
    assert "can't overlap" in models.earthquake_limit_model(eq, models.EARTHQUAKE_SET, 3.0, 6.0, 4.0, None)[1][0]["basis"]

# ---- 1.0.0 line 1042: Grim Pillars' 5 spears, slower cast and lower damage over PoB's 0.5 gem data ----

def test_1042_the_notes_numbers_over_05_data(rules10):
    assert models.grim_pillars_made(8.0) == 5.0 and models.grim_pillars_made(0.0) == 5.0
    assert models.grim_pillars_made(10.0) == 7.0  # (quality's +2 kept: R101-50, MEDIUM)
    mods, notes = models.grim_pillars_1_0_mods(models.GRIM_PILLARS, "Explosion", 8.0, 3)
    assert {m["name"]: round(m["value"], 2) for m in mods} == {"Damage": round(100 * (319 / 398 - 1), 2)}
    assert not any(m["name"] == "Speed" for m in mods)  # (the cast time is CAST_TIME_10's: cut once, MECHBB3)
    assert all(m["group"] == 3 for m in mods) and "1042" in notes[0]["basis"]
    pillars = models.grim_pillars_1_0_mods(models.GRIM_PILLARS, "Pillars", 8.0)[0]
    assert pillars[0]["value"] == pytest.approx(100 * (185 / 248 - 1), abs=0.25)  # (the export's 0.7481 at 20)


def test_1042_the_eruption_ratio_by_gem_level(rules10):
    """(RECHECK3C) the 1.0 export: GrimPillarsPlayer's ratio falls with level (x0.800 at 1, 0.772 at 13, 0.655 at 40);
    GrimPillarsExplodePlayer's is x0.800 at every level."""
    def ratio(scored, level):
        return 1 + models.grim_pillars_1_0_mods(models.GRIM_PILLARS, scored, 8.0, 2, level)[0][0]["value"] / 100
    assert ratio("Pillars", 1) == pytest.approx(0.8000, abs=1e-4)
    assert ratio("Pillars", 13) == pytest.approx(0.7720, abs=1e-4)
    assert ratio("Pillars", 40) == pytest.approx(0.6554, abs=1e-4)
    assert ratio("Pillars", None) == pytest.approx(0.7481, abs=1e-4)
    assert ratio("Explosion", 1) == ratio("Explosion", 40) == pytest.approx(319 / 398, abs=2e-3)
    notes = models.grim_pillars_1_0_mods(models.GRIM_PILLARS, "Pillars", 8.0, 2, 13)[1]
    assert "gem level 13" in notes[0]["basis"] and "export" in notes[0]["basis"]


def test_1042_no_double_cut_once_the_data_is_10s(rules10):
    assert models.grim_pillars_made(5.0) == 5.0 and models.grim_pillars_made(6.0) == 6.0
    assert models.grim_pillars_1_0_mods(models.GRIM_PILLARS, "Explosion", 5.0) == ([], [])


def test_1042_the_05_path(rules05):
    assert models.grim_pillars_made(8.0) == 8.0 and models.grim_pillars_made(0.0) == 8.0
    assert models.grim_pillars_1_0_mods(models.GRIM_PILLARS, "Explosion", 8.0) == ([], [])


# ---- 1.0.0 lines 912 / 914 / 920: the Heat spenders consume 5 Heat (was 15) ----

def test_912_914_920_spenders_take_5_heat(rules10):
    from builder.search.models import Skill

    assert {n: models.heat_cost(n) for n in models.HEAT_SPENDERS} == {
        "Explosive Grenade": 5.0, "Cluster Grenade": 5.0, "Incendiary Shot": 5.0}
    # Cluster Grenade at 1 use/s on 3 Heat/s: 60% of uses find their 5 (0.5: 20% of uses at 15)
    mods, notes = models.heat_consumed_model(Skill("Cluster Grenade", group=1, attack=True), {"Speed": 1.0}, 3.0, "x")
    assert notes[0]["value"] == "60% of uses" and mods[0]["scale"] == pytest.approx(30.0)


def test_912_914_920_the_05_path(rules05):
    assert models.heat_cost("Cluster Grenade") == 15.0


# ---- 1.0.0 line 924: Rapid Shot no longer overheats (no 10 s lockout) ----

def test_924_rapid_shot_fires_the_whole_fight(rules10):
    from builder.search.models import Skill

    main = Skill("Rapid Shot", group=1, attack=True)
    rapid = Skill("Rapid Shot", group=1, attack=True, level_stats={"maximum_number_of_crossbow_heat_stacks": 45})
    mods, notes = models.heat_model(main, {"Speed": 8}, rapid, [])
    assert mods == [] and "924" in notes[0]["basis"]
    # a side Grenade at 1 use/s asks 5 Heat/s of the 8 made: every throw finds its Heat
    mods, _ = models.heat_model(main, {"Speed": 8}, rapid, [("Explosive Grenade", 1.0, "x")])
    assert mods[0]["skill"] == "Explosive Grenade" and mods[0]["scale"] == pytest.approx(50.0)


def test_924_the_05_lockout(rules05):
    from builder.search.models import Skill

    main = Skill("Rapid Shot", group=1, attack=True)
    assert models.heat_model(main, {"Speed": 8}, None, [])[0][0]["scale"] < 0


# ---- 1.0.0 lines 852 / 959 / 515: Total Attack Time becomes Added Attack Time (scales with attack speed) ----

def test_852_added_attack_time_scales_with_speed(rules10):
    from builder.search.models import Skill

    wing = Skill("Wing Blast", group=2, attack=True, attack_time_added=0.3, speed_mult=1.5)
    mods, notes = models.added_attack_time_1_0(wing)
    # (R10 MECHBB3, A67-31: 0.5's Total off as written, the Added time as PoB's Speed BASE, which PoB divides by m)
    assert [(m["name"], m["value"]) for m in mods] == [("TotalAttackTime", -0.3), ("Speed", 0.3)]
    assert mods[0]["group"] == 2 and "852" in notes[0]["basis"]
    # Righteous Descent's own line (515): 2 s Total -> 2.5 s Added
    rd = Skill("Righteous Descent", group=1, attack=True, attack_time_added=2.0, speed_mult=1.6)
    rd_mods = models.added_attack_time_1_0(rd)[0]
    assert (rd_mods[0]["value"] + rd_mods[1]["value"] / 1.6) == pytest.approx(2.5 / 1.6 - 2.0, abs=1e-3)
    # nothing read (PoB 1.0 data, or no added time), or a spell: nothing
    assert models.added_attack_time_1_0(Skill("Wing Blast", group=2, attack=True, speed_mult=1.5)) == ([], [])
    assert models.added_attack_time_1_0(Skill("Comet", group=2, spell=True, attack_time_added=1.0,
                                              speed_mult=1.5)) == ([], [])


def test_959_the_leaps_distance_part_scales_too(rules10):
    from builder.search.models import Skill

    leap = Skill("Leap Slam", group=1, attack=True, melee=True, attack_time_added=0.65, speed_mult=2.0)
    mods, notes = models.leap_time_model(leap, 3.0, 1.0, 1.0)
    assert mods[0]["value"] == pytest.approx(0.5 / 2.0, abs=1e-3) and "959" in notes[0]["basis"]


def test_852_the_05_path(rules05):
    from builder.search.models import Skill

    wing = Skill("Wing Blast", group=2, attack=True, attack_time_added=0.3, speed_mult=1.5)
    assert models.added_attack_time_1_0(wing) == ([], [])
    leap = Skill("Leap Slam", group=1, attack=True, melee=True, attack_time_added=0.65, speed_mult=2.0)
    assert models.leap_time_model(leap, 3.0, 1.0, 1.0)[0][0]["value"] == pytest.approx(0.5)


# ---- 1.0.0 line 1019: Thunderous Leap travels 15% less (the own-travel row) ----

def _leap_usage():
    from tests.test_gem37 import _usage

    return _usage("Thunderous Leap", 1.0)


def test_1019_thunderous_leap_travels_less(rules10, fresh_rules):
    metres, how = _leap_usage().own_travel_rate("Hit and Run")[1:4:2]
    assert metres == pytest.approx(5.1) and "1.0: 15% less travel" in how


def test_1019_the_05_path(rules05, fresh_rules):
    assert _leap_usage().own_travel_rate("Hit and Run")[1] == pytest.approx(6.0)


# ---- 1.0.0 lines 934 / 946 / 978 / 987: the four curses last 8.4-9 s (Enfeeble 8-9 s) ----

def test_934_946_978_987_curse_durations(rules10):
    assert models.curse_duration_1_0("Vulnerability", 7.4, 7.4) == pytest.approx(9.0)
    assert models.curse_duration_1_0("Temporal Chains", 7.4 * 1.5, 7.4) == pytest.approx(9.0 * 1.5)  # (modifiers kept)
    assert models.curse_duration_1_0("Elemental Weakness", 6.4, 6.4) == pytest.approx(8.4)
    assert models.curse_duration_1_0("Enfeeble", 6.2, 6.2) == pytest.approx(8.0)
    assert models.curse_duration_1_0("Vulnerability", 7.4, 0.0) == pytest.approx(9.0)  # (no base: level 20's)
    assert models.curse_duration_1_0("Vulnerability", 9.0, 9.0) == 9.0  # (1.0 data: no double raise)
    assert models.curse_duration_1_0("Despair", 7.4, 7.4) == 7.4
    assert models.curse_fallback("Enfeeble") == 9.0 and models.curse_fallback("Despair") == models.CURSE_DURATION


def test_934_946_978_987_the_05_path(rules05):
    assert models.curse_duration_1_0("Vulnerability", 7.4, 7.4) == 7.4
    assert models.curse_fallback("Vulnerability") == models.CURSE_DURATION


# ---- 1.0.0 line 992: Flame Breath's cooldown 10 -> 6 s ----

def test_992_flame_breath_cooldown(rules10):
    assert models.flame_breath_cooldown_1_0(10.0, 10) == pytest.approx(6.0)
    assert models.flame_breath_cooldown_1_0(8.0, 10) == pytest.approx(4.8)  # (the build's recovery kept)
    assert models.flame_breath_cooldown_1_0(10.0, None) == pytest.approx(6.0)
    assert models.flame_breath_cooldown_1_0(6.0, 6) == 6.0  # (1.0 data: no double cut)
    from builder.search import conditions

    channel, gap, _ = conditions.flame_breath_cycle(4.0, 0.0, 1000.0, None)  # (no PoB cooldown: the 1.0 fallback)
    assert channel + gap == pytest.approx(6.0, abs=0.01)


def test_992_the_05_path(rules05):
    assert models.flame_breath_cooldown_1_0(10.0, 10) == 10.0


# ---- 1.0.0 line 1070: Galvanic Field's Orb lasts 8 s (was 6) ----

def test_1070_galvanic_orb_lasts_8_s(rules10):
    assert models.galvanic_orb_seconds() == 8.0
    assert models.galvanic_orb_uptime(0.65, 1.0) == pytest.approx(8.0 / (0.65 + 1.0 + 8.0))


def test_1070_the_05_path(rules05):
    assert models.galvanic_orb_uptime(0.65, 1.0) == pytest.approx(6.0 / (0.65 + 1.0 + 6.0))


# ---- 1.0.0 line 982: Ravenous Swarm's swarms no longer expire and attack 40% faster ----

def _swarm(duration):
    from builder.search.models import Skill

    return Skill(name="Ravenous Swarm", cooldown_recovery=1.0, summon={"duration": duration},
                 level_stats={models.REPEAT_STAT: 6000, models.SWARM_MAX_STAT: 3, models.SWARM_RADIUS_STAT: 40})


def test_982_all_swarms_alive_and_faster_on_05_data(rules10):
    from builder.search.models import Skill

    melee = Skill(name="Boneshatter", melee=True, attack=True)
    mods, notes = models.repeat_interval_model([_swarm(9.8)], melee, {}, {})
    # (RECHECK3C: the 1.0 export: 700 ms attacks, was 1000, x1.429; the cap 5 at gem level 20, unread level: 20)
    assert mods[0]["name"] == "Speed" and mods[0]["value"] == pytest.approx(100 * (1000 / 700 - 1), abs=1e-3) and mods[0].get("minion")
    assert notes[0]["value"] == "x5.00" and "982" in notes[0]["basis"] and "Armour Break" in notes[0]["basis"]
    mods, notes = models.repeat_interval_model([_swarm(0.0)], melee, {}, {})  # (1.0 data: no duration, PoB's speed)
    assert len(mods) == 1 and notes[0]["value"] == "x3.00"


def test_982_swarm_cap_by_gem_level_from_the_export(rules10):
    """(RECHECK3C) RavenousSwarmPlayer ravenous_swarm_maximum_swarm_count 3 + (level - 1) // 8 (0.5: 3 at every level)."""
    from builder.search.models import Skill

    assert [models.swarm_cap_1_0(lv) for lv in (1, 8, 9, 16, 17, 20, 33, 40)] == [3, 3, 4, 4, 5, 5, 7, 7]
    low = _swarm(9.8)
    low.gem_level = 5
    notes = models.repeat_interval_model([low], Skill(name="Boneshatter", melee=True, attack=True), {}, {})[1]
    assert notes[0]["value"] == "x3.00"


def test_982_the_05_path(rules05):
    from builder.search.models import Skill

    mods, notes = models.repeat_interval_model([_swarm(9.8)], Skill(name="Boneshatter", melee=True, attack=True), {}, {})
    assert len(mods) == 1 and notes[0]["value"] == "x1.63"


# ---- 1.0.0 line 937: Fire Infusion grants 100% MORE Damage (was increased) ----

def _storm(rules_on):
    from builder.search.models import Skill

    sets = [{"label": "Firestorm", "TotalDPS": 100.0, "Speed": 5.0}, {"label": "Ice Bolts", "TotalDPS": 50.0},
            {"label": "Lightning Bolts", "TotalDPS": 50.0}]
    mods, notes = models.firestorm_infusion_model(Skill("Firestorm", group=1, spell=True), "Firestorm", sets,
                                                  {"Fire": (0.5, "x")})
    return next(m for m in mods if m["name"] == "Damage"), notes[0]["basis"]


def test_937_fire_infusion_is_more(rules10):
    damage, basis = _storm(True)
    assert damage["type"] == "MORE" and damage["value"] == pytest.approx(50.0) and "937" in basis


def test_937_the_05_path(rules05):
    assert _storm(False)[0]["type"] == "INC"


# ---- 1.0.0 line 1066: Trail of Caltrops also lays Caltrops on each Travel-skill use ----

def test_1066_travel_uses_lay_caltrops(rules10):
    base = models.trail_of_caltrops_model(100.0, 1.0, 0.0, every=4.0)[0]
    more, _, notes = models.trail_of_caltrops_model(100.0, 1.0, 0.0, every=4.0, travel=0.5, travel_how="Leap Slam")
    assert base == pytest.approx(3 / 4 * 100) and more == pytest.approx(3 * (1 / 4 + 0.5) * 100)
    assert "1066" in notes[-1]["basis"]
    # the 20-active cap over 8 s holds
    assert models.trail_of_caltrops_model(100.0, 1.0, 0.0, every=4.0, travel=5.0)[0] == pytest.approx(
        20 / models.caltrops_life(models.TRAIL_CALTROPS_SPREAD) * 100)  # (R10 MECHBB3: 8.2 s, R101-59)


def test_1066_the_05_path(rules05):
    assert models.trail_of_caltrops_model(100.0, 1.0, 0.0, every=4.0, travel=0.5)[0] == pytest.approx(3 / 4 * 100)


# ---- 1.0.0 line 1004: Volcano's Limit +1 at gem level 10, +2 at 20 ----

def test_1004_volcano_limit_by_level(rules10):
    from builder.search.models import Skill

    assert [models.volcano_limit(Skill("Volcano", 1, gem_level=n)) for n in (1, 10, 19, 20, 21)] == [1, 2, 2, 3, 3]
    assert models.volcano_limit(Skill("Volcano", 1)) == 3.0  # (no level read: 20's)


def test_1004_the_05_path(rules05):
    from builder.search.models import Skill

    assert models.volcano_limit(Skill("Volcano", 1, gem_level=20)) == 1.0


# ---- 1.0.0 line 901: plants made inside Toxic Bloom are Overgrown ----

def test_901_bloom_overgrows_plants(rules10):
    up, parts, _ = models.overgrown_share([], {}, ["Plants have a 20% chance to immediately Overgrow"], (0.5, "a Bloom"))
    assert up == pytest.approx(1 - 0.5 * 0.8) and "901" in parts[0]
    assert models.overgrown_share([], {}, [], (0.0, ""))[0] == 0.0


def test_901_the_05_path(rules05):
    assert models.overgrown_share([], {}, [], (0.5, "a Bloom"))[0] == 0.0


# ---- 1.0.0 lines 984 / 985 / 986: the Skeletons' Command cooldowns (Shattering Roar 3 s, Ice Armour 6 s / 4 s, Gas
# Arrow 4 s) ----

def test_984_985_986_command_cooldowns(rules10, monkeypatch):
    # (FIXUP8, FIXUP2.txt 07:05: STALE under the 1.0.0c overlay) the Sniper's x4/6 applies only on PoB's 0.5 data; the
    # overlay's minion Gas Arrow already has cooldown 4 (game-27434897 minion.lua), so sniper_cooldown_scale is 1 there
    monkeypatch.setattr(models, "POB_DATA_05", True)
    table = models.command_table()
    assert dict((n, c) for n, c, _ in table[models.SKELETAL_BRUTE])["Shattering Roar"] == 3.0
    assert dict((n, c) for n, c, _ in table["Skeletal Frost Mage"]) == {"Ice Bomb": 8.0, "Ice Armour": 6.0}
    assert dict((n, c) for n, c, _ in table["Skeletal Sniper"])["Gas Arrow"] == 4.0
    assert models.shattering_roar_cooldown() == 3.0 and models.ice_armour_seconds() == 4.0
    assert models.sniper_cooldown_scale() == pytest.approx(4 / 6)
    assert models.COMMANDS["Skeletal Sniper"][0][1] == 6.0  # (the 0.5 table itself untouched)
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert models.sniper_cooldown_scale() == 1.0  # (1.0 data: its own 4 s, not cut twice)


def test_984_985_986_the_05_path(rules05):
    assert models.command_table() is models.COMMANDS and models.shattering_roar_cooldown() == 8.0
    assert models.ice_armour_seconds() == 6.0 and models.sniper_cooldown_scale() == 1.0


# ---- the manager's 21:20 note (MECHBB3): Eye of Winter's and Grim Pillars' 1.0 cast times are cut ONCE ----

def test_935_1042_each_cast_is_cut_once(rules10):
    """Only the one 1.0 cast-time table (models.CAST_TIME_10, MECHBC1's) may slow these casts: this lane's 1.0 mods
    carry no Speed MORE; once the table is on the branch (after the train), it holds each new cast time once."""
    speeds = [m for m in models.eye_of_winter_1_0_mods(_eye(900.0))[0]
              + models.grim_pillars_1_0_mods(models.GRIM_PILLARS, "Pillars", 8.0)[0]
              + models.grim_pillars_1_0_mods(models.GRIM_PILLARS, "Explosion", 8.0)[0]
              if m["name"] in ("Speed", "CastSpeed", "TotalCastTime")]
    assert speeds == []
    table = getattr(models, "CAST_TIME_10", None)
    if table is not None and "Eye of Winter" in table:
        assert table["Eye of Winter"][2] == 2.0 and table["Grim Pillars"][2] == 1.0
