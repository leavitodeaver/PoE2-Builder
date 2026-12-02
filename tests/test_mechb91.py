"""MECHB91: boss areas placed by their origin (RESEARCH82 R82-2, MECHD12's bosses.area_centre; models.MINION_AREA_ROWS'
note). Pure tests."""
import pytest

from builder.search import boss_hits, bosses, models

CIRCLE = {"kind": "area", "shape": "circle", "size_m": 2.0}
ASH = "Arbiter of Ash"


def test_a_circle_centred_on_the_boss_catches_melee_minions_round_it_and_not_the_pack_with_you():
    # you 6 m from the boss: a 2 m circle at you misses melee minions 1 m round the boss; centred on the boss it has them
    assert models.area_catch(CIRCLE, False, 6.0, 1.0) == 0.0
    assert models.area_catch(CIRCLE, False, 6.0, 1.0, centre=0.0) == 1.0
    # the ranged pack (3 m disc, 2 m toward the boss): the circle at you catches part, on the boss far less (the disc
    # reaches 1 m from the boss), a 0.75 m one on the boss none
    at_you = models.area_catch(CIRCLE, True, 6.0, 8.0, 3.0, 2.0)
    assert at_you > 0 and models.area_catch(CIRCLE, True, 6.0, 8.0, 3.0, 2.0, centre=0.0) < at_you / 4
    assert models.area_catch({**CIRCLE, "size_m": 0.75}, True, 6.0, 8.0, 3.0, 2.0, centre=0.0) == 0.0
    # centred at you (centre = your distance) is MECHB89's reading exactly
    assert models.area_catch(CIRCLE, True, 6.0, 8.0, 3.0, 2.0, centre=6.0) == pytest.approx(at_you)
    assert models.area_catch(CIRCLE, False, 6.0, 1.0, centre=6.0) == 0.0
    # a ring centred on the boss: melee minions at 1 m sit inside its hole (0.5-2 m: caught; 1.5-2 m: not)
    ring = {"kind": "area", "shape": "ring", "size_m": 2.0, "width_m": 1.5}
    assert models.area_catch(ring, False, 6.0, 1.0, centre=0.0) == 0.0
    assert models.area_catch({**ring, "width_m": 0.5}, False, 6.0, 1.0, centre=0.0) == 1.0


def test_cones_and_rectangles_keep_their_start_at_the_boss():
    cone = {"kind": "area", "shape": "cone", "size_m": 3.0, "arc_deg": 180}
    assert models.area_catch(cone, False, 6.0, 1.0, centre=4.0) == models.area_catch(cone, False, 6.0, 1.0)
    rows = boss_hits.skill_hits(ASH)
    areas = models.boss_skill_areas(ASH)
    got = models.boss_area_centres(ASH, [r["id"] for r in rows], areas, 6.0)
    assert got and all(areas[s]["shape"] in ("circle", "ring") for s in got)


def test_each_circle_reads_its_origin_and_the_rows_move_it():
    rows = boss_hits.skill_hits(ASH)
    areas = models.boss_skill_areas(ASH)
    ids = [r["id"] for r in rows]
    head = models.boss_area_centres(ASH, ids, areas, 6.0)
    for sid, c in head.items():
        origin = bosses.area_centre_rows(ASH)[sid]["origin"]
        assert c == (0.0 if origin == "caster" else 6.0 if origin not in ("caster", "caster_bone") else c)
        assert 0.0 <= c <= 6.0
    bone = models.boss_area_centres(ASH, ids, areas, 6.0, models.MINION_AREA_BONE_AT_BOSS)
    assert all(bone[s] == 0.0 for s in bone if bosses.area_centre_rows(ASH)[s]["origin"] == "caster_bone")
    assert any(head[s] > 0 for s in head if bosses.area_centre_rows(ASH)[s]["origin"] == "caster_bone")
    assert models.boss_area_centres(ASH, ids, areas, 6.0, models.MINION_AREA_AT_YOU) == {}


def test_melee_minions_round_the_boss_die_more_and_the_rows_show():
    soft = {"FireResist": 0, "ColdResist": 0, "LightningResist": 0, "ChaosResist": 0}
    melee = {"melee": True, "range": 10}
    head = models.minion_boss_kills(soft, 3000, 0.0, melee, "x", ASH, player=6.0, split=0.25)
    old = models.minion_boss_kills(soft, 3000, 0.0, melee, "x", ASH, catch=models.MINION_AREA_AT_YOU, player=6.0,
                                   split=0.25)
    assert head[0] > old[0] and "placed by their origin" in head[1] and "every area at you" in old[1]
    for key in models.MINION_AREA_ROWS:
        assert key in models.MINION_CATCH_WORDS


# Grim Pillars (MECHB91: AUDIT52 A52-4 / A52-5, RESEARCH82 R82-3 / R82-4)
GP = models.Skill("Grim Pillars", 1, spell=True)
SETS = [{"label": "Pillars", "AverageDamage": 100.0, "Speed": 1.0}, {"label": "Explosion", "AverageDamage": 200.0,
                                                                      "Speed": 1.0}]


def _value(notes):
    return float(notes[0]["value"][1:])


def test_every_eruption_that_reaches_is_the_headline_and_one_a_cast_a_row():
    # (MECHB95, R84-4: several eruptions of one cast hit the boss; MECHB91's one-a-cast reading is now a row)
    _, notes = models.grim_pillars_model(GP, "Pillars", SETS, 1.0, ASH, 1.0, 1.0, 0.5, 1.0, 0.0, "none", 20.0, 10.0)
    assert 0 < _value(notes) <= 8.0 and "one hit a cast when any reaches it" in notes[0]["basis"]


def test_the_boss_walking_breaks_spears_and_explodes_them_on_it():
    walk, how = models.pillar_walk_breaks(ASH, 3.0, 4.0, 0.5)
    moves = bosses.relocations({"_boss": ASH}, "headline", gain=True)[0]
    assert 0 < walk <= moves and "moves a minute" in how
    base = models.pillar_explosions(8.0, 10.0, 20.0, 0.1, 0.4, 0.0, 0.5)[0]
    assert models.pillar_explosions(8.0, 10.0, 20.0, 0.1, 0.4, 0.0, 0.5, walk=0.1)[0] > base
    _, notes = models.grim_pillars_model(GP, "Explosion", SETS, 1.0, ASH, 1.0, 3.0, 0.5, 1.0, 0.0, "none", 20.0, 10.0)
    assert "the boss walking through the field" in notes[0]["basis"] and "without the boss's walking" in notes[0]["basis"]


def test_a_freeze_consumer_shatters_every_spear_its_area_reaches_with_the_one_a_use_row():
    one = models.grim_pillars_model(GP, "Explosion", SETS, 1.0, ASH, 1.0, 3.0, 0.5, 1.0, 0.0, "none", 20.0, 10.0,
                                    shatter=0.5)[1]
    area = models.grim_pillars_model(GP, "Explosion", SETS, 1.0, ASH, 1.0, 3.0, 0.5, 1.0, 0.0, "none", 20.0, 10.0,
                                     shatter=0.5, shatter_radius=3.0)[1]
    assert _value(area) > _value(one) and "shatter every spear within" in area[0]["basis"]
    assert "break one spear a use x" in area[0]["basis"] and "no area read" in one[0]["basis"]


def test_a_totems_spears_show_the_not_self_row():
    _, notes = models.grim_pillars_model(GP, "Explosion", SETS, 1.0, ASH, 1.0, 3.0, 0.5, 1.0, 2.0, "x", 20.0, 10.0,
                                         at_boss=True, totem=True)
    assert "not 'self', R82-3" in notes[0]["basis"]
    _, mine = models.grim_pillars_model(GP, "Explosion", SETS, 1.0, ASH, 1.0, 3.0, 0.5, 1.0, 2.0, "x", 20.0, 10.0)
    assert "R82-3" not in mine[0]["basis"]
