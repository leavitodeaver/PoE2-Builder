"""(MECHD33 turn 4; the manager 10 Dec 11:44 (1)) the per-hit readers after "taken as": Light Stun reads each SOURCE
type's whole hit, Sorcery Ward's barrier counts the hits carrying a covered part, and the ailments on you roll on every
hit carrying their type (the type taken, as PoB: boss_hits.type_parts' note)."""
import pytest

from builder.search import boss_hits, recovery

KEPT = 0.5  # (every type's mitigation in these readings)


def _sizes():
    name = boss_hits.boss_name({})
    shares, sizes = boss_hits.type_shares(name), boss_hits.config_vars(name)
    return shares, {t: float(sizes.get(f"enemy{t}Damage", 0)) for t in boss_hits.TYPES}


def _shifted(e, src="Physical", dst="Lightning", pct=50.0):
    """PoB's TakenHit with `pct` of `src` taken as `dst`, every type kept KEPT."""
    stats = {f"{t}TakenHit": e[t] * KEPT for t in boss_hits.TYPES}
    stats[f"{src}TakenHit"] = e[src] * (1 - pct / 100) * KEPT
    stats[f"{dst}TakenHit"] = (e[dst] + e[src] * pct / 100) * KEPT
    stats[f"DamageShift{src}To{dst}"], stats[f"DamageShift{src}To{src}"] = pct, 100 - pct
    return stats


def _need(shares, e, *types):
    if any(e[t] <= 0 or shares[t] <= 0 for t in types):
        pytest.skip("the default boss lacks a hit of " + ", ".join(types))


def test_no_shift_reads_exactly_as_before():
    shares, e = _sizes()
    stats = {f"{t}TakenHit": e[t] * KEPT for t in boss_hits.TYPES}
    for t in boss_hits.TYPES:
        assert boss_hits.kind_hit(stats, t) == (shares[t], e[t] * KEPT)
    assert recovery.light_stun_sizes(stats, 0.8) == {t: e[t] * KEPT * 0.8 for t in boss_hits.TYPES}
    assert boss_hits.kinds_share(stats, recovery.AEGIS_ELEMENTS) == pytest.approx(
        sum(shares[t] for t in recovery.AEGIS_ELEMENTS))


def test_an_ailment_rolls_on_every_hit_carrying_its_type():
    shares, e = _sizes()
    _need(shares, e, "Physical")
    stats = _shifted(e)
    share, size = boss_hits.kind_hit(stats, "Lightning")
    carriers = {"Physical": e["Physical"] * 0.5 * KEPT}
    if shares["Lightning"] > 0 and e["Lightning"] > 0:
        carriers["Lightning"] = e["Lightning"] * KEPT
    assert share == pytest.approx(sum(shares[s] for s in carriers))
    # the expected Lightning damage of a boss hit is kept: rate x size = sum over sources of share x part
    assert share * size == pytest.approx(sum(shares[s] * v for s, v in carriers.items()))
    # Shock on you now has a source wherever Physical is taken as Lightning
    rate, _ = boss_hits.ailment_rate({**stats, "AilmentThreshold": 1000.0}, "Shock", 1.0)
    assert rate > 0


def test_light_stun_reads_the_physical_sources_whole_hit():
    shares, e = _sizes()
    _need(shares, e, "Physical")
    stats = _shifted(e, dst="Fire")
    sizes = recovery.light_stun_sizes(stats)
    # the Physical-source hit: its Physical half x2 and its Fire half x1, in stuns_taken_base's units (its x2 taken off)
    whole = e["Physical"] * KEPT * (0.5 * recovery.PHYSICAL_STUN_MORE + 0.5)
    assert sizes["Physical"] * recovery.PHYSICAL_STUN_MORE == pytest.approx(whole)
    assert sizes["Fire"] == pytest.approx(e["Fire"] * KEPT)  # (the Fire-source hit keeps its own size)
    # the destination reading (the old one) gave the Physical hit only its Physical half
    old = stats["PhysicalTakenHit"]
    assert sizes["Physical"] > old
    weights = {t: shares[t] for t in boss_hits.TYPES}
    threshold = whole * 1.5  # (a big hit's chance below 100%: the size moves the chance)
    new, _ = recovery.stuns_taken_base({"StunThreshold": threshold}, sizes, weights, 1.0)
    was, _ = recovery.stuns_taken_base({"StunThreshold": threshold},
                                       {t: stats[f"{t}TakenHit"] for t in boss_hits.TYPES}, weights, 1.0)
    assert new > was


def test_the_elemental_barrier_counts_physical_hits_taken_partly_as_fire():
    shares, e = _sizes()
    _need(shares, e, "Physical")
    stats = _shifted(e, dst="Fire")
    elemental = sum(shares[t] for t in recovery.AEGIS_ELEMENTS)
    # every Physical-source hit now carries a Fire part (the shares are of skills, a two-type skill in each: LOW)
    covered = sum(shares[t] for t in recovery.AEGIS_ELEMENTS if e[t] > 0) + shares["Physical"]
    assert boss_hits.kinds_share(stats, recovery.AEGIS_ELEMENTS) == pytest.approx(covered)
    assert covered > elemental or not any(e[t] > 0 for t in recovery.AEGIS_ELEMENTS)
    # the barrier's absorbed share follows: more, smaller covered hits than the type shares said
    taken = {t: stats[f"{t}TakenHit"] * shares[t] for t in boss_hits.TYPES}
    with_shift = recovery.aegis_taken({**stats, "sharedElementalAegis": 2000.0}, taken, 1.0)
    without = recovery.aegis_taken({k: v for k, v in stats.items() if not k.startswith("DamageShift")}
                                   | {"sharedElementalAegis": 2000.0}, taken, 1.0)
    assert with_shift != without


def test_the_hit_counters_count_each_boss_hit_once_after_a_shift():
    """(_light_stuns / landed_hits sum ailment_hits over the types: by SOURCE type, so a hit carrying two types after a
    shift counts once; the ailment readers count the hits carrying their type)"""
    shares, e = _sizes()
    _need(shares, e, "Physical")
    stats = {**_shifted(e), "_onyou_cadence": "defence", "enemySkillTime": 1.0}
    plain = {**{f"{t}TakenHit": e[t] * KEPT for t in boss_hits.TYPES}, "_onyou_cadence": "defence", "enemySkillTime": 1.0}

    def total(read):
        return sum(boss_hits.ailment_hits(read, t)[0] for t in boss_hits.TYPES)

    assert total({**stats, "_onyou_source": True}) == pytest.approx(total(plain))
    assert total(stats) > total(plain)  # (carried: the Physical hits also carry Lightning)
