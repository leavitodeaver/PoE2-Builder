"""SEARCHB50 row 9 (FRESH1's D7): "delivered as it was" was said of a starting build the finish had changed. The result says
what changed in it."""

from __future__ import annotations

from types import SimpleNamespace

from builder.pob import codes
from builder.pob.pool import WorkerError
from builder.search import known_build
from builder.search.outside_part import SAID, as_delivered
from builder.search.run import Run
from builder.web import runs as runs_module


def code(supports=("Martial Tempo",), nodes=(1, 2), ring="Grim Coil", more=0) -> str:
    gems = "".join(f'<Gem nameSpec="{name}" level="20" quality="0" enabled="true"/>' for name in ("Ice Shot", *supports))
    extra = "".join(f'<Skill enabled="true"><Gem nameSpec="Added {n}" level="1"/></Skill>' for n in range(more))
    return codes.encode(
        f'<PathOfBuilding2><Build className="Ranger"/><Tree activeSpec="1"><Spec nodes="{",".join(map(str, nodes))}"/></Tree>'
        f'<Skills activeSkillSet="1"><SkillSet id="1"><Skill enabled="true">{gems}</Skill>{extra}</SkillSet></Skills>'
        f'<Items activeItemSet="1"><Item id="1">Rarity: RARE\n{ring}\nIron Ring\nImplicits: 0\n+10 to maximum Life</Item>'
        '<ItemSet id="1"><Slot name="Ring 1" itemId="1"/></ItemSet></Items></PathOfBuilding2>')


def test_as_it_was_is_said_only_of_the_same_build():
    assert as_delivered(code(), code()) == "as it was"


def test_every_change_the_finish_made_is_named():
    said = as_delivered(code(), code(supports=("Rage",), nodes=(1, 3), ring="Doom Turn"), {2: "Quick Draw", 3: "Deadeye's Aim"})
    assert said.startswith("with 4 changes the finishing steps made to it: ")
    for part in ("Ring 1: Grim Coil", "Martial Tempo taken out", "Rage added", "Quick Draw", "Deadeye's Aim"):
        assert part in said, part


def test_a_long_list_is_counted_not_dropped():
    said = as_delivered(code(), code(more=SAID + 3))
    assert said.startswith(f"with {SAID + 3} changes") and said.endswith("; and 3 more")


def test_a_code_that_cannot_be_read_is_not_called_unchanged():
    assert "as it was" not in as_delivered(None, code()) and "couldn't be read" in as_delivered(code(), "nonsense")


def built(dps: float, made: str) -> dict:
    return {"dps": dps, "score": 1.0, "clear": 0.0, "deficits": [], "code": made}


def a_run(seed: str) -> Run:
    run = Run.__new__(Run)  # (no engine)
    run.notes, run.unfinished, run.best = [], [], None
    run.request = SimpleNamespace(objective="boss", focus=None)
    run.payload = {"request": {"seed_code": seed}}
    return run


def test_a_kept_start_says_what_the_finish_changed():
    run = a_run(code())
    run.at_least_seed(built(90.0, code()), built(100.0, code(supports=("Rage",))))
    assert "nothing better" in run.notes[0] and "Rage added" in run.notes[0] and "as it was" not in run.notes[0]
    run = a_run(code())
    run.at_least_seed(WorkerError("boom"), built(100.0, code()))
    assert run.notes[0].endswith("That build is delivered as it was.")


def test_an_edited_request_compares_with_the_build_its_first_run_started_from():
    run = a_run(code(supports=("Rage",)))
    run.start_build = {"request": {"seed_code": code()}}
    assert "Rage added" in run.start_as_delivered(built(100.0, code(supports=("Rage",))))


def test_the_other_texts_no_longer_say_it():
    said = known_build.cut_short({"score_cut": ["press round"], "dps": 100.0}, True)
    assert "is what is delivered" in said and "as it was" not in said
    source = open(runs_module.__file__, encoding="utf-8").read()
    assert "delivered as it was" not in source
