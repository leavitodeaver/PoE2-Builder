"""MECHR23 row 2: Coursing Energy, Lightning Hits on a boss on Shocked Ground build Electrocute (PoB's own flag, scaled
by the ground share through LightningElectrocuteBuildup MORE)."""
from builder.search import mechr1

LINE = "Lightning Damage from Hits against enemies on Shocked Ground Contributes to Electrocution Buildup"


def _by_name(mods):
    return {m["name"]: m for m in mods}


def test_ground_share_scales_lightning_buildup():
    mods, notes = mechr1.coursing_energy_model([LINE], "Spark", (0.4, "Shocking Ground"), False, 50.0)
    got = _by_name(mods)
    assert got["LightningCanElectrocute"]["type"] == "FLAG"
    assert abs(got["LightningElectrocuteBuildup"]["value"] - (-60)) < 1e-6
    assert all(m.get("skill") == "Spark" for m in mods)  # (the main skill's only)
    assert notes[0]["entry"] == mechr1.COURSING_ENTRY and notes[0]["value"] == "40% of the fight"


def test_full_ground_no_more():
    mods, _ = mechr1.coursing_energy_model([LINE.replace("enemies", "Targets")], "Spark", (1.0, ""), False, 50.0)
    assert list(_by_name(mods)) == ["LightningCanElectrocute"]


def test_no_ground_no_lightning_already_or_no_line():
    for ground, already, light in (((0.0, ""), False, 50.0), (None, False, 50.0), ((0.5, ""), True, 50.0),
                                   ((0.5, ""), False, 0.0)):
        mods, notes = mechr1.coursing_energy_model([LINE], "Spark", ground, already, light)
        assert mods == [] and notes and notes[0]["entry"] == mechr1.COURSING_ENTRY
    assert mechr1.coursing_energy_model(["Something else"], "Spark", (0.5, ""), False, 50.0) == ([], [])
    assert mechr1.coursing_energy_model([LINE], None, (0.5, ""), False, 50.0) == ([], [])
