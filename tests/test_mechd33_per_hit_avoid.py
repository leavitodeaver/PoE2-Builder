"""(MECHD33 turn 4; the manager 10 Dec 11:44 (2)) the per-hit readers read the build's avoidance where the game applies
it before the effect: damage avoided deals nothing, so it stuns nothing and inflicts no ailment (boss_hits' avoidance
note: KeywordPopups Stun / LightStun / HeavyStun and the ailments, by the damage dealt)."""
import pytest

from builder.search import boss_hits, recovery


def _sizes():
    name = boss_hits.boss_name({})
    shares, sizes = boss_hits.type_shares(name), boss_hits.config_vars(name)
    return shares, {t: float(sizes.get(f"enemy{t}Damage", 0)) for t in boss_hits.TYPES}


def _plain(e):
    return {f"{t}TakenHit": e[t] * 0.5 for t in boss_hits.TYPES}


def test_a_types_avoidance_cuts_the_hits_that_can_inflict_its_ailment():
    shares, e = _sizes()
    stats = _plain(e)
    for t in boss_hits.TYPES:
        share, size = boss_hits.kind_hit({**stats, f"Avoid{t}DamageChance": 40.0}, t)
        assert share == pytest.approx(shares[t] * 0.6)
        assert size == pytest.approx(e[t] * 0.5)  # (the part that lands is whole)
    # capped at PoB's AvoidChanceCap 75
    assert boss_hits.kind_hit({**stats, "AvoidColdDamageChance": 100.0}, "Cold")[0] == pytest.approx(shares["Cold"] * 0.25)


def test_a_types_avoidance_shrinks_its_part_of_the_stun_sizes():
    shares, e = _sizes()
    stats = _plain(e)
    avoided = {**stats, "AvoidPhysicalDamageChance": 50.0}
    light = recovery.light_stun_sizes(avoided)
    assert light["Physical"] == pytest.approx(e["Physical"] * 0.5 * 0.5)
    assert light["Fire"] == pytest.approx(e["Fire"] * 0.5)
    heavy = {t: size for t, _, size in recovery.shifted_hit_sizes(avoided)}
    assert heavy["Physical"] == pytest.approx(e["Physical"] * 0.5 * recovery.PHYSICAL_STUN_MORE * 0.5)


def test_whole_hit_avoidance_reaches_the_per_use_counts_and_heavy_stun():
    shares, e = _sizes()
    stats = {**_plain(e), "StunThreshold": 1000.0, "EvadeChance": 20.0}
    red, rest = boss_hits.kind_land_parts(stats, "Physical")
    red2, rest2 = boss_hits.kind_land_parts({**stats, "AvoidAllDamageFromHitsChance": 30.0}, "Physical")
    assert red2 == red  # (the red-flash SHARE: callers avoid it by moving)
    assert rest2 == pytest.approx(rest * 0.7)
    assert boss_hits.kind_land_share({**stats, "AvoidAllDamageFromHitsChance": 30.0}, "Physical") == pytest.approx(
        (red + rest) * 0.7)
    plain, _ = recovery.heavy_buildups(stats)
    cut, _ = recovery.heavy_buildups({**stats, "AvoidAllDamageFromHitsChance": 30.0})
    assert [b for _, b in cut] == pytest.approx([b for _, b in plain])
    assert [w for w, _ in cut] == pytest.approx([w * 0.7 for w, _ in plain])


def test_the_elemental_barriers_covered_hits_lose_the_avoided_ones():
    shares, e = _sizes()
    stats = _plain(e)
    elements = recovery.AEGIS_ELEMENTS
    full = boss_hits.kinds_share(stats, elements)
    cut = boss_hits.kinds_share({**stats, "AvoidFireDamageChance": 50.0}, elements)
    assert cut == pytest.approx(full - shares["Fire"] * 0.5)


def test_no_avoidance_reads_as_before():
    shares, e = _sizes()
    stats = _plain(e)
    for t in boss_hits.TYPES:
        assert boss_hits.kind_hit(stats, t) == (shares[t], e[t] * 0.5)
    assert recovery.light_stun_sizes(stats) == {t: e[t] * 0.5 for t in boss_hits.TYPES}
