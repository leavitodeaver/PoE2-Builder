"""RAMP13 (coverage, GEM66's gem-stat "behaviour" slice shared): each stat the RAMP13 entries close is covered for its
skills, and each model-read stat moves its reader's number. Engine-free (the bridge half: test_engine_ramp13.py)."""
import pytest

from builder.ledger import coverage
from builder.search import models

BATCH1 = [
    ("lightning_storm_max_number_of_storms", "Thunderstorm", "model"),
    ("solar_orb_base_maximum_number_of_orbs", "Solar Orb", "model"),
    ("ritual_of_power_maximum_number_of_rituals", "Profane Ritual", "model"),
    ("number_of_allowed_firewalls", "Flame Wall", "model"),
    ("toxic_pustule_burst_1%_more_damage_per_x_stored_poison", "Toxic Growth", "model"),
    ("toxic_pustule_burst_1%_more_damage_per_x_stored_poison", "Poison Spores", "model"),
    ("toxic_pustule_burst_1%_more_damage_per_x_stored_poison", "Toxic Domain", "model"),
    ("hexblast_damage_+%_final_per_second_remaining_curse_duration", "Hexblast", "model"),
    ("hexblast_maximum_number_of_explosions", "Hexblast", "model"),
]


@pytest.mark.parametrize("stat, skill, status", BATCH1)
def test_ramp13_batch1_covered(stat, skill, status):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and got[0] == status and "ramp13" in got[1], got


def test_a_limit_moves_the_chosen_presses():
    """models.duration_press_rate reads the bridge's instanceLimit (now Thunderstorm's / Solar Orb's / Profane Ritual's /
    Flame Wall's Limit stat too): the chosen presses count up to Limit / duration."""
    storm = {"name": "Thunderstorm", "duration": 12.0, "speed": 1.5}
    one = models.duration_press_rate({**storm, "instanceLimit": 1}, 0.5)[0]
    two = models.duration_press_rate({**storm, "instanceLimit": 2}, 0.5)[0]
    walls = models.duration_press_rate({**storm, "name": "Flame Wall", "duration": 6.0, "instanceLimit": 3}, 2.0)[0]
    assert two == pytest.approx(2 / 12.0) and walls == pytest.approx(3 / 6.0)
    assert one == pytest.approx(0.5)  # (one instance: MECHB74's on-use presses, not a Limit cap)


def test_the_stored_poison_per_percent_moves_the_burst():
    """models.pustule_stored reads toxic_pustule_burst_1%_more_damage_per_x_stored_poison (bridge storedPoisonPerPercent)."""
    low = models.pustule_stored([{"storedPoisonPerPercent": 969, "storedPoisonMaxMore": 300}], 10.0, 15.0)[0]
    high = models.pustule_stored([{"storedPoisonPerPercent": 2, "storedPoisonMaxMore": 300}], 10.0, 15.0)[0]
    assert low == pytest.approx(150 / 969) and high == pytest.approx(75.0)


HEX = {models.HEXBLAST_REMAINING_STAT: 10.0, models.HEXBLAST_MAX_STAT: 10.0}  # (quality 20: 0.5 a quality)


@pytest.fixture
def rules05(monkeypatch):
    """(RECHECK6) these pin 0.5's per-second-left quality bonus; 1.0's Hexblast: tests/test_recheck6_hexblast.py"""
    monkeypatch.setenv("POE2_RULES", "0.5")


def test_hexblast_counts_the_duration_left_on_the_curse_it_removes(rules05):
    """(RAMP13, an UNDERCOUNT before) Hexblast's quality: 10% more a second left on the removed curse. Waiting for the
    curse (its cycle longer than the cast interval) detonates it at half its duration left."""
    hexblast, despair = models.Skill("Hexblast", 1, spell=True), models.Skill("Despair", 2, spell=True, cast_time=0.6)
    uses = [models.CurseUse("Despair", 1.0, "cast by hand", True, 7.4)]
    mods, notes = models.hexblast_model([hexblast, despair], uses, {"Speed": 1.0}, hexblast, HEX)
    assert [m["scale"] for m in mods if m["line"] == "1% more Damage"] == [pytest.approx(37.0)]
    plain, _ = models.hexblast_model([hexblast, despair], uses, {"Speed": 1.0}, hexblast)
    assert not [m for m in plain if m["line"] == "1% more Damage"]  # (no quality read: as before)


def test_hexblast_casting_slower_finds_less_duration_left(rules05):
    hexblast = models.Skill("Hexblast", 1, spell=True)
    uses = [models.CurseUse("Despair", 1.0, "an Aura (Blasphemy)", False, 2.0)]  # found 1/0.3 - 1.5 s after landing
    mods, notes = models.hexblast_model([hexblast], uses, {"Speed": 0.3}, hexblast, HEX)
    assert [m["scale"] for m in mods if m["line"] == "1% more Damage"] == [pytest.approx(10 * (2.0 - (1 / 0.3 - 1.5)), abs=1e-3)]
    assert "x1.0" in notes[0]["value"]


def test_hexblast_explosions_a_cast_cap_the_curses_counted(rules05):
    hexblast = models.Skill("Hexblast", 1, spell=True)
    uses = [models.CurseUse(f"Curse {i}", 1.0, "an Aura", False, 8.0) for i in range(3)]
    capped = {**HEX, models.HEXBLAST_MAX_STAT: 2.0}
    many = models.hexblast_model([hexblast], uses, {"Speed": 5.0}, hexblast, HEX)[0]
    two = models.hexblast_model([hexblast], uses, {"Speed": 5.0}, hexblast, capped)[0]
    less = lambda mods: next(m["scale"] for m in mods if m["line"] == "1% less Damage")  # noqa: E731
    assert less(two) > less(many)


BATCH3 = [
    ("blood_boil_explosion_delay_ms", "Blood Boil", "model"),
    ("blood_boil_%_health_as_corrupted_blood_damage_per_minute", "Blood Boil", "model"),
    ("blood_boil_explosion_area_+%_final_per_boil", "Blood Boil", "model"),
    ("infernal_cry_explosion_delay_ms", "Infernal Cry", "model"),
    ("infernal_cry_explosion_fire_damage_+%_final_per_corpse_power", "Combust", "model"),
    ("snap_proliferation_base_delay_ms", "Snap", "ledger"),
    ("snap_proliferation_delay_range_ms", "Snap", "ledger"),
]


@pytest.mark.parametrize("stat, skill, status", BATCH3)
def test_ramp13_batch3_covered(stat, skill, status):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and got[0] == status and "ramp13" in got[1], got


def test_infernal_crys_combust_gets_an_on_death_row():
    rows = models.on_death_rows({"Infernal Cry"}, {"Infernal Cry"}, {"AddKillsPerSecond": 0.2})
    assert len(rows) == 1 and rows[0]["value"] == "0 on a lone boss" and "UNDERCOUNT" in rows[0]["basis"]
    assert not models.on_death_rows({"Infernal Cry"}, set(), {})  # (only where the objective reads it as on-death)


BATCH4 = [
    ("djinn_damage_+%_final_per_number_of_damaging_skills_my_parent_has_used_recently", "Ruzhan, the Blazing Sword", "model"),
    ("active_skill_tracks_number_of_damaging_skills_recently_for_minions", "Ruzhan, the Blazing Sword", "model"),
]


def test_ruzhans_commands_gain_its_recently_bonus():
    """(RAMP13) Ruzhan's 10% more a damaging skill used Recently: the headline counts the main skill once (used in any
    4 s), the each-use reading a row."""
    command = next(c for c in models.DJINN_COMMANDS if c.name == "Ruzhan's Reckoning")
    rows = [(command, {1: {"AverageDamage": 1000.0}, 2: {"AverageDamage": 500.0}})]
    plain = models.djinn_commands_model(rows, 0.0)[0]
    recent = models.ruzhan_recent(2.0)
    assert recent[:2] == (1.0, 8.0)
    more = models.djinn_commands_model(rows, 0.0, recent=recent)
    assert plain > 0 and more[0] == pytest.approx(plain * 1.1) and "x1.10" in more[2][0]["basis"]
    assert models.ruzhan_recent(0.1)[0] == pytest.approx(0.4) and models.ruzhan_recent(0.0)[0] == 0.0


@pytest.mark.parametrize("stat, skill, status", BATCH4)
def test_ramp13_batch4_covered(stat, skill, status):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and got[0] == status and "ramp13" in got[1], got


@pytest.mark.parametrize("stat, skill", [("galvanic_field_retargeting_delay_ms", "Galvanic Field"),
                                         ("tornado_failled_pull_cooldown_ms", "Tornado")])
def test_ramp13_retarget_and_pull_marked(stat, skill):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and got[0] == "ledger" and "ramp13" in got[1], got


DAUNT = {models.DAUNTLESS_WAIT_STAT: 1500, models.DAUNTLESS_PER_STAT: 3, models.DAUNTLESS_CAP_STAT: 45}


def test_dauntless_holds_the_main_skill_to_its_still_moments():
    """(RAMP13) Dauntless: usable e^(-m (roll + 1.5 s)) of the fight; the bonus from 18% at 1.5 s up to the 45% cap,
    PoB's own (12% with the stationary box) divided out."""
    import math

    main = models.Skill("Boneshatter", 1, attack=True, support_stats=DAUNT)
    mods, notes = models.dauntless_model(main, 0.2, 0.5, True)
    dps = next(m["value"] for m in mods if m["name"] == "DPS")
    hit = next(m["value"] for m in mods if m["name"] == "Damage")
    assert dps == pytest.approx(100 * (math.exp(-0.2 * 2.0) - 1), abs=1e-3)
    bonus = models.dauntless_bonus(0.2, 1.5, 3, 45)
    assert 18 < bonus < 45 and hit == pytest.approx(100 * ((1 + bonus / 100) / 1.12 - 1), abs=1e-3)
    assert models.dauntless_bonus(0.0, 1.5, 3, 45) == 45 and models.dauntless_bonus(100.0, 1.5, 3, 45) == pytest.approx(18)
    assert models.dauntless_model(models.Skill("Boneshatter", 1), 0.2, 0.5, True) == ([], [])
    assert next(m for m in mods if m["name"] == "Damage")["keywordFlags"] == ["Hit"]


def test_dauntless_covered():
    got = coverage.stat_covered(coverage.stat_entries(), "skill_cannot_be_used_unless_stationary_for_X_ms", "Dauntless")
    assert got is not None and got[0] == "model" and "ramp13" in got[1], got


@pytest.mark.parametrize("stat, skill", [("wither_channeled_move_targeting_area_X_units_per_second", "Wither")])
def test_ramp13_movement_targeting_marked(stat, skill):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and got[0] == "ledger" and "ramp13" in got[1], got


def test_shreds_dash_cooldown_is_read_by_the_melee_catch_up():
    # (RAMP16, the manager 6 Dec 00:04 from MECHD20: MECH-D's catch-up model reads Shred's own dash)
    got = coverage.stat_covered(coverage.stat_entries(), "frozen_claws_dash_cooldown_ms", "Shred")
    assert got is not None and got[0] == "model" and got[1] == "model-read-ramp16-shred-dash-cooldown", got


def test_tempest_bells_combo_only_from_its_own_weapon_set_even_with_martial_master(monkeypatch):
    """(RAMP13) combo_only_stacks_from_hits_with_weapon_restriction (usageRules comboWeaponOnly): Martial Master no longer
    lets a Strike on the other weapon set build Tempest Bell's Combo; a Combo Finisher still takes it."""
    from builder.search.usage import Usage
    from tests.test_usage import ComboBuild, FakeConditions, combo_group

    monkeypatch.setattr("builder.search.usage._RULES", None)
    rules = {"Tempest Bell": {"usageCondition": True, "comboWeaponOnly": True,
                              "stats": {"active_skill_required_number_of_combo_stacks": 4}},
             "Combo Finisher II": {"addsUsageCondition": True,
                                   "stats": {"support_combo_finisher_required_number_of_combo_stacks": 5}}}
    types = {"Tempest Bell": ["Attack", "Melee", "Area"], "Falling Thunder": ["Attack", "Melee", "Area"],
             "Combo Finisher II": [], "Boneshatter": ["Attack", "Melee", "Slam"]}
    build = ComboBuild(rules, types, [], {"Tempest Bell": 1.0, "Falling Thunder": 1.0, "Boneshatter": 3.0})
    build.stats = {"passives": [{"name": "Martial Master"}]}
    usage = Usage(build, FakeConditions())
    build.group_list = [combo_group(0, "Tempest Bell", set2=False), combo_group(2, "Boneshatter", set1=False)]
    assert usage.combo_builders("Tempest Bell") == []
    build.group_list = [combo_group(0, "Falling Thunder", "Combo Finisher II", set2=False),
                        combo_group(2, "Boneshatter", set1=False)]
    assert usage.combo_builders("Combo Finisher II") == [(2, "Boneshatter")]
    build.group_list = [combo_group(0, "Tempest Bell", set2=False), combo_group(2, "Boneshatter", set2=False)]
    assert usage.combo_builders("Tempest Bell") == [(2, "Boneshatter")]  # (same set: Martial Master's any Attack)


@pytest.mark.parametrize("skill", ["Tempest Bell", "Mantra of Destruction"])
def test_combo_weapon_only_covered(skill):
    got = coverage.stat_covered(coverage.stat_entries(), "combo_only_stacks_from_hits_with_weapon_restriction", skill)
    assert got is not None and got[0] == "model" and "ramp13" in got[1], got
