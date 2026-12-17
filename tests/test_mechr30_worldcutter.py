"""MECHR30 row 4 (RESEARCH125 B4): Worldcutter's sandstorm stays where it forms: every hit lands, lengthened by Skill
Effect Duration (an UNDERCOUNT before: one hit a storm)."""
from builder.search import mechr1


def test_stationary_hits():
    assert mechr1.stationary_hits(1.2) == 8
    assert mechr1.stationary_hits(1.2, 1.5) == 12  # 1.8 s: 0 .. 1.65 s
    assert mechr1.stationary_hits(1.2, 0.1) == 1


def test_worldcutter_path_is_the_storm():
    hits, how = mechr1.disk_path_model("Worldcutter", [], 1.5)
    assert hits == {"Sand-Enhanced": 8} and "RESEARCH125" in how
    assert mechr1.disk_path_model("Worldcutter", [], 1.5, 1.5)[0] == {"Sand-Enhanced": 12}
    # moving disks keep their path model
    assert "Worldcutter" not in mechr1.DISK_PATH


def _sets():
    return [{"label": "Strike", "Speed": 1.0, "TotalDPS": 100.0},
            {"label": "Blood-Enhanced", "Speed": 1.0, "TotalDPS": 120.0},
            {"label": "Sand-Enhanced", "Speed": 1.0, "TotalDPS": 10.0}]


def test_headline_lands_every_storm_hit_row_one():
    shares = {"plain": 0.5, "sand": 0.5}
    one = mechr1.stance_variant_model("Worldcutter", "Strike", _sets(), shares)
    storm = mechr1.stance_variant_model("Worldcutter", "Strike", _sets(), shares,
                                        path=mechr1.disk_path_model("Worldcutter", [], 1.5, 1.5))
    more_one = one[0][0]["value"]
    more_storm = storm[0][0]["value"]
    # half the uses add the storm: 1 hit of 10 -> +5%; 12 hits -> +60%
    assert abs(more_one - 5.0) < 1e-6 and abs(more_storm - 60.0) < 1e-6
    assert "ONE hit a disk" in storm[1][0]["basis"]
