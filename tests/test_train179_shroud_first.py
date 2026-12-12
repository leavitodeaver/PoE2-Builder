"""TRAIN179 (the manager 12 Dec 04:33, at the recheck-7 x finalize-1 merge): RECHECK7's named-main WARNING (Hotfix 4's
Shroud) is ALWAYS the first note of a result, even after finalize-1's own first-place notes were inserted in front of it
(Run._base -> Run.named_warning_first). Pure."""
from types import SimpleNamespace

from builder.search import run as run_module
from builder.search import skeletons

SHROUD = "WARNING: " + skeletons.NAMED_MAIN_WARNINGS["Shroud"] + "."


def _fake(main, notes):
    fake = SimpleNamespace(request=SimpleNamespace(main_skill=main), notes=list(notes))
    fake.named_warning_first = lambda: run_module.Run.named_warning_first(fake)
    return fake


def test_the_shroud_warning_goes_back_to_the_top():
    fake = _fake("Shroud", ["WARNING: you asked for Shroud as the main skill, but ...", "No build that meets every ...",
                            SHROUD, "Priced on: x"])
    fake.named_warning_first()
    assert fake.notes[0] == SHROUD and fake.notes.count(SHROUD) == 1 and len(fake.notes) == 4
    assert fake.notes[1].startswith("WARNING: you asked for Shroud")  # (the rest keep their order)


def test_nothing_moves_for_another_main_or_none():
    for main in ("Arc", None):
        notes = ["No build that meets every ...", SHROUD]
        fake = _fake(main, notes)
        fake.named_warning_first()
        assert fake.notes == notes


def test_base_calls_it_first():
    import inspect

    src = inspect.getsource(run_module.Run._base)
    assert src.index("self.named_warning_first()") < src.index("return {")
