"""ROLES7 (row 2, POE2T33386): a consume-all skill's charge-fed press rate reads the maximum held from PoB when
build.stats (the objective's fields only) doesn't carry it; before, the maximum read 1 and the rate tried was that many
times too high (Slicing Winds: 0.18/s for 3 held, a loss the press round dropped)."""
from types import SimpleNamespace

import pytest

from builder.search import inner

SW = "Slicing Winds"


class _Build(SimpleNamespace):
    def call(self, name, **kw):
        assert name == "stats" and kw.get("fields") == ["FrenzyChargesMax"]
        return {"FrenzyChargesMax": self.pob_most}


def test_the_maximum_comes_from_pob_when_the_stats_lack_it():
    build = _Build(consume_all_left={"Frenzy": {SW: 0.1823}}, stats={"FullDPS": 1.0}, pob_most=3)
    rate, how = inner.charge_fed_rate(build, SW)
    assert rate == pytest.approx(0.0608, abs=1e-4) and "/ 3 held" in how


def test_the_stats_maximum_is_used_first_and_a_missing_engine_reads_one():
    build = _Build(consume_all_left={"Frenzy": {SW: 0.3}}, stats={"FrenzyChargesMax": 5}, pob_most=99)
    assert inner.charge_fed_rate(build, SW)[0] == pytest.approx(0.06)
    bare = SimpleNamespace(consume_all_left={"Frenzy": {SW: 0.3}}, stats={})
    assert inner.charge_fed_rate(bare, SW)[0] == pytest.approx(0.3)  # (no engine: the old floor of 1)
