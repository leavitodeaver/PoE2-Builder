"""AUDIT65 A65-12(b) / A65-50(a): engine/bridge.lua has ONE rules10_on() (the Lua copy of builder/rules10.py on()), and
no other Lua line reads POE2_RULES itself."""
from __future__ import annotations

import faulthandler
import re
from pathlib import Path

import pytest

from builder import rules10

BRIDGE = Path(__file__).resolve().parents[1] / "engine" / "bridge.lua"


def test_bridge_reads_the_rules_switch_in_one_place():
    text = BRIDGE.read_text(encoding="utf-8")
    assert len(re.findall(r'os\.getenv\("POE2_RULES"\)', text)) == 1
    assert len(re.findall(r"^function rules10_on\(", text, re.M)) == 1


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_lua_switch_agrees_with_python(engine):
    for value, on in (("1.0", True), ("0.5", False), (" 0.5 ", False), ("", True), ("0.6", True)):
        assert engine.call("rules10", value=value)["on"] is on, value
    assert engine.call("rules10")["on"] is rules10.on()
