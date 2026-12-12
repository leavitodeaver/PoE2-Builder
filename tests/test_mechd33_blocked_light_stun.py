"""(MECHD33 turn 5; the manager 10 Dec 12:58 (2)) a Blocked hit still Light Stuns you (KeywordPopups Block, patch 0.2.0
153-155, poe2db Block / Light_Stun), except with the shield raised (recovery._light_stuns_raised's window)."""
import pytest

from builder.search import boss_hits, recovery


def _stats(**more):
    name = boss_hits.boss_name({})
    sizes = boss_hits.config_vars(name)
    stats = {f"{t}TakenHit": float(sizes.get(f"enemy{t}Damage", 0)) * 0.5 for t in boss_hits.TYPES}
    return {**stats, "StunThreshold": 4000.0, "enemySkillTime": 1.0, "_onyou_cadence": "defence", **more}


def test_blocked_hits_count_for_stun_but_not_evaded_or_avoided_ones():
    plain = _stats(EvadeChance=20.0)
    blocking = _stats(EvadeChance=20.0, EffectiveBlockChance=50.0)
    assert boss_hits.stun_land_share(blocking) == pytest.approx(boss_hits.stun_land_share(plain))
    assert boss_hits.land_share(blocking) < boss_hits.land_share(plain)  # (damage: Block still prevents it)
    u, _ = boss_hits.shares(plain)
    assert boss_hits.stun_land_share(plain) == pytest.approx(u + (1 - u) * 0.8)
    avoided = _stats(EvadeChance=20.0, AvoidAllDamageFromHitsChance=30.0)
    assert boss_hits.stun_land_share(avoided) == pytest.approx(boss_hits.stun_land_share(plain) * 0.7)


def test_block_no_longer_hides_light_stuns():
    plain, _ = recovery._light_stuns(_stats())
    blocking, _ = recovery._light_stuns(_stats(EffectiveBlockChance=50.0))
    if plain <= 0:
        pytest.skip("the default boss's hits don't Light Stun at this threshold")
    assert blocking == pytest.approx(plain)
    # the counted hits ignore Block for stuns; the ailment counts (no flag) still drop the blocked hits
    red, rest = boss_hits.kind_land_parts(_stats(EffectiveBlockChance=50.0), "Physical")
    red2, rest2 = boss_hits.kind_land_parts(_stats(EffectiveBlockChance=50.0, _onyou_blocked_stuns=True), "Physical")
    assert rest2 > rest


def test_the_raised_shield_window_still_has_blocked_hits_not_light_stunning():
    stats = _stats(EffectiveBlockChance=30.0, _raised_share=0.5)
    plain, _ = recovery._light_stuns(stats)
    raised, _ = recovery._light_stuns({**stats, "EvadeChance": 0.0, "EffectiveBlockChance": 100.0,
                                       "_onyou_blocked_stuns": False})
    assert raised < plain or plain == 0.0
    blended, how = recovery._light_stuns_raised(stats)
    if plain > 0:
        assert blended < plain and "Raise Shield raised" in how
