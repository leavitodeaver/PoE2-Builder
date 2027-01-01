"""COV84 (10 Dec 2026): spectre / Tamed Companion skills take their animation's length (tools/build_anim_lengths.py,
builder/data/anim_lengths.json, models.spectre_animation_mods). Pure: a tiny fake snapshot for the builder's join, and
the committed table for the model."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from builder.search import models

ROOT = Path(__file__).resolve().parents[1]
WOLF = "Metadata/Monsters/Wolves/Wolf1"
RAPTOR = "Metadata/Monsters/PrecursorRaptorDefender/RaptorDefender_"


def _tool():
    spec = importlib.util.spec_from_file_location("build_anim_lengths", ROOT / "tools" / "build_anim_lengths.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write(path: Path, text: str, utf16: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-16") if utf16 else text.encode("utf-8"))


def _fake(tmp_path: Path) -> tuple[Path, Path]:
    snap, pob = tmp_path / "snapshot-1", tmp_path / "pob" / "src"
    tables = snap / "tables"
    tables.mkdir(parents=True)
    (tables / "MonsterVarieties.json").write_text(json.dumps([
        {"Id": "Metadata/Monsters/X/X", "ACTFiles": ["Metadata/Monsters/X/X.act"], "AOFiles": ["Metadata/Monsters/X/X.ao"],
         "Stance": "stance2"}]), encoding="utf-8")
    (tables / "GrantedEffects.json").write_text(json.dumps([
        {"Id": "SkSlam", "Animation": 3}, {"Id": "SkBasic", "Animation": None}, {"Id": "SkSub", "Animation": None},
        {"Id": "SkCombo", "Animation": 2}, {"Id": "SkSpell", "Animation": 4}, {"Id": "SkBase", "Animation": 3}]),
        encoding="utf-8")
    (tables / "ActiveSkills.json").write_text(json.dumps([
        {"Id": "melee"}, {"Id": "table_charge"}, {"Id": "geometry_spell"}, {"Id": "monster_detonate_dead_area"}]), encoding="utf-8")
    (tables / "GrantedEffectsPerLevel.json").write_text("[]", encoding="utf-8")
    (tables / "Animation.json").write_text(json.dumps([
        {"Id": "Idle"}, {"Id": "Melee"}, {"Id": "MeleeCombo", "Mainhand_AnimationKey": 1}, {"Id": "GroundSlam"},
        {"Id": "SpellAreaOfEffect"}]), encoding="utf-8")
    _write(snap / "files" / "metadata/monsters/x/x.act", 'animated_object "Metadata/Monsters/X/X.ao"\n{\n'
           '\tMelee = "attack_01, attack_02";\n\tGroundSlam = "slam_01";\n'
           '\tSpellAreaOfEffect = "cast_01" timeline "Metadata/X.atl" effect_detached "Metadata/X.ao" "once";\n'
           '\tstance stance2\n\t{\n\t\tGroundSlam = "slam_02";\n\t}\n}\n', utf16=True)
    _write(snap / "files" / "metadata/monsters/x/x.ao", 'version 3\nextends "Metadata/Parent"\n\nAnimationController\n'
           '{\n\tmetadata = "Art/Models/X/rig.amd"\n}\n', utf16=True)
    _write(snap / "files" / "art/models/x/rig.amd", 'version 5\n4\n"attack_01"\n\tonce\n\t1000\n\t0\n"attack_02"\n\tonce\n'
           '\t2000\n\t0\n"slam_02"\n\tonce\n\t3000\n\t0\n"cast_01"\n\tonce\n\t2500\n\t0\n', utf16=True)
    _write(pob / "Data" / "Spectres.lua", 'local minions = {}\nminions["Metadata/Monsters/X/X"] = {\n\tname = "X",\n'
           '\tattackTime = 1.5,\n\tskillList = {\n\t\t"SkSlam",\n\t\t"SkBasic",\n\t\t"SkSub",\n\t\t"SkCombo",\n'
           '\t\t"SkSpell",\n\t\t"SkBase",\n\t\t"SkNotInPoB",\n\t},\n}\n')
    attack = "\tskillTypes = { [SkillType.Attack] = true, },\n\tcastTime = 1,\n"
    _write(pob / "Data" / "Skills" / "spectre.lua",
           'skills["SkSlam"] = {\n' + attack + '}\n'
           'skills["SkBasic"] = {\n' + attack + '}\n'
           'skills["SkSub"] = {\n\tskillTypes = { [SkillType.Attack] = true, [SkillType.Triggered] = true, },\n}\n'
           'skills["SkCombo"] = {\n' + attack + '}\n'
           'skills["SkSpell"] = {\n\tskillTypes = { [SkillType.Spell] = true, },\n\tcastTime = 1.2,\n'
           '\tstats = {\n\t\t"action_attack_or_cast_time_uses_animation_length",\n\t},\n}\n'
           'skills["SkBase"] = {\n' + attack + '\tstats = {\n\t\t"skill_allow_base_use_time_when_using_anim_length",\n'
           '\t},\n}\n')
    return snap, pob


def test_the_builder_joins_action_stance_fallback_and_rig_length(tmp_path):
    tool = _tool()
    snap, pob = _fake(tmp_path)
    got = tool.build(snap, pob)
    rows, missing = got["monsters"]["Metadata/Monsters/X/X"], got["missing"]["Metadata/Monsters/X/X"]
    # (the stance block's own animation wins; the attack's table time is the monster's attackTime)
    assert rows["SkSlam"] == {"action": "GroundSlam", "anim": "slam_02", "ms": 3000, "loop": False, "stance": "stance2",
                              "table_ms": 1500, "kind": "attack", "carries_stat": False, "default_action": False,
                              "basic": False}
    # (a basic attack with no Animation plays the default Melee action; a list is read at its mean)
    assert rows["SkBasic"]["action"] == "Melee" and rows["SkBasic"]["default_action"] and rows["SkBasic"]["ms"] == 1500
    assert rows["SkBasic"]["basic"] and not rows["SkSpell"]["basic"]
    # (an action the .act doesn't name falls back along Mainhand_AnimationKey; the stance block lacks Melee: default)
    assert rows["SkCombo"]["action"] == "MeleeCombo -> Melee" and rows["SkCombo"]["stance"] == ""
    # (a spell's table time is its castTime; it carries the stat, which changes nothing: every monster's is 1)
    # (A67-111: the line carries a timeline and an effect after the name; it's read)
    assert rows["SkSpell"]["table_ms"] == 1200 and rows["SkSpell"]["ms"] == 2500 and rows["SkSpell"]["carries_stat"]
    assert "triggered sub-skill" in missing["SkSub"]
    assert "SkBase" not in rows and "SkBase" not in missing  # (MECH141: the base use time)
    assert "SkNotInPoB" not in rows and "SkNotInPoB" not in missing  # (PoB can't use a skill it doesn't define)


def test_the_builder_times_the_skills_another_skill_sets_off(tmp_path):
    """(MON1) by the id's stem, its setter's animation or cooldown; else the quickest special move; a death blast has no time."""
    tool = _tool()
    snap, pob = _fake(tmp_path)
    tables = snap / "tables"
    effects = [{"Id": "MeleeAtAnimationSpeed", "ActiveSkill": 0}, {"Id": "EASXFrogRain", "ActiveSkill": 2, "Animation": 4},
               {"Id": "GSXFrogRain", "ActiveSkill": 2}, {"Id": "GPSXToadSpit", "ActiveSkill": 2}, {"Id": "GSXToadSpitImpact", "ActiveSkill": 2},
               {"Id": "TCXCharge", "ActiveSkill": 1}, {"Id": "GSXOther", "ActiveSkill": 2}, {"Id": "GSXFrogDeathExplode", "ActiveSkill": 2},
               {"Id": "XDetonateDead", "ActiveSkill": 3, "Animation": 4}, {"Id": "EASXTurn90", "ActiveSkill": 2, "Animation": 1}]
    (tables / "GrantedEffects.json").write_text(json.dumps(effects), encoding="utf-8")
    (tables / "GrantedEffectsPerLevel.json").write_text(json.dumps([
        {"GrantedEffect": 1, "Cooldown": 6000}, {"GrantedEffect": 3, "Cooldown": 4000}, {"GrantedEffect": 8, "Cooldown": 5000}]),
        encoding="utf-8")
    (tables / "MonsterVarieties.json").write_text(json.dumps([
        {"Id": "Metadata/Monsters/X/X", "ACTFiles": ["Metadata/Monsters/X/X.act"], "AOFiles": ["Metadata/Monsters/X/X.ao"],
         "GrantedEffects": list(range(len(effects)))}]), encoding="utf-8")
    _write(snap / "files" / "metadata/monsters/x/x.act", 'animated_object "Metadata/Monsters/X/X.ao"\n{\n\tMelee = "attack_01";\n'
           '\tSpellAreaOfEffect = "cast_01";\n\tChargeStart = "attack_01";\n\tCharge = "slam_02";\n\tChargeEnd = "attack_02";\n}\n')
    mine = ["GSXFrogRain", "GSXToadSpitImpact", "GSXOther", "GSXFrogDeathExplode", "XDetonateDead", "MeleeAtAnimationSpeed"]
    _write(pob / "Data" / "Spectres.lua", 'local minions = {}\nminions["Metadata/Monsters/X/X"] = {\n\tname = "X",\n\tattackTime = 1.5,\n'
           '\tskillList = {\n' + "".join(f'\t\t"{x}",\n' for x in mine) + '\t},\n}\n')
    _write(pob / "Data" / "Skills" / "spectre.lua", "".join(
        f'skills["{x}"] = {{\n\tskillTypes = {{ [SkillType.{"Attack" if x == mine[-1] else "Spell"}] = true, }},\n\tcastTime = 1,\n}}\n'
        for x in mine))
    got = tool.build(snap, pob)
    assert got["triggered"] == {"Metadata/Monsters/X/X": {
        "GSXFrogRain": {"how": "by", "by": "EASXFrogRain", "ms": 6000, "table_ms": 1000},  # (its cooldown, over the 2.5 s cast)
        "GSXToadSpitImpact": {"how": "by", "by": "GPSXToadSpit", "ms": 4000, "table_ms": 1000},  # (no animation: its cooldown)
        "GSXOther": {"how": "at_most", "by": "TCXCharge", "ms": 3000, "table_ms": 1000},  # (the charge's start and end; not the turn)
        "GSXFrogDeathExplode": {"how": "death", "table_ms": 1000}}}
    assert got["corpse_skills"] == {"XDetonateDead": 5000}
    # (a special move whose animation the files don't name goes by the table's use time: here quicker than the charge)
    effects.append({"Id": "MPSXDart", "ActiveSkill": 2, "Animation": 3, "CastTime": 1500})
    (tables / "GrantedEffects.json").write_text(json.dumps(effects), encoding="utf-8")
    (tables / "MonsterVarieties.json").write_text(json.dumps([
        {"Id": "Metadata/Monsters/X/X", "ACTFiles": ["Metadata/Monsters/X/X.act"], "AOFiles": ["Metadata/Monsters/X/X.ao"],
         "GrantedEffects": list(range(len(effects)))}]), encoding="utf-8")
    assert tool.build(snap, pob)["triggered"]["Metadata/Monsters/X/X"]["GSXOther"] == {
        "how": "at_most", "by": "MPSXDart", "ms": 1500, "table_ms": 1000}


def test_the_builder_keeps_the_table_when_a_snapshot_has_no_animation_files(tmp_path):
    tool = _tool()
    snap, pob = _fake(tmp_path)
    for f in (snap / "files").rglob("*.ao"):
        f.unlink()
    out = tmp_path / "out.json"
    out.write_text("kept", encoding="utf-8")
    assert tool.main(["--snapshot", str(snap), "--pob", str(pob), "--out", str(out)]) == 1
    assert out.read_text(encoding="utf-8") == "kept"


def test_the_committed_table_times_the_wolf_and_the_quadrilla_from_the_rig():
    data = models.anim_lengths()
    wolf = data["monsters"][WOLF]["MeleeAtAnimationSpeed"]
    assert (wolf["ms"], wolf["table_ms"], wolf["default_action"]) == (866, 2250, True)
    # (R104-18's sample: the Quadrilla's basic attack 2000 ms against its 1995 ms table)
    quad = data["monsters"]["Metadata/Monsters/Quadrilla/Quadrilla"]
    assert quad["MeleeAtAnimationSpeed"]["ms"] == 2000 and quad["MeleeAtAnimationSpeed"]["table_ms"] == 1995
    assert sum(len(v) for v in data["monsters"].values()) > 750
    assert wolf["basic"]
    # (AUDIT74 A67-111: the Cave Dweller's .act line carries effects after the name; before the fix its Sonic Pulse was
    # timed by the default block's projectile_01, 2000 ms)
    pulse = data["monsters"]["Metadata/Monsters/CaveDweller/CaveDweller"]["GSCaveDwellerSonicPulse"]
    assert (pulse["anim"], pulse["ms"]) == ("debuff_01", 2266)


def _group(index, mid, skill=1, gem="SummonSpectrePlayer"):
    return {"index": index, "enabled": True,
            "skills": [{"id": gem, "name": "Summon Spectre", "minion": mid, "minionSkill": skill}]}


def test_a_spectres_animation_sets_its_minions_speed_basic_attacks_included():
    """(RESEARCH105 R105-14, the manager's 18:04 reversal of A67-112) a basic attack takes its animation's length too."""
    mods, notes = models.spectre_animation_mods([_group(2, WOLF), _group(3, RAPTOR, gem="SummonBeastPlayer")])
    wolf, raptor = mods
    assert (wolf["name"], wolf["type"], wolf["group"]) == ("Speed", "MORE", 2)
    assert wolf["value"] == pytest.approx((2250 / 866 - 1) * 100, abs=0.01)
    assert raptor["group"] == 3 and raptor["value"] == pytest.approx((1000 / 2866 - 1) * 100, abs=0.01)
    basic, own = notes
    assert basic["confidence"] == "MEDIUM-HIGH" and "R105-14" in basic["basis"] and basic["value"] == "x2.60 uses"
    assert basic["rows"][0].startswith("with PoB's table time: x1")
    assert own["confidence"] == "MEDIUM" and "x0.35" in own["value"]
    assert all(n["entry"] == models.ANIM_ENTRY for n in notes)
    assert models.spectre_animation_mods([_group(2, RAPTOR)], {models.ANIM_ENTRY}) == ([], [])


def test_a_stance_row_is_low_medium_with_the_default_block_as_a_row():
    """(RESEARCH105 R105-16) MonsterVarieties.Stance read as the starting stance; the .act's default block a row."""
    row = {"anim": "slam_02", "ms": 3000, "table_ms": 1500, "stance": "stance2", "default_ms": 1000, "action": "GroundSlam",
           "kind": "attack"}
    data = {"monsters": {WOLF: {"MeleeAtAnimationSpeed": row}}, "missing": {}}
    mods, notes = models.spectre_animation_mods([_group(1, WOLF)], data=data)
    assert mods[0]["value"] == pytest.approx(-50.0) and notes[0]["confidence"] == "LOW-MEDIUM"
    assert notes[0]["rows"][1] == "in the .act's default block (not stance stance2): x1.50 uses"
    built = [r for v in models.anim_lengths()["monsters"].values() for r in v.values() if r.get("stance")]
    assert built and all(r.get("default_ms") for r in built if r.get("default_ms") is not None)


def test_an_untimed_chosen_skill_keeps_pobs_time_with_a_note():
    data = {"monsters": {WOLF: {}}, "missing": {WOLF: {"MeleeAtAnimationSpeed": "no Animation of its own (x)"}}}
    mods, notes = models.spectre_animation_mods([_group(1, WOLF)], data=data)
    assert mods == [] and notes[0]["value"] == "PoB's table time (kept)"
    data = {"monsters": {WOLF: {"MeleeAtAnimationSpeed": {"ms": 2250, "table_ms": 2250}}}, "missing": {}}
    assert models.spectre_animation_mods([_group(1, WOLF)], data=data) == ([], [])  # (equal: nothing)


def test_spectre_stat_mods_carries_the_animation_mods_under_both_branches():
    mods, _ = models.spectre_stat_mods([_group(2, RAPTOR)])
    assert any(m.get("name") == "Speed" and m.get("group") == 2 for m in mods)
    mods, _ = models.spectre_stat_mods([_group(2, WOLF)], {models.SPECTRE_ENTRY})
    assert any(m.get("name") == "Speed" and m.get("group") == 2 for m in mods)


def test_no_rune_a_ring_amulet_or_belt_can_take_mixes_local_and_global_entries():
    """(AUDIT71 05:23 NIT on 43c43f3c7) RuneCatalog.candidates keeps a rune whose jewellery entries are all local out;
    a rune MIXING local and global entries across "armour" and the item's "as though" category would still be offered
    with its local line read globally. None exists in the data; this fails if a data build (1.0) brings one."""
    from builder.data import GameData

    try:
        runes = GameData().runes
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    mixed = []
    for rune in runes:
        slots = rune["slots"]
        for other in ("body armour", "boots", "gloves", "helmet", "shield"):  # (the AS_THOUGH lines jewellery carries)
            entries = [slots[c] for c in ("armour", other) if isinstance(slots.get(c), dict)]
            if any(e.get("canSocketInJewellery") for e in entries) and len({bool(e.get("localMod")) for e in entries}) > 1:
                mixed.append((rune["name"], other))
    assert len(runes) > 200 and mixed == []
