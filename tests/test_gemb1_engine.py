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


def test_the_gem2_supports_install_into_pob(engine):
    """(1.0.0 lines 1090, 1116, 1132-1133) The four supports_gem2.json rows install with the preview layer (one Lua
    error would stop every preview gem), with PoB's own require lists and constant stats."""
    from builder.preview.lua import installer

    engine.lua.run(installer(), "preview_1_0")
    got = engine.lua.run(
        "local out = { } "
        "for _, id in ipairs({ 'PreviewSupportAmplificationPlayer', 'PreviewSupportOpenWoundPlayer', "
        "'PreviewSupportOpenWoundPlayerTwo', 'PreviewSupportFromTheIcyBrinkPlayer' }) do "
        "local s = data.skills[id]; table.insert(out, id .. '=' .. tostring(s and #s.requireSkillTypes)) end "
        "local amp = data.skills.PreviewSupportAmplificationPlayer.statSets[1].constantStats[1] "
        "table.insert(out, amp[1] .. '=' .. tostring(amp[2])) return table.concat(out, ',')", "gemb1_install")
    text = b"".join(got).decode() if isinstance(got, list) else str(got)
    assert text == ("PreviewSupportAmplificationPlayer=3,PreviewSupportOpenWoundPlayer=2,PreviewSupportOpenWoundPlayerTwo=2,"
                    "PreviewSupportFromTheIcyBrinkPlayer=3,shock_effect_+%=30")
