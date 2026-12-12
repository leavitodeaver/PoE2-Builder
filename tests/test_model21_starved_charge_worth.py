"""R10 MODEL21 (SEARCHB30's routed note): a charge a model consumes through the charge model's flow (Raise Zombie's
Power Charges) is valued in Sources.worth by a resolved what-if with every consumer fed (build.charge_fed), put back
after; and conditions.charges_reaching gives a fed consumer all it asks. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions, sources


def test_a_fed_consumer_gets_all_it_asks():
    build = SimpleNamespace(charge_wanted={"Power": {"Raise Zombie": 0.5}}, charge_flow={"Power": (0.1, "x")})
    assert conditions.charges_reaching(build, "Power", "Raise Zombie")[0] == pytest.approx(0.1)
    build.charge_fed = {"Power": True}
    rate, how = conditions.charges_reaching(build, "Power", "Raise Zombie")
    assert rate == pytest.approx(0.5) and "what-if" in how
    assert conditions.charges_reaching(build, "Power", "Fireball")[0] == 0.0  # (not a consumer: still 0)


class _Build:
    def __init__(self):
        self.charge_wanted = {"Power": {"Raise Zombie": 0.5}}
        self.charge_flow = {"Power": (0.0, "no source")}
        self.score, self.config, self.restored = 1.0, {}, False

    def call(self, method, **kw):
        return {"PowerChargesMax": 3}

    def set_config(self, values):
        self.config.update(values)

    def snapshot(self):
        return {"score": self.score}

    def restore(self, snap):
        self.score, self.restored = snap["score"], True


def _sources(build, resolve):
    s = object.__new__(sources.Sources)
    s.build, s.resolve, s.tree = build, resolve, SimpleNamespace(round=0)
    s.possible = lambda condition: True
    return s


def test_the_starved_what_if_resolves_with_the_consumer_fed_and_puts_everything_back():
    build = _Build()
    seen = {}

    def resolve():
        seen["fed"] = dict(build.charge_fed)
        seen["rate"] = conditions.charges_reaching(build, "Power", "Raise Zombie")[0]
        build.score = 1.2

    s = _sources(build, resolve)
    condition = SimpleNamespace(var="overridePowerCharges")
    gain = s.starved_charge_gain(condition, "Power", 1.0)
    assert gain == pytest.approx(0.2)
    assert seen == {"fed": {"Power": True}, "rate": pytest.approx(0.5)}
    assert build.config == {"usePowerCharges": True, "overridePowerCharges": 3}
    assert build.restored and build.score == 1.0 and build.charge_fed == {}


def test_no_starved_consumer_leaves_worths_own_what_if():
    build = _Build()
    build.charge_flow = {"Power": (0.5, "enough")}
    s = _sources(build, lambda: pytest.fail("no resolve"))
    assert s.starved_charge_gain(SimpleNamespace(var="overridePowerCharges"), "Power", 1.0) is None
