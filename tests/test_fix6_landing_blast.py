"""(U515) A bolt that falls for half a second hits the boss only if he is still within its blast, not within the circle it looks for targets in."""
import pytest

from builder.search import bosses, models

BOSS = {"_boss": bosses.WORST}
CASCADE = {"AreaOfEffectRadius": 40, "AreaOfEffectRadiusSecondary": 4}  # (27643583: 4 m to look for targets, 0.4 m the bolt)


def cut(name, row):
    mods, _ = models.delayed_landing_model(models.Skill(name=name), BOSS, models.landing_radius(name, row))
    return 1 + mods[0]["value"] / 100 if mods else 1.0


def test_siege_cascade_asks_the_bolts_own_blast():
    assert models.landing_radius("Siege Cascade", CASCADE) == pytest.approx(0.4)
    assert cut("Siege Cascade", CASCADE) == pytest.approx(bosses.still_there(BOSS, 0.4, 0.5)[0], abs=1e-4)
    assert cut("Siege Cascade", CASCADE) < bosses.still_there(BOSS, 4.0, 0.5)[0] - 0.02


def test_siege_ballistas_bolt_is_cut_though_it_has_no_first_radius():
    row = {"AreaOfEffectRadiusSecondary": 5}
    assert cut("Artillery", row) == pytest.approx(bosses.still_there(BOSS, 0.5, 0.8)[0], abs=1e-4) and cut("Artillery", row) < 0.95


def test_more_area_holds_him_longer():
    assert cut("Siege Cascade", {**CASCADE, "AreaOfEffectRadiusSecondary": 8}) > cut("Siege Cascade", CASCADE)


def test_the_others_keep_their_first_radius():
    """Hailstorm Rounds' second radius is its rain, Skyfall's its minion's: the first one is the blast."""
    for name in set(models.DELAYED_LANDING) - set(models.LANDING_BLAST):
        assert models.landing_radius(name, {"AreaOfEffectRadius": 28, "AreaOfEffectRadiusSecondary": 40}) == pytest.approx(2.8)


def test_an_unread_blast_is_the_files_base():
    assert models.landing_radius("Siege Cascade", {}) == 0.4


def test_switched_off_the_first_radius_again(monkeypatch):
    monkeypatch.setattr(models, "LANDING_BLAST_ON", False)
    assert models.landing_radius("Siege Cascade", CASCADE) == pytest.approx(4.0)
    assert models.landing_radius("Artillery", {"AreaOfEffectRadiusSecondary": 5}) == 0
