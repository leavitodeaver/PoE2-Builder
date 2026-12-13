"""SEARCHB27 (the manager 11 Dec 05:41 / 08:31: the flask / charm slots come last in the gear round and a short search never
reaches them; BUILDTEST7 F4a): with POE2_SEARCH_FLASK_RESERVE=1 a full round's other slots stop early by the visit time
the EMPTY, usable flask / charm slots need (gear.reserve_cut: each slot's last measured visit, FLASK_VISIT_GUESS before
one; at most FLASK_RESERVE_MAX of the slot loop's time), so those slots, which keep the whole deadline, are reached in a
cut round. Pure, no PoB."""
from builder.search import gear


def test_off_by_default(monkeypatch):
    monkeypatch.delenv(gear.SWITCH_FLASK_RESERVE, raising=False)
    assert gear.reserve_cut(0.0, 1000.0, ["Flask 2"]) == 1000.0


def test_on_reserves_the_guess_per_open_slot(monkeypatch):
    monkeypatch.setenv(gear.SWITCH_FLASK_RESERVE, "1")
    assert gear.reserve_cut(0.0, 1000.0, ["Flask 1", "Flask 2"]) == 1000.0 - 2 * gear.FLASK_VISIT_GUESS


def test_measured_visits_replace_the_guess(monkeypatch):
    monkeypatch.setenv(gear.SWITCH_FLASK_RESERVE, "1")
    assert gear.reserve_cut(0.0, 1000.0, ["Flask 1", "Flask 2"], {"Flask 1": 10.0}) == 1000.0 - 10.0 - gear.FLASK_VISIT_GUESS


def test_capped_at_a_share_of_the_loop(monkeypatch):
    monkeypatch.setenv(gear.SWITCH_FLASK_RESERVE, "1")
    assert gear.reserve_cut(100.0, 200.0, ["Flask 1", "Flask 2"]) == 200.0 - gear.FLASK_RESERVE_MAX * 100.0


def test_no_open_slot_no_reserve(monkeypatch):
    monkeypatch.setenv(gear.SWITCH_FLASK_RESERVE, "1")
    assert gear.reserve_cut(0.0, 1000.0, []) == 1000.0
