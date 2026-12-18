"""MECHR28 (POE2T32028): Coursing Energy read an Attack main's Lightning hit as 0 (PoB keeps it per hand)."""
from builder.search import mechr1


def test_top_or_hands():
    assert mechr1.top_or_hands({"LightningHitAverage": 50.0}, "LightningHitAverage") == 50.0
    assert mechr1.top_or_hands({"MainHand.LightningHitAverage": 40.0, "OffHand.LightningHitAverage": 20.0},
                               "LightningHitAverage") == 30.0
    assert mechr1.top_or_hands({"MainHand.LightningHitAverage": 40.0}, "LightningHitAverage") == 40.0
    assert mechr1.top_or_hands({}, "LightningHitAverage") == 0.0
