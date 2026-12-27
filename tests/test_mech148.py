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
    # (R10 NEWD4) GGG's 1.0.0 preview tree's wording (73854d1 node 3781, "Threads of Chaos")
    for text, flag in (("Chaos Damage from Hits also Contributes to Flammability and Ignite Magnitudes", "ChaosCanIgnite"),
                       ("Chaos Damage from Hits also Contributes to Freeze Buildup", "ChaosCanFreeze"),
                       ("Chaos Damage from Hits also Contributes to Shock Chance", "ChaosCanShock")):
        mods, notes = conditions.unravelling_10_mods([text])
        assert [m["name"] for m in mods] == [flag] and notes[0]["label"].startswith("Threads of Chaos")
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
    # (RECHECK4: the 1.0 gem's own wording, its level-20 value)
    per, _, _, how = conditions._armour_break_source("Supported skills Break 5361 Armour when inflicting Parried",
                                                     {"Speed": 1.0, "HitChance": 100, "_parry_plan": plan})
    assert per == pytest.approx(5361 * 0.2) and "5,361 Armour per Parried" in how
    # The build doesn't parry: 0, said.
    assert conditions._armour_break_source(line, {"Speed": 1.0, "HitChance": 100})[0] == 0.0
    # Other Parried lines keep their 0 (not this reader's).
    assert conditions._armour_break_source("Break Armour equal to 5% of Physical Damage against Parried Enemies",
                                           {"Speed": 1.0, "_parry_plan": plan})[0] == 0.0


def test_incinerate_ignites_every_75_ms_through_the_50_percent_gate():
    # 20% Flammability an application, 13.3 a second, live 8 s: the boss sits far above 50%: every application Ignites.
    rate, apps, reach, how = conditions.incinerate_ignites({"IgniteChancePerHit": 20.0, "Speed": 4.0})
    assert apps == pytest.approx(1 / 0.075) and reach == pytest.approx(1.0) and rate == pytest.approx(1 / 0.075)
    assert "75 ms" in how
    # A tiny Flammability (an unscaled gem on a boss: 0.03% each, ~3% held) never reaches 50%: no Ignite at all.
    assert conditions.incinerate_ignites({"IgniteChancePerHit": 0.03, "Speed": 4.0})[0] == 0.0
    # Another group's Ignites lift the boss over 50% so the beam's applications can Ignite (Poisson reach in (0, 1)).
    other = {"IgniteChancePerHit": 0.3, "Speed": 4.0, "_ailment_others": {"Ignite": [("Fireball", 1.0, 0.05, "x")]}}
    mid = conditions.incinerate_ignites(other)
    assert 0 < mid[2] < 1 and mid[0] == pytest.approx(mid[1] * mid[2])


def test_an_incinerate_mains_ignite_readers_take_its_gated_75_ms_rate():
    # PoB: 4 'hits' a second at 0.95% each, its own uptime 4 x 0.0095 x 4 s = 15%. The game: 13.3 applications a
    # second, ~101% Flammability held, every application Ignites: Ignited all the time it channels.
    stats = {"_main_skill": "Incinerate", "Speed": 4.0, "IgniteChancePerHit": 0.95, "IgniteDuration": 4.0}
    assert conditions.incinerate_fight_ignites(stats)[0] == pytest.approx(1 / 0.075, rel=1e-3)
    assert conditions.ailment_uptime(stats, "Ignite") == pytest.approx(1.0)
    scale, how = conditions.flammability_ignite_scale(stats)
    assert scale == pytest.approx(1 / min(1.0, 4 * 0.0095 * 4), rel=1e-3) and "doesn't Hit" in how
    # Below the gate (a bare gem on a boss): no Ignite at all, whatever PoB's chance-weighted one says.
    bare = {**stats, "IgniteChancePerHit": 0.03}
    assert conditions.ailment_uptime(bare, "Ignite") == 0.0
    assert conditions.incinerate_fight_ignites({**stats, "_main_skill": "Fireball"}) is None


def test_a_full_tank_compounds_over_its_75_ms_ignites():
    # 5 s channels, 4 s Ignites, a long gap: 67 Ignites a channel against PoB's 4 a second's 20.
    fast, n_fast = conditions.compounding_factor(1 / 0.075, 5.0, 20.0, 4.0)
    slow, n_slow = conditions.compounding_factor(4.0, 5.0, 20.0, 4.0)
    assert (n_fast, n_slow) == (67, 20)
    assert fast / slow == pytest.approx(67 / 20, rel=0.05)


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


def test_pob_lets_chaos_ignite_with_the_unravelling_flammability_option(engine):
    """1.0.0 line 789 on real PoB: Essence Drain's Chaos hit Ignites the boss only with the option's ChaosCanIgnite."""
    import os

    from builder.search import models

    held = os.environ.get("POE2_RULES")  # (R10 MODEL21: put back as it was, and set inside the try)
    try:
        os.environ["POE2_RULES"] = "1.0"
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("setGroup", gems=[{"name": "Essence Drain", "level": 20, "quality": 0}], main=True, fullDPS=True,
                    fields=[])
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
        try:
            engine.call("setAssumptions", mods=[], fields=[])
        finally:
            if held is None:
                os.environ.pop("POE2_RULES", None)
            else:
                os.environ["POE2_RULES"] = held


def test_935_eye_of_winters_ground_gain_box_is_weighed_at_half(monkeypatch):
    from builder.search import models

    stats = {"_main_skill": "Eye of Winter", "_element_gain": {"Cold": (0.8, "a Frost Bomb up 80%")}}
    # PoB's 0.5 data gives 100% (act_int.lua): the box at half its share. Its 1.0 data holds the 50% itself (MECHR64 row 6:
    # halved again, 25% counted): the box at its own share.
    for old_data, share in ((True, 0.4), (False, 0.8)):
        monkeypatch.setattr(models, "POB_DATA_05", old_data)
        on, how, up = conditions._element_gain("eyeOfWinter", "Cold")([], stats)
        assert on and up == pytest.approx(share) and "50% of damage gained" in how
    # Twister keeps its own share; 0.5 rules keep Eye of Winter's.
    assert conditions._element_gain("twister", "Cold")([], {**stats, "_main_skill": "Twister"})[2] == pytest.approx(0.8)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions._element_gain("eyeOfWinter", "Cold")([], stats)[2] == pytest.approx(0.8)


def test_854_the_warcry_cycle_follows_mechbb3s_pob_switch(rules10, monkeypatch):
    from builder.search import models

    row = {**CRY, "cooldown": 2.0}
    monkeypatch.setattr(models, "POB_COOLDOWN_AT_USE", False, raising=False)
    assert conditions.cooldown_cycle_10(row) == 2.0  # (PoB starts cooldowns at the effect itself: nothing added)



def test_a_main_skill_that_doesnt_hit_lands_no_hits_or_crits():
    from builder.search import models

    stats = {"Speed": 4.0, "HitChance": 100.0, "CritChance": 6.0}
    assert models.hits_per_second(stats) == pytest.approx(4.0)
    no_hit = {**stats, "LedgerNoHit": 1}
    assert models.hits_per_second(no_hit) == 0.0 and models.crits_per_second(no_hit) == 0.0
    assert conditions.crit_recently_share(no_hit) == 0.0
    # its applications still count where they're modelled: Incinerate's gated Ignites
    inc = {**no_hit, "_main_skill": "Incinerate", "IgniteChancePerHit": 20.0, "IgniteDuration": 4.0}
    assert conditions.ailment_uptime(inc, "Ignite") == pytest.approx(1.0)


def test_pob_drops_incinerates_as_though_hit_and_keeps_its_ignite(engine):
    """R10 MECH148 on real PoB: bridge.setNoHitDamage, found by the stat set's own 'as though dealing' text."""
    F = ["TotalDPS", "IgniteDPS", "CombinedDPS", "LedgerNoHit", "LedgerNoHitShare"]
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Incinerate", "level": 20, "quality": 0}], main=True, fullDPS=True,
                fields=[])
    engine.call("setAssumptions", mods=[], fields=[])
    on = engine.call("stats", fields=F)
    engine.lua.run("bridge.savedNoHit = bridge.setNoHitDamage; bridge.setNoHitDamage = function() end", "off")
    try:
        engine.call("setAssumptions", mods=[], fields=[])
        off = engine.call("stats", fields=F)
    finally:
        engine.lua.run("bridge.setNoHitDamage = bridge.savedNoHit", "on")
    assert off["TotalDPS"] > 0 and on["TotalDPS"] == 0 and on["LedgerNoHit"] == 1
    assert on["IgniteDPS"] == pytest.approx(off["IgniteDPS"]) and off["IgniteDPS"] > 0
    assert on["CombinedDPS"] < off["CombinedDPS"]
    # Fireball hits: nothing cut
    engine.call("setGroup", gems=[{"name": "Fireball", "level": 20, "quality": 0}], main=True, fullDPS=True, fields=[])
    engine.call("setAssumptions", mods=[], fields=[])
    fb = engine.call("stats", fields=F)
    assert fb["TotalDPS"] > 0 and "LedgerNoHit" not in fb


def test_hit_fraction_reads_no_hits_for_a_skill_that_doesnt_hit():
    from builder.search import models

    assert models.hit_fraction({"HitChance": 80.0}) == pytest.approx(0.8)
    assert models.hit_fraction({}) == 1.0  # (unreported: 100%)
    assert models.hit_fraction({"HitChance": 100.0, "LedgerNoHit": 1}) == 0.0


def test_on_hit_charge_gains_read_no_hits_from_a_no_hit_main():
    stats = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 0.0}
    got = conditions._charge_rate("Gain a Frenzy Charge on Hit", "Frenzy", stats)
    assert got and got[0] > 0
    none = conditions._charge_rate("Gain a Frenzy Charge on Hit", "Frenzy", {**stats, "LedgerNoHit": 1})
    assert none is None or none[0] == 0.0


def test_a_no_hit_side_rows_hits_and_crits_feed_nothing():
    from builder.search import models

    row = {"HitChance": 100.0, "CritChance": 50.0}
    assert models.feed_events("crit", {"name": "Flame Wall", "row": row}) > 0
    assert models.feed_events("crit", {"name": "Flame Wall", "row": {**row, "LedgerNoHit": 1}}) == 0.0


def test_mana_flare_finds_no_crits_on_a_no_hit_spell():
    from builder.search import models

    spell = {"Speed": 2.0, "CritChance": 50.0, "HitChance": 100.0, "Mana": 100.0}
    assert models.mana_flare(spell, 1.0, 1.0)[0] > 0
    assert models.mana_flare({**spell, "LedgerNoHit": 1}, 1.0, 1.0)[0] == 0.0


def test_pob_scores_no_ailment_for_a_main_used_zero_times(engine):
    """R10 MECH148 (COV76 bt3, an OVERCOUNT): at Speed 0 PoB assumes one cast and scores its ailments in full
    (CalcOffence 5259-5262); bridge.setNoUseAilments takes them out. A rarely-used skill keeps PoB's own uptime scaling."""
    from builder.search import models

    F = ["Speed", "Cooldown", "BleedDPS", "PoisonDPS", "IgniteDPS", "TotalDotDPS", "CombinedDPS", "LedgerNoUseAilments"]
    # (Speed MORE -100: no uses a second, as bt3's search build had with no corpse on a lone boss; bare, PoB gives 1.25)
    chances = [models.raw_mod("BleedChance", "BASE", 100), models.raw_mod("PoisonChance", "BASE", 100),
               models.raw_mod("Speed", "MORE", -100)]
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Detonate Dead", "level": 20, "quality": 0}], main=True, fullDPS=True,
                fields=[])
    engine.call("setAssumptions", mods=chances, fields=[])
    on = engine.call("stats", fields=F)
    engine.lua.run("bridge.savedNoUse = bridge.setNoUseAilments; bridge.setNoUseAilments = function() end", "off")
    try:
        engine.call("setAssumptions", mods=chances, fields=[])
        off = engine.call("stats", fields=F)
    finally:
        engine.lua.run("bridge.setNoUseAilments = bridge.savedNoUse", "on")
    print("PROBE no-use", off, on)
    assert not on.get("Speed") and not on.get("Cooldown")
    assert off.get("BleedDPS", 0) + off.get("PoisonDPS", 0) > 0
    assert on.get("BleedDPS", 0) == 0 and on.get("PoisonDPS", 0) == 0
    assert on.get("LedgerNoUseAilments", 0) == pytest.approx(
        off.get("BleedDPS", 0) + off.get("PoisonDPS", 0) + off.get("IgniteDPS", 0), rel=1e-6)
    assert on.get("TotalDotDPS", 0) < off.get("TotalDotDPS", 0)
    # a rarely-used skill (Essence Drain at 10% of its cast speed): PoB's own Poison scales with its applications
    engine.call("setGroup", gems=[{"name": "Essence Drain", "level": 20, "quality": 0}], main=True, fullDPS=True,
                fields=[])
    poison = [models.raw_mod("PoisonChance", "BASE", 100)]
    engine.call("setAssumptions", mods=poison, fields=[])
    full = engine.call("stats", fields=F)
    engine.call("setAssumptions", mods=poison + [models.raw_mod("Speed", "MORE", -90)], fields=[])
    rare = engine.call("stats", fields=F)
    engine.call("setAssumptions", mods=[], fields=[])
    print("PROBE rare", full, rare)
    assert rare["Speed"] == pytest.approx(full["Speed"] * 0.1, rel=1e-3) and "LedgerNoUseAilments" not in rare
    # (POE2T14149: 52.0 -> 10.6, x0.20 for x0.10 the uses: PoB's stacks scale with the rate, its roll average
    # (CalcOffence 5306-5311) shifts with the stack count too. E0: x0.34 on the live 1.0.1 data, whose Poison lasts 4 s,
    # not 2 s: at the full rate the one Poison counted is up either way, at a tenth of it twice the share of the time)
    assert 0 < rare.get("PoisonDPS", 0) < full.get("PoisonDPS", 0) * 0.45
