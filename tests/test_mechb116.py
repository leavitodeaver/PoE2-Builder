"""MECHB116: the one rule for placed areas on MECH-B's own models (AUDIT60 A60-100 / AUDIT61 A61-6): a storm, cloud or
ground effect reaches the boss only while it stays in reach (bosses.stay_share). Pure."""
import math

import pytest

from builder.search import bosses, models
from builder.search.models import Skill

TEMPEST = "Trigger Elemental Storm on Critical Hit with Spells"
BOSS = {"_boss": bosses.DEFAULT}


def test_a_storm_stays_on_the_boss_for_the_stay_share_of_its_life():
    stay, fixed, how = models.storm_stay(BOSS, 1.8, 5.0)
    want, _ = bosses.stay_share(BOSS, 1.8, 5.0)
    assert stay == pytest.approx(want) and 0 < stay < 1 and "5 s" in how
    assert fixed == pytest.approx(bosses.stay_share(BOSS, 1.8, 5.0, moves="fixed")[0])
    # no radius / duration read: the base 1.8 m and 5 s
    assert models.storm_stay(BOSS, 0.0, 0.0)[0] == pytest.approx(stay)
    # a wider storm keeps the boss longer
    assert models.storm_stay(BOSS, 4.0, 5.0)[0] > stay


def test_tempest_callers_storms_are_cut_by_the_boss_leaving_them():
    main = Skill("Spark", group=1, spell=True)
    storm = Skill("Elemental Storm", group=4, spell=True, triggered=True)
    stats = {"Speed": 1.4286, "HitChance": 100, "CritChance": 10}
    info = {"hit": 30.8, "cooldown": 3.003, "duration": 5.016, "element": "Lightning", "set": 3}
    still, _, _ = models.tempest_caller_model([TEMPEST], stats, [main, storm], main, info)
    mods, notes, groups = models.tempest_caller_model([TEMPEST], stats, [main, storm], main, info, (0.5, 0.4, "half"))
    rate = 1.4286 / (math.ceil(3.003 * 1.4286) + 10 - 1)
    up = rate * 5.016
    assert still[0]["value"] == pytest.approx(100 * (up - 1), rel=1e-3)  # (no stay given: the boss stays, x1)
    assert mods[0]["value"] == pytest.approx(100 * (up * 0.5 - 1), rel=1e-3) and groups == {4}
    basis = notes[0]["basis"]
    assert "50% of its life" in basis and f"standing still x{up:.3f}" in basis and f"x{up * 0.4:.3f}" in basis


def test_a_storm_main_is_cut_by_the_boss_leaving_its_storms():
    storm = Skill("Elemental Storm", 1, triggered=True, skill_id="ElementalStormPlayer")
    feeders = [{"name": "Frost Bomb", "uses": 1.0, "crit": 30.0, "how": "pressed", "types": {"Spell"}}]
    mods, notes = models.granted_main_model(storm, [TEMPEST], feeders, 1.0, 3.0, duration=5.0, stay=(0.6, 0.5, "x"))
    rate = next(m["value"] for m in mods if m.get("key") == "triggerRate")
    more = next(m for m in mods if m.get("kind") == "Raw")
    assert more["value"] == pytest.approx(100 * (rate * 5.0 * 0.6 - 1), abs=0.1)
    assert "60% of each storm's life" in notes[0]["basis"]
    # no stay: the old reading
    mods, _ = models.granted_main_model(storm, [TEMPEST], feeders, 1.0, 3.0, duration=5.0)
    assert next(m for m in mods if m.get("kind") == "Raw")["value"] == pytest.approx(100 * (rate * 5.0 - 1), abs=0.1)


def test_the_storms_hits_for_the_bars_read_the_stay():
    rate, up, hits, _ = models.storm_rate_entry(0.25, 5.0, "x", 0.5)
    assert up == pytest.approx(1.25) and hits == pytest.approx(1.25 * 0.5 / models.STORM_INTERVAL)
    assert models.storm_rate_entry(0.25, 5.0, "x")[2] == pytest.approx(1.25 / models.STORM_INTERVAL)


def test_the_storm_stay_switch_reads_the_old_reading(monkeypatch):
    monkeypatch.setattr(models, "STORM_STAY", False)
    assert models.storm_stay(BOSS, 1.8, 5.0)[:2] == (1.0, 1.0)


def test_a_placed_skill_keeps_the_boss_for_the_stay_share_of_its_window():
    # a side Thunderstorm pressed once per its 12 s: the boss stays in its 2.3 m for stay_share(2.3, 12)
    factor, notes = models.placed_skill_model("Thunderstorm", 1 / 12, 12.0, 2.3, BOSS, "once per its duration")
    want = bosses.stay_share(BOSS, 2.3, 12.0)[0]
    assert factor == pytest.approx(want) and 0 < factor < 1
    assert "standing still x1" in notes[0]["basis"] and "side skill" in notes[0]["label"]
    # a main recast every 0.5 s: the window is 0.5 s, so it loses far less
    main_factor, notes = models.placed_skill_model("Thunderstorm", 2.0, 12.0, 2.3, BOSS, "PoB's Speed", main=True)
    assert main_factor == pytest.approx(bosses.stay_share(BOSS, 2.3, 0.5)[0]) and main_factor > factor
    assert "the main skill" in notes[0]["label"]


def test_a_placed_skill_reads_its_base_radius_and_duration_without_pob_s():
    factor, _ = models.placed_skill_model("Solar Orb", 0.0, 0.0, 0.0, BOSS, "none")
    assert factor == pytest.approx(bosses.stay_share(BOSS, 2.5, 10.0)[0])


def test_the_tornado_row_says_it_may_follow_the_boss():
    _, notes = models.placed_skill_model("Tornado", 0.125, 8.0, 3.0, BOSS, "x")
    assert "follows the boss x1 (UNVERIFIED)" in notes[0]["basis"]


def test_other_skills_and_the_switch_read_pob_s(monkeypatch):
    assert models.placed_skill_model("Fireball", 1.0, 8.0, 3.0, BOSS, "x") == (1.0, [])
    monkeypatch.setattr(models, "PLACED_STAY", False)
    assert models.placed_skill_model("Tornado", 0.125, 8.0, 3.0, BOSS, "x") == (1.0, [])


def test_hayoxis_annihilation_lands_only_while_the_boss_is_still_in_its_column():
    from dataclasses import replace  # noqa: F401
    despair = Skill("Despair", group=4, spell=True, cast_time=0.5, cooldown=2.0)
    blast = Skill(models.ANNIHILATION, group=4, spell=True, triggered=True)
    main = Skill("Spark", group=1, spell=True)
    by_hand = models.CurseUse("Despair", 1.0, "cast by hand every 8 s", True, 8.0)
    still = models.annihilation_model([despair, blast, main], [by_hand], main)
    moved = models.annihilation_model([despair, blast, main], [by_hand], main, None, BOSS)
    there = (bosses.still_there(BOSS, 1.7, 7.0)[0] * bosses.stay_share(BOSS, 1.7, 2.0)[0])
    rate = lambda got: next(m for m in got[0] if m.get("key") == "triggerRate")["value"]  # noqa: E731
    assert 0 < there < 1 and rate(moved) == pytest.approx(rate(still) * there, rel=1e-3)
    assert rate(still) == pytest.approx(2 / 7 * 6, abs=1e-3)
    basis = moved[1][0]["basis"]
    assert "still within the 1.7 m column 7 s after" in basis and "standing still x1" in basis
    # the eruptions a second (the note's value) are unchanged: the hits on the boss are cut
    assert moved[1][0]["value"] == still[1][0]["value"]


def test_volcanos_sprays_reach_the_boss_only_while_it_stays_in_their_disc():
    sets = [{"label": "Eruption", "AverageDamage": 100.0}, {"label": "Projectiles", "AverageDamage": 20.0}]
    main = Skill.of({"name": models.VOLCANO, "group": 1, "levelStats": {}, "cooldownRecovery": 1.0})
    still = models.volcano_channel_model(main, "Eruption", sets, cast_rate=0.5)
    moved = models.volcano_channel_model(main, "Eruption", sets, cast_rate=0.5, boss=BOSS)
    stay = bosses.stay_share(BOSS, 3.0, 8.0)[0]  # (an eruption every 10 s: each Volcano lives its 8 s)
    assert 0 < stay < 1
    assert moved[0][2]["value"] == pytest.approx(still[0][2]["value"] * stay, abs=2e-3)
    # the eruption's own parts are unchanged
    assert moved[0][0]["value"] == still[0][0]["value"] and moved[0][1]["value"] == still[0][1]["value"]
    assert "within its 3.00 m disc" in moved[1][0]["basis"] and "standing still x" in moved[1][0]["basis"]


def test_kalguurs_rune_erupts_on_the_boss_only_if_it_is_still_there():
    slam = Skill("Boneshatter", 1)
    still = models.kalguur_rune_model(slam, 0.1, 1.0, 4.0, 1, 0.5)
    moved = models.kalguur_rune_model(slam, 0.1, 1.0, 4.0, 1, 0.5, boss=BOSS)
    there = bosses.still_there(BOSS, 2.4, 4.0)[0]
    rate = lambda got: next(m for m in got[0] if m.get("key") == "triggerRate")["value"]  # noqa: E731
    assert 0 < there < 1 and rate(moved) == pytest.approx(rate(still) * there, abs=1e-3)
    assert "standing still" in moved[1][0]["basis"] and "taken still" in still[1][0]["basis"]
    # PoB's radius read where given
    wide = models.kalguur_rune_model(slam, 0.1, 1.0, 4.0, 1, 0.5, boss=BOSS, radius=4.0)
    assert rate(wide) > rate(moved)


def test_hailstorm_rounds_rain_reaches_the_boss_only_while_it_stays_in_it():
    hail = Skill(models.HAILSTORM_ROUNDS, 1)
    stats = {"Speed": 0.636, "ReloadTime": 0.3, "BoltCount": 55, "AreaOfEffectRadius": 10,
             "AreaOfEffectRadiusSecondary": 40, "FiringRate": 0.636}
    still, _ = models.hailstorm_rounds_model(hail, stats, (0.3, "a"), (1.5, "b"))
    moved, notes = models.hailstorm_rounds_model(hail, stats, (0.3, "a"), (1.5, "b"), boss_moves=BOSS)
    bolts = (1 / 0.3) / 0.636  # (bolts a use: made a second over the uses a second)
    stay = bosses.stay_share(BOSS, 4.0, bolts * 0.1)[0]
    f = lambda m: 1 + m[0]["value"] / 100  # noqa: E731
    assert 0 < stay < 1 and f(moved) == pytest.approx(f(still) * stay, abs=2e-3)
    assert "the one rule" in notes[0]["basis"] and "standing still x1" in notes[0]["basis"]


def test_tempest_bells_shockwaves_reach_the_boss_only_while_it_stays_by_the_bell():
    builder = ("Quarterstaff Strike", 2.0, 100.0, True)
    still = models.tempest_bell_model(0.19, 1.1, builder, 98.6, 23.5, 6.0, [])
    moved = models.tempest_bell_model(0.19, 1.1, builder, 98.6, 23.5, 6.0, [], boss=BOSS)
    strikes = 2.0 * (1 - 0.19 / 1.1)
    per_bell = min(10, 6.0 / 0.3)
    waves = min(strikes, 0.19 * per_bell)
    t = min((waves / 0.19) / min(strikes, 1 / 0.3), 6.0)
    stay = bosses.stay_share(BOSS, 2.6, t)[0]
    assert 0 < stay < 1
    assert moved[0][0]["value"] == pytest.approx(still[0][0]["value"] * stay, rel=1e-3)
    assert "the one rule" in moved[1][0]["basis"]


def test_echoing_crys_echoes_land_only_where_the_boss_still_is():
    cry = Skill("Seismic Cry", group=2)
    mods, notes = models.warcry_echo_model([cry], {2: ["Echoing Cry"]}, {"Seismic Cry"}, None, BOSS,
                                           {"Seismic Cry": 3.0})
    landed = (bosses.still_there(BOSS, 3.0 * math.sqrt(2), 1.3)[0] + bosses.still_there(BOSS, 3.0 * math.sqrt(3), 2.6)[0])
    assert 0 < landed < 2 and mods[0]["scale"] == pytest.approx(100 * landed, abs=0.01)
    assert "the one rule" in notes[0]["basis"] and "standing still 2" in notes[0]["basis"]
    # no radius read: the old reading
    assert models.warcry_echo_model([cry], {2: ["Echoing Cry"]}, {"Seismic Cry"}, None, BOSS, {})[0][0]["scale"] == 200


def test_tawhoas_blast_finds_the_boss_only_if_it_stayed_within_3_m():
    k3 = models.totem_leave_rate(3.0, BOSS)[0]
    k6 = models.totem_leave_rate(6.0, BOSS)[0]
    kept = models.tawhoa_blast_share(k3, k6, 8.0)
    assert kept == pytest.approx(math.exp(-(k3 - k6) * 8.0)) and 0 < kept < 1
    assert models.tawhoa_blast_share(k3, k6, 0.0) == 1.0 and models.tawhoa_blast_share(k6, k3, 8.0) == 1.0
    vengeance = Skill.of({"name": models.TAWHOA, "group": 3, "levelStats": {}})
    totem = Skill.of({"name": "Shockwave Totem", "group": 3, "levelStats": {}, "totemLimit": 1})
    rows = {"Shockwave Totem": {"totemLife": 3113.0}}
    if totem.totem_limit <= 0:  # (the bridge's field name differs: build it as test_models does)
        totem = Skill("Shockwave Totem", 3, totem_limit=1)
    full = models.tawhoa_model([totem, vengeance], rows, {"Shockwave Totem": 0.0625})
    cut = models.tawhoa_model([totem, vengeance], rows, {"Shockwave Totem": 0.0625}, "",
                              {"Shockwave Totem": (0.5, "half")})
    rate = lambda got: next(m for m in got[0] if m.get("key") == "triggerRate")["value"]  # noqa: E731
    assert rate(cut) == pytest.approx(rate(full) * 0.5, abs=1e-4) and "half" in cut[1][0]["basis"]


def test_doedres_toads_come_only_while_the_boss_stands_in_the_cursed_area():
    from dataclasses import replace
    despair = Skill("Despair", group=4, spell=True)
    toad = Skill(models.DARK_CONSEQUENCES, group=4, triggered=True)
    by_hand = models.CurseUse("Despair", 0.9, "cast by hand", True, 8.0)
    still = models.toad_model([despair, toad], [by_hand])
    walked = models.toad_model([despair, toad], [replace(by_hand, stay=0.6)])
    assert walked[3] == pytest.approx(still[3] * 0.6) and "the one rule" in walked[1][0]["basis"]


def test_apocalypses_crash_lightning_loses_what_the_boss_walks_out_of():
    p = bosses.stay_share(BOSS, 1.6, 3.0)[0]
    f = bosses.still_there(BOSS, 1.6, 3.0)[0]
    hits, row, words = models.crash_lightning_hits(100.0, 300.0, "Crash Lightning", BOSS)
    assert hits == pytest.approx(3 * p + 3 * f) and row == pytest.approx(3 * p) and "the one rule" in words
    hits, _, _ = models.crash_lightning_hits(100.0, 300.0, "Final Strike", BOSS)
    assert hits == pytest.approx(f + p)
    assert models.crash_lightning_hits(100.0, 300.0, "Crash Lightning")[0] == pytest.approx(6.0)
