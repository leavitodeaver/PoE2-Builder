"""(JEWEL18) Engine-free tests: Sacrifice of Loyalty's undead Power on RESEARCH94's R93-26 reading, His Grave Command's Bound
Undead counted as an Undead Minion (Normal in the headline, a Rare x5 row)."""
from builder.search import models

LINE = "You deal 1% more Damage per 2 total Power of your Undead Minions"


def _undead(limit, group=1):
    return models.Skill("Skeletal Warrior", group, summon={"persistent": True, "undead": True, "limit": limit,
                                                           "duration": 0})


def _bound(group=9):
    # (PoB's Tamed Companion frame: no CreatesUndeadMinion type, so no "undead" flag)
    return models.Skill(models.SOUL_CRYSTAL_GEM, group, summon={"persistent": True, "limit": 1, "duration": 0})


def test_bound_undead_counts_as_an_undead_minion_at_normal_power():
    skills = [_undead(3), _bound(9)]
    # without the Soul Crystal group named: 3 undead x Power 1 = 3: one whole step of 2 = +1%
    mods0, _ = models.sacrifice_of_loyalty_model([LINE], skills, None, {})
    assert mods0[0]["value"] == 1
    # with it: 4 x 1 = 4: +2%
    mods, notes = models.sacrifice_of_loyalty_model([LINE], skills, None, {}, {9})
    assert mods[0]["value"] == 2 and notes[0]["confidence"] == "LOW"
    basis = notes[0]["basis"]
    # the Rare row: 3 x 1 + 1 x 5 = 8: +4%
    assert "counted Rare (x5: Power 5) +4%" in basis and "R93-26" in basis
    assert "Power 0.5 each +1%" in basis and "Power 3 each +6%" in basis


def test_no_rare_row_without_a_bound_undead():
    mods, notes = models.sacrifice_of_loyalty_model([LINE], [_undead(7)], None, {}, set())
    assert mods[0]["value"] == 3 and "counted Rare" not in notes[0]["basis"]


def test_a_bound_undead_alone_is_counted():
    mods, notes = models.sacrifice_of_loyalty_model([LINE], [_bound(4)], None, {}, [4])
    # 1 x Power 1: no whole step of 2 (+0%); the Rare row 5: two steps (+2%)
    assert mods == [] and "+2%" in notes[0]["basis"]


def test_the_hook_passes_the_soul_crystal_groups():
    import inspect
    import builder.search.assumptions as assumptions
    src = inspect.getsource(assumptions.Assumptions.models)
    assert "sacrifice_of_loyalty_model(texts, found, main, stats, loyal_bound)" in src
    assert "models.soul_crystal_groups(build.groups())" in src
