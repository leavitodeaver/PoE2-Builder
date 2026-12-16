"""PARSE5 (16 Dec 2026): 1.0 item lines PoB can't read (builder/search/parse5_lines.py). Pure; real-PoB proofs in
workers/PARSE5.report.md."""
from __future__ import annotations

import inspect
from pathlib import Path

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
    held = 4  # (A67-343: the plain 4 s; x1.9 Break Duration only as the VARIANT)
    share = held / (1000 / rate + held)
    assert len(mods) == 1 and mods[0]["name"] == "DamageGainAsLightning" and mods[0]["type"] == "BASE"
    assert mods[0]["value"] == pytest.approx(15 * share, abs=1e-3) and mods[0]["skill"] == "Ice Strike"
    assert notes[0]["confidence"] == "MEDIUM" and "players' 4 s" in notes[0]["basis"] and "VARIANT" in notes[0]["basis"]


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
    # (TRAIN185 merge: Divine Strikes' Strike check reads FIXUP2's shared context.is_strike, no copy of the set here)
    from builder.search import context
    assert {"Strike", "MeleeSingleTarget"} == set(context.STRIKE_TYPES)
    assert not hasattr(parse5_lines, "STRIKE_TYPES")
    assert "is_strike(build.ctx, main.name) and (\"Attack\" in p5_types" in inspect.getsource(
        assumptions.Assumptions.models)


@pytest.mark.parametrize("line, entry_id, model", [
    ("You have Divine Strikes while your Armour is Fully Broken", "parse5-model-divine-strikes-armour-broken", True),
    ("All Damage dealt by Minions Contributes to Freeze Buildup", "parse5-model-minion-all-damage-freeze", True),
    ("Gain 1 Reaper's Touch when you Hit a Rare or Unique Enemy with Unarmed Attacks", "no-effect-reapers-touch-gain", False),
    ("Gain 1 Reaper's Touch per Power of slain Rare or Unique Enemies", "no-effect-reapers-touch-gain", False),
    ("Gain 1 Reckoning when Hit by an Enemy", "no-effect-reckoning-when-hit", False),
    ("Break your Armour equal to 1% of Physical Damage you deal with Hits", "parse5-model-self-armour-break", True),
    ("Hits against you Break Armour equal to 50% of Physical Damage", "parse5-model-self-armour-break", True),
    ("Your Sand Disks deal 30% more Damage against Frozen enemies", "parse5-model-sand-disk-frozen", True),
    ("Gain Unholy Might for 10 seconds when your Minions Revive", "parse5-model-unholy-on-revive", True),
    ("Your Minions Gain Unholy Might for 10 seconds when they Revive", "parse5-model-unholy-on-revive", True),
    ("Gain 1 Daresso's Dance whenever you Consume a Frenzy Charge", "parse5-model-daresso-dance", True),
    ("Lose 1 Daresso's Dance when you take damage from a Hit", "parse5-model-daresso-dance", True),
    ("Gain 1 Leviathan Scale every 4 seconds", "parse5-model-leviathan-scales", True),
    ("Gain 3 Leviathan Scales for each Endurance Charge you consume", "parse5-model-leviathan-scales", True),
])
def test_parse5_ledger_entries(line, entry_id, model):
    from builder import ledger

    if model:
        entry = ledger.model_entry(line)
        assert entry is not None and entry.id == entry_id
    else:
        ids = [e.id for e in ledger.entries() if e.matches(line) and e.raw.get("match") != ".*"]  # (a gem entry's catch-all)
        assert ids == [entry_id]


def test_winters_bite_impale_frozen_is_read_once_by_the_bridge_not_parse5():
    # (A67-342) the bridge's MODEL23 form reads it; parse-3's second model is gone
    assert not hasattr(parse5_lines, "impale_frozen_source")
    assert "impale_frozen_source" not in inspect.getsource(assumptions)
    lua = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert "^hits with this weapon impale frozen enemies (%d+) times?$" in lua


def test_self_break_lines_leave_your_armour_at_0_for_the_fully_broken_share():
    share, how = parse5_lines.own_break(PLEDGE, 1000, 2000, 0.5, 400)
    assert share == pytest.approx(4 / (1000 / 120 + 4))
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
    assert "parse5_lines.self_armour_model(texts, p5_cost, p5_cost_how)" in src  # (A67-357: its own cost share)
    assert "m.get(\"tag\") != parse5_lines.SELF_ARMOUR_TAG" in src


def test_sand_disks_more_against_frozen_at_the_builds_frozen_share():
    line = "Your Sand Disks deal 30% more Damage against Frozen enemies"
    mods, notes = parse5_lines.sand_disk_frozen_model([line], 0.4)
    (mod,) = mods
    assert mod["kind"] == "Line" and mod["line"] == "1% more Damage" and mod["scale"] == pytest.approx(12.0)
    # (A67-352) every label the 1.0 data gives a set flagged is_sand_disk_stat_set
    assert set(mod["statSets"]) == {"Sand Disks", "Sand Disk", "Sand of the Dunes", "Sand-Enhanced"}
    assert notes[0]["confidence"] == "MEDIUM"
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
    assert mods == [] and "already gives you" in notes[0]["basis"] and "A67-351" in notes[0]["basis"]
    assert parse5_lines.unholy_on_revive_model(["Minions deal 10% increased Damage"], 1, 1, 1, "x") == ([], [])
    assert "p5_unholy.unholy_on_revive_model(" in inspect.getsource(assumptions.Assumptions.models)


def test_unholy_on_revive_is_one_buff_with_other_sources_a67_351():
    """(A67-351) Unholy Might never stacks: a PoB-read grant leaves nothing to add; Kurgal's box leaves 1 - its share."""
    own = "Gain Unholy Might for 10 seconds when your Minions Revive"
    theirs = "Your Minions Gain Unholy Might for 10 seconds when they Revive"
    for grant in ("You have Unholy Might while you have no Energy Shield",
                  "While you are not on Low Mana, you and Allies in your Presence have Unholy Might",
                  "Gain Unholy Might on Block for 4 seconds", "Unholy Might during Flask Effect"):
        mods, notes = parse5_lines.unholy_on_revive_model([own, grant], 0.05, 4, 7.5, "x")
        assert mods == [] and notes[0]["value"] == 0, grant
    # Necromantic Conduit reaches the minions as Allies in your Presence; "Minions have Unholy Might" only the minions
    mods, _ = parse5_lines.unholy_on_revive_model(
        [own, theirs, "While you are not on Low Mana, you and Allies in your Presence have Unholy Might"], 0.05, 4, 7.5, "x")
    assert mods == []
    mods, _ = parse5_lines.unholy_on_revive_model([own, theirs, "Minions have Unholy Might"], 0.05, 4, 7.5, "x")
    assert len(mods) == 1 and "minion" not in mods[0] and mods[0]["value"] == pytest.approx(15)
    # Kurgal's Leash's boxes at 40% / 100%: you get 50% x 0.6, your minions nothing more
    mods, notes = parse5_lines.unholy_on_revive_model([own, theirs], 0.05, 4, 7.5, "x", boxes=(0.4, 1.0))
    assert len(mods) == 1 and mods[0]["value"] == pytest.approx(30 * 0.5 * 0.6)
    assert "Kurgal" in notes[0]["basis"] and "Kurgal" in notes[1]["basis"]
    # the resolver publishes the boxes; the model reads them
    assert "unholy_might_boxes" in inspect.getsource(assumptions.Assumptions.models)
    from builder.search import conditions
    assert "self.build.unholy_might_boxes" in inspect.getsource(conditions)


def test_daresso_mean_stacks_from_frenzy_consumed_and_hits_taken():
    assert parse5_lines.mean_stacks(0.0, 1.0, 10) == 0.0
    assert parse5_lines.mean_stacks(0.5, 0.0, 10) == 10.0
    assert parse5_lines.mean_stacks(1.0, 1.0, 10) == pytest.approx(5.0)
    gain = "Gain 1 Daresso's Dance whenever you Consume a Frenzy Charge"
    lose = "Lose 1 Daresso's Dance when you take damage from a Hit"
    mods, notes = parse5_lines.daresso_model([gain, lose], 0.5, "f", 0.5, "h")
    speed, deflect = mods
    assert speed["line"] == "1% increased Skill Speed" and speed["scale"] == pytest.approx(10.0)
    assert deflect["line"] == "Gain Deflection Rating equal to 1% of Evasion Rating" and deflect["scale"] == pytest.approx(50.0)
    assert notes[0]["confidence"] == "MEDIUM"
    # without the losing line it builds to 10
    assert parse5_lines.daresso_model([gain], 0.1, "f", 5.0, "h")[0][0]["scale"] == pytest.approx(20.0)


def test_daresso_zero_without_frenzy_consumed():
    gain = "Gain 1 Daresso's Dance whenever you Consume a Frenzy Charge"
    mods, notes = parse5_lines.daresso_model([gain], 0.0, "no consumer", 0.5, "h")
    assert mods == [] and "no Frenzy Charge consumed" in notes[0]["basis"]
    assert parse5_lines.daresso_model(["Lose 1 Daresso's Dance when you take damage from a Hit"], 1, "", 1, "") == ([], [])
    assert "p5_dance.daresso_model(" in inspect.getsource(assumptions.Assumptions.models)


def test_leviathan_scales_from_the_timed_line_endurance_consumed_and_stuns_on_you():
    timed = "Gain 1 Leviathan Scale every 4 seconds"
    endu = "Gain 3 Leviathan Scales for each Endurance Charge you consume"
    mods, notes = parse5_lines.leviathan_model([timed, endu], 0.0, "none", 0.0, "no stuns")
    armour, lightning = mods
    assert armour["line"] == "1% more Armour" and armour["scale"] == pytest.approx(40.0)
    assert lightning["line"] == "+1% of Armour also applies to Lightning Damage" and lightning["scale"] == pytest.approx(250.0)
    n = parse5_lines.mean_stacks_jumps([(0.25, 1), (0.1, 3)], 0.5, 10)  # (A67-356: the 3 Scales at once)
    mods, _ = parse5_lines.leviathan_model([timed, endu], 0.1, "e", 0.5, "s")
    assert mods[0]["scale"] == pytest.approx(4 * n, abs=1e-3)
    none, why = parse5_lines.leviathan_model([endu], 0.0, "no consumer", 0.1, "s")
    assert none == [] and "no Scale gained" in why[0]["basis"]
    assert "parse5_lines.leviathan_model(" in inspect.getsource(assumptions.Assumptions.models)
