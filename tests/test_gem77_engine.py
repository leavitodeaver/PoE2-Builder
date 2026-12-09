"""GEM77 (R10): 1.0's wider support types, set in the bridge (engine/bridge.lua GEM77_WIDER_SUPPORTS_10, wrapping PoB's
calcLib.canGrantedEffectSupportActiveSkill, the one check behind both the search's offers and PoB's calc): Derange can
support Channelled skills (1.0.0 line 1228), Ice Bite I / II skills you Trigger yourself (lines 1268, 1269). Real PoB,
under the 1.0 rules (the engine reads POE2_RULES from its own process environment: skipped when it says 0.5)."""

from __future__ import annotations

import faulthandler
import os

import pytest

pytestmark = pytest.mark.skipif((os.environ.get("POE2_RULES") or "1.0").strip() == "0.5",
                                reason="the bridge's 1.0 support types are off under POE2_RULES=0.5")


@pytest.fixture(scope="module")
def engine():
    from builder import ROOT
    from builder.pob import codes
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    pob = PobEngine()
    code = (ROOT / "benchmarks" / "reference" / "2b75c.txt").read_text(encoding="utf-8").strip()
    pob.call("loadXml", xml=codes.decode(code))
    yield pob
    if enabled:
        faulthandler.enable()


def _candidates(engine, text: str, name: str) -> set[str]:
    engine.call("addSkillGroup", text=text)
    group = next(g for g in reversed(engine.call("groups")["groups"]) if any(x["name"] == name for x in g["gems"]))
    return set(engine.call("supportCandidates", group=group["index"])["names"])


def test_derange_supports_a_channelled_skill_in_1_0(engine):
    # (PoB 0.5's SupportDerangePlayer excludes SkillType.Channel: Incinerate, a Channelled Fire DoT spell, got none)
    assert "Derange" in _candidates(engine, "Incinerate 20/0 1", "Incinerate")


def test_ice_bite_supports_a_triggered_spell_in_1_0(engine):
    # (Cast on Critical adds SkillType.Triggered to Comet; PoB 0.5's Ice Bite I / II exclude it)
    names = _candidates(engine, "Cast on Critical 20/0 1\nComet 20/0 1", "Comet")
    assert {"Ice Bite I", "Ice Bite II"} <= names
