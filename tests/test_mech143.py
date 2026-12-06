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
