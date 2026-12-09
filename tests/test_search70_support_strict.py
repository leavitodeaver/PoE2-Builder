"""(SEARCH70; BUILDTEST1 bt02 / COV80 bt3 / COV80 (c), (h) via the manager 9 Dec 08:56) gems.SUPPORT_STRICT_SWITCH (ON):
a support put into an empty socket must gain for real (Living Lightning II reads PoB's 1,533.8 in the what-if and 0 once
our models correct it), finalize's fill tries past the what-if's best while nothing gains, takes out supports worth
nothing to try their socket again, and says how many of how many it tried. Pure: fake builds."""
from __future__ import annotations

import copy

import pytest

from builder.search import gems as gems_mod
from builder.search.gems import Gems

LL, LP, CD = "Living Lightning II", "Lightning Penetration", "Controlled Destruction"
SCREEN = {LL: 0.50, LP: 0.40, CD: 0.10}  # what-if gains into the empty socket
REAL = {LL: 0.0, LP: 0.0, CD: 0.05, "Efficiency II": 0.1}  # real gains (our models zero Living Lightning; no Lightning hit for Penetration)


class Build:
    def __init__(self, supports=("Efficiency II",), real=REAL):
        self.real = dict(real)
        self.gems = ["Spark", *supports]
        self.base = 1.0
        self.score = self.read()
        self.committed: list = []
        self.reverts: dict = {}
        self.objective = self
        self.stats = {}

    def read(self):
        return self.base + sum(self.real.get(n, 0.0) for n in self.gems[1:])

    def dps(self, stats):
        return 100.0 * self.score

    def groups(self):
        return [{"index": 1, "main": True, "enabled": True, "label": "", "fromItem": False,
                 "gems": [{"name": self.gems[0], "support": False}] + [{"name": n, "support": True} for n in self.gems[1:]]}]

    def gem_deltas(self, cases):
        return [(self.score + SCREEN.get(c["gem"], -0.5), {}) for c in cases]

    def snapshot(self):
        return {"gems": list(self.gems), "score": self.score}

    def restore(self, snap):
        self.gems, self.score = list(snap["gems"]), snap["score"]

    def worse(self, before):
        return self.score < before - 1e-9


def fake(monkeypatch, build):
    g = object.__new__(Gems)
    g.build, g.ctx = build, type("Ctx", (), {"gems": {}})()
    g.required_supports, g.shortlist, g.meta_shortlist, g.granted_shortlists = set(), None, None, {}
    g.census, g.failed, g.sweeps, g.swept_cases, g.conditions = {}, {}, 0, 0, None
    g.fill_log, g.checkpoint = {}, None
    names = list(SCREEN) + [f"Filler {i}" for i in range(6)]
    for attr, fn in {"candidates": lambda index, groups: list(names), "usable": lambda name, stats=None: True,
                     "usage_stats": lambda: None, "budget_left": lambda: 0.0,
                     "affordable": lambda name, freed, left: True, "gem_cost": lambda name: 0.0,
                     "families": lambda name: set(), "donors": lambda groups, index: {},
                     "_spirit_short": lambda: False}.items():
        monkeypatch.setattr(g, attr, fn, raising=False)

    def commit(index, names_, group=None, resolve=True):
        build.committed.append(tuple(names_[1:]))
        build.gems = list(names_)
        build.score = build.read()

    def take_back(index, names_, group, before, snap):
        build.restore(snap)

    monkeypatch.setattr(g, "commit", commit, raising=False)
    monkeypatch.setattr(g, "take_back", take_back, raising=False)
    monkeypatch.setattr(g, "_fill_options", lambda index, names_, first, groups: [n for n in names if n not in names_],
                        raising=False)
    return g


@pytest.fixture(autouse=True)
def plain(monkeypatch):
    monkeypatch.delenv(gems_mod.SCOUT_REAL_SWITCH, raising=False)
    monkeypatch.delenv("POE2_SEARCH_NO_REPEAT", raising=False)
    monkeypatch.setattr(gems_mod, "PAIR_SEED", False)


def test_on_a_zero_in_an_empty_socket_is_a_lost_trial_and_the_round_goes_on(monkeypatch):
    monkeypatch.delenv(gems_mod.SUPPORT_STRICT_SWITCH, raising=False)
    build = Build()
    g = fake(monkeypatch, build)
    # round 1: its three real trials go to the what-if's over-reads (Living Lightning II into the empty socket and in
    # Efficiency II's, Lightning Penetration): none kept, each remembered as failed at this state
    assert g.supports_round(full_sweep=True) is False
    assert build.gems == ["Spark", "Efficiency II"]
    assert {m for m in g.failed[1][1]} == {(3, LL), (2, LL), (3, LP)}
    # round 2 skips them and reaches the support that scores
    assert g.supports_round(full_sweep=True) is True
    assert build.gems == ["Spark", "Efficiency II", CD]


def test_off_the_old_round_keeps_the_dead_support(monkeypatch):
    monkeypatch.setenv(gems_mod.SUPPORT_STRICT_SWITCH, "0")
    build = Build()
    g = fake(monkeypatch, build)
    assert g.supports_round(full_sweep=True) is False
    assert build.gems == ["Spark", "Efficiency II", LL]


def test_the_fill_tries_past_the_what_ifs_best_while_nothing_gains(monkeypatch):
    monkeypatch.delenv(gems_mod.SUPPORT_STRICT_SWITCH, raising=False)
    real = {**REAL, CD: 0.0, "Filler 3": 0.02}  # (the what-if's best 4 are all dead; the 7th gains)
    build = Build(supports=("A", "B", "C", "D"), real=real)
    g = fake(monkeypatch, build)
    entry = {"kind": "main", "tried": {}, "spirit": [], "dropped": {}, "cut": False, "untried": []}
    assert g._fill_sockets(1, False, "main", entry, float("inf")) is True
    assert build.gems[-1] == "Filler 3" and entry["legal"] == 9


def test_off_the_fill_stops_at_its_best_four(monkeypatch):
    monkeypatch.setenv(gems_mod.SUPPORT_STRICT_SWITCH, "0")
    build = Build(supports=("A", "B", "C", "D"), real={**REAL, CD: 0.0, "Filler 3": 0.02})
    g = fake(monkeypatch, build)
    entry = {"kind": "main", "tried": {}, "spirit": [], "dropped": {}, "cut": False, "untried": []}
    assert g._fill_sockets(1, False, "main", entry, float("inf")) is False
    assert len(entry["tried"]) == 4


def test_a_dead_support_gives_its_socket_to_one_that_scores(monkeypatch):
    monkeypatch.delenv(gems_mod.SUPPORT_STRICT_SWITCH, raising=False)
    build = Build(supports=("A", "B", "C", "D", LL), real={**REAL, "A": 0.1, "B": 0.1, "C": 0.1, "D": 0.1})  # (full: Living Lightning II sits in the last socket at 0)
    g = fake(monkeypatch, build)
    entry = {"kind": "main", "tried": {}, "spirit": [], "dropped": {}, "cut": False, "untried": []}
    assert g._fill_dead(1, False, "main", entry, float("inf")) is True
    assert LL not in build.gems and CD in build.gems
    assert entry["dead"][LL]["replaced"] == [CD]


def test_a_dead_support_with_nothing_better_stays_and_is_named(monkeypatch):
    monkeypatch.delenv(gems_mod.SUPPORT_STRICT_SWITCH, raising=False)
    build = Build(supports=("A", "B", "C", "D", LL), real={LL: 0.0, "A": 0.1, "B": 0.1, "C": 0.1, "D": 0.1})
    g = fake(monkeypatch, build)
    monkeypatch.setattr(gems_mod, "FILL_MAX_TRIALS", 4)
    entry = {"kind": "main", "tried": {}, "spirit": [], "dropped": {}, "cut": False, "untried": []}
    assert g._fill_dead(1, False, "main", entry, float("inf")) is False
    assert build.gems[-1] == LL and entry["dead"][LL]["replaced"] == []
    assert set(entry["dead"]) == {LL}  # (A-D pay: each stays without a fill)
    g.fill_log[(1, tuple(build.gems))] = entry
    rows = g.dead_support_rows()
    assert len(rows) == 1 and "WARNING" in rows[0]["label"] and "none of the 4 supports tried" in rows[0]["play"]


def test_the_open_socket_reason_says_how_many_of_how_many(monkeypatch):
    monkeypatch.delenv(gems_mod.SUPPORT_STRICT_SWITCH, raising=False)
    build = Build(supports=("A", "B", "C", "D"), real={})
    g = fake(monkeypatch, build)
    monkeypatch.setattr(gems_mod, "FILL_MAX_TRIALS", 4)
    monkeypatch.setattr(g, "fill_targets", lambda side=None: [(False, None, "main")], raising=False)
    monkeypatch.setattr(g, "supports_group", lambda groups, meta, index=None: groups[0], raising=False)
    entry = {"kind": "main", "tried": {}, "spirit": [], "dropped": {}, "cut": False, "untried": []}
    g._fill_sockets(1, False, "main", entry, float("inf"))
    g.fill_log[(1, tuple(build.gems))] = entry
    reasons = g.open_sockets()[0]["reasons"]
    assert any("none of the 4 supports tried (the what-if's best of 9 legal) scored higher than empty" in r for r in reasons)


def test_a_support_that_adds_dps_but_scores_lower_says_what_it_costs(monkeypatch):
    """(SEARCH69's park item 4: 'Bleed III +168.9% DPS yet scored lower than empty', unsaid why)"""
    monkeypatch.delenv(gems_mod.SUPPORT_STRICT_SWITCH, raising=False)
    build = Build(supports=("A", "B", "C", "D"), real={"Bleed III": -0.2})
    g = fake(monkeypatch, build)
    monkeypatch.setattr(gems_mod, "FILL_MAX_TRIALS", 1)
    monkeypatch.setattr(g, "_fill_options", lambda *a: ["Bleed III"], raising=False)
    build.dps = lambda stats: 100.0 * (2.7 if "Bleed III" in build.gems else 1.0)
    build.deficits = lambda stats: [("Mana cost sustain", 0.4 if "Bleed III" in build.gems else 0.0, False)]
    monkeypatch.setattr(g, "fill_targets", lambda side=None: [(False, None, "main")], raising=False)
    monkeypatch.setattr(g, "supports_group", lambda groups, meta, index=None: groups[0], raising=False)
    entry = {"kind": "main", "tried": {}, "spirit": [], "dropped": {}, "cut": False, "untried": []}
    g._fill_sockets(1, False, "main", entry, float("inf"))
    assert entry["costs"] == {"Bleed III": ["Mana cost sustain"]}
    g.fill_log[(1, tuple(build.gems))] = entry
    assert any("Bleed III +170.0% (it costs: Mana cost sustain)" in r for r in g.open_sockets()[0]["reasons"])
