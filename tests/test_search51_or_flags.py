"""SEARCH51 (AUDIT48 A48-14 / A48-16): PoB's EITHER / OR conditions are weighed as one group, so a line on a condition
that any of several part-time boxes turns on no longer counts as always on (POE2T0452: x1.0945 on dfb6d407a3)."""
import inspect

import pytest

from builder.search import inner, or_flags


def test_the_boxes_flags_come_from_pobs_own_config():
    flags = or_flags.box_flags()
    for box in ("conditionEnemyFrozen", "conditionEnemyPinned", "conditionEnemyHeavyStunned"):
        assert "E:Immobilised" in flags[box], box  # (ConfigOptions.lua 1711 / 1766 / 1831)
    assert "P:Leeching" in flags["conditionLeeching"] and "P:Leeching" in flags["conditionLeechingLife"]
    assert flags["conditionIgnited"] == {"P:Ignited"}  # (the player's own, not the boss's)
    assert flags["conditionEnemyBleeding"] == {"E:Bleeding"}


def test_or_tags_link_the_bosss_ailments_but_not_the_players_ignite():
    groups = or_flags.linked_groups(["conditionEnemyBleeding", "conditionEnemyPoisoned", "conditionIgnited",
                                     "conditionOnIgnitedGround", "conditionEnemyBlinded"])
    assert ["conditionEnemyBleeding", "conditionEnemyPoisoned"] in groups  # ("affected by ailments")
    assert ["conditionIgnited", "conditionOnIgnitedGround"] in groups  # (one flag, two boxes)
    assert not any("conditionEnemyBlinded" in g for g in groups)


def test_a_pair_reads_the_exact_average_over_its_four_states():  # (AUDIT48's POE2T0452 figures as plain numbers)
    ups, ratios = [0.114, 0.204], [0.82734, 0.99951]
    factor, note = or_flags.group_factor(ups, ratios, lambda off: 0.72340)
    product = (0.114 + 0.886 * 0.82734) * (0.204 + 0.796 * 0.99951)
    exact = 0.114 * 0.204 + 0.886 * 0.204 * 0.82734 + 0.114 * 0.796 * 0.99951 + 0.886 * 0.796 * 0.72340
    assert product * factor == pytest.approx(exact)
    assert exact == pytest.approx(0.7736, abs=2e-4)  # (AUDIT48's arithmetic: 0.77357)
    assert "every on / off state" in note


def test_independent_boxes_cost_one_reading_and_stay_the_product():
    calls = []

    def ratio_off(off):
        calls.append(off)
        return 0.8 * 0.9

    assert or_flags.group_factor([0.3, 0.5], [0.8, 0.9], ratio_off) == (1.0, "")
    assert calls == [(0, 1)]


def test_three_boxes_measure_every_state():
    table = {(0, 1, 2): 0.5, (0, 1): 0.6, (0, 2): 0.7, (1, 2): 0.75}
    ups, ratios = [0.5, 0.4, 0.3], [0.9, 0.95, 0.97]
    factor, _ = or_flags.group_factor(ups, ratios, lambda off: table[off])
    states = {(): 1.0, (0,): 0.9, (1,): 0.95, (2,): 0.97, **table}
    exact = 0.0
    for off, ratio in states.items():
        weight = 1.0
        for i, up in enumerate(ups):
            weight *= (1 - up) if i in off else up
        exact += weight * ratio
    product = 1.0
    for up, ratio in zip(ups, ratios):
        product *= up + (1 - up) * ratio
    assert product * factor == pytest.approx(exact)


def test_weigh_uptimes_applies_the_groups():
    assert "_weigh_or_groups(self, effects, on_stats, on)" in inspect.getsource(inner.Search._weigh_uptimes)


def test_the_dps_readings_use_the_whole_off_stats():
    """(POE2T0148) _all_off's numbers-only deltas keep the on state's SkillDPS rows; the DPS readers take _off_stats."""
    assert "_off_stats(" in inspect.getsource(inner._weigh_or_groups)
    assert "_off_stats(" in inspect.getsource(inner._weigh_shared_flags)
    assert "_all_off(" not in inspect.getsource(inner._weigh_or_groups)


def test_a_bridge_condition_links_with_the_pob_box_on_its_flag():  # (POBA4B, AUDIT69 A67-80)
    from builder.search import poba4

    assert or_flags.flags_for(poba4.LIFE_FLAG_VAR, or_flags.box_flags()) == {"P:LowLife"}
    assert or_flags.flags_for("bridgeCondition", {}) == frozenset()
    groups = or_flags.linked_groups(["conditionLowLife", poba4.LIFE_FLAG_VAR, "conditionEnemyBlinded"])
    assert ["bridgeConditionLowLife", "conditionLowLife"] in groups  # (both set Condition:LowLife)
    groups = or_flags.linked_groups(["conditionLowMana", poba4.MANA_FLAG_VAR])
    assert groups == [["bridgeConditionLowMana", "conditionLowMana"]]
    assert or_flags.linked_groups(["bridgeConditionWhirlwindBuff", "conditionEnemyBlinded"]) == []
