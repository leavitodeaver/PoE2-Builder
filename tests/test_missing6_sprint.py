"""(MISSING6, U153) Gloomform's explosion when you are Hit while Sprinting: at each of Queen's Procession's hits on yourself, on a boss
and through a map pack; the Life those hits cost; a build that can't be Heavy Stunned while Sprinting."""

import math
from types import SimpleNamespace

import pytest

from builder.request.schema import Objective as Goal
from builder.search import assumptions, bosses, missing6, models, objective, packs

QP = models.QUEENS_PROCESSION
ROW = {"name": QP, "TotalDPS": 200.0, "speed": 2.0, "cooldown": 0.3}  # 100 a hit, 1 / 0.3 hits a second


@pytest.fixture(autouse=True)
def rules(monkeypatch):
    monkeypatch.setattr(missing6.rules10, "on", lambda value=None: True)
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: build.objective.goal == Goal.MAPPING)


def _bar(ticks):
    """A Stun Threshold whose bar `ticks` self-hits don't fill, the next one does (level 20)."""
    from builder.search import live_stats, recovery

    more = 1 + live_stats.value("QueensProcessionReservationPlayer", "locust_dash_self_hit_stun_multiplier_+%_final", 100) / 100
    hit = sum(models.queens_procession_row_10(20)[:2]) / 2
    return {"StunThreshold": recovery.HEAVY_STUN_SCALE_PLAYER * hit * models.QP_PLAYER_PHYSICAL_STUN * more * (ticks + 0.5)}


# --- on a boss ---------------------------------------------------------------------------------------------------------------

def test_every_hit_on_yourself_is_one_more_explosion():
    stats, rate = _bar(10), 1 / 0.3
    plain = models.queens_procession_model(90, stats, 1000.0, pob_row=ROW)[0]
    gloom = models.queens_procession_model(90, stats, 1000.0, pob_row=ROW, blast=(5000.0, ()))[0]
    bout = 10 * 0.3
    share = bout / (bout + 6.0)
    assert plain["added"] == 0 and not plain["bout"][1]  # (363 a second against 1,000)
    assert gloom["added"] == pytest.approx(share * ((100.0 * 1.09 + 5000.0) * rate - 1000.0)) and gloom["bout"][1]
    assert "no cooldown" in gloom["basis"] and "Gloomform's explosions" in gloom["play"] and "Gloomform" not in plain["basis"]
    # Heartbound Loop's hits as Minions die set it off too, while you sprint
    ring = models.queens_procession_model(90, stats, 1000.0, pob_row=ROW, blast=(5000.0, ((1.5, math.inf, "the boss's hits"),)))[0]
    assert ring["added"] == pytest.approx(gloom["added"] + share * 1.5 * 5000.0) and "1.50 a second more from Heartbound Loop" in ring["basis"]


def test_a_swarm_whose_hits_leave_nothing_of_you_never_stops():
    """(MISSING11, A67-632 / 633) flat damage taken from Hits does it, not "Cannot be Heavy Stunned while Sprinting"."""
    stats, rate = _bar(2), 1 / 0.3
    scales = {**stats, "ModSum:BASE:PhysicalDamageTakenWhenHit": -1000.0}
    short = models.queens_procession_model(90, stats, 1000.0, pob_row=ROW, blast=(5000.0, ()))[0]
    long = models.queens_procession_model(90, scales, 1000.0, pob_row=ROW, blast=(5000.0, ()), pool=1e9)[0]
    for line in ("Cannot be Heavy Stunned while Sprinting", "Cannot be Heavy Stunned while Sprinting if you've been Hit Recently"):
        assert models.queens_procession_model(90, stats, 1000.0, [line], pob_row=ROW, blast=(5000.0, ()))[0] == short
    assert short["added"] == pytest.approx(0.6 / 6.6 * ((100.0 * 1.01 + 5000.0) * rate - 1000.0))
    assert long["added"] == pytest.approx((200.0 + 5000.0) * rate - 1000.0, rel=1e-3)  # (all 50 stacks but for the first 15 s)
    assert long["bout"] == (pytest.approx(rate), True) and "whole fight" in long["basis"] and "leave nothing" in long["basis"]
    assert long["hurt"][0] == 0.0 and long["hurt"][1] == pytest.approx(rate)  # (no Life lost; the hits still come)
    # a short fight, or one of unknown length: the average on the way to the 50
    unknown = models.queens_procession_model(90, scales, 1000.0, pob_row=ROW)[0]
    assert unknown["bout"][1] is False and unknown["swarm"]["ticks"] == math.inf  # (149 x 3.33 against 1,000)


def test_the_swarms_hits_on_you_cost_life():
    stats = {**_bar(10), "Armour": 0.0}
    hit = sum(models.queens_procession_row_10(20)[:2]) / 2
    row = models.queens_procession_model(90, stats, 1000.0, pob_row=ROW, blast=(5000.0, ()))[0]
    share = 3.0 / 9.0
    assert row["hurt"] == (pytest.approx(hit / 0.3 * share), pytest.approx(share / 0.3))
    assert models.queens_procession_model(90, stats, 1000.0, pob_row=ROW)[0]["hurt"] == (0.0, 0.0)  # (it doesn't sprint)
    armoured = models.queens_procession_model(90, {**stats, "Armour": 10 * hit}, 1000.0, pob_row=ROW, blast=(5000.0, ()))[0]
    assert armoured["swarm"]["hurt"] == pytest.approx(hit / 2)  # (Armour of ten times the hit halves it)


def _me(goal=Goal.BOSS, blast=(5000.0, 3.0), **kw):
    """Assumptions with a Ritualist's build, whose skill rows PoB gives."""
    groups = [{"index": 4, "enabled": True, "fullDPS": False, "skills": [{"name": QP}], "gems": []}]

    def call(what, **more):
        if what == "useRates":
            return {"rates": [dict(ROW)]}
        return {**_bar(10), "SkillDPS": []} if what == "stats" else {"lines": []}
    build = SimpleNamespace(call=call, groups=lambda: groups, stats={"CombinedDPS": 1000.0, "TotalDPS": 1000.0}, objective=SimpleNamespace(goal=goal),
                            ctx=SimpleNamespace(level=90, request=SimpleNamespace(boss=None)), sprint_blast=blast, **kw)
    return SimpleNamespace(build=build, grant_mods=[], cut_entries=lambda cuts: None)


def test_the_boss_gets_it_and_a_map_keeps_it_for_the_pack():
    me = _me()
    rows = assumptions.Assumptions.queens_procession_built(me, [{"group": 4, "name": QP}], [])
    assert models.added_total(me.grant_mods) == pytest.approx(1 / 3 * (5109.0 / 0.3 - 1000.0), rel=1e-4)
    assert "swarm" not in rows[0] and "hurt" not in rows[0] and me.build.queens_swarm["hit"] == pytest.approx(100.0)
    assert me.build.sprint_hurt[0] > 0 and me.build.queens_swarm["on_boss"] > 0
    on_map = _me(Goal.MAPPING)
    rows = assumptions.Assumptions.queens_procession_built(on_map, [{"group": 4, "name": QP}], [])
    assert on_map.grant_mods == [] and rows[0]["value"] == 0 and "no boss on a map" in rows[0]["basis"]
    assert on_map.build.queens_swarm["on_boss"] == 0 and on_map.build.queens_procession_bout[1] is False


def test_heartbound_loop_joins_only_with_minions_that_die():
    dying = ((1.5, math.inf, "the boss's hits"),)
    build = SimpleNamespace(sprint_blast=(5000.0, 3.0), self_damage=300.0, minion_died=(4.0, "how"), minion_died_alone=dying)
    assert missing6.sprint_blast(build) == (5000.0, dying)
    build.self_damage = 0.0
    assert missing6.sprint_blast(build) == (5000.0, ()) and missing6.sprint_blast(SimpleNamespace()) == (0.0, ())
    assert missing6.sprint_pool(_me().build) > 0 and bosses.DEFAULT


def test_shadow_illusion_alone_hands_the_explosion_on(monkeypatch):
    from test_mechr63_illusions import SHADOW, VOID, Build

    monkeypatch.setattr(assumptions, "roll_stats", lambda build: {})
    monkeypatch.setattr(assumptions, "_child_left", lambda build, group: 1.0)
    monkeypatch.setattr(assumptions.rules10, "on", lambda value=None: True)
    monkeypatch.setattr(assumptions.mechr1, "void_shade_seconds", lambda build, row: (2.0, ""))
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: False)
    both = Build((*VOID, False), (*SHADOW, False))
    assumptions.void_illusion(both, {})
    assert both.sprint_blast == (400.0, 3.0)
    void = Build((*VOID, False))
    void.sprint_blast = (9.0, 3.0)  # (left from an earlier look)
    assumptions.void_illusion(void, {})
    assert void.sprint_blast is None


# --- through a map pack ------------------------------------------------------------------------------------------------------

STATS = {"CombinedDPS": 50_000.0, "TotalDPS": 50_000.0, "Speed": 2.0, "ProjectileCount": 1.0, "AreaOfEffectRadius": 15.0,
         "EffectiveMovementSpeedMod": 1.0}
MAIN = SimpleNamespace(name="Boneshatter")


def _runner(hit=2_000.0, ticks=20, blast=20_000.0, goal=Goal.MAPPING, on_boss=0.0, lines=()):
    def call(what, **kw):
        if what == "stats":
            return {k: STATS[k] for k in kw["fields"] if k in STATS}
        return {"lines": [{"text": t} for t in lines]} if what == "sourceLines" else {}
    return SimpleNamespace(call=call, objective=SimpleNamespace(goal=goal), sprint_blast=(blast, 3.0) if blast else None,
                           queens_swarm={"hit": hit, "tick": 0.3, "ticks": ticks, "hurt": 50.0, "on_boss": on_boss})


def test_sprinting_through_a_pack_clears_it_and_the_score_reads_it():
    build = _runner()
    chains, (note,) = missing6.sprint_on_packs(build, MAIN)
    new, old = (float(x.split(" s")[0]) for x in (note["value"].split("in ")[1], note["value"].split("not ")[1]))
    damage = 50_000.0 + note.get(objective.CLEAR_ADDED_NOTE, 0.0)
    got = objective.clear_estimate({**STATS, "LedgerCondChains": chains}, damage)
    assert new < old and objective.PACK_SIZE / got["targets"] * (objective.MONSTER_LIFE / damage + 1 / got["uses_per_second"]
                                                                 ) == pytest.approx(new, abs=0.02)
    assert "without Gloomform's explosions" in note["play"] and note["entry"] == missing6.MAP_SPRINT_ENTRY
    per, hits = build.map_sprint_hurt
    assert per == pytest.approx(50.0 * hits) and 0 < hits < 1 / 0.3


def _seconds(**kw):
    note = missing6.sprint_on_packs(_runner(**kw), MAIN)[1][0]
    return float(note["value"].split("in ")[1].split(" s")[0]) if "pack in" in note["value"] else math.inf


def test_more_damage_or_a_longer_bout_never_slows_a_pack():
    by_blast = [_seconds(blast=b) for b in (0.0, 5_000.0, 20_000.0, 80_000.0)]
    assert by_blast == sorted(by_blast, reverse=True) and by_blast[-1] < by_blast[1]
    by_bout = [_seconds(ticks=n) for n in (2, 5, 20, 200, math.inf)]
    assert by_bout == sorted(by_bout, reverse=True) and by_bout[-1] < by_bout[0]


def test_a_weak_swarm_isnt_played():
    build = _runner(hit=10.0, blast=0.0)
    chains, (note,) = missing6.sprint_on_packs(build, MAIN)
    assert chains == 0 and note["value"] == "no faster" and build.map_sprint_hurt is None


def test_one_monster_at_a_time_as_worked_out_by_hand(monkeypatch):
    """Eight monsters on one spot in the middle, 4 m in: at 5 m/s and 0.3 s a tick you stand 2.5 m off after the first tick, so
    each tick hits them all; the Rare's five shares of 40,000 take 200,000 / 41,000 = 5 hits."""
    monkeypatch.setattr(missing6, "_spots", lambda radius: [[(0.0, 0.0)] * 8] * missing6.LAYOUTS)
    missing6._swarm_packs.cache_clear()
    seconds, used = missing6._swarm_packs(40_000.0, 4.0, 5.0, 0.3, 1_000.0, 3.5, 40_000.0, 3.0, 0.0)
    assert (seconds, used) == (pytest.approx(1.5), pytest.approx(5.0))
    # out of the explosion's metres, inside the swarm's: 3.2 m off the swarm alone hits
    far, struck = missing6._swarm_packs(40_000.0, 4.0, 0.8 / 0.3, 0.3, 1e6, 3.5, 1e6, 3.0, 0.0)
    assert (far, struck) == (pytest.approx(0.3), pytest.approx(1.0))
    missing6._swarm_packs.cache_clear()


def test_the_cycle_of_bouts_and_pauses():
    # 12 hits a bout, 3 a pack of 1 s + 2 s walking: 4 packs in 12 s; then 6 s of the main skill's 4 + 2 s packs: one more
    seconds, share = missing6.swarm_cycle(1.0, 3.0, 12, 4.0, 2.0, 6.0)
    assert seconds + 2.0 == pytest.approx(18.0 / 5) and share == pytest.approx(0.8)
    assert missing6.swarm_cycle(1.0, 3.0, math.inf, 4.0, 2.0, 6.0) == (1.0, 1.0)
    assert missing6.swarm_cycle(math.inf, 0.0, 12, 4.0, 2.0, 6.0) == (4.0, 0.0)


def test_a_balanced_search_and_the_ones_without_it():
    assert _seconds(goal=Goal.BALANCED) == pytest.approx(_seconds(), abs=0.01)
    # (what the boss's bouts added is in the clear score's damage already: the pack's gain is that much less)
    chains = [missing6.sprint_on_packs(_runner(goal=Goal.BALANCED, on_boss=x), MAIN)[0] for x in (0.0, 5_000.0, 20_000.0)]
    assert chains[0] > chains[1] > chains[2] > 0
    assert missing6.sprint_on_packs(_runner(goal=Goal.BOSS), MAIN) == (0.0, [])
    assert missing6.sprint_on_packs(_runner(), MAIN, forbidden={missing6.MAP_SPRINT_ENTRY}) == (0.0, [])
    none = _runner()
    none.queens_swarm = None
    assert missing6.sprint_on_packs(none, MAIN) == (0.0, [])
    assert missing6.sprint_on_packs(_runner(lines=["You cannot Sprint"]), MAIN)[1][0]["basis"] == "you can't sprint: 0"


# --- without Queen's Procession ------------------------------------------------------------------------------------------------

def test_gloomform_alone_counts_where_nothing_trips_you(monkeypatch):
    monkeypatch.setattr(assumptions, "roll_stats", lambda build: {"enemySkillTime": 2.0})
    seen = {"enemySkillTime": 2.0, "EvadeChance": 0.0, "EffectiveBlockChance": 0.0}

    def build(**kw):
        return SimpleNamespace(call=lambda what, **more: dict(seen), objective=SimpleNamespace(goal=kw.pop("goal", Goal.BOSS)),
                               stats={"CombinedDPS": 1000.0, "TotalDPS": 1000.0}, sprint_blast=(5000.0, 3.0), **kw)
    line = ["Cannot be Heavy Stunned while Sprinting"]
    # (TRAIN195: at the boss's damaging uses, not the faster pace the defence checks take, which read 0.5 here)
    landed = 0.5 * bosses.defence_hit_every() / bosses.HIT_EVERY[bosses.DEFAULT]
    monkeypatch.setattr(missing6, "sprint_blast", lambda b, real=missing6.sprint_blast: (5 * real(b)[0], real(b)[1]))  # (25,000 each)
    added, (note,) = missing6.sprint_alone(build(), line)
    assert added == pytest.approx(landed * 25_000.0 - 1000.0) and f"{landed:.2f} landed boss hits" in note["basis"] and landed < 0.4
    ring = dict(self_damage=300.0, minion_died=(4.0, "how"), minion_died_alone=((2.0, math.inf, "the boss's hits"),))
    assert missing6.sprint_alone(build(**ring), line)[0] == pytest.approx((2.0 + landed) * 25_000.0 - 1000.0)
    # a build that falls over: Heartbound Loop's hits alone, as a row that counts 0
    none, (row,) = missing6.sprint_alone(build(**ring), [])
    assert none == 0 and "UNVERIFIED" in row["basis"] and "50,000 DPS" in row["play"]
    assert missing6.sprint_alone(build(), []) == (0.0, [])
    assert missing6.sprint_alone(build(goal=Goal.MAPPING), line) == (0.0, [])
    assert missing6.sprint_alone(build(queens_swarm={"hit": 1.0}), line) == (0.0, [])  # (counted in its bouts)
