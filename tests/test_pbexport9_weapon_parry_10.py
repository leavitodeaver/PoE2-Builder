"""PBEXPORT9 (ITEMS26's routed UNDERCOUNT): 1.0's Flourished / Balanced Longsword and Parrying Dagger grant their OWN
Parry (ParrySwordTwoHandPlayer / ParryDaggerPlayer, game 27464856), which PoB's 1.0 export lacks: PoB's only Parry is
the buckler's, a shieldAttack, so the weapon's granted Parry was disabled. engine/data10_patch.lua adds the game's
weapon Parry skills from engine/data10_parry.lua (tools/pbexport/weapon_parry10.py); engine/bridge.lua gives an item
on those bases its weapon's Parry, and lets the off-hand dagger's past PoB's shield check.
Real-PoB probes POE2T29535 / POE2T29536 (scratch/pbexport9/probe_parry.py)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / "data" / "game-27464856"


def test_the_committed_lua_is_the_generators_output(tmp_path):
    if not (GAME / "tables" / "GrantedEffects.json").exists():
        pytest.skip("no game-27464856 dump")
    out = tmp_path / "parry.lua"
    subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "tools" / "pbexport" / "weapon_parry10.py"),
                    "--game", str(GAME), "--out", str(out)], check=True, capture_output=True)
    want = (ROOT / "engine" / "data10_parry.lua").read_text(encoding="utf-8")
    assert out.read_text(encoding="utf-8") == want


def test_the_lua_holds_the_games_tables():
    text = (ROOT / "engine" / "data10_parry.lua").read_text(encoding="utf-8")
    # level 20: two-hand sword 1.45, dagger 0.87 (the buckler's 1.71); level 1: 0.5 / 0.3
    assert '["ParrySwordTwoHandPlayer"]' in text and '["ParryDaggerPlayer"]' in text
    sword, dagger = text.split('["ParryDaggerPlayer"]')
    assert "[1] = 0.5," in sword and "[20] = 1.45," in sword and "offHand = false" in sword
    assert "[1] = 0.3," in dagger and "[20] = 0.87," in dagger and "offHand = true" in dagger
    assert 'bases = { "Balanced Longsword", "Flourished Longsword" }' in sword
    assert 'bases = { "Parrying Dagger" }' in dagger
    for part in (sword, dagger):
        assert '"ShieldSkill"' in part.split("dropTypes")[1].split("}")[0]
        assert "critChance = {  }" in part  # (no AttackCritChance: the weapon's own crit)


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob import data10
    from builder.pob.engine import PobEngine

    if not data10.active():
        pytest.skip("no live 1.0 overlay")
    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _rare(name, base, implicits):
    return "\n".join(["Rarity: Rare", name, base, "Item Level: 82", f"Implicits: {len(implicits)}", *implicits])


def _parry(engine, items):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    for slot, raw in items:
        engine.call("equip", slot=slot, fields=[], raw=raw)
    rows = [s for s in engine.call("activeSkills")["skills"] if s.get("name") == "Parry"]
    stats = {}
    for g in engine.call("groups")["groups"]:
        if any((x or {}).get("name") == "Parry" for x in g.get("gems") or []):
            engine.call("setGroup", index=g["index"], main=True)
            stats = engine.call("stats", fields=["CritChance", "MainHand.PhysicalHitAverage",
                                                 "OffHand.PhysicalHitAverage", "TotalDPS"])
    return [(r.get("skillId"), r.get("disabled")) for r in rows], stats


def test_pob_gives_each_weapon_its_own_parry(engine):
    grant = ["Grants Skill: Parry"]
    rows, sword = _parry(engine, [("Weapon 1", _rare("S", "Flourished Longsword", grant))])
    assert rows == [("ParrySwordTwoHandPlayer", False)]
    # the sword's 45-60 at the level-1 table's 0.50 (the buckler's 0.65), its own 5% crit
    assert sword["CritChance"] == 5 and float(sword["MainHand.PhysicalHitAverage"]) > 0
    rows, dagger = _parry(engine, [("Weapon 1", _rare("M", "Shortsword", [])),
                                   ("Weapon 2", _rare("D", "Parrying Dagger", grant))])
    assert rows == [("ParryDaggerPlayer", False)]
    assert dagger["CritChance"] == 15 and float(dagger["OffHand.PhysicalHitAverage"]) > 0  # (the dagger's own crit)
    assert "MainHand.PhysicalHitAverage" not in dagger  # (an off-hand attack alone)
    # the two tables' ratio at level 1, each on its own weapon's 52.5 / 31.5 average
    ratio = (float(sword["MainHand.PhysicalHitAverage"]) / 52.5) / (float(dagger["OffHand.PhysicalHitAverage"]) / 31.5)
    assert ratio == pytest.approx(0.5 / 0.3, rel=0.02)


def test_the_dagger_in_the_main_hand_and_a_buckler_stay_as_they_were(engine):
    grant = ["Grants Skill: Parry"]
    rows, _ = _parry(engine, [("Weapon 1", _rare("D", "Parrying Dagger", grant)), ("Weapon 2", _rare("M", "Shortsword", []))])
    assert rows == [("ParryDaggerPlayer", True)]  # (the game grants it in the off hand only)
    rows, _ = _parry(engine, [("Weapon 1", _rare("M", "Shortsword", [])), ("Weapon 2", _rare("B", "Leather Buckler", grant))])
    assert rows == [("ParryPlayer", False)]
