"""(PBEXPORT11, REFBUILD1's row) 1.0 grants Parry to a One Hand Sword in the off hand (CharacterMeleeSkills: One Hand
Sword + One Hand Sword and Two Hand Sword + One Hand Sword -> SkillGemParrySword / ParrySwordPlayer; KeywordPopups Sword:
"Wielding a One-Handed Sword in your Off Hand grants Parry"). PoB's 1.0 overlay names the gem in its
CharacterMeleeSkills.lua but has no such gem or skill, so the pair's Parry was nothing and THE USER's saved Parry group
(Parry + Steadfast II + Deadly Resolve, source "Default Attack", gemId Metadata/Items/Gem/SkillGemParrySword) was
dropped at load (16 of 17 groups). engine/data10_parry.lua (tools/pbexport/weapon_parry10.py) now carries the skill and
its gem; engine/data10_patch.lua adds both; engine/bridge.lua lets its off-hand attack past PoB's shield check."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REQUEST = ROOT.parent / "refbuild1" / "work" / "out5_request.json"  # PRIVATE (THE USER's code): never committed
if not REQUEST.is_file():
    REQUEST = Path(r"C:/PROJECTS/PoE2 Builder/scratch/refbuild1/work/out5_request.json")


def test_the_lua_holds_the_dual_sword_parry_and_its_gem():
    text = (ROOT / "engine" / "data10_parry.lua").read_text(encoding="utf-8")
    part = text.split('["ParrySwordPlayer"]')[1]
    assert 'gem = { id = "Metadata/Items/Gems/SkillGemParrySword", gameId = "Metadata/Items/Gem/SkillGemParrySword", ' \
           'variantId = "ParrySword", name = "Parry", weaponPairs = 2 }' in part
    assert "offHand = true" in part and "bases = {  }" in part and "grant = nil" in part
    # game GrantedEffectStatSetsPerLevel (set 604): BaseMultiplier -6000 at level 1, 1600 at 20; no AttackCritChance
    assert "[1] = 0.4," in part and "[20] = 1.16," in part and "critChance = {  }" in part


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


def _rare(name, base):
    return "\n".join(["Rarity: Rare", name, base, "Item Level: 82", "Implicits: 0"])


def _parries(engine, items):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    for slot, raw in items:
        engine.call("equip", slot=slot, fields=[], raw=raw)
    return sorted((s.get("skillId"), bool(s.get("disabled"))) for s in engine.call("activeSkills")["skills"]
                  if s.get("name") == "Parry")


def test_two_one_hand_swords_get_the_swords_parry(engine):
    rows = _parries(engine, [("Weapon 1", _rare("A", "Shortsword")), ("Weapon 2", _rare("B", "Shortsword"))])
    assert rows == [("ParrySwordPlayer", False)]
    for g in engine.call("groups")["groups"]:
        if any((x or {}).get("name") == "Parry" for x in g.get("gems") or []):
            engine.call("setGroup", index=g["index"], main=True)
    stats = engine.call("stats", fields=["OffHand.PhysicalHitAverage", "MainHand.PhysicalHitAverage"])
    assert float(stats["OffHand.PhysicalHitAverage"]) > 0 and "MainHand.PhysicalHitAverage" not in stats


def test_a_sword_with_a_dagger_or_a_buckler_gets_no_swords_parry(engine):
    assert _parries(engine, [("Weapon 1", _rare("A", "Shortsword")), ("Weapon 2", _rare("D", "Glass Shank"))]) == []
    rows = _parries(engine, [("Weapon 1", _rare("A", "Shortsword")),
                             ("Weapon 2", "\n".join(["Rarity: Rare", "B", "Leather Buckler", "Item Level: 82",
                                                     "Implicits: 1", "Grants Skill: Parry"]))])
    assert rows == [("ParryPlayer", False)]


def test_the_gem_dump_keeps_one_parry_and_the_name_is_the_bucklers(engine):
    gems = [g for g in engine.call("dumpData", part="gems")["gems"] if g["name"] == "Parry"]
    assert [g["grantedEffectId"] for g in gems] == ["ParryPlayer"]


def test_the_users_parry_group_loads_with_its_supports(engine):
    if not REQUEST.is_file():
        pytest.skip("THE USER's private reference build is not here (local only)")
    from builder.pob import codes

    code = json.loads(REQUEST.read_text(encoding="utf-8"))["seed_code"]
    engine.call("loadXml", xml=codes.decode(code))
    groups = engine.call("groups")["groups"]
    parry = [g for g in groups if [(x or {}).get("name") for x in g.get("gems") or []][:1] == ["Parry"]]
    assert len(parry) == 1
    names = [(x or {}).get("name") for x in parry[0]["gems"]]
    assert names == ["Parry", "Steadfast II", "Deadly Resolve"]
