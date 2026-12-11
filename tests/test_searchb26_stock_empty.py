"""SEARCHB26 (GGG2 via the manager 11 Dec 03:48): with every flask and charm slot EMPTY, Charges.of still reads the fight
length (flasks.STOCK_EMPTY), from the build's own Full DPS and never by a PoB call, so a candidate flask's starting stock
counts. Before, the fight stayed 0 and on a build with no other charge source every flask read up 0% of the fight (bt02,
POE2T17074). Pure: a stand-in build."""
import types

import pytest

from builder.search import bosses, conditions, flasks


class StubBuild:
    ctx = types.SimpleNamespace(request=types.SimpleNamespace(boss=None))
    extra_stats: dict = {}

    def __init__(self, stats=None, equipped=None):
        self.stats = stats if stats is not None else {}
        self.equipped = equipped or {}
        self.objective = None
        self.commits = 1
        self.calls = []

    def call(self, method, **_):
        self.calls.append(method)
        if method == "sourceLines":
            return {"lines": []}
        assert method == "chargeGain", f"no PoB call expected: {method}"
        return {"active": {}}


def pool() -> float:
    return conditions.boss_pool(bosses.of({"_boss": bosses.DEFAULT}).name)


def test_plain_fight_reads_the_stats_without_a_pob_call():
    build = StubBuild({"FullDPS": 1000.0})
    seconds, how = flasks.fight_length(build, None, plain=True)
    assert seconds == pytest.approx(min(pool() / 1000.0, flasks.FIGHT_CAP))
    assert build.calls == []


def test_plain_fight_without_a_dps_is_no_fight():
    build = StubBuild({})
    assert flasks.fight_length(build, None, plain=True)[0] == 0.0
    assert build.calls == []


def test_empty_slots_read_the_fight(monkeypatch):
    monkeypatch.setattr(flasks, "STOCK_EMPTY", True)
    gain = flasks.Charges.of(StubBuild({"FullDPS": 1000.0}))
    assert gain.fight == pytest.approx(min(pool() / 1000.0, flasks.FIGHT_CAP)) and gain.fight > 0
    info = {"kind": "Flask", "chargesMax": 60, "chargesUsed": 20}
    assert flasks.stock_charges(info, gain) > 0  # (the starting stock now counts)


def test_switch_off_is_the_old_reading(monkeypatch):
    monkeypatch.setattr(flasks, "STOCK_EMPTY", False)
    gain = flasks.Charges.of(StubBuild({"FullDPS": 1000.0}))
    assert gain.fight == 0.0
