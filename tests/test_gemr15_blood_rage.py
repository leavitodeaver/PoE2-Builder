"""R10 GEMR15: Blood Rage (r10_gemr1.BLOOD_RAGE's note): each use consumes all Rage, 5% Surpassing a Rage consumed to
gain a Frenzy Charge; its Frenzy gains reach the charge model through Build.consume_gains."""
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import conditions, r10_gemr1 as g

DESC = "Overcome the fury of battle to consume all your current Rage to gain Frenzy Charges."


def test_blood_rage_frenzy_rate():
    assert g.BLOOD_RAGE_PER_RAGE == 0.05  # (blood_rage_surpassing_chance_%_to_gain_frenzy_charge_per_rage_consumed 5)
    assert g.blood_rage_frenzy(30, 0.125) == pytest.approx(0.1875)  # (1.5 charges a use, a use every 8 s)
    assert g.blood_rage_frenzy(0, 0.125) == 0.0 and g.blood_rage_frenzy(30, 0) == 0.0


def test_blood_rage_gains(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    build = SimpleNamespace(blood_rage=(30.0, 0.125, "Blood Rage pressed 0.125/s"),
                            ctx=SimpleNamespace(all_gems={"Blood Rage": {"description": DESC}}))
    got = g.blood_rage_gains(build)
    assert list(got) == [DESC] and got[DESC][0] == pytest.approx(0.1875)
    build.blood_rage = None
    assert g.blood_rage_gains(build) == {}
    build.blood_rage = (30.0, 0.125, "")
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.blood_rage_gains(build) == {}


def test_blood_rage_line_reads_the_gain(monkeypatch):
    """The charge reader takes the description's rate from _consume_gains (not the 0-a-consume note)."""
    monkeypatch.setattr(rules10, "on", lambda: True)
    got = conditions._charge_rate(DESC, "Frenzy", {"_consume_gains": {DESC: (0.1875, "Blood Rage")}, "Speed": 1.0})
    assert got is not None and got[0] == pytest.approx(0.1875)


def test_blood_rage_consumes_rage():
    """Rage built from 0 at the net gain between uses (rage_on_shift, as Dreadroar): 30 held steady, 10/s net, a use
    every 8 s: 3 s to fill, 30 consumed a use, (30 x 6.5) / 8 held on average."""
    held, consumed = conditions.rage_on_shift(30.0, 10.0, 0.125)
    assert consumed / 0.125 == pytest.approx(30.0)
    assert held == pytest.approx(30.0 * (8 - 1.5) / 8)


def test_blood_rage_text_is_a_generator_not_a_consumer():
    """conditions._consumer's consume clause stops at 'gain' (GEMR15): Blood Rage's line no longer reads as spending."""
    import re
    consumer = re.compile(conditions._consumer("frenzy charges?"), re.I)
    generator = re.compile(conditions._gen("frenzy charges?"), re.I)
    assert generator.search(DESC) and not consumer.search(DESC)
    assert consumer.search("Consume a Frenzy Charge to gain Onslaught")  # (a consumer that gains something else)
    assert consumer.search("Consume all Frenzy Charges to envelop your Sword with wind")
