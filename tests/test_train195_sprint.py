"""(TRAIN195, AUDIT112 25 Dec) A build that sprints through the boss for its damage: it stands in him (A67-663), its dodge-roll copies count only
while it doesn't sprint (A67-664), the time it is off him or Frozen comes off its bouts (A67-665), and his own hits on it are said in a row."""

import math
from types import SimpleNamespace

import pytest

from builder.request.schema import Objective as Goal
from builder.search import assumptions, conditions, inner, missing6, models, packs, play_state
from tests.test_missing6_sprint import QP, ROW, _bar, _me

RATE = 1 / 0.3
SPRINTS = (2.0, True, True, 0.8, 0.7)  # (hits a second, it sprints, it Impales, the share of the fight in bouts, the share at the boss)


@pytest.fixture(autouse=True)
def rules(monkeypatch):
    monkeypatch.setattr(missing6.rules10, "on", lambda value=None: True)
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: build.objective.goal == Goal.MAPPING)


# --- A67-663: where you stand ------------------------------------------------------------------------------------------------

def test_a_build_that_sprints_through_the_boss_stands_at_two_metres():
    stands = conditions.sprint_stance
    assert stands(SimpleNamespace(queens_procession_bout=SPRINTS), "Boneshatter")[0] == conditions.MELEE_DISTANCE
    assert stands(SimpleNamespace(map_sprint_hurt=(100.0, 1.5)), "Spark")[0] == 2.0  # (through map packs)
    assert stands(SimpleNamespace(sprint_alone_dps=900.0), "Spark")[0] == 2.0  # (Gloomform alone)
    assert stands(SimpleNamespace(), QP)[0] == 2.0  # (the main skill itself, before its first pass)
    for still in (SimpleNamespace(), SimpleNamespace(queens_procession_bout=(0.0, False, True, 0.8, 0.7)),
                  SimpleNamespace(queens_procession_bout=None, map_sprint_hurt=None, sprint_alone_dps=0.0)):
        assert stands(still, "Spark") is None
    units, why = conditions._boss_distance([], {"_distance_choice": stands(SimpleNamespace(), QP), "_main_types": {"Attack"}})
    assert units == 20 and "sprint in circles" in why and "non-melee" not in why
    assert conditions._boss_distance([], {"_distance_choice": None, "_main_types": {"Attack"}})[0] == 50  # (what it read before)


def _standing(distance, config, **build):
    made = SimpleNamespace(call=lambda method, **kw: {"input": dict(config)} if method == "getConfig" else pytest.fail(method), **build)
    return SimpleNamespace(build=made, active={}, distance=distance, main_types={"Attack"}, main_skill="Spark", nova_reach=(None, ""))


def test_a_reload_takes_the_sprints_distance_for_no_choice():
    """(the stance goes when the sprint does: kept as a "restored" choice, a later pass without the sprint stood at 2 m too)"""
    c = _standing(None, {"enemyDistance": 20}, queens_procession_bout=SPRINTS)
    conditions.Conditions.sync(c)
    assert c.distance is None
    chosen = _standing((6.5, "beyond its lines"), {"enemyDistance": 20}, queens_procession_bout=SPRINTS)
    conditions.Conditions.sync(chosen)
    assert chosen.distance == (6.5, "beyond its lines")
    plain = _standing(None, {"enemyDistance": 20})
    conditions.Conditions.sync(plain)
    assert plain.distance == (2.0, "restored")


def test_the_search_tries_no_distance_while_it_sprints_and_the_code_says_two_metres():
    c = _standing(None, {}, queens_procession_bout=SPRINTS)
    c.build.objective = SimpleNamespace()
    search = SimpleNamespace(build=c.build, conditions=c)
    assert inner.Search.choose_distance(search) is False  # (no bridge call: _standing fails on any)
    assert play_state.read(search)["distance"] == 2.0
    c.build.queens_procession_bout = None
    assert play_state.read(search)["distance"] is None


# --- A67-665: the time off the boss --------------------------------------------------------------------------------------------

def _priced(stats, **kw):
    return models.queens_procession_model(90, stats, 1000.0, pob_row=ROW, blast=(5000.0, ()), **kw)[0]


def test_a_bout_lasts_as_much_longer_as_you_are_off_the_boss():
    """10 hits of 0.3 s: 3 s at him. With a fifth of the time away or Frozen the bout is 3.75 s, then the same 6 s of the main skill."""
    plain, away = _priced(_bar(10)), _priced(_bar(10), off=(0.2, "15.0% stepping out of his red-flash attacks and 5.9% Frozen"))
    swarm = (100.0 * 1.09 + 5000.0) * RATE
    assert plain["added"] == pytest.approx(3 / 9 * (swarm - 1000.0)) and plain["at_boss"] == plain["sprint"] == pytest.approx(3 / 9)
    assert away["added"] == pytest.approx(3 / 9.75 * swarm - 3.75 / 9.75 * 1000.0) and away["added"] < plain["added"]
    assert away["bout"] == (pytest.approx(3 / 9.75 * RATE), True) and away["sprint"] == pytest.approx(3.75 / 9.75)
    assert away["hurt"][1] == pytest.approx(3 / 9.75 * RATE)  # (his absence spares you the swarm's hits too)
    assert "5.9% Frozen: 20.0% of the fight" in away["basis"] and "31% x" in away["basis"] and "20.0%" not in plain["basis"]


def test_a_sprint_without_an_end_loses_the_whole_time_away():
    """(the pair's build: 15% stepping out of red-flash attacks and 5.4% Frozen come off, about a fifth)"""
    scales = {**_bar(2), "ModSum:BASE:PhysicalDamageTakenWhenHit": -1000.0}
    whole, away = _priced(scales), _priced(scales, off=(1 - 0.85 * 0.946, "away"))
    assert away["added"] + 1000.0 == pytest.approx((whole["added"] + 1000.0) * 0.85 * 0.946)
    assert away["sprint"] == whole["sprint"] == 1.0 and away["at_boss"] == pytest.approx(0.85 * 0.946)


def test_your_steps_out_and_your_freezes_reach_the_swarm():
    near, off = _me(), _me(off_boss=0.2, off_boss_how="20.0% stepping out of his red-flash attacks")
    for me in (near, off):
        assumptions.Assumptions.queens_procession_built(me, [{"group": 4, "name": QP}], [])
    assert near.build.queens_procession_bout[3:] == (pytest.approx(3 / 9), pytest.approx(3 / 9))
    assert off.build.queens_procession_bout[3:] == (pytest.approx(3.75 / 9.75), pytest.approx(3 / 9.75))
    assert 0 < models.added_total(off.grant_mods) < models.added_total(near.grant_mods)


# --- A67-664: the dodge-roll copies ---------------------------------------------------------------------------------------------

AT = dict(fight_gap=4.0, use_every=1.5)


def test_the_copies_count_only_while_you_dont_sprint():
    whole, _, (full,) = models.void_illusion_model(400.0, 4.0, **AT)
    fifth, _, (note,) = models.void_illusion_model(400.0, 4.0, **AT, still=0.2)
    none, _, (gone,) = models.void_illusion_model(400.0, 4.0, **AT, still=0.0)
    assert whole > 0 and fifth == pytest.approx(0.2 * whole) and none == 0.0
    assert note["shades_made"] == pytest.approx(0.2 * full["shades_made"]) and gone["shades_made"] == 0.0
    assert full["roll_worth"] == note["roll_worth"] == gone["roll_worth"] == pytest.approx(whole)  # (what the choice to sprint loses)
    assert "only the 20% of the fight" in note["basis"] and "sprint" not in full["basis"]


def test_the_time_to_roll_is_what_the_sprint_leaves():
    left = models.roll_time
    assert left(SimpleNamespace()) == left(SimpleNamespace(queens_procession_bout=(0.0, False, True, 0.8, 0.7))) == 1.0
    assert left(SimpleNamespace(queens_procession_bout=SPRINTS)) == pytest.approx(0.3)
    assert left(SimpleNamespace(sprint_alone_dps=500.0, off_boss=0.2)) == pytest.approx(0.2)


def test_the_copies_a_sprint_costs_are_part_of_the_choice():
    rich = 20_000.0  # (more than the swarm brings: the rolls are the better play)
    small, big = _priced(_bar(10), rolls=300.0), _priced(_bar(10), rolls=rich)
    assert small["added"] == pytest.approx(_priced(_bar(10))["added"]) and "100 DPS less" in small["basis"]  # (their own row carries it)
    assert big["added"] == 0 and not big["bout"][1]


def test_the_illusion_reads_the_sprint(monkeypatch):
    from tests.test_mechr63_illusions import SHADOW, Build

    monkeypatch.setattr(assumptions, "roll_stats", lambda build: {})
    monkeypatch.setattr(assumptions, "_child_left", lambda build, group: 1.0)
    monkeypatch.setattr(models, "roll_cadence", lambda stats=None, reliant=False: (4.0, "a roll every 4 s"))
    monkeypatch.setattr(models, "boss_use_every", lambda stats=None: (2.0, "a use every 2 s"))
    monkeypatch.setattr(assumptions.mechr1, "void_shade_seconds", lambda build, row: (2.0, ""))
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: False)
    stands, runs = Build((*SHADOW, False)), Build((*SHADOW, False))
    runs.queens_procession_bout = SPRINTS
    (all_of_it, _, notes), (less, _, _) = assumptions.void_illusion(stands, {}), assumptions.void_illusion(runs, {})
    assert less == pytest.approx(0.3 * all_of_it) and runs.roll_worth == stands.roll_worth == pytest.approx(all_of_it)
    assert runs.roll_shades[0] == pytest.approx(0.3 * stands.roll_shades[0]) and "roll_worth" not in notes[-1]


# --- the boss's own hits on you -------------------------------------------------------------------------------------------------

def test_the_bosss_own_hits_are_a_row_beside_the_swarm(monkeypatch):
    monkeypatch.setattr(assumptions, "roll_stats", lambda build: {"enemySkillTime": 0.5})
    monkeypatch.setattr(missing6, "landed_on_you", lambda build: (0.6, 1.8))
    me, bare = _me(), _me(blast=None)
    rows = assumptions.Assumptions.queens_procession_built(me, [{"group": 4, "name": QP}], [])
    assert len(rows) == 2 and rows[1]["value"] == "0 DPS counted" and "1,000 DPS more (3,000 at the faster pace" in rows[1]["basis"]
    assert models.added_total(me.grant_mods) == pytest.approx(1 / 3 * (5109.0 / 0.3 - 1000.0), rel=1e-4)  # (nothing of it counted)
    assert len(assumptions.Assumptions.queens_procession_built(bare, [{"group": 4, "name": QP}], [])) == 1
    on_map = _me(Goal.MAPPING)
    assert len(assumptions.Assumptions.queens_procession_built(on_map, [{"group": 4, "name": QP}], [])) == 1


def test_a_hit_that_helps_you_is_counted_at_the_boss_s_damaging_uses(monkeypatch):
    """(an OVERCOUNT of sprint_alone's: it read the faster pace the defence checks take)"""
    from builder.search import bosses

    monkeypatch.setattr(assumptions, "roll_stats", lambda build: {"enemySkillTime": bosses.defence_hit_every()})
    build = SimpleNamespace(call=lambda what, **kw: {"EvadeChance": 0.0, "EffectiveBlockChance": 0.0}, ctx=None)
    helps, hurts = missing6.landed_on_you(build)
    assert 0 < helps < hurts and helps == pytest.approx(hurts * bosses.defence_hit_every() / bosses.HIT_EVERY[bosses.DEFAULT])


def test_gloomform_alone_loses_the_time_away_and_the_copies(monkeypatch):
    monkeypatch.setattr(missing6, "landed_on_you", lambda build: (0.5, 1.5))

    def run(**kw):
        build = SimpleNamespace(call=lambda what, **more: {}, objective=SimpleNamespace(goal=Goal.BOSS), sprint_blast=(5000.0, 3.0),
                                stats={"CombinedDPS": 1000.0, "TotalDPS": 1000.0}, **kw)
        return missing6.sprint_alone(build, ["Cannot be Heavy Stunned while Sprinting"])
    assert run()[0] == pytest.approx(0.5 * 5000.0 - 1000.0)
    added, (note,) = run(off_boss=0.2, off_boss_how="20.0% Frozen")
    assert added == pytest.approx(0.8 * 0.5 * 5000.0 - 1000.0) and "20.0% of the fight (20.0% Frozen)" in note["basis"]
    assert run(roll_worth=1000.0)[0] == pytest.approx(1500.0) and run(roll_worth=2000.0)[0] == 0.0
    assert math.isfinite(added)
