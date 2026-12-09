"""R10 MECH148 (MECH-A lane, the pre-1.0 mechanics push)."""
import pytest

from builder.search import conditions


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


CRY = {"speed": 0.334, "castRate": 1 / 1.547, "warcry": True}


def test_854_a_warcrys_use_rate_is_its_cast_plus_its_cooldown(rules10):
    # 1.0.0 line 854: the cooldown starts when the cry's effect begins: one each 1.547 + 2 s, not each max(1.547, 2).
    row = {**CRY, "cooldown": 2.0}
    assert conditions.cooldown_cycle_10(row) == pytest.approx(3.547)
    assert conditions.use_ceiling(row) == pytest.approx(1 / 3.547)
    each, why, _ = conditions.skill_use_rate(row)
    assert each == pytest.approx(1 / 3.547) and "starts when the cry does" in why
    assert conditions.use_ceiling({**CRY, "cooldown": 4.0}) == pytest.approx(1 / 5.547)  # (below PoB's 0.334 now)
    # Not a cry (MECHBB3's PoB-side line carries those), or more than one stored use: PoB's cooldown.
    assert conditions.cooldown_cycle_10({**row, "warcry": None}) == 2.0
    assert conditions.cooldown_cycle_10({**row, "storedUses": 2}) == 2.0
    assert conditions.cooldown_cycle_10(CRY) == 0.0  # (no cooldown)


def test_854_warcries_05(rules05):
    row = {**CRY, "cooldown": 2.0}
    assert conditions.cooldown_cycle_10(row) == 2.0
    assert conditions.skill_use_rate(row)[0] == pytest.approx(0.5)


def test_854_flame_breaths_cooldown_starts_with_the_breath(rules10):
    # 10 s cooldown, 4 s free window, 4 attack times of wind-up at 2 a second = 2 s: 2 + max(10, 4) = 12 s (0.5: 10 s).
    channel, gap, how = conditions.flame_breath_cycle(4.0, 10.0, 2.0, None)
    assert channel == 4.0 and gap == pytest.approx(8.0) and "RE-CHECK" in how
    # A cooldown shorter than the channel: wind-up + channel (as 0.5).
    channel, gap, _ = conditions.flame_breath_cycle(4.0, 2.0, 2.0, None)
    assert channel == 4.0 and gap == pytest.approx(2.0)


def test_854_flame_breath_05(rules05):
    channel, gap, _ = conditions.flame_breath_cycle(4.0, 10.0, 2.0, None)
    assert channel == 4.0 and gap == pytest.approx(6.0)


def test_787_the_unravellings_fixed_options_give_chaos_the_ailment_all_fight(rules10):
    mods, notes = conditions.unravelling_10_mods([
        "Your Chaos Damage also contributes to Freeze Buildup", "Grants Unravelling", "Something else"])
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("ChaosCanFreeze", "FLAG", 1)]
    assert notes[0]["value"] == "all fight"
    for text, flag in (("Your Chaos Damage also contributes to Flammability and Ignite Magnitudes.", "ChaosCanIgnite"),
                       ("Your Chaos Damage also contributes to Shock Chance", "ChaosCanShock"),
                       ("your chaos damage also contributes to freeze build-up", "ChaosCanFreeze")):
        assert [m["name"] for m in conditions.unravelling_10_mods([text])[0]] == [flag]
    # The random option alone stays the old box reader's (a third each); nothing here.
    assert conditions.unravelling_10_mods(["Grants Unravelling"]) == ([], [])


def test_787_05(rules05):
    assert conditions.unravelling_10_mods(["Your Chaos Damage also contributes to Shock Chance"]) == ([], [])


def test_279_the_biting_gale_spends_a_charge_per_landing_hit(rules10):
    line = "Lose 1 Endurance Charge when you take Damage from a deflected Hit"
    open_boss = {"EvadeChance": 0, "EffectiveBlockChance": 0, "enemySkillTime": 2.0}
    assert conditions.biting_gale_spend([{"text": line}], open_boss) == pytest.approx(0.5)
    # Evaded / blocked hits deal no damage: fewer charges lost (the red-flash share still lands).
    assert 0 < conditions.biting_gale_spend([line], {**open_boss, "EvadeChance": 50}) < 0.5
    assert conditions.biting_gale_spend(["Deflect all Hits you take while you have Endurance Charges"], open_boss) == 0.0


def test_279_05(rules05):
    line = "Lose 1 Endurance Charge when you take Damage from a deflected Hit"
    assert conditions.biting_gale_spend([line], {"enemySkillTime": 2.0}) == 0.0


def test_1148_shattering_parry_breaks_at_the_builds_parries():
    from builder.search import models

    line = "Break 50 Armour on applying the Parried Debuff"
    plan = models.ParryPlan(box=0.3, lost=0.1, how="parrying", parries=0.2)
    per, share, full, how = conditions._armour_break_source(line, {"Speed": 1.0, "HitChance": 100, "_parry_plan": plan})
    assert per == pytest.approx(10.0) and share == 0 and full == 0 and "0.20 parries" in how
    # The build doesn't parry: 0, said.
    assert conditions._armour_break_source(line, {"Speed": 1.0, "HitChance": 100})[0] == 0.0
    # Other Parried lines keep their 0 (not this reader's).
    assert conditions._armour_break_source("Break Armour equal to 5% of Physical Damage against Parried Enemies",
                                           {"Speed": 1.0, "_parry_plan": plan})[0] == 0.0


def test_830_the_chaos_hit_line_alone_is_not_the_keystone(rules10):
    hit = "Withered you inflict also causes increased Chaos Hit Damage Taken"
    alone = conditions.withered_10_mods([hit], 10, False)[0]
    assert not [m for m in alone if m["name"] in ("Damage", "AilmentMagnitude")]  # (your DoT kept)
    assert any(m["name"] == "ChaosDamageTaken" for m in alone)  # (not the keystone: 0.5's Chaos taken cancelled)
    both = conditions.withered_10_mods([hit, "You deal no Damage over Time"], 10, False)[0]
    assert any(m["name"] == "Damage" for m in both) and not any(m["name"] == "ChaosDamageTaken" for m in both)
    named = conditions.withered_10_mods([], 10, False, notables={"Withering Disintegration"})[0]
    assert any(m["name"] == "Damage" for m in named)


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_pob_lets_chaos_ignite_with_the_unravelling_flammability_option(engine):
    """1.0.0 line 789 on real PoB: Essence Drain's Chaos hit Ignites the boss only with the option's ChaosCanIgnite."""
    import os

    from builder.search import models

    os.environ["POE2_RULES"] = "1.0"
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Essence Drain", "level": 20, "quality": 0}], main=True, fullDPS=True,
                fields=[])
    try:
        engine.call("setAssumptions", mods=[], fields=[])
        base = engine.call("stats", fields=["IgniteDPS", "TotalDPS"])
        mods = conditions.unravelling_10_mods(["Your Chaos Damage also contributes to Flammability and Ignite "
                                               "Magnitudes"])[0]
        engine.call("setAssumptions", mods=mods, fields=[])
        up = engine.call("stats", fields=["IgniteDPS", "TotalDPS"])
        print("PROBE unravelling", base, up)
        assert not models.number(base.get("IgniteDPS")) and models.number(up.get("IgniteDPS")) > 0
        assert models.number(up["TotalDPS"]) == pytest.approx(models.number(base["TotalDPS"]))
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        os.environ.pop("POE2_RULES", None)


def test_935_eye_of_winters_ground_gain_box_is_weighed_at_half(monkeypatch):
    stats = {"_main_skill": "Eye of Winter", "_element_gain": {"Cold": (0.8, "a Frost Bomb up 80%")}}
    on, how, up = conditions._element_gain("eyeOfWinter", "Cold")([], stats)
    assert on and up == pytest.approx(0.4) and "50% of damage gained" in how
    # Twister keeps its own share; 0.5 rules keep Eye of Winter's.
    assert conditions._element_gain("twister", "Cold")([], {**stats, "_main_skill": "Twister"})[2] == pytest.approx(0.8)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions._element_gain("eyeOfWinter", "Cold")([], stats)[2] == pytest.approx(0.8)


def test_854_the_warcry_cycle_follows_mechbb3s_pob_switch(rules10, monkeypatch):
    from builder.search import models

    row = {**CRY, "cooldown": 2.0}
    monkeypatch.setattr(models, "POB_COOLDOWN_AT_USE", False, raising=False)
    assert conditions.cooldown_cycle_10(row) == 2.0  # (PoB starts cooldowns at the effect itself: nothing added)
