"""(U330 E) A setup that isn't ready when half of its probe is over gives its place away, never the last one of a skill that the
request names (POE2_SEARCH_PROBE_DROP, OFF by default)."""

from __future__ import annotations

import types

import pytest

from builder.search import probe_drop
from tests.test_searchb46_partial_build import XML, Pool, finished
from tests.test_turn_plan import Timed, make  # noqa: F401  (make: a fixture)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(probe_drop.SWITCH, "1")


def setup(skill: str) -> types.SimpleNamespace:
    return types.SimpleNamespace(main_skill=skill)


def result(skill: str, ready: bool = True) -> dict:
    return {"skeleton": {"main_skill": skill}, **({} if ready else {"not_ready": True})}


def test_the_only_setup_of_a_named_skill_is_never_cut_short(on):
    setups = [setup("Ice Shot"), setup("Arc"), setup("Spark"), setup("Spark")]
    named = {"ice shot", "spark"}
    assert [probe_drop.may_drop(s, setups, named) for s in setups] == [False, True, True, True]


def test_setups_that_were_not_ready_are_out_of_the_choice(on):
    ranked = [result("Arc", False), result("Spark"), result("Ice Shot", False), result("Ice Shot", False), result("Spark", False)]
    assert probe_drop.ready_first(ranked, set()) == [ranked[1]]
    assert probe_drop.ready_first(ranked, {"ice shot", "spark"}) == [ranked[1], ranked[2]]  # (a named skill's best stays)


def test_when_none_was_ready_all_stay(on):
    ranked = [result("Arc", False), result("Spark", False)]
    assert probe_drop.ready_first(ranked, set()) == ranked


def test_skills_that_take_long_to_set_up_come_last_but_for_the_named(on):
    setups = [setup("Liberator"), setup("Arc"), setup("Ice Shot")]
    seconds = {"liberator": 40.0, "arc": 3.0, "ice shot": 40.0}
    assert [s.main_skill for s in probe_drop.slow_last(setups, seconds, 15.0, {"ice shot"})] == ["Arc", "Ice Shot", "Liberator"]


def test_the_screens_entries_give_each_skills_shortest_setup():
    entries = [{"skeleton": {"main_skill": "Arc"}, "setup": 9.0}, {"skeleton": {"main_skill": "Arc"}, "setup": 4.0},
               {"skeleton": {"main_skill": "Spark"}}]
    assert probe_drop.screened([entries, None]) == {"arc": 4.0}


def test_half_of_the_probe(on, monkeypatch):
    monkeypatch.setattr(probe_drop.clock, "now", lambda: 110.0)
    assert probe_drop.late(100.0, 19.0) and not probe_drop.late(100.0, 21.0)


def test_a_run_goes_on_with_the_setups_that_were_ready(make, on):
    """The first setup reads best but wasn't ready: another one goes to the finish."""
    first: list[str] = []

    def answer(args: dict) -> dict:
        label = finished(args["skeleton"], 1.0)["label"]
        first.append(label)
        slow = args.get("drop") and label == first[0]
        dps = 9000.0 if label == first[0] else 1000.0
        return {**finished(args["skeleton"], dps), "value": dps, "goal": args["goal"], "evals": 1,
                "state": {"xml": XML, "equipped": {}, "active": {}, "press_choices": {}, "virtual": {}},
                **({"not_ready": True} if slow else {})}

    Pool.answers = {"optimize_task": answer, "finalize_task": lambda a: finished(a["skeleton"], 1234.0)}
    made = make(1800.0, 2)
    made.execute()
    probes = [args for kind, _, _, args in Timed.log if kind == "optimize_task" and args["state"] is None]
    assert len(probes) > 2 and all(args.get("drop") for args in probes)
    kept = [args for kind, _, _, args in Timed.log if kind == "optimize_task" and args["state"] is not None]
    assert kept and first[0] not in {finished(args["skeleton"], 1.0)["label"] for args in kept}


def test_off_nothing_is_asked_and_nothing_dropped(monkeypatch):
    monkeypatch.delenv(probe_drop.SWITCH, raising=False)
    setups, ranked = [setup("Slow"), setup("Arc")], [result("Arc", False), result("Spark")]
    assert not probe_drop.may_drop(setups[0], setups, set())
    assert probe_drop.ready_first(ranked, set()) is ranked
    assert probe_drop.slow_last(setups, {"slow": 99.0}, 15.0, set()) is setups
