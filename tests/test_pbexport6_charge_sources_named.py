"""PBEXPORT6 (BUILDTEST6 bt20 via the manager 13 Dec 15:40): a charge consumer's row names the charge's SOURCES.
bt20's Raise Zombie (the 1.0 overlay ON) read '0.35/s Power Charges made' with no source named: the 0.352/s was
Lingering Illusion's Power Charge Remnants at THE USER's ruled rate (a dodge-roll copy destroyed every 5 s, 1.76
Remnants each: assumptions.REMNANT_SOURCES), whose description is the same in PoB's 0.5 data and in the 1.0 overlay
(checked: vendor act_int.lua 14480 and the 27353744 overlay's act_int.lua 14522, word for word). Pure (stand-in builds)."""
import types

from builder.search import conditions, models
from builder.search.assumptions import REMNANT_SOURCES

LINGERING = ("While active, creates a short-lived illusory copy of yourself whenever you dodge roll. The copy can be "
             "damaged by enemies, and copies that are destroyed by an enemy will drop a Remnant that grants you a "
             "Power Charge on pickup.")


def _flow(lines, wanted=1.44):
    stats = {"_consumers": {"Power": {"Raise Zombie": wanted}}, "PowerChargesMax": 3}
    conditions._charges_held("Power")(lines, stats)
    return stats


def test_raise_zombie_s_power_charges_name_lingering_illusion():
    stats = _flow([LINGERING])
    flow = stats["_charge_flow"]["Power"]
    assert flow[0] == __import__("pytest").approx(REMNANT_SOURCES["Lingering Illusion"][0], rel=1e-3)
    assert conditions.FLOW_SOURCES in flow[1] and "Lingering Illusion" in flow[1].split(conditions.FLOW_SOURCES)[1]
    build = types.SimpleNamespace(charge_wanted=stats["_charge_wanted"], charge_flow=stats["_charge_flow"])
    rate, how = conditions.charges_reaching(build, "Power", "Raise Zombie")
    assert rate > 0 and "Lingering Illusion" in how and "the user's ruling" in how


def test_no_source_still_says_so():
    stats = _flow([])
    build = types.SimpleNamespace(charge_wanted=stats["_charge_wanted"], charge_flow=stats.get("_charge_flow") or {})
    rate, how = conditions.charges_reaching(build, "Power", "Raise Zombie")
    assert rate == 0.0 and "no Power Charge source" in how


def test_the_spear_reader_reads_the_consumers_not_the_sources():
    flow = (1.0, "2.00/s made, 4.00/s wanted by Storm Lance" + conditions.FLOW_SOURCES + "Explosive Spear's own line")
    assert models.explosive_spear_frenzy_throws(3.0, flow)[0] == 0.0
    flow = (1.0, "2.00/s made, 4.00/s wanted by Explosive Spear" + conditions.FLOW_SOURCES + "some source")
    assert models.explosive_spear_frenzy_throws(3.0, flow)[0] > 0
