"""R10 GEMR15: Infernal Empowerment's Combust at the build's own Empowered kills (r10_gemr1's note; real PoB POE2T31293
scored it one a second on a lone boss, +25% Full DPS)."""
import pytest

from builder.search import r10_gemr1 as g


def test_infernal_empowerment_keep():
    # a lone boss: nothing but the boss dies, 0
    assert g.infernal_empowerment_keep(0.0, 0.0, 1.0, True)[0] == 0.0
    # not a Melee Attack main: nothing Empowered makes it, 0
    keep, why = g.infernal_empowerment_keep(0.02, 0.03, 0.5, False)
    assert keep == 0.0 and "Melee" in why
    # 0.02 adds/s die close to the boss, 40% of the main skill's uses Empowered: 0.008 of PoB's one a second
    keep, why = g.infernal_empowerment_keep(0.02, 0.0344, 0.4, True, "near", "cry")
    assert keep == pytest.approx(0.008)
    assert "0.008/s" in why and "(near)" in why and "(cry)" in why
    # the share is capped at all of them, the keep at PoB's own rate
    assert g.infernal_empowerment_keep(5.0, 5.0, 3.0, True)[0] == 1.0


def test_infernal_empowerment_child_id():
    # the support's granted child is named "Combust" like Infernal Cry's: only its id tells them apart
    from builder.search import models
    assert g.IE_COMBUST_ID == "TriggeredInfernalEmpowermentExplosionPlayer"
    assert models.SIDE_TRIGGERS["Combust"] == "Infernal Cry"
