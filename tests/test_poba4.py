"""POBA4: Low Life / Low Mana shares from the build (builder/search/poba4.py; pure, no PoB)."""

import pytest

from builder.search import poba4

LOW_LIFE_LINE = "(10-12)% less damage taken while on Low Life"
LOW_MANA_LINE = "20% increased Mana Cost Efficiency while on Low Mana"


def test_no_line_of_yours_no_box():
    assert poba4.low_life_condition(["+50 to maximum Life"], {"Life": 1000, "LifeUnreserved": 100}) == (0.0, "")
    # the enemy's Low Life is not yours
    assert poba4.low_life_condition(["40% increased Damage against Enemies on Low Life"],
                                    {"Life": 1000, "LifeUnreserved": 100}) == (0.0, "")
    assert poba4.low_life_condition(["Enemies in your Presence count as being on Low Life"],
                                    {"Life": 1000, "LifeUnreserved": 100}) == (0.0, "")


def test_reserved_life_is_low_life_all_fight():
    box = poba4.low_life_condition([LOW_LIFE_LINE], {"Life": 2000, "LifeUnreserved": 600})
    assert box[0] is True and len(box) == 2 and "reservation" in box[1]
    # 36% unreserved: not reserved into Low Life, nothing spends Life: off
    box = poba4.low_life_condition([LOW_LIFE_LINE], {"Life": 2000, "LifeUnreserved": 720})
    assert box[0] == 0.0 and "never on Low Life" in box[1]


def test_own_threshold_line_moves_it():
    lines = [LOW_LIFE_LINE, "You are considered on Low Life while at 75% of maximum Life or below instead"]
    assert poba4.low_life_condition(lines, {"Life": 2000, "LifeUnreserved": 1400})[0] is True
    assert poba4.low_life_condition(lines, {"Life": 2000, "LifeUnreserved": 1600})[0] == 0.0


def test_mana_spend_cycle_share():
    # 1000 Mana, 700 per cast at 0.5 casts/s (350/s), 500/s regeneration: from the top 1000 a cast leaves 300, 50 under
    # the 350 line, refilled in 0.1 s: 0.1 s of each 2 s cycle = 5% on Low Mana
    stats = {"Mana": 1000, "ManaUnreserved": 1000, "ManaCost": 700, "Speed": 0.5, "ManaRegenRecovery": 500}
    share, how = poba4.low_mana_share([LOW_MANA_LINE], stats)
    assert share == pytest.approx(0.05)
    box = poba4.low_mana_condition([LOW_MANA_LINE], stats)
    assert box[0] is True and box[2] == pytest.approx(0.05)
    # a 400 cost from the top never reaches 35%: off
    assert poba4.low_mana_share([LOW_MANA_LINE], {**stats, "ManaCost": 400})[0] == 0.0
    # spending at least what regenerates: held at the bottom
    stats["ManaRegenRecovery"] = 300
    assert poba4.low_mana_share([LOW_MANA_LINE], stats)[0] == 1.0


def test_not_on_low_mana_line_is_a_use_too():
    line = "(10-15)% of Damage is taken from Mana before Life while not on Low Mana"
    stats = {"Mana": 1000, "ManaUnreserved": 300}
    assert poba4.low_mana_condition([line], stats)[0] is True  # the box on: PoB's neg tag then turns the line off


def test_low_life_from_mana_line_reads_mana_not_life():
    # (POBA4 rank 950: PoB reads this as a Life threshold) Mana reserved to 20%: at or below 35% of Mana all fight
    lines = [LOW_LIFE_LINE, "You count as on Low Life while at 35% of maximum Mana or below"]
    stats = {"Life": 2000, "LifeUnreserved": 2000, "Mana": 1000, "ManaUnreserved": 200}
    box = poba4.low_life_condition(lines, stats)
    assert box[0] is True and "Mana" in box[1]


def test_low_life_while_not_on_full_life():
    lines = [LOW_LIFE_LINE, "You count as on Low Life while not on Full Life"]
    stats = {"Life": 2000, "LifeUnreserved": 2000, "_full_life": (0.7, "the boss's hits")}
    box = poba4.low_life_condition(lines, stats)
    assert box[0] is True and box[2] == pytest.approx(0.3)


def test_life_cost_cycle():
    # Life costs: 1000 Life, 900 a use at 0.5/s, 1000/s regeneration: a use leaves 100, 250 under the 350 line,
    # refilled in 0.25 s of each 2 s: 12.5%
    stats = {"Life": 1000, "LifeUnreserved": 1000, "LifeCost": 900, "Speed": 0.5, "LifeRegenRecovery": 1000}
    assert poba4.low_life_share([LOW_LIFE_LINE], stats)[0] == pytest.approx(0.125)
