"""(MECHD33; POBA4 batch 31) "X Damage from Hits taken as Y" in real PoB: the bridge sends PoB's damage-shift entries
with any {Type}TakenHit reading, and boss_hits.type_taken weights the moved part by its SOURCE type's share of the boss's
hits (worked out here independently from PoB's own EnemyDamage / TakenDamage / TakenHit)."""
import pytest

from builder.search import boss_hits

SHIFT = "50% of Physical Damage from Hits taken as Fire Damage"


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _search(engine, main: str):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def test_taken_as_is_weighted_by_its_source_type(engine):
    build = _search(engine, "Fireball").build
    types = boss_hits.TYPES
    fields = [*(f"{t}TakenHit" for t in types), *(f"{t}TakenDamage" for t in types), *(f"{t}EnemyDamage" for t in types)]
    plain = build.call("stats", fields=fields)
    assert not any(k.startswith("DamageShift") for k in plain)  # (no shift line: no shift field)
    build.call("setConfig", vars={"customMods": SHIFT}, fields=[])
    try:
        stats = build.call("stats", fields=fields)
    finally:
        build.call("setConfig", vars={"customMods": "nil"}, fields=[])
    print({k: v for k, v in stats.items() if k.startswith("DamageShift")})
    assert stats.get("DamageShiftPhysicalToFire") == pytest.approx(50)
    assert stats.get("DamageShiftPhysicalToPhysical") == pytest.approx(50)
    shares = boss_hits.type_shares(boss_hits.boss_name(stats))
    enemy = {t: float(stats.get(f"{t}EnemyDamage") or 0) for t in types}
    if enemy["Physical"] <= 0:
        pytest.skip("the boss config deals no Physical damage")
    kept = {t: (float(stats[f"{t}TakenHit"]) / float(stats[f"{t}TakenDamage"])
                if float(stats.get(f"{t}TakenDamage") or 0) > 0 else 0.0) for t in types}
    shift = boss_hits.shift_table(stats)
    want = sum(shares[s] * enemy[s] * shift[s][d] / 100 * kept[d] for s in types for d in types)
    got = boss_hits.type_taken(stats)
    old = sum(float(stats[f"{t}TakenHit"]) * shares[t] for t in types)
    print(f"source-weighted {got:.1f} (independent {want:.1f}); destination-weighted (before) {old:.1f}")
    assert got == pytest.approx(want, rel=1e-3)


def test_avoidance_reaches_the_boss_hit_readers(engine):
    """(MECHD33; POBA4 ranks 496 / 601 / 605 / 606 / 611) PoB's avoid chances come with any TakenHit / EvadeChance reading,
    and cut boss_hits.type_taken (per type) and land_share (whole hits)."""
    build = _search(engine, "Fireball").build
    fields = ["EvadeChance", "EffectiveBlockChance", *(f"{t}TakenHit" for t in boss_hits.TYPES)]
    plain = build.call("stats", fields=fields)
    lines = "\n".join(["40% chance to Avoid Cold Damage from Hits", "20% chance to Avoid All Damage from Hits",
                       "33% chance to avoid Projectiles"])
    build.call("setConfig", vars={"customMods": lines}, fields=[])
    try:
        stats = build.call("stats", fields=fields)
    finally:
        build.call("setConfig", vars={"customMods": "nil"}, fields=[])
    print({k: v for k, v in stats.items() if k.startswith("Avoid")})
    assert stats.get("AvoidColdDamageChance") == pytest.approx(40)
    weights = boss_hits.taken_weights(stats)
    shares = boss_hits.type_shares(boss_hits.boss_name(stats))
    assert weights["Cold"] == pytest.approx(shares["Cold"] * 0.6)
    if "AvoidAllDamageFromHitsChance" in stats:
        assert boss_hits.land_share(stats) < boss_hits.land_share(plain)
    else:
        print("PoB parsed no 'Avoid All Damage from Hits' line here (its ModCache wording differs): not checked")
    print(f"land share {boss_hits.land_share(plain):.3f} -> {boss_hits.land_share(stats):.3f}; "
          f"type_taken {boss_hits.type_taken(plain):,.0f} -> {boss_hits.type_taken(stats):,.0f}")


def test_heavy_stun_reads_the_physical_hit_with_its_moved_part(engine):
    """(MECHD33, the manager 10 Dec 11:22 (3)) with half the Physical hit taken as Fire, recovery.shifted_hit_sizes gives
    the Physical-source hit its Physical part x2 and its Fire part x1, worked out here from PoB's own fields."""
    from builder.search import recovery

    build = _search(engine, "Fireball").build
    types = boss_hits.TYPES
    fields = [*(f"{t}TakenHit" for t in types), *(f"{t}TakenDamage" for t in types), *(f"{t}EnemyDamage" for t in types)]
    build.call("setConfig", vars={"customMods": SHIFT}, fields=[])
    try:
        stats = build.call("stats", fields=fields)
    finally:
        build.call("setConfig", vars={"customMods": "nil"}, fields=[])
    enemy = {t: float(stats.get(f"{t}EnemyDamage") or 0) for t in types}
    if enemy["Physical"] <= 0:
        pytest.skip("the boss config deals no Physical damage")
    kept = {t: (float(stats[f"{t}TakenHit"]) / float(stats[f"{t}TakenDamage"])
                if float(stats.get(f"{t}TakenDamage") or 0) > 0 else 0.0) for t in types}
    rows = {t: size for t, _, size in recovery.shifted_hit_sizes(stats)}
    want = enemy["Physical"] * (0.5 * kept["Physical"] * recovery.PHYSICAL_STUN_MORE + 0.5 * kept["Fire"])
    old = float(stats["PhysicalTakenHit"]) * recovery.PHYSICAL_STUN_MORE
    print(f"PROBE heavy stun: the Physical hit {rows['Physical']:,.0f} (independent {want:,.0f}); destination reading {old:,.0f}")
    assert rows["Physical"] == pytest.approx(want, rel=1e-3)


def test_light_stun_and_shock_read_the_hits_carrying_each_type(engine):
    """(MECHD33 turn 4; the manager 10 Dec 11:44 (1) / (2)) half the Physical hit taken as Lightning, in real PoB:
    recovery.light_stun_sizes gives the Physical-source hit whole (its Physical part x2, its Lightning part x1, in
    stuns_taken_base's units), boss_hits.kind_hit counts the Physical hits as carrying Lightning (a Shock source), and
    40% Lightning avoidance cuts that share x0.6; each worked out here from PoB's own fields."""
    from builder.search import recovery

    build = _search(engine, "Fireball").build
    types = boss_hits.TYPES
    fields = [*(f"{t}TakenHit" for t in types), *(f"{t}TakenDamage" for t in types), *(f"{t}EnemyDamage" for t in types),
              "StunThreshold", "AilmentThreshold", "Life", "ShockAvoidChance"]
    plain = build.call("stats", fields=fields)
    shift = "50% of Physical Damage from Hits taken as Lightning Damage"
    build.call("setConfig", vars={"customMods": shift}, fields=[])
    try:
        stats = build.call("stats", fields=fields)
        build.call("setConfig", vars={"customMods": shift + "\n40% chance to Avoid Lightning Damage from Hits"}, fields=[])
        avoided = build.call("stats", fields=fields)
    finally:
        build.call("setConfig", vars={"customMods": "nil"}, fields=[])
    assert stats.get("DamageShiftPhysicalToLightning") == pytest.approx(50)
    enemy = {t: float(stats.get(f"{t}EnemyDamage") or 0) for t in types}
    if enemy["Physical"] <= 0:
        pytest.skip("the boss config deals no Physical damage")
    kept = {t: (float(stats[f"{t}TakenHit"]) / float(stats[f"{t}TakenDamage"])
                if float(stats.get(f"{t}TakenDamage") or 0) > 0 else 0.0) for t in types}
    shares = boss_hits.type_shares(boss_hits.boss_name(stats))
    # Light Stun: the Physical-source hit whole
    light = recovery.light_stun_sizes(stats)
    whole = enemy["Physical"] * (0.5 * kept["Physical"] * recovery.PHYSICAL_STUN_MORE + 0.5 * kept["Lightning"])
    print(f"PROBE light stun: the Physical hit {light['Physical'] * recovery.PHYSICAL_STUN_MORE:,.0f} stun-weighted "
          f"(independent {whole:,.0f}); destination reading {float(stats['PhysicalTakenHit']) * 2:,.0f}")
    assert light["Physical"] * recovery.PHYSICAL_STUN_MORE == pytest.approx(whole, rel=1e-3)
    # Shock: the hits carrying Lightning
    carriers = {"Physical": enemy["Physical"] * 0.5 * kept["Lightning"]}
    if enemy["Lightning"] > 0 and shares["Lightning"] > 0:
        carriers["Lightning"] = enemy["Lightning"] * kept["Lightning"]
    share, size = boss_hits.kind_hit(stats, "Lightning")
    assert share == pytest.approx(sum(shares[s] for s in carriers))
    assert share * size == pytest.approx(sum(shares[s] * v for s, v in carriers.items()), rel=1e-3)
    before, _ = boss_hits.ailment_rate(plain, "Shock", 1.0)
    after, _ = boss_hits.ailment_rate(stats, "Shock", 1.0)
    cut, _ = boss_hits.ailment_rate(avoided, "Shock", 1.0)
    print(f"PROBE Shock on you (a landed hit a second): no shift {before * 60:.2f}/min; Physical half taken as Lightning "
          f"{after * 60:.2f}/min (carrying share {share:.2f}); with 40% Lightning avoidance {cut * 60:.2f}/min")
    assert avoided.get("AvoidLightningDamageChance") == pytest.approx(40)
    assert boss_hits.kind_hit(avoided, "Lightning")[0] == pytest.approx(
        boss_hits.kind_hit({k: v for k, v in avoided.items() if k != "AvoidLightningDamageChance"}, "Lightning")[0] * 0.6)
    assert after >= before
    assert cut <= after


def test_a_blocked_hit_still_light_stuns(engine):
    """(MECHD33 turn 5; the manager 10 Dec 12:58 (2)) with PoB's own Block chance up, the Light Stuns on you stay (a Blocked
    hit still Stuns: KeywordPopups Block, patch 0.2.0, poe2db) while the damage that lands falls."""
    from builder.search import recovery

    build = _search(engine, "Fireball").build
    fields = [*(f"{t}TakenHit" for t in boss_hits.TYPES), "StunThreshold", "StunAvoidChance", "EvadeChance",
              "EffectiveBlockChance", "enemySkillTime"]
    plain = build.call("stats", fields=fields)
    build.call("setConfig", vars={"customMods": "+40% to Block chance"}, fields=[])
    try:
        blocking = build.call("stats", fields=fields)
    finally:
        build.call("setConfig", vars={"customMods": "nil"}, fields=[])
    print(f"PROBE block: EffectiveBlockChance {plain.get('EffectiveBlockChance')} -> {blocking.get('EffectiveBlockChance')}")
    if float(blocking.get("EffectiveBlockChance") or 0) <= float(plain.get("EffectiveBlockChance") or 0):
        pytest.skip("PoB gave no Block chance from the line here (no shield)")
    a, _ = recovery._light_stuns({**plain, "_onyou_cadence": "defence"})
    b, _ = recovery._light_stuns({**blocking, "_onyou_cadence": "defence"})
    print(f"PROBE Light Stuns a minute: {a * 60:.2f} without Block, {b * 60:.2f} with it; land share "
          f"{boss_hits.land_share(plain):.3f} -> {boss_hits.land_share(blocking):.3f}")
    assert b == pytest.approx(a, rel=1e-6)
    assert boss_hits.land_share(blocking) < boss_hits.land_share(plain)
