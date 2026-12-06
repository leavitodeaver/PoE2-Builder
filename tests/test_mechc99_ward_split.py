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
