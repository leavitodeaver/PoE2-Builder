"""(REL11, patch 1.0.1) On real PoB over the 1.0 data: a support that takes a Cooldown use off (1.0.1's Multitrap) leaves a
one-use trap unusable: 0 damage and the reason; one more use from the build brings it back; a trap with more uses keeps its
damage. Multitrap has no such stat on 1.0.0c's data: it is put on the gem here, under the game's own trap stat and under a
made-up id of the same meaning."""
from __future__ import annotations

import types

import pytest
from test_pbexport6_trap_rate_pob import engine10  # noqa: F401  (the engine over the 1.0 data)

from builder.search import r10_gemr1

STATS = ("trap_skill_added_cooldown_count", "support_multitrap_cooldown_count_+")


def _count(engine, stat, value):
    """Multitrap's own data with `stat` at `value` (None: taken off again), mapped as at load."""
    engine.lua.run(f'''
        local set = data.skills.SupportMultiTrapPlayer.statSets[1]
        for i = #set.constantStats, 1, -1 do
            if set.constantStats[i][1] == "{stat}" then table.remove(set.constantStats, i) end
        end
        if {"true" if value is not None else "false"} then
            table.insert(set.constantStats, {{ "{stat}", {value or 0} }})
        end
        bridge.mapCooldownCounts()''', "rel11 test")


def _dps(engine, trap, base="Spike Trap", mods=""):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw=f"Rarity: Rare\nTest\n{base}\nImplicits: 0\n{mods}\n")
    engine.call("addSkillGroup", text=f"{trap} 13/0 1\nMultitrap 1/0 1", main=True)
    group = next(g for g in engine.call("groups")["groups"] if g.get("main"))
    skills = group.get("skills") or []
    throw = next(k for k, s in enumerate(skills, 1) if "TrapThrow" in (s.get("id") or ""))
    row = engine.call("useRates", indices=[group["index"]], actives=[throw])["rates"]
    stats = engine.call("stats", fields=["TotalDPS", "LedgerNoUsesLeft"])
    return float(stats.get("TotalDPS") or 0), float(stats.get("LedgerNoUsesLeft") or 0), row


def test_no_support_loses_a_use_on_todays_data(engine10):  # noqa: F811
    dps, lost, _ = _dps(engine10, "Null Trap")
    print("TODAY", dps, lost)
    assert dps > 0 and lost == 0


@pytest.mark.parametrize("stat", STATS)
def test_a_one_use_trap_is_unusable_and_a_use_brings_it_back(engine10, stat):  # noqa: F811
    before = _dps(engine10, "Null Trap")[0]
    poison = _dps(engine10, "Poison Trap")[0]
    _count(engine10, stat, -1)
    try:
        dps, lost, row = _dps(engine10, "Null Trap")
        print("ONE USE", stat, before, dps, lost, row)
        assert dps == 0 and lost == 1
        assert _dps(engine10, "Cluster Trap")[:2] == (0, 1)
        back, lost, _ = _dps(engine10, "Null Trap", mods="Skills which Throw Traps have +1 Cooldown Use")
        assert back == pytest.approx(before, rel=0.01) and lost == 0
        kept, lost, row = _dps(engine10, "Poison Trap")  # (3 uses: 2 left, the same sustained rate)
        print("THREE USES", poison, kept, row)
        assert kept == pytest.approx(poison, rel=0.01) and kept > 0 and lost == 0
    finally:
        _count(engine10, stat, None)
    assert _dps(engine10, "Null Trap")[0] == pytest.approx(before, rel=1e-6)


def test_the_note_says_why():
    build = types.SimpleNamespace(call=lambda what, fields: {"LedgerNoUsesLeft": 1})
    [note] = r10_gemr1.no_use_left_for(types.SimpleNamespace(build=build), types.SimpleNamespace(name="Null Trap"))
    assert "can't be used" in note["label"] and "Multitrap" in note["basis"] and "Cooldown Use" in note["play"]
    quiet = types.SimpleNamespace(call=lambda what, fields: {})
    assert r10_gemr1.no_use_left_for(types.SimpleNamespace(build=quiet), types.SimpleNamespace(name="Null Trap")) == []
