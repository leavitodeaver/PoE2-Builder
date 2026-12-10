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


def test_reserved_life_is_pobs_own_not_this_box():
    # (AUDIT68 A67-60; the manager's 10 Dec 02:05 ruling) PoB sets LowLife by itself for a pool reserved to the threshold
    # (CalcDefence 338-352) and LOWLIFE1 owns that case: this box stays off, said so, never counted twice
    box = poba4.low_life_condition([LOW_LIFE_LINE], {"Life": 2000, "LifeUnreserved": 600})
    assert box[0] == 0.0 and "reserved" in box[1] and "LOWLIFE1" in box[1]
    box = poba4.low_life_condition([LOW_LIFE_LINE], {"Life": 2000, "LifeUnreserved": 720})
    assert box[0] == 0.0 and "never on Low Life" in box[1]


def test_own_threshold_line_moves_it():
    # 1000 Life, 500 a use at 0.5/s, 1000/s regeneration: from 1000 a use leaves 500: under the 75% line (750) for
    # 250 / 1000 = 0.25 s of each 2 s (12.5%); at the plain 35% never
    lines = [LOW_LIFE_LINE, "You are considered on Low Life while at 75% of maximum Life or below instead"]
    stats = {"Life": 1000, "LifeUnreserved": 1000, "LifeCost": 500, "Speed": 0.5, "LifeRegenRecovery": 1000}
    assert poba4.low_life_condition(lines, stats)[2] == pytest.approx(0.125)
    assert poba4.low_life_condition([LOW_LIFE_LINE], stats)[0] == 0.0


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
    stats = {"Mana": 1000, "ManaUnreserved": 1000, "ManaCost": 700, "Speed": 0.5, "ManaRegenRecovery": 300}
    assert poba4.low_mana_condition([line], stats)[0] is True  # the box on: PoB's neg tag then turns the line off


def test_count_as_states_are_the_flag_never_the_box():
    # (AUDIT69 A67-75) Life isn't low in a count-as state: PoB's box would cap LifeRecoverable at 35% of Life, so these
    # set the bridge's Condition flag (LIFE_FLAG_VAR) and leave the box off
    lines = [LOW_LIFE_LINE, "You count as on Low Life while at 35% of maximum Mana or below"]
    spent = {"Life": 2000, "LifeUnreserved": 2000, "Mana": 1000, "ManaUnreserved": 1000, "ManaCost": 700, "Speed": 0.5,
             "ManaRegenRecovery": 300}  # (rank 950) Mana SPENT to the bottom all fight
    assert poba4.low_life_condition(lines, spent)[0] == 0.0
    flag = poba4.low_life_flag_condition(lines, spent)
    assert flag[0] is True and len(flag) == 2 and "Mana" in flag[1]
    # the other pool RESERVED there: LOWLIFE1's all-fight flag, not counted here
    reserved = {"Life": 2000, "LifeUnreserved": 2000, "Mana": 1000, "ManaUnreserved": 200}
    assert poba4.low_life_flag_condition(lines, reserved)[0] == 0.0
    lines = [LOW_LIFE_LINE, "You count as on Low Life while not on Full Life"]
    stats = {"Life": 2000, "LifeUnreserved": 2000, "_full_life": (0.7, "the boss's hits")}
    assert poba4.low_life_condition(lines, stats)[0] == 0.0
    flag = poba4.low_life_flag_condition(lines, stats)
    assert flag[0] is True and flag[2] == pytest.approx(0.3)
    # (rank 951) Low Mana from Life spent down
    lines = [LOW_MANA_LINE, "You count as on Low Mana while at 50% of maximum Life or below"]
    life = {"Life": 1000, "LifeUnreserved": 1000, "LifeCost": 900, "Speed": 0.5, "LifeRegenRecovery": 1000,
            "Mana": 500, "ManaUnreserved": 500}  # a use leaves 100: under 500 for 0.4 s of 2 s
    assert poba4.low_mana_condition(lines, life)[0] == 0.0
    assert poba4.low_mana_flag_condition(lines, life)[2] == pytest.approx(0.2)
    assert poba4.low_life_flag_condition(["+50 to maximum Life"], stats) == (0.0, "")


def test_life_cost_cycle():
    # Life costs: 1000 Life, 900 a use at 0.5/s, 1000/s regeneration: a use leaves 100, 250 under the 350 line,
    # refilled in 0.25 s of each 2 s: 12.5%
    stats = {"Life": 1000, "LifeUnreserved": 1000, "LifeCost": 900, "Speed": 0.5, "LifeRegenRecovery": 1000}
    assert poba4.low_life_share([LOW_LIFE_LINE], stats)[0] == pytest.approx(0.125)


# (2) every Killed Recently wording at the build's own kills (recovery.killed_recently_lines, POBA4)
def test_every_killed_recently_wording_at_the_builds_kills():
    import math

    from builder.search import recovery

    texts = ["4% increased Movement Speed if you've Killed Recently",
             "40% increased Armour and Evasion Rating if you've killed a Taunted Enemy Recently",
             "20% increased Elemental Damage if you've Killed a Cursed Enemy Recently",
             "Adds 1 to 10 Lightning Damage for each Shocked Enemy you've Killed Recently",
             "You have Phasing if you've Killed Recently",
             "You take 450 Chaos Damage per second for 3 seconds on Kill"]
    assert all(recovery.killed_recently_match(t) for t in texts)
    assert not recovery.killed_recently_match("Damage Penetrates 10% Elemental Resistances if you haven't Killed Recently")
    lone = (0.0, 0.0, "a lone boss")
    mods, rows = recovery.killed_recently_lines(texts, lone, {})
    assert mods == [] and len(rows) == 6
    # adds 0.25/s (own minions 0.25/s more: the enemy-only lines take 0.25, the rest 0.5)
    kills = (0.25, 0.5, "adds")
    kinds = {"Taunted": (0.0, "no Taunt source: 0"), "Cursed": (1.0, "a curse"), "Shocked": (0.5, "50%")}
    mods, rows = recovery.killed_recently_lines(texts, kills, kinds)
    by = {m.get("line") or m.get("name"): m for m in mods}
    assert "40% increased Armour and Evasion Rating" not in by  # no Taunt source: 0
    assert by["20% increased Elemental Damage"]["scale"] == pytest.approx(1 - math.exp(-4 * 0.25), abs=1e-3)
    assert by["Adds 1 to 10 Lightning Damage"]["scale"] == pytest.approx(4 * 0.25 * 0.5, abs=1e-3)
    assert by["ChaosDegen"]["value"] == pytest.approx(450 * (1 - math.exp(-3 * 0.5)), abs=0.5)
    assert by["1% increased Movement Speed"]["scale"] == pytest.approx(4 * (1 - math.exp(-2.0)), abs=1e-3)
    assert not any("Phasing" in str(m) for m in mods)  # a flag: a row only
    assert len(rows) == 6
    taunting = recovery.kill_kinds(["10% chance to Taunt Enemies on Hit", texts[1]], False, lambda: 0.0)
    assert taunting["Taunted"][0] == 1.0 and taunting["Cursed"][0] == 0.0 and "rows" in taunting["Taunted"][1]
    # (AUDIT69 A67-67) a line that only reads Taunted enemies is no Taunt source
    assert recovery.kill_kinds(["Taunted Enemies take 10% increased Damage", texts[1]], False,
                               lambda: 0.0)["Taunted"][0] == 0.0
    assert recovery.kill_kinds([texts[1]], False, lambda: 0.0)["Taunted"][0] == 0.0  # (the line itself isn't a source)


# (3) wired: conditions.CONDITIONS' boxes, the pools' refill and the Mana flask's Low Mana drink agree
def test_low_boxes_wired_and_the_flask_agrees():
    from builder.search import conditions, flasks

    wired = ("conditionLowLife", "conditionLowMana", poba4.LIFE_FLAG_VAR, poba4.MANA_FLAG_VAR)
    assert {c.var: c.value_fn for c in conditions.CONDITIONS if c.var in wired} == {
        "conditionLowLife": poba4.low_life_condition, "conditionLowMana": poba4.low_mana_condition,
        "bridgeConditionLowLife": poba4.low_life_flag_condition, "bridgeConditionLowMana": poba4.low_mana_flag_condition}
    raw = "Rarity: Magic\nUltimate Mana Flask of the Wise\n76% more Recovery if used while on Low Mana\n"
    waits = flasks.Charges(mana_cost=30.0, mana_regen=20.0)  # spends more than it regenerates: falls to Low Mana
    never = flasks.Charges(mana_cost=10.0, mana_regen=20.0)  # never gets there
    assert flasks.low_mana_more(raw, "Mana", waits) == pytest.approx(1.76)
    assert flasks.low_mana_more(raw, "Mana", never) == 1.0
    assert poba4.mana_falls_low(30.0, 20.0) and not poba4.mana_falls_low(10.0, 20.0)
    # the same build's Low Mana: held at the bottom on regeneration alone; the round's pools (flask recovery added)
    # lift the refill over the spend, so only each cast's dip is on Low Mana
    stats = {"Mana": 1000, "ManaUnreserved": 1000, "ManaCost": 700, "Speed": 0.5, "ManaPerSecondCost": 30.0,
             "ManaRegenRecovery": 20.0}
    assert poba4.pool_low_share(stats, "Mana", 0.35)[0] == 1.0
    pools = {**stats, flasks.RECOVERY_FIELDS["Mana"]: 480.0}
    share, how = poba4.pool_low_share({**stats, poba4.POOLS_KEY: pools}, "Mana", 0.35)
    assert share == pytest.approx(0.5 * 50 / 500, abs=1e-3) and "500.0" in how
