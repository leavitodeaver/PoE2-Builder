"""MECHR27 (GEMR26's note 1): Flicker Strike spends every Power Charge held a use (conditions.CONSUMES_ALL)."""
from __future__ import annotations

import pytest

from builder.search import conditions as c


def test_flicker_is_a_power_consume_all_skill():
    assert c.FLICKER_STRIKE in c.CONSUMES_ALL["Power"]
    assert "Charged Staff" in c.CONSUMES_ALL["Power"]  # (the others kept)


def test_flicker_spends_what_the_others_leave():
    # 2 Power Charges made a second, another consumer 0.5 uses/s; Flicker 1 use/s, at most 3 held
    got = c.consume_all_split({"Other": 0.5, c.FLICKER_STRIKE: 1.0}, "Power", 2.0, 3.0)
    spent, presses, how = got[c.FLICKER_STRIKE]
    assert spent == pytest.approx(1.5) and presses == 1.0
    assert "spends all your Power Charges" in how
    # capped by its presses x the maximum held
    spent, _, _ = c.consume_all_split({c.FLICKER_STRIKE: 0.2}, "Power", 2.0, 3.0)[c.FLICKER_STRIKE]
    assert spent == pytest.approx(0.6)
