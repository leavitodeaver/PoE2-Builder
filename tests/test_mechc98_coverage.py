"""MECHC98: Navira's Embrace as a play row (recovery.navira_embrace_row). Pure: no PoB."""
from builder.search import recovery

LINE = "Grants Skill: Navira, the Last Mirage"


def test_bubble_duration_rises_with_the_djinn_level():
    assert recovery.navira_embrace_seconds(1) == 5.0
    assert recovery.navira_embrace_seconds(100) == 15.0
    # poe2db's 11.77 s is the per-level part added at actor level ~68
    assert abs(recovery.navira_embrace_seconds(68) - 11.77) < 0.01


def test_row_only_with_the_grant_line():
    assert recovery.navira_embrace_row(["Grants Skill: Navira's Well"], 1000, 90, 6.0) is None


def test_ranged_boss_outside_the_bubble():
    row = recovery.navira_embrace_row([LINE], 2000, 90, 6.0)
    assert row["entry"] == recovery.NAVIRA_EMBRACE_ENTRY
    assert "absorbs 70% of each boss hit until 1,200 damage" in row["value"]
    assert "13.99 s every 15 s" in row["value"] and "93%" in row["value"]
    assert "not in the defences" in row["label"] and row["play"]


def test_melee_boss_inside_the_bubble_gets_nothing():
    row = recovery.navira_embrace_row([LINE], 2000, 90, 1.5)
    assert row["value"].startswith("0:") and row["play"] == ""
