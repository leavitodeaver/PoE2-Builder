"""PARSE15: the 1.0 item lines lane (successor of PARSE14)."""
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
