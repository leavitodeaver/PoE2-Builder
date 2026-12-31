"""MECH143: the one-rule sweep (a delayed hit finds the boss only if it is still there)."""
import pytest

from builder.search import models

BOSS = {"_boss": models.bosses.DEFAULT}


def _sets(label, radius=20.0):
    return [{"label": label, "AreaOfEffectRadius": radius, "TotalDPS": 100.0}]


def test_explosive_grenade_burst_cut_by_the_boss_still_there():
    main = models.Skill(name="Explosive Grenade")
    mods, notes = models.grenade_fuse_model(main, "Explosive Grenade", _sets("Explosive Grenade"), BOSS, 3.0)
    still = models.bosses.still_there(BOSS, 2.0, 3.0)[0]
    assert still < 1
    assert mods and mods[0]["value"] == pytest.approx(100 * (still - 1), abs=0.01)
    assert mods[0][models.HIT_CUT_PER_USE] == pytest.approx(still)
    assert "standing still" in notes[0]["basis"]


def test_grenade_fuse_falls_back_to_the_base_fuse():
    main = models.Skill(name="Flash Grenade")
    mods, _ = models.grenade_fuse_model(main, "Flash Grenade", _sets("Flash Grenade"), BOSS, 0.0)
    still = models.bosses.still_there(BOSS, 2.0, 0.85)[0]
    assert mods[0]["value"] == pytest.approx(100 * (still - 1), abs=0.01)


def test_sulphite_grenade_waits_for_its_fuse_and_counts_every_grenade_of_a_throw():
    """U403: it stood in neither grenade table: every burst counted as on the boss, and one a throw however many Projectiles."""
    main, name = models.Skill(name="Sulphite Grenade"), "Sulphite Grenade"
    mods, _ = models.grenade_fuse_model(main, name, _sets(name, 22.0), BOSS, 0.0)
    still = models.bosses.still_there(BOSS, 2.2, 2.5)[0]
    assert still < 1 and mods[0]["value"] == pytest.approx(100 * (still - 1), abs=0.01)
    sets = [{**_sets(name, 22.0)[0], "ProjectileCount": 3}]
    voltaic = [{**sets[0], "label": "Voltaic Grenade"}]
    ours, _ = models.grenade_count_model(main, name, sets, BOSS)
    theirs, _ = models.grenade_count_model(models.Skill(name="Voltaic Grenade"), "Voltaic Grenade", voltaic, BOSS)
    assert ours[0]["value"] == theirs[0]["value"] > 0  # (its sibling: the same spread, the same blast)


def test_detonators_set_grenades_off_sooner_and_long_fuse_stops_them():
    late = models.grenade_fuse_share(BOSS, 2.0, 3.0)[0]
    some = models.grenade_fuse_share(BOSS, 2.0, 3.0, 0.2)[0]
    fast = models.grenade_fuse_share(BOSS, 2.0, 3.0, 2.0)[0]
    assert late <= some <= fast <= 1
    assert fast == pytest.approx(models.bosses.stay_share(BOSS, 2.0, 0.5)[0])
    main = models.Skill(name="Explosive Grenade")
    waited, _ = models.grenade_fuse_model(main, "Explosive Grenade", _sets("Explosive Grenade"), BOSS, 3.0, 2.0, "x",
                                          wait_only=True)
    assert waited[0]["value"] == pytest.approx(100 * (late - 1), abs=0.01)


def test_oil_grenade_bursts_on_impact_and_other_sets_untouched():
    oil, notes = models.grenade_fuse_model(models.Skill(name="Oil Grenade"), "Primary Grenade", [], BOSS, 1.6)
    assert oil == [] and "impacts an enemy" in notes[0]["basis"]
    gas, _ = models.grenade_fuse_model(models.Skill(name="Gas Grenade"), "Explosion", _sets("Explosion"), BOSS, 2.0)
    assert gas == []
    assert models.grenade_fuse_model(models.Skill(name="Explosive Grenade"), "Explosive Grenade", [], BOSS, 3.0) == ([], [])
    assert models.grenade_fuse_model(models.Skill(name="Explosive Grenade"), "Explosive Grenade",
                                     _sets("Explosive Grenade"), BOSS, 3.0,
                                     forbidden={models.GRENADE_FUSE_ENTRY}) == ([], [])


def test_grenade_fuse_detonator_names():
    assert set(models.GRENADE_DETONATORS) == {"Explosive Shot", "Incendiary Shot", "Black Powder Blitz"}
    assert models.GRENADE_FUSE_BASE["Explosive Grenade"] == 3.0


def test_siege_ballista_bolts_land_after_their_fall():
    assert models.DELAYED_LANDING["Artillery"] == 0.8
    mods, notes = models.delayed_landing_model(models.Skill(name="Artillery"), BOSS, 1.8)
    still = models.bosses.still_there(BOSS, 1.8, 0.8)[0]
    assert still < 1 and mods[0]["value"] == pytest.approx(100 * (still - 1), abs=0.01)


def _icestorm(**more):
    # (as test_mechb94's: Hourglass' 10.032 s cooldown, Duration 6.006 s, HitTime 0.15 s)
    return {"index": 6, "name": "Icestorm", "speed": 1 / 10.032, "cooldown": 10.032, "castTime": 0.8, "time": 0.15,
            "duration": 6.006, "repeats": 1, **more}


def test_a_pressed_side_storm_keeps_its_press_scale_and_reports_its_presses():
    # (MECH143: the boss walking out cuts its Full DPS ENTRY (Assumptions.side_linger_stay), not press_scales, which
    # readers take as its uses)
    main = {"index": 1, "name": "Ice Nova", "speed": 1.2}
    plain, _ = models.press_model([dict(main), _icestorm()], 1, {6})
    scales, notes = models.press_model([dict(main), _icestorm()], 1, {6}, boss=BOSS)
    assert scales["Icestorm"] == pytest.approx(plain["Icestorm"])
    note = next(n for n in notes if n["label"].startswith("Icestorm"))
    assert note["presses"] == pytest.approx(1 / 10.032, rel=1e-3)
    assert note["label"].split(": pressed")[0] == "Icestorm"
    ice = next(n for n in models.press_model([dict(main), {"index": 7, "name": "Ice Nova Two", "speed": 0.2}], 1,
                                             {7})[1] if n["label"].startswith("Ice Nova Two"))
    assert "presses" not in ice


def test_linger_stay_window_and_untouched_rows():
    stay, fixed, how = models.linger_stay(BOSS, 2.3, 12.0, 0.5, 1)  # (Limit 1 at 0.5 a second: 2 s a storm)
    assert stay == pytest.approx(models.bosses.stay_share(BOSS, 2.3, 2.0)[0]) and fixed <= 1 and "2.00 s" in how
    assert models.linger_stay(BOSS, 0.0, 12.0, 0.5, 1)[0] == 1.0
    assert set(models.LINGER_STAY) == {"Thunderstorm", "Firestorm", "Icestorm", "Solar Orb", "Rain of Arrows",
                                       "Storm Lance", "Spear of Solaris"}  # (MECH149: R99-4's two parts readers)
    assert "Galvanic Field" not in models.LINGER_STAY


def test_hayoxis_annihilation_hits_find_the_boss_still_in_its_column():
    Skill = models.Skill
    despair = Skill("Despair", group=4, spell=True, cast_time=0.5, cooldown=2.0)
    blast = Skill(models.ANNIHILATION, group=4, spell=True, triggered=True)
    main = Skill("Spark", group=1, spell=True)
    by_hand = models.CurseUse("Despair", 1.0, "cast by hand every 8 s", True, 8.0)
    mods, notes, groups = models.annihilation_model([despair, blast, main], [by_hand], main, None, BOSS)
    land = models.bosses.still_there(BOSS, 1.7, 7.0)[0] * models.bosses.stay_share(BOSS, 1.7, 2.0)[0]
    assert land < 1 and models.annihilation_landing(BOSS)[0] == pytest.approx(land)
    rate = next(m for m in mods if m.get("key") == "triggerRate")
    assert rate["value"] == pytest.approx(2 / 7 * 6 * land, abs=1e-3)
    assert notes[0]["value"] == pytest.approx(2 / 7, abs=1e-3)  # (the eruptions a second unchanged)
    assert "standing still" in notes[0]["basis"]
    assert models.annihilation_landing(None) == (1.0, "")


def test_detonate_dead_explosion_waits_its_delay():
    from builder.ledger import coverage
    assert models.DELAYED_LANDING["Detonate Dead"] == 0.4
    mods, _ = models.delayed_landing_model(models.Skill(name="Detonate Dead"), BOSS, 2.4)
    still = models.bosses.still_there(BOSS, 2.4, 0.4)[0]
    assert mods[0]["value"] == pytest.approx(100 * (still - 1), abs=0.01)
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "explosion_delay_ms", "Detonate Dead") == (
        "model", "model-mech143-detonate-dead-delay")


def test_solar_orb_limit_is_one():
    assert models.LINGER_STAY["Solar Orb"] == ("AreaOfEffectRadius", 1)


def test_solar_orb_ailment_window_has_its_limit_too():
    from builder.search import conditions
    assert conditions.LINGERING_HITS["Solar Orb"][5] == 1
