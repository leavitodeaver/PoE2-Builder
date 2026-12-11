"""SEARCHB27 (the manager 11 Dec 05:41: the flask / charm slots come last in the gear round and a short search never
reaches them): with POE2_SEARCH_FLASK_RESERVE=1 a full round's other slots stop FLASK_RESERVE_SHARE of the slot loop's
time early (gear.reserve_cut), so the flask and charm slots, which keep the whole deadline, are reached in a cut round.
Pure, no PoB."""
from builder.search import gear


def test_off_by_default(monkeypatch):
    monkeypatch.delenv(gear.SWITCH_FLASK_RESERVE, raising=False)
    assert gear.reserve_cut(0.0, 100.0, ["Helmet", "Flask 1"]) == 100.0


def test_on_cuts_the_other_slots_early(monkeypatch):
    monkeypatch.setenv(gear.SWITCH_FLASK_RESERVE, "1")
    assert gear.reserve_cut(20.0, 120.0, ["Helmet", "Flask 1"]) == 120.0 - gear.FLASK_RESERVE_SHARE * 100.0


def test_no_open_flask_slot_no_reserve(monkeypatch):
    monkeypatch.setenv(gear.SWITCH_FLASK_RESERVE, "1")
    assert gear.reserve_cut(0.0, 100.0, ["Helmet", "Gloves"]) == 100.0
    assert gear.reserve_cut(0.0, 100.0, ["Helmet", "Flask 1"], {"Flask 1"}) == 100.0  # (a locked flask: nothing to try)
