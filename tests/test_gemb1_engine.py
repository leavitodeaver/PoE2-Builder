"""R10 GEMB1: real-PoB check of bridge.lua's 1.0 data patch (1.0.0 line 680): Mirage Archer's alternate-quality
reservation efficiency is +1% a quality point under the 1.0 rules (PoB's 0.5 data: +2%). The engine reads POE2_RULES
when it boots, so this file's engine boots with the rules as the run's environment sets them (1.0 by default)."""

from __future__ import annotations

import faulthandler

import pytest

from builder import rules10


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_mirage_archer_alternate_quality_follows_the_rules(engine):
    got = engine.lua.run("local s = data.skills.MetaMirageArcherPlayer; return tostring(s.altQualityStats[1][1]) .. "
                         "'=' .. tostring(s.altQualityStats[1][2])", "gemb1_mirage")
    text = b"".join(got).decode() if isinstance(got, list) else str(got)
    assert text == ("base_reservation_efficiency_+%=1" if rules10.on() else "base_reservation_efficiency_+%=2")
