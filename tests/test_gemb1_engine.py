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


def test_the_gem2_supports_are_pobs_own_and_the_preview_adds_no_second_copy(engine):
    """(1.0.0 lines 1090, 1116, 1132-1133) The four supports_gem2.json rows. (E0, 25 Dec) PoB's live data holds these gems
    itself, so the installer (one Lua error would stop every preview gem) skips them: one gem a name, never two."""
    from builder import preview
    from builder.preview.lua import installer

    engine.lua.run(installer(), "preview_1_0")
    ids = ("PreviewSupportAmplificationPlayer", "PreviewSupportOpenWoundPlayer", "PreviewSupportOpenWoundPlayerTwo",
           "PreviewSupportFromTheIcyBrinkPlayer")
    names = [r["name"] for r in preview.gem_rows() if r["grantedEffectId"] in ids]
    assert len(names) == 4 and all(engine.call("findGems", names=[n])[n] for n in names)
    code = "local ids, names, out = { }, { }, { } "
    code += "".join(f"ids[{i!r}] = true " for i in ids) + "".join(f"names[{n!r}] = true " for n in names)
    code += ("for id in pairs(data.skills) do if ids[id] then out[#out + 1] = id end end "
             "local seen = { } for _, gem in pairs(data.gems) do if names[gem.name] then seen[gem.name] = (seen[gem.name] or 0) + 1 end end "
             "for name, n in pairs(seen) do if n ~= 1 then out[#out + 1] = name .. '=' .. n end end return table.concat(out, ',')")
    got = engine.lua.run(code, "gemb1_install")
    assert (b"".join(got).decode() if isinstance(got, list) else str(got)) == ""
