"""SEARCHB49 (the manager, 23 Dec 04:22; POE2T37322): a result worth less than the build the search started from says so in its first
line, by that build's own reading at the start, when its finished score isn't there to compare. No engine."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.pob.pool import GaveUp
from builder.request.constraints import Penalty
from builder.request.schema import BuildRequest
from builder.search import inner
from builder.search.run import Run

SPEED = {"label": "Movement speed (% increased)", "amount": 0.12, "hard": False}
UNUSED = {"label": "Required skill used: Contagion", "amount": 1.0, "hard": False}


@pytest.fixture
def run():
    made = Run(BuildRequest(class_name="Sorceress", require={"skills": ["Spark"]}), workers=1, seconds=600)
    made.emit = lambda *a, **k: None
    return made


def start(dps, short=(SPEED,), **more):
    return {"dps": dps, "value": dps, "clear": 100.0, "score": 1.0, "deficits": [d["label"] for d in short], "short": list(short), "full": True, **more}


def deliver(run, dps, short=(SPEED,)):
    final = {"dps": dps, "clear": 100.0, "deficits": list(short)}
    assert run.at_least_seed(final, GaveUp("late")) is final, "nothing finished stands in for it: the result is still the result"
    return run


def test_a_worse_result_says_so(run):
    run.seed_start = start(240000.0)
    deliver(run, 120000.0)
    assert run.worse_note.startswith("WORSE THAN YOUR OWN BUILD") and "240,000" in run.worse_note and "120,000" in run.worse_note
    assert "Keep your own build" in run.floor_check["worse"] and run.floor_check["compared"] is False


def test_more_damage_that_leaves_a_required_skill_unused_is_worse_too(run):
    run.seed_start = start(80000.0)
    deliver(run, 120000.0, (SPEED, UNUSED))
    assert "Contagion (unused)" in run.worse_note


def test_a_better_result_gives_both_numbers(run):
    run.seed_start = start(100000.0)
    deliver(run, 120000.0)
    assert run.worse_note is None and "worse" not in run.floor_check and run.floor_check["start_dps"] == 100000.0
    assert run.notes[0].startswith("NOT COMPARED") and run.notes[0].endswith("it did 100,000 boss DPS; this result does 120,000.")


def test_a_reading_of_the_main_skill_alone_says_what_it_is(run):
    run.seed_start = start(200000.0, full=False)
    deliver(run, 120000.0)
    assert "200,000 boss DPS from its main skill alone" in run.worse_note


def test_a_search_with_no_code_has_nothing_to_say(run):
    deliver(run, 5.0)
    assert run.worse_note is None and "start_dps" not in run.floor_check


def test_a_floor_your_own_gear_never_met_is_said_with_its_figure(run):
    run.seed_start = start(1.0, has={SPEED["label"]: 22.0})
    run.ctx = SimpleNamespace(compiled=SimpleNamespace(penalties=[Penalty(SPEED["label"], "MovementSpeedIncrease", 25)], soft_penalties=[]))
    said = run.missed_before([{"label": SPEED["label"]}, {"label": "Life"}])
    assert "yours has 22, 25 is asked" in said and "Life" not in said
    assert run.missed_before([{"label": "Life"}]) is None


def test_the_start_reading_carries_what_it_misses():
    floor = Penalty(SPEED["label"], "MovementSpeedIncrease", 25)
    objective = SimpleNamespace(dps=lambda s: 9.0, value=lambda s: 9.0, score=lambda s: 2.0, penalties=[floor], full=True,
                                deficits=lambda s: [(floor.label, floor.deficit(s), False)])
    got = inner.seed_numbers(objective, {"MovementSpeedIncrease": 22})
    assert got["short"] == [{**SPEED, "amount": pytest.approx(0.12)}] and got["has"] == {floor.label: 22.0} and got["full"]
