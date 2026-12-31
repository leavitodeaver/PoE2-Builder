"""(OLD1, U483) What a raised shield Blocks: every Blockable hit, none Evaded, no red-flash one; the same for its four readers."""
import pytest

from builder.search import boss_hits, conditions

BOSS = {"_raised_share": 1.0, "EvadeChance": 60.0, "EffectiveBlockChance": 30.0}


@pytest.fixture
def flash(monkeypatch):
    """A boss with 20% red-flash hits (no Evade, no Block) and 10% that can be Evaded alone, a hit each 2 s."""
    monkeypatch.setattr(boss_hits, "shares", lambda stats: (0.2, 0.1))
    monkeypatch.setattr(conditions.bosses, "benefit_skill_time", lambda stats, stand=True: 2.0)


def test_a_raised_shield_blocks_what_can_be_blocked(flash, monkeypatch):
    assert boss_hits.raised_share(BOSS, 0.123) == pytest.approx(0.7)
    monkeypatch.setattr(boss_hits, "RAISED_BLOCKS", False)
    assert boss_hits.raised_share(BOSS, 0.123) == 0.123  # (the switch: what the caller counted before)


def test_blocked_recently_with_the_shield_up_loses_nothing_to_evasion(flash):
    assert conditions.active_blocked_recently_share(BOSS) == pytest.approx(1 - 0.3 ** 2)
    assert conditions.active_blocked_recently_share({**BOSS, "EvadeChance": 0.0}) == pytest.approx(1 - 0.3 ** 2)


def test_magma_barrier_and_dazing_blocks_get_no_red_flash_hit(flash):
    rate, how = conditions.magma_barrier_rate(BOSS, 0.5)
    assert "70% of them that can be Blocked" in how
    assert 1 / rate - 1 / (0.5 * 0.7) == pytest.approx(1 / conditions.magma_barrier_rate(BOSS, 1e9)[0], abs=1e-6)
    line = "100% chance to Daze Enemies whose Hits you Block with a raised Shield"
    found = conditions.dazing_blocks([line], BOSS)
    assert found[0][1][1] == pytest.approx(0.7 / 2)
