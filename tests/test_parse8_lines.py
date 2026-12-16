"""PARSE8: the 1.0 item lines lane (Sorrowshroud's infinite Shades)."""
from __future__ import annotations

import math

import pytest

from builder.preview import stealth


class _Build:
    def __init__(self, texts):
        self.texts = texts

    def call(self, name, **_):
        assert name == "sourceLines"
        return {"lines": [{"text": t, "source": "item:Body Armour"} for t in self.texts]}


def test_infinite_shade_duration_fills_the_shade_limit():
    seconds, part, how = stealth.shade_inputs(_Build(["Shade duration is infinite"]))
    assert math.isinf(seconds) and part == stealth.SHADE_DAMAGE and "Shade Limit binds" in how
    assert stealth.shade_inputs(_Build(["+10 to Strength"]))[0] == stealth.SHADE_SECONDS
    # one Shade every 10 s: 1 alive at 6 s, the whole limit when they never expire
    assert stealth.shades_alive(10, 6.0) == 1 and stealth.shades_alive(10, math.inf) == 3
    assert stealth.shades_alive(10, math.inf, limit=5) == 5 and stealth.shades_alive(0, math.inf) == 0
    # no Hits: the limit; Hits still kill them (one Hit each, a Hit before every Ambush: none)
    assert stealth.shades_at_ambush(10, 1, 0, 0, seconds=math.inf) == 3.0
    assert stealth.shades_at_ambush(10, 1, 1000, 1000, seconds=math.inf) == pytest.approx(3.0)
    assert stealth.shades_at_ambush(1, 0.5, 0.5, 1, seconds=math.inf) == 0.0
    assert stealth.shades_at_ambush(10, 1, 3, 3, seconds=math.inf) >= stealth.shades_at_ambush(10, 1, 3, 3)
