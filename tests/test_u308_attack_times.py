"""(U308, U326) Every monster has an attack time. Five Spectres have none in the game's table; Path of Building divided by the
0 and gave them 30.3 attacks a second (a false 387,070 DPS in a search of 30 Dec 2026). They take the length of their basic
attack's animation, as every monster does in the game; a weighted list of animations counts by its weights; no attack goes
faster than the monster's shortest attack animation. Without Path of Building; the bridge's own function runs in plain Lua."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

from builder.search import models

ROOT = Path(__file__).resolve().parents[1]
SPIDER = "Metadata/Monsters/LeagueExpeditionNew/Expedition2/ArachnidFaction/TumourSpiderExpedition"  # (Krell Throatgnasher)
FIVE = {"Metadata/Monsters/LeagueAncestral/StandaloneNgamahu/BlackbarkDemolisherStandalone": 1750,
        "Metadata/Monsters/LeagueAncestral/StandaloneNgamahu/FirebreatherStandalone": 1966,
        "Metadata/Monsters/LeagueAncestral/StandaloneTasalio/RiptideStandalone": 1333,
        "Metadata/Monsters/LeagueAncestral/StandaloneTasalio/SpearfisherStandalone": 3266,
        SPIDER: 1333}
# (MON1, U325) of the monsters 1.0 added, those the game's table gives no attack time either; one's files give no length: the stand-in
SINCE_1_0 = {"Metadata/Monsters/AsalasDevotedElite": 1266, "Metadata/Monsters/AsalasSpiderServant": 1333,
             "Metadata/Monsters/BrinerotShifters/Oriath/OriathPirateGhoulSpear_": 1500,
             "Metadata/Monsters/BrinerotShifters/Oriath/OriathPirateGhoulSword_": 1316,
             "Metadata/Monsters/RamGiant/Oriath/OriathPirateBehemoth_": 1500,
             "Metadata/Monsters/TumourMonsters/Spiders/BabyTumourSpiderBeast": 1466,
             "Metadata/Monsters/TumourMonsters/Spiders/TumourSpiderBeast": 1333}
STAND_IN = {"Metadata/Monsters/BrinerotHumanCrossbow/Oriath/OriathPirateGhoulCrossbow": 1500}
BOAR = "Metadata/Monsters/GoreCharger/GoreCharger"  # (the Diretusk Boar)
X = "Metadata/Monsters/X/X"
BASIC = "MeleeAtAnimationSpeed"


def _tool():
    spec = importlib.util.spec_from_file_location("build_anim_lengths", ROOT / "tools" / "build_anim_lengths.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _built(folder: Path, time="1.5", melee="attack_01, attack_02", slam="slam_01", rig=True, others=()) -> dict:
    """What the maker says of a made-up monster X with a slam and a basic attack."""
    snap, pob = folder / "snapshot-1", folder / "pob" / "src"
    files = {
        snap / "tables/MonsterVarieties.json": json.dumps([{"Id": X, "ACTFiles": [X + ".act"], "AOFiles": [X + ".ao"], "Stance": ""}]),
        snap / "tables/GrantedEffects.json": json.dumps([{"Id": "SkSlam", "Animation": 2}, {"Id": BASIC, "Animation": None}, {"Id": "SkSub", "Animation": None}]),
        snap / "tables/ActiveSkills.json": "[]", snap / "tables/GrantedEffectsPerLevel.json": "[]",
        snap / "tables/Animation.json": json.dumps([{"Id": "Idle"}, {"Id": "Melee"}, {"Id": "GroundSlam"}]),
        snap / "files" / (X.lower() + ".act"): f'{{\n\tMelee = "{melee}";\n\tGroundSlam = "{slam}";\n}}\n',
        pob / "Data/Spectres.lua": "".join(f'minions["{key}"] = {{\n\tname = "O",\n\tattackTime = {at},\n\tskillList = {{\n\t\t{skills}\n\t}},\n}}\n' for key, at, skills in (
            *((f"Other{at}", at, "") for at in others), (X, time, f'"SkSlam", "{BASIC}", "SkSub",'))),
        pob / "Data/Skills/spectre.lua": "".join(f'skills["{key}"] = {{\n\tskillTypes = {{ [SkillType.Attack] = true, {more}}},\n\tcastTime = 1,\n}}\n' for key, more in (
            ("SkSlam", ""), (BASIC, ""), ("SkSub", "[SkillType.Triggered] = true, "))),
    }
    if rig:
        files[snap / "files" / (X.lower() + ".ao")] = 'metadata = "Art/X/rig.amd"\n'
        files[snap / "files/art/x/rig.amd"] = "".join(f'"{name}"\n\tonce\n\t{ms}\n\t0\n' for name, ms in (("attack_01", 1000), ("attack_02", 2000), ("slam_01", 3000)))
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return _tool().build(snap, pob)


def test_a_weighted_list_is_the_mean_by_its_weights(tmp_path):
    assert _tool().anim_list("attack_01:weight=70 , attack_02:weight=30") == [("attack_01", 70.0), ("attack_02", 30.0)]
    assert _built(tmp_path / "plain")["monsters"][X][BASIC]["ms"] == 1500
    assert _built(tmp_path / "weighted", melee="attack_01:weight=30, attack_02:weight=70")["monsters"][X][BASIC]["ms"] == 1700


def test_a_monster_without_an_attack_time_takes_its_basic_attacks_animation(tmp_path):
    got = _built(tmp_path, time="0")
    assert got["attack_times"] == {X: {"ms": 1500, "skill": BASIC, "anim": "attack_01, attack_02"}}
    rows = got["monsters"][X]  # (table_ms: what the bridge gives Path of Building, for each of its attacks)
    assert (rows[BASIC]["table_ms"], rows[BASIC]["ms"]) == (1500, 1500) and (rows["SkSlam"]["table_ms"], rows["SkSlam"]["ms"]) == (1500, 3000)
    assert _built(tmp_path / "timed")["attack_times"] == {}


def test_one_whose_files_give_no_length_goes_by_the_stand_in(tmp_path):
    got = _built(tmp_path, time="0", rig=False, others=(1, 2, 4))
    assert got["stand_in_ms"] == 2000 and got["attack_times"] == {X: {"ms": 2000, "stand_in": True}}


def test_no_attack_goes_faster_than_the_monsters_shortest_animation(tmp_path):
    got = _built(tmp_path / "fast", time="0.6", slam="slam_gone")
    assert got["too_fast"] == {X: {"SkSlam": {"table_ms": 600, "ms": 1000}}}  # (not SkSub: its rate is its trigger's)
    assert _built(tmp_path / "slow", time="1.2", slam="slam_gone")["too_fast"] == {}
    data = {"missing": {BOAR: {BASIC: "no length"}}, "too_fast": {BOAR: {BASIC: {"table_ms": 600, "ms": 1000}}}}
    mods, notes = models.spectre_animation_mods([_group(4, BOAR)], data=data)
    assert mods[0]["value"] == pytest.approx(-40.0) and (mods[0]["name"], mods[0]["type"], mods[0]["group"]) == ("Speed", "MORE", 4)
    assert notes[0]["confidence"] == "LOW" and "shortest animation, 1.000 s" in notes[0]["basis"]


def test_the_committed_tables_time_the_five_and_the_weighted_boar():
    data = models.anim_lengths()
    assert {mid: row["ms"] for mid, row in data["attack_times"].items()} == {**FIVE, **SINCE_1_0, **STAND_IN}
    small = json.loads((ROOT / "builder/data/attack_times.json").read_text(encoding="utf-8"))
    assert small["ms"] == {**FIVE, **SINCE_1_0} and small["stand_in_ms"] == data["stand_in_ms"] == 1500 and small["snapshot"] == data["snapshot"]
    boar = data["monsters"][BOAR][BASIC]
    assert (boar["ms"], boar["table_ms"]) == (746, 1065)
    assert not [why for skills in data["missing"].values() for why in skills.values() if ":weight=" in why or "no use time" in why]


def test_no_monster_of_the_data_in_use_is_left_without_a_time():
    """A new patch's data with another such monster fails here: tools/build_anim_lengths.py has to run again."""
    base = ROOT / "data" / "pob-data-1_0"
    if not (base / "current.txt").is_file():
        pytest.skip("no 1.0 data")
    text = (base / (base / "current.txt").read_text(encoding="utf-8").strip() / "Data" / "Spectres.lua").read_text(encoding="utf-8")
    monsters = re.findall(r'^minions\["([^"]+)"\] = \{\n(.*?)^\}', text, re.S | re.M)
    assert len(monsters) > 500 and {key for key, body in monsters if re.search(r"\battackTime = 0,", body)} <= {*FIVE, *SINCE_1_0, *STAND_IN}


def test_the_bridge_gives_each_monster_a_time():
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    source = text[text.index("function bridge.giveAttackTimes("):text.index("function bridge.installAttackTimes(")]
    lua = LuaState(POB_DIR / "runtime")
    try:
        got = [x.decode() for x in lua.run("""
bridge = { }
assert(loadstring(..., "=times"))()
local minions = { Krell = { attackTime = 0 }, Unknown = { attackTime = 0 }, None = { }, Wolf = { attackTime = 2.25 } }
local given = bridge.giveAttackTimes(minions, { ms = { Krell = 1333 }, stand_in_ms = 1600 })
local bare = { Krell = { attackTime = 0 } }
bridge.giveAttackTimes(bare, nil)  -- (without the file: still never 0)
return tostring(given), tostring(minions.Krell.attackTime), minions.Krell.attackTimeFrom, tostring(minions.Unknown.attackTime),
    minions.Unknown.attackTimeFrom, tostring(minions.None.attackTime), tostring(minions.Wolf.attackTime), tostring(bare.Krell.attackTime)
""", "=test", source)]
    finally:
        lua.close()
    assert got == ["3", "1.333", "animation", "1.6", "stand-in", "1.6", "2.25", "1.5"]
    assert text.index("\tbridge.installAttackTimes()") > text.index("\tbridge.installSkitteringStone()")  # (after our own monsters)


def _group(index, mid):
    return {"index": index, "enabled": True, "skills": [{"id": "SummonSpectrePlayer", "name": "Summon Spectre", "minion": mid, "minionSkill": 1}]}


def test_the_play_guide_says_where_the_time_comes_from():
    mods, notes = models.spectre_animation_mods([_group(3, SPIDER)])
    assert mods == [] and notes[0]["value"] == "1.333 s" and "divided by it" in notes[0]["basis"] and "attack_01" in notes[0]["basis"]
    data = {"attack_times": {SPIDER: {"ms": 1500, "stand_in": True}}, "missing": {SPIDER: {BASIC: "no length"}}}
    stand_in, kept = models.spectre_animation_mods([_group(3, SPIDER)], data=data)[1]
    assert stand_in["confidence"] == "LOW" and "stands in" in stand_in["basis"] and kept["value"] == "PoB's table time (kept)"
