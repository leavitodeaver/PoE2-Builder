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


def test_armour_break_supports_become_break_endurance_under_1_0(monkeypatch):
    """1.0.0 lines 1174 + 1195: Armour Break I-III grant Break Endurance's 10% Surpassing chance per Power of an enemy Fully
    Broken (a Unique boss: 20 Power, 2 charges a Full Break) and no longer Break Armour themselves."""
    from builder.search import conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    now = conditions.endurance_supports()
    for name in ("Armour Break I", "Armour Break II", "Armour Break III", "Break Endurance"):
        assert now[name] == ("break", pytest.approx(2.0))
    assert now["Enduring Impact II"] == ("stun", 3.0)
    stats = {"_endurance_supports": {"break": (now["Armour Break II"][1], "Armour Break II")}, "_full_break_rate": 0.1}
    assert conditions.endurance_support_rate("break", stats)[0] == pytest.approx(0.2)  # 2 a Full Break x 0.1/s
    skills = [{"name": "Boneshatter", "supportStats": {conditions.ARMOUR_BREAK_SUPPORT_STAT: 20.0,
                                                       "chaos_damage_%_dealt_as_armour_break": 5.0}}]
    assert conditions.gone_break_supports(skills)[0]["supportStats"] == {"chaos_damage_%_dealt_as_armour_break": 5.0}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions.endurance_supports() is conditions.ENDURANCE_SUPPORTS
    kept = [{"name": "Boneshatter", "supportStats": {conditions.ARMOUR_BREAK_SUPPORT_STAT: 20.0}}]
    assert conditions.gone_break_supports(kept)[0]["supportStats"] == {conditions.ARMOUR_BREAK_SUPPORT_STAT: 20.0}


class _StubBuild:
    def __init__(self, groups, full_dps):
        self._groups, self.stats, self.ctx = groups, {"FullDPS": full_dps}, None

    def groups(self):
        return self._groups


def test_surprise_attack_blinds_only_the_opening_hit_under_1_0(monkeypatch):
    """1.0.0 lines 1188 / 1189: Blind I (Surprise Attack) Blinds full-life enemies only: one Blind at the fight's opening
    hit, its duration over the fight's length; Blind II (Blinding Potency) no longer Blinds."""
    from types import SimpleNamespace

    from builder.search import bosses, conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    pool = conditions.boss_pool(bosses.of({}).name)
    group = {"enabled": True, "gems": [{"name": "Tornado Shot", "support": False},
                                       {"name": "Blind I", "support": True}]}
    me = SimpleNamespace(build=_StubBuild([group], pool / 40.0))  # a 40 s fight
    share, how = conditions.Conditions._opening_blind(me, [])
    assert share == pytest.approx(4.0 / 40.0) and "Full Life" in how and "without opening with it: 0" in how
    renamed = {"enabled": True, "gems": [{"name": "Tornado Shot", "support": False},
                                         {"name": "Surprise Attack", "support": True}]}
    assert conditions.Conditions._opening_blind(SimpleNamespace(build=_StubBuild([renamed], pool / 40.0)), [])[0] > 0
    potency = {"enabled": True, "gems": [{"name": "Tornado Shot", "support": False}, {"name": "Blind II", "support": True}]}
    assert conditions.Conditions._opening_blind(SimpleNamespace(build=_StubBuild([potency], pool / 40.0)), []) is None


def test_the_two_mace_default_attack_alternates_and_lands_one_hit_a_use():
    """1.0.0 lines 1676 / 1709 (the 0.5 game too): the dual-mace Mace Strike alternates weapons; PoB doubles it."""
    from builder.search import conditions

    doubled = {"DualWieldDoubleHits": True}
    assert conditions.mace_strike_alternates(doubled, "Mace Strike")
    assert not conditions.mace_strike_alternates({}, "Mace Strike")  # (the one-mace Mace Strike: not doubled by PoB)
    assert not conditions.mace_strike_alternates(doubled, "Boneshatter")
    assert conditions.dual_wield_hits_per_use(doubled, None, "Mace Strike") is None
    assert conditions.dual_wield_hits_per_use(doubled, 1.5, "Mace Strike") == 1.5
    assert conditions.dual_wield_hits_per_use(doubled, None, "Boneshatter") == 2.0  # (MECH120's reading kept)


def test_overcharge_matches_its_1_0_name_too():
    """1.0.0 line 1293: Overcharge renamed Overamplification; 0.5 builds keep the old name."""
    from builder.search import conditions

    assert set(conditions.OVERCHARGE_NAMES) == {"Overcharge", "Overamplification"}


def test_herald_of_blood_under_1_0_grants_bleed_magnitude_not_aggravate(monkeypatch):
    """1.0.0 line 1060: increased Magnitude of Bleeding (MECHR64: the game files' 6% + 1% a level; the note's 29% at level
    20 doesn't match them); no Aggravate chance."""
    from builder.search import bosses

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert [models.herald_bleed_magnitude(x) for x in (1, 4, 20, 23, 40)] == [7.0, 10.0, 26.0, 29.0, 46.0]
    king = next(iter(bosses.PRESETS))
    cycle, how = models.herald_aggravate_cycle(king, 40, 5.0)
    assert cycle is None and "1.0.0 line 1060" in how


def test_corrupted_blood_under_1_0_doubles_life_loss_up_to_the_pool():
    """1.0.0 line 544: Corrupted Blood removes as much as the Life lost to double it; at most half the Life is held."""
    # no shield, 100 inflicted against 1000 DPS: every inflicted point doubles a point of Life lost: +100 DPS
    extra, how = models.corrupted_blood_extra(100.0, 1000.0, 100_000.0, 0.0)
    assert extra == pytest.approx(100.0) and "Corrupted Blood" in how
    # inflicting faster than the damage: every Life point doubled, x2 on the Life part
    assert models.corrupted_blood_extra(5000.0, 1000.0, 100_000.0, 0.0)[0] == pytest.approx(1000.0)
    # a shield phase banks the pool (at most half the Life), drained in the Life phase
    banked = models.corrupted_blood_extra(100.0, 1000.0, 100_000.0, 100_000.0)[0]
    assert banked > 100.0 * 100_000 / 200_000  # (more than the steady 100 on the Life half alone)
    assert models.corrupted_blood_extra(0.0, 1000.0, 1.0, 0.0) == (0.0, "no Corrupted Blood inflicted or no damage: 0")


def test_corrupting_cry_under_1_0_inflicts_its_level_amount_x1_5_on_a_unique(monkeypatch):
    """1.0.0 line 1217: 21-1033 Corrupted Blood a warcry by the parent gem's level, 50% more on Unique enemies; no own DoT."""
    from builder.search import bosses, conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    # (RECHECK4: the 1.0 data's table, x20 Power x 50% less on a Unique = x10)
    assert models.cry_blood_10(1) == 13.0 and models.cry_blood_10(10) == 259.0 and models.cry_blood_10(20) == 1458.0
    assert models.cry_blood_10(40) == 46183.0 and models.cry_blood_10(99) == 46183.0 and models.CRY_BLOOD_UNIQUE_10 == 10.0
    assert models.cry_blood_10(20, models.TWISTED_BLOOD_LEVELS_10) == 2372.0
    spark = models.Skill("Spark", 1, spell=True)
    cry, cc = models.Skill("Infernal Cry", 2), models.Skill("Corrupted Cry", 2, triggered=True)
    dps = conditions.boss_pool(bosses.of({}).name) / 100
    mods, notes = models.gem_stat_model([spark, cry, cc], stats={"Speed": 1.4, "FullDPS": dps, models.CRY_LEVELS: {2: 20}},
                                        main=spark, groups={2: {"speed": 0.25, "_press": None, "name": "Infernal Cry"}})
    assert any(m.get("name") == "Damage" and m.get("skill") == "Corrupted Cry" and m["value"] == -100 for m in mods)
    note = next(n for n in notes if n.get("entry") == models.CRY_ENTRY)
    assert "14,580 (level 20" in note["basis"] and "x10 on a Unique" in note["basis"] and note["value"].startswith("+")


def test_ailment_base_durations_follow_the_1_0_rules(monkeypatch):
    """1.0.0 lines 547 / 551 / 552: Poison 4 s, Bleeding on Monsters 8 s, Ignite 5 s (0.5: 2 / 5 / 4); Shock unchanged."""
    from builder.search import conditions, fight_ramp

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert [conditions.AILMENT_DURATION[a] for a in ("Poison", "Bleed", "Ignite", "Shock")] == [4.0, 8.0, 5.0, 8.0]
    assert conditions.AILMENT_DURATION.get("Poison") == 4.0 and conditions.AILMENT_DURATION.get("Chill") is None
    assert fight_ramp.ailment_window({}, "Poison") == 4.0 and fight_ramp.ailment_window({"PoisonDuration": 3.1}, "Poison") == 3.1
    assert models.poison_seconds() == 4.0
    mods = conditions.ailment_duration_mods([])
    assert {(m["name"], m["type"], m["value"]) for m in mods} == {
        ("PoisonDurationBase", "OVERRIDE", 4.0), ("BleedDurationBase", "OVERRIDE", 8.0), ("IgniteDurationBase", "OVERRIDE", 5.0)}
    own = conditions.ailment_duration_mods(["Base Bleeding Duration is 1 second"])  # (a build's own override wins)
    assert {m["name"] for m in own} == {"PoisonDurationBase", "IgniteDurationBase"}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert [conditions.AILMENT_DURATION[a] for a in ("Poison", "Bleed", "Ignite")] == [2.0, 5.0, 4.0]
    assert fight_ramp.ailment_window({}, "Ignite") == 4.0 and models.poison_seconds() == 2.0
    assert conditions.ailment_duration_mods([]) == []


def test_pob_takes_the_1_0_ailment_duration_override(engine):
    """1.0.0 lines 547/551 (CalcOffence 5244: env.modDB:Override(nil, "<Ailment>DurationBase")): PoB's Ignite lasts 5 s
    with the mod (Fireball: no weapon needed); Poison 4 s where PoB lists it. (E0: the live 1.0.1 data has both base
    durations itself, so the override must leave them where they are. Was: x1.25 / x2 over 0.5's 4 s / 2 s.)"""
    from builder.search import conditions

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Fireball", "level": 20, "quality": 0}], main=True, fullDPS=True,
                fields=[])
    try:
        engine.call("setAssumptions", mods=[], fields=[])
        before = engine.call("stats", fields=["PoisonDuration", "IgniteDuration"])
        engine.call("setAssumptions", mods=conditions.ailment_duration_mods([]), fields=[])
        after = engine.call("stats", fields=["PoisonDuration", "IgniteDuration"])
        print("PROBE poison duration", before, after)
        i0, i1 = models.number(before.get("IgniteDuration")), models.number(after.get("IgniteDuration"))
        assert i0 == pytest.approx(5.0, rel=0.02) and i1 == pytest.approx(i0)
        p0, p1 = models.number(before.get("PoisonDuration")), models.number(after.get("PoisonDuration"))
        assert p0 == 0 or (p0 == pytest.approx(4.0, rel=0.02) and p1 == pytest.approx(p0))
    finally:
        engine.call("setAssumptions", mods=[], fields=[])
        engine.call("newBuild")


def test_armour_break_lasts_15_s_and_fully_broken_is_25_percent_under_1_0(monkeypatch):
    """1.0.0 lines 560 / 561 / 562: Armour Break and Fully Broken 15 s (was 12); Fully Broken 25% (PoB: 20); Sundered +25%."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.full_break_duration([]) == 15.0
    assert models.full_break_duration(["20% increased Armour Break Duration"]) == pytest.approx(18.0)
    assert models.fully_broken_mods() == [models.raw_mod("FullyBrokenArmourEffect", "INC", 25.0)]  # (20 x 1.25 = 25)
    mods, notes = models.sundered_mods(1.0, "x")
    assert mods == [models.raw_mod("FullyBrokenArmourEffect", "INC", 125.0)]  # (with the 25 above: 20 x 2.5 = 50 = 25 + 25)
    assert "+25%" in notes[0]["value"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.full_break_duration([]) == 12.0 and models.fully_broken_mods() == []
    assert models.sundered_mods(1.0, "x")[0] == [models.raw_mod("FullyBrokenArmourEffect", "INC", 100.0)]


def test_a_unique_bosss_freeze_and_pin_take_3_consumes_under_1_0(monkeypatch):
    """1.0.0 line 566: a Unique's Freeze / Pin is removed (and the 1 s immunity starts) only at the 3rd Consume;
    Electrocute isn't in the line (once). 0.5: once."""
    import math
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.consumes_to_remove("Freeze") == models.consumes_to_remove("Pin") == 3
    # (R10 MODEL19: KeywordPopups Electrocute, 1.0: "2 additional times from Unique enemies", as Freeze / Pin)
    assert models.consumes_to_remove("Electrocute") == 3
    # E[min(3rd use, d)]: k = 1 is (1 - e^-rd) / r; large d gives k / r
    assert models.consumed_last(0.5, 4.0, 1) == pytest.approx((1 - math.exp(-2.0)) / 0.5)
    assert models.consumed_last(2.0, 1e6, 3) == pytest.approx(1.5)
    x = 0.5 * 4.0
    assert models.consumed_last(0.5, 4.0, 3) == pytest.approx(
        sum(1 - sum(math.exp(-x) * x ** m / math.factorial(m) for m in range(n + 1)) for n in range(3)) / 0.5)
    freeze = {"Speed": 2.0, "HitChance": 100, "FreezeBuildupAvg": 50}
    main = {**freeze, "_consumes": {"Freeze": "X"}}
    side = {**freeze, "_side_consumes": {"Freeze": (0.5, "Icestorm", "MEDIUM")}}
    new_main, how = models.immobilised_share(main, "Freeze")
    new_side, side_how = models.immobilised_share(side, "Freeze")
    assert "3rd hit" in how and "1.50 s" in how and "3 uses to remove it" in side_how
    monkeypatch.setenv("POE2_RULES", "0.5")
    old_main, old_how = models.immobilised_share(main, "Freeze")
    assert models.consumes_to_remove("Freeze") == 1 and "next hit (0.50 s)" in old_how
    assert new_main > old_main and new_side > models.immobilised_share(side, "Freeze")[0]


def test_sunder_and_riven_renew_the_full_break_under_1_0(monkeypatch):
    """1.0.0 line 883: Sundered / Riven Armour refresh the Fully Broken duration and inherit it."""
    from builder.search import conditions as c

    monkeypatch.delenv("POE2_RULES", raising=False)
    # Sunder at least once a Full Break: the stint never runs out; rarer: held + held^2 / (2 every)
    assert c.sunder_stint(15.0, 0.5) == c.STINT_CAP
    assert c.sunder_stint(15.0, 1 / 20) == pytest.approx(15 + 225 / 40)
    # Sundered from the first hit (U(0, 2 s)) to the stint's end: all of a never-ending stint
    assert c.sundered_share(0.5, 15.0, 0.0, 6.0) == pytest.approx(1.0, abs=1e-5)
    # cut by a Consume every 3 s: E[max(0, L - first)] / E[L], L ~ U(0, 3), first ~ U(0, 2)
    cut = c.sundered_share(0.5, 15.0, 3.0, 6.0)
    assert 0.3 < cut < 0.6
    # rarer than the Full Break: Sundered held s of each held + first stint when it lands inside
    rare = c.sundered_share(1 / 20, 15.0, 0.0, 6.0)
    assert rare == pytest.approx((15 / 20) * 15 / (15 + 225 / 40), rel=0.02)
    # Riven (lines 883 + 918): each HVR hit renews the Full Break; at least once a Full Break: never runs out
    up, riven, how = c._riven_cycle(4.0, 0.0, 15.0, 1.0)
    assert up == riven == 1.0 and "918" in how
    # rarer (every 30 s): a hit inside half the 15 s Full Breaks, each then 15 s more of Riven
    up, riven, how = c._riven_cycle(4.0, 0.0, 15.0, 1 / 30)
    stint = 15 + 225 / 60
    assert up == pytest.approx(stint / (4 + stint)) and riven == pytest.approx(7.5 / (4 + stint))
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert c.sundered_share(0.5, 12.0, 0.0, 6.0) < 1.0  # (0.5: 6 s, from the first hit, renewed)
    old_up, old_riven, _ = c._riven_cycle(4.0, 0.0, 12.0, 1.0)
    assert old_riven < 1.0


def test_broken_stance_lasts_the_refreshed_daze_and_blocks_none_under_1_0(monkeypatch):
    """1.0.0 line 884: Broken Stance refreshes the Daze and inherits its duration (8 s), not 60 s; the boss stays Dazed."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.stance_rules() == (8.0, True) and models.stance_percent() == 20.0  # (line 1036: 20%)
    # 0.1 hits/s: 0.8 hits in the Daze's 8 s (not 6 in 60 s); a 1 s wait; 20% of 10,000 a hit
    dps, notes = models.broken_stance_model(10_000.0, 1.0, 1.0, 0.1, 1.0)
    assert dps == pytest.approx(2_000.0 * 0.8 / (1.0 + 8.0)) and "20% of" in notes[0]["basis"] and "blocks no Daze" in notes[0]["basis"]
    up, blocked, gained, window, _ = models.broken_stance_window(1.0, 1.0, 0.1)
    assert blocked == 0.0 and window == pytest.approx(8.0) and gained == pytest.approx(0.8)
    # fast hits: still its 10 hits
    assert models.broken_stance_window(1.0, 0.5, 2.0)[2] == 10.0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.stance_rules() == (60.0, False) and models.broken_stance_window(1.0, 1.0, 0.1)[1] > 0


def test_eternal_flame_iii_is_also_found_as_inferno():
    """1.0.0 line 1243: Eternal Flame III renamed Inferno; the name table matches both."""
    assert set(models.ETERNAL_FLAME_III_NAMES) == {"Eternal Flame III", "Inferno"}
    import inspect
    from builder.search import assumptions
    assert "eternal_flame_iii_names()" in inspect.getsource(assumptions)  # (MECH147: through renames10)


def test_jagged_ground_i_lasts_8_s_and_ii_is_also_tectonic_ground_under_1_0(monkeypatch):
    """1.0.0 lines 1279 (Jagged Ground I: 8 s base) and 1280 (Jagged Ground II renamed Tectonic Ground)."""
    from builder.search import conditions as c

    monkeypatch.delenv("POE2_RULES", raising=False)
    stats = {"Speed": 0.05, "HitChance": 100, "AreaOfEffectRadius": 1000}  # (a huge patch: the boss stays in it)
    up, how = c.jagged_ground("Boneshatter", {"Slam", "Attack"}, {"Jagged Ground I"}, stats, endurance_gains=1.0)
    assert up == pytest.approx(0.05 * 8.0, rel=1e-4) and "8 s each" in how
    tect, how2 = c.jagged_ground("Boneshatter", {"Slam", "Attack"}, {"Tectonic Ground"}, stats, aftershock_pct=100)
    old, _ = c.jagged_ground("Boneshatter", {"Slam", "Attack"}, {"Jagged Ground II"}, stats, aftershock_pct=100)
    assert tect == old == pytest.approx(0.05 * 4.0, rel=1e-4) and "Aftershock" in how2
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert c.jagged_ground("Boneshatter", {"Slam", "Attack"}, {"Jagged Ground I"}, stats,
                           endurance_gains=1.0)[0] == pytest.approx(0.05 * 4.0, rel=1e-4)


def test_a_chance_to_sunder_on_hit_line_is_read():
    """1.0.0 line 1500: Morning Star's implicit "15-20% chance to Sunder Fully Broken Armour on Hit"."""
    from builder.search import conditions as c

    assert c.sunder_on_hit(["20% chance to Sunder Fully Broken Armour on Hit"]) == pytest.approx(0.2)
    assert c.sunder_on_hit(["15% chance to Sunder Fully Broken Armour on Hit", "10% chance to Sunder on Hit"]) == \
        pytest.approx(0.25)
    assert c.sunder_on_hit(["Sundered Armour has 20% increased Effect", "20% chance to Blind on Hit"]) == 0.0


def test_a_hammers_chance_for_slams_to_create_jagged_ground_is_read():
    """1.0.0 line 1501: Construct / Fortified Hammer's "25% chance for Slam Skills to create Jagged Ground"."""
    from builder.search import conditions as c

    stats = {"Speed": 0.5, "HitChance": 100, "AreaOfEffectRadius": 1000}
    line = ["25% chance for Slam Skills to create Jagged Ground"]
    up, how = c.jagged_ground("Boneshatter", {"Slam", "Attack"}, set(), stats, texts=line)
    assert up == pytest.approx(0.5 * 0.25 * 4.0, rel=1e-4) and "25% chance for Slam Skills" in how
    assert c.jagged_ground("Ice Strike", {"Attack"}, set(), stats, texts=line)[0] == 0.0  # (not a Slam)


def test_wind_skills_take_every_ground_element_and_the_tamings_chances_under_1_0(monkeypatch):
    """1.0.0 lines 862 (all three elements at once) and 521 (The Taming's chance per element)."""
    from builder.search import conditions as c

    monkeypatch.delenv("POE2_RULES", raising=False)
    stats = {"_shocked_ground": (0.5, "x"), "_chilled_ground": (0.3, "y")}
    got = c.element_gain_shares(c.TWISTER, stats, [])
    assert got["Lightning"][0] == pytest.approx(0.5) and got["Cold"][0] == pytest.approx(0.3)
    taming = ["Wind Skills which can be boosted by Elemental Ground Surfaces have a: 40% chance to count as being boosted "
              "by Ignited Ground, 30% chance to count as being boosted by Shocked Ground, and 25% chance to count as "
              "being boosted by Chilled Ground"]
    got = c.element_gain_shares(c.TWISTER, stats, taming)
    assert got["Fire"][0] == pytest.approx(0.4) and got["Lightning"][0] == pytest.approx(1 - 0.5 * 0.7)
    assert got["Cold"][0] == pytest.approx(1 - 0.7 * 0.75)
    monkeypatch.setenv("POE2_RULES", "0.5")
    one = c.element_gain_shares(c.TWISTER, stats, [])
    assert one["Cold"][0] == 0.0 and one["Lightning"][0] == pytest.approx(1 - 0.5 * 0.7)  # (0.5: one element)


def test_herald_of_plague_under_1_0_keeps_one_a_kill_and_rows_every_poison(monkeypatch):
    """1.0.0 line 1061: all the add's Poisons spread, each to a different enemy where it can."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    found = [models.Skill(name=models.HERALD_OF_PLAGUE)]
    stats = {"AddKillsPerSecond": 0.5, "PoisonStacksMax": 10, "PoisonStackPotential": 0.4, "PoisonDPS": 1000.0,
             "PoisonChancePerHit": 100, "PoisonDuration": 4.0}
    mods, notes = models.herald_of_plague_model(found, stats)
    spread = 0.5 * 4.0 / 2
    assert notes[0]["value"] == f"{1000.0 * ((4 + spread) / 4 - 1):,.0f} DPS"  # (one a kill: the headline)
    every = 1000.0 * (min(10, 4 + spread * 4) / 4 - 1)
    assert "1.0.0 line 1061" in notes[0]["basis"] and f"+{every:,.1f}" in notes[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "line 1061" not in models.herald_of_plague_model(found, stats)[1][0]["basis"]


def test_opening_blows_cover_a_uniques_shield_and_the_top_5_percent_of_its_life():
    """1.0.0 line 546: an Opening Blow is a hit on a Unique above 95% of its Life."""
    from builder.search import conditions as c

    # no shield, box-on DPS = box-off: 5% of the pool, 5% of the time
    assert c.opening_blow_share(0.0, 1.0) == pytest.approx(0.05)
    # box doubles the DPS (ratio 0.5): 0.025 / (0.025 + 0.95)
    assert c.opening_blow_share(0.0, 0.5) == pytest.approx(0.025 / 0.975)
    # a 20% shield: (0.2 + 0.04) / 1 at ratio 1
    assert c.opening_blow_share(0.2, 1.0) == pytest.approx(0.24)
    assert c.opening_blow_share(0.2, 1.0) > c.enemy_full_life_share(0.2, 1.0)
    assert c.OPENING_BLOW_TEXT.search("Opening Blows Heavy Stun enemies")


def test_mark_for_death_under_1_0_raises_every_break_on_the_marked_boss(monkeypatch):
    """1.0.0 lines 1284 / 1285: the Marked boss takes 30% (II: 40%) increased Armour Break."""
    from builder.search import conditions as c

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert c.MARK_BREAK_TAKEN_10 == {"Mark for Death": 30.0, "Mark for Death I": 30.0, "Mark for Death II": 40.0}  # (GAP4: 1.0 name)
    lines = ["Break Armour equal to 10% of Physical Damage dealt"]
    stats = {"Speed": 1.0, "HitChance": 100, "CritChance": 0, "_main_types": {"Attack"}, "_enemy_armour": 12000,
             "PhysicalHitAverage": 2000.0}
    plain = {**stats}
    c._armour_broken(lines, plain)
    marked = {**stats, "_mark_break_taken": (40.0, 0.5, "test")}
    _, how = c._armour_broken(lines, marked)
    assert marked["_break_rate_all"] == pytest.approx(plain["_break_rate_all"] * 1.2) and "x1.200" in how


def test_haemocrystals_consumes_no_bleeding_under_1_0(monkeypatch):
    """1.0.0 line 1261: Haemocrystals no longer consumes Bleeding."""
    from builder.search import conditions as c

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert c.CONSUME_STATS["Bleed"] == () and dict(c.CONSUME_STATS.items())["Bleed"] == ()
    assert "consume_bleed_to_create_X_haemocrystals" not in [s for ids in c.CONSUME_STATS.values() for s in ids]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert c.CONSUME_STATS["Bleed"] == ("consume_bleed_to_create_X_haemocrystals",)


def test_the_builds_freeze_and_pin_consume_raisers_add_to_the_unique_three_under_1_0(monkeypatch):
    """(RECHECK4, the 1.0 files) One with Winter / the Crescent and Lunar Quarterstaff implicit / Conquerors' mods
    ('Freeze you inflict can be Consumed +1 times before being removed'), Conquerors' gloves ('Pinned you inflict on Rare
    or Unique targets can be Consumed +1 time ...') and Rhythm of Ice's 5% Surpassing per Power (x the boss's 20 = +1)
    raise the boss's 3; Specialty Sapper's 'Freeze / Electrocute you inflict with Hazards can be Consumed an additional
    time' adds +1 only when the inflicting skill is a Hazard (Electrocute: 1 by default). Frostfire consumes them all."""
    from builder.search import conditions as c

    monkeypatch.delenv("POE2_RULES", raising=False)
    lines = ["Freeze you inflict can be Consumed +1 times before being removed",
             "5% Surpassing chance per monster Power for Freeze you inflict to be Consumable +1 time before being removed",
             "Pinned you inflict on Rare or Unique targets can be Consumed +1 time before being removed",
             "Freeze you inflict with Hazards can be Consumed an additional time"]
    # (the manager's 12:55 ruling: Freeze's Surpassing line is main's r10_models10 reader's, skipped here; Pin's stays,
    # at its expected value: 7.5% x 20 Power = 150% -> 1.5, no floor)
    assert c.consume_extras(lines) == {"Freeze": 1, "Pin": 1}
    assert c.consume_extras(lines[1:2]) == {}
    pin = "7.5% Surpassing chance per monster Power for Pin you inflict to be Consumable +1 time before being removed"
    assert c.consume_extras([pin]) == {"Pin": pytest.approx(1.5)}
    sapper = lines[3:] + ["Electrocute you inflict with Hazards can be Consumed an additional time"]
    assert c.consume_extras(lines + sapper[1:], hazard=True) == {"Freeze": 2, "Pin": 1, "Electrocute": 1}
    assert c.consume_extras(sapper) == {}  # (not a Hazard: nothing)
    assert models.hazard_skill({"tags": ["hazard"]}, "X") and not models.hazard_skill({}, "Spark")
    assert models.consumes_to_remove("Freeze", 2) == 5 and models.consumes_to_remove("Electrocute", 0) == 3  # (R10 MODEL19)
    assert models.consumes_to_remove("Electrocute", 1) == 4  # (RECHECK4: Specialty Sapper on a Hazard's Electrocute; MODEL19: on the 3)
    assert models.consumes_to_remove("Electrocute", {"_consume_extra": {"Electrocute": 1}}) == 4
    freeze = {"Speed": 2.0, "HitChance": 100, "FreezeBuildupAvg": 50, "_consumes": {"Freeze": "X"}}
    assert "5th hit" in models.immobilised_share({**freeze, "_consume_extra": {"Freeze": 2}}, "Freeze")[1]
    _, notes = models.frostfire_10(50.0, 0.2, 4.0, "Spark", extra=1)
    assert "all 4 of its Freeze consumptions" in notes[0]["basis"] and "125% more" in notes[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.consumes_to_remove("Freeze", 2) == 1 and models.consumes_to_remove("Electrocute", 1) == 1
