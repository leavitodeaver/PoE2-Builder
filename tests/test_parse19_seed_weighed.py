"""PARSE19 (the manager 18 Dec 11:09; focus.py's TRAIN185 fix, the same for a Continue / seeded run): optimize_task
weighs the seed at its OWN part-time weighing before the snapshot the search must not fall below, reads the seed's
numbers then, and Search.run weighs the found build before holding it to that floor (weigh_floor).

Before: the seed's snapshot was taken unweighed (uptime_factor 1), so a found build weighed below 1 was held to the
seed's unweighed score (the seed kept when the found build was better at their own weighings), and the seed's reported
numbers were the seed's stats with the FOUND build's factors. Pure: a fake search whose weighing gives each build its own
factor (PARSE4's split boxes make it build-dependent)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import inner

REAL_RUN = inner.Search.run  # (the fixture swaps inner.Search for the fake)


class Objective:
    def __init__(self):
        self.uptime_factor = 1.0

    def dps(self, stats):
        return stats["raw"] * self.uptime_factor

    value = dps

    def score(self, stats):
        return self.dps(stats)

    def deficits(self, stats):
        return []


RAW = {"seed": 100.0, "found": 110.0}
FACTOR = {"seed": 0.8, "found": 0.9}  # (each build's own part-time weighing)


class Build:
    def __init__(self):
        self.objective = Objective()
        self.state = "seed"
        self.stats = {"raw": RAW["seed"]}
        self.score = self.objective.score(self.stats)

    def refresh(self):
        self.stats = {"raw": RAW[self.state]}
        self.score = self.objective.score(self.stats)

    def snapshot(self):
        return {"state": self.state, "factor": self.objective.uptime_factor, "score": self.score,
                "stats": dict(self.stats)}

    def restore(self, snap):  # (Build.restore: the snapshot carries the scoring state)
        self.state = snap["state"]
        self.objective.uptime_factor = snap["factor"]
        self.refresh()


class FakeSearch:
    """What optimize_task and Search.run touch."""

    def __init__(self, *args, **kwargs):
        self.build = Build()
        self.skeleton = SimpleNamespace(seeded=True)
        self.seed_notes, self.overrun, self.problems = [], {}, []
        self.resume_step = self.current_step = None
        self.tree = SimpleNamespace(ensure_required=lambda: False)

    def weigh_uptimes(self):
        self.build.objective.uptime_factor = FACTOR[self.build.state]
        self.build.score = self.build.objective.score(self.build.stats)

    def setup_seed(self):
        pass

    def settle_still(self):
        pass

    def note_feasible(self):
        pass

    def keep_feasible(self):
        pass

    def ensure_required_items(self, after_search=False):
        pass

    def ensure_required_passives(self):
        return False

    def resolve(self):
        pass

    def _ascend(self, deadline, start, best, escalate):
        """The search's moves: to the found build, scored on the factor it found standing (the seed's, if weighed)."""
        self.build.state = "found"
        self.build.refresh()
        return best, start

    def run(self, deadline, best=None, escalate=True, feasible_first=False, weigh_floor=False):
        return REAL_RUN(self, deadline, best, escalate, feasible_first, weigh_floor)

    def summary(self):
        return {"score": self.build.score, "dps": self.build.objective.dps(self.build.stats), "state": self.build.state}

    def state(self):
        return {"built": self.build.state}


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(inner, "Search", FakeSearch)
    monkeypatch.setattr(inner, "use_cpu_clock", lambda *a: None)
    monkeypatch.setattr(inner, "relevel_all", lambda *a, **k: False)
    monkeypatch.setattr(inner, "LINE_REGROW", False)
    monkeypatch.setattr(inner.jewels_module, "last_task_round", lambda *a, **k: None)
    monkeypatch.setattr(inner.advice, "task_field", lambda objective: None)
    return monkeypatch


def task():
    return inner.optimize_task(None, None, {}, {}, 30.0)


def test_the_seed_is_read_at_its_own_weighing_and_the_found_build_kept_when_better_weighed(fake):
    # seed 100 x 0.8 = 80; found 110 x 0.9 = 99 at its own weighing
    fake.setattr(inner, "SEED_WEIGHED", True)
    result = task()
    assert result["state"] == {"built": "found"}
    assert abs(result["score"] - 99.0) < 1e-9
    assert abs(result["seed_start"]["score"] - 80.0) < 1e-9 and abs(result["seed_start"]["dps"] - 80.0) < 1e-9


def test_a_found_build_below_the_seed_at_its_own_weighing_gives_the_seed_back(fake):
    # found 110 x 0.7 = 77 < the seed's 80; on the seed's standing factor (0.8) it read 88 and was kept before
    fake.setattr(inner, "SEED_WEIGHED", True)
    fake.setitem(FACTOR, "found", 0.7)
    result = task()
    assert result["state"] == {"built": "seed"}
    assert abs(result["score"] - 80.0) < 1e-9
    assert result["score"] >= result["seed_start"]["score"] - 1e-9


def test_before_the_seed_was_unweighed_and_read_with_the_found_build_factors(fake):
    # (the switch off, as before: pins what the fix changes) the unweighed seed (100) is the floor and the found build,
    # never weighed in the task, reads 110 at factor 1; the seed's numbers come from the end
    fake.setattr(inner, "SEED_WEIGHED", False)
    result = task()
    assert result["seed_start"]["score"] == 100.0  # (not the seed's own 80)
