"""MECHR28 rows 1-2: side groups on stance-only sets share the stance entries left (take_stance_share), and a set
whose DoT stacks (DotCanStack) is weighed per use with its hits, not cut twice (AUDIT104 A67-433)."""
import pytest

from builder.search import mechr1


def test_side_groups_share_the_entries_left_in_turn():
    left = {"blood": 0.3, "sand": 0.1}
    assert mechr1.take_stance_share(left, "blood", 0.2) == pytest.approx(1.0)  # (takes 0.2 of 0.3)
    assert left["blood"] == pytest.approx(0.1)
    assert mechr1.take_stance_share(left, "blood", 0.4) == pytest.approx(0.25)  # (before: 0.75, the whole 0.3)
    assert left["blood"] == pytest.approx(0.0)
    assert mechr1.take_stance_share(left, "blood", 0.5) == 0.0
    assert mechr1.take_stance_share(left, "sand", 0.0) == 0.0 and left["sand"] == pytest.approx(0.1)


def test_stacking_dot_set_is_weighed_per_use_with_its_hits():
    sets = [{"label": "Strike", "Speed": 1.0, "TotalDPS": 50.0},
            {"label": "Blood-Enhanced", "Speed": 1.0, "TotalDPS": 50.0, "TotalDot": 150.0, "Duration": 8.0,
             "DotCanStack": True}]
    mods, note = mechr1.side_stance_more("Worldcutter", "Blood-Enhanced", sets, 0.5, 1.0)
    # one DPS MORE over (hit + stacking DoT) a use, no Dot MORE (PoB's DpsMultiplier already scales a stacking TotalDot)
    assert [m["name"] for m in mods] == ["DPS"]
    assert mods[0]["value"] == pytest.approx(100 * ((0.5 * 200 + 0.5 * 50) / 200 - 1))
    assert note is not None
    # without the flag: the ground path as before (a Dot MORE at its uptime; hits equal, no DPS MORE)
    del sets[1]["DotCanStack"]
    mods, _ = mechr1.side_stance_more("Worldcutter", "Blood-Enhanced", sets, 0.1, 1.0)
    assert [m["name"] for m in mods] == ["Damage"]


def test_ground_cut_does_not_cut_the_sets_ailments_twice():
    # (row 3) Blood-Enhanced: 60 hit + 40 Bleed a use, a ground 100 DPS. (U500: the ground's Dot MORE doesn't reach the Bleed in PoB,
    # so nothing is lifted; the hits by the DPS MORE, the Bleed by its own line: PoB's result = H x 60 + H x B x 40 == m x 100)
    sets = [{"label": "Strike", "Speed": 1.0, "TotalDPS": 60.0},
            {"label": "Blood-Enhanced", "Speed": 1.0, "TotalDPS": 60.0, "BleedDPS": 40.0, "TotalDot": 100.0,
             "Duration": 2.0}]
    share, uses = 0.25, 1.0
    mods, note = mechr1.side_stance_more("Worldcutter", "Blood-Enhanced", sets, share, uses)
    got = {"DPS": 1.0, **{m["name"]: 1 + m["value"] / 100 for m in mods}}
    dot = min(1.0, share * uses * 2.0)
    assert got["Damage"] == pytest.approx(dot)
    m = (share * 100 + (1 - share) * 60) / 100
    assert got["DPS"] * 60 + got["DPS"] * got["AilmentEffect"] * 40 == pytest.approx(m * 100)
    assert "lifted" not in note["value"] and "each by its own line" in note["value"]


def test_worldcutter_sand_use_is_the_strike_plus_the_wall():
    # (row 4) PoB's Sand-Enhanced set is the wall's one hit alone (POE2T32019): a Sand Stance use performs the Strike too
    use, adds = mechr1.STANCE_VARIANTS["Worldcutter"]["sand"]
    assert use is None and adds == ("Sand-Enhanced",)
    assert mechr1.DISK_MAX_HITS["Worldcutter"] == {"Sand-Enhanced": 1200 // 150}
    sets = [{"label": "Strike", "Speed": 0.75, "TotalDPS": 64.5},
            {"label": "Blood-Enhanced", "Speed": 0.75, "TotalDPS": 64.5, "TotalDot": 126.0},
            {"label": "Sand-Enhanced", "Speed": 0.75, "TotalDPS": 7.0}]
    mods, notes = mechr1.stance_variant_model("Worldcutter", "Strike", sets, {"plain": 0.5, "sand": 0.5})
    dps = [m for m in mods if m["name"] == "DPS"]
    # half the uses add one wall hit (the headline, its movement UNVERIFIED), the Strike on every use
    assert dps and dps[0]["value"] == pytest.approx(100 * (0.5 * 7 / 64.5), abs=1e-3), notes
    assert "up to 8" in notes[0]["basis"]


def test_side_cyclone_added_set_counts_its_spawns_a_use():
    sets = [{"label": "Cyclone", "Speed": 2.0, "TotalDPS": 100.0},
            {"label": "Sand-Enhanced", "Speed": 2.0, "TotalDPS": 20.0}]
    mods, _ = mechr1.side_stance_more("Cyclone", "Sand-Enhanced", sets, 1.0, 2.0)
    k = (1 / 2.0) / mechr1.ADD_EVERY["Cyclone"]["Sand-Enhanced"]
    assert mods[0]["value"] == pytest.approx(100 * ((50 + k * 10) / 10 - 1))
