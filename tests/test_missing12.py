"""MISSING12: the last short round of the missing list before the new engine (U195, then the Squire's rows)."""
from types import SimpleNamespace

import pytest

from builder import ROOT, rules10
from builder.search import assumptions, bosses, conditions, live_stats, mechr1, models, squire, squire_use, usage

BITE = "Freezes targets with Opening Blows"


@pytest.fixture(autouse=True)
def rules_1_0(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda value=None: True)


# --- U195 (A67-637): Frostfire takes the whole Freeze, so the next hit ends it ------------------------------------------
def test_an_opening_freeze_ends_on_the_next_hit_with_frostfire(monkeypatch):
    monkeypatch.setattr(live_stats, "since_1_0_1", lambda: True)
    stats = {"_main_types": {"Attack"}, "_enemy_full_life": (0.10, "x"), "_daze_fight_seconds": 40.0, "Speed": 2.0,
             "HitChance": 100, "_consumes": {"Freeze": "a support of it"}}
    three = conditions.opening_blow_frozen([BITE], stats)[0]
    one = conditions.opening_blow_frozen([BITE], {**stats, "_consumes_whole": {"Freeze"}})[0]
    assert three == pytest.approx(1.5 / 40) and one == pytest.approx(0.5 / 40)  # (3 hits at 2 a second; the next one)


class _SnapBeside:
    """A Fireball main group and what snap_stats asks of a build."""
    ctx = SimpleNamespace()

    def __init__(self, *supports):
        self.group = {"mainActiveSkill": 1, "skills": [{"name": "Fireball"}],
                      "gems": [{"name": n} for n in ("Fireball", *supports)]}

    def main_group(self):
        return self.group

    def call(self, name, **kw):
        return {"Speed": 2.0, "HitChance": 100.0, "FreezeBuildupAvg": 30.0}


def test_snap_reads_the_boss_frozen_for_one_hit_beside_a_frostfire_main_skill(monkeypatch):
    monkeypatch.setattr(assumptions, "with_main_share", lambda build, stats, main: stats)
    monkeypatch.setattr(conditions, "main_consumes", lambda build, name, gems: {"Freeze": "a support of it"})
    monkeypatch.setattr(conditions, "side_consumes", lambda build, name, caps=None: {})
    fire, other = assumptions.snap_stats(_SnapBeside("Frostfire")), assumptions.snap_stats(_SnapBeside("Fan the Flames"))
    assert fire["_consumes_whole"] == {"Freeze"} and "_consumes_whole" not in other
    whole, three = (models.immobilised_share(s, "Freeze")[0] for s in (fire, other))
    assert 0 < whole < three  # (AUDIT112's figures at these hits: 3.1% against 9.3%)
    assert whole == pytest.approx(0.031, abs=0.002) and three == pytest.approx(0.093, abs=0.004)


# --- U197, U192: a companion's skills that he can't pay for -------------------------------------------------------------
STRIKE = {"name": "Boneshatter", "hit": 100.0, "time": 1.0, "strike": True, "area": True, "attack": True, "counted": 100.0}
HAMMER = {"name": "Hammer of the Gods", "hit": 900.0, "time": 1.0, "blocked": "needs 20 Glory", "glory": 20.0, "counted": 900.0}


def test_a_glory_skill_isnt_used_at_will():
    got = squire.rotation([STRIKE, HAMMER])
    assert got["uses"]["Hammer of the Gods"] == 0 and got["dps"] == pytest.approx(100)  # (before: every other turn, 500)
    mods, (note,), _ = squire.rotation_model("Summon Squire", 2, [STRIKE, HAMMER])
    assert "Not used: Hammer of the Gods" in note["basis"] and "lower reading" in note["basis"]
    (alone,), _, _ = squire.rotation_model("Summon Squire", 2, [HAMMER])
    assert alone["value"] == pytest.approx(-99)  # (nothing he can use: held at 1%, not PoB's number at will)


def test_his_attack_hits_pay_for_his_sandblast():
    # (U192) one Hit a second, 10 Glory each: full after 10 s, none while the disk is there: one each 20 s and its own second
    moves = squire_use.settled([STRIKE, {**HAMMER, "name": "Sandblast", "hit": 10.0, "glory": 100.0}], squire.rotation, {})
    _, (note,), got = squire.rotation_model("Summon Squire", 2, moves)
    assert moves[1]["every"] == pytest.approx(10 / 0.95 + 10, rel=0.01)
    assert got["uses"]["Sandblast"] == pytest.approx(1 / moves[1]["every"], rel=0.05)
    assert got["dps"] == pytest.approx((19.5 * 100 + 10 * squire_use.DISK_HITS) / 20.5, rel=0.03)
    assert "He builds Glory himself: Sandblast by his own Attack Hits, one each 1.1 s" in note["basis"]
    assert "If he gained none: x1.000." in note["basis"]


def test_one_glory_gain_each_half_second():
    def often(uses, **move):
        return squire_use.gains_a_second("attack hit", [{**STRIKE, **move}], {"Boneshatter": uses}, None)
    assert often(1.0) == pytest.approx(1) and often(2.5, time=0.4) == pytest.approx(1.25)  # (every second one at 0.4 s)
    assert often(0.25, time=0.4) == pytest.approx(0.25)  # (each one of a skill with a 4 s cooldown)
    assert often(1.0, hits=(0.1,) * 8) == pytest.approx(2) and 0.25 < often(0.25, hits=(0.1,) * 8) <= 0.75
    assert often(1.0, attack=False) == 0


BAR = {"_boss": bosses.DEFAULT}


def test_his_heavy_stuns_pay_for_his_hammer():
    stunning = {**STRIKE, "stun": 5.0}  # (% of the boss's bar a Hit, as Path of Building has it)
    rate = models.heavy_stun_rate({**BAR, "HeavyStunBuildupAvg": 5.0, "Speed": 1.0, "HitChance": 100.0})[0]
    hammer = squire_use.settled([stunning, HAMMER], squire.rotation, {}, BAR)[1]
    assert hammer["blocked"] is None and 1 / rate <= hammer["every"] <= 1.05 / rate  # (his Hammer takes a second of his Strikes)
    got = squire.rotation([stunning, hammer])
    assert got["uses"]["Hammer of the Gods"] == pytest.approx(1 / hammer["every"], rel=0.02)
    assert got["dps"] == pytest.approx(100 + 800 / hammer["every"], rel=0.02)
    # from none after each of his deaths: the first one is late, and in a short life there is none
    late, never = (squire_use.settled([stunning, HAMMER], squire.rotation, {}, BAR, s)[1] for s in (3 / rate, 0.9 / rate))
    assert late["every"] == pytest.approx(1.5 / rate, rel=0.1) and "in a row" in never["blocked"]
    # no buildup, or a Hit that misses the point: none
    assert "Heavy Stuns: none here" in squire_use.settled([STRIKE, HAMMER], squire.rotation, {}, BAR)[1]["blocked"]
    half = squire_use.settled([{**stunning, "sure": 0.5}, HAMMER], squire.rotation, {}, BAR)[1]
    assert half["every"] > hammer["every"]


def test_his_ignites_pay_for_ancestral_cry():
    cry = {"name": "Ancestral Cry", "hit": 0.0, "time": 0.5, "glory": 100.0, "blocked": "needs 100 Glory", "embodies": 8.0, "counted": 0.0}
    slam = {**STRIKE, "name": "Earthshatter", "strike": False, "kaom": "slam"}

    def gem(hitter, chance):
        return squire_use.settled([{**hitter, "puts": {"Ignite": chance}}, cry], squire.rotation, {})
    moves = gem({**STRIKE, "kaom": "strike"}, 0.5)
    # a Hit a second at 50%: one Ignite each 2 s, 20 Glory each: full after 10 s, then 8 s of it
    assert moves[1]["every"] == pytest.approx(18, rel=0.05)
    got, without = squire.rotation(moves), squire.rotation(moves, spirits=0)
    boosted = got["boosts"]["Boneshatter"] / got["uses"]["Boneshatter"]
    assert boosted == pytest.approx(8 / 18, abs=0.04)
    assert got["dps"] / without["dps"] == pytest.approx(1 + boosted * models.ANCESTOR_HITS_BOSS * 0.5, rel=0.01)
    _, (note,), _ = squire.rotation_model("Summon Squire", 2, moves)
    assert "Ancestral Cry: two ancestral spirits repeat Boneshatter" in note["basis"] and "his own Ignites" in note["basis"]
    slams = squire.rotation(gem(slam, 0.5))
    assert not slams["boosts"] and slams["dps"] / without["dps"] == pytest.approx(1 + 0.3 * 8 / 18, rel=0.02)
    # one Ignite each 50 s: 2 Glory a second lost after 15 s, more than it gives
    assert "too seldom" in gem(STRIKE, 0.02)[1]["blocked"] and "none here" in gem(STRIKE, 0.0)[1]["blocked"]


def test_a_charge_skill_needs_a_charge_from_his_own_gem():
    evis = {"name": "Eviscerate", "hit": 200.0, "time": 0.5, "strike": True, "needs": {"Frenzy": 1.0}, "counted": 200.0}
    mark = {"name": "Sniper's Mark", "hit": 0.0, "time": 0.5, "cooldown": 6.0, "every": 8.0, "counted": 0.0}
    assert squire.rotation([STRIKE, evis])["uses"]["Eviscerate"] == 0
    _, (note,), _ = squire.rotation_model("Summon Squire", 2, [STRIKE, evis])
    assert "Eviscerate (1 Frenzy Charge a use): nothing in his own gem" in note["basis"]
    never, often = (squire_use.settled([{**STRIKE, "crit": c}, evis, mark], squire.rotation, {}) for c in (0.0, 0.5))
    assert squire.rotation(never)["uses"]["Eviscerate"] == 0  # (no Critical Hit Activates the Mark)
    used = squire.rotation(often)["uses"]
    assert 0.8 * used["Sniper's Mark"] < used["Eviscerate"] <= used["Sniper's Mark"]  # (one Charge a Mark)


def test_needs_read_the_games_own_stats():
    def need(name, **stats):
        return squire_use.needs(name, usage.requirements(name, {"usageCondition": True, "stats": stats}))
    assert need("Eviscerate", active_skill_requires_X_frenzy_charges=1) == {"needs": {"Frenzy": 1.0}}
    assert need("Hammer of the Gods", active_skill_requires_X_glory=20) == {"blocked": "needs 20 Glory", "glory": 20.0}
    assert need("Sandblast", active_skill_requires_X_glory=100)["glory"] == 100.0
    assert "glory" not in need("Skyfall", active_skill_requires_X_glory=270)  # (nothing his Hits do gives it)
    assert squire_use.needs("Boneshatter", usage.requirements("Boneshatter", {})) == {}
    assert [next(iter(models.GLORY_SKILLS[n][1].items())) for n in ("Hammer of the Gods", "Ancestral Cry", "Sandblast")] == [
        ("heavy stun", 20), ("ignite", 20), ("attack hit", 10.0)]


# --- U198: what needs something on the boss or the ground ---------------------------------------------------------------
def _sets(**labels):
    return [{"label": k.replace("_", " "), "AverageDamage": d, "CastRate": 1.0, "Speed": 1.0} for k, d in labels.items()]


def test_elemental_sundering_needs_the_ailments():
    parts = squire_use.later("Elemental Sundering", _sets(Pulse=0.0, Cold=1000.0, Fire=400.0, Lightning=500.0), {}, 1.0)
    move = {"name": "Elemental Sundering", "time": 1.0, "strike": False, "area": True, **parts}
    none = squire_use.settled([STRIKE, move], squire.rotation, {})
    assert squire.rotation(none)["dps"] == pytest.approx(50)  # (its pulse takes its time and deals nothing; before 550)
    shocked = squire_use.settled([STRIKE, move], squire.rotation, {"Shock": (1.0, 1e9), "whole": 3.0})
    assert squire.rotation(shocked)["dps"] == pytest.approx((100 + 500) / 2, rel=0.02)
    slow = squire_use.settled([STRIKE, move], squire.rotation, {"Shock": (1.0, 0.1), "whole": 3.0})
    assert 50 < squire.rotation(slow)["dps"] < 120  # (Consumed, and back only at 0.1 a second)
    # a Freeze takes three Consumes on a Unique boss, so it stays longer
    one, three = (squire.rotation(squire_use.settled([STRIKE, move], squire.rotation, {"Freeze": (0.3, 0.05), "whole": w}))["dps"]
                  for w in (1.0, 3.0))
    assert three > one > 50


def test_a_shield_wall_deals_damage_when_he_shatters_it():
    wall = {"name": "Shield Wall", "time": 1.0, **squire_use.later("Shield Wall", _sets(Shield_Wall=300.0), {}, 1.0)}
    assert squire.rotation([STRIKE, wall])["dps"] == pytest.approx(50)  # (a Strike breaks nothing; before 200)
    slam = {"name": "Leap Slam", "hit": 100.0, "time": 1.0, "sets_off": squire_use.sets_off("Leap Slam", {"Attack", "Slam"})}
    assert squire.rotation([slam, wall])["dps"] == pytest.approx((100 + 600) / 2, rel=0.02)  # (100% more when Slammed)
    charge = {**slam, "name": "Shield Charge", "sets_off": squire_use.sets_off("Shield Charge", {"Attack"})}
    assert squire.rotation([charge, wall])["dps"] == pytest.approx((100 + 600) / 2, rel=0.02)


def test_a_frozen_locus_explodes_by_his_glacial_cascade():
    locus = {"name": "Frozen Locus", "time": 1.0, **squire_use.later("Frozen Locus", _sets(Crystal=0.0, Explosion=300.0), {}, 1.0)}
    wave = {"name": "Glacial Cascade", "hit": 20.0, "time": 1.0, **squire_use.later("Glacial Cascade", _sets(Wave=20.0), {}, 1.0),
            "sets_off": squire_use.sets_off("Glacial Cascade", {"Attack"})}
    assert squire.rotation([STRIKE, locus])["dps"] == pytest.approx(50)
    assert squire.rotation([wave, locus])["dps"] == pytest.approx((5 * 20 + 300) / 2, rel=0.02)


# --- U199: "20% more Damage for each different Skill they have used in the past 8 seconds" ------------------------------
def test_only_skills_he_used_in_the_past_8_seconds_count():
    each = {"each": 20.0}
    alone = squire.rotation([{**STRIKE, **each}])
    assert alone["dps"] == pytest.approx(100) and alone["kinds"] == pytest.approx(1)
    # a second skill he can't use: PoB has 40% more for two, he has 20%
    assert squire.rotation([{**STRIKE, **each}, {**HAMMER, **each}])["dps"] == pytest.approx(100 * 1.2 / 1.4)
    # a Warcry each 16 s counts half of the time
    cry = {"name": "Seismic Cry", "hit": 0.0, "time": 0.01, "cooldown": 16.0, "every": 16.0, **each}
    got = squire.rotation([{**STRIKE, **each}, cry])
    assert got["kinds"] == pytest.approx(1.5, abs=0.06) and got["dps"] == pytest.approx(100 * 1.3 / 1.4, rel=0.02)
    assert squire.rotation([STRIKE, HAMMER])["dps"] == pytest.approx(100)  # (the Keeper's is per socketed skill: unchanged)


# --- U191: what comes after the first hit -------------------------------------------------------------------------------
def _alone(name, sets, types=("Attack", "Melee"), boss=None, stay=1.0, move=1.0, **more):
    first = next((s["AverageDamage"] for s in sets if s["AverageDamage"] > 0), 0.0)
    move = {"name": name, "hit": first, "time": 1.0, "strike": True, "area": True, **squire.parts_of(name, sets),
            **squire_use.later(name, sets, {}, stay, None, move), "sets_off": squire_use.sets_off(name, set(types)), **more}
    return move if boss is None else squire_use.settled([move], squire.rotation, boss)[0]


def test_both_parts_of_one_use_count():
    charge = _alone("Shield Charge", _sets(Area_of_Effect=20.0, Collision=90.0))
    assert squire.rotation([charge])["dps"] == pytest.approx(110)
    slam = _alone("Supercharged Slam", _sets(Impact=100.0, Aftershock=100.0))
    assert squire.rotation([slam])["dps"] == pytest.approx(200 / 2)  # (1 s channel and 1 s end)


# --- A67-647: a use of Shield Charge takes its shortest channel -----------------------------------------------------------
def _charge_sets(**row):
    return [{**s, "Speed": 1.667, **row} for s in _sets(Area_of_Effect=27.7, Collision=208.8)]


def test_a_shield_charge_takes_its_shortest_channel(monkeypatch):
    breaker = [{**s, "Speed": 1.0} for s in _sets(Armour_Breaker=100.0)]
    monkeypatch.setattr(usage, "usage_rules", lambda b: b.rules)
    build = (HisBuild(0).give("Armour Breaker", ["Attack", "Melee", "Area"], breaker)
             .give("Shield Charge", ["Attack", "Melee", "Area", "Channel"], _charge_sets(HitTime=1.3, HitSpeed=1 / 1.3)))
    plain, charge = squire.moves_of(build, 2)
    assert plain["time"] == pytest.approx(1.0) and charge["time"] == pytest.approx(1.3)
    assert squire.rotation([plain, charge])["dps"] == pytest.approx((100 + 236.5) / 2.3, rel=0.02)  # (0.6 s before: 210)
    # what PoB really gives him: a hit x HitSpeed (AUDIT112: 21.3, not 46.2)
    assert charge["counted"] == pytest.approx(27.7 / 1.3)
    assert squire_use.pob_counts("Shield Charge", {"AverageDamage": 27.7, "Speed": 1.667}) == pytest.approx(27.7 * 1.667)
    assert squire_use.pob_counts("Supercharged Slam", {"AverageDamage": 86.0, "Speed": 1.18, "HitSpeed": 1.0}) == pytest.approx(172)
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert '"HitTime", "HitSpeed", "EffectiveMovementSpeedMod", "HeavyStunBuildupAvg" }) do' in text
    assert "HitTime = hit.HitTime, HitSpeed = hit.HitSpeed, HitChance = hit.HitChance," in text
    assert 'HeavyStunBuildupAvg = not effectCarries(effect, "cannot_heavy_stun", set) and hit.HeavyStunBuildupAvg or nil,' in text  # (U192)


# --- A67-648: his Stampede takes what yours takes -------------------------------------------------------------------------
@pytest.mark.parametrize("move", [1.0, 1.3])
def test_his_stampede_takes_as_long_as_yours(monkeypatch, move):
    monkeypatch.setattr(models, "stampede_start_by_move", lambda: True)
    strong = _sets(Footsteps=80.0, Slam=100.0, Explosion=120.0)  # (U422: a use takes less, so a run-up has to bring more)
    counts, _ = models.stampede_counts(strong)
    run = max(models.stampede_radii(strong)[:2])
    whole = 100 + 80 * counts["Footsteps"] + 120 * counts["Explosion"]
    ran = _alone("Stampede", strong, move=move)
    there = models.stampede_use_time(0.6, move, run)
    assert ran["hit"] == pytest.approx(whole) and ran["time"] == pytest.approx(there + run / (models.STAMPEDE_WALK_SPEED * move))
    assert ran["other"][0][1]["time"] == pytest.approx(there) and "run-up" in ran["how"]
    weak = _alone("Stampede", _sets(Footsteps=2.0, Slam=100.0, Explosion=5.0), move=move)
    alone = models.stampede_start() + models.STAMPEDE_SLAM  # (AUDIT112: 1.04 s without a run; U422: 0.675 s since patch 1.0.0)
    assert weak["hit"] == pytest.approx(100) and weak["time"] == pytest.approx(alone / move)
    for m in (ran, weak):  # PoB's attack speed changes nothing of it; the note says how he uses it
        _, (note,), got = squire.rotation_model("Summon Squire", 2, [{**m, "counted": 100.0}])
        assert got["dps"] == pytest.approx(m["hit"] / m["time"], rel=0.02) and f"Stampede: {m['how']}." in note["basis"]
    assert "with a run-up and no walk back: x" in squire.rotation_model("Summon Squire", 2, [{**ran, "counted": 100.0}])[1][0]["basis"]


# --- A67-650: his Duplicity answers the boss's Hits on him ----------------------------------------------------------------
def test_his_duplicity_waits_for_a_hit_on_him(monkeypatch):
    monkeypatch.setattr(usage, "usage_rules", lambda b: b.rules)
    build = (HisBuild(0).give("Backstab", ["Attack", "Melee"], [{**s, "Speed": 1.0} for s in _sets(Strike=100.0)])
             .give("Duplicity", ["Attack", "Melee", "Area", "Channel"], [{**s, "Speed": 1 / 0.59} for s in _sets(Duplicity=300.0)]))
    asked = []
    monkeypatch.setattr(squire_use, "hits_on_him", lambda b, index, active, boss: (asked.append((index, active)), (0.25, "x"))[1])
    moves = squire.moves_of(build, 2)
    got = squire.rotation(moves)
    assert asked == [(2, 3)] and got["uses"]["Duplicity"] <= 0.25  # (at will: one every 0.59 s, AUDIT112)
    assert got["dps"] == pytest.approx((100 + 300) / 5, rel=0.03)  # held 4 s, then one Strike
    _, (note,), _ = squire.rotation_model("Summon Squire", 2, moves)
    timed = squire.rotation([moves[0], {**moves[1], **moves[1]["other"][0][1]}])
    assert timed["uses"]["Duplicity"] == pytest.approx(0.25, rel=0.2) and timed["dps"] > got["dps"]
    assert f"Duplicity used just before each of those Hits: x{timed['dps'] / 100:.3f}." in note["basis"]
    monkeypatch.setattr(squire_use, "hits_on_him", lambda *a: (0.0, "none"))
    moves = squire.moves_of(build, 2)
    assert squire.rotation(moves)["uses"]["Duplicity"] == 0 and "Duplicity (answers a Hit on him" in squire_use.said(
        moves, squire.rotation(moves), squire.rotation, 100.0)
    build.skills.pop("Duplicity")
    monkeypatch.setattr(squire_use, "hits_on_him", lambda *a: pytest.fail("asked without a Duplicity"))
    squire.moves_of(build, 2)


def test_the_hits_on_him_are_read_as_a_minions_deaths_are(monkeypatch):
    from builder.search import bosses

    row = {"minionLife": 5000.0, "minionDefence": {"Armour": 1.0}, "minionMelee": True, "minionRange": 6}
    answers = {"useRates": {"rates": [row]}, "stats": {"enemySkillTime": 2 * bosses.defence_hit_every(bosses.DEFAULT)},
               "getConfig": {"input": {"enemyDistance": 40}}}
    got = {}
    monkeypatch.setattr(models, "boss_hits_landed", lambda *a, **k: (got.update(args=a, **k), (0.3, "how"))[1])
    assert squire_use.hits_on_him(SimpleNamespace(call=lambda name, **k: answers[name]), 2, 1, bosses.DEFAULT) == (0.3, "how")
    assert got["args"][:3] == ({"Armour": 1.0}, 5000.0, {"melee": True, "range": 6}) and got["player"] == 4.0
    assert got["args"][5] == pytest.approx(2.0)  # (the boss Slowed to half its pace)


# --- A67-651: a part that deals no damage is read from the game's own stat ------------------------------------------------
def test_a_part_that_deals_no_damage_isnt_counted(monkeypatch):
    monkeypatch.setattr(usage, "usage_rules", lambda b: b.rules)
    slam = _sets(Rolling_Slam=50.0, First_Slam=100.0, Second_Slam=200.0)
    slam[0]["noDamage"] = True
    field = [{**s, "AreaOfEffectRadius": 60} for s in _sets(Spearfield=80.0, Explosion=100.0)]
    field[0]["noDamage"] = True
    build = (HisBuild(0).give("Rolling Slam", ["Attack", "Melee", "Slam"], slam)
             .give("Spearfield", ["Attack", "Melee"], field)
             .give("Toxic Domain", ["Attack", "Melee"], [{**_sets(Toxic_Domain=70.0)[0], "noDamage": True}]))
    rolling, spears, empty = squire.moves_of(build, 2)
    assert rolling["hit"] == pytest.approx(100) and rolling["counted"] == pytest.approx(50)  # (PoB scores the empty part)
    n = models.hazards_on_boss(SimpleNamespace(name="Spearfield"), {"AreaOfEffectRadius": 60})[0]
    assert spears["hit"] == pytest.approx(100 * n * 0.2) and "80% less" in spears["how"]
    assert empty["hit"] == 0.0 and squire.rotation([empty])["dps"] == 0


def test_controlled_hazard_keeps_his_spears_from_going_off_early():
    # (A67-658) after 3 s there is no "80% less in the first 0.5 seconds", but the boss may have left; Delayed Reaction's go off
    # "immediately after creation" where the boss stands on them, as your own field is read (models.delayed_reaction_plan)
    sets = [{**s, "AreaOfEffectRadius": 60} for s in _sets(Spearfield=80.0, Explosion=100.0)]
    plain, held, slow = (squire_use.later("Spearfield", sets, {}, 0.9, gems=g)
                         for g in (set(), {"Controlled Hazard"}, {"Delayed Reaction"}))
    assert held["hit"] == pytest.approx(plain["hit"] / 0.2 * 0.9 ** 3) and "3 s later" in held["how"] and "73%" in held["how"]
    assert slow["hit"] == plain["hit"] and "later ones aren't counted" in slow["how"]
    text = ROOT / "data" / "pob-data-1_0" / "game-27643583" / "Data" / "Skills" / "sup_dex.lua"
    if text.is_file():
        assert '"hazards_cant_trigger_x_seconds_after_creation", 3 }' in text.read_text(encoding="utf-8")


def test_shield_charge_and_stampede_say_nothing_of_a_boss_who_is_out_of_reach():
    assert squire_use.stampede(_sets(Footsteps=10.0)) == {} and squire_use.later("Shield Charge", _sets(Collision=5.0), {}, 1.0) == {}


def test_earthquakes_aftershocks_come_from_its_patches():
    quake = _alone("Earthquake", _sets(Impact=100.0, Aftershock=600.0))
    assert squire.rotation([quake])["dps"] == pytest.approx(700, rel=0.02)  # (one a second: 4 patches up, 6 allowed)
    gone = _alone("Earthquake", _sets(Impact=100.0, Aftershock=600.0), stay=0.9)
    assert squire.rotation([gone])["dps"] == pytest.approx(100 + 600 * 0.9 ** 4, rel=0.02)
    fast = squire.rotation([{**quake, "time": 0.25}])
    assert fast["dps"] == pytest.approx(400 + 600 * 6 / 4, rel=0.03)  # (6 patches / 4 s, however fast he slams)


def test_his_shocked_boss_feeds_the_strike_that_consumes_it():
    siphon = _sets(Dash=100.0, Shockwave=700.0)
    assert squire.rotation([_alone("Siphoning Strike", siphon, boss={})])["dps"] == pytest.approx(100)
    # one use a second, and a Consumed Shock can't come back for a second: every second use finds one
    always = squire.rotation([_alone("Siphoning Strike", siphon, boss={"Shock": (1.0, 1e9)})])
    assert 100 + 700 / 2 <= always["dps"] * 1.02 and always["dps"] <= 800
    primal = _sets(Normal_Strikes=100.0, Spirits=50.0, Final_Strike=300.0)
    plain, up = (squire.rotation([_alone("Primal Strikes", primal, boss=b)])["dps"] for b in ({}, {"Shock": (0.5, 0.0)}))
    assert plain == pytest.approx(500 / 3, rel=0.02) and up > plain


def test_his_own_shocks_count_too():
    siphon = _alone("Siphoning Strike", _sets(Dash=100.0, Shockwave=700.0))
    spark = {**STRIKE, "puts": {"Shock": 0.5}}
    got = squire.rotation(squire_use.settled([siphon, spark], squire.rotation, {}))
    assert got["later"]["Siphoning Strike"] > 0


def test_a_detonator_or_a_warcry_in_his_gem_sets_off_what_he_left():
    stab = _alone("Rapid Assault", _sets(Normal_Strikes=10.0, Final_Strike=50.0, Explosion=200.0))
    leap = {"name": "Thunderous Leap", "hit": 100.0, "time": 1.0,
            "sets_off": squire_use.sets_off("Thunderous Leap", {"Detonator", "Slam"})}
    assert squire.rotation([stab])["dps"] == pytest.approx(100)
    assert squire.rotation([stab, leap])["dps"] == pytest.approx((100 + 100 + 200) / 2, rel=0.02)
    spike = _alone("Earthshatter", _sets(Slam=100.0, Explosion=300.0), types=("Attack", "Slam"))
    cry = {"name": "Seismic Cry", "hit": 0.0, "time": 1.0, "every": 8.0, "sets_off": squire_use.sets_off("Seismic Cry", {"Warcry"})}
    got = squire.rotation([spike, cry])
    assert squire.rotation([spike])["dps"] == pytest.approx(100)
    assert got["later"]["Seismic Cry"] == pytest.approx(got["uses"]["Seismic Cry"] * 6 * 300, rel=0.05)  # (6 pillars at most)


def test_a_second_final_strike_counts_only_where_it_lowers_him():
    strong = _alone("Ice Strike", _sets(Normal_Strikes=10.0, Third_Strike=100.0), twice=True)
    weak = _alone("Ice Strike", _sets(Normal_Strikes=100.0, Third_Strike=10.0), twice=True)
    for move in (strong, weak):
        _, (note,), got = squire.rotation_model("Summon Squire", 2, [{**move, "counted": 50.0}])
        once, twice = (squire.rotation(ms)["dps"] for ms in squire_use.ways([move]))
        assert once != pytest.approx(twice) and got["dps"] == pytest.approx(min(once, twice))
        assert "once or twice in succession" in note["basis"]


# --- all of it from the bridge's answer ----------------------------------------------------------------------------------
class HisBuild:
    """A Squire with `skills` ({name: (types, sets)}) in group 2."""

    def __init__(self, more=20):
        self.skills, self.more, self.rules = {}, more, {}
        gems = {}
        self.ctx = SimpleNamespace(gems=gems, any_gems=gems, request=None)

    def give(self, name, types, sets, **stats):
        self.skills[name] = (types, sets)
        self.ctx.gems[name] = {"skillTypes": types}
        self.rules[name] = {"usageCondition": bool(stats), "stats": stats}
        return self

    def groups(self):
        return [{"index": 2, "enabled": True, "gems": [{"name": n} for n in ("Summon Squire", *self.skills)]}]

    def call(self, method, **kw):
        if method == "companionSkills":
            return {"more": self.more, "perUse": True, "position": 3, "movement": 1.0, "skills": [
                {"id": n, "name": n, "types": t, "sets": s} for n, (t, s) in self.skills.items()]}
        if method == "activeSkills":
            return {"skills": [{"name": n, "group": 2, "levelStats": {}} for n in self.skills]}
        raise AssertionError(method)


def test_the_bridges_answer_becomes_his_rotation(monkeypatch):
    build = (HisBuild().give("Boneshatter", ["Attack", "Melee", "Area"], _sets(Initial_Strike=100.0, Shockwave=300.0))
             .give("Hammer of the Gods", ["Attack", "Melee", "Slam", "HasUsageCondition"], _sets(Hammer_of_the_Gods=900.0),
                   active_skill_requires_X_glory=20))
    monkeypatch.setattr(squire_use, "boss_state", lambda b: pytest.fail("asked for nothing"))
    monkeypatch.setattr(usage, "usage_rules", lambda b: b.rules)
    moves = squire.moves_of(build, 2, boss=True)
    assert [m.get("blocked") is None for m in moves] == [True, False] and moves[0]["each"] == 20
    got = squire.rotation(moves)
    assert moves[1]["blocked"].startswith("needs 20 Glory, 20 from each of his own Heavy Stuns: none")  # (no buildup in this answer)
    assert got["uses"]["Hammer of the Gods"] == 0 and got["dps"] == pytest.approx(100 * 1.2 / 1.4)
    build.give("Siphoning Strike", ["Attack", "Melee", "Area"], _sets(Dash=100.0, Shockwave=700.0))
    monkeypatch.setattr(squire_use, "boss_state", lambda b: {"Shock": (0.5, 1.0), "whole": 3.0})
    assert squire.rotation(squire.moves_of(build, 2, boss=True))["later"]["Siphoning Strike"] > 0
    assert "Siphoning Strike" not in squire.rotation(squire.moves_of(build, 2))["later"]  # (his uses alone: the boss isn't asked)


def test_a_skill_whose_own_part_deals_nothing_is_never_his_first():
    gems = {"Elemental Sundering": {"skillTypes": ["Attack", "Melee"], "weaponTypes": ["Spear"]},
            "Rapid Assault": {"skillTypes": ["Attack", "Melee"], "weaponTypes": ["Spear"]}, "Summon Squire": {"skillTypes": ["Meta"]}}
    group = {"index": 2, "enabled": True, "gems": [{"name": n, "enabled": True, "support": False, "skillTypes": gems[n]["skillTypes"],
                                                    **({"noDamageFirst": True} if n == "Elemental Sundering" else {})}
                                                   for n in ("Summon Squire", "Elemental Sundering", "Rapid Assault")]}
    assert conditions.companion_firsts([group], gems)[2] == ("Rapid Assault", "Summon Squire")
    bridge = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert 'if name == "base_deal_no_damage" then' in bridge and "perUse = kind.moreStat ~= nil" in bridge
    # (A67-651) both sides read the stat: the engine's order above, the gem's row for the order here, the set's for his damage
    assert 'and effectCarries(effect, "base_deal_no_damage", effect.statSets[1]) or nil,' in bridge
    assert 'noDamage = effectCarries(effect, "base_deal_no_damage", set) or nil,' in bridge


def test_the_games_own_numbers():
    folder = ROOT / "data" / "pob-data-1_0" / "game-27643583" / "Data" / "Skills"
    if not folder.is_dir():
        pytest.skip("no engine data of game 27643583 here")
    text = "".join((folder / f).read_text(encoding="utf-8") for f in ("act_str.lua", "act_dex.lua", "act_int.lua"))

    def entry(skill):
        start = text.index(f'skills["{skill}"] = {{')
        return text[start:text.index("\n}", start)]
    for skill, stat, value in (("EarthquakePlayer", "base_skill_detonation_time", squire_use.FUSE * 1000),
                               ("EarthshatterPlayer", "base_skill_effect_duration", squire_use.SPIKES_LAST * 1000),
                               ("ForgeHammerPlayer", "base_skill_effect_duration", squire_use.HAMMER_LASTS * 1000),
                               ("RapidAssaultPlayer", "base_skill_effect_duration", squire_use.SPEARS_LAST * 1000),
                               ("ShieldWallPlayer", models.SHIELD_WALL_STAT, 100), ("SandblastPlayer", "sand_disk_hit_frequency_ms", 150),
                               ("HammerOfTheGodsPlayer", "skill_unscalable_fall_time_ms", squire_use.HAMMER_FALLS * 1000),
                               ("AncestralCryPlayer", "base_skill_effect_duration", squire_use.CRY_LASTS * 1000),
                               ("ShieldChargePlayer", "base_minimum_channel_time_ms", 1300), ("SpearfieldPlayer", squire_use.EARLY_STAT, -80),
                               ("BonespearFieldPlayer", squire_use.EARLY_STAT, -80)):
        assert f'"{stat}", {value:g}' in entry(skill), (skill, stat)
    for skill in ("ElementalSunderingPlayer", "FrozenLocusPlayer", "RollingSlamPlayer", "SpearfieldPlayer", "BonespearFieldPlayer"):
        first = entry(skill).split("statSets = {", 1)[1].split("[2] = {\n\t\t\tlabel", 1)[0]
        assert '"base_deal_no_damage"' in first, skill
    assert "base_deal_no_damage" not in entry("MoltenForgeFallPlayer")  # (his Molten Forge is its Forge Slam)


# --- U188: Ignite, Chill and Shock on his Bell ---------------------------------------------------------------------------
def test_ailments_on_his_bell_add_their_element():
    assert squire_use.bell_extra({"gained": 190.0}, 100.0) == pytest.approx({"Fire": 30.0, "Cold": 30.0, "Lightning": 30.0})
    assert squire_use.bell_extra({}, 100.0) == {}
    hit = {"ShockChancePerHit": 2.0, "IgniteChancePerHit": 0.0, "EnemyAilmentThreshold": 65000.0}
    assert squire_use.bell_puts(hit, 6500.0) == pytest.approx({"Lightning": 0.2})  # (a tenth of the threshold: ten times the chance)
    assert squire_use.bell_puts(hit, 100.0) == {"Lightning": 1.0} and squire_use.bell_puts(hit, 0.0) == {}
    spin = {**STRIKE, "name": "Whirling Assault", "hits": squire.HITS_A_USE["Whirling Assault"]}
    wave = {"hit": 60.0, "every": 0.3, "limit": 10, "lasts": 6.0, "allowed": 3, "ramp": 0.0}
    bell = {"name": "Tempest Bell", "hit": 250.0, "time": 0.5, "combo": 4.0, "area": True, "wave": wave}
    lit = {**bell, "wave": {**wave, "extra": {"Lightning": 18.0}}}
    plain, never = squire.rotation([spin, bell]), squire.rotation([spin, lit])
    shocks = squire.rotation([{**spin, "bell_puts": {"Lightning": 1.0}}, lit])
    assert never["dps"] == pytest.approx(plain["dps"]) and never["lit"] == 0
    # (each Bell's first shockwave comes before a Shock is on it)
    assert 9 < shocks["lit"] < 18 and shocks["dps"] == pytest.approx(plain["dps"] + shocks["waves"] * shocks["lit"], rel=1e-6)


# --- U200: flat damage on Spectres and tamed beasts (1.0.0) --------------------------------------------------------------
def test_the_bridge_gives_spectres_and_tamed_beasts_their_flat_damage():
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert "function bridge.addedDamage10(activeSkill)" in text and "\t\tbridge.addedDamage10(activeSkill)" in text
    pob = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Modules" / "CalcActiveSkill.lua"
    if pob.is_file():  # (PoB still leaves the two out: with a line of its own they would have it twice)
        line = next(x for x in pob.read_text(encoding="utf-8").splitlines() if '"AddedDamage", "MORE"' in x)
        assert 'skillNameList = { "Spectre", "Companion" }' in line and "neg = true" in line
    data = ROOT / "data" / "pob-data-1_0" / "game-27643583" / "Data" / "Spectres.lua"
    if data.is_file():  # (the patch notes' own two examples: +100% and +363%)
        rows = data.read_text(encoding="utf-8")
        for name, damage in (("Quadrilla", "2"), ("Mighty Silverfist", "4.63")):
            at = rows.index(f'name = "{name}",')
            assert f"\tdamage = {damage}," in rows[at:at + 1500], name


# --- U121: Glacial Bolt's crystals explode 50% wider when a Freeze consumer shatters them --------------------------------
# (A67-649) by the game's type, SkillConsumesFreeze: Gelid Palm and Embrace The Fall "destroy" crystals, so for them it is a row
CONSUMERS = "Freeze consumers"  # (Assumptions.crystal_breakers' name for conditions.side_consumes)


@pytest.mark.parametrize("extra, breakers, share, row", [
    (["Glacial Cascade"], None, 1.0, ""), (["Fragmentation Rounds"], None, 1.0, ""), ([], None, 0.0, ""),
    (["Gelid Palm"], None, 0.0, "Gelid Palm"), (["Embrace The Fall", "Glacial Cascade"], None, 0.0, "Embrace The Fall"),
    (["Glacial Cascade", "Vruun's Aftermath"], None, 0.0, ""),
    (["Snap"], [(CONSUMERS, 1.0, 0.5, False)], 1.0, ""), (["Gelid Palm"], [("Gelid Palm", 1.0, 0.5, False)], 0.0, "Gelid Palm"),
    (["Snap", "Gelid Palm"], [(CONSUMERS, 1.0, 0.5, False), ("Gelid Palm", 1.0, 1.5, False)], 0.25, "Gelid Palm"),
    (["Gelid Palm"], [("Gelid Palm", 1.0, 0.0, False)], 0.0, "")])
def test_glacial_bolts_shattered_crystals_reach_further(monkeypatch, extra, breakers, share, row):
    from builder.search import bosses

    asked, wide = [], share > 0
    monkeypatch.setattr(bosses, "stay_share", lambda stats, radius, seconds, *a, **k: (asked.append(radius), (0.5, "half"))[1])
    answers = {"activeSkills": {"skills": [{"name": "Glacial Bolt", "group": 2, "levelStats": {
                   "wall_maximum_length": 63, models.CRYSTAL_SHATTER_AREA_STAT: 50}}]},
               "setRates": {"sets": [{"label": "Wall", "AreaOfEffectRadius": 18, "Duration": 8}]}, "useRates": {"rates": [{"speed": 1.0}]}}
    build = SimpleNamespace(call=lambda name, **k: answers[name], groups=lambda: [
        {"index": 2, "gems": [{"name": "Glacial Bolt"}]}, {"index": 3, "gems": [{"name": n} for n in extra]}])
    count, how = assumptions.crystal_explosion_count(build, "Glacial Bolt", 2, 1, breakers)
    assert count > 0 and asked[0] == pytest.approx(1.8 * (1 + 0.5 * share) ** 0.5) and ("50% more area" in how) == wide
    assert (f"on {share:.0%} of the breaks" in how) == (0 < share < 1)
    assert (f"; if {row} Shatters them too (UNVERIFIED" in how) if row else "UNVERIFIED" not in how
    assert len(asked) == 1 + bool(row) and asked[-1] == pytest.approx(1.8 * (1.5 ** 0.5 if row or wide else 1.0))


def test_the_types_of_the_crystal_breakers_are_the_games():
    folder = ROOT / "data" / "pob-data-1_0" / "game-27643583" / "Data" / "Skills"
    if not folder.is_dir():
        pytest.skip("no engine data of game 27643583 here")
    text = "".join((folder / f).read_text(encoding="utf-8") for f in ("act_str.lua", "act_int.lua", "other.lua"))
    for name, skill in (("Fragmentation Rounds", "FragmentationRoundsPlayer"), ("Glacial Cascade", "GlacialCascadePlayer"),
                        ("Gelid Palm", "GelidPalmPlayer"), ("Embrace The Fall", "NightfallEmbraceTheFallPlayer")):
        start = text.index(f'skills["{skill}"] = {{')
        entry = text[start:text.index("\n}", start)]
        assert ("SkillType.SkillConsumesFreeze" in entry) == (name in models.ICE_SHATTERERS), name
        assert "destroy_frost_wall_segment_on_hit" in entry and name in models.ICE_BREAKERS


# --- U203 (A67-646): one Consumed Parried makes one Explosion, whatever the ancestral spirits repeat -----------------------
def test_a_consumed_parried_makes_one_explosion_as_the_main_skill():
    sets = [{"label": "Strike", "TotalDPS": 200.0}, {"label": "Explosion", "TotalDPS": 800.0}]  # (both doubled by the spirits)
    main = models.Skill("Gladiator's Prowess", 1, attack=True)
    each, _ = models.shock_set_model(main, "Strike", sets, 0.25, "plan")
    once, (note,) = models.shock_set_model(main, "Strike", sets, 0.25, "plan", echo=2.0)
    value = lambda mods: next(m["value"] for m in mods if m["name"] == "DPS")
    assert value(each) == pytest.approx(100 * (400 / 200 - 1)) and value(once) == pytest.approx(100 * (300 / 200 - 1))
    assert "if each spirit made its own, UNVERIFIED: 400 DPS" in note["basis"]
    # Bloodied Blade: "expending a Frenzy Charge to use this Skill causes the explosion from every target Hit", the spirits' too
    blade = models.Skill("Bloodied Blade", 1, attack=True)
    sets = [{"label": "Strikes", "TotalDPS": 200.0}, {"label": "Explosion", "TotalDPS": 800.0}]
    spent, _ = models.shock_set_model(blade, "Strikes", sets, 0.625, "plan", echo=2.0, eaten=0.125)
    assert value(spent) == pytest.approx(100 * ((200 + 800 * 0.5 + 400 * 0.125) / 200 - 1))
    # what a Parry is worth to it, weighed the same way
    assert models.parried_payoff("Bloodied Blade", sets, 2.0) == pytest.approx(2.0) and models.parried_payoff("Bloodied Blade", sets) == 4.0
    # a skill that needs a Shock isn't touched (the spirits don't repeat Siphoning Strike at all: CannotSpiritStrike)
    shock = [{"label": "Dash", "TotalDPS": 100.0}, {"label": "Shockwave", "TotalDPS": 300.0}]
    siphon = models.Skill("Siphoning Strike", 1, attack=True)
    assert models.shock_set_model(siphon, "Dash", shock, 0.5, "x", echo=2.0) == models.shock_set_model(siphon, "Dash", shock, 0.5, "x")


def test_a_consumed_parried_makes_one_explosion_beside_the_main_skill():
    added, note = mechr1.side_explosion_note([("Engage (group 3)", 0.2, 500.0, 1.8), ("Bloodied Blade (group 4)", 0.1, 100.0)])
    assert added == pytest.approx(110) and note["basis"].count("if each spirit made its own, UNVERIFIED, x1.80") == 1
    text = (ROOT / "builder" / "search" / "assumptions.py").read_text(encoding="utf-8")
    assert "spc_echo = missing10.spirits_held(self.mods, spc_name, spc_i)" in text


def test_what_a_use_sends_out_goes_out_once():
    def row(label, hit, bleed=0.0):
        return {"label": label, "Speed": 1.0, "TotalDPS": hit, "BleedDPS": bleed}
    sets = [row("Strike", 200.0), row("Shockwave", 100.0), row("Blood Wave", 160.0, 30.0), row("Sand Disk", 40.0)]  # (x2 with spirits)
    shares, path = {"plain": 0.25, "blood": 0.5, "sand": 0.25}, ({"Sand Disk": 4}, "HOW")
    value = lambda mods, name="DPS": next(m["value"] for m in mods if m["name"] == name)
    each, (told,) = mechr1.stance_variant_model("Sword Slash", "Strike", sets, shares, path=path)
    once, (note,) = mechr1.stance_variant_model("Sword Slash", "Strike", sets, shares, path=path, echo=2.0)
    assert value(each) == pytest.approx(100 * (200 + 0.5 * 160 + 0.25 * 160) / 200 - 100)
    assert value(once) == pytest.approx(100 * (200 + 0.5 * 80 + 0.25 * 80) / 200 - 100)
    total = (200 + 80 + 40 + 15) / 200
    assert f"if each sent its own, UNVERIFIED, x{total:.3f} total" in note["basis"] and told["value"].startswith(f"x{total:.3f} total")
    # Perforate's come from "the drill's first Hit", an Echo's too: left as they are, the other reading a row (A67-661, test_train195)
    drill = [row("Strikes", 200.0), row("Drill", 300.0), row("Blood Waves", 100.0), row("Final Strike", 200.0)]
    assert (mechr1.stance_variant_model("Perforate", "Strikes", drill, {"blood": 1.0}, echo=2.0)[0]
            == mechr1.stance_variant_model("Perforate", "Strikes", drill, {"blood": 1.0})[0])
    # beside the main skill: its Ailments are held at your own Hit's already
    side, note = mechr1.side_stance_more("Sword Slash", "Blood Wave", sets, 0.5, 1.0, echo=2.0)
    # (U500: the hits, 160 of the 190, by the DPS MORE; the Bleeding's 30 by its own line, beside it)
    whole = lambda mods: (1 + value(mods) / 100) * (160 + 30 * (1 + value(mods, "AilmentEffect") / 100))
    assert whole(side) == pytest.approx(200 + 0.5 * (80 + 30), abs=0.01) and "x2.00 on the Blood Wave's hits" in note["value"]
    plain, _ = mechr1.side_stance_more("Sword Slash", "Blood Wave", sets, 0.5, 1.0)
    assert whole(plain) == pytest.approx(200 + 0.5 * 190, abs=0.01)


def test_every_spirit_line_is_held():
    from builder.search import missing10, r10_gemr1

    name = "Bloodied Blade"
    boosts = missing10.spirit_mods(name, 50.0, r10_gemr1.ADVANTAGE_ENTRY) + missing10.spirit_mods(name, 20.0, missing10.BOOST_SPIRITS)
    assert missing10.spirits_held(boosts, name, 1) == pytest.approx(1.5 * 1.2)
    slam = [models.raw_mod("Damage", "MORE", 30.0, name, tag=r10_gemr1.ADVANTAGE_ENTRY)]  # (a boosted Slam has no spirits)
    assert missing10.spirits_held(slam, name, 1) == 1.0


# --- U187, U190: what the clips and the game files say ----------------------------------------------------------------
def test_only_his_own_hits_ring_his_bell():
    spin = {**STRIKE, "name": "Whirling Assault", "hits": squire.HITS_A_USE["Whirling Assault"], "counted": 100.0}
    wave = {"hit": 60.0, "every": 0.3, "limit": 10, "lasts": 6.0, "allowed": 3, "ramp": 5.0}
    bell = {"name": "Tempest Bell", "hit": 250.0, "time": 0.5, "combo": 4.0, "area": True, "wave": wave}
    plain, filled = squire.rotation([spin, bell]), squire.rotation([spin, bell], filled=True)
    full = 60.0 * sum(1 + 0.05 * k for k in range(10))  # (one Bell's ten shockwaves)
    alone = squire.rotation([spin, {**bell, "wave": {**wave, "hit": 0.0}}])["dps"]
    assert filled["dps"] == pytest.approx(alone + full * filled["uses"]["Tempest Bell"], rel=1e-6) and filled["dps"] > plain["dps"]
    mods, notes, got = squire.rotation_model("Summon Squire", 1, [spin, bell])
    assert got["dps"] == pytest.approx(plain["dps"]) and f"x{filled['dps'] / 100:.3f} at most" in notes[0]["basis"]
    assert "only his own hits ring his Bell" in notes[0]["basis"] and "no source says" not in notes[0]["basis"]


def test_a_weakness_is_open_by_the_bosss_life():
    share = conditions.open_weakness_share(1 / 1.2)
    xesht, olroth = squire.open_stretches(48.0, share)
    spent = 48.0 / (0.45 / 1.2 + 0.55)  # (seconds for the whole Life outside a Weakness)
    assert xesht[0] == pytest.approx((0.256 * spent, (0.256 + 0.09 / 1.2) * spent))  # (o3aPJFx4dM8: its first piece starts at 74.4%)
    assert [round(b - a, 1) for a, b in xesht] == [3.9, 11.7, 3.9] and [round(b - a, 1) for a, b in olroth] == [7.8, 3.9, 7.8]
    for spans in (xesht, olroth):
        assert sum(b - a for a, b in spans) == pytest.approx(48.0 * share) and spans[-1][1] < 48.0
    texts = ["Eat a Soul when you Hit an enemy with an Open Weakness", "Reveal Weaknesses against Rare and Unique enemies"]
    (speed, more), (note,) = squire.own_souls("Summon Squire", 1, texts, 8.0, 40.0)
    assert more["value"] == pytest.approx(100 * (1 / (0.45 / 1.2 + 0.55) - 1))  # (the fight's real average)
    assert speed["value"] == pytest.approx((31.2 + 35.5) / 2, abs=0.2)  # (38.8 before: 45% of the time, evenly spread)
    assert "not for a time" in note["basis"] and "all the time" not in note["basis"]


# --- U201: a shield skill of his with both hands full --------------------------------------------------------------------
def test_the_bridge_keeps_shield_skills_from_a_two_hander():
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    # (U311 since: a two-hander leaves room for a shield only with Giant's Blood on him, a Quarterstaff never)
    assert 'return (not TWO_HANDS[weapon] or (weapon ~= "Staff" and bridge.squireGiant())) and (not other or other == "Shield")' in text
    # (a gem he can't use is not yours to use either; U865: nor is a second skill of a gem that he takes)
    assert "if kind and (takes(kind, effect) or bridge.gemTaken(activeSkill, " in text


# --- U202: Supercharged Slam in his gem stopped the whole build ----------------------------------------------------------
def test_a_staged_skill_of_his_is_counted_once(monkeypatch):
    build = HisBuild().give("Supercharged Slam", ["Attack", "Melee", "Area", "Slam"], _sets(Impact=100.0, Aftershock=80.0))
    monkeypatch.setattr(usage, "usage_rules", lambda b: b.rules)
    moves = squire.moves_of(build, 2)
    assert moves[0]["counted"] == pytest.approx(200)
    assert squire_use.pob_counts("Supercharged Slam", {"AverageDamage": 86.0166, "Speed": 1.17647}) == pytest.approx(172.033, rel=1e-4)
    assert squire_use.pob_counts("Leap Slam", {"AverageDamage": 100.0, "Speed": 1.5}) == pytest.approx(150)
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert "own.srcInstance = own.srcInstance or { }" in text  # (PoB reads a gem's stage box there: CalcActiveSkill 892)
    assert squire.rotation(moves)["dps"] == pytest.approx(180 / (models.SLAM_MIN + models.SLAM_END))


# --- your Warcries beside a Squire: his row said x0.83, his damage never lost it -----------------------------------------
@pytest.mark.parametrize("free", ["Summon Squire's minions are persistent (they last until killed)", ""])
def test_a_squire_fights_on_while_you_shout(monkeypatch, free):
    from types import SimpleNamespace
    from builder.search import assumptions, conditions, fight_ramp
    cry = SimpleNamespace(name="Infernal Cry", group=2, triggered=False, summon=None)
    main = SimpleNamespace(name="Summon Squire", group=1, triggered=False, by_totem=False, summon={"persistent": True})
    build = SimpleNamespace(ctx=SimpleNamespace(gems={}), objective=None,
                            groups=lambda: [{"index": 2, "enabled": True, "skills": [{"name": "Infernal Cry"}], "gems": []}],
                            call=lambda what, **k: {"rates": [{"index": 2, "active": 1, "name": "Infernal Cry"}]})
    model = SimpleNamespace(build=build, main_free=lambda index, name: free)
    monkeypatch.setattr(assumptions, "gem_of", lambda *a: {"skillTypes": ["Warcry"]})
    monkeypatch.setattr(assumptions, "pressed_group", lambda group, *a: bool(group.get("fullDPS")))
    monkeypatch.setattr(models, "roar", lambda found: (None, False))
    monkeypatch.setattr(models, "press_choices", lambda b: {})
    monkeypatch.setattr(models, "press_action", lambda row: 0.8)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row: (0.2, "its cooldown", 0.0))
    monkeypatch.setattr(fight_ramp, "cry_walked", lambda b, name, uses: (uses, ""))
    mods, notes = assumptions.Assumptions.warcry_presses(model, [cry], main)
    assert mods[0]["scale"] == pytest.approx(-16) and mods[0]["skill"] == "Summon Squire"  # (the ledger still reads your time)
    assert notes[0]["value"] == ("x1" if free else "x0.840")
    assert ("fights on while you shout" in notes[0]["basis"]) is bool(free) and "Infernal Cry 0.200/s" in notes[0]["basis"]
