"""PARSE19 (TRAIN185 push blocker, test_searchd1_engine [slot] / [group]): a one-part run compares the found build with
the seed at EACH ONE'S OWN part-time weighing.

PARSE4 (279b1c487) splits a fractional mean count into ceil for its share of the fight and floor the rest, weighed by
Search.weigh_uptimes, so the uptime factor depends on the build. The moves were scored on the last conditions round's
factor, and the seed's numbers were read at the end with the FOUND build's factor on the seed's stats: on real PoB the
found build ended 3.6592 against a seed read as 3.6617. Pure: a fake search whose weighing gives each build its own factor."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import focus as focus_module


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


class Build:
    """A build whose 'raw' DPS comes from its Gloves; the weighing (factor) is the build's own (FACTOR by gloves)."""
    RAW = {"seed": 100.0, "moved": 104.0}
    FACTOR = {"seed": 1.0, "moved": 0.95}  # (the moved gloves raise a mean count over a whole one: a split box)

    def __init__(self):
        self.objective = Objective()
        self.gloves = "seed"
        self.equipped = {"Gloves": SimpleNamespace(raw="seed")}
        self.stats = {"raw": self.RAW["seed"]}
        self.score = self.objective.score(self.stats)

    def refresh(self):
        self.stats = {"raw": self.RAW[self.gloves]}
        self.score = self.objective.score(self.stats)

    def snapshot(self):
        return {"gloves": self.gloves, "factor": self.objective.uptime_factor, "score": self.score}

    def restore(self, snap):  # (as Build.restore: the scoring state comes back with the snapshot)
        self.gloves = snap["gloves"]
        self.equipped["Gloves"] = SimpleNamespace(raw=self.gloves)
        self.objective.uptime_factor = snap["factor"]
        self.refresh()

    def groups(self):
        return []

    def call(self, method, **_):
        return {"nodes": []}


class Search:
    def __init__(self, *args, **kwargs):
        self.build = Build()
        self.seed_notes = []
        self.gear = SimpleNamespace(gear_round=self.gear_round)
        self.weighs = 0

    def gear_round(self, deadline, focus_only, slots):
        """Takes the moved gloves: better on the stale (seed's) factor, worse once weighed itself."""
        if self.build.gloves == "moved":
            return False
        self.build.gloves = "moved"
        self.build.equipped["Gloves"] = SimpleNamespace(raw="moved")
        self.build.refresh()
        return True

    def step(self, phase, fn):
        return fn()

    def shortfall(self, stats):
        return 0.0

    def weigh_uptimes(self):
        self.weighs += 1
        self.build.objective.uptime_factor = Build.FACTOR[self.build.gloves]
        self.build.score = self.build.objective.score(self.build.stats)

    def setup_seed(self):
        pass

    def settle_still(self):
        pass

    def state(self):
        return {"equipped": dict(self.build.equipped)}

    def summary(self):
        return {"score": self.build.score, "dps": self.build.objective.dps(self.build.stats)}


def run(monkeypatch, raw_moved: float):
    import builder.search.inner as inner

    monkeypatch.setattr(Build, "RAW", {"seed": 100.0, "moved": raw_moved})
    monkeypatch.setattr(inner, "Search", Search)
    monkeypatch.setattr(inner, "use_cpu_clock", lambda *a: None)
    monkeypatch.setattr(focus_module, "lock_all", lambda state, search: state)
    monkeypatch.setattr(focus_module.unfinished, "note", lambda *a, **k: None)
    monkeypatch.setattr(focus_module.unfinished, "rows", lambda search: [])
    return focus_module.focus_task(None, None, {}, {}, 30.0, {"kind": "slot", "slot": "Gloves"})


def test_a_move_better_only_on_the_stale_factor_is_taken_back_and_the_seed_reads_its_own_weighing(monkeypatch):
    # moved: 104 raw x 0.95 = 98.8 at its own weighing, below the seed's 100 x 1.0 (on the seed's factor it read 104)
    result = run(monkeypatch, 104.0)
    assert result["focus"].get("kept_start") is True
    assert result["score"] == result["seed_start"]["score"] == 100.0
    assert result["state"]["equipped"]["Gloves"].raw == "seed"


def test_a_move_better_at_its_own_weighing_is_kept_and_the_seed_keeps_its_own_numbers(monkeypatch):
    # moved: 110 x 0.95 = 104.5 > 100. Before PARSE19 the seed read 100 x 0.95 = 95 (the found build's factor)
    result = run(monkeypatch, 110.0)
    assert not result["focus"].get("kept_start")
    assert abs(result["score"] - 104.5) < 1e-9
    assert result["seed_start"]["score"] == result["seed_start"]["dps"] == 100.0
    assert result["score"] >= result["seed_start"]["score"]
