"""MECHC99 (AUDIT60 A60-42): Animus Exchange and an Attack Life sacrifice share one Life budget. Pure: no PoB."""
import pytest

from builder.search import models

SAC = "Sacrifice 20% of maximum Life to gain half that much Runic Ward when you Attack"
LEVEL = {models.ANIMUS_LIFE_STAT: 800, models.ANIMUS_WARD_STAT: 70}


def test_spends_match_the_readers():
    assert models.ward_sacrifice_spend([SAC], 2.0, 2000.0) == pytest.approx(800.0)
    assert models.ward_sacrifice_spend(["nothing"], 2.0, 2000.0) == 0.0
    assert models.animus_exchange_spend(LEVEL, 4.0, 2000.0) == pytest.approx(200.0)
    assert models.animus_exchange_spend(LEVEL, 4.0, 500.0) == pytest.approx(125.0)  # Life below the cap
    assert models.animus_exchange_spend({}, 4.0, 2000.0) == 0.0


def test_budgets_split_by_demand_and_never_exceed_recovery():
    budgets = models.life_sacrifice_budgets(500.0, {"animus": 200.0, "attack": 800.0})
    assert budgets == {"animus": pytest.approx(100.0), "attack": pytest.approx(400.0)}
    assert sum(budgets.values()) == pytest.approx(500.0)
    # inside the recovery: each budget covers its own demand (nothing held, the old numbers)
    roomy = models.life_sacrifice_budgets(2000.0, {"animus": 200.0, "attack": 800.0})
    assert roomy["animus"] >= 200.0 and roomy["attack"] >= 800.0
    assert models.life_sacrifice_budgets(300.0, {"animus": 0.0, "attack": 0.0}) == {"animus": 300.0, "attack": 300.0}


def test_split_ward_is_no_more_than_the_recovery_allows():
    recovery = 500.0
    budgets = models.life_sacrifice_budgets(recovery, {"animus": 200.0, "attack": 800.0})
    animus, _ = models.animus_exchange_ward(LEVEL, 4.0, 2000.0, budgets["animus"])
    attack = models.ward_income(0.0, 0.0, [SAC], attacks=2.0, life=2000.0, life_recovery=budgets["attack"])[0]
    assert animus == pytest.approx(0.7 * 100.0) and attack == pytest.approx(400.0 / 2)
    # the old reading: each held to the whole 500 Life/s, 1,000 Life/s spent together
    old = (models.animus_exchange_ward(LEVEL, 4.0, 2000.0, recovery)[0]
           + models.ward_income(0.0, 0.0, [SAC], attacks=2.0, life=2000.0, life_recovery=recovery)[0])
    assert animus + attack < old


class _Request:
    forbid_ledger_entries: tuple = ()


class _Ctx:
    request = _Request()


class _Build:
    ctx = _Ctx()


def _assumptions(monkeypatch, found):
    from builder.search import assumptions
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = _Build()
    monkeypatch.setattr(assumptions.Assumptions, "_animus_inputs", lambda self, skills: found)
    return a


def test_ward_life_split_only_when_both_overspend(monkeypatch):
    feeds = {"attacks": 2.0, "life": 2000.0, "life_recovery": 500.0}
    a = _assumptions(monkeypatch, (LEVEL, 4.0, 2000.0, 500.0))
    out, budget, how = a.ward_life_split([], [SAC], feeds)
    assert out["life_recovery"] == pytest.approx(400.0) and budget == pytest.approx(100.0) and "A60-42" in how
    # room for both: unchanged
    out, budget, how = a.ward_life_split([], [SAC], {**feeds, "life_recovery": 5000.0})
    assert out["life_recovery"] == 5000.0 and budget is None and how == ""
    # no Animus Exchange / no attack sacrifice: unchanged
    assert _assumptions(monkeypatch, None).ward_life_split([], [SAC], feeds) == (feeds, None, "")
    assert a.ward_life_split([], [SAC], {}) == ({}, None, "")
    # the entry forbidden: the old reading
    _Request.forbid_ledger_entries = (models.LIFE_SPLIT_ENTRY,)
    try:
        assert a.ward_life_split([], [SAC], feeds) == (feeds, None, "")
    finally:
        _Request.forbid_ledger_entries = ()


# AUDIT61 A61-18: a REAL build whose parry plan can't be made chooses neither option (no Stun Bar fill), not the old
# ungated reading; a stand-in build keeps the old reading.
def test_stun_bar_plan_fails_closed_for_a_real_build():
    from builder.search import assumptions, recovery
    from builder.search.state import Build

    found = [models.Skill.of({"name": "Parry", "group": 1})]
    real = Build.__new__(Build)  # (no engine: every read fails)
    plan = assumptions.stun_bar_plan(real, found, None)
    assert plan is not None and plan.how.startswith("no parry plan") and recovery.parry_chosen(plan) == (False, False)
    assert assumptions.stun_bar_plan(object(), found, None) is None  # a stand-in: the old reading


def test_life_sacrificed_on_use_comes_off_the_ward_budget_first(monkeypatch):
    feeds = {"attacks": 2.0, "life": 2000.0, "life_recovery": 500.0}
    a = _assumptions(monkeypatch, None)  # the Attack sacrifice alone (800 Life/s wanted)
    monkeypatch.setattr(_Build, "sacrifice_life", (300.0, "Extraction 0.5/s"), raising=False)
    if True:
        out, budget, how = a.ward_life_split([], [SAC], feeds)
        assert out["life_recovery"] == pytest.approx(200.0) and budget is None
        assert "300/s of it already sacrificed on skill use (Extraction 0.5/s)" in how
        # both sources: the 200 left is split 1 : 4
        b = _assumptions(monkeypatch, (LEVEL, 4.0, 2000.0, 500.0))
        out, budget, how = b.ward_life_split([], [SAC], feeds)
        assert out["life_recovery"] == pytest.approx(160.0) and budget == pytest.approx(40.0)
        # Animus Exchange alone (200 Life/s wanted, 200 left): fits, unchanged
        assert b.ward_life_split([], ["nothing"], feeds) == (feeds, None, "")
        # Animus alone, more used on skills: its budget is what is left
        monkeypatch.setattr(_Build, "sacrifice_life", (450.0, "Extraction"), raising=False)
        out, budget, how = b.ward_life_split([], ["nothing"], feeds)
        assert out is feeds and budget == pytest.approx(50.0)


# MECHC99: a tamed beast's "Explodes Nearby Corpses" (MonsterCorpseExploder1) on the boss preset's adds' corpses
def test_beast_corpse_explosions_follow_the_fights_adds():
    mods = [models.BEAST_CORPSE_MOD]
    dps, how = models.beast_corpse_dps(mods, 0.0222, 32956.0, 15.0)  # Atziri's adds
    assert dps == pytest.approx(0.0222 * ((117 + 175) / 2 + 0.08 * 32956) * 0.85)
    assert "LOW" in how and "8% of an add's" in how
    # never faster than one every 0.6 s
    fast, _ = models.beast_corpse_dps(mods, 10.0, 1000.0, 0.0)
    assert fast == pytest.approx((146 + 80) / 0.6)
    # a lone boss: no corpse, 0 (said); half alive: half
    assert models.beast_corpse_dps(mods, 0.0, 1000.0, 0.0)[0] == 0.0
    assert "lone boss" in models.beast_corpse_dps(mods, 0.0, 1000.0, 0.0)[1]
    assert models.beast_corpse_dps(mods, 0.0222, 32956.0, 15.0, 0.5)[0] == pytest.approx(dps / 2)
    # not kept, or forbidden: nothing
    assert models.beast_corpse_dps(["MonsterFlameBeacons1"], 1.0, 1.0, 0.0) == (0.0, "")
    assert models.beast_corpse_dps(mods, 1.0, 1.0, 0.0, forbidden={models.BEAST_CORPSE_ENTRY}) == (0.0, "")
    # only the first four kept mods count
    assert models.beast_corpse_dps(["a", "b", "c", "d", models.BEAST_CORPSE_MOD], 1.0, 1.0, 0.0) == (0.0, "")


def test_beast_corpse_line_is_an_added_source(monkeypatch):
    from builder.search import assumptions
    a = _assumptions(monkeypatch, None)
    monkeypatch.setattr(assumptions.Assumptions, "beast_boss_stats", lambda self: {"_boss": "Atziri, the Red Queen"})
    note = {"basis": "kept mods"}
    lines = a.beast_corpse_line({"mods": [models.BEAST_CORPSE_MOD], "group": 3, "alive": 1.0}, note)
    assert len(lines) == 1 and lines[0]["tag"] == models.BEAST_TAG and lines[0]["name"] == "AddedBeastCorpses3"
    assert models.added_total(lines) == pytest.approx(models.beast_corpse_dps(
        [models.BEAST_CORPSE_MOD], 0.022222222222222223, 32956.0, 15.0)[0], abs=0.01)
    assert "Explodes Nearby Corpses" in note["basis"]
    monkeypatch.setattr(assumptions.Assumptions, "beast_boss_stats", lambda self: {"_boss": "Pinnacle (worst case)"})
    assert a.beast_corpse_line({"mods": [models.BEAST_CORPSE_MOD], "group": 3}) == []


# MECHC99: Shroud Walker's periodic +20% movement on a tamed beast speeds its catch-up (mean of 1 / speed)
def test_shroud_walker_speeds_the_beasts_catch_up():
    one, how = models.beast_mod_speed(["MonsterShroudWalker1"])
    assert one == pytest.approx(1 / (0.5 / 1.2 + 0.5)) and "every 6 s" in how  # x1.091
    two, _ = models.beast_mod_speed(["MonsterShroudWalker2"])
    assert two == pytest.approx(1 / (0.75 / 1.2 + 0.25))  # x1.143
    assert models.beast_mod_speed(["MonsterCorpseExploder1"]) == (1.0, "")
    assert models.beast_mod_speed(["MonsterShroudWalker1"], {models.BEAST_SPEED_ENTRY}) == (1.0, "")
    assert models.beast_mod_speed(["a", "b", "c", "d", "MonsterShroudWalker1"]) == (1.0, "")  # a fifth isn't kept


# MECHC100: the main skill's Life cost a second (PoB's LifePerSecondCost) comes off the Ward Life budget too
def test_life_costs_come_off_the_ward_budget(monkeypatch):
    feeds = {"attacks": 2.0, "life": 2000.0, "life_recovery": 500.0}
    a = _assumptions(monkeypatch, None)  # the Attack sacrifice alone (800 Life/s wanted)
    calls = []

    def call(kind, fields=()):
        calls.append(kind)
        return {"LifePerSecondCost": 100.0}

    monkeypatch.setattr(_Build, "call", staticmethod(call), raising=False)
    monkeypatch.setattr(_Build, "sacrifice_life", (300.0, "Extraction 0.5/s"), raising=False)
    out, budget, how = a.ward_life_split([], [SAC], feeds)
    assert out["life_recovery"] == pytest.approx(100.0) and budget is None  # 500 - 300 - 100
    assert "100/s of it paid as the main skill's Life cost" in how and calls == ["stats"]
    # costs alone (nothing sacrificed on use) still hold the one source to what is left
    monkeypatch.setattr(_Build, "sacrifice_life", (0.0, ""), raising=False)
    out, budget, how = a.ward_life_split([], [SAC], feeds)
    assert out["life_recovery"] == pytest.approx(400.0) and "300/s" not in how
    # costs larger than the recovery: nothing left for the Ward source
    monkeypatch.setattr(_Build, "call", staticmethod(lambda kind, fields=(): {"LifePerSecondCost": 900.0}), raising=False)
    assert a.ward_life_split([], [SAC], feeds)[0]["life_recovery"] == pytest.approx(0.0)
    # stats that can't be read: nothing taken off (the old reading)
    def broken(kind, fields=()):
        raise RuntimeError("no engine")
    monkeypatch.setattr(_Build, "call", staticmethod(broken), raising=False)
    assert a.ward_life_split([], [SAC], feeds) == (feeds, None, "")


# MECHC100: Citaqualotl's Thesis' Dodge Roll sacrifice and Demon Stitcher's per-cast sacrifice come off it too
def test_other_life_sacrifices_come_off_the_ward_budget(monkeypatch):
    from builder.search import recovery
    cita = "Sacrifice 5% of maximum Life to gain that much Guard when you Dodge Roll"
    stitch = "Sacrifice 2% of maximum Life to gain that much Energy Shield when you Cast a Spell"
    assert recovery.life_sacrifice_spend([cita], 2000.0, 0.5) == (pytest.approx(50.0), "50/s for Guard on Dodge Roll (Citaqualotl's Thesis)")
    total, how = recovery.life_sacrifice_spend([cita, stitch], 2000.0, 0.5, casts=2.0)
    assert total == pytest.approx(130.0) and "Demon Stitcher" in how
    assert recovery.life_sacrifice_spend(["nothing"], 2000.0, 0.5, 2.0) == (0.0, "")
    feeds = {"attacks": 2.0, "life": 2000.0, "life_recovery": 500.0}
    a = _assumptions(monkeypatch, None)  # the Attack sacrifice alone (800 Life/s wanted)
    monkeypatch.setattr(_Build, "call", staticmethod(lambda kind, fields=(): {"LifePerSecondCost": 0.0, "Life": 2000.0,
                                                                              "Speed": 2.0}), raising=False)
    from builder.search import assumptions
    monkeypatch.setattr(assumptions, "fight_moves", lambda build, rolling=0.0, extra=0.0: (0.4, {}, 0.0, "the preset's moves"))
    out, budget, how = a.ward_life_split([], [SAC, cita], feeds)  # no main skill: Citaqualotl only, at the fight's rolls
    rolls = 0.4  # (MECHC100: defence_rolls, the fight's moves, not the flat DODGE_EVERY)
    assert out["life_recovery"] == pytest.approx(500.0 - 0.05 * 2000.0 * rolls)
    assert "Citaqualotl's Thesis" in how and "Life cost" not in how
    # the lines absent: the Life-cost reading alone (none here), unchanged for a single source
    assert a.ward_life_split([], [SAC], feeds) == (feeds, None, "")


# MECHC100: a defensive "when you Dodge Roll" line rolls at the fight's moves (THE USER's 30 Nov ruling), not a flat 2 s
def test_defence_rolls_follow_the_fights_moves(monkeypatch):
    from builder.search import assumptions
    monkeypatch.setattr(assumptions, "fight_moves", lambda build, rolling=0.0, extra=0.0: (0.3, {}, 0.0, "Arbiter of Ash's moves"))
    rate, how = assumptions.defence_rolls(object())
    assert rate == pytest.approx(0.3) and "18.0 rolls a minute" in how and "30 Nov" in how
    assert f"every {models.DODGE_EVERY:g} s" in how  # the old flat rate kept as a row

    def broken(build, rolling=0.0, extra=0.0):
        raise RuntimeError("no engine")
    monkeypatch.setattr(assumptions, "fight_moves", broken)
    assert assumptions.defence_rolls(object()) == (0.0, "the fight's moves can't be read: no roll counted (no source: 0)")
