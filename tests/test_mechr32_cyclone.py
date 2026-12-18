"""MECHR32: 1.0's Cyclone / Arctic Cyclone take an Elemental Ground's element (conditions.CYCLONES). Pure tests."""
from __future__ import annotations


def test_cyclones_take_a_grounds_element_under_1_0(monkeypatch):
    """(MECHR32, REL9's note) 1.0's Cyclone / Arctic Cyclone read Twister's boxes at their own ground shares."""
    from builder.search import conditions

    monkeypatch.setenv("POE2_RULES", "1.0")
    assert conditions.element_gain_var("Cyclone") == "twister" == conditions.element_gain_var("Arctic Cyclone")
    shares = conditions.element_gain_shares("Cyclone", {"_chilled_ground": (0.5, "a Chilled Ground at the boss")}, [])
    assert shares["Cold"][0] == 0.5 and shares["Fire"][0] == 0.0
    stats = {"_main_skill": "Cyclone", "_element_gain": shares}
    on, how, up = conditions._element_gain("twister", "Cold")([], stats)
    assert on and up == 0.5 and "Cyclone gaining Cold 50%" in how
    off = conditions._element_gain("eyeOfWinter", "Cold")([], stats)[0]
    assert not off
    monkeypatch.setenv("POE2_RULES", "0.5")  # (PoB's 0.5 Cyclone has no such stat)
    assert conditions.element_gain_var("Cyclone") is None
    assert not conditions._element_gain("twister", "Cold")([], stats)[0]
    assert conditions.element_gain_var("Twister") == "twister"
