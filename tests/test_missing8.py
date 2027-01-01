"""MISSING8: the rows its lane took from MISSING_LIST.md (U100, U101 and on). Pure: the models' own arithmetic, no PoB."""
from __future__ import annotations

import math

import pytest

from types import SimpleNamespace

from builder.search import bosses, missing8 as m8, models, objective, recovery


# --- U100: Energy Shield recovery, never more than what leaves the pool ------------------------------------------------
def shielded(shield=40.0, hit=1500.0, every=2.0, **more):
    return {"Life": 5000.0, "EnergyShield": shield, "Mana": 500.0, "LifeRegenRecovery": 200.0, "_boss": "pinnacle",
            "enemySkillTime": every, **{f"{t}TakenHit": hit for t in objective.RECOVERY_DAMAGE_TYPES}, **more}


@pytest.mark.parametrize("field", ["EnergyShieldRegenRecovery", "EnergyShieldLeechRate", "EnergyShieldOnEventRecovery"])
def test_a_small_energy_shield_takes_in_what_the_hits_took_off_it(field):
    read = objective.boss_recovery(shielded(**{field: 2500.0}))
    assert read["parts"]["EnergyShield"] == pytest.approx(read["hits"] * 40.0)  # (was 2,500 a second)
    large = objective.boss_recovery(shielded(shield=6000.0, **{field: 500.0}))
    assert large["parts"]["EnergyShield"] == pytest.approx(500.0)  # (a pool larger than the hits: as before)


def test_recharge_shares_the_same_room():
    stats = shielded(EnergyShieldRegenRecovery=5.0, EnergyShieldRecharge=1e6, EnergyShieldRechargeDelay=0.01)
    parts = objective.boss_recovery(stats)["parts"]
    hits = objective.boss_recovery(stats)["hits"]
    assert parts["EnergyShield"] + parts["Energy Shield recharge"] == pytest.approx(hits * 40.0)


def test_a_full_energy_shield_lets_the_rest_of_the_hit_through():
    spill = recovery.past_energy_shield(shielded(EnergyShieldRegenRecovery=2500.0))[1]
    taken, hits, _ = objective.boss_taken(shielded())
    assert spill == pytest.approx(sum(taken.values()) - hits * 40.0)  # (was 0: all of each hit read as refilled)


def test_a_small_pool_is_full_again_sooner():
    share = recovery.full_es_share(shielded(EnergyShieldRegenRecovery=200.0))[0]
    hits = objective.boss_recovery(shielded())["hits"]
    assert share == pytest.approx(1 - hits * 40.0 / 200.0)  # (was 0: a hit's whole 1,500 waited to be refilled)


def test_without_the_pool_in_the_stats_nothing_is_cut():
    stats = {k: v for k, v in shielded(EnergyShieldRegenRecovery=300.0).items() if k != "EnergyShield"}
    assert objective.boss_recovery(stats)["parts"]["EnergyShield"] == pytest.approx(300.0)


def test_a_steady_energy_shield_loss_is_still_refilled():
    lost = {"EnergyShieldRegenRecovery": -50.0, "EnergyShieldLeechRate": 100.0}
    assert objective.self_drain(shielded(shield=1000.0, **lost))[0] == 0.0
    assert objective.self_drain(shielded(shield=1000.0, EnergyShieldRegenRecovery=-50.0, LifeRegenRecovery=0.0))[0] == 1.0


# --- U101: Life sacrificed without a Life cost ------------------------------------------------------------------------
def test_life_sacrificed_past_what_comes_back_is_the_builds_own_loss():
    assert objective.self_drain(shielded())[0] == 0.0
    assert objective.self_drain(shielded(LifeSacrificed=-150.0))[0] == 0.0  # (200 a second comes back)
    drain, reading = objective.self_drain(shielded(LifeSacrificed=-2500.0))
    assert drain == pytest.approx(2300.0 / 2500.0) and reading["on_life"] == pytest.approx(2500.0)


# --- section 1: the damage over time of a Vortex / Tornado lying on the boss (U32's other half) -------------------------
@pytest.fixture
def standing(monkeypatch):
    monkeypatch.setattr(bosses, "stay_share", lambda *a, **k: (1.0, "stands still"))
    monkeypatch.setattr(bosses, "hit_radius", lambda *a, **k: (1.0, "1 m"))


def test_more_vortices_make_it_likelier_that_one_lies_there_never_more_than_one():
    assert m8.lies_on(2.0, 4.0, 1) == pytest.approx(0.25)
    assert m8.lies_on(2.0, 4.0, 8) == pytest.approx(1 - 0.75 ** 8)
    assert m8.lies_on(9.0, 4.0, 1) == 1.0 and m8.lies_on(1.0, 0.0, 1) == 1.0


def test_a_vortex_lasts_until_the_next_use_or_its_projectiles():
    share, life, _ = m8.burn_share(0.125, 15.0, 8, 4.0, 2.0)
    assert life == pytest.approx(8.0) and share == pytest.approx(1 - 0.75 ** 8)
    share, life, _ = m8.burn_share(1 / 30, 15.0, 8, 4.0, 2.0)
    assert life == 15.0 and share == pytest.approx((1 - 0.75 ** 8) / 2)
    used, life, _ = m8.burn_share(0.125, 15.0, 8, 4.0, 2.0, shots=12.0, copies=3)  # (24 projectiles: gone in 2 s of 8)
    assert life == pytest.approx(2.0)
    assert used == pytest.approx(0.25 * sum(1 - 0.75 ** n for n in range(1, 9)) / 8)
    assert m8.burn_share(0.0, 15.0, 8, 4.0, 2.0)[0] == 0.0


def burning_build(chosen="Impact", full=True, own=False, gem=None, side_uses=0.125, name="Blazing Vortex", dot=1000.0):
    groups = [{"index": 1, "enabled": True, "fullDPS": True, "skills": [{"name": name if own else "Main"}]}]
    if not own:
        groups.append({"index": 2, "enabled": True, "fullDPS": full, "skills": [{"name": name}]})
    calls = {"activeSkills": {"skills": [{"name": name, "levelStats": {models.TORNADO_HITS_STAT: 3}}]},
             "setRates": {"chosen": chosen, "sets": [{"label": "Impact"}, {"label": "Tornado", "TotalDot": dot, "Duration": 15.0,
                                                                          "AreaOfEffectRadius": 10}]}}
    build = SimpleNamespace(call=lambda what, **kw: calls[what], groups=lambda: groups, objective=SimpleNamespace(full=True),
                            ctx=SimpleNamespace(request=None, gems={"Main": gem or {}}))
    return SimpleNamespace(build=build, _side_rows=lambda index, pick, fired: [({"name": name, "duration": 15.0}, side_uses, "cooldown")])


def main_of(name="Main", attack=False):
    return models.Skill.of({"name": name, "attack": attack, "group": 1})


def added(mods):
    return sum(m["args"]["fixed"] for m in mods) if mods else 0.0


def test_a_side_blazing_vortex_burns_the_boss_once(standing):
    whole = 1000.0 * (1 - 0.75 ** 8)
    mods, (note,) = m8.vortex_burn(burning_build(), main_of(), {"Speed": 2.0})
    assert added(mods) == pytest.approx(whole)  # (was 0 on the Impact set; not 8,000)
    assert note["entry"] == m8.VORTEX_BURN_ENTRY
    mods, _ = m8.vortex_burn(burning_build("Tornado"), main_of(), {"Speed": 2.0})
    assert added(mods) == pytest.approx(whole - 1000.0)  # (was 1,000, whole: the part no Vortex lies there goes)


def test_an_unused_vortex_adds_nothing(standing):
    assert m8.vortex_burn(burning_build(full=False), main_of(), {"Speed": 2.0}) == ([], [])
    assert added(m8.vortex_burn(burning_build(full=False), main_of(), {"Speed": 2.0}, ["Blazing Vortex"])[0]) > 0
    assert added(m8.vortex_burn(burning_build(side_uses=0.0), main_of(), {"Speed": 2.0})[0]) == 0
    assert added(m8.vortex_burn(burning_build("Tornado", side_uses=0.0), main_of(), {"Speed": 2.0})[0]) == -1000.0


def test_the_main_skills_own_vortices(standing):
    stats = {"Speed": 0.05}
    mods, _ = m8.vortex_burn(burning_build("Tornado", own=True), main_of("Blazing Vortex", True), stats)
    assert added(mods) == pytest.approx(1000 * 0.75 * (1 - 0.75 ** 8) - 750)  # (0.05 x 15 s: PoB's part stood at 75%)


def test_arrows_use_the_vortices_up(standing):
    bow = {"skillTypes": ["Attack", "Projectile"], "weaponTypes": ["Bow"]}
    fed = added(m8.vortex_burn(burning_build(gem=bow), main_of(attack=True), {"Speed": 2.0, "ProjectileCount": 6})[0])
    assert fed == pytest.approx(1000 * m8.burn_share(0.125, 15, 8, 4.0, 2.0, 12.0, 3)[0])
    assert 0 < fed < added(m8.vortex_burn(burning_build(gem=bow), main_of(), {"Speed": 2.0, "ProjectileCount": 6})[0])


def test_a_tornado_lands_on_the_boss_it_is_shot_at(standing):
    mods, (note,) = m8.vortex_burn(burning_build(name="Tornado Shot", side_uses=1 / 15), main_of(), {"Speed": 2.0})
    assert added(mods) == pytest.approx(1000.0) and "Physical" in note["play"]


# --- section 2: Splintering Ice (U25) ----------------------------------------------------------------------------------
def test_a_breaker_makes_one_throw_a_crystal_and_a_warcry_one_a_wall():
    assert m8.splintering_breaks(2.0, 12714, 3302) == (2.0, 3.0)
    assert m8.splintering_breaks(5.0, 12714, 3302, whole=True) == (1.0, 5.0)  # (15 Fragments: 5 stored uses)
    assert m8.splintering_breaks(0.4, 12714, 3302, whole=True) == (0.4, 3.0)
    assert m8.splintering_breaks(2.0, 3000, 3302) == (0.0, 0.0)


def test_hits_wear_a_crystal_down_one_throw_at_a_time():
    assert m8.splintering_breaks(1.0, 12714, 3302, hit=2000) == (3.0, 1.0)  # (7 hits, 3 of them cross a step)
    assert m8.splintering_breaks(1.0, 12714, 3302, hit=9000) == (2.0, 1.5)
    assert m8.splintering_breaks(1.0, 12714, 3302, hit=50000) == (1.0, 3.0)


def test_splintering_counts_what_lands_and_never_passes_its_cooldown(standing):
    dps, note = m8.splintering_model("Frost Wall", 0.25, 2.0, 12714, 3302, 1000.0, "breakers", land=(0.1, 4.0))
    share = models.fragment_reach(3, 1.8 + 1.0 + models.FRAGMENT_AUTO_AIM, 0.8 * 3 / 8, land=(0.1, 4.0))
    assert dps == pytest.approx(0.25 * 2 * share * 1000) and note["entry"] == m8.SPLINTERING_ENTRY
    fast, _ = m8.splintering_model("Frost Wall", 50.0, 2.0, 12714, 3302, 1000.0, "breakers", land=(0.1, 4.0))
    assert fast == pytest.approx(5 / 3 * share * 1000)
    assert m8.splintering_model("Frost Wall", 0.25, 0.0, 12714, 3302, 1000.0, "none")[0] == 0


def splintering_build(monkeypatch, full=True, attack=False, breakers=()):
    from builder.search import assumptions
    ids = ["TriggeredSupportSplinteringIceIceFragmentSpellPlayer", "TriggeredSupportSplinteringIceIceFragmentAttackPlayer"]
    maker = "Glacial Bolt" if attack else "Frost Wall"
    groups = [{"index": 1, "enabled": True, "fullDPS": True, "skills": [{"name": "Main"}], "gems": []},
              {"index": 2, "enabled": True, "fullDPS": full, "gems": [{"name": maker}, {"name": "Splintering Ice"}],
               "skills": [{"name": maker, "id": "x"}] + [{"name": models.ICE_TIPPED_FRAGMENT, "id": i} for i in ids]}]
    rows = {1: {"name": maker, "iceCrystalLife": 12714}, 2: {"TotalDPS": 500.0, "speed": 5.0}, 3: {"TotalDPS": 2000.0, "speed": 5.0}}
    calls = {"useRates": lambda **k: {"rates": [rows[i] for i in k["actives"]]}, "setRates": lambda **k: {"sets": []},
             "activeSkills": lambda **k: {"skills": [{"name": maker, "group": 2, "supportStats": {m8.SPLINTERING_STAT: 3302}}]}}
    build = SimpleNamespace(call=lambda what, **kw: calls[what](**kw), groups=lambda: groups, ctx=SimpleNamespace(
        request=None, gems={maker: {"skillTypes": ["Attack"] if attack else ["Spell"]}}), objective=SimpleNamespace(full=True))
    monkeypatch.setattr(assumptions, "crystal_explosion_count", lambda *a, **k: (2.0, "two"))
    return SimpleNamespace(build=build, crystal_breakers=lambda *a: list(breakers),
                           _side_rows=lambda index, pick, fired: [({"name": maker}, 0.25, "cooldown")])


def test_both_of_pobs_fragment_entries_go_and_the_matching_one_counts(standing, monkeypatch):
    cuts = []
    breaker = [("Glacial Cascade", 2.0, 1.0, False)]
    spell, (note,) = m8.splintering(splintering_build(monkeypatch, breakers=breaker), main_of(), {}, cuts.append)
    assert cuts == [{models.ICE_TIPPED_FRAGMENT: 2500.0}]
    assert spell == pytest.approx(m8.splintering_model("Frost Wall", 0.25, 2.0, 12714, 3302, 100.0, "")[0])
    shot, _ = m8.splintering(splintering_build(monkeypatch, attack=True, breakers=breaker), main_of(), {}, cuts.append)
    assert shot == pytest.approx(4 * spell)  # (the Attack Fragment's 400 a hit, not both)
    assert m8.splintering(splintering_build(monkeypatch, full=False), main_of(), {}, cuts.append) == (0.0, [])


# --- section 3: Covenant of Ghorr's swarms (U35) and the Covenants' buff by level ----------------------------------------
def test_the_swarms_wither_the_boss():
    stacks, how = m8.swarm_withered(1 / 15)
    assert stacks == pytest.approx(4 * 6 * 2 / 15) and "4 swarms" in how  # (was 0)
    far, _ = m8.swarm_withered(1 / 15, metres=4.0, boss_radius=1.0)
    assert far == pytest.approx(4 * 3 * 2 / 15)  # (2.4 m at 0.8 m a second: 3 s of its 6)
    assert m8.swarm_withered(1 / 15, metres=20.0)[0] == 0 and m8.swarm_withered(0.0)[0] == 0
    assert m8.swarm_withered(1 / 12, recovery=1.25)[0] > stacks


def test_on_a_map_only_the_swarm_hits_inside_a_packs_fight_count():
    """(A67-608) A 4 s fight: one hit lands, 3 s in, and its Withered has 1 s of the fight left."""
    whole, _ = m8.swarm_withered(1 / 15, fight=4.0, travel=11.0)  # (a pack every 15 s: each gets a cast)
    assert whole == pytest.approx(1 / 4)
    shared, how = m8.swarm_withered(1 / 15, fight=4.0, travel=1.0)
    assert shared == pytest.approx(0.25 / 3) and "33% of packs" in how  # (was the boss's 3.2)
    assert m8.swarm_withered(1 / 15, fight=4.0, travel=1.0, monsters=5)[0] == pytest.approx(0.25 / 15)
    assert m8.swarm_withered(1 / 15, fight=2.5, travel=1.0)[0] == 0  # (over before the first hit)
    long = m8.swarm_withered(1 / 15, fight=1500.0, travel=1.0)[0]
    assert long == pytest.approx(m8.swarm_withered(1 / 15)[0], rel=0.01)  # (a pack fought as long as a boss: the boss's)


@pytest.mark.parametrize("mapping", [False, True])
def test_covenant_of_ghorr_takes_the_packs_fight_on_a_map(monkeypatch, mapping):
    from builder import rules10
    from builder.preview import covenant, infiltrator
    from builder.search import bosses, packs
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(covenant, "held", lambda texts: covenant.COVENANTS["Covenant of Ghorr"])
    monkeypatch.setattr(infiltrator, "recovery_ratio", lambda build, groups: (1.0, "x1"))
    monkeypatch.setattr(bosses, "hit_radius", lambda stats: (1.0, "1 m"))
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: mapping)
    monkeypatch.setattr(packs, "kill_stats", lambda build, *a, **k: {"_map_fight": 4.0, "_map_travel": 1.0, "_map_size": 5.0})
    answers = {"sourceLines": {"lines": []}, "groups": {"groups": []}, "getConfig": {"input": {}}, "stats": {}}
    build = SimpleNamespace(call=lambda method, **k: answers[method], ctx=SimpleNamespace(request=None, level=90))
    mods, notes = covenant.covenant_model(build, SimpleNamespace(name="Essence Drain", spell=True, summon=None),
                                          {covenant.DOT_FIELDS[0]: 1000.0})
    assert mods and "Bloatfly Swarms" in notes[0]["basis"]
    assert build.ghorr_withered[0] == pytest.approx(0.25 / 15 if mapping else 3.2)  # (was 3.2 in both)


def test_the_swarms_withered_joins_the_other_sources():
    from builder.search import conditions
    stacks, how = conditions._withered_stacks([], {"_ghorr_wither": (3.2, "4 swarms")})[:2]
    assert stacks == 3 and "Bloatfly" in how  # (PoB floors a count)
    assert conditions._withered_stacks([], {"_ghorr_wither": (0.0, "none")})[0] == 0
    assert conditions._withered_stacks([], {})[0] == 0


# --- section 4: Holyflame Link (U34) ------------------------------------------------------------------------------------
LINK = ["Grants Skill: Level (1-20) Holyflame Link"]


def summoner(limit=4):
    return models.Skill.of({"name": "Skeletal Warrior", "attack": False, "group": 1,
                            "summon": {"persistent": True, "limit": limit, "desired": limit}})


def test_two_minions_gain_the_links_fire():
    """(FIX1, U334: two Links stood at once in game, 30 Dec 2026)"""
    main = summoner()
    count = models.minion_alive_count(main)[0]
    mods, (note,) = m8.holyflame_link(LINK, main, 5000.0, 20)
    low, high, mana = mods
    assert (low["name"], low["minion"], low["flags"]) == ("FireMin", True, 1)
    assert low["value"] == pytest.approx(2 * (49 + 100) / count, abs=0.01) and high["value"] == pytest.approx(2 * (69 + 100) / count, abs=0.01)
    assert (mana["name"], mana["value"]) == ("ManaDegen", 5.8) and "on 2 of" in note["value"] and note["entry"] == m8.HOLYFLAME_ENTRY
    assert m8.holyflame_link(LINK, main, 0.0, 1)[0][0]["value"] == pytest.approx(16 / count, abs=0.01)
    low, _, mana = m8.holyflame_link(LINK, summoner(1), 5000.0, 20)[0]  # (one minion holds one Link)
    assert (low["value"], mana["value"]) == (149, 2.9)


def test_the_links_fire_is_counted_once():
    """(squire.link_fire gives it to the minion you Link; both on the main skill's minion was twice the Fire.)"""
    (mana,), notes = m8.holyflame_link(LINK, summoner(), 5000.0, 20, given=2)
    assert (mana["name"], mana["value"]) == ("ManaDegen", 5.8) and notes == []


def test_no_minion_no_link():
    mods, (note,) = m8.holyflame_link(LINK, main_of(), 5000.0, 20)
    assert mods == [] and note["value"] == 0
    assert m8.holyflame_link(["Grants Skill: Level 5 Fireball"], summoner(), 5000.0, 20) == ([], [])


# --- section 5: Serpent Bearer (U33); section 6: Solerai's Spite (U26) ---------------------------------------------------
def test_a_sprint_is_weighed_against_the_main_skill():
    (note,) = m8.serpent_bearer(["Grants Skill: Level (1-20) Serpent Bearer"], 50000.0, 20)
    assert note["value"] == 0 and "7,629" in note["basis"] and "50,000" in note["basis"]
    assert m8.serpent_bearer(["Grants Skill: Level 3 Blood Reservoir"], 50000.0, 20) == []


def test_the_sun_gives_a_lone_boss_nothing_back():
    (note,) = m8.solerai_spite("Fireball", True, 2.0, 0.2)
    assert note["value"] == 0 and "20%" in note["basis"] and "never goes back" in note["basis"]
    assert "ROW, only if" in note["basis"] and "33%" in note["basis"]  # (0.5 s of every 1.5)
    (side,) = m8.solerai_spite("Fireball", False, 2.0, None)
    assert "ROW" not in side["basis"]


def test_an_adds_ignite_reaches_the_boss():
    # 0.1 adds a second die beside him; one lives 2 s under 1 Ignite a second: 86% were Ignited first
    rate, how = m8.sun_from_adds(0.1, 20000.0, 10000.0, 1.0)
    assert rate == pytest.approx(0.1 * (1 - math.exp(-2))) and "86%" in how
    assert m8.sun_from_adds(50.0, 1e9, 1.0, 1.0)[0] == 1.0  # (the Sun's 1 s cooldown)
    for none in ((0.0, 1.0, 1.0, 1.0), (0.1, 0.0, 1.0, 1.0), (0.1, 1.0, 0.0, 1.0), (0.1, 1.0, 1.0, 0.0)):
        assert m8.sun_from_adds(*none) == (0.0, "")
    build = SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(forbid_ledger_entries=[])), stats={})
    assert m8.sun_on_boss(build, {"Fireball"}, {}, [("Flame Wall", 1.0, 1.0, 5.0)]) == ([], "")  # (not supported)
    assert m8.sun_on_boss(build, {m8.SOLERAI}, {}, []) == ([], "")  # (nothing else Ignites)


def test_the_pack_burns_in_the_sun():
    # 3 s a pack, the first Ignite after 1 s on average, a hit 0.5 s later: under 1.5 s of burning
    burn = m8.sun_burn(3.0, 2.0, 1.0)
    assert burn == pytest.approx(2.5 - (1 - math.exp(-2.5))) and burn < 1.6
    assert m8.sun_burn(100.0, 2.0, 1.0) == m8.SUN_SECONDS and m8.sun_burn(0.4, 2.0, 1.0) == 0 and m8.sun_burn(3.0, 2.0, 0.0) == 0
    added, how = m8.sun_on_pack(1000.0, 1.0, 2.0, 8.0, 2.0, 3.0)
    assert added == pytest.approx(1000.0 * 6 * (30 / 40) ** 2 / 2 * burn / 3.0) and "3.4 more" in how
    assert m8.sun_on_pack(1000.0, 1.0, 2.0, 8.0, 8.0, 3.0)[0] == 0  # (your skill reaches them all)
    assert m8.sun_on_pack(0.0, 1.0, 2.0, 8.0, 2.0, 3.0)[0] == 0
    (note,) = m8.solerai_spite("Fireball", True, 2.0, None, (added, how))
    from builder.search import objective
    assert note[objective.CLEAR_ADDED_NOTE] == added and "mapping" in note["label"]


def test_another_skills_consumed_ignite_waits_for_its_next_one():
    """An OVERCOUNT: the main skill eats a side skill's Ignite, and it came back the moment the boss could take one."""
    from builder.search import conditions as c

    others = [("Flame Wall", 0.25, 1.0, 5.0), ("Ember Fusillade", 1.0, 0.5, 5.0)]
    assert c.applied_ignites("Flame Wall", others) == 0.25 and c.applied_ignites("Comet", others) == 0
    assert c.applied_ignites("Flame Wall", others + [(m8.SUN_SOURCE, 0.1, 1.0, 5.0)]) == pytest.approx(0.35)
    # 2 hits a second, one Ignite in 4 s, landing between two hits (A67-613): 0.25 s of every 5.25 (before: 0.5 of every 1.5)
    scale, how = c.consumed_ignite_scale(4.0, 2.0, 0.0, 5.0, False, applied=0.25)
    assert scale == pytest.approx(0.25 / 5.25) and "4.00 s" in how and "upper bound" not in how
    # (the Ignited box holds another number: the share of the main skill's hits that find it)
    assert c.consumed_share(2.0, 0.0, extra=0.25) == pytest.approx(0.5 / 5.5)
    # what the presses took off already isn't taken twice
    assert c.consumed_ignite_scale(4.0, 2.0, 0.0, 5.0, False, applied=0.05, pressed=0.25)[0] == pytest.approx(0.25 / 21.25 / 0.25)
    assert c.consumed_ignite_scale(4.0, 2.0, 0.0, 5.0, False) == c.consumed_ignite_scale(4.0, 2.0, 0.0, 5.0, False, 0.0, 0.3)
    # a consumer beside the main skill, twice a second, the same wait
    assert c.side_consumed_ignite_scale(4.0, 2.0, 0.0, False, 0.5, applied=0.25)[0] == pytest.approx(1 / (1 + 0.5 * 5))


def test_an_ignite_landing_between_two_hits_lasts_half_the_interval():
    """(A67-613) Played: another skill Ignites at random, the main skill hits every 0.5 s, he is immune 1 s after each Consume."""
    import random

    from builder.search import conditions as c
    rnd, free, burning, eats, end = random.Random(3), 0.0, 0.0, 0, 40_000.0
    while free < end:
        lit = free + rnd.expovariate(0.25)
        eaten = (int(lit / 0.5) + 1) * 0.5
        burning, free, eats = burning + eaten - lit, eaten + 1.0, eats + 1
    # its own damage: the time it burns (4.8%; 9.1% before)
    assert c.consumed_ignite_scale(1.0, 2.0, 0.0, 5.0, False, applied=0.25)[0] == pytest.approx(burning / free, rel=0.05)
    # the boxes: the main skill's hits that find it, one a Consume (9.5%), whatever part of the interval it burned
    assert c.consumed_share(2.0, 0.0, extra=0.25) == pytest.approx(eats / (2.0 * free), rel=0.07)
    assert c.until_next_hit(2.0) == 0.25 and c.until_next_hit(0.1, 4.0) == pytest.approx(4 * (1 - 4 / 10 / 2))
    assert c.consumed_ignite_scale(1.0, 2.0, 0.5, 5.0, True)[0] == pytest.approx(0.5 / 2.5)  # (the main's own lands with its hit)


def test_the_ledger_holds_every_model_here():
    from builder import ledger
    ids = {e.id for e in ledger.entries()}
    assert {m8.VORTEX_BURN_ENTRY, m8.SPLINTERING_ENTRY, m8.GHORR_ENTRY, m8.HOLYFLAME_ENTRY, m8.SERPENT_ENTRY, m8.SOLERAI_ENTRY} <= ids


# --- 7, 8, 9: Bat Idol, Viper's Pledge's regeneration, Agility; The Fallen Formation's allies' Life regeneration ---------------
BAT = ["Drop Blood Ground while moving, dealing 25% of your", "maximum Life per second as Physical Damage"]


def test_bat_idol_ground_counts_only_when_you_pass_through_the_boss():
    added, pair, notes = m8.bat_idol_ground(BAT, 2000, 1.5, False, 0)
    assert added == pytest.approx(500) and pair == (500, 1.0) and "every 4 s" in notes[0]["play"]
    assert m8.bat_idol_ground(BAT, 2000, 1.5, True, 0)[0] == 0  # stands still, no rolls
    assert m8.bat_idol_ground(BAT, 2000, 4.0, False, 0)[:2] == (0.0, (500, 0.0))  # from range
    assert m8.bat_idol_ground(BAT, 2000, 1.5, False, 10)[0] == pytest.approx(450)
    assert m8.bat_idol_ground(["maximum Life per second as Physical Damage"], 2000, 1.5, False, 0) == (0.0, None, [])


def test_bat_idol_ground_adds_only_beyond_a_stronger_one():
    beyond = m8.bat_idol_ground(BAT, 2000, 1.5, False, 0, [(1000, 0.5, "Blood Pool's")])
    assert beyond[0] == pytest.approx(250) and "Blood Pool" in beyond[2][0]["basis"]
    assert m8.bat_idol_ground(BAT, 2000, 1.5, False, 0, [(1000, 1.0, "Blood Pool's")])[0] == pytest.approx(0)


def test_minion_leech_needs_an_attack_and_counts_one_instance():
    row = {"minionPhysicalHit": 1000, "minionSpeed": 2.0, "minionHitChance": 50, "minionAttack": True}
    assert m8.minion_leech(row, 8, 0.25)[0] == pytest.approx(1000 * 0.5 * 0.08 * 0.75)
    assert m8.minion_leech({**row, "minionSpeed": 0.5}, 8, 0.0)[0] == pytest.approx(20)
    assert m8.minion_leech({**row, "minionAttack": False, "minionMelee": True}, 8, 0.0)[0] == 0
    assert m8.minion_leech({**row, "minionAttack": None, "minionMelee": True}, 8, 0.0)[0] == pytest.approx(40)
    lines = ["Minions Leech 8% of Physical Attack Damage as Life", "Minions Leeching Life from their Hits also causes",
             "you to Leech 25% of that much Life"]
    mine, notes = m8.bat_leech_share(lines, row, 0.0, 6)
    assert mine == pytest.approx(10) and "6 minions" in notes[0]["basis"]
    assert m8.bat_leech_share(lines[:1], row, 0.0, 6) == (0.0, [])


def test_vipers_pledge_regenerates_from_what_the_hits_remove():
    line = "Regenerate 0.33 Life per second per 10 Corrupted Blood removed by your Hits Recently"
    mods, notes = m8.viper_regen([line], 1000, 100000, 1e7, 0)
    removed = models.corrupted_blood_extra(1000, 100000, 1e7, 0)[0]
    assert removed == pytest.approx(1000, rel=0.02)
    assert notes[0]["value"] == f"{0.033 * removed * 4:,.1f} Life/s" and len(mods) == 1
    assert m8.viper_regen([line], 0, 100000, 1e7, 0)[0] == []
    assert m8.viper_regen([line], 1000, 0, 1e7, 0)[0] == []
    assert m8.viper_regen(["other"], 1000, 100000, 1e7, 0) == ([], [])


def test_agility_names_the_sprint_lines_and_counts_nothing():
    texts = ["Skills which leap into the air grant Agility when you land", "Evasion Rating is doubled while Sprinting"]
    note = m8.agility_row(texts, ["Leap Slam"])[0]
    assert note["value"] == 0 and "Evasion Rating is doubled" in note["basis"] and "Leap Slam" in note["basis"]
    assert "no skill that leaps" in m8.agility_row(texts, [])[0]["basis"]
    assert m8.agility_row(texts[1:], ["Leap Slam"]) == []


def test_fallen_formation_gives_minions_part_of_your_life():
    line = "Allies in your Presence Regenerate Life equal to 3% of your maximum Life per second"
    regen, how = models.minion_regen(10, 1000, 4000, [line])
    assert regen == pytest.approx(130) and "Fallen Formation" in how
    blocked, _ = models.minion_regen(10, 1000, 4000, [line, "Your Aura Buffs do not affect Allies"])
    assert blocked == 10


def test_the_sprint_row_has_the_bat_idols_regeneration():
    gains, _ = models.sprint_line_values(["Regenerate 2% of maximum Life per second while Sprinting"], 1.5, 0.1, 0.1, {})
    assert gains and gains[0].startswith("3.0% of maximum Life")


# --- 10 to 13: C1 to C6 ----------------------------------------------------------------------------------------------------------
def test_hoarfrost_makes_no_crystals_and_one_area_burns_cold():
    mods, notes = m8.hoarfrost_model("Frost Wall", 6000, 0.5, 8, 0.5, False, "a side skill")
    assert len(mods) == 1 and notes[0]["value"] == f"{500 / 60 * 6 * 0.5:,.1f} DPS"
    mods, _ = m8.hoarfrost_model("Frozen Locus", 6000, 0.0, 10, 1.0, True, "the main skill")
    assert [m["value"] for m in mods] == [-100.0]  # no uses: no damage; its crystal explosion is off


def test_hoarfrosts_areas_deal_no_hits():  # (TRAIN194, A67-630)
    areas = "[DNT-UNUSED] triggered_hoarfrost"
    gems = [{"name": "Spark"}, {"name": "Hoarfrost", "enabled": True}]
    groups = [{"index": 1, "gems": gems, "skills": [{"name": "Spark"}, {"name": areas}]},
              {"index": 2, "gems": gems, "skills": [{"name": "Spark"}, {"name": areas}]}]
    mods, notes = m8.hoarfrost(SimpleNamespace(build=SimpleNamespace(groups=lambda: groups)), None, {})
    assert [(m["name"], m["type"], m["skill"]) for m in mods] == [("DealNoDamage", "FLAG", areas)] and not notes
    groups[:] = [{**groups[0], "enabled": False}, {"index": 3, "gems": gems[:1], "skills": [{"name": "Spark"}]}]
    assert m8.hoarfrost(SimpleNamespace(build=SimpleNamespace(groups=lambda: groups)), None, {}) == ([], [])


def test_hoarfrost_takes_the_explosions_out():
    from builder.search import assumptions

    build = SimpleNamespace(groups=lambda: [{"index": 2, "gems": [{"name": "Frost Wall"}, {"name": "Hoarfrost", "enabled": True}]},
                                            {"index": 3, "gems": [{"name": "Hoarfrost", "enabled": False}]},
                                            {"index": 5, "enabled": False, "gems": [{"name": "Hoarfrost"}]}])
    assert [m8.has_hoarfrost(build, i) for i in (2, 3, 4, 5)] == [True, False, False, False]
    count, how = assumptions.crystal_explosion_count(build, "Frost Wall", 2, 1)
    assert count == 0 and "Hoarfrost" in how


def test_sirens_scales_by_level():
    line = "Grants Skill: Level 20 Siren's Scales"
    mods, notes = m8.sirens_scales([line], 20)
    assert [(m["name"], m["value"]) for m in mods[:2]] == [("PhysicalDamageTakenWhenHit", -61), ("ColdDamageTakenWhenHit", -61)]
    assert mods[2]["name"] == "ManaDegen" and mods[2]["value"] == pytest.approx(17.05)
    assert m8.sirens_scales([line], 1)[0][0]["value"] == -10
    assert m8.sirens_scales(["Grants Skill: Level 20 Shadow Illusion"], 20) == ([], [])


def test_blazing_glare_follows_the_hits_you_take():
    dps, note = m8.blazing_glare_model(457, 1.0, 1.0, 2.0, 3.5, "1.00 landed hits/s")
    assert dps == pytest.approx(457 / 2) and "0.50 a second" in note["basis"]
    assert m8.blazing_glare_model(457, 1.0, 1.0, 5.0, 3.5, "")[0] == 0
    assert m8.blazing_glare_model(457, 0.0, 1.0, 2.0, 3.5, "")[0] == 0
    assert m8.blazing_glare_model(457, 100.0, 1.0, 2.0, 3.5, "")[0] < 457


def test_assassins_mark_buildup_falls_with_its_activations():
    assert m8.mark_buildup(20, 0.0, 1.5) == (35, 1.0)
    assert m8.mark_buildup(1, 0.0, 1.5)[0] == 25
    assert m8.mark_buildup(20, 0.2, 1.5)[0] == pytest.approx(35 * 0.7)
    assert m8.mark_buildup(20, 1.0, 1.5) == (0, 0.0)


def test_the_sprint_row_has_block():
    gains, _ = models.sprint_line_values(["100% increased Block chance while Sprinting"], 1.5, 0.1, 0.1, {})
    assert gains and gains[0].startswith("100% increased Block chance")


# --- U97: Raise Husk's Poisoned Ground -------------------------------------------------------------------------------
def test_a_drained_husk_leaves_one_cloud():
    dps, notes = m8.husk_cloud(2000.0, 1000.0, 2.0, 1.0, 3.0, 0.0)
    assert dps == pytest.approx(1000.0 * 0.10 / 4)  # (10% of its Life over 4 s; two casts a second don't stack it)
    assert "100 DPS" in notes[0]["basis"]  # (the row: 10% a second)
    assert m8.husk_cloud(2000.0, 1000.0, 0.125, 1.0, 3.0, 50.0)[0] == pytest.approx(25.0 / 4)  # (up half the time, half resisted)


def test_the_husks_life_has_your_minion_life_lines():
    """(TRAIN194, A67-625) Grasp of Undeath's own "Minions have 50% reduced maximum Life"."""
    assert m8.husk_life(1000.0, []) == 1000.0
    assert m8.husk_life(1000.0, ["Minions have 50% reduced maximum Life"]) == pytest.approx(500.0)
    assert m8.husk_life(1000.0, ["Minions have 50% reduced maximum Life", " Minions have 30% increased maximum Life"]) == 800.0


def test_no_cloud_where_the_husk_lives_or_the_boss_is_far():
    assert m8.husk_cloud(900.0, 1000.0, 2.0, 1.0, 3.0, 0.0)[0] == 0
    assert m8.husk_cloud(2000.0, 1000.0, 2.0, 6.0, 3.0, 0.0)[0] == 0
    assert m8.husk_cloud(2000.0, 1000.0, 0.0, 1.0, 3.0, 0.0)[0] == 0


# --- U99: the cores of Volatile Dead and Bitter Dead -------------------------------------------------------------------
def test_cores_ignite_and_chill_from_the_corpses_there_are():
    assert m8.core_rates([*models.trigger_rate("Volatile Dead", 0.1), *models.trigger_rate("Unearth", 1.0)]) == {"Volatile Dead": 0.1}
    assert m8.core_touch("Volatile Dead", 0.1, 500.0)[0] == pytest.approx(0.4)
    assert m8.core_touch("Bitter Dead", 0.1, 4000.0, 10000.0)[0] == pytest.approx(0.8)
    assert m8.core_touch("Bitter Dead", 0.1, 2000.0, 10000.0)[0] == 0  # (20%: under the 30% floor)
    assert m8.core_touch("Volatile Dead", 0.0, 500.0)[0] == 0


def test_core_ailments_reads_the_core_set():
    sets = {"sets": [{"label": "Explosion", "FireHitAverage": 9.0}, {"label": "Core", "FireHitAverage": 300.0}]}
    build = SimpleNamespace(core_rates={"Volatile Dead": 0.5}, groups=lambda: [{"index": 3, "skills": [{"name": "Volatile Dead"}]}],
                            call=lambda name, **_: sets if name == "setRates" else {"input": {"enemyFireResist": 40}})
    pieces, chill = m8.core_ailments(build, {"EnemyAilmentThreshold": 10000.0})
    assert pieces == [("Volatile Dead's cores", 1.0, 4.0, pytest.approx(500.0))] and chill[0] == 0
    build.core_rates = {}
    assert m8.core_ailments(build, {}) == ([], (0.0, ""))


def test_a_cores_chill_counts_for_the_chilled_boss():
    from builder.search import conditions

    base = conditions.chilled_share({})
    assert base == 0 and conditions.chilled_share({"_core_chill": (0.8, "")}) == pytest.approx(0.8)


# --- U98: supports that step per 5 Rage ----------------------------------------------------------------------------------
def test_u98_the_whole_way_from_the_resolve_a_build_whose_rage_swings_is_scored():
    """(MISSING11, POE2T38710: searchb47/out/et3.json stopped here) Assumptions.rage_fraction as Assumptions.wanted calls it: with the main
    skill's name."""
    from builder.search.assumptions import Assumptions

    asked = []

    class Build:
        ctx = SimpleNamespace(request=SimpleNamespace(forbid_ledger_entries=()))
        rage_path, rage_regen = ({4: 0.25, 5: 0.25, 14: 0.5}, "swings"), 0.0

        def call(self, method, **kwargs):
            asked.append(method)
            return {"found": False, "rage": 9.5}

        def main_group(self):
            return {"index": 2, "gems": [{"name": "Boneshatter"}, {"name": "Medved's Felling"}, {"name": "Prototype Seventeen", "enabled": False}]}

    it = Assumptions.__new__(Assumptions)
    it.build = Build()
    mods, notes = it.rage_fraction("Boneshatter")
    assert asked == ["rageFloor"]
    assert (mods, notes) == m8.rage_step_support("Medved's Felling", "Boneshatter", 9.5, {4: 0.25, 5: 0.25, 14: 0.5}) and mods


def test_a_support_steps_over_the_rage_path():
    mods, notes = m8.rage_step_support("Prototype Seventeen", "Rapid Shot", 7.5, {3: 0.5, 12: 0.5})
    assert mods == [] and notes == []  # (0 and 2 steps half the time each: 1 on average, as PoB's floor(7.5 / 5))
    mods, _ = m8.rage_step_support("Prototype Seventeen", "Rapid Shot", 9.0, {4: 0.5, 14: 0.5})
    assert mods == []
    mods, _ = m8.rage_step_support("Medved's Felling", "Boneshatter", 9.5, {4: 0.25, 5: 0.25, 14: 0.5})
    assert mods[0]["value"] == pytest.approx(5 * 0.25) and mods[0]["name"] == "Speed"  # (1.25 steps, PoB 1)
    assert m8.rage_step_support("Medved's Felling", "Boneshatter", 9.5, None) == ([], [])


# --- the Leave No Trace coin --------------------------------------------------------------------------------------------
def test_the_detonator_coin_counts_on_what_detonators_set_off(monkeypatch):
    from builder.preview import infiltrator

    assert m8.DETONATED_LINE.match("Skills detonated by Detonators deal 10% more Damage")
    monkeypatch.setattr(infiltrator, "_detonators", lambda *_: (0.25, 0.5, ["Fire Bolt 0.25/s (a Detonator)",
                                                                             "Fireball 0.50/s (a Detonator by Leave No Trace)"]))
    monkeypatch.setattr(infiltrator, "_gem", lambda *_: {"skillTypes": ["Grenade"]})
    grenade = SimpleNamespace(name="Explosive Grenade", group=1)
    share, how = m8.detonated_part(None, grenade, {"DetonationTime": 2.0}, False)
    assert share == pytest.approx(0.5) and "Fireball" not in how
    assert m8.detonated_part(None, grenade, {"DetonationTime": 2.0}, True)[0] == 1.0  # (the node makes Fireball one)
    mods, _ = m8.detonated_coin(10.0, "Explosive Grenade", share, how)
    assert mods[0]["value"] == pytest.approx(5.0)
    assert m8.detonated_coin(10.0, "Spark", 0.0, "")[0] == []


# --- U120: Deflection from Missing Armour ----------------------------------------------------------------------------------
def test_missing_armour_gives_deflection_while_fully_broken():
    line = ["Gain Deflection Rating equal to 100% of Missing Armour"]
    mods, notes = m8.missing_armour(line, 8000.0, 0.25, "x")
    assert mods[0]["value"] == pytest.approx(2000.0) and "+5,000" in notes[0]["basis"]
    assert m8.missing_armour(line, 8000.0, 0.0, "x")[0] == [] and m8.missing_armour([], 8000.0, 1.0, "x") == ([], [])


# --- U113: Despoliation ----------------------------------------------------------------------------------------------------
def test_empowered_fissures_leave_jagged_ground():
    line = ["Fissures created by Empowered Attacks create Jagged Ground with a radius of 2 metres at the end of the Fissures"]
    up, how = m8.despoliation("Volcanic Fissure", line, 0.125, {})
    assert 0 < up <= 0.5 and "Despoliation" in how  # (one 4 s patch every 8 s, less his walking out)
    assert m8.despoliation("Volcanic Fissure", line, 0.0, {})[0] == 0
    assert m8.despoliation("Earthquake", line, 1.0, {}) == (0.0, "") and m8.despoliation("Volcanic Fissure", [], 1.0, {}) == (0.0, "")


# --- U114: Spring Forest ---------------------------------------------------------------------------------------------------
def test_a_flask_overgrows_the_plants_that_stand():
    assert m8.flask_overgrow_share(0.1, 5.0) == pytest.approx(0.25)
    assert m8.flask_overgrow_share(0.5, 8.0) == pytest.approx(1 - 1 / 8)
    assert m8.flask_overgrow_share(0.0, 8.0) == 0 and m8.flask_overgrow_share(1.0, 0.0) == 0
    share, parts, _ = models.overgrown_share([], {}, [], (0.25, "drinks", "Overgrown where they stand"))
    assert share in (0.0, pytest.approx(0.25)) and (not parts or "drinks" in parts[0])  # (0 under the 0.5 rules)


# --- Dazzle eats the boss's Daze -----------------------------------------------------------------------------------------
def test_dazzle_takes_the_daze_off():
    groups = [{"index": 1, "gems": [{"name": "Ice Strike"}, {"name": "Dazzle"}]}, {"index": 2, "gems": [{"name": "Wind Blast"}]}]
    assert m8.dazzle_hits(groups, "Ice Strike", 4.0, {"Wind Blast": 0.5}) == 4.0
    assert m8.dazzle_hits(groups[1:], "Ice Strike", 4.0, {"Wind Blast": 0.5}) == 0
    assert m8.dazzle_hits(groups, "Wind Blast", 0.5, {"Ice Strike": 3.0}) == 3.0
    assert m8.daze_left(1.0, 4.0, 8.0) == pytest.approx(0.25 / 2.25)  # (0.25 s on, 1 s immune, 1 s to the next Daze)
    assert m8.daze_left(1.0, 0.0, 8.0) == 1.0 and m8.daze_left(0.0, 4.0, 8.0) == 0


def test_the_dazed_box_reads_dazzle():
    from builder.search import conditions

    stats = {"_daze_others": [{"name": "Wind Blast", "uses": 1.0, "types": ["Attack"]}], "_daze": {}, "_main_types": set()}
    line = ["100% chance to Daze on Hit"]
    before = conditions._dazed(line, dict(stats))
    after = conditions._dazed(line, {**stats, "_dazzle": 4.0})
    if before[0]:  # (the line's wording is the box's own to read)
        assert "Dazzle" in after[1] and "Dazzle" not in before[1]


# --- U116: three flask nodes -----------------------------------------------------------------------------------------------
class _FlaskBuild:
    ctx = None
    equipped: dict = {}

    def __init__(self, unreserved=1000.0, alert=0.0):
        self.unreserved, self.stealth_entries = unreserved, {"alert": alert}

    def call(self, name, **_):
        assert name == "stats"
        return {"Life": 1000.0, "LifeUnreserved": self.unreserved, "Mana": 500.0, "ManaUnreserved": 500.0}


CORK = "40% of Life Flask Recovery applied Instantly when on Low Life"
CUP = "Mana Flask Effects are not removed when Unreserved Mana is Filled if used while on Low Mana"
EYE = "30% increased Flask Charges gained on kill from High Alert Enemies"


def test_emergency_cork_counts_only_on_low_life():
    from builder.search import flasks

    healthy = m8.flask_nodes(_FlaskBuild(), flasks.Charges(), [CORK])
    assert flasks.instant_share(healthy, "Life") == 0
    low = m8.flask_nodes(_FlaskBuild(unreserved=300.0), flasks.Charges(), [CORK])
    assert flasks.instant_share(low, "Life") == pytest.approx(0.4) and flasks.instant_share(low, "Mana") == 0
    assert flasks.instant_share(low, "Life", "70% of Recovery applied Instantly") == 1.0
    spent = m8.flask_nodes(_FlaskBuild(), flasks.Charges(life_cost=50.0, life_regen=20.0), [CORK])
    assert flasks.instant_share(spent, "Life") == pytest.approx(0.4)
    assert "0" == m8.flask_node_notes([CORK], healthy)[0]["value"] and m8.flask_node_notes([], low) == []


def test_the_cup_keeps_the_mana_flask_effect():
    from builder.search import flasks

    info = {"kind": "Flask", "manaTotal": 300.0, "duration": 5.0}
    plain = flasks.Charges(mana_cost=30.0, mana_regen=20.0)
    assert flasks.full_pool_cap(info, plain, "Mana") is not None
    kept = m8.flask_nodes(_FlaskBuild(), plain, [CUP])
    assert kept.mana_kept_low and flasks.full_pool_cap(info, kept, "Mana") is None
    assert not m8.flask_nodes(_FlaskBuild(), flasks.Charges(mana_cost=10.0, mana_regen=20.0), [CUP]).mana_kept_low


def test_eye_for_trouble_raises_the_charges_from_kills():
    from builder.search import flasks

    info = {"kind": "Flask"}
    base = flasks.Charges(add_kills=0.1)
    more = m8.flask_nodes(_FlaskBuild(alert=0.5), base, [EYE])
    assert more.alert_kill_inc == pytest.approx(15.0)
    before, after = (flasks.charges_per_second(info, g, "Life") for g in (base, more))
    assert before > 0 and after == pytest.approx(before * 1.15)
    assert m8.flask_nodes(_FlaskBuild(alert=0.5), flasks.Charges(), [EYE]).alert_kill_inc == 0  # (a lone boss gives no kills)


# --- U115: Oath of the Brotherhood -----------------------------------------------------------------------------------------
def test_a_stealth_break_collects_the_remnants_in_presence():
    line = ["Collect all Remnants in your Presence when Stealth breaks"]
    build = SimpleNamespace(stealth_entries={"rate": 0.05}, call=lambda name, **_: {"PresenceRadius": 60.0})
    assert m8.oath_share(build, line, 10.0, distance=3.0)[0] == pytest.approx(0.5)  # (a break every 20 s, 10 s Remnants)
    assert m8.oath_share(build, line, 10.0, distance=7.0)[0] == 0  # (outside your Presence)
    assert m8.oath_share(build, line, 40.0, spread=12.0)[0] == pytest.approx(0.25)
    assert m8.oath_share(build, [], 10.0) == (0.0, "")
    build.stealth_entries = None
    assert m8.oath_share(build, line, 10.0, distance=3.0)[0] == 0
    assert m8.with_oath(0.5, 0.5) == pytest.approx(0.75) and m8.with_oath(0.4, 0.0) == pytest.approx(0.4)


# --- U117: three coins -----------------------------------------------------------------------------------------------------
def test_blocked_hits_grant_guard():
    amount, seconds, how = m8.block_guard(["Gain Guard for 4 seconds equal to 25% of Damage Blocked"], 2000.0, 0.3)
    assert amount == pytest.approx(500.0) and seconds == 4 and "0.300" in how
    assert m8.block_guard(["Gain Guard for 4 seconds equal to 25% of Damage Blocked",
                           "Gain Guard for 4 seconds equal to 12% of Damage Blocked"], 1000.0, 0.3)[0] == pytest.approx(370.0)
    assert m8.block_guard([], 2000.0, 0.3) is None


def test_the_coins_chill_and_cap():
    mods, _ = m8.coin_lines(["Physical Damage from Hits also Contributes to Chill Magnitude"], 0.0, None)
    assert [x["name"] for x in mods] == ["PhysicalCanChill"]
    crit = ["+3.5% to Spell Critical Hit Chance", "Maximum base Critical Hit Chance for Spells is 15%"]
    mods, notes = m8.coin_lines(crit, 13.0, "Comet")
    assert mods[0]["name"] == "CritChance" and mods[0]["value"] == pytest.approx(-1.5) and "-1.50%" == notes[0]["value"]
    assert m8.coin_lines(crit, 9.0, "Spark")[0] == [] and m8.coin_lines(crit, 0.0, "Spark")[0] == []
    worn = [{"source": "item:Weapon 1", "text": "+10% to Critical Hit Chance"}, {"source": "item:Weapon 1", "text": crit[0]},
            {"source": "item:Ring 1", "text": "+2% to Critical Hit Chance"}, {"source": "item:Charm 1", "text": crit[1]}]
    assert m8.spell_crit_texts(worn) == [crit[0], "+2% to Critical Hit Chance", crit[1]]  # (TRAIN194, A67-626: the dagger's own)
    assert m8.coin_lines(crit, 0.0, None) == ([], []) and m8.coin_lines([], 13.0, "Comet") == ([], [])
    assert m8.coin_lines([REAPER_LINE], 0.0, None) == ([], [])  # (its charges and its Reaper's Touch: the tests below)


# --- A67-609: the Reaper coin's charges, and Reaper's Touch on maps ---------------------------------------------------------
REAPER_LINE = "Consume all Power Charges when you enter Stealth to gain equivalent Reaper's Touch"
SLAIN_LINE = "Gain 1 Reaper's Touch per Power of slain Rare or Unique Enemies"


def test_the_reaper_coin_spends_the_power_charges_at_each_stealth_entry():
    from builder.search import conditions
    entries = SimpleNamespace(stealth_entries={"rate": 0.25})
    assert m8.reaper_entries(entries, [REAPER_LINE]) == 0.25 and m8.reaper_entries(entries, []) == 0
    assert m8.reaper_entries(SimpleNamespace(), [REAPER_LINE]) == 0  # (no Stealth: nothing spent)
    stats = {"PowerChargesMax": 3, "PowerChargesDuration": 15, "_consumers": {"Power": {conditions.REAPER: 0.25}}}
    count, basis = conditions._charges_held("Power")(["Gain a Power Charge every 2 seconds"], stats)
    assert count == pytest.approx(1.0) and "the Reaper coin (each Stealth entry) consume all every 4 s" in basis
    assert stats["_consume_all"]["Power"][conditions.REAPER][0] == pytest.approx(0.5)  # (2 an entry)
    without = conditions._charges_held("Power")(["Gain a Power Charge every 2 seconds"],
                                                {"PowerChargesMax": 3, "PowerChargesDuration": 15})[0]
    assert without > 2.5  # (what still counted as held before)


SHARES = {"Normal": 0.5, "Magic": 0.3, "Rare": 0.2}


def _touch(damage, targets, uses=2.0, **gains):
    return m8.touch_ratio(SHARES, 6.0, 70_000.0, damage, uses, targets, 2.0, m8.TouchGains(**gains))


def test_a_reapers_touch_saves_the_life_of_a_normal_or_magic_monster():
    ratio, gained, share = _touch(30_000.0, 1.0, slain=1.0)
    assert ratio > 1.3 and gained > 0 and 0.5 < share <= 1
    assert _touch(30_000.0, 1.0) == (1.0, 0.0, 0.0)  # (no source)
    assert _touch(3e6, 1.0, slain=1.0)[0] == pytest.approx(1.0)  # (one Hit kills each of them anyway)
    assert _touch(30_000.0, 1.0, slain=2.0)[2] >= share  # (Deathblow beside the notable)
    once = _touch(30_000.0, 1.0, coin=3.0, entry=60.0)
    assert once[0] < _touch(30_000.0, 1.0, coin=3.0, entry=6.0)[0]  # (a rarer Stealth entry, fewer kills)


def test_the_rare_sets_the_pace_of_a_wide_skill():
    """(A67-612) Six targets at 15,000 a second: the touches can't kill the Rare, so the pack falls little sooner."""
    narrow, wide = _touch(15_000.0, 1.0, slain=1.0)[0], _touch(15_000.0, 6.0, slain=1.0)[0]
    assert 1.0 < wide < 1.15 < narrow  # (x1.45 before for the clear, where the auditor's played packs give x1.09)
    from builder.search import objective as ob

    score = ob.PACK_SIZE / 6.0 * (ob.MONSTER_LIFE / 15_000.0 + 1 / 2.0)
    factor = m8.touch_factor(wide, 15_000.0, 6.0, 2.0)
    assert ob.PACK_SIZE / 6.0 * (ob.MONSTER_LIFE / (15_000.0 * factor) + 1 / 2.0) == pytest.approx(score / wide)
    assert m8.touch_factor(1.0, 15_000.0, 6.0, 2.0) == pytest.approx(1.0)


def test_every_source_of_reapers_touch_counts():
    for source in ({"slain": 1.0}, {"unarmed": 1.0}, {"coin": 3.0, "entry": 5.0}, {"chords": True}, {"streak": True}):
        ratio, gained, share = _touch(20_000.0, 2.0, **source)
        assert ratio > 1 and gained > 0 and share > 0, source
    area = m8._area(tuple(SHARES.items()), 6.0, 1000.0)
    fight, gained, _ = m8._play_area(area, 25_000.0, 10_000.0, 2.0, 1.0, 2.0, m8.TouchGains(streak=True), True)
    assert gained == 20  # (once an area)
    fight, gained, _ = m8._play_area(area, 25_000.0, 10_000.0, 2.0, 1.0, 2.0, m8.TouchGains(chords=True), True)
    assert gained == pytest.approx(4 / 7 * 2 * fight, abs=2.1)  # (4 every 7 uses)
    assert m8._play_area(area, 25_000.0, 10_000.0, 2.0, 1.0, 20.0, m8.TouchGains(streak=True), True)[2] <= 20
    lines = m8.touch_lines([{"source": "item:Weapon 1", "text": SLAIN_LINE}], {"Reaper's Touch"})
    assert lines["slain"] == 2  # (Deathblow and the notable the tool holds itself)
    tree = {"source": "passive:Reaper's Touch", "text": SLAIN_LINE}
    assert m8.touch_lines([tree], {"Reaper's Touch"})["slain"] == 1


@pytest.mark.parametrize("mapping", [False, True])
def test_reapers_touch_counts_on_maps_only(monkeypatch, mapping):
    from builder.preview import assassin
    from builder.search import conditions
    monkeypatch.setattr(assassin, "allocated", lambda build: frozenset())
    seen = {"CombinedDPS": 20_000.0, "TotalDPS": 20_000.0, "AverageDamage": 10_000.0, "Speed": 2.0, "EffectiveMovementSpeedMod": 1.3}
    build = SimpleNamespace(boss_stats={recovery.MAPPING_KEY: 80.0} if mapping else {}, call=lambda name, **_: dict(seen),
                            consume_all={"Power": {conditions.REAPER: (0.5, 0.25, "x")}})
    entries, main = [{"source": "item:Coin", "text": REAPER_LINE}], SimpleNamespace(name="Spark")
    note = m8.reapers_touch(build, main, entries, {"Spell"})[0]
    if not mapping:
        assert note["value"] == 0 and "Unique" in note["basis"] and objective.CLEAR_ADDED_NOTE not in note
        return
    assert note[objective.CLEAR_ADDED_NOTE] > 0 and "Reaper coin's 2.0 Power Charges every 4.0 s" in note["basis"]
    assert m8.reapers_touch(build, main, [], {"Spell"}) == []
    seen.update({"TotalDPS": 0.0, "AverageDamage": 0.0})
    assert objective.CLEAR_ADDED_NOTE not in m8.reapers_touch(build, main, entries, {"Spell"})[0]  # (no Hits)


def test_a_spells_base_crit_is_read_from_the_game():
    from builder.search import live_stats

    assert live_stats.value("SparkPlayer", "SpellCritChance", 0.0) > 0
    assert live_stats.value("NoSuchSkill", "SpellCritChance", 0.0) == 0


# --- Covered in Ash under 1.0 ----------------------------------------------------------------------------------------------
def test_spirits_cover_the_boss_in_ash():
    mods, notes = m8.ash_cover(1.5, "x", 12.0)
    assert mods[0]["name"] == "SelfIgniteChance" and mods[0]["value"] == pytest.approx(50.0) and mods[0]["enemy"]
    assert "100%" in notes[0]["basis"]
    assert m8.ash_cover(4.0, "x", 12.0)[0][0]["value"] == pytest.approx(100.0) and m8.ash_cover(0.0, "x", 12.0) == ([], [])


def test_covered_in_ash_is_no_fire_damage_taken_in_1_0(monkeypatch):
    from builder import rules10
    from builder.search import conditions

    monkeypatch.setattr(conditions, "debuff_uptime", lambda var: lambda lines, stats: (True, "a line", 0.6))
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert conditions.ash_box([], {})[0] is True
    monkeypatch.setattr(rules10, "on", lambda: True)
    value, how = conditions.ash_box([], {})[:2]
    assert value == 0 and "Flammability" in how
