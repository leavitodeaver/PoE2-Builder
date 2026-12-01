"""MECHC81 (MECH123's find): Trinity reads an Attack's per-type hit averages from its hands (models.typed_averages),
since PoB leaves an Attack's top-level averages empty."""
from builder.search.conditions import highest_element_shares


def test_an_attack_reads_its_hands():
    attack = {"MainHand.ColdHitAverage": 40.0, "MainHand.FireHitAverage": 10.0,
              "OffHand.ColdHitAverage": 30.0, "OffHand.LightningHitAverage": 50.0}
    shares = highest_element_shares([attack])
    assert shares["Cold"] == 1.0  # (Cold 35 on average across the hands, Lightning 25, Fire 5)


def test_a_spell_keeps_its_top_level():
    assert highest_element_shares([{"FireHitAverage": 5, "LightningHitAverage": 90}])["Lightning"] == 1.0
    assert highest_element_shares([{}]) == {"Fire": 0.0, "Cold": 0.0, "Lightning": 0.0}
