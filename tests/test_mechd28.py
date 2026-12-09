"""MECHD28 (9 Dec): RESEARCH102's answers applied."""
import pytest

from builder.search import models


def test_a_command_press_goes_to_a_ready_minion_of_the_kind():
    """R102-8: k minions of a kind each on its own cooldown: presses a second = min(k / period, 1 / the player's Command
    use time); one minion, or POE2_COMMAND_SEVERAL=0's row, one a cooldown; the player's time on all Commands held to
    100% (only the extra presses scaled)."""
    one = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 1, "persistent": True})
    four = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 4, "persistent": True})
    assert models.command_uses([one])[0] == pytest.approx(1 / 8)
    uses, parts = models.command_uses([four])
    assert uses == pytest.approx(4 / 8) and "R102-8" in parts[0]
    assert models.command_rate(four, models.SKELETAL_BRUTE, 8.0, 1.0, several=False)[0] == pytest.approx(1 / 8)
    # (the player's 1 s Command caps it: 12 Brutes on 8 s would be 1.5 presses a second)
    twelve = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 12, "persistent": True})
    assert models.command_uses([twelve])[0] == pytest.approx(1.0)
    # (two kinds over 100% of the player's time: base presses 1/8 x 1 + 1/5 x 2 = 0.525 s a second kept, the rest
    # scaled so the total is 1)
    mages = models.Skill("Skeletal Storm Mage Minion", group=4, summon={"limit": 3, "persistent": True})
    uses, parts = models.command_uses([twelve, mages])
    brute_one, mage_one = 1 / 8, 1 / models.DEATH_STORM_COOLDOWN
    brute_k, mage_k = 1.0, min(3 * mage_one, 1 / 2.0)
    base = brute_one * 1.0 + mage_one * 2.0
    fit = (1 - base) / (brute_k * 1.0 + mage_k * 2.0 - base)
    assert uses == pytest.approx(brute_one + (brute_k - brute_one) * fit + mage_one + (mage_k - mage_one) * fit)
    assert "scaled to" in parts[0]
    # (a chosen press rate keeps command_every's)
    chosen = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 4, "persistent": True, "pressRate": 0.1})
    assert models.command_uses([chosen])[0] == pytest.approx(0.1)
