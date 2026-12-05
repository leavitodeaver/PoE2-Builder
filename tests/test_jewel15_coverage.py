"""(JEWEL15) Coverage entries from the gem-stat 'behaviour' slice: each stat reads as covered by its JEWEL15 ledger entry. Pure
(no PoB engine)."""
import pytest

from builder.ledger import coverage


@pytest.mark.parametrize("stat, skill", [("skill_leylines_reveal_radius", "Leylines"),
                                         ("bone_spear_target_rectangle_length", "Bonestorm"),
                                         ("minimum_projectile_target_distance_+", "Oil Barrage"),
                                         ("fixed_projectile_spread", "Toxic Growth")])
def test_jewel15_marked(stat, skill):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert got is not None and got[0] == "ledger" and "jewel15" in got[1], got


def test_jewel15_toxic_growth_entry_leaves_the_grenades_to_their_model():
    """The Toxic Growth entry is scoped to Toxic Growth: the grenades' fixed_projectile_spread stays gems-gem35's model."""
    got = coverage.stat_covered(coverage.stat_entries(), "fixed_projectile_spread", "Explosive Grenade")
    assert got is None or "jewel15" not in got[1], got
