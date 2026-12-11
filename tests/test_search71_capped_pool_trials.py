"""(SEARCH71; MECHD30) On a build whose main skill's use is cut to what its pools pay, an item paying a pool gets a real
trial in the what-if (Build._rescore_model_items): the lines it reads."""
from builder.search import state


def test_pool_lines():
    hit = ["+40 to maximum Mana", "Regenerate 12 Mana per second", "+80 to maximum Life", "+50 to maximum Energy Shield",
           "Skills cost 10% less", "8% reduced Mana Cost of Skills", "Leech 5% of Physical Attack Damage as Life"]
    miss = ["+20% to Fire Resistance", "+15 to Dexterity", "Adds 3 to 7 Physical Damage to Attacks", "Lifestealer's Grip"]
    assert all(state.POOL_LINE.search(t) for t in hit)
    assert not any(state.POOL_LINE.search(t) for t in miss)
    assert state.CAPPED_POOL_TRIALS is True
