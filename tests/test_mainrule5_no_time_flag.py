"""MAINRULE5 (the manager's 21 Dec 06:46 decision 1; THE USER may overrule): a press rate that gives a required skill no
time isn't refused by default (FINALIZE4's guard is an A/B under POE2_SEARCH_MAIN_RULE); the results FLAG a required
skill that gets no time in the boss fight, beside the out-damaged flag (run.required_time_flags). No PoB."""
from __future__ import annotations

from builder.search.run import TIME_LEDGER_LABEL, required_time_flags as flags_of
from builder.search.trial_pick import no_time


def required_time_flags(required: list[str], final: dict, buttons: set[str] | None = None) -> list[str]:
    return flags_of(no_time(required, final, buttons))


def final_with(shares: dict, choices: dict | None = None, central: str = "Spark") -> dict:
    return {"skeleton": {"main_skill": central}, "press_choices": choices or {},
            "assumptions": [{"label": "something else"}, {"label": TIME_LEDGER_LABEL, "shares": shares}]}


BASE = {"main": 0.6, "free": False, "presses": {"Frostbolt (group 3)": 0.3}, "uses": {"3|Frostbolt": 0.5},
        "deducted": {}, "charged": {}}


def test_a_required_skill_with_time_is_not_flagged():
    assert required_time_flags(["Spark", "Frostbolt"], final_with(BASE, {"Frostbolt": 0.5})) == []
    assert required_time_flags([], final_with(BASE)) == []


def test_a_required_skill_pressed_zero_times_is_flagged():
    lines = required_time_flags(["Spark", "Leap Slam"], final_with(BASE, {"Leap Slam": 0.0}))
    assert len(lines) == 1 and lines[0].startswith("FLAG: required Leap Slam gets no time in the boss fight")
    assert "chose to press it 0 times" in lines[0] and "kept in the build as you asked" in lines[0]


def test_presses_granted_no_time_are_flagged():
    shares = {**BASE, "presses": {"Frostbolt (group 3)": 0.0}, "uses": {"3|Frostbolt": 0.0}}
    lines = required_time_flags(["Frostbolt"], final_with(shares, {"Frostbolt": 0.5}))
    assert len(lines) == 1 and "granted none of the fight's time" in lines[0]


def test_a_central_skill_with_no_share_is_flagged_unless_it_keeps_its_whole_rate():
    lines = required_time_flags(["Spark"], final_with({**BASE, "main": 0.0}))
    assert len(lines) == 1 and "set up around" in lines[0]
    assert required_time_flags(["Spark"], final_with({**BASE, "main": 0.0, "free": True})) == []


def test_a_required_button_outside_the_rotation_is_flagged_but_not_a_persistent_or_triggered_skill():
    final = final_with(BASE)
    lines = required_time_flags(["Spark", "Leap Slam", "Herald of Ash"], final, buttons={"Spark", "Leap Slam"})
    assert len(lines) == 1 and "Leap Slam" in lines[0] and "isn't part of the boss rotation" in lines[0]
    # a skill a model charges time for by name (a Command, a Pact) has time
    charged = final_with({**BASE, "charged": {"Leap Slam (its own uses)": 0.1}})
    assert required_time_flags(["Leap Slam"], charged, buttons={"Leap Slam"}) == []
    # no time ledger read: a button with no press entry isn't judged
    assert required_time_flags(["Leap Slam"], {"skeleton": {"main_skill": "Spark"}}, buttons={"Leap Slam"}) == []
