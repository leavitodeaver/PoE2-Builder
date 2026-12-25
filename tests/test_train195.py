"""TRAIN195's own small mends where two lanes meet (A67-659 and AUDIT112's note on a skill the screen never reached). Pure: no PoB."""
from __future__ import annotations

import pytest

from builder.request.schema import BuildRequest
from builder.search import models, skeletons
from builder.search import run as run_module

KELARI, RUZHAN = models.DJINNS["Kelari"], models.DJINNS["Ruzhan"]


def _context(**require):
    from builder.data import GameData
    from builder.search.context import Context, make_payload

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    ctx = Context(make_payload(BuildRequest(name="p", level=93, class_name="Sorceress", ascendancies=["Disciple of Varashta"], require=require)))
    if "Kelari's Deception" not in ctx.granted_by:
        pytest.skip("a tree without the djinns' Commands")
    return ctx


@pytest.mark.parametrize("passives, tried", [
    (["Kelari's Deception"], {KELARI: "Kelari's Deception"}),  # (a djinn's Command: before, nothing was asked for)
    (["Ruzhan's Fury"], {RUZHAN: "Ruzhan's Fury"}),
    (["Barya of Kelari"], {KELARI: "Barya of Kelari"}),
    (["Kelari's Deception", "Barya of Kelari"], {KELARI: "Barya of Kelari"}),  # (his own passive is the one named)
])
def test_a_djinns_command_required_as_a_passive_asks_for_its_djinn(passives, tried):
    assert skeletons.granted_by_request(_context(passives=passives)) == tried


def test_nothing_required_asks_for_nothing():
    assert skeletons.granted_by_request(_context()) == {}
    assert skeletons.granted_by_request(_context(skills=["Kelari's Deception"])) == {}  # (by its name: request_mains' part)


def test_how_a_note_says_it():
    assert skeletons.granted_words(KELARI, "Kelari's Deception") == "whose Command your required Kelari's Deception grants"
    assert skeletons.granted_words(KELARI, "Barya of Kelari") == "which your required Barya of Kelari grants"
    assert skeletons.granted_words("Queen's Procession", "Devotion to the King") == "which your required Devotion to the King grants"


def _screen(dps, **require):
    """The open screen of a 60 s run; dps(skill) answers a setup, None: no setup ever comes back."""
    _context()
    made, seen = run_module.Run(BuildRequest(name="p", level=93, class_name="Sorceress", ascendancies=["Disciple of Varashta"],
                                             require=require), seconds=60.0, workers=1), []
    made.now = 0.0
    made.elapsed = lambda: made.now
    made.warm_workers = lambda pool, purpose="": None

    class Pool:
        def run_tasks(self, tasks, should_cancel=None, on_progress=None, on_result=None):
            for _, args in tasks:
                seen.extend(s["main_skill"] for s in args["skeletons"])
            if dps is None:
                while not should_cancel():
                    made.now += 5.0
                return [None] * len(tasks)
            return [[{"skeleton": s, "dps": dps(s["main_skill"]), "rank": dps(s["main_skill"])} for s in args["skeletons"]] for _, args in tasks]

    made.skeletons(Pool())
    return made, seen


def test_the_djinn_is_screened_first_and_searched_beside_the_best(monkeypatch):
    monkeypatch.setattr(run_module, "SHORTLIST_SKILLS", 1)
    made, seen = _screen(lambda skill: {KELARI: 5.0, "Arc": 900.0}.get(skill, 0.0), passives=["Kelari's Deception"])
    assert seen[0] == KELARI and made.payload["screen_shortlist"] == ["Arc", KELARI]
    assert any(n.startswith(f"{KELARI} (whose Command your required Kelari's Deception grants) is also searched") for n in made.notes)


@pytest.mark.parametrize("skills, words", [
    ([], f"went on with {KELARI}, whose Command your required Kelari's Deception grants"),
    (["Arc"], f"went on with Arc, which your request names; {KELARI}, whose Command your required Kelari's Deception grants"),
])
def test_a_granted_skill_the_screen_never_reached_is_searched_all_the_same(skills, words):
    """No setup came back in time: before, a run that names no skill ended with no main skill, though a required passive grants one."""
    made, _ = _screen(None, passives=["Kelari's Deception"], skills=skills)
    assert made.payload["screen_shortlist"] == [*skills, KELARI] and made.screen_extended
    assert next(r for r in made.unfinished if r["step"] == "skill screen")["detail"].endswith(words)
