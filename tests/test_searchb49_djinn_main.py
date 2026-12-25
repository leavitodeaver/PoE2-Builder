"""SEARCHB49 row 3 (THE USER's Little Minions request): a djinn's Command named as a required skill. The build is set up around
the djinn, the Command's notable comes with it, and the Command is credited with its own damage. Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.request import constraints
from builder.search import djinn_main, involvement, models, required_use
from builder.search.objective import Objective

KELARI, RUZHAN = models.DJINNS["Kelari"], models.DJINNS["Ruzhan"]
DECEPTION, BRUTALITY = "Kelari's Deception", "Kelari's Brutality"


def note(name, value):
    return {"label": name + djinn_main.NOTE, "value": value}


NOTES = [note(DECEPTION, 300.0), note(BRUTALITY, 100.0), note("Ruzhan's Brand", 50.0), note("Ruzhan's Fury", 0),
         {"label": "something else", "value": 9.0}, "a string"]
OWNERS = {djinn_main.SOURCE: {KELARI: 400.0, RUZHAN: 50.0}, "Event Triggers": {"Cyclone": 7.0}}


def test_a_command_is_built_around_its_djinn():
    assert djinn_main.centre(DECEPTION) == KELARI and djinn_main.centre("Ice Shot") == "Ice Shot"
    assert djinn_main.centre("Kelari's Judgement") == KELARI and djinn_main.centre("Ruzhan's Gambit") == RUZHAN  # (1.0's names)
    assert djinn_main.centres([DECEPTION, BRUTALITY, "Ice Shot"]) == [KELARI, "Ice Shot"]


def test_the_note_label_is_the_models_own():
    """(the split reads the model's notes by their label)"""
    row = next(c for c in models.DJINN_COMMANDS if c.name == DECEPTION)
    _, _, notes, _ = models.djinn_commands_model([(row, {1: {"AverageDamage": 1000.0, "Cooldown": 5.0}, 2: {"AverageDamage": 300.0}})], 0.0)
    got = djinn_main.dealt(notes)
    assert set(got) == {DECEPTION} and got[DECEPTION] > 0


def test_each_commands_part_of_the_added_damage():
    got = djinn_main.with_commands(OWNERS, NOTES)
    assert got[djinn_main.SOURCE] == {DECEPTION: 300.0, BRUTALITY: 100.0, "Ruzhan's Brand": 50.0}
    assert got["Event Triggers"] == {"Cyclone": 7.0} and OWNERS[djinn_main.SOURCE] == {KELARI: 400.0, RUZHAN: 50.0}
    # (notes of another pass than the owners: the djinn keeps its part whole)
    assert djinn_main.with_commands(OWNERS, [note(DECEPTION, 30.0)])[djinn_main.SOURCE] == {KELARI: 400.0, RUZHAN: 50.0}
    assert djinn_main.with_commands({}, NOTES) == {} and djinn_main.with_commands(None, None) == {}


def objective(*mains, full=True):
    obj = Objective.__new__(Objective)
    obj.base_full, obj.extra = full, False
    obj.entry_scales, obj.press_scales, obj.on_death = {}, {}, set()
    obj.added_parts, obj.added_dps, obj.added_named = {djinn_main.SOURCE: 450.0}, 450.0, []
    obj.added_owners, obj.assumed = OWNERS, SimpleNamespace(active=NOTES)
    per = {m: {"main": m, "weights": {KELARI: (1.0, "") if m == KELARI else (0.0, "")}, "main_gems": []} for m in mains}
    obj.involvement = {**per[mains[0]], "mains": list(mains), "per": per}
    return obj


STATS = {"FullDPS": 150.0, "SkillDPS": [{"name": KELARI, "dps": 150.0}]}


def involved(obj, stats=STATS):
    found = involvement.verdict(obj.involved_rows(stats), involvement.mains_of(obj))
    return {m["name"]: m["involved"] for m in found["mains"]}


def test_a_required_command_is_credited_with_its_own_damage():
    assert involved(objective(DECEPTION)) == {DECEPTION: 300.0}
    # the djinn's own hits and all of its Commands are the djinn's
    assert involved(objective(KELARI, DECEPTION)) == {KELARI: 550.0, DECEPTION: 300.0}
    assert involved(objective("Ice Shot", DECEPTION))["Ice Shot"] == 0.0


def test_scored_on_the_djinn_alone_its_hits_are_not_the_commands():
    obj = objective(DECEPTION, full=False)
    rows = obj.involved_rows({"SkillName": KELARI, "TotalDPS": 150.0, "CombinedDPS": 150.0, "FullDPS": 0.0})
    assert sum(r["dps"] * r["weight"] for r in rows) == pytest.approx(300.0)


def test_a_djinn_main_reads_as_before_without_a_command_named():
    obj = objective(KELARI)
    assert involved(obj) == {KELARI: 550.0}
    assert sum(1 for r in obj.involved_rows(STATS) if djinn_main.SOURCE in r["name"]) == 1


def test_a_required_command_never_given_fails():
    assert required_use.must([DECEPTION, "Raise Shield"], {}, constraints.presses) == {DECEPTION}
    none = {"groups": [], "own": {BRUTALITY: 0.2}, "kept": {}, "triggers": {}}
    assert set(required_use.unused([DECEPTION], {}, none, {})) == {DECEPTION}
    assert "Kelari isn't told" in required_use.unused([DECEPTION], {}, none, {})[DECEPTION]
    assert required_use.unused([DECEPTION], {}, {**none, "own": {DECEPTION: 0.2}}, {}) == {}
    assert required_use.unused(["Kelari's Judgement"], {}, {**none, "own": {"Kelari's Judgment": 0.1}}, {}) == {}


def groups(name=KELARI, on=True):
    return [{"name": name, "enabled": on, "gems": [{"name": name, "enabled": True}, {"name": "Command", "enabled": True}]}]


def test_the_commands_a_build_has():
    assert djinn_main.held(groups(), [DECEPTION, "Chaos Inoculation"]) == {BRUTALITY, DECEPTION}
    assert djinn_main.held(groups(), []) == {BRUTALITY}  # (granted by nothing here but the djinn)
    assert djinn_main.held(groups(on=False), [DECEPTION]) == set() == djinn_main.held([], [DECEPTION])
    assert "Kelari's Judgement" in djinn_main.held(groups(), ["Kelari's Judgement"])


def test_the_request_gets_setups_around_the_djinn():
    from builder.search.skeletons import enumerate_skeletons, granted_candidates
    from tests.test_search import context

    ctx = context(main_skill=DECEPTION, level=90, ascendancies=["Disciple of Varashta"])
    skeletons, problems = enumerate_skeletons(ctx, [DECEPTION])
    assert skeletons and {s.main_skill for s in skeletons} == {KELARI}, problems
    assert {s.granted_by for s in skeletons} == {"passive:Barya of Kelari"}
    assert enumerate_skeletons(ctx, [DECEPTION, KELARI])[0] == skeletons  # (once, not twice)
    assert not any(map(djinn_main.command, granted_candidates(ctx)))
    assert KELARI in granted_candidates(ctx)  # (the open screen tries it by its djinn)
    assert ctx.skill_source(DECEPTION, "Disciple of Varashta") == ("passive", DECEPTION, "Disciple of Varashta")


def test_a_banned_notable_says_so():
    from builder.search.skeletons import enumerate_skeletons
    from tests.test_search import context

    ctx = context(main_skill=DECEPTION, level=90, ascendancies=["Disciple of Varashta"], forbid={"passives": ["Barya of Kelari"]})
    skeletons, problems = enumerate_skeletons(ctx, [DECEPTION])
    assert not skeletons and any("Barya of Kelari" in p for p in problems)
