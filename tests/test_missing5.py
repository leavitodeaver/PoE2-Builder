"""MISSING5: AUDIT112's findings on the missing lanes, A67-596 to A67-602. Pure: the models' own arithmetic, no PoB."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import ROOT, rules10
from builder.preview import stealth
from builder.search import assumptions, conditions, live_stats, missing2, missing3, models, objective, recovery


# --- A67-596: Self Sacrifice's Energy Shield, never more than the build can hold ---------------------------------------
def stats_with(uses=1 / 8, shield=40.0, hit=1500.0, every=2.0, life=5000.0, regen=200.0, **more):
    lost, gained = missing2.sacrifice_flows(uses, life, 20.0, 395.0)
    return {"Life": life, "EnergyShield": shield, "Mana": 500.0, "LifeRegenRecovery": regen, "LifeSacrificed": -lost,
            objective.ES_OFFERED: gained, "_boss": "pinnacle", "enemySkillTime": every,
            **{f"{t}TakenHit": hit for t in objective.RECOVERY_DAMAGE_TYPES}, **more}


def test_a_small_energy_shield_takes_in_only_what_the_hits_take_off_it():
    small = objective.boss_recovery(stats_with())
    assert small["parts"]["EnergyShield"] == pytest.approx(small["hits"] * 40.0)  # (was 493.75: the whole amount)
    large = objective.boss_recovery(stats_with(shield=6000.0))
    assert large["parts"]["EnergyShield"] == pytest.approx(493.75)
    # at one use every 4 s the hits (750 a second) take off less than the 988 handed out
    assert objective.boss_recovery(stats_with(uses=1 / 4, shield=6000.0))["parts"]["EnergyShield"] == pytest.approx(
        large["hits"] * 1500.0)


@pytest.mark.parametrize("more", [{"shield": 0.0}, {"hit": 0.0}])
def test_without_energy_shield_or_without_hits_it_gives_nothing(more):
    stats = stats_with(**more)
    assert "EnergyShield" not in {k for k, v in objective.boss_recovery(stats)["parts"].items() if v}
    assert objective.es_offered_counted(stats) == 0.0


def test_the_builds_other_energy_shield_recovery_fills_the_pool_first():
    alone = objective.es_offered_counted(stats_with(shield=600.0))
    beside = stats_with(shield=600.0, EnergyShieldRegenRecovery=100.0)
    assert objective.es_offered_counted(beside) == pytest.approx(alone - 100.0)
    assert objective.boss_recovery(beside)["parts"]["EnergyShield"] == pytest.approx(alone)  # (both together: the same room)


def test_what_bypasses_energy_shield_leaves_it_no_room():
    through = {f"{t}EnergyShieldBypass": 100.0 for t in objective.RECOVERY_DAMAGE_TYPES}
    assert objective.es_offered_counted(stats_with(shield=6000.0, **through)) == 0.0


def test_life_sacrificed_past_the_life_recovered_is_a_loss():
    even = objective.boss_recovery(stats_with(uses=0.0, regen=0.0))["incoming"]
    paid = objective.boss_recovery(stats_with(uses=1 / 8))  # (-125 against 200 regenerated: the pool still gains 75)
    assert paid["parts"]["Life"] == pytest.approx(75.0) and paid["incoming"] == pytest.approx(even)
    short = objective.boss_recovery(stats_with(uses=1 / 4))  # (-250 against 200: 50 a second were charged nowhere)
    assert short["parts"]["Life"] == 0.0 and short["incoming"] == pytest.approx(even + 50.0)
    costs = objective.boss_recovery(stats_with(uses=0.0, regen=0.0, LifePerSecondCost=300.0, Speed=2.0))
    assert costs["incoming"] == pytest.approx(even)  # (a skill's own cost is the sustain share's, as before)


def test_the_damage_past_energy_shield_reads_the_counted_part_only():
    small, large = stats_with(), stats_with(shield=6000.0)
    bare = {k: v for k, v in small.items() if k != objective.ES_OFFERED}
    spill = recovery.past_energy_shield(small)[1]
    assert spill == pytest.approx(recovery.past_energy_shield(bare)[1] - objective.es_offered_counted(small))
    assert recovery.past_energy_shield(large)[1] == pytest.approx(
        recovery.past_energy_shield({**large, objective.ES_OFFERED: 0.0})[1] - 493.75)


# --- A67-602: Rage that comes in slow gains piles up -------------------------------------------------------------------
def stepped(gain, gap, rate, most=30.0, pause=4.0, dt=0.005, rounds=60):
    """The same thing stepped in time: the average Rage over the last gap."""
    rage = area = 0.0
    for _ in range(rounds):
        rage, area = min(most, rage + gain), 0.0
        for i in range(int(round(gap / dt))):
            if i * dt >= pause:
                rage = max(0.0, rage - rate * dt)
            area += rage * dt
    return area / gap


@pytest.mark.parametrize("gain, gap, rate", [(10, 5, 5.0), (5, 8, 5.0), (20, 6, 5.0), (10, 5, 0.45), (5, 8, 0.45),
                                             (20, 6, 3.7), (10, 8, 3.7), (40, 9, 5.0), (40, 12, 5.0), (10, 5, 0.0)])
def test_slow_rage_gains_hold_what_the_stepped_fight_holds(gain, gap, rate):
    held, top, climb, single = conditions.slow_gains(gain, gap, 4.0, rate, 30.0)
    assert held == pytest.approx(stepped(gain, gap, rate), abs=0.1)
    assert single == pytest.approx(stepped(gain, gap, rate, rounds=1), abs=0.1) and held >= single - 1e-9
    assert (climb > 0) == (gain > rate * (gap - 4.0)) and top == (30.0 if climb > 0 else min(gain, 30.0))


def test_a_spender_runs_the_piled_up_rage_down_until_the_next_gain():
    # 24 Rage every 8 s, 2 a second spent: net 8 a gap, 1.8 of it lost: full after each gain, 14 or so before the next
    held, _, climb, single = conditions.slow_gains(8.0, 8.0, 4.0, 0.45, 30.0, spent=2.0)
    rage = area = 0.0
    for _ in range(60):
        rage, area = min(30.0, rage + 24.0), 0.0
        for i in range(1600):
            rage = max(0.0, rage - (2.0 + (0.45 if i * 0.005 >= 4 else 0.0)) * 0.005)
            area += rage * 0.005
    assert held == pytest.approx(area / 8, abs=0.1) and held > single and climb > 0


def test_the_roars_and_the_companions_own_averages_pile_up_too():
    assert models.rage_average(10, 30, 5.0) == pytest.approx(stepped(10, 5, 5.0), abs=0.1)  # (was 9.5)
    assert models.rage_average(10, 30, 8.0) == pytest.approx(stepped(10, 8, 5.0), abs=0.1)  # (all lost: one roar)
    # a Companion's 5 Rage every 4.8 s: 1 a gap stays, not 5: 144 s to fill, not 29
    held, how = models.companion_rage(5.0, 1 / 4.8, 60.0)
    assert "in 144.0 s" in how or held == pytest.approx(5 * 4 / 4.8, abs=2.5)
    assert held < models.companion_rage(5.0, 1 / 4.0, 60.0)[0]
    assert models.companion_rage(5.0, 1 / 4.8, None)[0] == pytest.approx(stepped(5, 4.8, 5.0, rounds=80), abs=0.1)


def warcry(gain=10.0, gap=5.0, **more):
    return {"Speed": 2.0, "HitChance": 100, "MaximumRage": 30, "_main_types": set(),
            "_raging_cry": [("Seismic Cry", 1 / gap, gain, "a Warcry")], **more}


def test_ten_rage_every_five_seconds_fills_up():
    held, how = conditions.rage_held([], warcry())[:2]
    assert held > 29 and "piles up to 30" in how and "one gain at a time: 10.0" in how  # (was 10.0)
    slow = conditions.rage_held([], warcry(gain=10.0, gap=8.0, enemySkillTime=4.0))  # (the gap loses the whole gain)
    assert slow[0] == pytest.approx(6.7, abs=0.05) and "piles up" not in slow[1]


def test_the_climb_to_it_takes_time_and_never_reads_below_one_gain():
    full = conditions.rage_held([], warcry(enemySkillTime=4.0))[0]
    long = conditions.rage_held([], warcry(enemySkillTime=4.0, _fight_on=600.0))[0]
    short = conditions.rage_held([], warcry(enemySkillTime=4.0, _fight_on=20.0))[0]
    instant = conditions.rage_held([], warcry(enemySkillTime=4.0, _fight_on=0.5))[0]
    single = conditions.slow_gains(10.0, 5.0, 4.0, 3.7, 30.0)[3]
    assert full > long > short >= instant >= single - 0.05


def test_what_reads_the_gain_as_a_climb_takes_what_the_gaps_leave():
    stats = warcry(enemySkillTime=4.0)
    conditions.rage_held([], stats)
    net, most, held = stats[conditions.RAGE_NET_KEY]
    assert 0 < net < 10 / 5 and most == 30 and held > 29
    wasted, events, _ = stats["_rage_at_max"]  # (Glory from Rage gained at the maximum; was 0)
    assert wasted == pytest.approx(net) and events == pytest.approx(1 / 5)
    # a build that loses all Rage at the maximum climbs to it and drops back; before, it was read as never reaching it
    reset = warcry(enemySkillTime=4.0)
    half = conditions.rage_held(["Lose all Rage on reaching Maximum Rage"], reset)
    assert half[0] == pytest.approx(15.0) and reset["_rage_max_reaches"][0] == pytest.approx(net / 30)


def test_a_build_that_loses_all_rage_on_a_shift_holds_no_less_than_before():
    line = "10% increased Damage"
    before = conditions.rage_on_shift(10.0, 2.0, 1 / 5)
    stats = warcry(_blood_rage_uses=(1 / 5, "a use every 5 s"))
    held = conditions.rage_held([line], stats)[0]
    assert held >= before[0] - 0.05 and stats["_blood_rage"][0] >= before[1] * 5 - 0.05


def test_at_maximum_rage_lines_get_the_pauses_share_of_the_fight():
    found = conditions.rage_held(["10% increased Attack Speed while at Maximum Rage"],
                                 warcry(gap=8.0, gain=25.0, enemySkillTime=4.0))
    assert found[0] == 30 and found[2] == pytest.approx(4.0 / 8.0) and 20 <= found[3] < 30  # (was: under it all fight)


# --- A67-601: Inner Rage's Rage and the Darkness it is made from share one space ----------------------------------------
@pytest.mark.parametrize("steady, entry, cycle, rage, dark", [(3, 10, 3, 25.5, 19), (3, 10, 5, 22.3, 25), (3, 10, 8, 16.0, 30),
                                                             (0, 10, 5, 29.5, 10)])
def test_inner_rages_rage_arrives_with_the_darkness_spent(steady, entry, cycle, rage, dark):
    """The audit's stepped numbers. Read as a steady flow, it left the Ambush every 8 s 10 Darkness of its 30."""
    held, found = missing3.ambush_space(steady, entry, cycle)
    assert held == pytest.approx(rage, abs=0.3) and found == pytest.approx(dark, abs=0.05)
    # (its Rage alone never takes the Darkness of the Ambush that makes it; other Rage does, sooner beside it)
    build = SimpleNamespace(rage_net=None)
    assert stealth.darkness_beside_rage(build, dark, steady * cycle, entry, cycle, 30, 1.0) == (dark, "")
    build.rage_net = (2.0, 30.0, 30.0)
    beside = stealth.darkness_beside_rage(build, dark, steady * cycle, entry, cycle, 30, 1.0)[0]
    assert entry - 0.05 <= beside <= stealth.darkness_beside_rage(build, dark, steady * cycle, entry, cycle, 30)[0] + 0.05


def test_the_rage_reading_uses_that_space_once_and_hands_on_the_other_rage_alone():
    stats = {"Speed": 2.0, "HitChance": 100, "MaximumRage": 30, "_main_types": set(), "enemySkillTime": 4.0,
             "_inner_rage": [("Main", 1 / 8, 30.0, "test")], "_inner_rage_space": (3.0, 10.0, 30.0, 1.0),
             conditions.RAGE_DARKNESS_KEY: (34 / 8, 8.0, 30, "the row")}
    held, basis = conditions.rage_held([], stats)[:2]
    assert held == pytest.approx(16.0, abs=0.3) and "pushes Rage out" in basis and "share one space" not in basis
    assert stats[conditions.RAGE_NET_KEY] is None  # (no other Rage: nothing for the Ambush model to take off)
    both = {**stats, conditions.RAGE_REGEN_FIELD: 2.0}
    more = conditions.rage_held([], both)[0]
    assert held < more <= 30 and both[conditions.RAGE_NET_KEY] == (2.0, 30.0, 30.0)  # (the regeneration's own)
    assert missing3.inner_rage_pct(["Boneshatter"]) == 0.0


# --- A67-600: a side Shard of Winter shares the build's Cold Infusions with the main skill -------------------------------
SHARD = "Shard of Winter"


def shard_build(monkeypatch, main="Lightning Arrow", supply=0.2, press=0.1):
    """(Ice Fragments' DPS left of PoB's 600, how) for a side Shard pressed 2.5 x `press` a second."""
    rows = {1: {"index": 2, "name": SHARD, "speed": 2.5, "duration": 1.3, "TotalDPS": 1000.0},
            2: {"index": 2, "name": "Ice Fragments", "speed": 1.2, "TotalDPS": 600.0}}
    side = {"index": 2, "enabled": True, "main": False, "fullDPS": True, "gems": [{"name": SHARD, "enabled": True}],
            "skills": [{"name": SHARD}, {"name": "Ice Fragments"}]}
    own = {"index": 1, "enabled": True, "main": True, "fullDPS": True, "gems": [{"name": main, "enabled": True}],
           "skills": [{"name": main}]}

    def call(name, **kw):
        return {"useRates": lambda: {"rates": [rows[(kw.get("actives") or [1])[0]]]},
                "setRates": lambda: {"sets": [{"label": "Ice Fragments", "ProjectileCount": 5, "AreaOfEffectRadius": 18}]},
                "groups": lambda: {"groups": [own, side]}, "stats": lambda: {"Speed": 1.0},
                "sourceLines": lambda: {"lines": []}, "activeSkills": lambda: {"skills": []}}[name]()
    hook = assumptions.Assumptions.__new__(assumptions.Assumptions)
    hook.build = SimpleNamespace(call=call, groups=lambda: [own, side], ctx=SimpleNamespace(request=None, gems={}, any_gems={}))
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(assumptions.Assumptions, "main_skill", lambda self: main)
    monkeypatch.setattr(assumptions, "main_use_cut", lambda *a, **k: 1.0)
    monkeypatch.setattr(models, "ailment_up_of", lambda build: ({}, ""))
    monkeypatch.setattr(models, "own_infusion_keep", lambda build, skill: 0.0)
    monkeypatch.setattr(assumptions, "infusion_keep", lambda *a, **k: (0.0, ""))
    monkeypatch.setattr(conditions.Conditions, "_group_uses", lambda self, groups, names, rows=None: {SHARD: 0.25})
    monkeypatch.setattr(conditions.Conditions, "_infusion_supply", lambda self, lines, bomb=False, elements=None: (
        {"Fire": 0.0, "Cold": supply, "Lightning": 0.0, "Any": 0.0}, ["a Remnant"]))
    cuts, parts = {}, []
    hook.shard_fragment_cut(side, SHARD, {SHARD: press}, cuts, parts)
    return 600 - cuts.get("Ice Fragments", 0.0), parts[0]


def test_a_side_shard_gets_what_the_main_skill_leaves(monkeypatch):
    alone, how = shard_build(monkeypatch)  # (0.25 presses a second, 0.2 Cold Infusions)
    assert 0 < alone <= 500 * 0.2 + 1e-6 and "0.25 impacts/s" in how
    # Ice Nova eats a Cold Infusion each second: a fifth of them reach the Shard
    shared, how = shard_build(monkeypatch, main="Ice Nova")
    assert 0 < shared < 0.5 * alone and "shared with Ice Nova" in how
    assert shard_build(monkeypatch, supply=0.0)[0] == pytest.approx(0.0)


def test_a_side_shards_hover_passes_while_you_do_other_things():
    assert missing3.side_impacts(0.25, 1.3) == 0.25
    assert missing3.side_impacts(5.0, 1.3) == pytest.approx(1 / 1.7)  # (pressed nonstop: a cast, its hover, one impact)
    uses = {SHARD: 0.25, "Comet": 0.5}
    missing3.shard_uses(uses, "Comet", lambda skill: 0.0)
    assert uses == {SHARD: 0.25, "Comet": 0.5}
    uses = {SHARD: 2.5}
    missing3.shard_uses(uses, SHARD, lambda skill: 2.0)
    assert uses[SHARD] == pytest.approx(1 / 2.4)


# --- A67-598: three skills scored on a part that deals nothing ----------------------------------------------------------
@pytest.mark.parametrize("name, labels", [("Fungal Terrain", ["Mushroom", "Explosion"]),
                                          ("Volatile Dead", ["Volatile Dead", "Explosion", "Core"]),
                                          ("Bitter Dead", ["Bitter Dead", "Explosion", "Core", "Rune"])])
def test_a_first_part_without_damage_is_not_the_scored_one(monkeypatch, name, labels):
    monkeypatch.setattr(models, "SIDE_DAMAGE_SET", True)
    skill = {"name": name, "statSets": labels, "noDamageSets": [], "statSet": 1}
    assert missing2.zero_sets(skill) == {1}
    # (the cores' "as though dealing" damage is no hit: PoB gives that part 0, bridge.setNoHitDamage)
    rates = [{"label": x, "TotalDPS": 700.0 if x == "Explosion" else 0.0} for x in labels]
    put = []
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.extra_groups = {}
    a.build = SimpleNamespace(
        groups=lambda: [{"index": 2, "main": False, "enabled": True, "mainActiveSkill": 1, "skills": [skill]}],
        call=lambda *_a, **_k: {"sets": rates}, set_group=lambda **kw: put.append(kw))
    assert a.damage_sets() and put == [{"index": 2, "statSet": 2}] and a.damage_set_notes[0]["value"] == "Explosion"


@pytest.mark.parametrize("game", ["27491293", "27643583"])
@pytest.mark.parametrize("skill", ["FungalTerrainPlayer", "VolatileDeadPlayer", "BitterDeadPlayer"])
def test_their_first_part_has_no_damage_and_no_mark(monkeypatch, game, skill):
    folder = next((q for q in sorted((ROOT / "data").glob(f"*{game}"))
                   if (q / "tables" / "GrantedEffectStatSets.json").is_file()), None)
    if folder is None:
        pytest.skip(f"no export of game {game} here")
    monkeypatch.setattr(live_stats, "_folder", lambda: str(folder))
    first = live_stats._constants(live_stats._folder(), skill)
    assert first is not None and "base_deal_no_damage" not in first
    assert not [s for s in first if "_base_" in s and s.endswith("_damage")]


# --- A67-597: the permanent minions an item or a passive grants ----------------------------------------------------------
MINION = ["Persistent", "CreatesMinion", "Minion"]
TYPES = {"Skeletal Warrior": MINION, "Wolf Pack": MINION, "Raging Spirits": [*MINION, "Duration"],
         "Ravenous Swarm": [*MINION, "Duration"], "Summon Infernal Hound": MINION, "Rhoa Mount": MINION,
         "Kelari, the Tainted Sands": MINION, "Spirit Vessel": [*MINION, "Meta"], "Raise Husk": ["CreatesMinion", "Triggered"],
         "Lightning Bolt": ["Spell"], "Herald of Ash": ["Persistent"]}


def minion_ctx(*socketable):
    gems = {name: {"skillTypes": types} for name, types in TYPES.items()}
    return SimpleNamespace(gems={n: gems[n] for n in socketable}, any_gems=gems, request=None)


def granted(index, name, item=True, **more):
    return {"index": index, "main": False, "fromItem": item, "enabled": True, "fullDPS": False,
            "gems": [{"name": name, "enabled": True, "support": False}], **more}


def test_the_rule_reads_the_skills_own_types():
    ctx = minion_ctx()
    taken = {name for name in TYPES if missing2.granted_minions(granted(2, name), ctx)}
    assert taken == {"Skeletal Warrior", "Wolf Pack", "Raging Spirits", "Ravenous Swarm", "Summon Infernal Hound",
                     "Rhoa Mount"}  # (the djinns' Commands have a model of their own; a meta and a triggered skill wait)
    assert not missing2.granted_minions(granted(2, "Skeletal Warrior"))  # (no types to read: the named packs alone)
    assert missing2.granted_minions(granted(2, "Werewolf Pack"))


def test_the_games_own_types_take_the_same_skills():
    from builder.data import GameData

    gems = {}
    for gem in GameData().gems:
        gems.setdefault(gem["name"], gem)
    ctx = SimpleNamespace(gems={}, any_gems=gems)
    if "Skeletal Warrior" not in gems:
        pytest.skip("no gem data here")
    for name in ("Skeletal Warrior", "Wolf Pack", "Raging Spirits", "Ravenous Swarm", "Cackling Companions",
                 "Azmerian Swarms", "Azmerian Wolf", "Manifest Weapon", "Summon Infernal Hound", "Supporting Fire",
                 "Wild Protector", "Kelari's Malediction"):
        assert missing2.granted_minions(granted(2, name), ctx), name
    for name in ("Spirit Vessel", "Raise Husk", "Ancestral Spirits", *models.DJINNS.values()):
        assert not missing2.granted_minions(granted(2, name), ctx), name


def test_a_group_joins_only_with_a_monster_and_not_beside_its_own_copy():
    ctx = minion_ctx("Wolf Pack")
    rows = [{"name": "Skeletal Warrior Minion", "group": 2, "summon": {"limit": 2}}, {"name": "Beetle Swarm", "group": 3},
            {"name": "Wolf Pack", "group": 4, "summon": {"limit": 1}}, {"name": "Wolf Pack", "group": 5, "summon": {"limit": 1}}]
    groups = [granted(1, "Boneshatter", item=False, main=True), granted(2, "Skeletal Warrior"), granted(3, "Ravenous Swarm"),
              granted(4, "Wolf Pack"), granted(5, "Wolf Pack", item=False)]
    assert missing2.granted_minion_groups(groups, rows, ctx) == {2: "Skeletal Warrior Minion", 4: "Wolf Pack"}
    # an imported code's hand-written copy of a skill nobody can socket is the item's own
    assert 2 not in missing2.granted_minion_groups([*groups, granted(6, "Skeletal Warrior", item=False)], rows, ctx)
    # a group switched off (its Spirit given back) or already the main one stays out
    assert missing2.granted_minion_groups([granted(2, "Skeletal Warrior", enabled=False)], rows, ctx) == {}
    assert missing2.granted_minion_groups([granted(2, "Skeletal Warrior", main=True)], rows, ctx) == {}
    note = missing2.granted_minion_note({2: "Skeletal Warrior Minion", 4: "Wolf Pack"})[0]
    assert note["value"] == "Skeletal Warrior Minion, Wolf Pack" and "Nothing to press" in note["play"]
    assert missing2.granted_minion_note({}) == []


def settled(monkeypatch, base_full, model_groups=None):
    """The groups Assumptions.wanted hands apply() for a Sceptre's Skeletal Warriors beside another main skill."""
    rows = [{"name": "Skeletal Warrior Minion", "group": 2, "summon": {"limit": 2}}]
    groups = [granted(1, "Boneshatter", item=False, main=True), granted(2, "Skeletal Warrior")]

    class Stop(Exception):
        pass

    def noted(joined):  # (the stand-in ends here: extra_groups is set)
        a.joined = joined
        raise Stop

    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = SimpleNamespace(call=lambda name, **_: {"skills": rows}, groups=lambda: groups, ctx=minion_ctx(),
                              main_group=lambda: groups[0], equipped={},
                              objective=SimpleNamespace(base_full=base_full, extra=False))
    a.models = lambda skills: ([], [], dict(model_groups or {}))
    a.remnants_start = lambda skills: None
    a.main_skill = lambda: "Boneshatter"
    a.joined = {}

    def companions_on():  # (the next reader after it: the stand-in ends here where nothing joins)
        raise Stop

    monkeypatch.setattr(missing2, "granted_minion_note", noted)
    monkeypatch.setattr(models, "companions_on", companions_on)
    with pytest.raises(Stop):
        a.wanted()
    return a.extra_groups


def test_every_settle_puts_them_in_wherever_the_build_is_scored_on_full_dps(monkeypatch):
    assert settled(monkeypatch, True) == {2: None}  # (so a Sceptre tried on shows its warriors at once)
    assert settled(monkeypatch, False) == {}  # (the first stage ranks the main skill alone, as beside any side skill)
    assert settled(monkeypatch, False, {7: None}) == {7: None, 2: None}


class CountBuild:
    """One minion group in Full DPS beside a main skill, for Assumptions.minion_counts."""

    def __init__(self, name, main="Boneshatter", supports=(), weapon="Mace", move=-70.0):
        self.objective = SimpleNamespace(entry_scales={}, main_entry=None)
        self.name, self.main, self.move, self.supports = name, main, move, supports
        self.equipped = {"Weapon 1": SimpleNamespace(type=weapon)}
        self.ctx = minion_ctx()
        self.ctx.any_gems = {**self.ctx.any_gems, "Fireball": {"skillTypes": ["Fire", "Spell", "Projectile"]},
                             "Lightning Arrow": {"skillTypes": ["Attack", "Bow", "Projectile"]}}

    def groups(self):
        return [granted(1, self.main, item=False, main=True, fullDPS=True, skills=[{"name": self.main}]),
                granted(2, self.name, fullDPS=True, skills=[{"name": self.name}])]

    def main_group(self):
        main = self.groups()[0]
        return {**main, "gems": main["gems"] + [{"name": s, "enabled": True, "support": True} for s in self.supports]}

    def call(self, name, **kw):
        if name == "stats":
            return {"SkillDPS": [{"name": self.name, "dps": 100.0, "count": 1}], "Speed": 2.0}
        if name == "useRates":
            return {"rates": [{"name": self.main, "AreaOfEffectRadius": 0}]}
        if name == "minionTypes":
            return {"types": [{"TotalDPS": 100.0, "CombinedDPS": 100.0}]}
        assert name == "activeSkills"
        return {"skills": [{"name": self.main, "group": 1, "levelStats": {models.MOMENTUM_MOVE_STAT: self.move}},
                           {"name": self.name, "group": 2, "levelStats": {}}]}


def counted(build, summon, support_stats=None):
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build, a.minion_cache = build, None
    main = models.Skill(build.main, group=1, support_stats=support_stats or {})
    notes = a.minion_counts([main, models.Skill(build.name, group=2, summon=summon)], {})
    return build.objective.entry_scales.get(build.name, 1.0), notes[0]


def test_raging_spirits_need_a_fire_spell():
    ten = {"limit": 10, "duration": 5.0, "persistent": True}
    assert counted(CountBuild("Raging Spirits"), ten)[0] == 0.0  # (one spirit stood before, with nothing to summon it)
    assert counted(CountBuild("Raging Spirits", main="Fireball"), ten)[0] == pytest.approx(10.0)  # (2 casts/s x 1 x 5 s)
    assert models.raging_spirits_count(0.0, 1.0, 10.0, 5.0, "Fireball: no use rate read", True)[0] == 1.0


def test_the_rhoa_fights_unless_you_ride_it():
    one = {"limit": 1, "duration": 0, "persistent": True}
    bow = {"main": "Lightning Arrow", "weapon": "Bow"}
    assert counted(CountBuild("Rhoa Mount"), one)[0] == 1.0  # (a mace: nobody can mount it)
    assert counted(CountBuild("Rhoa Mount", **bow), one)[0] == 1.0  # (riding would add nothing to this build)
    ridden, note = counted(CountBuild("Rhoa Mount", supports=["Momentum"], **bow), one)
    assert ridden == 0.0 and "under you" in note["basis"]
    assert counted(CountBuild("Rhoa Mount", **bow), one, {models.VOLT_PER_METRE_STAT: 1.0})[0] == 0.0
    assert counted(CountBuild("Rhoa Mount", supports=["Momentum"], move=0.0, **bow), one)[0] == 1.0


def test_azmerian_swarms_come_from_hits_on_an_ailing_boss(monkeypatch):
    swarm = {"limit": 8, "duration": 10.0, "persistent": True}

    def supply(share):
        monkeypatch.setattr(assumptions, "swarm_supply", lambda build: (3.0, share, 0.0, "Ignite", 0.0, "a lone boss"))
        return counted(CountBuild("Azmerian Swarms"), swarm)[0]

    assert supply(0.0) == 0.0  # (PoB's one stood before)
    assert supply(0.5) == pytest.approx(3.0 * 0.10 * 0.5 * 10.0)
    assert supply(1.0) == pytest.approx(3.0)
    assert models.swarms_alive(20.0, 1.0)[0] == 8.0
    notes = models.faerie_fire_model(3.0, 0.5, 0.0, "Ignite")[1]
    assert notes[0]["value"] == pytest.approx(min(10.0, 1.5 * 8.0))
