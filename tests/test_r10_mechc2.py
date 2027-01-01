"""R10 MECHCB1 (MECH-C2): the 1.0 rules of the lane's queue rows (builder/search/r10_mechc2.py), each pinned under 1.0
(the default) and, where the 0.5 reading is kept, under POE2_RULES=0.5. Pure: no PoB."""
import pytest

from builder.search import r10_mechc2
from builder.search import models


@pytest.fixture(autouse=True)
def _pob_data_05(monkeypatch):
    """(MAINFIX1, AUDIT96 403p) This file pins its 1.0 corrections over PoB's 0.5 numbers: models.pob_data_05() and
    data10.active() say which PoB data is in force, and the corrections step aside over PoB's approved 1.0 data overlay
    (on by default since 14 Dec), whose numbers are 1.0's already. So every test here sets the 0.5 data; a test that
    sets models.POB_DATA_05 itself still wins. (checked for Earthshatter: the overlay's act_str.lua spike_slam_max_spikes
    by level, 5 / 6 / 7 / ... / 9 at 20, equals models.EARTHSHATTER_SPIKES_1_0; AUDIT96 checked the cast times. The
    overlay side of the other corrections here is pinned by no test: UNVERIFIED per model.)"""
    from builder.pob import data10

    monkeypatch.setattr(models, "POB_DATA_05", True)
    monkeypatch.setattr(data10, "active", lambda *a, **k: False)


@pytest.fixture(autouse=True)
def _pob_data_05(monkeypatch):
    """(FIXUP11, the manager's 18 Dec 01:29 overlay-on decision) The 1.0 corrections tested here apply while PoB's data
    is 0.5's (models.pob_data_05); over the approved 1.0 overlay PoB's data holds them and they stand down: right. The
    tests pin that 0.5-data path (as test_r10_mechbc1); test_corrections_stand_down_over_the_overlay checks the rest."""
    from builder.search import models

    monkeypatch.setattr(models, "POB_DATA_05", True)


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


def test_pinnacle_of_power_holds_12_s_a_press_in_1_0(rules10):
    """1.0.0 line 369: a base duration of 12 s (previously 5 s a Power Charge consumed). 3 charges a press, one press
    every 20 s (0.15 charges/s): 12 s of 20 = 60% (0.5 read 15 s = 75%)."""
    up, hold = r10_mechc2.pinnacle_uptime(0.15, 3, 5.0, 1.0)
    assert hold == pytest.approx(12.0)
    assert up == pytest.approx(0.05 * 12.0)
    up, hold = r10_mechc2.pinnacle_uptime(0.15, 3, 5.0, 1.5)  # (Skill Effect Duration still scales the base)
    assert hold == pytest.approx(18.0) and up == pytest.approx(0.9)
    assert r10_mechc2.pinnacle_uptime(0.0, 3, 5.0, 1.0) == (0.0, 0.0)
    assert r10_mechc2.pinnacle_uptime(0.15, 0, 5.0, 1.0) == (0.0, 0.0)  # (no maximum: can't be pressed)


def test_pinnacle_of_power_05_reading_kept(rules05):
    up, hold = r10_mechc2.pinnacle_uptime(0.15, 3, 5.0, 1.0)
    assert hold == pytest.approx(15.0) and up == pytest.approx(0.75)


def test_sanguine_tides_05_node_counts_nothing_in_1_0(rules10):
    """1.0.0 line 749: Sanguine Tides reworked (Blood Reservoir); the 0.5 Life-Flask-charge buff is gone."""
    from builder.search import models

    class Inputs:
        def has(self, name):
            return name == models.SANGUINE

        def condition(self, name, default):
            return default
    mods, notes = models.sanguine_model(Inputs(), {"Life": 1000, "LifePerSecondCost": 100}, 60)
    assert mods == [] and notes[0]["label"] == "Sanguine Tides (1.0)"
    # (AUDIT66 A66-3) MEDIUM, and the 0.5 model's gain as a row: 2.5 x 10% of Life a second = 25%, capped at 40% x 60
    assert notes[0]["confidence"].startswith("MEDIUM") and "if 1.0 keeps the 0.5 lines" in notes[0]["row"]
    assert "24.0%" in notes[0]["row"]


def test_sanguine_tides_05_node_kept_under_05(rules05):
    from builder.search import models

    class Inputs:
        def has(self, name):
            return name == models.SANGUINE

        def condition(self, name, default):
            return default
    mods, notes = models.sanguine_model(Inputs(), {"Life": 1000, "LifePerSecondCost": 100}, 60)
    assert mods and "Physical" in notes[0]["label"]


def test_a_bypass_restarts_the_cooldown_in_1_0(rules10):
    """1.0.0 line 855: bypassing a cooldown restarts it. 8 s cooldown (p = 0.125/s), spares at e = 0.125/s: the uses
    become e / (1 - e^-1) = 0.1977/s, so the bypass adds 0.0727/s, not 0.125/s (0.5)."""
    import math
    from builder.search import conditions
    added = r10_mechc2.bypass_restart_added(0.125, 0.125)
    assert added == pytest.approx(0.125 / (1 - math.exp(-1)) - 0.125)
    assert added < 0.125
    assert r10_mechc2.bypass_restart_added(10.0, 0.125) == pytest.approx(10.0 - 0.125, rel=1e-3)  # (spares swamp it)
    assert r10_mechc2.bypass_restart_even(0.1, 0.125) == 0.0
    mods, rows, inc = conditions.bypass_mods({"Infernal Cry": (0.125, "x", 0.5, 8.0)}, False,
                                             {"Infernal Cry": (0.125, 1.5)})
    assert inc["Infernal Cry"] == pytest.approx(100 * added * 8.0)
    assert "restarts the cooldown" in rows[0]["basis"]


def test_a_bypass_adds_its_uses_under_05(rules05):
    from builder.search import conditions
    assert r10_mechc2.bypass_restart_added(0.125, 0.125) == 0.125
    _, _, inc = conditions.bypass_mods({"Infernal Cry": (0.125, "x", 0.5, 8.0)}, False, {"Infernal Cry": (0.125, 1.5)})
    assert inc["Infernal Cry"] == pytest.approx(100.0)


def test_arcane_surge_lasts_8_s_and_the_support_fills_at_40_pct_in_1_0(rules10):
    """1.0.0 line 554 (8 s, was 4) and 1176 (the support: 40% of maximum Mana, was 100%; 8 s, was 10)."""
    import math
    from builder.search import conditions
    assert r10_mechc2.arcane_surge_default_s(4.0) == 8.0
    assert r10_mechc2.arcane_surge_support(100.0, 10.0) == (40.0, 8.0)
    up, how = conditions._arcane_surge_source("10% chance to gain Arcane Surge on Hit", [], {"Speed": 1.0})[:2]
    assert "8 s" in how
    stats = {"Mana": 1000.0, "ManaPerSecondCost": 50.0, "_main_types": {"Spell"}}
    line = "Gain Arcane Surge for 8 seconds after Spending a total of 40% of your Maximum Mana on Supported Skills"
    up = conditions._arcane_surge_source(line, [line], stats)[0]
    assert up == pytest.approx(8 / (8 + 400 / 50))


def test_arcane_surge_05_numbers_kept(rules05):
    assert r10_mechc2.arcane_surge_default_s(4.0) == 4.0
    assert r10_mechc2.arcane_surge_support(100.0, 10.0) == (100.0, 10.0)


def test_living_bomb_and_frost_bomb_infusions_are_collected_from_range_in_1_0(rules10):
    """1.0.0 line 929: Living Bomb / Frost Bomb / Orb of Storms Infusions collected however far away; Snap's and Siphon
    Elements' keep the 0.5 out-of-reach rule (the line doesn't name them)."""
    from builder.search.assumptions import BOSS_SPOT_INFUSIONS, infusion_supply
    assert r10_mechc2.out_of_reach_infusions(BOSS_SPOT_INFUSIONS) == ("Snap", "Siphon Elements")
    far, used = infusion_supply({"Living Bomb": {}}, [], set(), bomb=(0.5, ""), far=True)
    assert far["Fire"] == pytest.approx(0.5) and not any("out of reach" in u for u in used)


def test_boss_spot_infusions_05_rule_kept(rules05):
    from builder.search.assumptions import BOSS_SPOT_INFUSIONS
    assert r10_mechc2.out_of_reach_infusions(BOSS_SPOT_INFUSIONS) == BOSS_SPOT_INFUSIONS


def test_the_four_skills_lose_their_cooldown_as_the_main_skill_in_1_0(rules10):
    """1.0.0 line 930: Flameblast, Eye of Winter, Snap, Lightning Conduit: no cooldown (PoB's OVERRIDE 0 on the main)."""
    for name in r10_mechc2.COOLDOWN_REMOVED_10:
        mods, notes = r10_mechc2.cooldown_removed_mods(name)
        assert mods[0]["name"] == "CooldownRecovery" and mods[0]["type"] == "OVERRIDE" and mods[0]["value"] == 0
        assert mods[0]["skill"] == name and "1.0.0 line 930" in notes[0]["basis"]
        assert "read elsewhere" not in notes[0]["basis"] and r10_mechc2.COOLDOWN_REMOVED_OTHERS[name] in notes[0]["basis"]
    # (AUDIT66 A66-20) the note names where each one's other 1.0 lines live
    assert "MECHBC1" in r10_mechc2.cooldown_removed_mods("Snap")[1][0]["basis"]
    assert r10_mechc2.cooldown_removed_mods("Spark") == ([], [])
    assert r10_mechc2.cooldown_removed_mods(None) == ([], [])


def test_the_four_skills_keep_their_cooldown_under_05(rules05):
    assert r10_mechc2.cooldown_removed_mods("Flameblast") == ([], [])


def test_rampage_costs_4_rage_a_second_and_deals_6_pct_more_in_1_0(rules10):
    """1.0.0 line 998."""
    table = {"Rampage": 5.0, "Flame Breath": 6.0}
    assert r10_mechc2.rage_per_second("Rampage", table) == 4.0
    assert r10_mechc2.rage_per_second("Flame Breath", table) == 6.0
    mods, notes = r10_mechc2.rampage_mods("Rampage")
    assert mods[0]["name"] == "Damage" and mods[0]["type"] == "MORE" and mods[0]["value"] == 6.0
    assert r10_mechc2.rampage_mods("Flame Breath") == ([], [])


def test_rampage_05_numbers_kept(rules05):
    assert r10_mechc2.rage_per_second("Rampage", {"Rampage": 5.0}) == 5.0
    assert r10_mechc2.rampage_mods("Rampage") == ([], [])


def test_boneshatter_gains_3_endurance_charges_a_stun_of_the_boss_in_1_0(rules10, monkeypatch):
    """1.0.0 line 953: 3 Endurance Charges a HEAVY Stun of a Unique (the boss), Boneshatter as the main skill (RECHECK3D:
    the 1.0 gem text grants them on Heavy Stunning; Light Stuns none)."""
    from builder.search import conditions, models
    monkeypatch.setattr(models, "stun_rate", lambda stats, melee=False: (0.2, "test stuns"))
    monkeypatch.setattr(models, "heavy_stun_rate", lambda stats: (0.05, "test heavy"))
    got = r10_mechc2.boneshatter_charge_gains("Endurance", {"_main_skill": "Boneshatter"})
    assert got[0][1] == "Endurance" and got[0][2][0] == pytest.approx(0.15) and "test heavy" in got[0][2][1]
    assert r10_mechc2.boneshatter_charge_gains("Frenzy", {"_main_skill": "Boneshatter"}) == []
    assert r10_mechc2.boneshatter_charge_gains("Endurance", {"_main_skill": "Sunder"}) == []
    assert conditions._r10_skill_charge_gains("Endurance", {"_main_skill": "Boneshatter"})[0][2][0] == pytest.approx(0.15)
    assert r10_mechc2.mark_consume_count() == 3.0


def test_boneshatter_and_sniper_mark_05_kept(rules05):
    assert r10_mechc2.boneshatter_charge_gains("Endurance", {"_main_skill": "Boneshatter"}) == []
    assert r10_mechc2.mark_consume_count() == 1.0


def test_snipers_mark_grants_3_frenzy_charges_a_consume_on_the_boss_in_1_0(rules10):
    """1.0.0 line 898: 3 Frenzy Charges when the Mark is consumed on a Unique."""
    from builder.search.conditions import _charge_rate
    sniper = ("Mark a target. The next Critical Hit the target receives Activates the Mark, Consuming it to deal extra "
              "damage and grant you a Frenzy Charge.")
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "enemySkillTime": 1.0, "_mark_uses": 0.1}
    rate, how = _charge_rate(sniper, "Frenzy", stats)
    assert rate == pytest.approx(0.3) and "1.0.0 line 898" in how


def test_remnants_of_kalguur_spawn_on_immobilising_in_1_0(rules10, monkeypatch):
    """1.0.0 line 1045: on Immobilising (Freeze, Electrocute, Pin, Heavy Stun), no longer on any Stun."""
    from builder.search import models
    seen = {}

    def immobilise(stats, events):
        seen["events"] = set(events)
        return 0.4, "test"
    monkeypatch.setattr(models, "immobilise_rate", immobilise)
    monkeypatch.setattr(models, "stun_rate", lambda stats, melee=False: (9.0, "stuns"))
    rate, how = r10_mechc2.kalguur_events({}, True)
    assert rate == 0.4 and seen["events"] == {"freeze", "electrocute", "pin", "stun"} and "1045" in how


def test_remnants_of_kalguur_05_reads_stuns(rules05, monkeypatch):
    from builder.search import models
    monkeypatch.setattr(models, "stun_rate", lambda stats, melee=False: (9.0, "stuns"))
    assert r10_mechc2.kalguur_events({}, True) == (9.0, "stuns")


def test_banners_cost_100_glory_gain_10_a_hit_on_the_boss_last_10_s_and_stand_one_per_type_in_1_0(rules10):
    """1.0.0 line 1050."""
    from types import SimpleNamespace

    from builder.search import conditions
    from builder.search.conditions import Conditions
    assert r10_mechc2.glory_skill("War Banner", (200, {"attack hit": 20})) == (100.0, {"attack hit": 10.0})  # (U605: 5 before)
    assert r10_mechc2.glory_skill("Ancestral Cry", (100, {"ignite": 20})) == (100, {"ignite": 20})
    assert r10_mechc2.banner_seconds(9.8, 1.5, 9.8) == pytest.approx(15.0)
    assert r10_mechc2.banner_seconds(9.8, None, 9.8) == pytest.approx(10.0)
    assert r10_mechc2.banner_metres(6.0) == 6.1
    assert conditions.banner_limit(["+1 to maximum number of placed Banners"])[0] == float("inf")
    calls = {
        "activeSkills": {"skills": [{"name": "Mace Strike", "group": 1, "attack": True, "disabled": False}]},
        "stats": {"Speed": 0.5, "HitChance": 100},
        "groups": {"mainSocketGroup": 1, "groups": [{"index": 1, "gems": [{"name": "Mace Strike"}]},
                                                     {"index": 2, "gems": [{"name": "War Banner"}]},
                                                     {"index": 3, "gems": [{"name": "Dread Banner"}]}]},
        "useRates": {"rates": [{"index": 2, "duration": 9.8, "durationMod": 1.0},
                               {"index": 3, "duration": 9.8, "durationMod": 1.0}]},
        "sourceLines": {"lines": []},
    }
    build = SimpleNamespace(call=lambda what, **_: calls[what])
    build.main_group = lambda: calls["groups"]["groups"][0]
    cond = Conditions.__new__(Conditions)
    cond.build, cond.main_skill, cond.main_types = build, "Mace Strike", set()
    up, how = cond._banner_share(["War Banner", "Dread Banner"])
    # 0.5 hits/s, 10 Glory each: 5 Glory/s, a banner every 20 s, standing 10 s: up 50%; both types stand at once (no shared cut)
    assert up == pytest.approx(0.5 * 10 / 100 * 10.0) and "only 1 stands" not in how and "half again, 5 each" in how


def test_banners_05_numbers_kept(rules05):
    from builder.search import conditions
    assert r10_mechc2.glory_skill("War Banner", (200, {"attack hit": 20})) == (200, {"attack hit": 20})
    assert r10_mechc2.banner_seconds(9.8, 1.5, 9.8) == 9.8
    assert conditions.banner_limit([])[0] == 1


def test_magma_barrier_imbues_in_4_s_and_cooldown_recovery_shortens_it_in_1_0(rules10, monkeypatch):
    """1.0.0 line 1059: fully Imbued after 4 s (was 8); Cooldown Recovery Rate applies."""
    monkeypatch.setattr("builder.search.boss_hits.shares", lambda stats: (0.0, 0.0))  # (U483: a boss whose every hit can be Blocked)
    from builder.search import conditions
    rate, how = conditions.magma_barrier_rate({"_raised_share": 1.0}, 0.5)
    assert rate == pytest.approx(1 / (4.0 + 2.0)) and "4 s charge-up" in how and "1059" in how
    rate, how = conditions.magma_barrier_rate({"_raised_share": 1.0, r10_mechc2.MAGMA_CDR_KEY: 2.0}, 0.5)
    assert rate == pytest.approx(1 / (2.0 + 2.0)) and "Cooldown Recovery x2.00" in how


def test_magma_barrier_05_charge_up_kept(rules05, monkeypatch):
    monkeypatch.setattr("builder.search.boss_hits.shares", lambda stats: (0.0, 0.0))  # (U483: a boss whose every hit can be Blocked)
    from builder.search import conditions
    assert conditions.magma_barrier_rate({"_raised_share": 1.0}, 0.5)[0] == pytest.approx(1 / (8.0 + 2.0))


def test_ailiths_chimes_grants_a_power_charge_each_combo_expend_in_1_0(rules10):
    """1.0.0 line 1168: a Power Charge when expending Combo (was 25% a Combo expended)."""
    from builder.search import conditions
    ailith = next(t for t, n in conditions.POWER_SUPPORT_TEXT.items() if n == conditions.AILITH)
    on = {"Speed": 2.0, "HitChance": 100, "_combo_on_use": (6.0, "6 Combo"),
          "_power_supports": {conditions.AILITH: "on the main skill"}}
    rate, how = conditions._charge_rate(ailith, "Power", on)
    assert rate == pytest.approx(2.0) and "1.0.0 line 1168" in how
    assert conditions._charge_rate(ailith, "Power", {**on, "_combo_on_use": (0.0, "")})[0] == 0.0


def test_ailiths_chimes_05_kept(rules05):
    assert r10_mechc2.ailith_charges(4.0, 2.0, 0.25)[0] == pytest.approx(2.0)
    assert r10_mechc2.ailith_charges(6.0, 2.0, 0.25)[0] == pytest.approx(3.0)


def test_combo_finisher_counts_in_1_0(rules10):
    """1.0.0 lines 1210-1211: Combo Finisher I needs 6 Combo (was 3); II needs 8 (was 5). The count is lifted only where
    the data still holds the 0.5 value."""
    from builder.search.usage import combo_decayed, combo_delay, requirements
    stat = "support_combo_finisher_required_number_of_combo_stacks"
    one = requirements("Combo Finisher I", {"addsUsageCondition": True, "stats": {stat: 3}})
    assert [(r.kind, r.amount, r.label) for r in one] == [("combo", 6.0, "6 Combo per use")]
    assert requirements("Combo Finisher II", {"addsUsageCondition": True, "stats": {stat: 5}})[0].amount == 8.0
    assert requirements("Combo Finisher II", {"addsUsageCondition": True, "stats": {stat: 9}})[0].amount == 9.0
    # (the 6 s falloff is GEM77's general rule, usage.combo_base_delay: AUDIT66 A66-26; not changed here)
    # (TRAIN 171: GEM77's general 1.0 rule is merged, b238484e9: every Combo skill's Combo falls off after 6 s under 1.0)
    assert combo_delay("Combo Finisher I") == 6.0 and not combo_decayed("Combo Finisher I", 6, 0.3)


def test_combo_finisher_more_damage_lifted_in_1_0(rules10):
    """1.0.0 lines 1210-1211 (AUDIT66 A66-26): 40% more (was 25%), 50% more (was 40%), while PoB's data is 0.5's."""
    stat = r10_mechc2.COMBO_STAT
    rules = {"Combo Finisher I": {"stats": {stat: 3}}, "Combo Finisher II": {"stats": {stat: 5}}}
    mods, notes = r10_mechc2.combo_finisher_mods("Falling Thunder", ["Combo Finisher I", "Fork"], rules)
    assert [(m["name"], m["type"], round(m["value"], 3), m.get("skill")) for m in mods] == [
        ("Damage", "MORE", 12.0, "Falling Thunder")] and "40% more" in notes[0]["label"]
    mods, _ = r10_mechc2.combo_finisher_mods("Falling Thunder", ["Combo Finisher II"], rules)
    assert mods[0]["value"] == pytest.approx((1.5 / 1.4 - 1) * 100, abs=1e-3)
    new = {"Combo Finisher I": {"stats": {stat: 6}}}  # (1.0 data: PoB's own More is 1.0's)
    assert r10_mechc2.combo_finisher_mods("Falling Thunder", ["Combo Finisher I"], new) == ([], [])
    assert r10_mechc2.combo_finisher_mods(None, ["Combo Finisher I"], rules) == ([], [])


def test_combo_finisher_05_kept(rules05):
    from builder.search.usage import combo_delay, requirements
    stat = "support_combo_finisher_required_number_of_combo_stacks"
    assert requirements("Combo Finisher I", {"addsUsageCondition": True, "stats": {stat: 3}})[0].amount == 3.0
    assert combo_delay("Combo Finisher I") == 4.0
    assert r10_mechc2.combo_finisher_mods("Falling Thunder", ["Combo Finisher I"], {}) == ([], [])


NEBULOCH_10 = "Attacks consume an Endurance Charge to gain 150% of Damage as extra Chaos Damage"  # (COV75's raw_1_0)


def test_nebulochs_1_0_line_spends_an_endurance_charge_in_1_0(rules10):
    """1.0.0 line 288 (manager 08 Dec 19:45: COV75 models the gain, MECH-C wires the spending): the 1.0 line counts
    as an Endurance consumer like the 0.5 crit line, which imported copies keep."""
    from builder.search.conditions import NEBULOCH_CRIT
    assert r10_mechc2.nebuloch_spends(NEBULOCH_10, NEBULOCH_CRIT)
    assert r10_mechc2.nebuloch_spends(" Attacks consume an Endurance Charge to Critically Hit ", NEBULOCH_CRIT)
    assert not r10_mechc2.nebuloch_spends("Take 100 Chaos damage per second per Endurance Charge", NEBULOCH_CRIT)


def test_nebulochs_1_0_line_not_read_under_05(rules05):
    from builder.search.conditions import NEBULOCH_CRIT
    assert not r10_mechc2.nebuloch_spends(NEBULOCH_10, NEBULOCH_CRIT)
    assert r10_mechc2.nebuloch_spends("Attacks consume an Endurance Charge to Critically Hit", NEBULOCH_CRIT)


def test_ancestral_spirit_turtle_gives_endurance_in_1_0(rules10):
    """1.0.0 line 609: an Endurance Charge every 6 s inside the Turtle's aura; each spirit a Turtle 1 in 4 (LOW)."""
    key = r10_mechc2.ANCESTRAL_SPIRITS_KEY
    [(text, kind, (rate, how))] = r10_mechc2.turtle_charge_gains("Endurance", {key: (2.0, "Totem Limit 2")})
    assert kind == "Endurance" and rate == pytest.approx((1 - 0.75 ** 2) / 6) and "line 609" in how
    assert "R101-36, MEDIUM" in how and "re-place your totems until a Turtle" in how  # (RESEARCH101 via the manager)
    assert r10_mechc2.turtle_charge_gains("Power", {key: (2.0, "")}) == []
    assert r10_mechc2.turtle_charge_gains("Endurance", {}) == []
    from builder.search import conditions
    assert conditions._r10_skill_charge_gains("Endurance", {key: (1.0, "one")})[0][2][0] == pytest.approx(0.25 / 6)


def test_ancestral_spirit_turtle_05_gives_none(rules05):
    assert r10_mechc2.turtle_charge_gains("Endurance", {r10_mechc2.ANCESTRAL_SPIRITS_KEY: (2.0, "")}) == []


def test_perfection_and_rhythm_1_0_numbers(rules10):
    """1.0.0 lines 1295 / 1358: Perfection 3 stacks x 8% more; Tasalio's Rhythm 3 stacks x 15% more, 50% shorter
    window a stack."""
    from builder.search import models
    main = models.Skill(name="Snipe", group=1, attack=True, stat_set="Arrow")
    mods, notes = models.perfection_model(main, [models.PERFECTION, models.TASALIO], 1.0, texts=[])
    assert sorted((m["value"], bool(m.get("skill"))) for m in mods) == [(24.0, False), (45.0, True)]
    rhythm = next(n for n in notes if "Rhythm" in n["label"])
    assert "2 held x1.30, 1 held x1.15, 0 held x1.00" in rhythm["basis"]
    assert "x0.25 of the plain one" in rhythm["basis"] and "50% shorter a stack" in rhythm["basis"]
    assert "clears all 3" in rhythm["play"]
    mods, notes = models.perfection_model(main, [models.PERFECTION], 0.25)
    # (MECHD26 8d4fe08a4, R102-5: a release inside every 10 s keeps all 3 stacks, the headline; each stack its own 10 s,
    # min(3, 0.25 x 10 s) x 8% = 20%, is now the row: AUDIT66 A66-90)
    assert mods[0]["value"] == pytest.approx(8.0 * 3)
    assert "2.50 stacks, 20.0% more" in next(n for n in notes if "Perfection" in n["label"])["basis"]


def test_perfection_and_rhythm_05_kept(rules05):
    assert r10_mechc2.perfection_numbers(5.0, 4) == (5.0, 4)
    assert r10_mechc2.tasalio_numbers(10.0, 5, 0.3) == (10.0, 5, 0.3)


def test_garukhans_resolve_needs_12_combo_in_1_0(rules10):
    """1.0.0 line 1260: Garukhan's Resolve joins the Combo Finisher family and needs 12 Combo a use."""
    from builder.search.usage import requirements
    rules = {"Fireball": {"usageCondition": True}}
    patched = r10_mechc2.usage_rules_10(rules)
    need = requirements(r10_mechc2.GARUKHAN, patched[r10_mechc2.GARUKHAN])
    assert [(r.kind, r.amount) for r in need] == [("combo", 12.0)] and patched["Fireball"] == rules["Fireball"]
    rules["Spark"] = {"stats": {}}  # (a live overlay: later changes to the table show through)
    assert "Spark" in patched and r10_mechc2.GARUKHAN not in rules
    own = {r10_mechc2.GARUKHAN: {"stats": {r10_mechc2.COMBO_STAT: 10}}}
    assert r10_mechc2.usage_rules_10(own) is own  # (the 1.0 data's own count passes through)


def test_garukhans_resolve_05_no_combo(rules05):
    rules = {"Fireball": {}}
    assert r10_mechc2.usage_rules_10(rules) is rules


def test_blood_reservoir_from_the_builds_leech_in_1_0(rules10):
    """1.0.0 line 749; the INSTALLED 1.0's LeechBearerPlayer rows (RECHECK2, 27312575): 100% of Life leeched stored (not
    poe2db's 300%) up to 16190 (level 19), no cooldown; pressed full: the cap a second for 8 s; a cycle the fill time, at
    least 8 s: min(8 L, cap)."""
    dps, notes = r10_mechc2.blood_reservoir_model(True, 200.0)  # (fills 200 a second: 81 s)
    assert dps == pytest.approx(8 * 200.0) and notes[0]["confidence"].startswith("MEDIUM")
    assert "no cooldown" in notes[0]["basis"] and "1.0.0 line 749" in notes[0]["basis"]
    # (RECHECK3C) the cap at the shared granted level (granted_level: PoB's rule, 84-89 -> gem 19, 90 -> 20, 78-83 -> 18)
    cap = r10_mechc2.blood_reservoir_cap(19)
    assert cap == 16190.0 and r10_mechc2.BLOOD_RESERVOIR_STORE_10 == 1.0 and r10_mechc2.BLOOD_RESERVOIR_COOLDOWN_10 == 0
    dps, notes = r10_mechc2.blood_reservoir_model(True, 5000.0, char_level=85)  # (a fast fill: the 8 s expulsion binds)
    assert dps == pytest.approx(cap) and "10 s cooldown: 12,952" in notes[0]["basis"]
    assert "gem level 20 (cap 20,343): 20,343" in notes[0]["basis"] and "gem level 18 (cap 12,851)" in notes[0]["basis"]
    assert "gem level 19 at character level 85" in notes[0]["basis"] and "UNVERIFIED for 1.0" in notes[0]["basis"]


def test_blood_reservoir_cap_by_granted_level(rules10):
    """(RECHECK3C, the manager 11 Dec item 2) the export's cap at every gem level (LeechBearerPlayer
    leech_bearer_maximum_stored_physical_damage, 27312575), read at granted_level's level: a fast fill reaches the cap."""
    def capped(char_level):
        return r10_mechc2.blood_reservoir_model(True, 50000.0, char_level=char_level)
    assert capped(80)[0] == pytest.approx(12851.0)  # (gem 18: the old 16190 was an OVERCOUNT here)
    assert capped(95)[0] == pytest.approx(20343.0)  # (gem 20: an UNDERCOUNT before)
    assert capped(1)[0] == pytest.approx(58.0)  # (gem 1: GGG's level-1 card's 58)
    dps, notes = capped(None)  # (unread: gem level 20, said; its row: 19 only)
    assert dps == pytest.approx(20343.0) and "character level unread" in notes[0]["basis"]
    assert "gem level 21" not in notes[0]["basis"] and "gem level 19 (cap 16,190)" in notes[0]["basis"]
    assert r10_mechc2.blood_reservoir_cap(0) == 58.0 and r10_mechc2.blood_reservoir_cap(40) == 20343.0
    # blood_reservoir_10 reads the character level from build.ctx
    build = _ReservoirBuild(50000.0, {})
    build.ctx = type("Ctx", (), {"level": 80})()
    assert r10_mechc2.blood_reservoir_10(build)[0] == pytest.approx(12851.0)
    assert r10_mechc2.blood_reservoir_model(True, 0.0)[0] == 0.0
    assert r10_mechc2.blood_reservoir_model(False, 200.0) == (0.0, [])
    # (R10 NEWD4; the 1.0 rows) Life Remnants' Life stored at 200% at every level: 200 leeched + 100 from Remnants fills
    # 200 + 2 x 100 = 400 a second: 8 s x 400 a cycle = 8 x 200 + 16 x 100
    dps, notes = r10_mechc2.blood_reservoir_model(True, 200.0, 100.0)
    assert dps == pytest.approx(8 * 200.0 + 16 * 100.0) and "unscalable" in notes[0]["basis"]
    assert "52703" in notes[0]["basis"] and "without the Remnants: 1,600" in notes[0]["basis"]
    only, _ = r10_mechc2.blood_reservoir_model(True, 0.0, 100.0)  # (no Leech, Remnants alone)
    assert only == pytest.approx(16 * 100.0)


def test_blood_reservoir_05_none(rules05):
    assert r10_mechc2.blood_reservoir_model(True, 200.0) == (0.0, [])
    assert r10_mechc2.blood_reservoir_10(_ReservoirBuild(200.0, {})) == (0.0, [])


class _ReservoirBuild:
    """A build for blood_reservoir_10: PoB's LifeLeechRate, the recovery step's sources, the node or not."""
    def __init__(self, leech: float, sources: dict, node: bool = True):
        self.leech, self.recovery_sources, self.node = leech, sources, node

    def call(self, what, **_):
        if what == "facts":
            return {"passives": [{"name": "Sanguimancy"}] + ([{"name": "Sanguine Tides"}] if self.node else [])}
        if what == "getConfig":  # (U416: it stands beside the boss)
            return {"input": {"enemyDistance": 20}}
        return {"LifeLeechRate": self.leech}


def test_blood_reservoir_10_reads_this_pass_kept_leech_and_remnants(rules10):
    """(R10 MECHCB2) the build's own sources, this pass's: PoB's Leech less what the boss resists (recovery's
    LifeLeechResisted, negative), and the Life Remnants' Life (Sanguimancy's, every Blood Mage's): 1 x 150 + 2 x 99.6
    (RECHECK2: 1.0 stores 100% of the Leech, not 300%)."""
    build = _ReservoirBuild(200.0, {"LifeLeechResisted": -50.0, "LifeRemnantRecovery": 99.6})
    dps, notes = r10_mechc2.blood_reservoir_10(build)
    assert dps == pytest.approx(8 * (150.0 + 2 * 99.6))
    assert "PoB's 200 less 50" in notes[0]["basis"] and "Sanguimancy" in notes[0]["basis"]
    # (a bare Blood Mage: no Leech, Sanguimancy's Remnants alone, NEWD4's POE2T15085 reading)
    assert r10_mechc2.blood_reservoir_10(_ReservoirBuild(0.0, {"LifeRemnantRecovery": 99.6}))[0] == pytest.approx(
        8 * 2 * 99.6)
    # (PoB undercounting the Leech lines: the recovery step's positive correction is added)
    assert r10_mechc2.blood_reservoir_10(_ReservoirBuild(100.0, {"LifeLeechResisted": 20.0}))[0] == pytest.approx(
        8 * 120.0)
    assert r10_mechc2.blood_reservoir_10(_ReservoirBuild(200.0, {"LifeRemnantRecovery": 99.6}, node=False)) == (0.0, [])


KNIGHT_ERRANT = "1 Valour for every metre travelled"


def test_valour_stops_rage_held_in_1_0(rules10):
    """AUDIT66 A66-8 (the manager's ruling): Valour's one place is valour.py; Rage held is 0 with Valour (1.0.0 line 482)."""
    from builder.search import conditions
    held, how = conditions.rage_held([KNIGHT_ERRANT, "Gain 5 Rage on Melee Hit"], {"Speed": 2.0, "HitChance": 100})
    assert held == 0.0 and "Valour" in how


def test_valour_no_rage_hook_under_05(rules05):
    from builder.search import conditions
    held, how = conditions.rage_held([KNIGHT_ERRANT], {})
    assert "Valour" not in how


MEGINORD_RAGE = "Gain 20 Rage when a Life Flask Ends if you have at least 200 Strength"
MEGINORD_GLORY = "Gain 10 Glory per second during Life Flasks"


def test_meginords_rage_when_a_life_flask_ends():
    """1.0.0 line 455 (MECHC103's routing): the Life Flask's uses, gated on the build's Strength."""
    from builder.search import conditions
    stats = {"_events": {"LifeFlask": (0.1, "every 10 s")}, "Str": 250}
    assert conditions._named_event("when a life flask ends if you have at least 200 strength", stats)[0] == 0.1
    rate, how = conditions._named_event("when a life flask ends if you have at least 200 strength", {**stats, "Str": 150})
    assert rate == 0.0 and "200 strength" in how.lower()
    held, how = conditions.rage_held([MEGINORD_RAGE], {**stats, "Speed": 1.0, "HitChance": 100})
    assert "Flask's effect ending" in how


def test_meginords_glory_during_life_flasks():
    from builder.search import models
    assert models.glory_lines([MEGINORD_GLORY], {"_life_flask_up": (0.5, "test")})["flat"] == pytest.approx(5.0)
    lines = models.glory_lines([MEGINORD_GLORY], {})
    assert lines["flat"] == 0.0 and "isn't read" in lines["unread"][0]


MEGINORD_RAGE_10 = "Gain 20 Rage when any Life Flask effect ends if you have at least 200 Strength"
MEGINORD_GLORY_10 = "Skills which require Glory generate 10 Glory every second if you have used a Life Flask Recently"


def test_meginords_real_1_0_lines():
    """(RECHECK1) the 1.0 export's wording (Mods UniqueGenerateRageOnLifeFlaskEndedIfEnoughStrength1,
    UniqueGenerateGloryIfLifeFlaskUsed1): Rage on any Life Flask's effect ending; Glory while a Life Flask was used in
    the past 4 s (Recently), min(1, 4 x uses a second)."""
    from builder.search import conditions, models
    stats = {"_events": {"LifeFlask": (0.1, "every 10 s")}, "Str": 250}
    assert conditions._named_event(MEGINORD_RAGE_10.lower().split(" rage ", 1)[1], stats)[0] == 0.1
    assert models.glory_lines([MEGINORD_GLORY_10], stats)["flat"] == pytest.approx(10 * 0.4)
    fast = {"_events": {"LifeFlask": (0.5, "every 2 s")}}
    assert models.glory_lines([MEGINORD_GLORY_10], fast)["flat"] == pytest.approx(10.0)
    lines = models.glory_lines([MEGINORD_GLORY_10], {})
    assert lines["flat"] == 0.0 and lines["unread"]


def test_evidence_fields_keep_every_field_beside_str():
    """40c7fab67 put a comment mid-line in EVIDENCE_FIELDS and dropped five fields (RageRegenRecovery among them: every
    regenerated-Rage build read no Rage; caught by test_mechc57's real-PoB probe, POE2T14604 / 14610)."""
    from builder.search.conditions import EVIDENCE_FIELDS
    for field in ("Str", "MaximumRage", "RageRegenRecovery", "EnergyShield", "EvadeChance", "EffectiveBlockChance",
                  "enemySkillTime"):
        assert field in EVIDENCE_FIELDS


WPB_05 = "There is no Limit on the number of Banners you can place"
WPB_10 = "Skills can store up to double their maximum Glory"


def test_whoever_pays_best_doubles_the_glory_store_in_1_0(rules10):
    """1.0.0 line 625: Whoever Pays Best's skills store up to double their maximum Glory (best judgment, RE-CHECK at 1.0:
    a use still needs 1x). Its tell: the 1.0 line, or the node's 0.5 no-limit line until the 1.0 tree is in."""
    from builder.search import models
    assert models.glory_lines([WPB_10])["store"] == 2.0 and models.glory_lines([WPB_05])["store"] == 2.0
    assert models.glory_lines([])["store"] == 1.0
    king = {"_fight_on": 40.0, "_boss": "The King in the Mists"}
    one, _ = models.glory_start("Hammer of the Gods", 20.0, 20.0, {"flat": 2.5, "banner_flat": 0.0}, False, king)
    two, how = models.glory_start("Hammer of the Gods", 20.0, 20.0,
                                  {"flat": 2.5, "banner_flat": 0.0, **dict(zip(("store", "store_how"),
                                                                               r10_mechc2.glory_store([WPB_10])))},
                                  False, king)
    assert two > one and "line 625" in how  # (up to 2 uses carried in, was 1)


def test_whoever_pays_best_store_is_0_5s_1x(rules05):
    from builder.search import models
    assert models.glory_lines([WPB_10, WPB_05])["store"] == 1.0


HOLLOW_GROUP = {"gems": [{"name": "Hollow Form"}, {"name": "Falling Thunder"}]}


def test_hollow_form_main_gains_no_power_charges_while_used_in_1_0(rules10):
    """1.0.0 line 797 (MECHBC1's routing): a main skill held in Hollow Form reads conditions' one rule for "You cannot
    gain Power Charges while using this Skill": its hits make none, other gains only in the time away from it."""
    from builder.search import conditions
    reason = r10_mechc2.hollow_no_power(HOLLOW_GROUP)
    assert reason and "797" in reason
    assert r10_mechc2.hollow_no_power({"gems": [{"name": "Falling Thunder"}]}) is None
    assert r10_mechc2.hollow_no_power(None) is None
    line = "20% chance to gain a Power Charge on Critical Hit"
    stats = {"Speed": 2.0, "CritChance": 50.0, "_rolling": 0.1}
    free = conditions._charge_rate(line, "Power", stats)
    held = conditions._charge_rate(line, "Power", {**stats, "_main_no_power": reason})
    assert free is not None and free[0] > 0 and held is not None
    assert held[0] < free[0] and "797" in held[1]


def test_hollow_form_power_charges_unchanged_in_0_5(rules05):
    assert r10_mechc2.hollow_no_power(HOLLOW_GROUP) is None


def test_blood_reservoir_row_silences_the_not_counted_grant_note(rules10):
    """(R10 MECHCB2, real PoB POE2T14621 on the 1_0 tree: the row and "Blood Reservoir: not counted" both showed) the
    model's row says what it counts, 0 included; without the row the note stays."""
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions

    lines = [{"source": "passive:Sanguine Tides", "text": "Grants Skill: Blood Reservoir"}]
    fake = SimpleNamespace(build=SimpleNamespace(call=lambda name, **_: {"lines": lines}))
    row = {"label": r10_mechc2.BLOOD_RESERVOIR_LABEL, "value": 0}
    assert Assumptions.unbuilt_grants(fake, [], [row]) == []
    assert [n["label"] for n in Assumptions.unbuilt_grants(fake, [], [])] == ["Blood Reservoir: not counted"]


def test_corrections_stand_down_over_the_overlay(rules10, monkeypatch):
    """(FIXUP11) over the 1.0 overlay Rampage's and Combo Finisher's 1.0 numbers are PoB's own: nothing added."""
    from builder.search import models

    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert r10_mechc2.rampage_mods("Rampage") == ([], [])
    rules = {"Combo Finisher I": {"stats": {r10_mechc2.COMBO_STAT: 3}}}
    assert r10_mechc2.combo_finisher_mods("Falling Thunder", ["Combo Finisher I"], rules) == ([], [])
