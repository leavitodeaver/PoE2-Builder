"""MECHR35 (row 2, MECHR34's named UNDERCOUNT): Sand Disks a SIDE skill makes inflict Wind Blades under "Hits from your Sand
Disks inflict N Wind Blade", at the disks the Eroding Sands reading already gives a side skill."""
import pytest

from builder.search import mechr1

SETS = [{"label": "Sand Disks", "CritChance": 0.0, "PhysicalHitAverage": 100.0, "PhysicalCritAverage": 200.0},
        {"label": "Plain", "CritChance": 0.0, "PhysicalHitAverage": 50.0, "PhysicalCritAverage": 100.0}]


def test_sand_scour_side_disks_at_the_frenzy_reaching_it():
    got = mechr1.side_disk_blade_sources([("Sand Scour", 2.0, SETS)], None, {"Sand Scour": (0.5, "test")}, [], 10.0)
    # 3 disks a Frenzy use x min(2 uses, 0.5 Frenzy) = 1.5 disks a second, each at its path's hits on the boss
    n = next(iter(mechr1.disk_path_model("Sand Scour", [], 10.0)[0].values()), 1)
    assert len(got) == 1 and got[0][0] == pytest.approx(1.5 * n) and got[0][1] == pytest.approx(100.0)


def test_stance_side_skills_share_the_entries_the_main_leaves_in_order():
    sides = [("Sword Slash", 1.0, SETS), ("Perforate", 1.0, SETS)]
    got = mechr1.side_disk_blade_sources(sides, (1.5, "left"), {}, [], 10.0)
    # the first takes 1.0 of the 1.5 entries a second (1 disk each), the second the 0.5 left; each disk at its path's hits
    hits = [next(iter(mechr1.disk_path_model(n, [], 10.0)[0].values()), 1) for n in ("Sword Slash", "Perforate")]
    assert [round(g[0], 6) for g in got] == [1.0 * hits[0], 0.5 * hits[1]]


def test_no_entries_no_frenzy_or_no_disk_set_reads_nothing():
    assert mechr1.side_disk_blade_sources([("Sword Slash", 1.0, SETS)], (0.0, ""), {}, [], 10.0) == []
    assert mechr1.side_disk_blade_sources([("Sand Scour", 1.0, SETS)], None, {}, [], 10.0) == []
    assert mechr1.side_disk_blade_sources([("Sand Scour", 1.0, SETS[1:])], None, {"Sand Scour": (1.0, "")}, [],
                                          10.0) == []
    assert mechr1.side_disk_blade_sources([("Fireball", 1.0, SETS)], (5.0, ""), {}, [], 10.0) == []


def test_side_disks_join_the_main_stream():
    row = {"AverageHit": 1000.0, "TotalDPS": 2000.0, "CritChance": 0.0, "PhysicalHitAverage": 400.0,
           "PhysicalCritAverage": 800.0}
    texts = ["Hits from your Sand Disks inflict 1 Wind Blade"]
    disks = mechr1.side_disk_blade_sources([("Sand Scour", 2.0, SETS)], None, {"Sand Scour": (0.5, "")}, [], 10.0)
    without = mechr1.wind_blade_model("Boneshatter", True, 1.0, texts, row)
    with_side = mechr1.wind_blade_model("Boneshatter", True, 1.0, texts, row, disks=disks)
    assert without[1] and with_side[1]
    assert with_side[1][0].get("inflicted") > without[1][0].get("inflicted")
