"""PARSE5 (16 Dec 2026): 1.0 item lines PoB can't read (builder/search/parse5_lines.py). Pure; real-PoB proofs in
workers/PARSE5.report.md."""
from __future__ import annotations

import inspect

import pytest

from builder.search import assumptions, parse5_lines

PLEDGE = ["Break your Armour equal to 1% of Physical Damage you deal with Hits",
          "You have Divine Strikes while your Armour is Fully Broken",
          "Hits against you Break Armour equal to 50% of Physical Damage",
          "90% increased Armour Break Duration"]


def _ds(texts, name, strike, armour, dealt, landed, part):
    return parse5_lines.divine_strikes_model(texts, name, strike,
                                             *parse5_lines.own_break(texts, armour, dealt, landed, part))


def test_self_broken_share_is_the_build_s_own_break_cycle():
    assert parse5_lines.self_broken_share(1000, 100, 4) == pytest.approx(4 / 14)
    assert parse5_lines.self_broken_share(1000, 0, 4) == 0.0
    assert parse5_lines.self_broken_share(0, 5, 4) == 1.0


def test_divine_strikes_gain_on_a_strike_main_at_the_broken_share():
    mods, notes = _ds(PLEDGE, "Ice Strike", True, 1000, 2000, 0.5, 400)
    rate = 0.01 * 2000 + 0.5 * 0.5 * 400  # 20 + 100 a second
    held = 4 * 1.9
    share = held / (1000 / rate + held)
    assert len(mods) == 1 and mods[0]["name"] == "DamageGainAsLightning" and mods[0]["type"] == "BASE"
    assert mods[0]["value"] == pytest.approx(15 * share, abs=1e-3) and mods[0]["skill"] == "Ice Strike"
    assert notes[0]["confidence"] == "MEDIUM" and "players' 4 s" in notes[0]["basis"]


def test_divine_strikes_zero_cases():
    none, why = _ds(PLEDGE[1:2], "Ice Strike", True, 1000, 2000, 0.5, 400)
    assert none == [] and "nothing Breaks your Armour" in why[0]["basis"]
    spell, why = _ds(PLEDGE, "Spark", False, 1000, 2000, 0.5, 400)
    assert spell == [] and "isn't a melee Strike" in why[0]["basis"]
    guarded, why = _ds(PLEDGE + ["Your Armour cannot be Broken"], "Ice Strike", True,
                                                     1000, 2000, 0.5, 400)
    assert guarded == [] and "cannot be Broken" in why[0]["basis"]
    assert _ds(PLEDGE[:1], "Ice Strike", True, 1000, 2000, 0.5, 400) == ([], [])


def test_armour_break_taken_scales_both_breaks():
    lower = _ds(PLEDGE + ["50% reduced Armour Break taken"], "Ice Strike", True,
                                              1000, 2000, 0.5, 400)[0][0]["value"]
    plain = _ds(PLEDGE, "Ice Strike", True, 1000, 2000, 0.5, 400)[0][0]["value"]
    assert lower < plain


def test_minion_freeze_gives_the_minions_pobs_can_freeze_flags():
    mods, notes = parse5_lines.minion_freeze_mods(["All Damage dealt by Minions Contributes to Freeze Buildup"])
    assert {m["name"] for m in mods} == set(parse5_lines.FREEZE_FLAGS)
    assert all(m["minion"] and m["type"] == "FLAG" for m in mods) and notes
    assert parse5_lines.minion_freeze_mods(["Minions deal 10% increased Damage"]) == ([], [])


def test_the_hooks_are_in_assumptions_models():
    src = inspect.getsource(assumptions.Assumptions.models)
    assert "parse5_lines.divine_strikes_model(" in src and "parse5_lines.minion_freeze_mods(texts)" in src


def test_strike_types_hold_the_tools_name_for_strikes():
    assert {"Strike", "MeleeSingleTarget"} == set(parse5_lines.STRIKE_TYPES)
    assert "parse5_lines.STRIKE_TYPES & p5_types" in inspect.getsource(assumptions.Assumptions.models)


@pytest.mark.parametrize("line, entry_id, model", [
    ("You have Divine Strikes while your Armour is Fully Broken", "parse5-model-divine-strikes-armour-broken", True),
    ("All Damage dealt by Minions Contributes to Freeze Buildup", "parse5-model-minion-all-damage-freeze", True),
    ("Gain 1 Reaper's Touch when you Hit a Rare or Unique Enemy with Unarmed Attacks", "no-effect-reapers-touch-gain", False),
    ("Gain 1 Reaper's Touch per Power of slain Rare or Unique Enemies", "no-effect-reapers-touch-gain", False),
    ("Gain 1 Reckoning when Hit by an Enemy", "no-effect-reckoning-when-hit", False),
    ("Break your Armour equal to 1% of Physical Damage you deal with Hits", "parse5-model-self-armour-break", True),
    ("Hits against you Break Armour equal to 50% of Physical Damage", "parse5-model-self-armour-break", True),
    ("Hits with this Weapon Impale Frozen Enemies 5 times", "parse5-model-impale-frozen", True),
    ("Your Sand Disks deal 30% more Damage against Frozen enemies", "parse5-model-sand-disk-frozen", True),
    ("Gain Unholy Might for 10 seconds when your Minions Revive", "parse5-model-unholy-on-revive", True),
    ("Your Minions Gain Unholy Might for 10 seconds when they Revive", "parse5-model-unholy-on-revive", True),
])
def test_parse5_ledger_entries(line, entry_id, model):
    from builder import ledger

    if model:
        entry = ledger.model_entry(line)
        assert entry is not None and entry.id == entry_id
    else:
        ids = [e.id for e in ledger.entries() if e.matches(line) and e.raw.get("match") != ".*"]  # (a gem entry's catch-all)
        assert ids == [entry_id]


def test_impale_frozen_source_at_the_builds_frozen_share():
    line = "Hits with this Weapon Impale Frozen Enemies 5 times"
    row = {"Speed": 2.0, "TotalDPS": 200.0, "AverageHit": 100.0, "PhysicalHitAverage": 40.0, "CritChance": 0.0,
           "LedgerImpaleEffect": 0.0}
    sources, left, how = parse5_lines.impale_frozen_source([line], row, 0.25, 1.0, "Ice Strike")
    (name, uses, src), = sources
    assert uses == pytest.approx(0.5) and left == pytest.approx(0.75)
    assert src["LedgerImpaleCount"] == 5 and src["LedgerImpaleChance"] == 100 and src["LedgerImpaleExtract"] == 0
    assert src["LedgerImpaleEffect"] == 1.0 and "25%" in how
    half, left2, _ = parse5_lines.impale_frozen_source([line], row, 0.25, 0.5, "Ice Strike")
    assert half[0][1] == pytest.approx(0.25) and left2 == pytest.approx(0.875)
    none, left3, why = parse5_lines.impale_frozen_source([line], row, 0.0, 1.0, "Ice Strike")
    assert none == [] and left3 == 1.0 and "never Frozen" in why
    assert parse5_lines.impale_frozen_source(["other"], row, 0.5, 1.0, "X") == ([], 1.0, "")


def test_impale_frozen_feeds_impale_others_and_is_extracted_by_the_unfrozen_hits():
    from builder.search import models

    line = "Hits with this Weapon Impale Frozen Enemies 5 times"
    row = {"Speed": 2.0, "TotalDPS": 200.0, "AverageHit": 100.0, "PhysicalHitAverage": 40.0, "CritChance": 0.0,
           "LedgerImpaleChance": 0.0, "LedgerImpaleExtract": 1.0, "LedgerImpaleCount": 0.0, "LedgerImpaleEffect": 0.0}
    sources, left, _ = parse5_lines.impale_frozen_source([line], row, 0.25, 1.0, "Ice Strike")
    dps, how = models.impale_others({**row, "TotalDPS": 200.0 * left}, sources)
    # 2 hits/s: 0.5 Frozen hits x 5 = 2.5 Impales/s, 1.5 Extractions/s, each 30% x 40 = 12
    assert dps == pytest.approx(1.5 * 12.0)
    assert "on the Frozen boss" in how
    assert "parse5_lines.impale_frozen_source(" in inspect.getsource(assumptions.impale)


def test_self_break_lines_leave_your_armour_at_0_for_the_fully_broken_share():
    share, how = parse5_lines.own_break(PLEDGE, 1000, 2000, 0.5, 400)
    assert share == pytest.approx(7.6 / (1000 / 120 + 7.6))
    mods, notes = parse5_lines.self_armour_model(PLEDGE, share, how)
    (mod,) = mods
    assert mod["name"] == "Armour" and mod["type"] == "MORE" and mod["value"] == pytest.approx(-100 * share, abs=1e-3)
    assert "enemy" not in mod and notes[0]["confidence"] == "MEDIUM" and "partial Break" in notes[0]["basis"]
    # either self-Break line alone is enough, without Divine Strikes
    taken_only = PLEDGE[2:3]
    s2, h2 = parse5_lines.own_break(taken_only, 1000, 2000, 0.5, 400)
    assert s2 > 0 and parse5_lines.self_armour_model(taken_only, s2, h2)[0]


def test_self_armour_zero_cases():
    guarded = PLEDGE + ["Your Armour cannot be Broken"]
    share, how = parse5_lines.own_break(guarded, 1000, 2000, 0.5, 400)
    assert share == 0.0
    mods, notes = parse5_lines.self_armour_model(guarded, share, how)
    assert mods == [] and "kept whole" in notes[0]["basis"]
    assert parse5_lines.self_armour_model(PLEDGE[1:2], 0.5, "x") == ([], [])  # (Divine Strikes alone breaks nothing)
    assert parse5_lines.own_break(PLEDGE, 1000, 0, 0, 0)[0] == 0.0


def test_the_self_armour_hook_reads_armour_without_its_own_cut():
    src = inspect.getsource(assumptions.Assumptions.models)
    assert "parse5_lines.self_armour_model(texts, p5_share, p5_how)" in src
    assert "m.get(\"tag\") != parse5_lines.SELF_ARMOUR_TAG" in src


def test_sand_disks_more_against_frozen_at_the_builds_frozen_share():
    line = "Your Sand Disks deal 30% more Damage against Frozen enemies"
    mods, notes = parse5_lines.sand_disk_frozen_model([line], 0.4)
    (mod,) = mods
    assert mod["kind"] == "Line" and mod["line"] == "1% more Damage" and mod["scale"] == pytest.approx(12.0)
    assert mod["statSets"] == ["Sand Disks"] and notes[0]["confidence"] == "MEDIUM"
    none, why = parse5_lines.sand_disk_frozen_model([line], 0.0)
    assert none == [] and "never Freezes" in why[0]["basis"]
    assert parse5_lines.sand_disk_frozen_model(["30% more Damage"], 0.4) == ([], [])
    assert "parse5_lines.sand_disk_frozen_model(" in inspect.getsource(assumptions.Assumptions.models)


def test_unholy_might_on_revive_from_the_builds_own_minion_deaths():
    own = "Gain Unholy Might for 10 seconds when your Minions Revive"
    theirs = "Your Minions Gain Unholy Might for 10 seconds when they Revive"
    mods, notes = parse5_lines.unholy_on_revive_model([own, theirs], 0.05, 4, 7.5, "Sacrifice 0.05/s")
    you, minion = mods
    assert you["name"] == "DamageGainAsChaos" and you["value"] == pytest.approx(30 * 0.5) and "minion" not in you
    # each of 4 dies every 80 s, down 7.5 s: alive 72.5 s, the first 10 s with it
    assert minion["minion"] and minion["value"] == pytest.approx(30 * 10 / 72.5, abs=1e-3)
    assert all(n["confidence"] == "MEDIUM-LOW" for n in notes)
    capped, _ = parse5_lines.unholy_on_revive_model([own], 1.0, 4, 7.5, "x")
    assert capped[0]["value"] == pytest.approx(30)


def test_unholy_might_on_revive_zero_cases():
    own = "Gain Unholy Might for 10 seconds when your Minions Revive"
    theirs = "Your Minions Gain Unholy Might for 10 seconds when they Revive"
    mods, notes = parse5_lines.unholy_on_revive_model([own, theirs], 0.0, 4, 7.5, "nothing kills them")
    assert mods == [] and all("Killed" in n["basis"] for n in notes)
    mods, notes = parse5_lines.unholy_on_revive_model([own, "You have Unholy Might"], 0.05, 4, 7.5, "x")
    assert mods == [] and "always have" in notes[0]["basis"]
    assert parse5_lines.unholy_on_revive_model(["Minions deal 10% increased Damage"], 1, 1, 1, "x") == ([], [])
    assert "p5_unholy.unholy_on_revive_model(" in inspect.getsource(assumptions.Assumptions.models)
