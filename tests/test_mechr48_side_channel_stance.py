"""MECHR48 row B(d): a side Cyclone scored on its PLAIN set takes the blood waves / sand disks from the Blood / Sand
Stance entries left for it (mechr1.SIDE_CHANNEL_ENTRY's note). Pure: stand-in setRates rows."""
from __future__ import annotations

import pytest

from builder.search import mechr1


def _sets(plain_dps=1000.0, speed=2.0, blood=300.0, sand=150.0, ail=0.0):
    # PoB's setRates rows: every set at the spin's Speed (POE2T30112); the enhanced sets one wave / disk a "use"
    return [{"label": "Cyclone", "Speed": speed, "TotalDPS": plain_dps, "IgniteDPS": ail},
            {"label": "Blood-Enhanced", "Speed": speed, "TotalDPS": blood},
            {"label": "Sand-Enhanced", "Speed": speed, "TotalDPS": sand}]


def _groups(stat_set=1):
    return [{"index": 3, "enabled": True, "mainActiveSkill": 1, "skills": [{"name": "Tear Through Reality"}]},
            {"index": 13, "enabled": True, "mainActiveSkill": 1,
             "skills": [{"name": "Cyclone", "statSets": ["Cyclone", "Blood-Enhanced", "Sand-Enhanced"],
                         "statSet": stat_set}]}]


def test_only_a_side_channel_scored_on_its_plain_set_is_listed():
    assert mechr1.side_channel_groups(_groups(1), 3) == [(13, "Cyclone", "Cyclone", 1)]
    # scored on a stance-only set: MECHR27's side_stance_groups reads it, not this
    assert mechr1.side_channel_groups(_groups(2), 3) == []
    assert mechr1.side_stance_groups(_groups(2), 3)[0][:3] == (13, "Cyclone", "Blood-Enhanced")
    # the main itself, a disabled group or a name copy: none
    assert mechr1.side_channel_groups(_groups(1), 13) == []
    assert mechr1.side_channel_groups(_groups(1), 3, copies=(13,)) == []


def test_no_entry_left_changes_nothing():
    left = {"blood": 0.0, "sand": 0.0}
    assert mechr1.side_channel_stance("Cyclone", "Cyclone", _sets(), left, 0.0, 1.0) == ([], None, 0.0)


def test_a_blood_and_sand_entry_adds_both_sets_over_its_window_of_the_channel():
    # channel 50% of the fight (1.0 uses/s at Speed 2.0); 0.05 Blood-and-Sand entries/s: 0.05 x 6 s = 0.3 s of
    # enhanced channel a second of fight = 60% of the channel's time
    left = {"blood": 0.05, "sand": 0.05}
    mods, note, added = mechr1.side_channel_stance("Cyclone", "Cyclone", _sets(), left, 0.05, 1.0)
    per_s_blood = (300.0 / 2.0) / 0.62
    per_s_sand = (150.0 / 2.0) / 0.333
    fac = 1 + 0.6 * (per_s_blood + per_s_sand) / 1000.0
    assert mods[0]["name"] == "DPS" and mods[0]["type"] == "MORE"
    assert mods[0]["value"] == pytest.approx(100 * (fac - 1), abs=0.01)
    assert added == pytest.approx(0.5 * 0.6 * (per_s_blood + per_s_sand), rel=1e-6)
    assert left == {"blood": pytest.approx(0.0), "sand": pytest.approx(0.0)}
    assert note["entry"] == mechr1.SIDE_CHANNEL_ENTRY


def test_entries_past_one_a_window_of_channel_are_left_for_others():
    # channel 10% of the fight (0.2 uses/s at Speed 2.0): it uses at most 0.1 / 6 entries a second, the whole channel
    left = {"blood": 0.5, "sand": 0.0}
    mods, _note, _added = mechr1.side_channel_stance("Cyclone", "Cyclone", _sets(), left, 0.0, 0.2)
    fac = 1 + 1.0 * ((300.0 / 2.0) / 0.62) / 1000.0
    assert mods[0]["value"] == pytest.approx(100 * (fac - 1), abs=0.01)
    assert left["blood"] == pytest.approx(0.5 - 0.1 / 6.0)


def test_the_plain_sets_ailments_follow_by_their_own_line_and_the_switch_turns_it_off(monkeypatch):  # (U500)
    left = {"blood": 0.05, "sand": 0.0}
    sets = _sets(ail=500.0)
    sets[1]["IgniteDPS"] = 400.0  # (the waves' own ailment, a use of each)
    mods, _note, _added = mechr1.side_channel_stance("Cyclone", "Cyclone", sets, dict(left), 0.0, 1.0)
    share = 0.05 * 6 / 0.5
    hit_fac = 1 + share * (150.0 / 0.62) / 1000.0
    ail_fac = 1 + share * (200.0 / 0.62) / 500.0
    assert [m["name"] for m in mods] == ["DPS", "AilmentEffect"] and mods[1]["keywordFlags"] == ["Ignite"]
    assert mods[1]["value"] == pytest.approx(100 * (ail_fac / hit_fac - 1), abs=0.01)
    monkeypatch.setenv("POE2_SIDE_CHANNEL_STANCE", "0")
    assert not mechr1.side_channel_on()


def test_the_charge_model_publishes_the_charges_made_whatever_the_consumers_ask():
    # (MECHR48: the Prowess press credit reads the Frenzy made a second at its ASKED uses, build.charge_made)
    from builder.search import conditions

    stats = {"FrenzyChargesMax": 3}
    conditions._charges_held("Frenzy")(["Gain a Frenzy Charge every 4 seconds"], stats)
    assert stats["_charge_made"]["Frenzy"] == pytest.approx(0.25)


def test_a_switched_off_charm_slot_gives_only_its_per_use_lines_in_the_bridge():
    # (MECHR48: engine/bridge.lua sourceLines' perUseOnly; real PoB: POE2T35348 listed Valako's Roar's "Grants a Frenzy
    # Charge on use" from the off Charm 3 and none of its other lines)
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert 'local perUseOnly = flaskOff and os.getenv("POE2_OFF_SLOT_USE_LINES") ~= "0"' in text
    assert 'text:lower():match("on use%s*$")' in text and "if shareName and not perUseOnly then" in text
