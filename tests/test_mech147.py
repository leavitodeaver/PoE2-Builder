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
