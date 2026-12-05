"""MECHC94: build.extra_income, one input for other lanes' recovery sources (recovery.extra_income). Pure: no PoB."""

from __future__ import annotations

import pytest

from builder.search import objective, recovery
from builder.search.recovery import ExtraIncome, Income


def test_empty_by_default_moves_nothing():
    income = Income()
    assert recovery.extra_income(income, None) == []
    assert recovery.extra_income(income, []) == []
    assert all(v == 0.0 for v in income.rates.values())
    assert recovery.note(income) == []


def test_each_source_counts_its_rate_times_its_uptime_into_its_pool():
    income = Income()
    skipped = recovery.extra_income(income, [
        ExtraIncome("Mana", 40.0, 0.5, "Mana Drain"),
        {"pool": "Life", "per_second": 100.0, "uptime": 0.25, "label": "Feast of Flesh"},
        ExtraIncome("EnergyShield", 30.0, 1.0, "Mother's Ward"),
        ExtraIncome("Mana", 10.0, 1.0, "Navira"),
    ])
    assert skipped == []
    assert income.rates["ManaExtraIncome"] == pytest.approx(30.0)
    assert income.rates["LifeExtraIncome"] == pytest.approx(25.0)
    assert income.rates["EnergyShieldExtraIncome"] == pytest.approx(30.0)
    assert income.pool("Mana") == pytest.approx(30.0) and income.pool("Life") == pytest.approx(25.0)
    text = " ".join(income.parts)
    assert "Mana Drain (40.0/s x 50% uptime)" in text and "Feast of Flesh" in text
    note = recovery.note(income)
    assert note and "ManaExtraIncome" in note[0]["basis"]


def test_bad_pools_are_named_and_zero_or_negative_counts_nothing():
    income = Income()
    skipped = recovery.extra_income(income, [ExtraIncome("Ward", 50.0, 1.0, "odd"),
                                             ExtraIncome("Life", -5.0, 1.0, "loss"),
                                             ExtraIncome("Life", 5.0, -1.0, "off"),
                                             ExtraIncome("Life", 5.0, 2.0, "capped")])
    assert len(skipped) == 1 and "odd" in skipped[0]
    assert income.rates["LifeExtraIncome"] == pytest.approx(5.0)  # uptime held to 1


def test_restricting_lines_keep_only_what_they_allow():
    income = Income()
    recovery.extra_income(income, [ExtraIncome("Mana", 20.0, 1.0, "regen source", kind="regeneration"),
                                   ExtraIncome("Mana", 50.0, 1.0, "plain source"),
                                   ExtraIncome("Life", 8.0, 1.0, "leech source", kind="leech"),
                                   ExtraIncome("Life", 90.0, 1.0, "plain life")])
    recovery.restrict(income, ["Mana Recovery other than Regeneration cannot Recover Mana",
                               "Cannot Recover Life other than from Leech"])
    assert income.rates["ManaExtraIncome"] == pytest.approx(20.0)
    assert income.rates["LifeExtraIncome"] == pytest.approx(8.0)


def test_main_hit_share_is_recorded():
    income = Income()
    recovery.extra_income(income, [ExtraIncome("Life", 10.0, 1.0, "on hit", main=0.5)])
    assert income.main_hit == {"LifeExtraIncome": pytest.approx(5.0)}


def test_the_search_floors_read_the_new_fields():
    for pool in recovery.EXTRA_POOLS:
        assert f"{pool}ExtraIncome" in recovery.FIELDS[pool]
        assert f"{pool}ExtraIncome" in objective.ADDED_RECOVERY.get(pool, ())


def test_life_mana_income_reads_build_extra_income():
    import inspect

    from builder.search import assumptions

    src = inspect.getsource(assumptions.Assumptions.life_mana_income)
    hook, restrict = src.index("recovery.extra_income(income, getattr(build, \"extra_income\""), src.index(
        "recovery.restrict(income, texts)")
    assert hook < restrict


def test_queued_flask_effects_deliver_at_most_one_per_duration():
    from builder.search import flasks

    gain = flasks.Charges()
    info = {"kind": "Flask", "lifeTotal": 1000, "duration": 4.0}
    slow, why = flasks.delivered_per_second(info, gain, "Life", "", 0.2)
    assert slow == pytest.approx(200.0) and why == ""
    fast, why = flasks.delivered_per_second(info, gain, "Life", "", 1.0)
    assert fast == pytest.approx(250.0) and "once per its 4.0 s effect" in why
    # the instant part comes at every use
    inst, _ = flasks.delivered_per_second(info, gain, "Life", "50% of Recovery applied Instantly", 1.0)
    assert inst == pytest.approx(1000 * (0.5 * 1.0 + 0.5 / 4.0))


STUN_STATS = {"StunThreshold": 4000.0, "PhysicalTakenHit": 1500.0, "FireTakenHit": 1200.0, "ColdTakenHit": 1200.0,
              "LightningTakenHit": 1200.0, "ChaosTakenHit": 900.0, "enemySkillTime": 0.7, "EvadeChance": 0.0}


def test_stun_bar_from_parries_is_two_b_plus_b_squared_each():
    buildups, _ = recovery.heavy_buildups(STUN_STATS, recovery.PARRY_STUN_THRESHOLD)
    assert buildups and any(b >= 1 for _, b in buildups)  # (a hit that fills the bar Heavy Stuns: counted 0)
    each = sum(w * (2 * b + b * b) for w, b in buildups if b < 1)
    fill, how = recovery.stun_bar_fill(STUN_STATS, parries=0.2)
    assert fill == pytest.approx(0.2 * each) and "Parry" in how and 0 < fill < 1
    evading, _ = recovery.stun_bar_fill({**STUN_STATS, "EvadeChance": 50.0}, parries=0.2)
    assert evading == pytest.approx(fill / 2)


def test_stun_bar_is_zero_without_an_action_and_from_refutation_climbs():
    none, how = recovery.stun_bar_fill(STUN_STATS)
    assert none == 0.0 and "no action" in how
    ref, how = recovery.stun_bar_fill(STUN_STATS, refutation_period=12.0, refutation_scale=1.5)
    assert 0 < ref < 1 and "Refutation" in how


def test_retaliate_reads_the_fill_and_says_so():
    from builder.search import models

    skill = models.Skill(name="Strike")
    share, how, play = models.stun_bar_share(skill, {models.STUN_BAR_STAT: 0.3, models.STUN_BAR_HOW: "Parry: x"})
    assert share == pytest.approx(0.3) and "Parry: x" in how and "Parry" in play
    zero, how, _ = models.stun_bar_share(skill, {})
    assert zero == 0.0 and "nothing in the build fills it" in how


def test_healing_runes_takes_ten_percent_of_maximum_ward_every_five_seconds_held_to_the_income():
    stats = {"support_healing_runes_maximum_ward_spent_per_pulse_%": 10,
             "support_healing_runes_healing_pulse_interval_ms": 5000, "support_healing_runes_healing_per_ward_spent_%": 200}
    lost, heal, how = recovery.healing_runes([stats], 1000.0, 100.0)
    assert lost == pytest.approx(20.0) and heal == pytest.approx(40.0) and "Healing Runes" in how
    starved, _, _ = recovery.healing_runes([stats], 1000.0, 5.0)
    assert starved == pytest.approx(5.0)
    two, _, _ = recovery.healing_runes([stats, stats], 1000.0, 100.0)
    assert two == pytest.approx(40.0)
    assert recovery.healing_runes([], 1000.0, 100.0) == (0.0, 0.0, "")


def test_ward_income_takes_healing_runes_off():
    import inspect

    from builder.search import assumptions

    src = inspect.getsource(assumptions.Assumptions._ward_income)
    assert "self.healing_runes_ward(pool, income)" in src and "max(income - runes_lost, 0.0)" in src


def test_shattering_spite_leeches_only_at_ten_lances():
    from builder.search import models

    spite = models.Skill(name=models.SHATTERING_SPITE)
    mods, notes = models.spite_leech_mods(spite, 12.0, 10.0)
    assert mods and mods[0]["name"] == "DamageLifeLeech" and mods[0]["value"] == 10.0 and notes[0]["value"] == "10%"
    none, notes = models.spite_leech_mods(spite, 9.5, 10.0)
    assert none == [] and notes[0]["value"] == "0"
    assert models.spite_leech_mods(spite, 12.0, 10.0, {models.SPITE_LEECH_ENTRY}) == ([], [])
    assert models.spite_leech_mods(models.Skill(name="Rapid Assault"), 12.0, 10.0) == ([], [])


def test_rip_regeneration_from_bleeding_add_kills():
    stats = {"create_life_remnant_on_melee_kill_bleeding_enemy_%": 100, "rip_support_life_regeneration_rate_+%": 10,
             "rip_support_buff_base_duration": 5000}
    inc, how = recovery.rip_regen(0.5, "adds", 0.8, stats)
    assert inc == pytest.approx(10 * 0.5 * 0.8 * 5) and "Blood Remnants" in how
    assert recovery.rip_regen(10.0, "adds", 1.0, stats)[0] == pytest.approx(100.0)  # (capped)
    assert recovery.rip_regen(0.0, "", 1.0, stats)[0] == 0.0
    assert recovery.rip_regen(1.0, "adds", 0.0, stats)[0] == 0.0


def test_rip_hook_runs_before_fiery_death():
    import inspect

    from builder.search import assumptions

    src = inspect.getsource(assumptions.Assumptions.models)
    assert src.index("rip_regeneration(build)") < src.index("fiery_death(build)")


def test_fluke_gives_back_ten_percent_of_each_triggered_cost():
    rows = recovery.fluke_refund([("Fireball", 40.0, 2.0, "main"), ("Spark", 0.0, 3.0, "free"), ("Frostbolt", 20.0, 0.0, "none")])
    assert len(rows) == 1 and rows[0].pool == "Mana" and rows[0].per_second == pytest.approx(8.0)
    income = Income()
    recovery.extra_income(income, rows)
    assert income.rates["ManaExtraIncome"] == pytest.approx(8.0) and "Fluke" in income.parts[0]


def test_fluke_hook_sits_in_life_mana_income():
    import inspect

    from builder.search import assumptions

    src = inspect.getsource(assumptions.Assumptions.life_mana_income)
    assert "fluke_refunds(build, main" in src and src.index("fluke_refunds(") < src.index("recovery.restrict(income, texts)")


def test_es_recharge_starts_from_mana_spent_and_minion_reforms():
    from builder.search import flasks

    lines = ["energy shield recharge starts after spending a total of", "2000 mana, no more than once every 2 seconds"]
    starts, how = flasks.es_recharge_starts(lines, [], 0.0, (500.0, "spend"))
    assert starts == pytest.approx(0.25) and "Mana spent" in how
    capped, _ = flasks.es_recharge_starts(lines, [], 0.0, (5000.0, "spend"))
    assert capped == pytest.approx(0.5)
    none, _ = flasks.es_recharge_starts(["something else"], [], 0.0, (500.0, "spend"))
    assert none == 0.0
    reform, how = flasks.es_recharge_starts(["Your Energy Shield Recharge starts when your Minions are Reformed"], [], 0.0,
                                            reforms=(0.3, "deaths"))
    assert reform == pytest.approx(0.3) and "Reformed" in how


def test_armour_from_life_lost_is_the_window_of_hit_life():
    stats = {"enemySkillTime": 1.0, "EvadeChance": 0, "EffectiveBlockChance": 0, "PhysicalTakenHit": 200, "Life": 2000,
             "LifeRegenRecovery": 300.0}
    line = "Gain Armour equal to 35% of Life Lost from Hits in the past 8 seconds"
    hit_life = recovery.life_flows(stats)[1]
    mods, notes = recovery.life_lost_armour([line], stats)
    assert hit_life > 0 and mods[0]["name"] == "Armour" and mods[0]["value"] == pytest.approx(0.35 * hit_life * 8, abs=0.01)
    assert recovery.life_lost_armour([line], stats, {recovery.LIFE_LOST_ARMOUR_ENTRY}) == ([], [])
    assert recovery.life_lost_armour(["other"], stats) == ([], [])


def test_dodge_rolled_mana_efficiency_line_is_handed_to_pob_in_its_wording():
    import re

    import yaml

    entries = yaml.safe_load(open("ledger/entries/items-mechc94.yaml", encoding="utf-8"))
    entry = next(e for e in entries if e["id"] == "items-mechc94-mana-cost-efficiency-if-dodge-rolled")
    line = "12% increased Mana Cost Efficiency if you have Dodge Rolled Recently"
    m = re.match(entry["match"], line)
    assert m and entry["replace"][0].replace("{1}", m.group(1)) == (
        "12% increased Mana Cost Efficiency if you've Dodge Rolled Recently")
    from builder.search import conditions

    assert conditions.DODGE_RECENTLY_LINE.search(line)
