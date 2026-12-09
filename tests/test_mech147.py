"""MECH147 (R10, MECH-A lane): pins for the 1.0 changes and audit fixes of this job."""
import pytest

from builder.search import models


def test_a_minion_main_divides_critical_weakness_by_its_minions_crit_scale():
    """AUDIT65 A65-16 (1.0.0 line 559): a summon's damage is its minions' hits, so 1.0's total Critical Weakness is
    divided by the minions' own crit scale (minionCritScale), not the summoning gem's x1."""
    row = {"critScale": 1.0, "minionCritScale": 3.0}
    assert models.crit_weakness_scale(row, True) == 3.0
    assert models.crit_weakness_scale(row, False) == 1.0  # (a player main: its own scale)
    assert models.crit_weakness_scale({"critScale": 2.5}, True) == 2.5  # (no minion read: the skill's own)
    assert models.crit_weakness_scale({}, False) == 1.0


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_the_minions_crit_scale_turns_a_total_add_into_their_right_base(engine):
    """A65-16 on real PoB: with +200% Critical Hit Chance on the minions, minionCritScale reads it (x3 at least) and the
    BASE it gives adds exactly +4% total to the minions' crit (the summoning gem's own critScale stays near 1)."""
    def minion_crit(mods):
        engine.call("setAssumptions", mods=mods, fields=[])
        return models.number(engine.call("stats", fields=["Minion.CritChance"]).get("Minion.CritChance"))

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Raise Zombie", "level": 20, "quality": 0}], main=True, fullDPS=True,
                fields=[])
    try:
        inc = [models.raw_mod("CritChance", "INC", 200.0, minion=True)]
        engine.call("setAssumptions", mods=inc, fields=[])
        row = next(s for s in engine.call("activeSkills", critScale=True)["skills"] if s["name"] == "Raise Zombie")
        scale = models.number(row.get("minionCritScale"))
        before = minion_crit(inc)
        after = minion_crit(inc + [models.raw_mod("SelfCritChance", "BASE", 4.0 / scale, enemy=True)])
        print("PROBE minionCritScale", scale, "critScale", row.get("critScale"), "minion crit", before, "->", after)
        assert scale >= 3.0
        if before or after:  # (PoB's minion crit output where it lists it; the scale above is the pin either way)
            assert after - before == pytest.approx(4.0, abs=0.05)
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("newBuild")


def test_pob_takes_the_1_0_poison_duration_override_on_a_poisoning_hit(engine):
    """AUDIT65 A65-60 (1.0.0 line 547): the Poison half of the duration pin. Fireball with 100% chance to Poison and added
    Chaos damage (both raw mods, no weapon needed) Poisons, and PoB's Poison lasts 2 x as long with the 1.0 override."""
    from builder.search import conditions

    poisons = [models.raw_mod("PoisonChance", "BASE", 100.0), models.raw_mod("ChaosMin", "BASE", 50.0),
               models.raw_mod("ChaosMax", "BASE", 100.0)]
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Fireball", "level": 20, "quality": 0}], main=True, fullDPS=True,
                fields=[])
    try:
        engine.call("setAssumptions", mods=poisons, fields=[])
        before = engine.call("stats", fields=["PoisonDuration"])
        engine.call("setAssumptions", mods=poisons + conditions.ailment_duration_mods([]), fields=[])
        after = engine.call("stats", fields=["PoisonDuration"])
        print("PROBE poison duration", before, after)
        p0, p1 = models.number(before.get("PoisonDuration")), models.number(after.get("PoisonDuration"))
        assert p0 > 0 and p1 == pytest.approx(2 * p0, rel=0.02)
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("newBuild")


def test_twisted_pact_under_1_0_inflicts_into_the_one_pool_and_has_no_dot(monkeypatch):
    """1.0.0 line 544 (R101-3): Corrupted Blood deals no damage: Twisted Pact's PoB DoT zeroed; its Corrupted Blood (best
    judgment: Corrupting Cry's amount a trigger at its warcry's level, x1.5 on a Unique) joins Corrupting Cry's pool, so
    its gain is the pool's with both less the Cry's alone."""
    from builder.search import bosses, conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    dps = conditions.boss_pool(bosses.of({}).name) / 100
    stats = {"FullDPS": dps}
    part = {"rate": 0.2, "where": "Infernal Cry", "level": 20.0}
    alone, mods, notes = models.twisted_pact_10([part], stats)
    assert mods == [models.raw_mod("Damage", "MORE", -100, models.TWISTED_PACT)]
    each = 1033.0 * 1.5
    share = bosses.life_share_of_pool(bosses.of({}).name)
    pool = conditions.boss_pool(bosses.of({}).name)
    assert alone == pytest.approx(models.corrupted_blood_extra(0.2 * each, dps, pool * share, pool * (1 - share))[0])
    assert "RE-CHECK" in notes[0]["basis"] and notes[0]["confidence"] == "LOW"
    beside, _, _ = models.twisted_pact_10([part], stats, cry_inflict=0.3 * each)
    both = models.corrupted_blood_extra(0.5 * each, dps, pool * share, pool * (1 - share))[0]
    cry = models.corrupted_blood_extra(0.3 * each, dps, pool * share, pool * (1 - share))[0]
    assert beside == pytest.approx(both - cry) and beside <= alone + 1e-9  # (one pool: never two)
    assert models.twisted_pact_10([], stats) == (0.0, [], [])


def test_anaemia_adds_nothing_under_1_0_and_says_so(monkeypatch):
    """R101-3: Anaemia has no 1.0 text; its 0.5 '+N debuffs' has no meaning for a pool: 0, with a labelled note."""
    from builder.search import bosses, conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    spark = models.Skill("Spark", 1, spell=True)
    cry, cc = models.Skill("Infernal Cry", 2), models.Skill("Corrupted Cry", 2, triggered=True)
    stats = {"Speed": 1.4, "FullDPS": conditions.boss_pool(bosses.of({}).name) / 100, models.CRY_LEVELS: {2: 20}}
    groups = {2: {"speed": 0.25, "_press": None, "name": "Infernal Cry"}}
    _, plain = models.corrupting_cry_model([spark, cry, cc], stats, spark, groups)
    _, with_a = models.corrupting_cry_model([spark, cry, cc], stats, spark, groups, anaemia=(2.0, "Anaemia (+3)"))
    assert plain[0]["value"] == with_a[0]["value"] and "Anaemia: 0 under 1.0" in with_a[0]["basis"]
    assert plain[0]["cb_inflict"] == pytest.approx(0.25 * 1033.0 * 1.5)


def test_pob_scores_no_twisted_pact_dot_with_the_1_0_zero(engine):
    """1.0.0 line 544 on real PoB: the zero mod twisted_pact_10 returns takes Twisted Pact's Corrupted Blood DoT (PoB's
    CorruptingBloodDPS in Full DPS) to 0."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Fireball", "level": 20, "quality": 0}], main=True, fullDPS=True, fields=[])
    engine.call("setGroup", gems=[{"name": "Infernal Cry", "level": 20, "quality": 0},
                                  {"name": "Paquate's Pact", "level": 1, "quality": 0}], fullDPS=True, fields=[])
    try:
        engine.call("setAssumptions", mods=[], fields=[])
        before = engine.call("stats", fields=["FullDPS", "CorruptingBloodDPS"])
        zero = models.twisted_pact_10([{"rate": 0.1, "where": "x", "level": 20}], {"FullDPS": 1.0})[1]
        engine.call("setAssumptions", mods=zero, fields=[])
        after = engine.call("stats", fields=["FullDPS", "CorruptingBloodDPS"])
        print("PROBE twisted pact", before, after)
        assert models.number(before.get("FullDPS")) > models.number(after.get("FullDPS"))  # (PoB counted its DoT)
        assert not models.number(after.get("CorruptingBloodDPS"))
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("newBuild")
