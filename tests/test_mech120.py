"""MECH120: a main skill hitting with both weapons lands two hits a use (conditions.dual_wield_hits_per_use; R71-10 group
A). Pure tests; the bridge flag through a real engine is tests/test_engine_mech120.py."""
import pytest

from builder.search import conditions as c

SHOCK = {"Speed": 1.0, "HitChance": 100, "ShockChancePerHit": 20.0, "ShockDuration": 4.0}


def test_both_weapons_double_the_hits_a_use():
    assert c.dual_wield_hits_per_use({"DualWieldDoubleHits": True}, None) == pytest.approx(2.0)
    assert c.dual_wield_hits_per_use({"DualWieldDoubleHits": True}, 0.5) == pytest.approx(1.0)  # (an earlier model's cut)


def test_one_hit_a_use_otherwise():
    assert c.dual_wield_hits_per_use({"DualWieldDoubleHits": False}, None) is None
    assert c.dual_wield_hits_per_use({}, 1.6) == pytest.approx(1.6)
    assert c.dual_wield_hits_per_use({"DualWieldDoubleHits": 1}, None) is None  # (only PoB's boolean counts)


def test_the_second_hit_raises_the_use_chance_to_shock():
    one = c.ailment_uptime({**SHOCK, "_hits_per_use": None}, "Shock")
    two = c.ailment_uptime({**SHOCK, "_hits_per_use": c.dual_wield_hits_per_use({"DualWieldDoubleHits": True}, None)},
                           "Shock")
    # the use's chance 1 - 0.8^2 = 36%, not 20%: more of the fight Shocked, never past 100%
    assert one < two <= 1.0
    assert two == pytest.approx(c.ailment_uptime({**SHOCK, "ShockChancePerHit": 36.0}, "Shock"))


def test_shock_share_keeps_the_hits_that_land_together():
    """at_main_share clears _hits_per_use, so shock_share's raise never reached ailment_uptime before MECH120."""
    one = c.shock_share({**SHOCK, "_hits_per_use": None})
    two = c.shock_share({**SHOCK, "_hits_per_use": 2.0})
    assert one == pytest.approx(c.ailment_uptime({**SHOCK, "_hits_per_use": None}, "Shock"))
    assert two == pytest.approx(c.ailment_uptime({**SHOCK, "_hits_per_use": 2.0}, "Shock")) and two > one


def test_shock_share_cuts_a_per_use_cut_once():
    cut = c.shock_share({**SHOCK, "_hits_per_use": 0.5})
    assert cut == pytest.approx(c.ailment_uptime({**SHOCK, "_hits_per_use": 0.5}, "Shock"))
    assert cut == pytest.approx(c.ailment_uptime({**SHOCK, "Speed": 0.5}, "Shock"))


def test_chill_share_keeps_the_hits_that_land_together():
    chill = {"Speed": 1.0, "HitChance": 100, "ChillChanceOnHit": 20.0, "ChillDuration": 2.0}
    one = c.chill_share({**chill, "_hits_per_use": None})
    two = c.chill_share({**chill, "_hits_per_use": 2.0})
    assert two == pytest.approx(c.chill_share({**chill, "ChillChanceOnHit": 36.0})) and two > one


def test_evidence_reads_the_flag():
    assert "DualWieldDoubleHits" in c.EVIDENCE_FIELDS
