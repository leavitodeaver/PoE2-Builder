"""MECHD10 (AUDIT48 A48-1, A48-2, A48-10): the build's Electrocute / Heavy Stun / Light Stuns stop the boss acting (the
bridge's boss action speed, beside Freeze), the build's holds keep it from moving (bosses.relocations), the worst case's
forced moves take the build's Slows and stops, and the forced-move roll takes the build's faster Dodge Roll."""
from __future__ import annotations

import faulthandler

import pytest

from builder.search import boss_hits, bosses, models

W = bosses.WORST
STUNNER = {"_boss": W, "Speed": 2.0, "HitChance": 100, "CritChance": 0, "ElectrocuteBuildupAvg": 20,
           "HeavyStunBuildupAvg": 15, "_main_types": {"Attack"}}


def test_act_stops_join_electrocute_and_heavy_stun_as_independent_stops_and_leave_freeze_to_the_bridge():
    e = models.immobilised_share(STUNNER, "Electrocute")[0]
    h = models.heavy_stunned_share(STUNNER)[0]
    assert e > 0 and h > 0
    share, how = bosses.act_stops(STUNNER)
    assert share == pytest.approx(1 - (1 - e) * (1 - h))
    assert "Electrocute" in how and "Heavy Stun" in how
    frozen = {**STUNNER, "FreezeBuildupAvg": 30}
    assert bosses.act_stops(frozen)[0] == pytest.approx(share)  # (Freeze: the bridge's own stop, mechFreezeShare)
    assert bosses.held_share(frozen)[0] > share  # (but a Frozen boss can't move)
    assert bosses.act_stops({"_boss": W}) == (0.0, "")  # (a bare boss: no build in the stats)


def test_zarokh_cant_be_electrocuted_so_only_the_heavy_stun_stops_it():
    zarokh = {**STUNNER, "_boss": "Zarokh, the Temporal"}
    assert models.immobilised_share(zarokh, "Electrocute")[0] == 0
    assert bosses.act_stops(zarokh)[0] == pytest.approx(models.heavy_stunned_share(zarokh)[0])


def test_relocations_fall_with_the_share_the_build_holds_the_boss_but_not_the_skills_ceiling():
    plain = bosses.relocations({"_boss": W}, gain=False)[0]
    held = bosses.held_share(STUNNER)[0]
    assert 0 < held < 1
    assert bosses.relocations(STUNNER, gain=False)[0] == pytest.approx(plain * (1 - held))
    assert bosses.relocations(STUNNER, "skills")[0] == bosses.relocations({"_boss": W}, "skills")[0]
    assert bosses.still_there(STUNNER, 2.0, 4.0)[0] > bosses.still_there({"_boss": W}, 2.0, 4.0)[0]
    # a reader that already holds the boss for one ailment leaves it out; a precomputed share is taken as given
    frozen = {**STUNNER, "FreezeBuildupAvg": 30}
    assert bosses.held_share({**frozen, bosses.HELD_SKIP: ("Freeze",)})[0] == pytest.approx(held)
    assert bosses.relocations({"_boss": W, bosses.HELD_INPUT: (0.5, "given")}, gain=False)[0] == pytest.approx(plain / 2)


def test_the_worst_cases_forced_moves_take_the_builds_slows_and_stops():
    plain = boss_hits.red_flash_rate({"_boss": W})[0]
    every = bosses.defence_hit_every(W)
    assert boss_hits.red_flash_rate({"_boss": W, "enemySkillTime": every})[0] == pytest.approx(plain)
    slowed = boss_hits.red_flash_rate({"_boss": W, "enemySkillTime": every / 0.8})[0]
    assert slowed == pytest.approx(plain * 0.8)  # (a boss stopped 20% of the fight makes 20% fewer forced moves)


def test_the_forced_move_roll_takes_the_builds_faster_dodge_roll():
    assert boss_hits.red_flash_avoid_seconds({"_texts": []})[0] == boss_hits.RED_FLASH_AVOID_SECONDS
    seconds, how = boss_hits.red_flash_avoid_seconds({"_texts": ["30% faster Dodge Roll"]})
    assert seconds == pytest.approx(boss_hits.RED_FLASH_AVOID_SECONDS / 1.3)
    assert "faster" in how
    base = boss_hits.red_flash_time_share({"_boss": W})[0]
    fast = boss_hits.red_flash_time_share({"_boss": W, "_texts": ["30% faster Dodge Roll"]})[0]
    assert fast == pytest.approx(base / 1.3)


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_the_bridge_stops_the_boss_for_the_electrocute_and_heavy_stun_share_beside_freeze(engine):
    """bridge.lua installBossSlow: speed x (1 - mechFreezeShare) x (1 - mechStopShare)."""
    from builder.search import conditions

    engine.call("newBuild")
    plain = engine.call("setConfig", vars={"conditionEnemyFrozen": False}, fields=["enemySkillTime"])["stats"]
    stopped = engine.call("setConfig", vars={bosses.STOP_SHARE_INPUT: 0.25}, fields=["enemySkillTime"])["stats"]
    assert stopped["enemySkillTime"] == pytest.approx(plain["enemySkillTime"] / 0.75, rel=1e-3)
    both = engine.call("setConfig", vars={"conditionEnemyFrozen": True, conditions.FREEZE_SHARE_INPUT: 0.2},
                       fields=["enemySkillTime"])["stats"]
    assert both["enemySkillTime"] == pytest.approx(plain["enemySkillTime"] / (0.75 * 0.8), rel=1e-3)
    engine.call("setConfig", vars={"conditionEnemyFrozen": False, conditions.FREEZE_SHARE_INPUT: False,
                                   bosses.STOP_SHARE_INPUT: False})
    back = engine.call("setConfig", vars={}, fields=["enemySkillTime"])["stats"]
    assert back["enemySkillTime"] == pytest.approx(plain["enemySkillTime"], rel=1e-3)


# (MECHD10 turn 2) Time Freeze, Pin that stops actions, Stun Duration on Light Stuns, boss skills' crit / projectile

def test_time_freeze_pressed_on_cooldown_stops_the_boss_for_its_duration_halved_per_earlier_freeze_in_30_s():
    row = {"name": "Time Freeze", "duration": 3.0, "cooldown": 55.5, "castTime": 0.7, "speed": 1 / 55.5}
    share, presses, action, how = bosses.time_freeze_stop(row)
    assert share == pytest.approx(3.0 / 55.5) and presses == pytest.approx(1 / 55.5) and action > 0
    fast = bosses.time_freeze_stop({**row, "cooldown": 20.0})[0]  # (one earlier Freeze within 30 s: halved)
    assert fast == pytest.approx(1.5 / 20.0)
    chained = bosses.time_freeze_stop(row, chains=True)[0]  # (Temporal Chains: 25% slower expiry, halved on a Unique)
    assert chained == pytest.approx(3.0 / (1 - 0.125) / 55.5)
    assert bosses.time_freeze_stop({**row, "duration": 0})[0] == 0


def test_a_time_freeze_the_resolver_read_joins_the_stops_and_the_hold():
    plain = bosses.act_stops(STUNNER)[0]
    frozen = {**STUNNER, bosses.TIME_FREEZE_INPUT: (0.1, "Time Freeze")}
    assert bosses.act_stops(frozen)[0] == pytest.approx(1 - (1 - plain) * 0.9)
    assert bosses.held_share(frozen)[0] == pytest.approx(1 - (1 - bosses.held_share(STUNNER)[0]) * 0.9)


def test_pinned_enemies_cannot_perform_actions_adds_the_pin_to_the_stops():
    pinner = {**STUNNER, "PinBuildupAvg": 25}
    pin = models.immobilised_share(pinner, "Pin")[0]
    assert pin > 0
    without = bosses.act_stops(pinner)
    with_line = bosses.act_stops({**pinner, "_texts": ["Pinned enemies cannot perform actions"]})
    assert "Pin " in with_line[1] and "Pin " not in without[1]
    assert with_line[0] > without[0]


def test_stun_duration_lines_lengthen_the_bosss_light_stuns():
    assert bosses.light_stun_seconds({})[0] == bosses.LIGHT_STUN_S
    assert bosses.light_stun_seconds({"_texts": ["30% increased Stun Duration"]})[0] == pytest.approx(0.65)
    both = {"_texts": ["20% increased Stun Duration on Enemies", "50% chance to double Stun Duration"]}
    assert bosses.light_stun_seconds(both)[0] == pytest.approx(0.5 * 1.2 * 1.5)


def test_boss_skills_carry_their_crit_chance_and_projectile_flag():
    assert bosses.skill_crit("GSDemonClawBossFireballImpact")[0] == 5
    assert bosses.skill_crit("EAADemonClawBossChasmShenanigans")[0] is None  # (an attack on the monster's own crit)
    assert bosses.skill_is_projectile("MPSDemonClawBossFireball")[0]
    assert not bosses.skill_is_projectile("MASDemonClawBossDoubleSlash")[0]  # (typed Projectile only: a melee row)
    rows = bosses.skill_defence_fields("Arbiter of Ash")
    assert rows and all({"crit", "projectile"} <= set(r) for r in rows)
