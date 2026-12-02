"""MECHC85 (MECHB89's main_row): the main skill's activeSkills row by its own group first. Pure."""
from types import SimpleNamespace

from builder.search import conditions


def test_the_main_groups_copy_is_read_first():
    me = SimpleNamespace(main_skill="Lightning Bolt", build=SimpleNamespace(main_group=lambda: {"index": 9}))
    rows = [{"name": "Lightning Bolt", "group": 2}, {"name": "Lightning Bolt", "group": 9}, {"name": "Spark", "group": 9}]
    assert conditions.main_entry(me.build, me.main_skill, rows)["group"] == 9
    assert conditions.main_entry(me.build, me.main_skill, rows[:1])["group"] == 2
    assert conditions.main_entry(me.build, me.main_skill, rows[2:]) == {}


def test_the_survive_check_has_a_critting_row():
    from builder.search import boss_hits

    name = boss_hits.boss_name({})
    head = boss_hits.hit_sizes(name)
    t = next(k for k, v in head.items() if v > 0)
    just = {f"{k}MaximumHitTaken": v * 1.1 + 1 for k, v in head.items()}  # (survives each plain hit, not a crit's x1.3)
    s = boss_hits.survival(just)
    assert not s["fails"]["headline"] and t in s["crit"] and s["crit_more"] == 1.3
    assert "also kills" in boss_hits.survival_text(just)[1]
    safe = {**just, "CritExtraDamageReduction": 100}
    assert boss_hits.survival(safe)["crit"] == [] and "survived" in boss_hits.survival_text(safe)[1]
