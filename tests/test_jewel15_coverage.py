"""(JEWEL15) Coverage entries from the gem-stat 'behaviour' slice: each stat reads as covered by its JEWEL15 ledger entry. Pure
(no PoB engine)."""
import pytest

from builder.ledger import coverage


@pytest.mark.parametrize("stat, skill", [("skill_leylines_reveal_radius", "Leylines"),
                                         ("bone_spear_target_rectangle_length", "Bonestorm"),
                                         ("minimum_projectile_target_distance_+", "Oil Barrage"),
                                         # (JEWEL19: Toxic Growth's close replaced by gems-jewel19's model, A62-30)
                                         ("fixed_projectile_spread", "Toxic Growth")])
def test_jewel15_marked(stat, skill):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    if skill == "Toxic Growth":  # (a model now: model-jewel19-toxic-growth-impacts)
        assert got == ("model", "model-jewel19-toxic-growth-impacts"), got
        return
    assert got is not None and got[0] == "ledger" and "jewel15" in got[1], got


def test_jewel15_toxic_growth_entry_leaves_the_grenades_to_their_model():
    """The Toxic Growth entry is scoped to Toxic Growth: the grenades' fixed_projectile_spread stays gems-gem35's model."""
    got = coverage.stat_covered(coverage.stat_entries(), "fixed_projectile_spread", "Explosive Grenade")
    assert got is None or ("jewel15" not in got[1] and "jewel19" not in got[1]), got


def test_cross_slash_both_gouges_hit_a_boss_at_the_centre():
    from builder.search import models
    main = models.Skill("Cross Slash", 1, attack=True, melee=True, cooldown=2, stat_set="Cross Slash")
    mods, notes = models.cross_slash_gouges_model(main, main.stat_set)
    assert len(mods) == 1 and mods[0]["name"] == "DPS" and mods[0]["type"] == "MORE" and mods[0]["value"] == 100
    assert mods[0][models.HIT_CUT_PER_USE] == 2.0  # two hits a use for the hit readers
    assert notes[0]["entry"] == models.CROSS_SLASH_ENTRY and notes[0]["value"] == "x2"


@pytest.mark.parametrize("name, scored, forbid", [("Cross Slash", "Shockwave", False), ("Pounce", "Cross Slash", False),
                                                  ("Cross Slash", "Cross Slash", True)])
def test_cross_slash_gouges_only_on_its_gouge_set(name, scored, forbid):
    from builder.search import models
    main = models.Skill(name, 1, attack=True, stat_set=scored)
    forbidden = {models.CROSS_SLASH_ENTRY} if forbid else set()
    assert models.cross_slash_gouges_model(main, scored, forbidden) == ([], [])
    assert models.cross_slash_gouges_model(None, scored) == ([], [])


@pytest.mark.parametrize("stat", ["wolf_cross_slash_offset", "wolf_cross_slash_angle"])
def test_cross_slash_geometry_stats_fed_to_the_model(stat):
    got = coverage.stat_covered(coverage.stat_entries(), stat, "Cross Slash")
    assert got is not None and got[0] == "model" and got[1] == "model-jewel15-cross-slash-gouges", got
