"""MECHR25 row 2 (RESEARCH124 U4): Viper Strike's Virulent Burst only on a dash or an Ambush-Empowered attack."""
from builder.search import mechr1


def test_virulent_burst_melee_no_ambush_is_zero():
    note = mechr1.virulent_burst_note(1.5, 0.0, 5, 2.0, 2.0)
    assert note["full_dps"] == {"Virulent Burst": 0.0}


def test_virulent_burst_from_ambushes_and_dash():
    note = mechr1.virulent_burst_note(1.5, 0.1, 5, 2.0, 2.0)  # (0.1 Ambushes/s x 5 over 1.5 uses/s)
    assert abs(note["full_dps"]["Virulent Burst"] - 0.5 / 1.5) < 1e-9
    assert mechr1.virulent_burst_note(1.5, 1.0, 5, 2.0, 2.0)["full_dps"]["Virulent Burst"] == 1.0  # (capped)
    assert mechr1.virulent_burst_note(1.5, 0.0, 5, 5.0, 2.0)["full_dps"]["Virulent Burst"] == 1.0  # (a dash every use)
    assert mechr1.virulent_burst_note(1.5, 0.0, 5, 8.0, 2.0)["full_dps"]["Virulent Burst"] == 0.0  # (beyond 6.8 m)
    assert [mechr1.viper_empowered(x) for x in (1, 19, 20, 30)] == [3.0, 3.0, 5.0, 6.0]
