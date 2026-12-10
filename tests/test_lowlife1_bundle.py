"""LOWLIFE1: the Low Life bundle round (builder/search/lowlife_bundle.py), pure: a stand-in search whose score pays a
payoff only on Low Life and charges reserved Life. LOWLIFE2 (A67-75): the trial is lowlife.trial_mods through the
assumptions (Build.lowlife_trial), never PoB's conditionLowLife box."""

import copy

import pytest

from builder.search import lowlife
from builder.search import lowlife_bundle as lb

PAYOFF = "40% increased Damage when on Low Life"


class Build:
    def __init__(self):
        self.s = {"payoff": False, "reserved": 0.0, "generic": 0.0}
        self.config = {}
        self.score = 0.0
        self.locked_slots = set()

    def low(self):
        return self.trial() is not None or self.s["reserved"] >= 0.65

    def trial(self):
        return getattr(self, lowlife.TRIAL_ATTR, None)

    def rescore(self):
        s = self.s
        self.score = s["generic"] + (0.10 if s["payoff"] and self.low() else 0.0) - 0.03 * (s["reserved"] + (self.trial() or {}).get("reserve_pct", 0.0) / 100)

    def snapshot(self):
        return {"s": copy.deepcopy(self.s), "score": self.score}

    def restore(self, snap):
        self.s, self.score = copy.deepcopy(snap["s"]), snap["score"]

    def set_config(self, values):  # (the round must never touch a config box now)
        self.config.update(values)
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
    assert s.build.s["reserved"] == 0.66 and s.build.s["payoff"] and s.build.trial() is None and not s.build.config
    assert s.sources.kept == ["Low Life all fight (LOWLIFE1 bundle): most"]
    assert s.build.score == pytest.approx(0.10 - 0.03 * 0.66)


def test_nothing_kept_when_no_source_holds_or_pays(monkeypatch):
    monkeypatch.setattr(lb, "BUNDLE", True)
    s = Search()
    monkeypatch.setattr(lb, "sources", lambda search, d: [("half", reserve(search, 0.5))])
    assert lb.bundle_round(s, 1e18) is False
    assert s.build.s == {"payoff": False, "reserved": 0.0, "generic": 0.0} and s.build.trial() is None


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


def test_trial_reserves_to_the_threshold_unless_a_count_as_source(monkeypatch):
    # (LOWLIFE2, A67-75) reservation sources only: Life reserved down to the threshold (PoB's own rule, its real cost);
    # a count-as source in reach: the flag alone (Life full)
    b = Build()
    b.s["reserved"] = 0.25
    assert lb.trial(b, [("asc", None, False)]) == {"reserve_pct": pytest.approx(40.0)}
    assert lb.trial(b, [("asc", None, False), ("belt", None, True)]) == {"reserve_pct": 0.0}
    assert lb.trial(b, [("old", None)]) == {"reserve_pct": pytest.approx(40.0)}


def test_trial_mods_flag_and_reservation():
    assert lowlife.trial_mods(None) == [] and lowlife.trial_mods({}) == []
    names = [(m["name"], m["type"], m["value"]) for m in lowlife.trial_mods({"reserve_pct": 40.0})]
    assert names == [("Condition:LowLife", "FLAG", 1), ("ExtraLifeReserved", "BASE", 40.0)]
    assert [m["name"] for m in lowlife.trial_mods({"reserve_pct": 0.0})] == ["Condition:LowLife"]
    assert lowlife.trial_reserve_pct({"Life": 1000.0, "LifeUnreserved": 1000.0, "LowLifePercentage": 75}) == 25.0
    assert lowlife.trial_reserve_pct({"Life": 1000.0, "LifeUnreserved": 300.0}) == 0.0


def test_trial_removed_on_every_path(monkeypatch):
    monkeypatch.setattr(lb, "BUNDLE", True)
    s = Search()
    s.tree.grow = lambda d: (_ for _ in ()).throw(RuntimeError("boom"))
    monkeypatch.setattr(lb, "sources", lambda search, d: [("most", reserve(search, 0.66), False)])
    with pytest.raises(RuntimeError):
        lb.bundle_round(s, 1e18)
    assert s.build.trial() is None
