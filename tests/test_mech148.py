"""R10 MECH148 (MECH-A lane, the pre-1.0 mechanics push)."""
import pytest

from builder.search import conditions


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


CRY = {"speed": 0.334, "castRate": 1 / 1.547, "warcry": True}


def test_854_a_warcrys_use_rate_is_its_cast_plus_its_cooldown(rules10):
    # 1.0.0 line 854: the cooldown starts when the cry's effect begins: one each 1.547 + 2 s, not each max(1.547, 2).
    row = {**CRY, "cooldown": 2.0}
    assert conditions.cooldown_cycle_10(row) == pytest.approx(3.547)
    assert conditions.use_ceiling(row) == pytest.approx(1 / 3.547)
    each, why, _ = conditions.skill_use_rate(row)
    assert each == pytest.approx(1 / 3.547) and "starts when the cry does" in why
    assert conditions.use_ceiling({**CRY, "cooldown": 4.0}) == pytest.approx(1 / 5.547)  # (below PoB's 0.334 now)
    # Not a cry (MECHBB3's PoB-side line carries those), or more than one stored use: PoB's cooldown.
    assert conditions.cooldown_cycle_10({**row, "warcry": None}) == 2.0
    assert conditions.cooldown_cycle_10({**row, "storedUses": 2}) == 2.0
    assert conditions.cooldown_cycle_10(CRY) == 0.0  # (no cooldown)


def test_854_warcries_05(rules05):
    row = {**CRY, "cooldown": 2.0}
    assert conditions.cooldown_cycle_10(row) == 2.0
    assert conditions.skill_use_rate(row)[0] == pytest.approx(0.5)


def test_854_flame_breaths_cooldown_starts_with_the_breath(rules10):
    # 10 s cooldown, 4 s free window, 4 attack times of wind-up at 2 a second = 2 s: 2 + max(10, 4) = 12 s (0.5: 10 s).
    channel, gap, how = conditions.flame_breath_cycle(4.0, 10.0, 2.0, None)
    assert channel == 4.0 and gap == pytest.approx(8.0) and "RE-CHECK" in how
    # A cooldown shorter than the channel: wind-up + channel (as 0.5).
    channel, gap, _ = conditions.flame_breath_cycle(4.0, 2.0, 2.0, None)
    assert channel == 4.0 and gap == pytest.approx(2.0)


def test_854_flame_breath_05(rules05):
    channel, gap, _ = conditions.flame_breath_cycle(4.0, 10.0, 2.0, None)
    assert channel == 4.0 and gap == pytest.approx(6.0)
