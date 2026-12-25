"""(MISSING6, U154 / U155) Shades your dodge rolls leave: what a map pack's hits make of them, Volatile Shades, Prospero's Due."""

import math
from types import SimpleNamespace

import pytest

from builder.request.schema import Objective as Goal
from builder.search import assumptions, conditions, missing6, models, objective, packs, r10_gemr1

BLAST = (100_000.0, 3.0, 2.0, 0.0, 0.0, 1.0)  # (its damage, m, s it stands, no Volatile Shades, one a roll)


def _packs(damage=50_000.0, shades=(BLAST,), targets=2.0, uses=2.0, walk=2.0, cooldown=4.0, busy=0.75, limit=3, every=1.44):
    return missing6.shade_packs(damage, targets, uses, walk, cooldown, 0.75, busy, every, shades, limit)


def test_a_pack_blows_up_the_shades_you_leave():
    bare, best, _, made, destroyed = _packs()
    assert best < bare * 0.9 and 0 < destroyed <= made
    # a cooldown of 4 s gives one Shade each 4 s of the way and the fight, so no pack sees more
    assert made <= (2.0 + best) / 4.0 + 1.0


def test_a_stronger_blast_never_slows_the_pack():
    times = [_packs(shades=((worth, *BLAST[1:]),))[1] for worth in (0.0, 20_000.0, 40_000.0, 80_000.0, 200_000.0)]
    assert times == sorted(times, reverse=True) and times[-1] < times[0]


def test_a_roll_that_costs_more_than_it_gives_is_left_out():
    bare, best, wait, made, destroyed = _packs(shades=((100.0, *BLAST[1:]),))
    assert best == bare and (wait, made, destroyed) == (0.0, 0.0, 0.0)


def test_monsters_that_never_hit_leave_the_shades_standing():
    bare, best, _, made, _ = _packs(every=1e9)
    assert best == bare and made == 0.0


def test_volatile_shades_blow_up_the_ones_that_run_out_too():
    small = (0.0, 3.0, 2.0, 60_000.0, 1.6, 1.0)
    bare, best, _, made, broken = _packs(shades=(small,), every=1e9, busy=0.0)
    assert best < bare and made > 0 and broken == 0  # (nobody hits: each of them runs out)
    assert _packs(shades=((*BLAST[:3], 60_000.0, 1.6, 1.0),))[1] < _packs()[1]


def test_more_shades_a_roll_and_the_shade_limit():
    many = (*BLAST[:5], 4.0)  # (Prospero's Due with three Power Charges)
    one, four = _packs()[1], _packs(shades=(many,), limit=9)[1]
    assert four < one
    assert _packs(shades=(many,), limit=1)[1] >= four  # (past the limit the oldest go, and only a hit sets off the big blast)


def test_a_single_blast_plays_as_worked_out_by_hand(monkeypatch):
    """One monster's hit, one Shade: the pack is hit once, by everything within reach of the monster that struck."""
    near = tuple(tuple((1.0, j) for j in range(8) if j != i) for i in range(8))  # (all of them 1 m apart)
    monkeypatch.setattr(packs, "RANGED_SHARE", 1.0)
    monkeypatch.setattr(packs, "APPROACH_S", 0.0)
    # a blast that kills any of them: the fight ends with the first hit that finds the Shade, long before the main's
    shades = ((1e9, 3.0, math.inf, 0.0, 0.0, 1.0),)
    t, made, destroyed = missing6._shade_fight(near, 5, 40_000.0, 1.0, 1.0, 1.0, (0.0, 1.0, 0.0, 0.75, 0.75), 1.44, shades, 3)
    assert made == destroyed == 1 and 0 < t < 2 * 1.44
    # one that reaches no neighbour kills the one that struck alone, so the rest live on
    alone = ((1e9, 0.5, math.inf, 0.0, 0.0, 1.0),)
    assert missing6._shade_fight(near, 5, 40_000.0, 80_000.0, 1.0, 1.0, (0.0, 1.0, 0.0, 0.75, 0.75), 1.44, alone, 3)[0] > 3 * t


STATS = {"CombinedDPS": 50_000.0, "TotalDPS": 50_000.0, "Speed": 2.0, "ProjectileCount": 1.0, "AreaOfEffectRadius": 15.0,
         "EffectiveMovementSpeedMod": 1.0, "enemySkillTime": 0.0, "PowerChargesMax": 3}
PART = {"name": "Void Illusion", "blast": 100_000.0, "metres": 3.0, "seconds": 2.0, "cooldown": 4.0, "second": 0.0, "second_m": 0.0}


def _build(goal=Goal.MAPPING, parts=(PART,), charged=False, on_boss=0.0, texts=(), stats=None):
    said = {**STATS, **(stats or {})}

    def call(what, **kw):
        if what == "stats":
            return {k: said[k] for k in kw["fields"] if k in said}
        return {"lines": [{"text": t, "source": "passive:1"} for t in texts]} if what == "sourceLines" else {}
    return SimpleNamespace(call=call, objective=SimpleNamespace(goal=goal), shade_parts=(list(parts), 0.75, charged, on_boss),
                           boss_stats={}, ctx=SimpleNamespace(request=SimpleNamespace(objective=goal, boss=None)))


@pytest.fixture(autouse=True)
def rules(monkeypatch):
    monkeypatch.setattr(missing6.rules10, "on", lambda value=None: True)
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: build.objective.goal == Goal.MAPPING)


MAIN = SimpleNamespace(name="Boneshatter")


def _seconds(chains, note):
    """The clear score's own fight with what the model gives it."""
    seen = {**STATS, "LedgerCondChains": chains}
    damage = 50_000.0 + note.get(objective.CLEAR_ADDED_NOTE, 0.0)
    got = objective.clear_estimate(seen, damage)
    return objective.PACK_SIZE / got["targets"] * (objective.MONSTER_LIFE / damage + 1 / got["uses_per_second"])


def test_the_clear_score_reads_the_shorter_pack():
    build = _build()
    chains, (note,) = missing6.shades_on_packs(build, MAIN)
    new, old = (float(x.split(" s")[0]) for x in (note["value"].split("in ")[1], note["value"].split("not ")[1]))
    assert new < old and _seconds(0.0, {}) == pytest.approx(old, abs=0.01)
    assert _seconds(chains, note) == pytest.approx(new, abs=0.02)
    assert "without rolling" in note["play"] and note["entry"] == missing6.MAP_SHADES_ENTRY


def test_a_map_feeds_the_charges_and_nightmares_glory(monkeypatch):
    build = _build()
    missing6.shades_on_packs(build, MAIN)
    rolls, share, _ = build.map_rolls
    assert 0 < rolls <= 0.25 + 1e-9 and 0 < share < 1  # (the 4 s cooldown)
    assert build.roll_shades[0] == pytest.approx(rolls) == pytest.approx(build.roll_shades[1])
    rate, how = models.lingering_illusion_rate({"_map_rolls": build.map_rolls}, chance=(76.0, "the gem's"))
    assert rate == pytest.approx(rolls * share * 1.76) and "map pack" in how
    build.shade_flow = (0.1, 0.1, "Shroud")
    assert missing6.shade_flow(build)[0] == pytest.approx(0.1 + rolls)


def test_a_balanced_search_keeps_the_bosss_flow_and_counts_its_blasts_once():
    build = _build(Goal.BALANCED)
    build.roll_shades = boss = (0.2, 0.2, "the boss's")
    chains, (note,) = missing6.shades_on_packs(build, MAIN)
    assert build.roll_shades is boss and getattr(build, "map_rolls", None) is None
    less, (other,) = missing6.shades_on_packs(_build(Goal.BALANCED, on_boss=8_000.0), MAIN)
    assert less < chains or other.get(objective.CLEAR_ADDED_NOTE, 0.0) < note.get(objective.CLEAR_ADDED_NOTE, 0.0)


def test_nothing_where_nothing_rolls(monkeypatch):
    assert missing6.shades_on_packs(_build(Goal.BOSS), MAIN) == (0.0, [])
    none = _build()
    none.shade_parts, none.roll_shades = None, (0.2, 0.2, "an earlier look's")
    assert missing6.shades_on_packs(none, MAIN) == (0.0, []) and none.map_rolls is None and none.roll_shades is None
    assert missing6.shades_on_packs(_build(), MAIN, forbidden={missing6.MAP_SHADES_ENTRY}) == (0.0, [])
    monkeypatch.setattr(assumptions, "no_rolls_chosen", lambda build: True)
    chains, (note,) = missing6.shades_on_packs(_build(), MAIN)
    assert chains == 0.0 and note["value"] == 0


def test_rolls_another_model_pays_for_cost_nothing_here():
    paid = missing6.shades_on_packs(_build(charged=True), MAIN)[1][0]
    assert "Volatile" not in paid["basis"] + paid["play"]
    volatile = missing6.shades_on_packs(_build(parts=({**PART, "second": 60_000.0, "second_m": 1.6},)), MAIN)[1][0]
    assert "runs out or that the Shade Limit pushes out too (UNVERIFIED)" in volatile["basis"]  # (A67-618)
    assert "if only a Shade an enemy hits set it off" in volatile["play"]
    assert "cost your damage nothing" in paid["basis"]
    assert float(paid["value"].split("in ")[1].split(" s")[0]) <= float(
        missing6.shades_on_packs(_build(), MAIN)[1][0]["value"].split("in ")[1].split(" s")[0])


DUE = "When you create a Shade consume all your Power Charges to create an additional Shade per Power Charge consumed"


def test_prosperos_due_adds_shades_and_says_what_it_is_worth():
    build = _build(texts=[DUE])
    assert missing6.additional_shades(build)[0] == 0.0  # (no charge read yet: a round behind)
    build.consume_all = {"Power": {conditions.PROSPERO: (0.4, 0.2, "0.4 a second, 0.2 Shades")}}
    assert missing6.additional_shades(build)[0] == pytest.approx(2.0)
    _, (note,) = missing6.shades_on_packs(build, MAIN)
    assert "without Prospero's Due's additional Shades" in note["play"] and "UNVERIFIED" in note["basis"]
    assert build.roll_shades[1] == pytest.approx(3 * build.roll_shades[0])


# --- the boss's side ---------------------------------------------------------------------------------------------------------

def test_volatile_shades_and_additional_ones_on_a_boss():
    at = dict(fight_gap=4.0, use_every=2.0, draws=True, copy=(2.0, ""))
    plain = models.void_illusion_model(400.0, 4.0, **at)[0]
    volatile, _, notes = models.void_illusion_model(400.0, 4.0, volatile=100.0, **at)
    assert volatile == pytest.approx(plain + 0.25 * 100.0) and notes[-1]["shades_made"] == pytest.approx(0.25)
    more = models.void_illusion_model(400.0, 4.0, extra=1.0, **at)[0]
    # (A67-616: two Shades stand the same 2 s, one boss use in them on average: the first use takes one, a second the other)
    assert more == pytest.approx(400.0 / 4.0 * ((1 - math.exp(-1)) + (1 - 2 * math.exp(-1)))) and plain < more < 2 * plain
    assert models.void_illusion_model(400.0, 4.0, volatile=100.0, extra=1.0, **at)[0] == pytest.approx(more + 0.5 * 100.0)
    # rolls you add for it alone are worth what the fight's own are
    alone, _, _ = models.void_illusion_model(400.0, 4.0, main_dps=1.0, **{**at, "fight_gap": 0.0})
    assert alone == pytest.approx(plain)
    # a Shade that never runs out ends by a hit alone
    forever = {**at, "copy": (math.inf, "never")}
    assert models.void_illusion_model(400.0, 4.0, volatile=100.0, limit=9, **forever)[0] == pytest.approx(0.25 * 500.0, rel=1e-3)
    assert 0.9 * 125 < models.void_illusion_model(400.0, 4.0, volatile=100.0, **forever)[0] < 125  # (past the limit of 3 the oldest go)
    # no boss use rate: only the ones that run out
    assert models.void_illusion_model(400.0, 4.0, volatile=100.0, fight_gap=4.0)[0] == pytest.approx(25.0)


@pytest.mark.parametrize("use, played", [(1.36, (0.193, 0.301, 0.347)), (2.25, (0.147, 0.203, 0.218))])
def test_the_shades_of_one_roll_share_the_bosss_hits(use, played):
    """(A67-616) AUDIT112's played fights: a roll each 4 s, Shades of 2 s, three at most: 1, 2 and 3 Shades a roll."""
    for more, rate in enumerate(played):
        assert missing6.shades_destroyed(4.0, use, ((1.0 + more, 4.0, 2.0),), 3)[0] == pytest.approx(rate, rel=0.015)
    # two skills, one Shade each: the same two Shades; with one more each, the limit stops at three
    both = missing6.shades_destroyed(4.0, use, ((1.0, 4.0, 2.0),) * 2, 3)
    assert both[0] == both[1] and sum(both) == pytest.approx(played[1], rel=0.015)
    assert sum(missing6.shades_destroyed(4.0, use, ((2.0, 4.0, 2.0),) * 2, 3)) == pytest.approx(played[2], rel=0.015)
    # part of a Shade (a Power Charge you don't always hold) lies between
    assert played[0] < missing6.shades_destroyed(4.0, use, ((1.5, 4.0, 2.0),), 3)[0] < played[1]


@pytest.mark.parametrize("wide", [False, True])
def test_shades_that_outlive_the_next_roll_never_pass_the_bosss_uses(wide):
    """(A67-616) A short cooldown and a long Duration: the rolls' Shades overlap, still one a boss use and never more than are made."""
    for gap, cooldown, stands, use, per, limit in ((0.5, 0.0, 6.0, 1.5, 3.0, 3), (2.0, 1.0, 9.0, 0.7, 2.0, 5), (1.0, 0.5, math.inf, 3.0, 1.0, 7),
                                                   (4.0, 4.0, 13.0, 1.36, 1.0, 3), (2.0, 2.0, 5.0, 0.2, 4.0, 4)):
        one = missing6.shades_destroyed(gap, use, ((per, cooldown, stands),), limit, wide)[0]
        assert 0 < one <= min(per, limit) / max(gap, cooldown) + 1e-9
        assert wide or one <= 1 / use + 1e-9
    assert missing6.shades_destroyed(0.0, 1.0, ((1.0, 4.0, 2.0),), 3) == missing6.shades_destroyed(4.0, 0.0, ((1.0, 4.0, 2.0),), 3) == (0.0,)


def test_one_shade_a_roll_counts_as_before():
    for gap, use, cooldown in ((4.0, 1.36, 4.0), (6.0, 2.25, 4.0), (2.5, 1.5, 4.0), (3.0, 0.5, 0.0)):
        assert missing6.shades_destroyed(gap, use, ((1.0, cooldown, 2.0),), 3)[0] == pytest.approx(
            models.copies_destroyed(gap, 2.0, use, cooldown), rel=1e-3)


def test_the_notes_say_what_rests_on_a_reading():
    at = dict(fight_gap=4.0, use_every=1.36, draws=True, copy=(2.0, ""), volatile=100.0)
    dps, _, notes = models.void_illusion_model(400.0, 4.0, extra=1.0, **at)
    play, basis = notes[-1]["play"], notes[-1]["basis"]
    assert "if one wide hit of the boss destroyed every Shade that stands (UNVERIFIED)" in play and "share the uses" in basis
    assert "if only a Shade the boss hits set off Volatile Shades" in play and "one that runs out too (UNVERIFIED)" in basis
    alone = float(play.split("set off Volatile Shades: ")[1].split(";")[0].replace(",", ""))
    assert alone == pytest.approx(0.301 * 500.0, rel=0.015) and alone < dps
    # one Shade a roll shares with nothing: no such row
    assert "wide hit" not in models.void_illusion_model(400.0, 4.0, **at)[2][-1]["play"]


def test_rolling_on_purpose_is_asked_for_both_skills_together():
    """Neither alone is worth the rolls' time, the two together are."""
    at = dict(use_every=1.36, copy=(2.0, ""), main="Boneshatter")
    cost = 0.193 * 400.0 * 1.3  # (dearer than one skill's blasts, cheaper than both's: 0.301)
    main_dps = cost / (models.DODGE_ROLL_SECONDS / 4.0)
    assert models.void_illusion_model(400.0, 4.0, main_dps=main_dps, **at)[0] == 0.0
    dps, mods, _ = models.void_illusion_model(400.0, 4.0, main_dps=main_dps, beside=((400.0, 4.0, 2.0, 0.0),), **at)
    assert dps == pytest.approx(0.301 / 2 * 400.0, rel=0.015) and len(mods) == 1


def _rolling(monkeypatch, metres):
    """Void Illusion with Volatile Shades on a boss, `metres` away (0: PoB says nothing)."""
    monkeypatch.setattr(assumptions, "roll_stats", lambda build: {})
    monkeypatch.setattr(assumptions, "_child_left", lambda build, group: 1.0)
    monkeypatch.setattr(models, "roll_cadence", lambda stats=None, reliant=False: (4.0, "a roll every 4 s"))
    monkeypatch.setattr(models, "boss_use_every", lambda stats=None: (2.0, "a use every 2 s"))
    monkeypatch.setattr(assumptions.mechr1, "void_shade_seconds", lambda build, row: (2.0, ""))
    monkeypatch.setattr(missing6, "additional_shades", lambda build: (0.0, ""))
    monkeypatch.setattr(missing6, "illusion_part", lambda *a, **kw: {**PART, "second": 100.0, "second_m": 1.6})
    skills = [{"name": "Void Illusion", "id": "VoidIllusionPlayer"}, {"name": "Void Illusion", "id": "VoidIllusionSpawnPlayer"},
              {"name": "", "id": "ExplodeVoidIllusionPlayer"}]

    def call(what, **kw):
        if what == "useRates":
            return {"rates": [{"cooldown": 4.0, "speed": 1.0, "TotalDPS": 400.0, "AverageHit": 400.0, "duration": 2.0}]}
        return {"input": {"enemyDistance": metres * 10} if metres else {}} if what == "getConfig" else {}
    build = SimpleNamespace(call=call, ctx=None, objective=SimpleNamespace(goal=Goal.BOSS),
                            groups=lambda: [{"index": 1, "enabled": True, "gems": [{"name": "Void Illusion"}], "skills": skills}])
    dps, _, notes = assumptions.void_illusion(build, {}, models.Skill(name="Boneshatter"))
    return dps, notes[-1]


def test_volatile_shades_reaches_the_boss_from_beside_it_alone(monkeypatch):
    """(A67-617) Its 1.6 m go round the Shade, which stands where you rolled from."""
    near, note = _rolling(monkeypatch, 2.0)
    far, said = _rolling(monkeypatch, 5.0)
    assert near == pytest.approx(far + 0.25 * 100.0) and far == pytest.approx(400.0 * 0.25 * (1 - math.exp(-1)), rel=1e-3)
    assert "doesn't reach the boss from 5 m away" in said["basis"] and "doesn't reach the boss" in said["play"]
    assert "doesn't reach" not in note["basis"] and "step in for the roll" not in note["play"]
    assert "the explosion reaches 3.0 m round the Shade and this build stands 5 m away" in said["play"]  # (said, not taken off)


def test_nightmares_glory_counts_the_dodge_rolls_shades(monkeypatch):
    from builder.preview import assassin, infiltrator

    monkeypatch.setattr(assassin, "allocated", lambda build: set())
    monkeypatch.setattr(infiltrator, "scapegoat_shades", lambda build, read: (0.0, ""))

    def call(what, **kw):
        return {"groups": []} if what == "groups" else {"lines": []} if what == "sourceLines" else {}
    build = SimpleNamespace(call=call, ctx=None, roll_shades=(0.2, 0.2, "0.200 a second from your dodge rolls"))
    made, how = r10_gemr1.shades_made(build, MAIN, {})
    assert made == pytest.approx(0.2) and "dodge rolls" in how


# --- U135: a side skill's Ignites through a pack -----------------------------------------------------------------------------

HOPS = ((1.5, 0.5),)


def _pack(fire, damage=20_000.0, uses=2.0):
    return missing6.pack_seconds(40_000.0, 4.0, damage, 2.0, uses, (), (), (), fire)


def test_a_side_skill_as_fast_as_the_main_lights_the_same_ignites():
    mine = (20_000.0, 4.0, HOPS, 1.0, 3.5)
    assert _pack((*mine, 2.0)) == pytest.approx(_pack(mine))


def test_a_slower_side_skill_never_spreads_faster():
    mine = (20_000.0, 4.0, HOPS, 1.0, 0.0)
    times = [_pack((*mine, pace)) for pace in (2.0, 1.0, 0.5, 0.2)]
    assert all(a <= b + 0.35 for a, b in zip(times, times[1:]))  # (its hits fall when they fall: not smooth to the tick)
    assert times[0] < times[-1] <= _pack(()) + 1e-9


def _side_build(gems, ignites, lines=()):
    group = {"index": 2, "enabled": True, "mainActiveSkill": 1, "skills": [{"name": "Cyclone"}],
             "gems": [{"name": "Cyclone"}, *({"name": g} for g in gems)]}
    if missing6.FAN_TWO in gems:
        group["skills"].append({"name": models.FAN_THE_FLAMES})
    first = {"index": 1, "enabled": True, "mainActiveSkill": 1, "skills": [{"name": "Boneshatter"}], "gems": [{"name": "Boneshatter"}]}

    def call(what, **kw):
        if what == "setRates":
            assert kw == {"index": 2, "active": 1}
            return {"sets": [{"label": "a"}, {"label": "b", **ignites}]}
        if what == "sourceLines":
            return {"lines": [{"text": t, "source": "item:Ring 1"} for t in lines]}
        if what == "stats":
            return {k: STATS[k] for k in kw["fields"] if k in STATS}
        return {}
    return SimpleNamespace(call=call, groups=lambda: [first, group], objective=SimpleNamespace(goal=Goal.MAPPING, press_scales={}),
                           ctx=SimpleNamespace(gems={"Cyclone": {"skillTypes": ["Attack"]}}), boss_stats={})


IGNITES = {"IgniteDPS": 18_000.0, "IgniteDuration": 4.0, "IgniteStackPotential": 2.0, "Speed": 1.0}


def test_a_side_skills_ignites_are_found_with_its_own_pace(monkeypatch):
    monkeypatch.setattr(assumptions, "_skill_hits", lambda build, group, at, press, per_hit=True: (0.6, {}))
    main = SimpleNamespace(name="Boneshatter", group=1, attack=True)
    (fire, hops, fans, name), = missing6.side_burns(_side_build([missing6.WILDFIRE, missing6.FAN_TWO], IGNITES), main)
    assert name == "Cyclone" and fire == (18_000.0, 4.0, ((1.5, 0.5),), 0.5, 3.5, 0.6) and fans[0][1] == missing6.FAN_TWO
    assert missing6.side_burns(_side_build([], IGNITES), main) == []  # (nothing spreads them)
    assert missing6.side_burns(_side_build([missing6.WILDFIRE], {}), main) == []  # (it doesn't Ignite)
    line = "Ignites you inflict spread to other Enemies that stay within 1.5 metres for 0.5 seconds"
    assert missing6.side_burns(_side_build([], IGNITES, [line]), main)[0][1][0][:2] == (1.5, 0.5)


def test_the_pack_burns_from_the_side_skill_and_the_note_names_it(monkeypatch):
    monkeypatch.setattr(assumptions, "_skill_hits", lambda build, group, at, press, per_hit=True: (2.0, {}))
    main = SimpleNamespace(name="Boneshatter", group=1, attack=True, summon=False)
    build = _side_build([missing6.WILDFIRE], {**IGNITES, "IgniteDPS": 40_000.0})
    monkeypatch.setitem(STATS, "CombinedDPS", 15_000.0)
    monkeypatch.setitem(STATS, "TotalDPS", 15_000.0)
    chains, (note,) = missing6.on_packs(build, main, [], set())
    assert chains > 0 and "from Cyclone" in note["basis"] and "no faster" not in note["value"]
    assert missing6.on_packs(build, main, [], set(), forbidden={missing6.BURN_ENTRY}) == (0.0, [])


# --- U133 and U137: a burning trail, and a trap that throws an Ignite as ground --------------------------------------------------

def test_flamewalkers_trail_spreads_its_own_ignite():
    build = _side_build([], {})
    build.ground_life_ignite = [("the trail while moving", 1.0, 500.0, "x"), ("Flamewalker's trail (Birth of Fury's)", 0.8, 300.0, "x")]
    call = build.call
    build.call = lambda what, **kw: {"input": {"enemyFireResist": 40}} if what == "getConfig" else call(what, **kw)
    main = SimpleNamespace(name="Boneshatter", group=1, attack=True)
    (fire, hops, fans, name), = missing6.side_burns(build, main)
    assert fire == (pytest.approx(180.0), 4.0, ((2.0, 0.5),), 0.8, 0.0) and name == "Flamewalker's trail" and not fans
    assert _pack(fire) == pytest.approx(_pack(()), rel=0.02)  # (180 a second beside 20,000)
    assert _pack((18_000.0, *fire[1:])) < _pack(())


def test_concussive_trap_throws_the_strongest_ignite_all_round(monkeypatch):
    monkeypatch.setattr(assumptions, "_skill_hits", lambda build, group, at, press, per_hit=True: (0.8, {}))
    main = SimpleNamespace(name="Boneshatter", group=1, attack=True)
    build = _side_build([], IGNITES)
    build.groups()[1]["skills"].append({"name": models.CONCUSSIVE_TRAP})
    (fire, hops, fans, name), = missing6.side_burns(build, main)
    assert fire == (18_000.0, 4.0, (), 0.5, 1.5, 0.8, True) and name == "Cyclone" and hops == []
    assert fans == [(1.5, missing6.CONCUSSIVE_WHO)]
    assert missing6.side_burns(_side_build([], IGNITES), main) == []  # (no trap: nothing throws it)
    # all round reaches at least what the cone does
    cone, ring = (30_000.0, 4.0, (), 1.0, 3.5, 2.0), (30_000.0, 4.0, (), 1.0, 3.5, 2.0, True)
    assert _pack(ring) < _pack(cone) < _pack(())


def test_volcanos_sprays_past_the_pack_hit_nothing():
    """U128: they land at random round the volcano, so a reach wider than the pack throws some of them past it."""
    sets = [{"label": "Eruption", "AverageDamage": 1000.0, "Speed": 1.0, "AreaOfEffectRadiusSecondary": 30.0},
            {"label": "Projectiles", "AverageDamage": 100.0, "Speed": 2.0, "ProjectileCount": 5.0, "AreaOfEffectRadius": 10.0}]
    main = models.Skill(name=models.VOLCANO)

    def packs_hit(speed):
        got = models.volcano_channel_model(main, "Eruption", sets, cast_rate=1.0, speed_mod=speed)[1]
        row = next(n for n in got if missing6.PACK_TARGETS in n)
        gives = float(row["value"][1:])  # (the row's extra monsters are a share of the whole)
        return row[missing6.PACK_TARGETS] * gives
    inside, wide = packs_hit(1.0), packs_hit(2.0)  # (3 m and 6 m; the pack is 4 m round)
    assert wide == pytest.approx(inside * (4 / 6) ** 2, rel=0.01) and inside > 0


# --- U134: a Curse on a map pack ---------------------------------------------------------------------------------------------

def test_a_curse_covers_what_its_radius_reaches():
    shares = [missing6.cursed_life(r, 0.0, 0.0, 2.0) for r in (0.0, 1.5, 3.1, 8.0)]
    assert shares == sorted(shares) and shares[-1] == pytest.approx(1.0) and 0 < shares[0] < 0.7
    assert shares[2] < missing6.cursed_life(3.1, 3.0, 1.0, 2.0) <= missing6.cursed_life(3.1, 3.0, 8.0, 2.0) <= 1.0


def _cursing(monkeypatch, fight=4.0, travel=2.0, supports=(), mapping=True):
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: mapping)
    monkeypatch.setattr(packs, "kill_stats", lambda build: {"_map_fight": fight, "_map_travel": travel, "_map_targets": 2.0})
    groups = [{"index": 2, "gems": [{"name": "Despair"}, *({"name": n} for n in supports)]}]
    return SimpleNamespace(groups=lambda: groups, curse_radii={"Despair": 31.0})


def test_a_pack_asks_for_its_own_cast(monkeypatch):
    use = models.CurseUse("Despair", 1.0, "always", by_hand=True, duration=9.0, delay=1.5)
    got, = missing6.curses_on_packs(_cursing(monkeypatch), [use])
    covers = missing6.cursed_life(3.1, 0.0, 0.0, 2.0)
    assert got.share == pytest.approx(covers * (1 - 1.5 / 4.0), abs=1e-3) and got.every == pytest.approx(6.0) and got.duration == 9.0
    mods = models.curse_model([got], [models.Skill(name="Despair", cast_time=0.7)], models.Skill(name="Boneshatter"))[0]
    lost = next(m for m in mods if m.get(models.PLAYER_TIME_KEY) == "Curses cast by hand")
    assert lost["scale"] == pytest.approx(-100 * 0.7 / 6.0, abs=1e-3)  # (a cast each pack, not one each 9 s)
    longer, = missing6.curses_on_packs(_cursing(monkeypatch, fight=20.0), [use])
    assert longer.every == pytest.approx(22.0 / 3) and longer.share > got.share  # (18.5 s of it: three casts of 9 s)
    quick, = missing6.curses_on_packs(_cursing(monkeypatch, fight=1.0), [use])
    assert quick.share == 0.0  # (the pack is dead before it lands)
    slow, = missing6.curses_on_packs(_cursing(monkeypatch, travel=30.0), [use])
    lost = next(m for m in models.curse_model([slow], [models.Skill(name="Despair", cast_time=0.7)], models.Skill(name="Boneshatter"))[0]
                if m.get(models.PLAYER_TIME_KEY))
    assert lost["scale"] == pytest.approx(-100 * 0.7 / 34.0, abs=1e-3)  # (not one each 9 s, with nobody there to Curse)
    forever = models.CurseUse("Despair", 1.0, "cast by hand once: 'Curses you inflict have infinite Duration'")
    ever, = missing6.curses_on_packs(_cursing(monkeypatch, fight=20.0), [forever])
    assert ever.by_hand and ever.every == pytest.approx(22.0) and ever.share < 1


def test_hex_bloom_hands_it_on(monkeypatch):
    use = models.CurseUse("Despair", 1.0, "always", by_hand=True, duration=9.0, delay=1.5)
    plain, = missing6.curses_on_packs(_cursing(monkeypatch), [use])
    bloom, = missing6.curses_on_packs(_cursing(monkeypatch, supports=[missing6.HEX_BLOOM]), [use])
    assert bloom.share > plain.share and missing6.HEX_BLOOM in bloom.how and "without" in bloom.how


def test_other_curses_and_bosses_stay_as_they_were(monkeypatch):
    aura, item = models.CurseUse("Despair", 1.0, "an Aura"), models.CurseUse("Enfeeble", 0.4, "an item's", item=True)
    hex_main = models.CurseUse("Despair", 1.0, "x", by_hand=True, hexblast=True)
    capped = models.CurseUse("Despair", 0.0, "its level cap", by_hand=True)
    others = [aura, item, hex_main, capped]
    assert missing6.curses_on_packs(_cursing(monkeypatch), others) == others
    use = models.CurseUse("Despair", 1.0, "always", by_hand=True)
    assert missing6.curses_on_packs(_cursing(monkeypatch, mapping=False), [use]) == [use]
