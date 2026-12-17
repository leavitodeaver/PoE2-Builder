"""PARSE12 (16 Dec 2026): 1.0 item lines PoB can't read (pure tests, no PoB)."""
from __future__ import annotations

import pytest

ATSAK = "Ambushing Hits inflict Poison"


def test_atsaks_ambushing_poison_is_full_poison_chance_at_the_ambush_share():
    """Atsak's Sight (hotfix 1.0.0c, poison_on_ambushing_hit): 100% Poison chance on the main skill's Ambushing uses."""
    from builder.preview import stealth

    shares = {"ambush": 0.25, "alert": 0.0, "stealth": 0.0}
    mods, notes = stealth.stealth_side_lines([ATSAK], shares, "Shadow Assault")
    assert len(mods) == 1 and mods[0]["line"] == "1% chance to Poison on Hit"
    assert mods[0]["scale"] == pytest.approx(25.0) and mods[0]["skill"] == "Shadow Assault"
    assert notes and "ambush" in notes[0]["label"]
    # two copies of the line are still one 100% chance (a fixed row)
    mods2, _ = stealth.stealth_side_lines([ATSAK, ATSAK], shares, "Shadow Assault")
    assert mods2[0]["scale"] == pytest.approx(25.0)
    # no Stealth source: no Ambush, nothing
    none, _ = stealth.stealth_side_lines([ATSAK], stealth.stealth_side_shares(0.0, 2.0, 1.5), "Shadow Assault")
    assert none == []


def test_the_old_crit_line_is_not_read_as_ambush():
    from builder.preview import stealth

    mods, _ = stealth.stealth_side_lines(["Critical Hits Poison the enemy"], {"ambush": 1.0}, "x")
    assert mods == []


BLOCK = "+5% to Block chance per 10% of maximum Mana you have"
LOSS = "Lose 10% of your maximum Mana when you Block"


def test_current_mana_tens_full_dips_and_dry():
    from builder.search.parse12_lines import current_mana_tens

    assert current_mana_tens(1000, 1000, 50, [])[0] == 10  # nothing drains it: full, 10 tens
    assert current_mana_tens(1000, 550, 50, [])[0] == 5  # reserved to 55%: 5 whole tens at most
    assert current_mana_tens(0, 0, 50, [(1, 10)])[0] == 0
    # one 300-Mana spend every 10 s refilled at 100/s: the pool is short 1 ten for 0-100 missing ... 3 tens at 200-300:
    # deficit = 0.1 x (100 x 1 + 100 x 2 + 100 x 3) / 100 = 0.6 (current floors: 99.9% -> 9 tens)
    tens = current_mana_tens(1000, 1000, 100, [(0.1, 300)])[0]
    assert tens == pytest.approx(10 - 0.6, abs=0.01)
    # drained at or above regeneration: within one spend of empty
    dry = current_mana_tens(1000, 1000, 10, [(1, 200)])[0]
    assert dry == pytest.approx(0.5, abs=0.01)  # current 0-200: 0 or 1 tens, half the time each


def test_lazhwar_without_spends_or_blocks_is_the_full_50():
    from builder.search import parse12_lines as p

    got = p.lazhwar_block([BLOCK, LOSS], 1000, 1000, 50, [], 20.0, 75.0, 1.0, 0.0)
    assert got["add"] == pytest.approx(50.0) and got["lost"] == 0.0
    assert p.lazhwar_block(["+5% to Block chance"], 1000, 1000, 50, [], 20, 75, 1.0, 1.0) is None


def test_lazhwar_blocks_drain_mana_a_fixed_point():
    from builder.search import parse12_lines as p

    # 1 blockable hit a second, 20% Block without, 100 Mana regenerated a second, 1000 Mana: each Block 100 Mana
    got = p.lazhwar_block([BLOCK, LOSS], 1000, 1000, 100, [], 20.0, 75.0, 1.0, 1.0)
    add, blocked = got["add"], got["blocked"]
    assert 0 < add < 50
    assert blocked == pytest.approx((20.0 + add) / 100, rel=1e-3)  # the rate the solved Block gives
    again = p.current_mana_tens(1000, 1000, 100, [(blocked, 100.0)])[0] * 5
    assert again == pytest.approx(add, abs=0.05)  # consistent: the tens at that Block give that Block
    assert got["lost"] == pytest.approx(blocked * 100.0)
    # without the loss line: no drain from Blocks, the full 50
    assert p.lazhwar_block([BLOCK], 1000, 1000, 100, [], 20.0, 75.0, 1.0, 1.0)["add"] == pytest.approx(50.0)


def test_mana_lost_on_block_is_a_negative_mana_field():
    from builder.search import recovery

    assert "ManaLostOnBlock" in recovery.FIELDS["Mana"] and "ManaLostOnBlock" in recovery.NEGATIVE_FIELDS


def test_lazhwar_dry_pool_loses_no_more_than_the_mana_there_is():
    from builder.search import parse12_lines as p

    # POE2T31131's skeleton: 539 Mana, 21.6 regenerated, Boneshatter 60 a use at 32.6/s: the pool runs dry; each Block
    # 54 Mana, but current Mana sits evenly in 0-60: min(54, current) = 54 - 54^2 / 120 = 29.7 on average
    got = p.lazhwar_block([BLOCK, LOSS], 539, 539, 21.6, [(32.6 / 60, 60.0)], 25.0, 75.0, 1.0, 1.1)
    assert got["lost"] == pytest.approx(got["blocked"] * (53.9 - 53.9 ** 2 / 120), rel=1e-6)


EXTRACT = "Extracting Impales causes you to recover 1% of Extracted damage as Life over 4 seconds"
NO_RECOVER = "Targets you have Extracted Impale from cannot ever recover Life"


def test_belmunds_extract_life_is_one_percent_of_the_extracted_damage_a_second():
    from builder.search import parse12_lines as p
    from builder.search import recovery

    entries, notes = p.extract_life_income([EXTRACT, NO_RECOVER], 5000.0, "test")
    assert len(entries) == 1 and entries[0]["pool"] == "Life" and entries[0]["per_second"] == pytest.approx(50.0)
    assert entries[0]["owner"] == p.EXTRACT_LIFE_OWNER
    assert len(notes) == 2 and "not counted" in notes[1]["value"]
    income = recovery.Income()
    assert recovery.extra_income(income, entries) == []
    assert income.rates["LifeExtraIncome"] == pytest.approx(50.0)
    none, notes0 = p.extract_life_income([EXTRACT], 0.0, "")
    assert none == [] and "0" in notes0[0]["value"]
    assert p.extract_life_income(["Hits with this Weapon Impale 5 times"], 5000.0, "") == ([], [])


DREAD = "Recover 1% of maximum Life per maximum Rage over 4 seconds when you Warcry while at maximum Rage"


def test_dreadroar_life_only_for_warcries_at_maximum_rage():
    from builder.search import parse12_lines as p

    # 0.1 cries a second, each losing the full 30 Rage: 1% x 30 x 2000 Life = 600 a cry, 60 a second
    entries, notes = p.dreadroar_life_income([DREAD], (30.0, 0.1, 1, 15, "a Warcry"), 30.0, 2000.0)
    assert entries[0]["per_second"] == pytest.approx(60.0) and entries[0]["owner"] == p.DREADROAR_LIFE_OWNER
    # Rage refills only to 20 between cries: never at maximum
    below, notes = p.dreadroar_life_income([DREAD], (20.0, 0.3, 1, 15, "a Warcry"), 30.0, 2000.0)
    assert below == [] and "never at maximum" in notes[0]["basis"]
    # no Warcry read: 0, said
    none, notes = p.dreadroar_life_income([DREAD], None, 30.0, 2000.0)
    assert none == [] and "no Warcry" in notes[0]["basis"]
    assert p.dreadroar_life_income(["+60 to maximum Life"], (30.0, 0.1), 30.0, 2000.0) == ([], [])


def test_dreadroar_steady_level_within_one_rage_is_at_maximum():
    from builder.search import parse12_lines as p

    # POE2T31138: 30 Rage a hit, the climb capped at its steady 29.07 of 30: at maximum (whole Rage, decay between hits)
    entries, _ = p.dreadroar_life_income([DREAD], (29.07, 0.112, 1, 15, "Infernal Cry"), 30.0, 1425.0)
    assert entries[0]["per_second"] == pytest.approx(0.112 * 0.30 * 1425.0)


MAMMOTH = "Aftershocks of Slam skills have 15% chance to create Jagged Ground"


def test_caged_mammoth_jagged_ground_per_aftershock():
    from builder.search import conditions

    stats = {"Speed": 1.0, "AreaOfEffectRadius": 0}
    none, _ = conditions.jagged_ground("Boneshatter", {"Slam", "Attack"}, set(), stats, 0.0, 50.0, 0.0, [])
    assert none == 0.0
    up, how = conditions.jagged_ground("Boneshatter", {"Slam", "Attack"}, set(), stats, 0.0, 50.0, 0.0, [MAMMOTH])
    assert up > 0 and "Aftershock to create Jagged Ground" in how
    # no Aftershock chance: no patch
    zero, how0 = conditions.jagged_ground("Boneshatter", {"Slam", "Attack"}, set(), stats, 0.0, 0.0, 0.0, [MAMMOTH])
    assert zero == 0.0 and "no Aftershock chance" in how0
    # not a Slam: nothing
    assert conditions.jagged_ground("Spark", {"Spell"}, set(), stats, 0.0, 50.0, 0.0, [MAMMOTH])[0] == 0.0
