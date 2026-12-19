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


def test_an_unfed_meta_fed_later_says_its_rate_not_zero(monkeypatch):
    """(POE2T33382: run1 + Lightning Coil) the seed read 0 Energy, the final build's charms trigger the spell 0.027/s:
    the note gives that rate, never "0 times"."""
    from builder.search import models
    from tests.test_roles1 import SeedStandIn

    monkeypatch.setattr(models, "energy_gain", lambda meta, stats, main, skill=None:
                        (0.0, "no charm is used against a boss: no Energy"))
    g = SeedStandIn({"Arc": (10.0, {})})
    group = {"index": 3, "gems": [{"name": "Cast on Charm Use", "support": False}]}
    assert g.seed_unfed_spell(group, ["Cast on Charm Use"], [(9.0, "Arc")], 10.0) == "Arc"
    g.build.trigger_rates = {"Arc": 0.027}
    g.build.groups = lambda: [{"index": 3, "gems": [{"name": "Cast on Charm Use"}, {"name": "Arc"}]}]
    note = g.role_notes()[0]
    assert "holds Arc, triggered 0.027 times a second" in note and "0 times in this build" not in note
    g.build.trigger_rates = {}
    assert "triggers 0 times in this build" in g.role_notes()[0]
