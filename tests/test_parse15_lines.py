"""PARSE15: the 1.0 item lines lane (successor of PARSE14)."""
import pytest
from builder.search import models

CHILL = ["Enemies Chilled by your Hits can be Shattered as though Frozen"]


# --- A67-412: a Cold-can't-Chill flag sends the Chilled-Shatter rule back to PoB's own chance --------------------------
def test_shatter_chill_respects_cold_cannot_chill():
    # (the bridge's ChillHitDamage is 0 when ColdCannotChill / CannotChill is set: Cold Ignites instead)
    flagged = {"ChillChanceOnHit": 0, "ColdHitAverage": 120, "ChillHitDamage": 0, "ChillCritDamage": 0}
    assert models.shatter_kill_chance(CHILL, flagged) == 0.0
    assert abs(models.shatter_kill_chance(CHILL, {**flagged, "ChillChanceOnHit": 30}) - 0.3) < 1e-9
    # (Chill-able damage: Cold without a flag, or another type with CanChill; a critical hit's alone counts)
    assert models.shatter_kill_chance(CHILL, {**flagged, "ChillHitDamage": 80}) == 1.0
    assert models.shatter_kill_chance(CHILL, {**flagged, "ChillCritDamage": 200}) == 1.0
    assert models.shatter_kill_chance(CHILL, {"ChillChanceOnHit": 0, "ColdHitAverage": 0, "ChillHitDamage": 50}) == 1.0
    # (an old caller without the bridge's fields: the Cold hit as before)
    assert models.shatter_kill_chance(CHILL, {"ChillChanceOnHit": 0, "ColdHitAverage": 120}) == 1.0
    assert "ChillHitDamage" in models.SHATTER_FIELDS and "ChillCritDamage" in models.SHATTER_FIELDS


# --- Domhan's "Opening Blow Threshold" widens the boss's Opening Blow window (MECHR19) ----------------------------------
def test_opening_blow_threshold_widens_the_window():
    from builder.search import conditions as c
    assert c.opening_blow_top([]) == (0.05, "")
    top, how = c.opening_blow_top(["50% increased Opening Blow Threshold"])
    assert top == pytest.approx(0.075) and "+50%" in how
    assert c.opening_blow_top(["50% increased Opening Blow Threshold", "20% reduced Opening Blow Threshold"])[0] \
        == pytest.approx(0.065)
    assert c.opening_blow_top(["200% reduced Opening Blow Threshold"])[0] == 0.0
    # (the window: no shield, the box doubling the DPS: the top 7.5% at half the time per Life)
    assert c.opening_blow_share(0.0, 1.0, top) == pytest.approx(0.075)
    assert c.opening_blow_share(0.0, 0.5, top) > c.opening_blow_share(0.0, 0.5)
    # (the line alone names Opening Blows, so the window is read for it)
    assert c.OPENING_BLOW_TEXT.search("50% increased Opening Blow Threshold")
