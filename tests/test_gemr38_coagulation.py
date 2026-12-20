"""GEMR38 (the manager 17 Dec 07:18 from MECHR21, an UNDERCOUNT): Coagulation's Bleeding Magnitude reaches gem-10's
Blood Ground makers (Blood Pool, Vaal Standard's Blood Fields), and Blood Pool's ground is published. Pure."""
from types import SimpleNamespace

import pytest

from builder.search import mechr1, r10_gemr1 as g

LINE = "Increases and reductions to Magnitude of Bleeding also apply to Blood Ground damage over time"


def _build(inc):
    return SimpleNamespace(call=lambda what, **kw: {mechr1.BLEED_MAGNITUDE_INC_FIELD: inc} if what == "stats" else {})


def test_coagulation_reads_the_builds_bleed_magnitude():
    assert mechr1.COAGULATION_LINE.match(LINE)
    f, how = g.coagulation_for(_build(40.0), [LINE])
    assert f == pytest.approx(1.4) and "Coagulation" in how
    assert g.coagulation_for(_build(40.0), ["something else"]) == (1.0, "")


def test_blood_pool_takes_the_scale_and_publishes_its_ground():
    plain, notes = g.blood_pool_model(100.0, 4.0, 0.125, "disks", 0.0)
    assert plain == pytest.approx(50.0) and notes[0]["ground"] == (100.0, 0.5)
    scaled, notes = g.blood_pool_model(100.0, 4.0, 0.125, "disks", 0.0, None, (1.4, "Coagulation: x1.40"))
    assert scaled == pytest.approx(70.0) and notes[0]["ground"] == pytest.approx((140.0, 0.5))
    assert "Coagulation" in notes[0]["basis"]
