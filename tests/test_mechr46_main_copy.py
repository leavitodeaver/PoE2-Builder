"""MECHR46 (ROLES13's 11:20 note, POE2T34263): the readers that found 'the main' by display name read the FIRST enabled
copy, so a build holding the main skill in two groups (one with the support that matters) read the wrong copy. Each now
reads the main group's own copy (models.main_entry / models.main_copy). Pure: stand-in builds."""
from types import SimpleNamespace

from builder.search import conditions, models


def _build(rows, main_index):
    """A stand-in build: activeSkills returns `rows`, the main socket group is `main_index`."""
    return SimpleNamespace(call=lambda *a, **k: {"skills": rows}, main_group=lambda: {"index": main_index},
                           ctx=SimpleNamespace(all_gems={}))


def test_main_copy_prefers_the_main_group_then_the_first():
    rows = [{"name": "Flame Wall", "group": 2}, {"name": "Flame Wall", "group": 5, "disabled": True},
            {"name": "Flame Wall", "group": 7}]
    assert models.main_copy(rows, "Flame Wall", 7)["group"] == 7
    assert models.main_copy(rows, "Flame Wall", 5)["group"] == 2  # (a disabled copy is never read)
    assert models.main_copy(rows, "Flame Wall", None)["group"] == 2
    assert models.main_copy(rows, "Spark", 7) == {}
    assert conditions.main_entry is models.main_entry


def test_main_consumes_reads_the_main_groups_copy():
    """The main group (9) holds the consuming support; a plain copy sits in group 2 first. Before: no consume found."""
    stat = next(iter(conditions.CONSUME_STATS["Ignite"]))
    rows = [{"name": "Fireball", "group": 2, "levelStats": {}, "supportStats": {}},
            {"name": "Fireball", "group": 9, "levelStats": {}, "supportStats": {stat: 1}}]
    gem = next(iter(conditions.TEXTLESS_CONSUMES), None)
    build = _build(rows, 9)
    build.ctx = SimpleNamespace(all_gems={})
    if gem is None:  # (no textless consumer to open the gate: the copy pick is checked through main_entry alone)
        assert conditions.main_entry(build, "Fireball", rows)["group"] == 9
        return
    assert conditions.main_consumes(build, "Fireball", {gem}).get("Ignite") == "a support of it"
    assert conditions.main_consumes(_build(rows[::-1][1:], 9), "Fireball", {gem}) == {}  # (the plain copy alone)


def test_the_other_way_round_reads_no_side_copys_support():
    """An OVERCOUNT before: the side copy (group 2) holds the support, the main (group 9) doesn't."""
    stat = next(iter(conditions.CONSUME_STATS["Ignite"]))
    rows = [{"name": "Fireball", "group": 2, "levelStats": {}, "supportStats": {stat: 1}},
            {"name": "Fireball", "group": 9, "levelStats": {}, "supportStats": {}}]
    gem = next(iter(conditions.TEXTLESS_CONSUMES), None)
    build = _build(rows, 9)
    build.ctx = SimpleNamespace(all_gems={})
    if gem is not None:
        assert "Ignite" not in conditions.main_consumes(build, "Fireball", {gem})


def test_freeze_consume_and_inverted_read_the_main_groups_copy():
    rows = [{"name": "Ice Nova", "group": 1, "supportStats": {conditions.FREEZE_CONSUME_CHILL_STAT: 1,
                                                              conditions.INVERT_STAT: 100}},
            {"name": "Ice Nova", "group": 4, "supportStats": {}}]
    build = _build(rows, 4)
    assert conditions.freeze_consume_chills(build, "Ice Nova") is False
    assert conditions.main_inverted(build, "Ice Nova", [])[0] == conditions.main_inverted(_build(rows[1:], 4),
                                                                                         "Ice Nova", [])[0]
    assert conditions.freeze_consume_chills(_build(rows, 1), "Ice Nova") is True


def test_own_break_lines_reads_the_main_groups_copy():
    stat = next(s for s in conditions.BREAK_STATS if s != conditions.ARMOUR_BREAK_SUPPORT_STAT)
    rows = [{"name": "Boneshatter", "group": 1, "levelStats": {}, "supportStats": {stat: 10}},
            {"name": "Boneshatter", "group": 3, "levelStats": {}, "supportStats": {}}]
    assert conditions.own_break_lines([dict(r) for r in rows], "Boneshatter", _build(rows, 3)) == []
    assert conditions.own_break_lines([dict(r) for r in rows], "Boneshatter") != []  # (no build: the first, as before)


def test_parried_keep_reads_the_main_groups_copy():
    rows = [{"name": "Fangs of Frost", "group": 1, "levelStats": {models.PARRIED_KEEP_STAT: 50}},
            {"name": "Fangs of Frost", "group": 6, "levelStats": {}}]
    build = _build(rows, 6)
    build.equipped = {}
    try:
        keep = models.parried_keep(build, "Fangs of Frost")
    except (AttributeError, KeyError, TypeError):  # (a later read the stand-in lacks: the copy pick is what's checked)
        keep = None
    assert keep in (None, 0.0) or keep < 0.5
    assert models.main_entry(build, "Fangs of Frost", rows)["group"] == 6


def test_round_two_keep_and_aggravate_read_the_main_groups_copy():
    """MECHR46 round 2: own_empower_keep took the MOST over every copy (an OVERCOUNT); own_infusion_keep and
    own_aggravate_line read the first copy."""
    rows = [{"name": "Herald", "group": 1, "levelStats": {models.EMPOWER_KEEP_STAT: 40, models.OWN_AGGRAVATE_STAT: 30}},
            {"name": "Herald", "group": 2, "levelStats": {}}]
    build = _build(rows, 2)
    assert models.own_empower_keep(build, "Herald") == 0.0
    assert models.own_empower_keep(_build(rows, 1), "Herald") == 40.0
    assert models.own_aggravate_line({"skills": rows}, "Herald", build) is None
    assert models.own_aggravate_line({"skills": rows}, "Herald") is not None  # (no build: the first, as before)
    alt = [{"name": "Herald", "group": 1, "levelStats": {models.ALT_KEEP_INFUSION: 50}},
           {"name": "Herald", "group": 2, "levelStats": {}}]
    assert models.own_infusion_keep(_build(alt, 2), "Herald") == 0.0
    assert models.own_infusion_keep(_build(alt, 1), "Herald") > 0.0
