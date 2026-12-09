"""(MECHC101) The one-rule sweep on MECH-C's placed / ground effects: a stationary thing reaches its target only while
the target stays in reach."""
import pytest

from builder.search import bosses, conditions


def test_a_melee_main_leaves_its_placed_banner_when_the_boss_walks_out(monkeypatch):
    """(MECHC101, an OVERCOUNT before) A melee main follows the boss: the banner's time counts only while the boss stays
    within its 6 m (bosses.stay_share over the banner's duration); a ranged main stays on it."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHCB1: 0.5's banners; 1.0's in test_r10_mechc2)
    stay, how = conditions.banner_stay({"Attack", "Melee", "Strike"}, {"_boss": None}, 9.8)
    want = bosses.stay_share({"_boss": None}, conditions.BANNER_METRES, 9.8)[0]
    assert 0 < want < 1 and stay == pytest.approx(want)
    assert "follows the boss" in how and "row, never leaving it" in how
    assert conditions.banner_stay({"Attack", "Projectile"}, {"_boss": None}, 9.8) == (
        1.0, "; you stay in its area (a ranged main needn't follow the boss out of it)")
    longer = conditions.banner_stay({"Melee"}, {"_boss": None}, 20.0)[0]
    assert longer < stay  # (a longer banner: more of the boss's moves inside its time)


def test_the_beasts_corpse_blast_reaches_the_boss_only_from_corpses_beside_it():
    """(MECHC101, an OVERCOUNT lead before BEAST's hook) A corpse lies where you fight its add: within the blast's
    ~2.1 m of the boss's edge it hits, a ranged build's corpses (5 m) don't; unread distance: the old reading."""
    from builder.search import models
    args = ([models.BEAST_CORPSE_MOD], 1.0, 1000.0, 0.0)
    beside, how = models.beast_corpse_dps(*args)
    assert beside > 0 and "fight distance not read" in how
    near, near_how = models.beast_corpse_dps(*args, metres=2.0)
    assert near == pytest.approx(beside) and "within" in near_how
    far, far_how = models.beast_corpse_dps(*args, metres=5.0)
    assert far == 0.0 and "outside" in far_how and f"{beside:,.1f}" in far_how
    assert models.BEAST_CORPSE_METRES == pytest.approx(2.08)
