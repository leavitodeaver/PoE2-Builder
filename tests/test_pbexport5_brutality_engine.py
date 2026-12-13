"""(PBEXPORT5; REWORK1's Brutality note via the manager 12 Dec 02:08) Brutality I's 1.0 lines over PoB's 0.5 data (bridge
BRIDGE_R10.installBrutality10): under the 1.0 rules a Lightning skill wearing it deals 50% less Elemental Damage and gains
25% of its Damage as extra Physical: x0.625 for an unscaled character (PoB takes the gain from the hit after the 50% less,
0.5 x 1.25, as it does over the overlay with the same two mods; MEDIUM, the manager's ruling 12 Dec 02:46: gained
damage keeps its source type's modifiers; RE-CHECK at 1.0 in game: x0.75 if the gain came first), where PoB's 0.5 "Deal no Elemental Damage"
left it 0. Under the 0.5 rules: 0, as before. Real PoB, PoB's own 0.5 data."""
from __future__ import annotations

import faulthandler

import pytest


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("POE2_POB_DATA", "off")
        made = PobEngine()
    yield made
    made.close()
    if enabled:
        faulthandler.enable()


def _dps(engine, text: str) -> float:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text=text, main=True)
    return engine.call("stats", fields=["TotalDPS"])["TotalDPS"]


def test_brutality_i_on_a_lightning_skill_both_rules(engine, monkeypatch):
    monkeypatch.setenv("POE2_POB_DATA", "off")
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert _dps(engine, "Spark 20/0 1\nBrutality I 1/0 1") == 0  # 0.5: Deal no Elemental Damage
    monkeypatch.setenv("POE2_RULES", "1.0")
    plain = _dps(engine, "Spark 20/0 1")
    with_it = _dps(engine, "Spark 20/0 1\nBrutality I 1/0 1")
    print("SPARK", plain, with_it, with_it / plain if plain else None)
    # 50% less Lightning, then 25% of that gained as Physical (no Physical scaling on a bare character): x0.625
    assert plain > 0 and with_it / plain == pytest.approx(0.625, abs=0.02)
