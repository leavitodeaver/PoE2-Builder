"""LOWLIFE1: the Low Life bundle round (builder/search/lowlife_bundle.py), pure: a stand-in search whose score pays a
payoff only on Low Life and charges reserved Life."""

import copy

import pytest

from builder.search import lowlife_bundle as lb

PAYOFF = "40% increased Damage when on Low Life"


class Build:
    def __init__(self):
        self.s = {"payoff": False, "box": False, "reserved": 0.0, "generic": 0.0}
        self.score = 0.0
        self.locked_slots = set()

    def low(self):
        return self.s["box"] or self.s["reserved"] >= 0.65

    def rescore(self):
        s = self.s
        self.score = s["generic"] + (0.10 if s["payoff"] and self.low() else 0.0) - 0.03 * s["reserved"] \
            - (0.02 if s["box"] else 0.0)

    def snapshot(self):
        return {"s": copy.deepcopy(self.s), "score": self.score}

    def restore(self, snap):
        self.s, self.score = copy.deepcopy(snap["s"]), snap["score"]

    def set_config(self, values):
        self.s["box"] = bool(values.get(lb.BOX))
        self.rescore()

    def call(self, name, **_):
        if name == "sourceLines":
            return {"lines": [{"source": "passive:x", "text": PAYOFF}] if self.s["payoff"] else []}
        if name == "stats":
            return {"Life": 1000.0, "LifeUnreserved": 1000.0 * (1 - self.s["reserved"]), "Mana": 100.0,
                    "ManaUnreserved": 100.0}
        raise KeyError(name)


class Search:
    def __init__(self, generic_gain=0.0):
        self.build = Build()
        b = self.build
        self.tree = type("T", (), {"round": 0, "grow": lambda _, d: b.s.update(payoff=True, generic=generic_gain)})()
        self.gems = type("G", (), {"optimize_supports": lambda *_: False})()
        self.sources = type("S", (), {"kept": []})()

    def resolve(self):
        self.build.rescore()


def reserve(search, share):
    return lambda: search.build.s.update(reserved=share)


def test_off_by_default_switch(monkeypatch):
    monkeypatch.setattr(lb, "BUNDLE", False)
    assert lb.bundle_round(Search(), 1e18) is False


def test_keeps_the_source_that_holds_low_life(monkeypatch):
    monkeypatch.setattr(lb, "BUNDLE", True)
    s = Search()
    monkeypatch.setattr(lb, "sources", lambda search, d: [("half", reserve(search, 0.5)), ("most", reserve(search, 0.66))])
    assert lb.bundle_round(s, 1e18) is True
    assert s.build.s["reserved"] == 0.66 and s.build.s["payoff"] and not s.build.s["box"]
    assert s.sources.kept == ["Low Life all fight (LOWLIFE1 bundle): most"]
    assert s.build.score == pytest.approx(0.10 - 0.03 * 0.66)


def test_nothing_kept_when_no_source_holds_or_pays(monkeypatch):
    monkeypatch.setattr(lb, "BUNDLE", True)
    s = Search()
    monkeypatch.setattr(lb, "sources", lambda search, d: [("half", reserve(search, 0.5))])
    assert lb.bundle_round(s, 1e18) is False
    assert s.build.s == {"payoff": False, "box": False, "reserved": 0.0, "generic": 0.0}


def test_a_gain_from_the_rounds_alone_is_not_credited(monkeypatch):
    # the payoff picking also found a generic +0.2; the source costs more than its payoff gives on top of that: not kept
    monkeypatch.setattr(lb, "BUNDLE", True)
    s = Search(generic_gain=0.2)
    monkeypatch.setattr(lb, "sources", lambda search, d: [("costly", lambda: search.build.s.update(reserved=0.66,
                                                                                                 generic=0.08))])
    assert lb.bundle_round(s, 1e18) is False
    assert s.build.s["reserved"] == 0.0


def test_skips_a_build_already_on_low_life(monkeypatch):
    monkeypatch.setattr(lb, "BUNDLE", True)
    s = Search()
    s.build.s["reserved"] = 0.7
    monkeypatch.setattr(lb, "sources", lambda *a: pytest.fail("no trial for a build already there"))
    assert lb.bundle_round(s, 1e18) is False


def test_coward_raw_10(monkeypatch):
    raw = "Coward's Legacy\nMail Belt\n" + lb.COWARD_05_LINE
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert "You count as on Low Life" in lb.coward_raw(raw) and lb.COWARD_05_LINE not in lb.coward_raw(raw)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert lb.coward_raw(raw) == raw
