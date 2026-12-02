"""MECHB92: the Skeletal Clerics' Heal at their cast speed, with R83-5's two rows (pure tests)."""
import pytest

from builder.search import models
from builder.search.models import Skill


def test_the_heal_share_reads_the_cast_speed_and_the_rows():
    free = 1 - 1.2 / 5
    assert models.cleric_heal_share(1, 8, True) == pytest.approx(free * 4 / 8)
    assert models.cleric_heal_share(1, 8, True, speed=1.5) == pytest.approx(free * 6 / 8)  # (faster casts cover more)
    assert models.cleric_heal_share(1, 8, True, mode=models.CLERIC_ONE) == pytest.approx(free * 1 / 8)
    # (one Heal a minion at most in the headline; the "add up" row has no cap)
    assert models.cleric_heal_share(4, 2, False) == 1.0
    assert models.cleric_heal_share(4, 2, False, mode=models.CLERIC_STACK) == pytest.approx(8.0)
    assert models.cleric_heal_share(0, 5, False, mode=models.CLERIC_STACK) == 0.0


def test_the_heal_rates_read_the_clerics_cast_speed():
    sniper = Skill("Skeletal Sniper Minion", group=1, summon={"limit": 6, "persistent": True, "skeleton": True})
    cleric = Skill("Skeletal Cleric Minion", group=2, summon={"limit": 1, "persistent": True, "skeleton": True})
    each = 136534 / 60
    base = models.minion_heal_rates([sniper, cleric], {cleric.name: {"minionLevel": 79.0}}, [])
    fast = models.minion_heal_rates([sniper, cleric], {cleric.name: {"minionLevel": 79.0, "minionCastSpeed": 1.5}}, [])
    assert base[sniper.name][0] == pytest.approx(0.76 * 4 / 6 * each)
    assert fast[sniper.name][0] == pytest.approx(min(1.0, 0.76 * 6 / 6) * each)
    one = models.minion_heal_rates([sniper, cleric], {cleric.name: {"minionLevel": 79.0}}, [], mode=models.CLERIC_ONE)
    assert one[sniper.name][0] == pytest.approx(0.76 / 6 * each)
    assert "one minion a Cleric at a time" in one[sniper.name][1]
    assert models.MINION_CATCH_WORDS[models.CLERIC_STACK] and models.MINION_CATCH_WORDS[models.CLERIC_ONE]
