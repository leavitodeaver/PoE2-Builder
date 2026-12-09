"""R10 MECH146: the 1.0 rules for MECH-A's mechanics (scratch/manager/research/patchnotes/1.0.0.md; builder/rules10.py)."""
import pytest

from builder.search import models


def test_critical_weakness_under_1_0_is_total_crit_8_s_and_10_stacks(monkeypatch):
    """1.0.0 line 559: +1% TOTAL Critical Hit Chance a stack (after the hit's modifiers), 8 s by default, at most 10."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.crit_weakness_rules() == (8.0, 10.0, 1.0, True)
    line = ["Critical Hits with Spells apply 3 Stacks of Critical Weakness"]
    spell = models.Skill(name="Spark", spell=True)
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50}
    # 3 a spell crit x 1 crit/s x 8 s = 24, capped at 10
    stacks, how = models.critical_weakness_stacks(line, [spell], stats, spell, 2.0)
    assert stacks == 10.0 and "of 10 stacks" in how and "8 s" in how
    slow = {**stats, "Speed": 0.2}  # 3 x 0.1 crit/s x 8 s = 2.4
    assert models.critical_weakness_stacks(line, [spell], slow, spell, 2.0)[0] == pytest.approx(2.4)
    # the mod: +1% total a stack, to PoB as the BASE that gives it on the main skill (its crit scale x3 here)
    mods, notes = models.critical_weakness_mods((6.0, "x"), 3.0)
    assert mods == [models.raw_mod("SelfCritChance", "BASE", 2.0, enemy=True)]
    assert "+6.0% total" in notes[0]["value"]
    assert models.critical_weakness_mods((6.0, "x"))[0][0]["value"] == pytest.approx(6.0)  # (scale unread: 1)
    assert models.critical_weakness_mods((0.0, "")) == ([], [])


def test_critical_weakness_keeps_the_0_5_rules_when_asked(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.crit_weakness_rules() == (4.0, 20.0, 0.5, False)
    mods, _ = models.critical_weakness_mods((6.0, "x"), 3.0)  # (0.5: base crit, the scale not read)
    assert mods[0]["value"] == pytest.approx(3.0)


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_the_bridge_crit_scale_turns_a_total_add_into_the_right_base(engine):
    """1.0.0 line 559 (bridge activeSkills critScale): BASE = total / the main skill's crit scale adds exactly the total."""
    def crit(mods):
        engine.call("setAssumptions", mods=mods, fields=[])
        return models.number(engine.call("stats", fields=["CritChance"]).get("CritChance"))

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Fireball", "level": 20, "quality": 0}], main=True, fullDPS=True, fields=[])
    try:
        inc = [models.raw_mod("CritChance", "INC", 150.0)]
        before = crit(inc)
        row = next(s for s in engine.call("activeSkills", critScale=True)["skills"] if s["name"] == "Fireball")
        scale = models.number(row.get("critScale"))
        plain = next(s for s in engine.call("activeSkills")["skills"] if s["name"] == "Fireball")
        after = crit(inc + [models.raw_mod("SelfCritChance", "BASE", 4.0 / scale, enemy=True)])
        print("PROBE critScale", scale, "crit", before, "->", after)
        assert scale >= 2.5 and "critScale" not in plain  # (+150% at least; only when asked)
        assert after - before == pytest.approx(4.0, abs=0.02)
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("newBuild")
