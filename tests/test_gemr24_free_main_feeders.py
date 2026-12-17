"""GEMR24 row 1 (GEMR23's FOR SEARCH, the manager 17 Dec 08:17): a main that scores ~0 until ANOTHER skill feeds it
(Eviscerate's Frenzy Charges) was never picked as a free main: the open screen ranked it with its greedy supports alone,
and starved_reads fired only for a NAMED main. Now (inner.FREE_MAIN_FEEDERS) the setup's own main counts as the main
whose feed is checked when none is named, and the screen tries a starved setup with its best feeder (screen_feeder ->
starved_finish). Pure: stand-ins, no PoB engine."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import complements, inner

KNOWN = {
    "Eviscerate": {"name": "Eviscerate", "support": False, "skillTypes": ["Attack"], "description": ""},
    "Frenzy Maker": {"name": "Frenzy Maker", "support": False, "skillTypes": ["Attack"], "description": ""},
}


class FakeBuild:
    def __init__(self, groups, dps=1.0):
        self._groups, self.score, self.evals = groups, dps, 0
        self.stats, self.charge_flow = {"FullDPS": dps}, {}
        self.objective = SimpleNamespace(dps=lambda stats: self.score, involved_short=lambda stats: 0.0)

    def groups(self):
        return [dict(g, gems=[dict(x) for x in g["gems"]]) for g in self._groups]

    def main_group(self):
        return self._groups[0]


def _search(monkeypatch, *, named=None, main="Eviscerate", held=("Eviscerate",)):
    monkeypatch.setattr(complements, "main_reads", lambda gems: (
        {"Frenzy Charges": "consumes Frenzy Charges"} if any(g["name"] == "Eviscerate" for g in gems) else {}))
    monkeypatch.setattr(complements, "builds", lambda gem, states: (
        {"Frenzy Charges": (complements.EXPLICIT, "makes")} if gem["name"] == "Frenzy Maker" else {}))
    groups = [{"index": 1, "main": True, "label": "", "fromItem": False,
               "gems": [{"name": n, "support": False, "enabled": True} for n in held]}]
    build = FakeBuild(groups)
    ctx = SimpleNamespace(any_gems=KNOWN, request=SimpleNamespace(main_skill=named))
    return SimpleNamespace(build=build, ctx=ctx, skeleton=SimpleNamespace(main_skill=main)), build


def test_the_setup_main_is_the_fed_main_when_none_is_named(monkeypatch):
    search, _ = _search(monkeypatch)
    assert inner.Search.fed_main_name(search) == "Eviscerate"
    search, _ = _search(monkeypatch, named="Frenzy Maker")
    assert inner.Search.fed_main_name(search) == "Frenzy Maker"


def test_switch_off_keeps_a_named_main_only(monkeypatch):
    monkeypatch.setattr(inner, "FREE_MAIN_FEEDERS", False)
    search, _ = _search(monkeypatch)
    assert inner.Search.fed_main_name(search) is None
    assert inner.Search.starved_reads(search) == {}
    assert inner.Search.reads_a_resource(search) is False


def test_a_free_main_that_reads_an_unmade_state_is_starved(monkeypatch):
    search, _ = _search(monkeypatch)
    assert inner.Search.reads_a_resource(search) is True
    reads = inner.Search.starved_reads(search)
    assert set(reads) == {"Frenzy Charges"} and "no maker" in reads["Frenzy Charges"]


def test_a_free_main_with_its_maker_in_the_build_is_not_starved(monkeypatch):
    search, build = _search(monkeypatch)
    build._groups.append({"index": 2, "main": False, "label": "", "fromItem": False,
                          "gems": [{"name": "Frenzy Maker", "support": False, "enabled": True}]})
    assert inner.Search.starved_reads(search) == {}
    search, build = _search(monkeypatch)
    build.charge_flow = {"Frenzy": (2.0,)}  # (passives / items reaching it: the charge model's flow)
    assert inner.Search.starved_reads(search) == {}


def test_screen_feeder_tries_the_feeder_and_reports_it(monkeypatch):
    search, build = _search(monkeypatch)
    calls = []

    def finish(deadline):
        calls.append(deadline)
        build._groups.append({"index": 9, "main": False, "label": inner.COMPLEMENT_LABEL, "fromItem": False,
                              "gems": [{"name": "Frenzy Maker", "support": False}]})
        search.starved_row = {"states": {"Frenzy Charges": "x"}, "kept": True, "persistent": {},
                              "before_dps": 1.0, "dps": 50.0}
        return True

    search.starved_finish = finish
    row = inner.screen_feeder(search, seconds=5.0)
    assert len(calls) == 1
    assert {k: row["fed"][k] for k in ("states", "kept", "before_dps", "dps")} == {
        "states": ["Frenzy Charges"], "kept": ["Frenzy Maker"], "before_dps": 1.0, "dps": 50.0}


def test_screen_feeder_does_nothing_for_a_fed_or_plain_main(monkeypatch):
    search, _ = _search(monkeypatch, main="Frenzy Maker", held=("Frenzy Maker",))
    search.starved_finish = lambda deadline: pytest.fail("not starved: no trial")
    assert inner.screen_feeder(search) == {}
    monkeypatch.setattr(inner, "FREE_MAIN_FEEDERS", False)
    search, _ = _search(monkeypatch)
    search.starved_finish = lambda deadline: pytest.fail("switch off: no trial")
    assert inner.screen_feeder(search) == {}


def test_only_a_charge_blocker_lets_the_screen_try_a_feeder(monkeypatch):
    assert inner.charge_blocked_only(["Eviscerate: 1 frenzy charges per use"])
    assert not inner.charge_blocked_only(["Eviscerate: 1 frenzy charges per use", "X: and no skill of the build Strikes"])
    assert not inner.charge_blocked_only([])
    monkeypatch.setattr(inner, "FREE_MAIN_FEEDERS", False)
    assert not inner.charge_blocked_only(["Eviscerate: 1 frenzy charges per use"])
