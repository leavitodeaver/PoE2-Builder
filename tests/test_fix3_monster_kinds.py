"""U366's second half: a monster's skill is an Attack or a Spell as the game's table says, not as Path of Building's export flags it."""
import re

import pytest

from builder import ENGINE_DIR, POB_DIR, ROOT

SPELLS = {"DTTMantisRatLeap", "MPSSpearfisherSpearThrow", "GAMudBurrowerDivePush", "DTTParasiteSwarmLeap", "DTTParasiteSwarmLeapAttach"}
ATTACKS = {"MPSBoneRabbleBurningArrow", "MPAVaalHumanoidCannon", "MudBurrowerGoopExplode"}
OWN_WAY = {"DestructiveLinkSkeletonBombadierMinion"}  # (the Skeletal Arsonist's command: bridge.minionSkillHit)

LUA = """
local source, switch = ...
bridge = { }
bridge_env = function() return switch ~= "" and switch or nil end
assert(loadstring(source, "=kinds"))()
local T = { Attack = 1, Spell = 2, Hit = 3 }
local function skill(types, flags, stats)
    local s = { skillTypes = { }, statSets = { { baseFlags = { }, stats = stats or { } } } }
    for _, t in ipairs(types) do s.skillTypes[T[t]] = true end
    for _, f in ipairs(flags) do s.statSets[1].baseFlags[f] = true end
    return s
end
local skills = {
    Spear = skill({ "Spell", "Hit" }, { "attack", "projectile" }, { "spell_minimum_base_physical_damage" }),
    Arrow = skill({ "Attack", "Hit" }, { "spell", "projectile" }),
    Beam = skill({ "Attack", "Spell", "Hit" }, { "spell" }, { "spell_minimum_base_fire_damage" }),
    Odd = skill({ "Attack", "Hit" }, { "spell" }, { "spell_minimum_base_fire_damage" }),
    Swing = skill({ "Attack", "Hit" }, { "attack", "melee" }),
    Link = skill({ "Attack", "Hit" }, { "spell" }),
}
local minions = { ["Metadata/Monsters/A"] = { skillList = { "Spear", "Arrow", "Beam", "Odd", "Missing" } },
    ["Metadata/Monsters/B"] = { skillList = { "Spear", "Swing" } }, Arsonist = { skillList = { "Link" } }, ["Metadata/Monsters/C"] = { } }
local given = bridge.giveSkillKinds(skills, minions, T)
local out = { tostring(given) }
for _, name in ipairs({ "Spear", "Arrow", "Beam", "Odd", "Swing", "Link" }) do
    local f = skills[name].statSets[1].baseFlags
    out[#out + 1] = name .. (f.attack and " attack" or "") .. (f.spell and " spell" or "") .. (f.projectile and " projectile" or "")
end
return unpack(out)
"""


def _run(switch: str) -> list[str]:
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    assert "bridge.giveSkillKinds(data.skills, data.minions, SkillType)" in text  # (called when the data is loaded)
    piece = text[text.index("function bridge.giveSkillKinds("):text.index("-- (MISSING2 U13, 24 Dec 2026; an UNDERCOUNT to 0) Skittering")]
    lua = LuaState(POB_DIR / "runtime")
    try:
        return [x.decode() for x in lua.run(LUA, "=test", piece, switch)]
    finally:
        lua.close()


def test_a_monsters_spell_is_no_attack_and_its_attack_no_spell():
    assert _run("") == ["2", "Spear spell projectile", "Arrow attack projectile", "Beam spell", "Odd spell", "Swing attack", "Link spell"]


def test_the_switch_puts_path_of_buildings_flags_back():
    assert _run("0") == ["0", "Spear attack projectile", "Arrow spell projectile", "Beam spell", "Odd spell", "Swing attack", "Link spell"]


def test_which_skills_of_the_data_in_use_it_moves():
    """A new patch's data with another such skill fails here: read what the game does with it first."""
    base = ROOT / "data" / "pob-data-1_0"
    if not (base / "current.txt").is_file():
        pytest.skip("no 1.0 data")
    folder = base / (base / "current.txt").read_text(encoding="utf-8").strip() / "Data" / "Skills"
    spells, attacks, seen = set(), set(), 0
    for name in ("spectre.lua", "minion.lua"):
        for sid, body in re.findall(r'^skills\["([^"]+)"\] = \{(.*?)^\}', (folder / name).read_text(encoding="utf-8"), re.S | re.M):
            seen += 1
            types = set(re.findall(r"\[SkillType\.(\w+)\] = true", body.split("statSets")[0]))
            for flags in re.findall(r"baseFlags = \{(.*?)\}", body, re.S):
                attack, spell = "attack = true" in flags, re.search(r"\bspell = true", flags)
                if attack and "Spell" in types and "Attack" not in types:
                    spells.add(sid)
                elif spell and not attack and "Attack" in types and "Spell" not in types and "spell_minimum_base_" not in body:
                    attacks.add(sid)
    assert seen > 300 and spells == SPELLS and attacks - OWN_WAY == ATTACKS
