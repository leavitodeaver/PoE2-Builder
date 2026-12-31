"""(OLD1, U448) Dustbloom under the 1.0 rules: the stacks of Fragile Regrowth that a hit takes give Life and Mana back."""
import math

import pytest

from builder.search import recovery

WORN = ["Maximum 10 Fragile Regrowth", "Gain 1 Fragile Regrowth each second"]


def read(landed, texts=WORN, **more):
    income = recovery.Income()
    recovery.hit_income(income, {"Life": 2000.0, "Mana": 1000.0}, texts, landed=landed, **more)
    return income.rates["LifeOnEventRecovery"], income.rates["ManaOnEventRecovery"], " ".join(income.parts)


def test_ten_quiet_seconds_and_a_hit_give_the_whole_pool_back():
    """A hit each 1,000 s finds all ten stacks: 100% of the pool, each time."""
    one, beside, lost = recovery.fragile_recovery(1.0, 10.0, 0.001)
    assert lost == pytest.approx(10.0, rel=0.01) and one == pytest.approx(0.001, rel=0.01) and beside == pytest.approx(0.001, rel=0.01)


def test_one_recovery_at_a_time_is_the_lower_reading():
    one, beside, lost = recovery.fragile_recovery(1.0, 10.0, 1.0)
    assert lost == pytest.approx(1 - math.exp(-10)) and beside == pytest.approx(0.1, rel=0.001)
    assert one == pytest.approx(0.1 * (1 - math.exp(-4)) / 4, rel=0.001)  # (each runs a second or so of its four)


def test_life_and_mana_come_back_at_the_boss_s_own_hits(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    share = recovery.fragile_recovery(1.0, 10.0, 0.5)[0]
    life, mana, how = read(0.5)
    assert life == pytest.approx(2000 * share) and mana == pytest.approx(1000 * share) and "UNVERIFIED" in how
    assert read(0.5, recoup_mods={"Life": 1.5, "Mana": 1.0})[0] == pytest.approx(3000 * share)
    assert read(0.0)[0] == 0.0 and read(0.5, ["Maximum 10 Fragile Regrowth"])[0] == 0.0


def test_the_old_item_gives_none(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert read(0.5)[0] == 0.0


def test_the_line_opens_the_reader():
    assert any(p.match("Gain 1 Fragile Regrowth each second") for p in recovery.HIT_LINES)
