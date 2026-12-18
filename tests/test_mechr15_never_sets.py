"""MECHR15: a conditional set with no source in the build is no choice (set_never), whichever set is scored: the chooser's
balanced value (boss + clear) otherwise kept such a set on its clear (POE2T31230, Ember Fusillade's Beam)."""
from builder.search import mechr1, models
from builder.search.models import Skill


def test_rend_lightning_charged_needs_its_buff():
    rend = Skill("Rend", 1, stat_set="Normal Strikes")
    sets = [{"label": "Normal Strikes", "TotalDPS": 74.6}, {"label": "Lightning-Charged", "TotalDPS": 79.7}]
    _, notes = models.rend_buff_model(rend, "Normal Strikes", sets, 0.0, 0.0, "none")
    assert notes[0]["set_never"] == ["Lightning-Charged"]
    _, notes = models.rend_buff_model(rend, "Normal Strikes", sets, 0.4, 0.5, "x")
    assert "set_never" not in notes[0]


def test_totem_eruption_needs_jagged_ground():
    sets = [{"label": "Slam", "TotalDPS": 12.2}, {"label": "Jagged Ground Eruption", "TotalDPS": 44.2}]
    _, notes = models.totem_slam_model("Shockwave Slam", "Slam", sets, 0.0, "none")
    assert notes[0]["set_never"] == ["Jagged Ground Eruption"]
    _, notes = models.totem_slam_model("Shockwave Slam", "Slam", sets, 0.5, "x")
    assert "set_never" not in notes[0]


def test_vs_frozen_needs_a_freeze():
    sets = [{"label": "Projectile", "TotalDPS": 3626.0, "Speed": 2.0}, {"label": "Vs Frozen", "TotalDPS": 4894.0, "Speed": 2.0}]
    _, notes = mechr1.vs_frozen_model("Fragmentation Rounds", "Projectile", sets, 0.0, 2.0)
    assert notes[0]["set_never"] == ["Vs Frozen"]
    _, notes = mechr1.vs_frozen_model("Fragmentation Rounds", "Projectile", sets, 0.5, 2.0)
    assert "set_never" not in notes[0]


def test_molten_effusion_needs_an_ignited_boss():
    assert mechr1.effusion_note(0.0, "")["full_dps"] == {"Molten Effusion": 0.0}
    assert mechr1.effusion_note(0.4, "x")["full_dps"] == {"Molten Effusion": 0.4}
    assert mechr1.effusion_note(1.7, "x")["full_dps"] == {"Molten Effusion": 1.0}
