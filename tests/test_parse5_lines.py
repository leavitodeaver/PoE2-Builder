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


def test_self_broken_share_is_the_build_s_own_break_cycle():
    assert parse5_lines.self_broken_share(1000, 100, 4) == pytest.approx(4 / 14)
    assert parse5_lines.self_broken_share(1000, 0, 4) == 0.0
    assert parse5_lines.self_broken_share(0, 5, 4) == 1.0


def test_divine_strikes_gain_on_a_strike_main_at_the_broken_share():
    mods, notes = parse5_lines.divine_strikes_model(PLEDGE, "Ice Strike", True, 1000, 2000, 0.5, 400)
    rate = 0.01 * 2000 + 0.5 * 0.5 * 400  # 20 + 100 a second
    held = 4 * 1.9
    share = held / (1000 / rate + held)
    assert len(mods) == 1 and mods[0]["name"] == "DamageGainAsLightning" and mods[0]["type"] == "BASE"
    assert mods[0]["value"] == pytest.approx(15 * share, abs=1e-3) and mods[0]["skill"] == "Ice Strike"
    assert notes[0]["confidence"] == "MEDIUM" and "players' 4 s" in notes[0]["basis"]


def test_divine_strikes_zero_cases():
    none, why = parse5_lines.divine_strikes_model(PLEDGE[1:2], "Ice Strike", True, 1000, 2000, 0.5, 400)
    assert none == [] and "nothing Breaks your Armour" in why[0]["basis"]
    spell, why = parse5_lines.divine_strikes_model(PLEDGE, "Spark", False, 1000, 2000, 0.5, 400)
    assert spell == [] and "isn't a melee Strike" in why[0]["basis"]
    guarded, why = parse5_lines.divine_strikes_model(PLEDGE + ["Your Armour cannot be Broken"], "Ice Strike", True,
                                                     1000, 2000, 0.5, 400)
    assert guarded == [] and "cannot be Broken" in why[0]["basis"]
    assert parse5_lines.divine_strikes_model(PLEDGE[:1], "Ice Strike", True, 1000, 2000, 0.5, 400) == ([], [])


def test_armour_break_taken_scales_both_breaks():
    lower = parse5_lines.divine_strikes_model(PLEDGE + ["50% reduced Armour Break taken"], "Ice Strike", True,
                                              1000, 2000, 0.5, 400)[0][0]["value"]
    plain = parse5_lines.divine_strikes_model(PLEDGE, "Ice Strike", True, 1000, 2000, 0.5, 400)[0][0]["value"]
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
])
def test_parse5_ledger_entries(line, entry_id, model):
    from builder import ledger

    if model:
        entry = ledger.model_entry(line)
        assert entry is not None and entry.id == entry_id
    else:
        ids = [e.id for e in ledger.entries() if e.matches(line) and e.raw.get("match") != ".*"]  # (a gem entry's catch-all)
        assert ids == [entry_id]
