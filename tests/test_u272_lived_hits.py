"""MISSING13, U272 (AUDIT113's A67-686, an OVERCOUNT; the manager's ruling of 26 Dec 14:00): what a hit on you gives counts only the hits
the build lives through, by its Life, Energy Shield, Runic Ward and every recovery source over its own fight."""
from __future__ import annotations

import inspect
import math
import random
from types import SimpleNamespace

import pytest

from builder.search import boss_hits, bosses, conditions, lived_hits, models, objective

BOSS = next(iter(bosses.REAL))
TYPES = objective.RECOVERY_DAMAGE_TYPES


def build(hit=2012.0, life=3021.0, regen=42.0, every=1.0, **more) -> dict:
    """A build every type of hit costs the same, that evades and blocks nothing."""
    return {"_boss": BOSS, "enemySkillTime": every, "Life": life, "EnergyShield": 0.0, "LifeRegenRecovery": regen,
            **{f"{t}TakenHit": hit for t in TYPES}, **{f"{t}TotalHitPool": life for t in TYPES}, **more}


def landed(stats: dict, uses: float | None) -> float:
    return boss_hits.land_share(stats) * (uses if uses is not None else 1 / stats["enemySkillTime"])


def test_the_audits_build_lives_through_three_hits_in_a_hundred_seconds():
    stats = build()
    uses = lived_hits.most_uses(stats, 155.0)
    assert landed(stats, uses) == pytest.approx((3021 / 155 + 42) / 2012, rel=0.02)  # (0.0306 a second, not 0.467)


def test_a_build_that_recovers_every_hit_is_not_capped():
    assert lived_hits.most_uses(build(regen=5000.0), 155.0) is None
    assert lived_hits.most_uses(build(hit=0.0), 155.0) is None  # (a boss that costs it nothing)


def test_a_hit_that_costs_the_whole_pool_gives_none():
    stats = build(hit=3100.0)
    assert lived_hits.most_uses(stats, 155.0) == 0.0
    assert lived_hits.capped(1.0, {lived_hits.FIELD: 0.0}) == lived_hits.NEVER
    assert boss_hits.gain_hits({**stats, lived_hits.FIELD: 0.0})[0] < 1e-5


@pytest.mark.parametrize("field, amount", [
    *((f, 60.0) for f in ("LifeRegenRecovery", "LifeLeechRate", "LifeOnHitRate", "LifeOnKillRecovery", "LifeRemnantRecovery",
                          "CharmLifeRecoveryRate", "LifeOnEventRecovery", objective.RECOVERY_FIELDS["Life"])),
    ("LifeRecoup", 20.0), ("LifeOnBlock", 0.0),
])
def test_every_recovery_source_lets_it_take_more(field, amount):
    """THE USER, 12 Nov: regeneration is not the only source of recovery."""
    before = lived_hits.most_uses(build(), 155.0)
    stats = build()
    if not amount:  # (Life on Block needs Blocks)
        stats["EffectiveBlockChance"] = 50.0
        before, amount = lived_hits.most_uses(dict(stats), 155.0), 400.0
    stats[field] = stats.get(field, 0.0) + amount
    assert lived_hits.most_uses(stats, 155.0) > before * 1.05


def test_energy_shield_recharge_ward_and_darkness_count_too():
    plain = lived_hits.most_uses(build(), 155.0)
    assert lived_hits.most_uses(build(), 155.0, ward=60.0) > plain * 1.05
    assert lived_hits.most_uses(build(Nightguard=1000.0), 155.0) > plain * 1.05
    shield = dict(EnergyShield=3000.0, **{f"{t}TotalHitPool": 6021.0 for t in TYPES})
    without = lived_hits.most_uses(build(**shield), 155.0)
    assert without > plain * 1.05  # (a bigger pool)
    # recharge runs between the hits it takes, so it is worth more than at the boss's full pace
    assert lived_hits.most_uses(build(**shield, EnergyShieldRecharge=900.0, EnergyShieldRechargeDelay=2.0), 155.0) > without * 1.5


def test_a_shorter_fight_spreads_the_pool_over_fewer_seconds():
    paces = [lived_hits.most_uses(build(), seconds) for seconds in (300.0, 155.0, 60.0, 10.0)]
    assert paces == sorted(paces) and paces[0] < paces[-1]
    assert landed(build(), lived_hits.most_uses(build(), 0.0)) == pytest.approx(42 / 2012, rel=0.02)  # (no end to it: recovery alone)


def test_its_own_damage_uses_up_recovery_but_not_the_pool():
    hurt = build(**{objective.BUILD_DEGEN: 100.0})
    uses = lived_hits.most_uses(hurt, 155.0)
    assert 0 < uses < lived_hits.most_uses(build(), 155.0)
    assert landed(hurt, uses) == pytest.approx(3021 / 155 / 2012, rel=0.02)


def test_it_ends_at_every_input():
    roll = random.Random(272)
    for _ in range(300):
        stats = build(hit=roll.choice([0, 1, 500, 5000, 1e9]), life=roll.choice([0, 1, 3000, 1e7]), regen=roll.choice([-500, 0, 40, 1e8]),
                      every=roll.choice([0.05, 0.7, 5.0]), EnergyShield=roll.choice([0, 4000]), Nightguard=roll.choice([0, 500]),
                      EnergyShieldRecharge=roll.choice([0, 700]), LifeRecoup=roll.choice([0, 30, 300]))
        uses = lived_hits.most_uses(stats, roll.choice([0.0, 1e-6, 100.0, 1e9]), roll.choice([0.0, 50.0]))
        assert uses is None or 0 <= uses <= 1 / stats["enemySkillTime"] + 1e-9


def test_it_finds_the_pace_of_a_fine_halving_in_a_few_steps(monkeypatch):
    """The same pace as 40 halvings to three digits, on straight, bent and capped losses, with the sources asked a third as often as the
    18 halvings did (0.08 s a pass)."""
    asked, plain = [], lived_hits.loss
    monkeypatch.setattr(lived_hits, "loss", lambda *a: asked.append(1) or plain(*a))
    rnd, seen = random.Random(272), []
    for _ in range(400):
        life = rnd.uniform(500, 9000)
        stats = build(hit=rnd.uniform(50, life), life=life, regen=rnd.choice([0.0, rnd.uniform(0, 900)]), every=rnd.uniform(0.4, 4),
                      LifeRecoup=rnd.choice([0.0, rnd.uniform(1, 90)]), LifeLeechRate=rnd.choice([0.0, rnd.uniform(1, 900)]),
                      EnergyShield=(es := rnd.choice([0.0, rnd.uniform(100, 6000)])), Nightguard=rnd.choice([0.0, 900.0]),
                      EnergyShieldRecharge=rnd.uniform(0, 900) if es else 0.0, EnergyShieldRechargeDelay=rnd.uniform(0.5, 4),
                      **{f"{t}TotalHitPool": life + es for t in TYPES})
        seconds, ward = rnd.choice([0.0, 15.0, 155.0, 1400.0]), rnd.choice([0.0, 60.0])
        asked.clear()
        got = lived_hits.most_uses(stats, seconds, ward)
        if got in (None, 0.0):
            continue
        seen.append(len(asked))
        full, spare = 1 / stats["enemySkillTime"], lived_hits.pool(stats) / seconds if seconds else 0.0
        spare += max(plain(stats, 0.0, ward), 0.0)
        low, high = 0.0, full
        for _ in range(40):
            at = (low + high) / 2
            low, high = (at, high) if plain(stats, at, ward) <= spare else (low, at)
        assert got == pytest.approx(low, rel=6e-3), (got, low, stats)
    assert len(seen) > 150 and sum(seen) / len(seen) < 9 and max(seen) <= lived_hits.STEPS + 2


def test_the_gains_read_it_and_the_boss_keeps_its_own_pace():
    stats = build(every=0.7)
    held = {**stats, lived_hits.FIELD: 0.05}
    full = bosses.benefit_skill_time(stats)
    assert bosses.benefit_skill_time(held) == pytest.approx(20.0) and bosses.benefit_skill_time(held, stand=False) == full
    assert objective.benefit_every(held, stand=False) == full
    rate, how = boss_hits.gain_hits(held)
    assert rate == pytest.approx(boss_hits.land_share(stats) * 0.05) and "live through" in how
    assert "live through" not in boss_hits.gain_hits(stats)[1]
    assert boss_hits.hit_recently_share(held, 4.0) < boss_hits.hit_recently_share(stats, 4.0) / 2
    assert objective.boss_taken(held) == objective.boss_taken(stats)  # (the defences ask what happens if you do stand there)
    assert objective.boss_recovery(held, rows=False)["share"] == objective.boss_recovery(stats, rows=False)["share"]
    assert bosses.benefit_skill_time({**stats, lived_hits.FIELD: 100.0}) == full  # (never faster than the boss)


def test_recently_is_a_share_of_the_time_when_the_hits_are_rare():
    assert lived_hits.recently(1.0, 4.0, 20.0) == pytest.approx(0.2) and lived_hits.recently(0.5, 4.0, 20.0) == pytest.approx(0.1)
    assert lived_hits.recently(0.5, 4.0, 2.0) == pytest.approx(0.75) and lived_hits.recently(0.5, 4.0, lived_hits.NEVER) < 1e-5
    assert lived_hits.recently(1.0, 4.0, 4.0) == 1.0


def test_the_worst_case_takes_the_lower_of_the_two():
    worst = {**build(every=0.7), "_boss": bosses.WORST}
    assert boss_hits.gain_hits({**worst, lived_hits.FIELD: 0.03})[0] <= 0.03 < boss_hits.gain_hits(worst)[0]


def test_deadly_resolve_slashes_only_at_the_hits_it_lives_through():
    main = SimpleNamespace(name="Flicker", group=1)
    slash = SimpleNamespace(name=models.DEADLY_RESOLVE, triggered=True, group=1)
    rate = lambda stats: models.deadly_resolve_model([slash], stats, main)[1][0]["value"]  # noqa: E731
    stats = build(every=0.7)
    held = rate({**stats, lived_hits.FIELD: 0.03})
    assert held == pytest.approx(0.03 * boss_hits.land_share({**stats, "EffectiveBlockChance": 0}), abs=0.001) and held < rate(stats)
    # a blocked hit triggers it too and costs nothing: Blocks let the build stand in more of the attacks
    block = {**stats, "EffectiveBlockChance": 60.0}
    assert lived_hits.most_uses(block, 155.0) > lived_hits.most_uses(stats, 155.0) * 1.2


@pytest.mark.parametrize("reader", [
    models.tailwind_model, models.eldritch_empowerment_model, models.parry_plan, models.arctic_armour_stage_armour,
    conditions.wind_dancer_stages, conditions.active_blocked_recently_share, conditions.dazing_blocks,
], ids=lambda f: f.__name__)
def test_a_harm_and_a_free_block_keep_the_boss_s_own_pace(reader):
    """Fewer hits would make a harm smaller, and a raised shield or a Parry costs no Life."""
    source = inspect.getsource(reader)
    assert "benefit_skill_time(stats, stand=False)" in source and "benefit_skill_time(stats)" not in source


def fake(stats: dict, forbid=(), mapping=0.0, dps=100_000.0):
    request = SimpleNamespace(boss=BOSS, forbid_ledger_entries=list(forbid))
    return SimpleNamespace(ctx=SimpleNamespace(request=request), objective=SimpleNamespace(dps=lambda s: dps), ward_sustain=None,
                           boss_stats={"MappingLevel": mapping} if mapping else {}, call=lambda method, fields: {f: 0.0 for f in fields})


def test_the_builds_own_fight_sets_it_and_a_request_can_leave_it_out():
    stats = build()
    row = lived_hits.read(fake(stats), stats)
    seconds = conditions.boss_pool(BOSS) / 100_000
    assert row["seconds"] == pytest.approx(seconds) and row["uses"] == lived_hits.most_uses(stats, seconds)
    assert row["pool"] == pytest.approx(3021) and row["hit"] == pytest.approx(2012)
    assert lived_hits.read(fake(stats, forbid=[lived_hits.ENTRY]), stats) is None
    off = fake(stats)
    setattr(off, lived_hits.OFF, True)
    assert lived_hits.read(off, stats) is None and lived_hits.read(fake(stats), {}) is None
    # the last pass's own number doesn't feed the next
    assert lived_hits.read(fake(stats), {**stats, lived_hits.FIELD: 0.0001})["uses"] == row["uses"]
    said = lived_hits.note(row, 100.0, 250.0)
    assert "250 DPS instead of 100" in said["basis"] and said["entry"] == lived_hits.ENTRY


def test_ward_income_after_what_the_build_spends_of_it():
    held = fake(build())
    held.ward_sustain = {"WardRecoveryPerSecond": 80.0, "Runic Reprieve": (1.0, 0.5, 60.0), "_share": 1.0}
    assert lived_hits.ward_income(held) == pytest.approx(50.0)
    held.ward_sustain, held.call = {}, lambda method, fields: {"WardRegenRecovery": 33.0}
    assert lived_hits.ward_income(held) == 33.0


def test_every_reading_with_the_boss_s_pace_carries_it(monkeypatch):
    from builder.search.state import Build

    held = Build.__new__(Build)
    monkeypatch.setattr(Build, "_dispatch", lambda self, method, kwargs: {f: 1.0 for f in kwargs["fields"]})
    monkeypatch.setattr(Build, "_has_stonefist", lambda self: False)
    held.squire_gear, held.coins, held.equipped = {}, [], {}
    assert lived_hits.FIELD not in held.call("stats", fields=["enemySkillTime"])
    held.lived_uses = 0.05
    assert held.call("stats", fields=["enemySkillTime"])[lived_hits.FIELD] == 0.05
    assert lived_hits.FIELD not in held.call("stats", fields=["Life"])


def test_a_hit_too_rare_to_round_finds_a_shroud():
    """(A CRASH, POE2T39416: a build that lives through next to no hit had its rate rounded to 0, and Ghost Dance's simulation divided
    by it.) So rare a hit always finds a Shroud: the share is that of one in the past 4 s."""
    from builder.search import recovery

    for hits in (5e-324, 1e-9, 4.9e-5):
        for runs_on in (False, True):
            assert recovery.ghost_dance_share(10.1, hits, runs_on=runs_on) == pytest.approx(1 - math.exp(-4 * hits))
    assert recovery.ghost_dance_share(1e-6, 0.5, runs_on=True) == pytest.approx(1 - math.exp(-2.0))  # (a Shroud at once: no endless loop)
    assert recovery.ghost_dance_share(10.1, 0.0) == 0.0
    shares = [recovery.ghost_dance_share(10.1, hits) for hits in (4e-5, 1e-3, 1e-2, 1e-1)]
    assert shares == sorted(shares) and shares[1] == pytest.approx(4e-3, rel=0.2)
