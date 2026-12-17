"""(MECHR23 turn 2 row 5) Readers widened to 1.0's rewordings (stat_descriptions 0.5 vendor vs the 1.0 overlay,
scratch/mechr23/wording_sweep.py): each reads the 0.5 and the 1.0 text of the same stat alike."""
import pytest

from builder.search import boss_hits, conditions, flasks, models, recovery

CASES = [
    (models.SHIELD_LIGHTNING, "10% of Physical Damage taken as Lightning while your Shield is raised",
     "10% of Physical damage taken as Lightning damage while Blocking"),
    (recovery.RAISED_BLOCK_TAKEN, "You take 10% of damage from Blocked Hits with a raised Shield",
     "You take 10% of damage from Blocked Hits while Blocking"),
    (models.RAISED_BLIND, "Blind Enemies 3 metres in front of you every 0.25 seconds while your Shield is raised",
     "Blind enemies 3 metres in front of you every 0.25 seconds while Blocking"),
    (recovery.RAISED_DOUBLE, "Double Stun Threshold while Shield is Raised", "Stun Threshold is Doubled while Blocking"),
    (flasks.ES_START_REFORM, "Your Energy Shield Recharge starts when your Minions are Reformed",
     "Your Energy Shield Recharge starts when your Minions are Revived by the timer"),
    (conditions.MINION_DIES, "10% increased Spell Damage if one of your Minions has died Recently",
     "10% increased Spell Damage if a Minion has been killed Recently"),
    (conditions.MINION_DIES, "Regenerate 10% of maximum Life per second if a Minion has Died Recently",
     "Regenerate 10% of maximum Life per second if a Minion has been killed Recently"),
    (boss_hits.REMOVE_BLEED_ON_FLASK, "Remove Bleeding when you use a Life Flask",
     "Remove Bleeding on you when you use a Life Flask"),
    (models.CURSE_REMOVE_FLASK, "Remove a Curse when you use a Mana Flask", "Remove a Curse on you when you use a Mana Flask"),
]


@pytest.mark.parametrize("pattern,old,new", CASES)
def test_reads_both_wordings_alike(pattern, old, new):
    a, b = pattern.search(old), pattern.search(new)
    assert a and b
    assert a.groups() == b.groups()


def test_raised_blind_not_any_blocking():
    assert not models.RAISED_BLIND.search("Blind enemies when you Block")
