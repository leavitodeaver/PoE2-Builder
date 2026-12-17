"""MECHR27 item 1: a SIDE skill scored on a stance-only set (Worldcutter's Blood-Enhanced, Blade Plunge's Blood
Ground, ...) is weighed by its share of uses in that stance (mechr1.side_stance_groups / side_stance_more)."""
import pytest

from builder.search import mechr1


def _group(index, name, labels, at, enabled=True):
    return {"index": index, "enabled": enabled, "mainActiveSkill": 1,
            "skills": [{"name": name, "statSets": labels, "statSet": at}]}


def test_side_stance_groups_picks_stance_only_scored_sets():
    groups = [_group(1, "Worldcutter", ["Strike", "Blood-Enhanced", "Sand-Enhanced"], 2),  # (the main: left out)
              _group(2, "Worldcutter", ["Strike", "Blood-Enhanced", "Sand-Enhanced"], 3),
              _group(3, "Blade Plunge", ["Plunge", "Blood Ground"], 2),
              _group(4, "Worldcutter", ["Strike", "Blood-Enhanced"], 1),  # (plain set: left out)
              _group(5, "Blade Plunge", ["Plunge", "Blood Ground"], 2, enabled=False),
              _group(6, "Blade Plunge", ["Plunge", "Blood Ground"], 2)]  # (a name copy: left out)
    got = mechr1.side_stance_groups(groups, 1, {6})
    assert got == [(2, "Worldcutter", "Sand-Enhanced", ("sand", "both"), 1),
                   (3, "Blade Plunge", "Blood Ground", ("blood", "both"), 1)]


def test_side_stance_more_weighs_hits_by_share_and_the_ground_by_its_uptime():
    # (POE2T32019's shape: the Blood-Enhanced set = the Strike's hit + a Blood Ground DoT PoB's DPS MORE doesn't scale)
    sets = [{"label": "Strike", "Speed": 0.75, "TotalDPS": 64.5, "TotalDot": 0.0},
            {"label": "Blood-Enhanced", "Speed": 0.75, "TotalDPS": 64.5, "TotalDot": 126.0, "Duration": 8.0},
            {"label": "Sand-Enhanced", "Speed": 0.75, "TotalDPS": 7.0}]
    mods, note = mechr1.side_stance_more("Worldcutter", "Blood-Enhanced", sets, 0.0, 0.3, "test")
    assert [(m["name"], m["value"]) for m in mods] == [("Damage", -100.0)]  # (hits equal; no stance use: no ground)
    assert note and note["entry"] == mechr1.SIDE_STANCE_ENTRY
    mods, _ = mechr1.side_stance_more("Worldcutter", "Blood-Enhanced", sets, 0.25, 0.3)
    up = min(1.0, 0.25 * 0.3 * 8.0)  # (0.6 of the fight)
    assert [m["name"] for m in mods] == ["Damage"] and mods[0]["value"] == pytest.approx(100 * (up - 1))
    assert mechr1.side_stance_more("Worldcutter", "Blood-Enhanced", sets, 1.0, 0.3) == ([], None)  # (always up)
    # an ADDED stance set (MECHR28: PoB's Sand-Enhanced is the wall alone): a stance use = the Strike + the wall
    # (MECHR30: the wall stays where it forms, 8 hits over its 1.2 s; the one-hit reading in the note)
    mods, _ = mechr1.side_stance_more("Worldcutter", "Sand-Enhanced", sets, 0.5, 0.3)
    assert [(m["name"], m["value"]) for m in mods] == [
        ("DPS", pytest.approx(100 * ((0.5 * (64.5 + 8 * 7) + 0.5 * 64.5) / 7 - 1), abs=0.06))]


def test_side_plunge_plain_falls_back_to_its_first_non_stance_set():
    sets = [{"label": "Plunge", "Speed": 1.0, "TotalDPS": 50.0},
            {"label": "Blood Ground", "Speed": 1.0, "TotalDPS": 0.0, "TotalDot": 200.0}]
    mods, _ = mechr1.side_stance_more("Blade Plunge", "Blood Ground", sets, 0.5)  # (no duration: the share)
    assert [(m["name"], m["value"]) for m in mods] == [("Damage", pytest.approx(-50.0))]
