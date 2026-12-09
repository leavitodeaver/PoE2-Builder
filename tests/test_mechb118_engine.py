"""MECHB118 on real PoB (AUDIT65 A65-50 (b) / (c)): under the 1.0 rules the Infernal Hound (Loyal Hellhound, Infernalist
node 17754) is no Companion (1.0.0 line 754): the bridge's installNotCompanions takes its Companion / CreatesCompanion
types off, so activeSkills' companion flag is gone AND PoB's own "Companions ..." mods (ModParser addToMinionTag
SkillType CreatesCompanion) no longer reach its damage; under the 0.5 rules both stay. One engine per rule set: the
rule is read when the bridge loads."""
import os

import pytest

from builder.search import models

HOUND_NODE = 17754  # Loyal Hellhound (TreeData 0_5): "Grants Skill: Summon Infernal Hound"
LINE = "Companions deal 1% increased Damage"


def hound_reading(rules: str) -> tuple[bool, float, float]:
    """(companion flag, the hound's Minion.TotalDPS, the same with "Companions deal 50% increased Damage")."""
    import faulthandler

    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    old = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = rules
    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    try:
        engine = PobEngine()
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("setClass", className="Witch", ascendancy="Infernalist")
        engine.call("allocate", add=[HOUND_NODE], fields=[])
        row = next(s for s in engine.call("activeSkills")["skills"] if s["name"] == "Summon Infernal Hound")
        group = next(g for g in engine.call("groups")["groups"]
                     if any(x["name"] == "Summon Infernal Hound" for x in g["gems"]))
        engine.call("setGroup", index=group["index"], main=True, fullDPS=True, fields=[])
        engine.call("setAssumptions", mods=[], fields=[])
        base = models.number(engine.call("stats", fields=["Minion.TotalDPS"]).get("Minion.TotalDPS"))
        engine.call("setAssumptions", mods=[models.line(LINE, 50.0)], fields=[])
        more = models.number(engine.call("stats", fields=["Minion.TotalDPS"]).get("Minion.TotalDPS"))
        print(f"MECHB118 hound rules {rules}: companion {row.get('companion')}, Minion.TotalDPS {base} -> {more}")
        return bool(row.get("companion")), base, more
    finally:
        if old is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = old
        if enabled:
            faulthandler.enable()


def test_infernal_hound_is_no_companion_in_pob_under_1_0():
    companion, base, more = hound_reading("1.0")
    assert not companion and base > 0 and more == pytest.approx(base)


def test_infernal_hound_stays_a_companion_under_0_5():
    companion, base, more = hound_reading("0.5")
    assert companion and base > 0 and more > base * 1.2
