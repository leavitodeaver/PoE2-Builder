"""MECHR24 row 4: Coursing Energy on the side skills' Lightning hits (mechr1.coursing_energy_others; an UNDERCOUNT)."""
from builder.search import mechr1

LINE = "Lightning Damage from Hits against Enemies on Shocked Ground Contributes to Electrocution Buildup"
SIDE = {"name": "Spark", "triggered": True, "speed": 2.0, "ElectrocuteFromLightning": 5.0}


def test_side_lightning_adds_at_the_ground_share():
    out = mechr1.coursing_energy_others([LINE], {"Electrocute": 0.1, "how": "x"}, {1: {"name": "Main"}, 2: dict(SIDE)},
                                        1, (0.5, "ground"))
    assert abs(out["Electrocute"] - (0.1 + 2.0 * 0.05 * 0.5)) < 1e-9
    assert "Spark" in out["how"] and out["how"].startswith("x")


def test_nothing_without_line_ground_or_where_pob_counts_it():
    rows = {1: {"name": "Main"}, 2: dict(SIDE)}
    base = {"Electrocute": 0.1}
    assert mechr1.coursing_energy_others([], base, rows, 1, (0.5, "")) is base
    assert mechr1.coursing_energy_others([LINE], base, rows, 1, (0.0, "")) is base
    assert mechr1.coursing_energy_others([LINE], base, rows, 1, None) is base
    already = {1: {}, 2: dict(SIDE, ElectrocuteLightningMax=12.0)}
    assert mechr1.coursing_energy_others([LINE], base, already, 1, (0.5, ""))["Electrocute"] == 0.1
    main_only = {2: dict(SIDE)}
    assert mechr1.coursing_energy_others([LINE], base, main_only, 2, (0.5, ""))["Electrocute"] == 0.1


def test_target_wording_and_no_uses():
    rows = {2: dict(SIDE, triggered=False, speed=1.0)}  # no cooldown, duration or press: 0 uses
    out = mechr1.coursing_energy_others([LINE.replace("Enemies", "Targets")], {}, rows, 1, (1.0, ""))
    assert not out.get("Electrocute")
    out = mechr1.coursing_energy_others([LINE.replace("Enemies", "Targets")], {}, {2: dict(SIDE)}, 1, (1.0, ""))
    assert abs(out["Electrocute"] - 0.1) < 1e-9
