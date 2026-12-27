"""SEARCHB49 row 2 (POE2T37397): a main skill its Mana cost holds back gets the supports that move or cut the cost tried first. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import gems as gems_module
from builder.search.gems import COST_WORDS, Gems

TEXT = {"Lifetap": "Supports any Skill, turning its Mana cost into a Life cost.", "Efficiency I": "making it cost less to use.",
        "Heavy Swing": "boosting their Physical damage at the cost of Attack Speed.", "Rage": "more damage"}
OWN = {"Dead": 0.0, "Good": 0.5, "Better": 0.7, "Fine": 0.3, "Solid": 0.4, "Lifetap": 0.0, "Efficiency I": 0.0, "Heavy Swing": 0.6, "Rage": 9.0}


class Build:
    """The score: its supports' own gains, and 1.0 more once the cost is paid (`paid_by`)."""

    def __init__(self, names, paid=0.36, paid_by=("Lifetap",)):
        self.group = {"index": 1, "main": True, "enabled": True, "fromItem": False}
        self.short, self.paid_by, self.tried, self.asked, self._gem_trial = paid, paid_by, [], [], False
        self.put(names)

    def read(self, names, real=False):
        return sum(OWN[n] for n in names[1:]) + (1.0 if set(self.paid_by if real else ("Lifetap", "Efficiency I")) & set(names) else 0.0)

    def put(self, names):
        self.names = list(names)
        self.group["gems"] = [{"name": n, "support": i > 0, "enabled": True} for i, n in enumerate(names)]
        self.score = self.read(names, real=True)
        self.mana_cap_scale = 1.0 if set(self.paid_by) & set(names) else self.short

    def groups(self):
        return [self.group]

    def gem_deltas(self, cases, skip_ehp=True):
        assert self._gem_trial
        self.asked += cases
        return [(self.read([*self.names[:c["slot"] - 1], c["gem"], *self.names[c["slot"]:]]), {}) for c in cases]

    def snapshot(self):
        return {}

    def worse(self, before):
        return self.score < before - 1e-6


def stand_in(build, required=()):
    g = Gems.__new__(Gems)
    g.build, g.checkpoint, g.required_supports = build, None, set(required)
    g.ctx = SimpleNamespace(gems={n: {"description": TEXT.get(n, "")} for n in OWN})
    g._fill_options = lambda index, names, first, groups: [c for c in OWN if c not in names]
    g.commit = lambda index, names, group=None, resolve=True: (build.tried.append(list(names[1:])), build.put(names))
    g.take_back = lambda index, names, group, before, snap: build.put(names)
    return g


def swapped(build, required=(), deadline=float("inf")):
    g = stand_in(build, required)
    return g, Gems.cost_swap(g, deadline)


FULL = ["Ice Shot", "Dead", "Good", "Better", "Fine", "Solid"]


def test_the_cost_support_takes_the_place_of_the_least_useful_one():
    build = Build(FULL)
    _, kept = swapped(build)
    assert kept and build.names == ["Ice Shot", "Lifetap", "Good", "Better", "Fine", "Solid"] and len(build.tried) == 1
    assert {c["gem"] for c in build.asked} == {"Lifetap", "Efficiency I"} and {c["slot"] for c in build.asked} == {2, 3, 4, 5, 6}


def test_an_open_socket_is_used_before_any_support_goes():
    build = Build(FULL[:4])
    assert swapped(build)[1] and build.names == [*FULL[:4], "Lifetap"]


def test_a_required_support_stays():
    build = Build(FULL)
    assert swapped(build, required=["Dead"])[1] and build.names == ["Ice Shot", "Dead", "Good", "Better", "Lifetap", "Solid"]


def test_one_that_does_not_pay_for_real_goes_back_and_the_next_is_tried():
    build = Build(FULL, paid_by=("Efficiency I",))
    assert swapped(build)[1] and [t[0] for t in build.tried] == ["Lifetap", "Efficiency I"] and build.names[1] == "Efficiency I"
    build = Build(FULL, paid_by=())
    g, kept = swapped(build)
    assert not kept and build.names == FULL and len(build.tried) == 2
    assert not Gems.cost_swap(g, float("inf")) and len(build.tried) == 2  # (the same supports and the same share paid: not again)


def test_a_slow_first_try_leaves_the_time_to_the_sweep_and_the_next_step_goes_on(monkeypatch):
    """(27 Dec, POE2T39636) A try of 10 s in a window of 20 s that gave nothing: no second one, so the sweep behind it begins. The next step
    tries the one that waited, not the first again, and then the set is done."""
    now = [0.0]
    monkeypatch.setattr(gems_module.clock, "now", lambda: now[0])
    build = Build(FULL, paid_by=("Efficiency I",))
    g = stand_in(build)
    put = g.commit
    g.commit = lambda *args, **kwargs: (now.__setitem__(0, now[0] + 10.0), put(*args, **kwargs))
    assert not Gems.cost_swap(g, 20.0) and [t[0] for t in build.tried] == ["Lifetap"] and build.names == FULL and now[0] == 10.0
    assert Gems.cost_swap(g, now[0] + 20.0) and [t[0] for t in build.tried] == ["Lifetap", "Efficiency I"]
    assert build.names[1] == "Efficiency I"


def test_quick_tries_all_go_in_one_step(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(gems_module.clock, "now", lambda: now[0])
    build = Build(FULL, paid_by=())
    g = stand_in(build)
    put = g.commit
    g.commit = lambda *args, **kwargs: (now.__setitem__(0, now[0] + 3.0), put(*args, **kwargs))
    assert not Gems.cost_swap(g, 20.0) and len(build.tried) == 2
    assert not Gems.cost_swap(g, now[0] + 20.0) and len(build.tried) == 2  # (both tried: not again for the same set)


@pytest.mark.parametrize("paid", [0.95, 1.0])
def test_a_main_that_pays_its_costs_is_left_alone(paid):
    build = Build(FULL, paid=paid)
    assert not swapped(build)[1] and not build.asked


def test_the_switch_and_no_time(monkeypatch):
    build = Build(FULL)
    assert not swapped(build, deadline=-1.0)[1] and not build.asked
    monkeypatch.setattr(gems_module, "COST_SWAP", False)
    assert not swapped(build)[1] and not build.asked


def test_the_words():
    assert COST_WORDS.search(TEXT["Lifetap"]) and COST_WORDS.search(TEXT["Efficiency I"]) and not COST_WORDS.search(TEXT["Heavy Swing"])
