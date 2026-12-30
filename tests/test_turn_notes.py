"""(U330 F) The result names each part of the build that got only the quick turn, or no turn (POE2_SEARCH_TURN_NOTES, OFF by
default)."""

from __future__ import annotations

import types

import pytest

from builder.search import fine_turns, quick_turn, turn_notes, unfinished


@pytest.fixture
def search(monkeypatch):
    monkeypatch.setenv(turn_notes.SWITCH, "1")
    return types.SimpleNamespace(build=types.SimpleNamespace())


def rows(search) -> dict[str, str]:
    return {r["part"]: unfinished.describe(r) for r in unfinished.rows(search.build) if r["step"] == turn_notes.STEP}


def test_each_part_without_an_improving_turn_has_a_row(search):
    for phase in ("quick passives", "quick gear", "quick supports", "gear", "supports", "ascendancy", "press rates", "persistent"):
        turn_notes.had(search, phase)
    turn_notes.found(search, ["passives", "gear", "gem levels"])
    turn_notes.notes(search)
    found = rows(search)
    assert set(found) == {"passive tree", "jewels"}
    assert "has the quick turn's picks" in found["passive tree"] and "before the search came to it" in found["jewels"]


def test_a_quick_turn_that_found_nothing_is_not_said_to_have_picks(search):
    """POE2T39919: "jewels: it has the quick turn's picks", and the quick turn had found no jewel."""
    for phase in ("quick jewels", "quick passives"):
        turn_notes.had(search, phase)
    turn_notes.found(search, {"passives": 60})
    turn_notes.notes(search)
    assert "found nothing in its time" in rows(search)["jewels"] and "has the quick turn's picks" in rows(search)["passive tree"]


def test_steps_that_never_had_a_turn_are_named(search):
    """Ice Shot, 10 minutes, 30 Dec 2026: the mirages never began, and nothing on the result said so."""
    turn_notes.had(search, "persistent")
    search.fine = {"parts": {"other skills": {"undone": ["mirages", "roar"]}}}
    turn_notes.notes(search)
    assert "came to: mirages, Ferocious Roar" in rows(search)[turn_notes.WORDS["other skills"]]
    search.fine["parts"]["other skills"]["undone"] = []
    turn_notes.notes(search)
    assert turn_notes.WORDS["other skills"] not in rows(search)


def test_a_part_that_had_its_turn_since_loses_its_row(search):
    turn_notes.notes(search)
    assert len(rows(search)) == len(fine_turns.PARTS)
    turn_notes.had(search, "jewels")
    turn_notes.notes(search)
    assert "jewels" not in rows(search)


def test_the_counts_go_on_with_the_line_and_the_finish_adds_none(search):
    turn_notes.had(search, "gear")
    other = types.SimpleNamespace(build=types.SimpleNamespace())
    turn_notes.loaded(other, turn_notes.saved(search))
    turn_notes.close(other)
    turn_notes.had(other, "supports")
    assert other.part_turns == {"gear": {"quick": 0, "fine": 1}} == search.part_turns


def test_every_part_and_every_quick_step_has_its_words():
    assert set(turn_notes.WORDS) == set(fine_turns.PARTS)
    assert set(turn_notes.STAGES) == {phase for phases in fine_turns.PARTS.values() for phase in phases}
    assert set(turn_notes.QUICK) == {f"quick {step}" for step in (*quick_turn.STEPS, *quick_turn.AGAIN)} - {"quick gem levels"}


def test_off_nothing_is_counted(monkeypatch):
    monkeypatch.delenv(turn_notes.SWITCH, raising=False)
    search = types.SimpleNamespace()
    turn_notes.had(search, "gear")
    assert vars(search) == {} and turn_notes.saved(search) == {}
