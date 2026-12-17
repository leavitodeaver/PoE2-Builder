"""GEMR17: Tasalio's Charge's Implosion / Explosion need a Frozen boss (models.ailment_set_model)."""
import pytest


# (GEMR17, POE2T31320) Tasalio's Charge: PoB calculated the Explosion alone (1,679) with no Freeze on the boss
TC_SETS = [{"label": "Dash", "TotalDPS": 186.5}, {"label": "Implosion", "TotalDPS": 177.5},
           {"label": "Explosion", "TotalDPS": 1679.3}]


def test_tasalios_charge_implosion_and_explosion_need_a_frozen_boss():
    from builder.search import models
    from builder.search.models import Skill
    tc = Skill(models.TASALIOS_CHARGE, 1)
    # no Freeze: the Dash alone, kept 10% under (steered off the unfed Explosion)
    mods, notes = models.ailment_set_model(tc, "Explosion", TC_SETS, {}, "test")
    more = [m["value"] for m in mods if m["name"] == "DPS"][0]
    assert 1 + more / 100 == pytest.approx(186.5 / 1679.3 * models.FIRESTORM_BOLTS_MARGIN, rel=1e-3)
    assert notes[0]["entry"] == models.AILMENT_SETS[models.TASALIOS_CHARGE] and "Without a Freeze: 186" in notes[0]["play"]
    # Frozen 30%: Dash + Explosion x 0.3 (the Implosion counted 0: poe2db gives it no damage; a row has it)
    mods, notes = models.ailment_set_model(tc, "Explosion", TC_SETS, {"Freeze": 0.3}, "test")
    more = [m["value"] for m in mods if m["name"] == "DPS"][0]
    assert 1 + more / 100 == pytest.approx((186.5 + 1679.3 * 0.3) / 1679.3, rel=1e-3)
    assert notes[0]["set_shares"] == {"Dash": 1.0, "Implosion": 0.0, "Explosion": 0.3}
    assert "row with it at PoB's 178: 744" in notes[0]["basis"]
    # the Dash scored with no Freeze: no change
    mods, _ = models.ailment_set_model(tc, "Dash", TC_SETS, {}, "test")
    assert mods == []
