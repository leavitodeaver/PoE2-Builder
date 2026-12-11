"""SEARCHB28: the line's once-per-line round over its EMPTY gear slots is sized to their measured visits
(POE2_SEARCH_EMPTY_GEAR_SIZED, OFF until gated): at least the old GEAR_SHARE of the task, at most EMPTY_GEAR_MAX_SHARE.
Slot logs POE2T21000-21005: a visit costs 7-26 s, so the old share reached 1-2 of 6-8 empty slots. Pure: no PoB."""
from types import SimpleNamespace

import pytest

from builder.search import gear


def test_off_is_the_old_share(monkeypatch):
    monkeypatch.delenv(gear.SWITCH_EMPTY_GEAR_SIZED, raising=False)
    assert gear.empty_round_cut(100.0, 200.0, ["Gloves", "Boots"], {"Gloves": 50.0}, 0.4) == pytest.approx(140.0)
    assert gear.empty_round_cut(300.0, 200.0, ["Gloves"], None, 0.4) == 200.0  # (past the deadline: nothing more)


def test_on_sized_to_the_slots_visits(monkeypatch):
    monkeypatch.setenv(gear.SWITCH_EMPTY_GEAR_SIZED, "1")
    # (Gloves measured 20 s; Boots has none: the mean of the measured, 20 s) -> 40 s needed, over the 40 s share
    assert gear.empty_round_cut(100.0, 200.0, ["Gloves", "Boots"], {"Gloves": 20.0}, 0.4) == pytest.approx(140.0)
    assert gear.empty_round_cut(100.0, 200.0, ["Gloves", "Boots", "Belt"], {"Gloves": 20.0}, 0.4) == pytest.approx(160.0)
    # (nothing measured: EMPTY_VISIT_GUESS each)
    assert gear.empty_round_cut(0.0, 100.0, ["A", "B", "C", "D", "E"], {}, 0.4) == pytest.approx(5 * gear.EMPTY_VISIT_GUESS)


def test_on_never_below_the_old_share_nor_past_the_cap(monkeypatch):
    monkeypatch.setenv(gear.SWITCH_EMPTY_GEAR_SIZED, "1")
    assert gear.empty_round_cut(0.0, 100.0, ["Gloves"], {"Gloves": 1.0}, 0.4) == pytest.approx(40.0)
    assert gear.empty_round_cut(0.0, 100.0, ["Gloves"] * 3, {"Gloves": 60.0}, 0.4) == pytest.approx(
        gear.EMPTY_GEAR_MAX_SHARE * 100.0)


def fake_gear(slots):
    build = SimpleNamespace(locked_slots=set(), equipped={}, score=1.0, phase="gear")
    return SimpleNamespace(
        build=build, slots=slots, resume=None, rare_tried=set(), rares={}, shortlist={}, _anoint_screen=None,
        fill_granted=None, sync_flasks=lambda: None, charges=SimpleNamespace(charm_limit=0),
        candidates=lambda slot: [], deltas=lambda slot, raws: [], adjusted=lambda score, option: score)


def test_a_partial_round_records_each_visit_only_when_on(monkeypatch):
    for switch in (gear.SWITCH_SLOT_LOG, gear.SWITCH_SLOT_ORDER, gear.SWITCH_FLASK_RESERVE):
        monkeypatch.delenv(switch, raising=False)
    now = [0.0]

    def tick():
        now[0] += 1.5
        return now[0]
    monkeypatch.setattr(gear.clock, "now", tick)
    monkeypatch.delenv(gear.SWITCH_EMPTY_GEAR_SIZED, raising=False)
    g = fake_gear(["Flask 1", "Flask 2"])
    gear.Gear.gear_round(g, 1e9, full=False)
    assert "visit_seconds" not in g.__dict__
    off_reads = now[0]
    monkeypatch.setenv(gear.SWITCH_EMPTY_GEAR_SIZED, "1")
    now[0] = 0.0
    g = fake_gear(["Flask 1", "Flask 2"])
    gear.Gear.gear_round(g, 1e9, full=False)
    assert set(g.visit_seconds) == {"Flask 1", "Flask 2"} and all(v > 0 for v in g.visit_seconds.values())
    assert now[0] > off_reads  # (off: no visit clock reads)
