"""MECHC76: recovery from charges, Glory, Combo and Remnants says the part that moves with the main skill's pace
(recovery.MAIN_HIT_TAGS; MECHB78's ask: build.recovery_main_hits feeds MECH-B's cost-cap scaling), and a Boneshatter /
Wing Blast main skill's own hits build no Heavy Stun on the Glory path (models.OWN_STUN_CUT; MECH120's rule)."""
import pytest

from builder.search import models, recovery
from builder.search.conditions import _charges_held, charge_flow_main

POWER = {"Speed": 2.0, "HitChance": 100, "CritChance": 0, "PowerChargesMax": 3, "PowerChargesDuration": 15}


def _flow(lines, consumers, **extra):
    stats = {**POWER, **extra, "_consumers": {"Power": dict(consumers)}}
    _charges_held("Power")(lines, stats)
    return stats


def test_charges_consumed_move_with_the_main_skill_where_its_hits_make_them():
    # made-bound: 0.4/s made by the main skill's hits, 1.5/s wanted: everything consumed is its hits' gains
    stats = _flow(["20% chance to gain a Power Charge on Hit"], {"Spark": 1.0, "Other": 0.5})
    assert stats["_charge_flow"]["Power"][0] == pytest.approx(0.4)
    assert charge_flow_main("Power", ["20% chance to gain a Power Charge on Hit"], stats, "Spark") == pytest.approx(
        1.0, abs=0.02)
    # use-bound: 2/s made, 1.5/s wanted, the main skill 1.0 of them: its share of the uses moves
    stats = _flow(["Gain a Power Charge on Hit"], {"Spark": 1.0, "Other": 0.5})
    assert stats["_charge_flow"]["Power"][0] == pytest.approx(1.5)
    assert charge_flow_main("Power", ["Gain a Power Charge on Hit"], stats, "Spark") == pytest.approx(1 / 1.5, abs=0.02)
    # a timed gain, made-bound, consumed by another skill: nothing moves with the main skill
    timed = ["Gain a Power Charge every 4 seconds"]
    stats = _flow(timed, {"Other": 1.0})
    if stats.get("_charge_flow", {}).get("Power"):
        assert charge_flow_main("Power", timed, stats, "Spark") == pytest.approx(0.0, abs=1e-6)
    # no flow: 0
    assert charge_flow_main("Power", [], {**POWER}, "Spark") == 0.0


def test_spent_recovery_carries_its_main_share():
    stats = {"Life": 1000, "Mana": 400}
    texts = ["Recover 1% of maximum Life for each Endurance Charge consumed",
             "Recover 2% of maximum Mana when you consume a Power Charge",
             "Recover 1% of maximum Life per Glory consumed"]
    income = recovery.Income()
    recovery.spent_income(income, stats, texts, endurance=(0.5, "t"), power=(1.0, "t"), glory=(2.0, "t"),
                          main={"endurance": 0.5, "power": 1.0, "glory": 0.0})
    life = income.rates["LifeOnConsumeRecovery"]
    assert life == pytest.approx(0.01 * 1000 * 0.5 + 0.01 * 1000 * 2.0)
    assert income.main_hit["LifeOnConsumeRecovery"] == pytest.approx(0.01 * 1000 * 0.5 * 0.5)
    assert income.main_hit["ManaOnConsumeRecovery"] == pytest.approx(income.rates["ManaOnConsumeRecovery"])
    untagged = recovery.Income()
    recovery.spent_income(untagged, stats, texts, endurance=(0.5, "t"))
    assert untagged.main_hit == {}


def test_timed_remnants_move_with_the_wait_for_the_next_hit():
    """Life Remnants: one at most every `every` s on the main skill's hits: timed = 1 / (every + 1 / hits); the part
    that moves with its hits (1 / hits) / (every + 1 / hits); kills don't move."""
    skills = {recovery.LIFE_REMNANTS: {"gain": 100, "levelStats": {recovery.LIFE_EVERY: 2000, recovery.LIFE_ON_KILL: 0}}}
    income = recovery.Income()
    recovery.remnant_income(income, skills, {"Life": 1000, "Mana": 100}, [], hits=2.0, crits=0.0, ailment_share=0.0,
                            ailment_how="", enemies=0.0)
    total = income.rates["LifeRemnantRecovery"]
    assert total == pytest.approx(100 / (2.0 + 0.5))
    assert income.main_hit["LifeRemnantRecovery"] == pytest.approx(total * 0.5 / 2.5)


def test_glory_spent_moves_with_the_main_skill_only_through_its_own_events():
    names = ["War Banner", "Ancestral Cry"]
    own = {"Speed": 3.0, "HitChance": 100, "IgniteChanceOnHit": 100}
    spent, _ = models.glory_spent(names, own, None)
    assert spent > 0
    # (Ancestral Cry: at most one gain per 0.5 s and no Glory while its instance is up, so its uses move less than
    # one for one with the Ignites: the model's own slope, between 0 and 1)
    up, _ = models.glory_spent(names, {**own, "Speed": 3.0 * 1.01}, None)
    share = models.glory_main_share(names, own, None, None, None, spent)
    assert 0.0 < share < 1.0 and share == pytest.approx((up / spent - 1) / 0.01)
    rows = {"Speed": 3.0, "HitChance": 100, models.GLORY_ROWS: [{"hits": 3.0, "ignite": 1.0, "name": "Side"}]}
    spent, _ = models.glory_spent(names, rows, None)
    assert spent > 0
    assert models.glory_main_share(names, rows, None, None, None, spent) == pytest.approx(0.0, abs=1e-6)


def test_combo_rotation_share_moves_with_whichever_side_the_main_skill_is():
    assert models.combo_main_share("Falling Thunder", "Quarterstaff Strike", "Falling Thunder", 0.3) == 0.3
    assert models.combo_main_share("Falling Thunder", "Quarterstaff Strike", "Quarterstaff Strike", 0.3) == 0.7
    assert models.combo_main_share("Falling Thunder", "Quarterstaff Strike", "Spark", 0.3) == 0.0


def test_a_stun_set_main_skill_builds_no_heavy_stun_of_its_own_on_the_glory_path():
    stats = {"HeavyStunBuildupAvg": 0.128, "Speed": 2.0}
    assert models.own_stun_cut(stats, "Boneshatter")["HeavyStunBuildupAvg"] == 0.0
    assert models.own_stun_cut(stats, "Wing Blast")["HeavyStunBuildupAvg"] == 0.0
    assert models.own_stun_cut(stats, "Hammer of the Gods") is stats
    assert stats["HeavyStunBuildupAvg"] == 0.128  # (a copy, never the caller's dict)
    stun = {"HeavyStunBuildupAvg": 10.0, "Speed": 2.0, "HitChance": 100, "PhysicalHitAverage": 1000, "CritChance": 0}
    bone = models.Skill(name="Boneshatter", group=1, attack=True)
    assert models.glory_events(stun, bone)["heavy stun"] > 0
    assert models.glory_events(models.own_stun_cut(stun, bone.name), bone)["heavy stun"] == 0.0


RUNE = "Attacks spend 5% of your maximum Runic Ward if possible to gain that much added Physical damage"


def test_the_ward_rune_adds_the_ward_its_paying_attacks_spend():
    """models.WARD_SPEND_ADDED: 5% of 1000 Ward = 50 a use; 2 uses/s ask 100 Ward/s; 80/s made, 30/s paid for the
    Ward-cost skills: 50/s left pays half the uses: +25 Physical a hit on average."""
    mods, notes = models.ward_spend_added([RUNE], 1000, 80, 30, 2.0, "t", True)
    assert mods == [models.line("Adds 1 to 1 Physical Damage to Attacks", 25.0)]
    assert "50%" in notes[0]["value"] and notes[0]["entry"] == models.WARD_SPEND_ENTRY
    full, _ = models.ward_spend_added([RUNE], 1000, 500, 0, 2.0, "t", True)  # (the Ward keeps up: every use pays)
    assert full[0]["scale"] == 50.0
    assert models.ward_spend_added([RUNE], 1000, 80, 30, 2.0, "t", False)[0] == []  # (not an Attack)
    assert models.ward_spend_added([RUNE], 0, 80, 0, 2.0, "t", True)[0] == []  # (no Ward)
    assert models.ward_spend_added([], 1000, 80, 0, 2.0, "t", True) == ([], [])
    off, why = models.ward_spend_added([RUNE], 1000, 80, 0, 2.0, "t", True, {models.WARD_SPEND_ENTRY})
    assert off == [] and why[0]["value"] == "not counted"


ZERPHI = "Skills from Corrupted Gems have 20% increased Cost Efficiency during any Flask Effect"


def test_zerphis_cost_efficiency_reaches_pob_on_corrupted_gems_during_flasks():
    mods, notes = models.corrupted_cost_efficiency([ZERPHI])
    assert mods == [models.line("1% increased Cost Efficiency during any Flask Effect", 20.0,
                                when=[{"pob": "GemCorrupted"}])]
    assert notes[0]["entry"] == models.ZERPHI_COST_ENTRY
    assert models.corrupted_cost_efficiency([]) == ([], [])
    off, why = models.corrupted_cost_efficiency([ZERPHI], {models.ZERPHI_COST_ENTRY})
    assert off == [] and why[0]["value"] == "not counted"


def test_rite_of_restoration_gains_stages_from_the_mana_spent_in_it():
    """models.RITE: 1000 Mana, a stage per 350 spent; 175 Mana/s -> a stage every 2 s; 10 s Sigil: stages held 8, 6, 4,
    2 s of 10 = 2.0 on average inside, x 0.75 standing in it = 1.5. Level 20: 1300 Life a minute and 14% a stage."""
    level = {models.RITE_REGEN: 1300, models.RITE_DEFENCE: 14}
    assert models.rite_stages(10.0, 1000, 175, 0.75) == pytest.approx((1.5, 2.0, 2.0))
    fast = models.rite_stages(10.0, 1000, 10_000, 1.0)  # (the 1 s floor between stages: 9 + 8 + 7 + 6 = 30 / 10)
    assert fast == pytest.approx((3.0, 3.0, 1.0))
    mods, notes = models.rite_of_restoration(level, 10.0, 1000, 175, 0.75)
    assert mods[0] == models.line("Regenerate 1 Life per second", 1300 / 60 * 1.5)
    assert {m["name"]: m["value"] for m in mods[1:]} == {"Armour": 21.0, "Evasion": 21.0, "EnergyShield": 21.0}
    assert all(m["type"] == "MORE" for m in mods[1:]) and notes[0]["entry"] == models.RITE_ENTRY
    none, why = models.rite_of_restoration(level, 10.0, 1000, 0.0, 0.75)
    assert none == [] and why[0]["value"] == "0 stages"
    off, _ = models.rite_of_restoration(level, 10.0, 1000, 175, 0.75, {models.RITE_ENTRY})
    assert off == []
