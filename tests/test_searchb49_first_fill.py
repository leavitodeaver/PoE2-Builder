"""SEARCHB49 row 2 (THE USER's Ice Shot request, POE2T37298: one useless support, four empty sockets, 110 Spirit left): a step
that runs short of time puts in the best it has read, instead of nothing. Pure: stand-ins, no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import gems as gems_module
from builder.search.gems import Gems

GAINS = {"A I": 0.5, "A II": 0.6, "B": 0.4, "C": 0.3, "Dear": 0.9, "Dead": 0.0, "Harm": -0.2, "D": 0.2, "E": 0.1, "F": 0.05}


class Build:
    """The main group and a score that is the sum of its supports' gains, but for `clash` (sets the settled build scores badly)."""

    def __init__(self, names=("Ice Shot",), clash=()):
        self.group = {"index": 1, "label": "main", "main": True, "enabled": True, "fromItem": False}
        self.clash, self.batches, self.commits, self._gem_trial = clash, [], [], False
        self.put(list(names))

    def put(self, names):
        self.group["gems"] = [{"name": n, "support": i > 0, "enabled": True, "level": 1, "quality": 0} for i, n in enumerate(names)]
        self.score = sum(GAINS[n] for n in names[1:]) - (5.0 if any(set(c) <= set(names) for c in self.clash) else 0.0)

    def groups(self):
        return [self.group]

    def gem_deltas(self, cases, skip_ehp=True):
        assert self._gem_trial  # (the what-ifs alone: none of gem_deltas' own full trials)
        self.batches.append([c["gem"] for c in cases])
        return [(self.score + GAINS[c["gem"]], {}) for c in cases]

    def snapshot(self):
        return {"names": [g["name"] for g in self.group["gems"]]}

    def worse(self, before):
        return self.score < before - 1e-6


def stand_in(build, options=tuple(GAINS), spirit=()):
    g = Gems.__new__(Gems)
    g.build, g.checkpoint, g.shortlist, g.meta_shortlist, g.granted_shortlists = build, None, None, None, {}
    g._fill_options = lambda index, names, first, groups: [c for c in options if c not in names]
    g.gem_cost = lambda name: 20.0 if name == "Dear" else 0.0
    g.families = lambda name: {name.split()[0]}
    g._role_gems = lambda: {}
    g._reservation_adders = lambda group, names: {n for n in names if n in spirit}

    def commit(index, names, group=None, resolve=True):
        build.commits.append(names[1:])
        build.put(names)

    g.commit = commit
    g.take_back = lambda index, names, group, before, snap: build.put(names)
    return g


def test_every_open_socket_from_one_ranking():
    build = Build()
    g = stand_in(build)
    assert g.first_fill(float("inf")) is True
    assert build.commits == [["A II", "B", "C", "D", "E"]]  # (the best of each family, no dead or priced one, one full trial)
    assert len(build.batches) == 1 and "Dear" not in build.batches[0]
    assert g.shortlist[:3] == ["A II", "A I", "B"]  # (the next rounds go on from the ranking, not another sweep)
    assert g.first_fill(float("inf")) is False and len(build.batches) == 1  # (no socket open: nothing scored)


def test_the_supports_it_holds_stay():
    build = Build(names=("Ice Shot", "Dead", "A I"))
    assert stand_in(build).first_fill(float("inf")) is True
    assert [n["name"] for n in build.group["gems"]] == ["Ice Shot", "Dead", "A I", "A II", "B", "C"]


def test_a_set_that_scores_lower_gives_way_to_a_smaller_one():
    build = Build(clash=[("A II", "E")])
    assert stand_in(build).first_fill(float("inf")) is True
    assert build.commits[-1] == ["A II", "B"]
    build = Build(clash=[("A II",)])  # (nothing it tries helps: the group as it was)
    assert stand_in(build).first_fill(float("inf")) is False
    assert [n["name"] for n in build.group["gems"]] == ["Ice Shot"]


def test_a_support_the_build_cannot_hold_is_left_to_the_sweeps():
    build = Build()
    assert stand_in(build, spirit=("A II",)).first_fill(float("inf")) is True
    assert build.commits == [["A I", "B", "C", "D", "E"]]


def test_a_ranking_the_time_cuts_still_fills(monkeypatch):
    """(two batches of what-ifs in the ranking's share of the time: the set comes from those, and a sweep still follows)"""
    at = {"now": 0.0}
    monkeypatch.setattr(gems_module.clock, "now", lambda: at["now"])
    monkeypatch.setattr(gems_module, "FIRST_FILL_PIECE", 2)
    build = Build()
    real = build.gem_deltas

    def slow(cases, skip_ehp=True):
        at["now"] += 5.0
        return real(cases, skip_ehp)

    build.gem_deltas = slow
    g = stand_in(build, options=("F", "B", "C", "A II", "D", "E"))
    assert g.first_fill(20.0) is True
    assert build.batches == [["F", "B"], ["C", "A II"]] and build.commits == [["A II", "B", "C", "F"]]
    assert g.shortlist is None


def test_no_time_or_nothing_to_gain_leaves_the_group():
    build = Build()
    assert stand_in(build).first_fill(-1.0) is False and not build.batches
    assert stand_in(build, options=("Dead", "Harm")).first_fill(float("inf")) is False and not build.commits
    assert stand_in(build, options=("Dear",)).first_fill(float("inf")) is False


@pytest.mark.parametrize("on", [True, False])
def test_a_support_step_fills_first(monkeypatch, on):
    monkeypatch.setattr(gems_module, "FIRST_FILL", on)
    build = Build()
    g = stand_in(build)
    g.filled_granted_groups, g.free_groups, g.side_fill_groups = (lambda: []), (lambda: []), (lambda: [])
    g.supports_round, g.rebuild_main = (lambda **k: False), (lambda deadline: False)
    g.settle_still, g.side_idle, g.side_names = None, {}, {}
    assert g.optimize_supports(float("inf"), rounds=1) is on
    assert len(build.group["gems"]) == (6 if on else 1)


def persistent(relevant, tried, clock_now, monkeypatch):
    """persistent_round's add step: three Spirit skills by what-if, the relevant ones' full trials 10 s each."""
    at = {"now": 0.0}
    monkeypatch.setattr(gems_module.clock, "now", lambda: at["now"])
    whatif = {"Low": 0.1, "High": 0.3, "Mid": 0.2}
    build = SimpleNamespace(score=1.0, stats={"Spirit": 100}, groups=lambda: [], worse=lambda before: False)
    build.gem_deltas = lambda cases, skip_ehp=True: [(1.0 + whatif[c["newGroup"][0]], {"SpiritUnreserved": 10}) for c in cases]

    def put(gems, label):
        build.score += {"Low": 2.0}.get(gems[0]["name"], whatif[gems[0]["name"]])
        return {"index": 1}

    build.set_group = put
    g = Gems.__new__(Gems)
    g.build, g.resolve, g._requirements = build, None, dict.fromkeys(whatif, [])
    g.ctx = SimpleNamespace(persistent_candidates=list(whatif), request=SimpleNamespace(floors=SimpleNamespace(spare_spirit=0)))
    g.assumptions = SimpleNamespace(relevant=lambda n: n in relevant)
    for name, value in {"budget_left": 0.0, "another_beast": False, "affordable": True, "usable": True, "allowed": True,
                        "creates_companion": False, "usable_level": 20}.items():
        setattr(g, name, lambda *a, value=value, **k: value)
    g.persistent_gem = lambda n: [{"name": n}]
    g.soul_crystal_option = lambda groups: None
    g.blasphemy_option = lambda *a: tried.append("blasphemy")
    g.corpse_pair_option = lambda *a: tried.append("corpses")

    def trial(name):
        tried.append(name)
        at["now"] += 10.0
        return 1.0 + {"Low": 2.0}.get(name, whatif[name])

    g.trial_new_group = trial
    monkeypatch.setattr(gems_module, "gem_group_limit", lambda build: 9)
    monkeypatch.setattr(gems_module, "takeback_snapshot", lambda build: None)
    kept = g.persistent_round(clock_now)
    return kept, build


def test_the_spirit_step_takes_the_best_it_has_read_when_its_time_is_up(monkeypatch):
    tried = []
    kept, build = persistent({"Low", "High", "Mid"}, tried, 5.0, monkeypatch)
    assert kept and tried == ["High"] and build.score == pytest.approx(1.3)  # (the best what-if first; no trial started late)
    tried = []
    kept, build = persistent({"Low", "High", "Mid"}, tried, None, monkeypatch)  # (no limit: every trial, as before)
    assert kept and tried == ["Low", "High", "Mid", "blasphemy", "corpses"] and build.score == pytest.approx(3.0)
