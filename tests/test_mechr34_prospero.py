"""MECHR34: Prospero's Due (Delirium anoint): a consume-all of Power Charges at each Shade made (the charge model's
sawtooth, conditions.PROSPERO), its charges a creation as extra Shades (stealth.prospero_extra), and its "N% chance to gain
a Power Charge when your Shades die" refeed at the Shades ending a second (READING: an expiring Shade dies)."""
from types import SimpleNamespace

import pytest

from builder.preview import stealth
from builder.search import conditions

CONSUME = ("When you create a Shade consume all your Power Charges to create an additional Shade per Power Charge "
           "consumed")
REFEED = "20% chance to gain a Power Charge when your Shades die"


def test_lines_read():
    assert conditions.PROSPERO_CONSUME.match(CONSUME)
    assert conditions.PROSPERO_REFEED.match(REFEED).group(1) == "20"
    assert conditions.PROSPERO in conditions.CONSUMES_ALL["Power"]


def test_refeed_at_the_shades_ending():
    rate, how = conditions._charge_rate(REFEED, "Power", {"_shade_flow": (0.5, 1.0, "flow")})
    assert rate == pytest.approx(0.2) and "READING" in how
    assert conditions._charge_rate(REFEED, "Power", {})[0] == 0.0
    assert conditions._charge_rate(REFEED, "Frenzy", {"_shade_flow": (0.5, 1.0, "")}) is None


def test_charge_model_consumes_all_at_each_shade():
    held = conditions._charges_held("Power")
    stats = {"PowerChargesMax": 3, "PowerChargesDuration": 15,
             "_consumers": {"Power": {conditions.PROSPERO: 0.25}}}  # (a Shade every 4 s)
    count, basis = held(["Gain a Power Charge every 2 seconds"], stats)
    spend = stats["_consume_all"]["Power"][conditions.PROSPERO]
    assert spend[0] == pytest.approx(0.5) and spend[1] == pytest.approx(0.25)  # (2 a Shade: the gains between)
    assert count == pytest.approx(1.0)  # (climbing 0 -> 2 over the 4 s)
    assert "Prospero's Due (each Shade made) consume all every 4 s" in basis


def test_extra_shades_from_the_spend(monkeypatch):
    build = SimpleNamespace(consume_all={"Power": {conditions.PROSPERO: (0.5, 0.25, "spend")}},
                            call=lambda *a, **k: {"PowerChargesMax": 3})
    per, how = stealth.prospero_extra(build, [CONSUME])
    assert per == pytest.approx(2.0) and "+2.00 Shade(s) a creation" in how
    assert stealth.prospero_extra(build, ["something else"]) == (0.0, "")
    none = SimpleNamespace(consume_all={}, call=lambda *a, **k: {"PowerChargesMax": 3})
    per, how = stealth.prospero_extra(none, [CONSUME])
    assert per == 0.0 and "no Power Charges consumed" in how


def test_shade_counts_take_the_extra_shades():
    assert stealth.shades_alive(4.0, seconds=6.0, limit=3) == 2
    assert stealth.shades_alive(4.0, seconds=6.0, limit=3, per=3.0) == 3.0  # (6 made, the limit 3)
    assert stealth.shades_alive(4.0, seconds=6.0, limit=5, per=1.5) == pytest.approx(3.0)
    one = stealth.shades_at_ambush_per(4.0, 1.0, 0.0, 0, per=1.0, limit=5, seconds=6.0)
    two = stealth.shades_at_ambush_per(4.0, 1.0, 0.0, 0, per=2.0, limit=5, seconds=6.0)
    half = stealth.shades_at_ambush_per(4.0, 1.0, 0.0, 0, per=1.5, limit=5, seconds=6.0)
    assert two == pytest.approx(2 * one) and half == pytest.approx((one + two) / 2)
