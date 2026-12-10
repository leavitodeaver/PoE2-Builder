"""(MECHD33; POBA4 batch 31) "X damage taken as Y": PoB's {Type}TakenHit holds every source type's moved part, so each
destination's weight in one average boss hit is the source-weighted mean (boss_hits.taken_weights), not the destination
type's own share of the boss's hits."""
import pytest

from builder.search import boss_hits, objective


def _boss():
    shares = boss_hits.type_shares(boss_hits.boss_name({}))
    sizes = boss_hits.config_vars(boss_hits.boss_name({}))
    # a source type the boss deals, a destination it deals less (or none) of
    src = max(boss_hits.TYPES, key=lambda t: shares[t] * (sizes.get(f"enemy{t}Damage", 0) > 0))
    dst = min((t for t in boss_hits.TYPES if t != src), key=lambda t: shares[t])
    return shares, sizes, src, dst


def test_no_shift_is_type_shares_exactly():
    stats = {f"{t}TakenHit": 100.0 for t in boss_hits.TYPES}
    assert boss_hits.taken_weights(stats) == boss_hits.type_shares(boss_hits.boss_name({}))


def test_a_moved_part_weighs_as_its_source():
    shares, sizes, src, dst = _boss()
    assert shares[src] > shares[dst]
    e_src, e_dst = sizes[f"enemy{src}Damage"], sizes.get(f"enemy{dst}Damage", 0)
    # half of src's damage taken as dst, everything kept (mitigation 1): TakenHit = TakenDamage
    stats = {f"{t}TakenHit": float(sizes.get(f"enemy{t}Damage", 0)) for t in boss_hits.TYPES}
    stats[f"{src}TakenHit"] = e_src * 0.5
    stats[f"{dst}TakenHit"] = e_dst + e_src * 0.5
    stats[f"DamageShift{src}To{dst}"] = 50.0
    stats[f"DamageShift{src}To{src}"] = 50.0
    weights = boss_hits.taken_weights(stats)
    assert weights[src] == pytest.approx(shares[src])
    want = (e_dst * shares[dst] + 0.5 * e_src * shares[src]) / (e_dst + 0.5 * e_src)
    assert weights[dst] == pytest.approx(want)
    # the expected damage of one hit is unchanged by a shift with nothing mitigated: sum_s w_s E_s
    plain = sum(shares[t] * sizes.get(f"enemy{t}Damage", 0) for t in boss_hits.TYPES)
    assert boss_hits.type_taken(stats) == pytest.approx(plain)
    # the old reading (destination weight) undercounted it here
    old = sum(stats[f"{t}TakenHit"] * shares[t] for t in boss_hits.TYPES)
    assert old < plain
    taken, _, _ = objective.boss_taken({**stats, "enemySkillTime": 1.0})
    plain_taken, _, _ = objective.boss_taken({f"{t}TakenHit": float(sizes.get(f"enemy{t}Damage", 0))
                                              for t in boss_hits.TYPES} | {"enemySkillTime": 1.0})
    assert sum(taken.values()) == pytest.approx(sum(plain_taken.values()))


def test_per_type_avoidance_cuts_that_types_weight_capped_at_75():
    name = boss_hits.boss_name({})
    shares = boss_hits.type_shares(name)
    weights = boss_hits.taken_weights({"AvoidColdDamageChance": 40.0, "AvoidFireDamageChance": 90.0})
    assert weights["Cold"] == pytest.approx(shares["Cold"] * 0.6)
    assert weights["Fire"] == pytest.approx(shares["Fire"] * 0.25)  # (PoB's AvoidChanceCap 75)
    assert weights["Physical"] == pytest.approx(shares["Physical"])


def test_whole_hit_avoidance_lowers_the_landed_share():
    from builder.search import models

    base = {"EvadeChance": 30.0, "EffectiveBlockChance": 20.0}
    plain = boss_hits.land_share(base)
    assert boss_hits.land_share({**base, "AvoidAllDamageFromHitsChance": 20.0}) == pytest.approx(plain * 0.8)
    projectile = models.projectile_share(base)[0]
    assert boss_hits.land_share({**base, "AvoidProjectilesChance": 33.0}) == pytest.approx(plain * (1 - 0.33 * projectile))
