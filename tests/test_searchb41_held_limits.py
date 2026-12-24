"""SEARCHB41 row 1: finalize never delivers a build short of a game limit it was handed meeting (inner.HELD_LIMITS).
POE2T35494 (run1fixed seed 2, quick coarse ON): finalize was handed Dex 103 / 86 and delivered 71 / 86; its gear step
swapped the Body Armour's "+32 to Dexterity" for "+60 to Spirit" (+4.85). Pure: stand-ins, no PoB."""
from __future__ import annotations

import types

from builder.search import inner


class Build:
    def __init__(self):
        self.score, self.evals, self.phase = 1.0, 0, None
        self.stats = {"Dex": 103, "ReqDex": 86, "Spirit": 0}
        self.stop_at = None
        self.objective = types.SimpleNamespace(deficits=self.deficits)
        self.restores = 0

    def deficits(self, stats):
        out = []
        if stats["Dex"] < stats["ReqDex"]:
            out.append(("Dex requirement", (stats["ReqDex"] - stats["Dex"]) / stats["ReqDex"], True))
        if stats["Spirit"] < 0:
            out.append(("Spirit", 1.0, True))
        out.append(("Chaos Resistance", 0.3, False))
        return out

    def snapshot(self):
        return {"score": self.score, "stats": dict(self.stats)}

    def restore(self, snap):
        self.score, self.stats = snap["score"], dict(snap["stats"])
        self.restores += 1


def search(held=("Dex requirement", "Spirit")):
    s = inner.Search.__new__(inner.Search)
    s.build, s.timing, s.deadline, s.overrun, s.boundary = Build(), {}, None, {}, None
    s.task_steps = 0  # (PERF192, ARM_FIRST_STEP: __init__ sets it, and every step counts itself there)
    if held is not None:
        s.held_limits = set(held)
    return s


def swap_dex_for_spirit(s):
    s.build.stats["Dex"], s.build.score = 71, 5.85


def test_a_step_that_breaks_a_held_limit_is_undone():
    s = search()
    assert s.step("gear", swap_dex_for_spirit, s) is False
    assert s.build.stats["Dex"] == 103 and s.build.score == 1.0
    assert s.held_undone == ["gear: Dex requirement"]


def test_a_step_that_keeps_the_limits_is_kept():
    s = search()

    def better(t):
        t.build.score = 2.0

    assert s.step("gear", better, s) is True and s.build.score == 2.0 and not getattr(s, "held_undone", None)


def test_a_limit_already_short_before_the_step_is_not_held_against_it():
    s = search()
    s.build.stats["Spirit"] = -5  # (short before the step: a step that leaves it short is not undone for it)

    def gain(t):
        t.build.score = 2.0

    assert s.step("supports", gain, s) is True and s.build.restores == 0


def test_no_guard_outside_finalize_and_with_the_switch_off():
    s = search(held=None)
    s.step("gear", swap_dex_for_spirit, s)
    assert s.build.stats["Dex"] == 71 and s.build.restores == 0
    assert s.held_short() == set()


def test_held_short_names_only_held_game_limits():
    s = search(held=("Dex requirement",))
    s.build.stats.update(Dex=50, Spirit=-1)
    assert s.held_short() == {"Dex requirement"}


def test_the_labels_match_the_objectives_deficits():
    """HELD_LABELS are objective._deficits' own hard labels (a renamed label would hold nothing)."""
    import inspect

    from builder.search import objective

    src = inspect.getsource(objective.Objective._deficits)
    assert 'f"{attribute} requirement"' in src and '("Spirit", ' in src
    assert set(inner.HELD_LABELS) == {"Str requirement", "Dex requirement", "Int requirement", "Spirit"}
