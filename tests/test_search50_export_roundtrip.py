"""SEARCH50 (b15's POE2T0573, probe POE2T0100): an exported code must reload to the same build. PoB's Save writes only
config inputs that differ from their default and skips nil, and its Load puts every default back; bridge.setConfig
switched an option off by setting it to nil, so a check PoB defaults ON (inDemonForm and 14 more) read OFF in our
engine and came back ON in the code the user pastes (b15: Full DPS 328,194 here, 429,275 after the reload). The bridge
now stores an explicit false for those. Real PoB."""
import re
from pathlib import Path

import pytest

FIXTURE = Path(__file__).parent / "fixtures" / "codes" / "b15_0573_delivered.txt"


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def default_on_checks() -> list[str]:
    """PoB's own config checks with defaultState = true (Modules/ConfigOptions.lua)."""
    from builder import POB_DIR

    text = (POB_DIR / "src" / "Modules" / "ConfigOptions.lua").read_text(encoding="utf-8")
    return [m.group(1) for line in text.splitlines()
            if 'type = "check"' in line and "defaultState = true" in line
            for m in [re.search(r'var = "([^"]+)"', line)] if m]


def reload(engine) -> dict:
    """Export the build, load the export, and return its config inputs."""
    xml = engine.call("exportXml")["xml"]
    engine.call("loadXml", xml=xml)
    return engine.call("getConfig")["input"]


def test_b15_with_demon_form_switched_off_reloads_to_the_same_numbers(engine):
    from builder.pob import codes

    engine.call("loadXml", xml=codes.decode(FIXTURE.read_text(encoding="utf-8").strip()))
    engine.call("setConfig", vars={"inDemonForm": False})
    before = engine.call("facts", fields=["FullDPS", "CombinedDPS", "LifeRegenRecovery"])["stats"]
    config = reload(engine)
    after = engine.call("facts", fields=["FullDPS", "CombinedDPS", "LifeRegenRecovery"])["stats"]
    assert config.get("inDemonForm") is False
    assert after == before
    # (and switched on, which is PoB's default, it stays on)
    engine.call("setConfig", vars={"inDemonForm": True})
    on = engine.call("facts", fields=["FullDPS"])["stats"]
    assert reload(engine).get("inDemonForm") is True
    assert engine.call("facts", fields=["FullDPS"])["stats"] == on
    assert on["FullDPS"] != before["FullDPS"]  # (the box moves this build's numbers: the test would catch a loss)


def test_every_check_pob_defaults_on_stays_off_through_a_reload(engine):
    from builder.pob import codes

    names = default_on_checks()
    assert "inDemonForm" in names and len(names) >= 10
    engine.call("loadXml", xml=codes.decode(FIXTURE.read_text(encoding="utf-8").strip()))
    engine.call("setConfig", vars={name: False for name in names})
    config = reload(engine)
    assert {name: config.get(name) for name in names} == {name: False for name in names}


def test_a_number_set_to_zero_away_from_its_default_stays_zero(engine):
    from builder.pob import codes

    engine.call("loadXml", xml=codes.decode(FIXTURE.read_text(encoding="utf-8").strip()))
    engine.call("setConfig", vars={"purpleFlameStacks": 0})  # (ConfigOptions.lua: defaultState = 10)
    assert reload(engine).get("purpleFlameStacks") == 0
    engine.call("setConfig", vars={"purpleFlameStacks": 10})
    assert reload(engine).get("purpleFlameStacks") == 10


def test_a_check_pob_defaults_off_is_still_cleared_to_unset(engine):
    from builder.pob import codes

    engine.call("loadXml", xml=codes.decode(FIXTURE.read_text(encoding="utf-8").strip()))
    engine.call("setConfig", vars={"usePowerCharges": True})
    engine.call("setConfig", vars={"usePowerCharges": False})
    assert "usePowerCharges" not in engine.call("getConfig")["input"]
    assert not reload(engine).get("usePowerCharges")
