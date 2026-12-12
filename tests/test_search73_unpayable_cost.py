"""(SEARCH73; TRAIN176B's 19147 via the manager 10 Dec 20:59) A main skill's per-second cost a pool can't keep up for one
second (its unreserved amount plus what the build regains in it) is a hard limit. 19147: Resonating Shield, The Covenant
on Chaos Inoculation: 91 Life a second from 1 Life (real PoB POE2T16997)."""
import pytest

from builder.search import objective as ob

COVENANT_CI = {"LifePerSecondCost": 91.0, "LifeUnreserved": 1.0, "ManaPerSecondCost": 91.0, "ManaUnreserved": 792.0,
               "EnergyShield": 3495.0}


def test_the_covenant_on_chaos_inoculation_is_unpayable():
    got = ob.unpayable_per_second(dict(COVENANT_CI))
    assert [p for p, _ in got] == ["Life"]
    assert got[0][1] == pytest.approx(90 / 91)


def test_without_the_life_cost_nothing_is_flagged():
    stats = dict(COVENANT_CI, LifePerSecondCost=0.0)
    assert ob.unpayable_per_second(stats) == []


def test_recovery_and_pool_size_count():
    assert ob.unpayable_per_second({"ManaPerSecondCost": 100.0, "ManaUnreserved": 50.0, "ManaRegenRecovery": 60.0}) == []
    got = ob.unpayable_per_second({"ManaPerSecondCost": 100.0, "ManaUnreserved": 30.0, "ManaRegenRecovery": 20.0})
    assert got == [("Mana", pytest.approx(0.5))]
    # Energy Shield protecting Mana adds Energy Shield to Mana's pool
    assert ob.unpayable_per_second({"ManaPerSecondCost": 100.0, "ManaUnreserved": 0.0, "EnergyShield": 500.0,
                                    "EnergyShieldProtectsMana": 1}) == []


def test_cost_share_replaced_pool_missing_fields_and_switch(monkeypatch):
    assert ob.unpayable_per_second(dict(COVENANT_CI, **{ob.MAIN_COST_SHARE: 0.005})) == []  # (91 x 0.005 < 1)
    assert ob.unpayable_per_second(dict(COVENANT_CI, **{ob.COST_REPLACED + "Life": 1})) == []
    assert ob.unpayable_per_second({"LifePerSecondCost": 91.0}) == []  # (no pool field: not read)
    monkeypatch.setattr(ob, "UNPAYABLE_COST", False)
    assert ob.unpayable_per_second(dict(COVENANT_CI)) == []


def test_it_is_a_hard_deficit():
    import inspect
    src = inspect.getsource(ob.Objective)
    assert "unpayable_per_second(stats)" in src and "cost a second is more than the build has\", short, True" in src


def test_an_affordable_per_use_skill_is_not_flagged_however_fast_it_is_used():
    # (AUDIT75 A67-115) 200 Mana, 30 regen, 20 a use at 12 uses a second: 240 a second, every use affordable
    stats = {"ManaCost": 20.0, "ManaPerSecondCost": 240.0, "ManaUnreserved": 200.0, "ManaRegenRecovery": 30.0}
    assert ob.unpayable_per_second(stats) == []
    # the same per-second cost from a channel (no per-use cost) is flagged
    assert [p for p, _ in ob.unpayable_per_second(dict(stats, ManaCost=0.0))] == ["Mana"]
    # and 19147's CI + The Covenant (per-use costs 0, as PoB read it) is still caught
    assert [p for p, _ in ob.unpayable_per_second(dict(COVENANT_CI, LifeCost=0.0, ManaCost=0.0))] == ["Life"]
