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
