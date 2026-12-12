"""(SEARCHB31) The charge-source screen (Conditions.could_source) offers the 1.0 notable Infusion of Power ("Gain a Power
Charge when you consume an Elemental Infusion") as a Power Charge source: its rate reads the build's Infusions consumed,
which the screen's fixed test stats lacked (0), so it was never given a real trial. The real trial still decides. Pure."""
from types import SimpleNamespace

from builder.search import sources
from builder.search.conditions import Conditions


def _cond(var):
    return next(c for c in sources.CONDITIONS if c.var == var)


def test_infusion_of_power_is_a_power_charge_candidate():
    me = SimpleNamespace(main_types=set())
    line = "Gain a Power Charge when you consume an Elemental Infusion"
    assert Conditions.could_source(me, _cond("overridePowerCharges"), line)
    assert not Conditions.could_source(me, _cond("overrideFrenzyCharges"), line)


def test_an_unmodelled_event_still_is_not():
    me = SimpleNamespace(main_types=set())
    assert not Conditions.could_source(me, _cond("overridePowerCharges"),
                                       "20% chance to gain a Power Charge when your Shades die")
