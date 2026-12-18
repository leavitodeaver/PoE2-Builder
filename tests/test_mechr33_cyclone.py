"""MECHR33: 1.0's Cyclones put a ring-boosted Shocked Ground's Shock on the boss (conditions.whirlwind_shock), and Perfect
Squall / Gale read Twister's boxes as the main skill (conditions.GROUND_GAIN_10). Pure tests."""
from __future__ import annotations

from builder.search import conditions

RING = "Wind Skills which can be boosted by Elemental Ground Surfaces count as being boosted by Shocked Ground"


def test_a_ring_boosted_cyclone_shocks_the_boss_under_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    gains = conditions.element_gain_shares("Cyclone", {}, [RING])
    share, how = conditions.whirlwind_shock("Cyclone", [RING], gains)
    assert share == 1.0 and "Cyclone counts as boosted by Shocked Ground" in how
    assert conditions.whirlwind_shock("Arctic Cyclone", [RING], gains)[0] == 1.0
    # (its own ground at the boss: already the Shocked Ground share, nothing added without the ring)
    own = conditions.element_gain_shares("Cyclone", {"_shocked_ground": (0.4, "")}, [])
    assert conditions.whirlwind_shock("Cyclone", [], own) == (0.0, "")
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions.whirlwind_shock("Cyclone", [RING], gains) == (0.0, "")
    assert conditions.whirlwind_shock("Whirling Slash", [RING], gains)[0] == 1.0  # (MECH80's, both rules)


def test_perfect_squall_and_gale_read_the_twister_boxes_under_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    for skill in ("Perfect Squall", "Gale"):
        assert conditions.element_gain_var(skill) == "twister"
        shares = conditions.element_gain_shares(skill, {"_ignited_ground": (0.3, "an Ignited Ground at the boss")}, [])
        on, how, up = conditions._element_gain("twister", "Fire")([], {"_main_skill": skill, "_element_gain": shares})
        assert on and abs(up - 0.3) < 1e-9
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions.element_gain_var("Perfect Squall") is None
