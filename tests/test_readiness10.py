"""GAP1 (10 Dec 2026): tools/readiness10.py, the 1.0 readiness check, on a tiny hand-made game-data folder.

Pure: no PoB engine (PoB's Lua source is read as text, as builder.ledger.coverage does; the parse step's answers are
written by hand in PoB's bridge.parseLines shape)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import readiness10 as r  # noqa: E402

CSD = """description
	1 base_maximum_life
	1
		# "{0:+d} to maximum Life"
	lang "German"
	1
		# "{0:+d} zu maximalem Leben"

description
	2 local_minimum_added_fire_damage local_maximum_added_fire_damage
	1
		# # "Adds {0} to {1} Fire Damage"

description
	1 gap1_new_stat
	1
		# "{0}% increased Gap Damage\\nwhile testing"
"""


def make(folder: Path, *, extra_mod: bool, extra_stat: bool, extra_type: bool) -> Path:
    t = folder / "tables"
    t.mkdir(parents=True)
    (folder / "export-report-tables.json").write_text("{}", encoding="utf-8")
    sd = folder / "files" / "data" / "statdescriptions"
    sd.mkdir(parents=True)
    (sd / "stat_descriptions.csd").write_text(CSD, encoding="utf-8")
    stats = ["base_maximum_life", "local_minimum_added_fire_damage", "local_maximum_added_fire_damage",
             "gap1_new_stat", "base_skill_effect_duration", "gap1_unmapped_skill_stat", "gap1_hidden_damage_stat"]
    w = lambda name, rows: (t / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")  # noqa: E731
    w("Stats", [{"_index": i, "Id": s} for i, s in enumerate(stats)])

    def mod(i, mid, s1, v1, s2=None, v2=(0, 0), domain=1):
        return {"_index": i, "Id": mid, "Domain": domain, "GenerationType": 1, "Stat1": s1, "Stat1Value": list(v1),
                "Stat2": s2, "Stat2Value": list(v2), "GrantedEffectsPerLevel": []}
    mods = [mod(0, "Life1", 0, (10, 20)), mod(1, "FireAdd1", 1, (2, 3), 2, (5, 6)),
            mod(2, "MonsterLife", 0, (99, 99), domain=3)]
    if extra_mod:
        mods.append(mod(3, "GapNew1", 3, (7, 9)))
        mods.append(mod(4, "GapHidden1", 6, (5, 5)))
        mods.append(mod(5, "GapZero1", 0, (0, 0)))
    w("Mods", mods)
    set_stats = [4] + ([5] if extra_stat else [])
    w("GrantedEffectStatSets", [{"_index": 0, "Id": "FireballPlayer", "Label": None, "ImplicitStats": set_stats,
                                 "ConstantStats": [], "IgnoredStats": []},
                                {"_index": 1, "Id": "Gap1NewSkillPlayer", "Label": None, "ImplicitStats": [4],
                                 "ConstantStats": [], "IgnoredStats": []}])
    w("GrantedEffectStatSetsPerLevel", [])
    w("GrantedEffects", [{"_index": 0, "Id": "FireballPlayer", "StatSet": 0, "AdditionalStatSets": []},
                         {"_index": 1, "Id": "Gap1NewSkillPlayer", "StatSet": 1, "AdditionalStatSets": []}])
    w("GemEffects", [{"_index": 0, "Id": "Fireball", "Name": "", "GrantedEffect": 0, "AdditionalGrantedEffects": []},
                     {"_index": 1, "Id": "Gap1New", "Name": "", "GrantedEffect": 1, "AdditionalGrantedEffects": []}])
    w("BaseItemTypes", [{"_index": 0, "Id": "Metadata/Items/Gems/Fireball", "Name": "Fireball"},
                        {"_index": 1, "Id": "Metadata/Items/Gems/Gap1", "Name": "Gap One"}])
    w("SkillGems", [{"_index": 0, "BaseItemType": 0, "GemEffects": [0]},
                    {"_index": 1, "BaseItemType": 1, "GemEffects": [1]}])
    w("GrantedEffectsPerLevel", [])
    w("PassiveSkills", [{"_index": 0, "Id": "gap_node", "Name": "Gap Node", "GrantedSkill": 1},
                        {"_index": 1, "Id": "plain", "Name": "Plain", "GrantedSkill": None}])
    link = lambda name, target: {"name": name, "type": "foreignrow", "array": False,  # noqa: E731
                                 "references": {"table": target} if target else None}
    tables: dict[str, list] = {}
    for tab, c, target in r.SCHEMA_LINKS:
        moved = extra_type and (tab, c) == ("PassiveSkills", "GrantedSkill")  # (the new side moves one link)
        tables.setdefault(tab, []).append(link(c, "GrantedEffects" if moved else target))
    schema = [{"validFor": 1, "name": "PassiveSkills", "columns": []}]  # (a PoE1 twin, ignored)
    schema += [{"validFor": 2, "name": tab, "columns": cols} for tab, cols in tables.items()]
    (folder / "schema.min.json").write_text(json.dumps({"tables": schema}), encoding="utf-8")
    w("SoulCores", [{"_index": 0, "BaseItemType": 1}])
    w("SoulCoreStatCategories", [{"_index": 0, "Id": "All"}])
    w("SoulCoreStats", [{"_index": 0, "SoulCore": 0, "StatCategory": 0, "Stats": [0], "StatsValues": [15],
                         "BondedStats": [], "BondedStatsValues": []}] if extra_mod else [])
    w("ActiveSkillType", [{"Id": "Attack"}, {"Id": "Spell"}] + ([{"Id": "Gap1Type"}] if extra_type else []))
    w("GemTags", [{"Id": "attack"}] + ([{"Id": "gap1tag"}] if extra_type else []))
    return folder


def pair(tmp_path):
    old = r.Data(make(tmp_path / "old", extra_mod=False, extra_stat=False, extra_type=False))
    new = r.Data(make(tmp_path / "new", extra_mod=True, extra_stat=True, extra_type=True))
    out = tmp_path / "out"
    out.mkdir()
    return old, new, out


def test_mods_lists_only_new_lines_and_skips_monster_mods(tmp_path):
    old, new, out = pair(tmp_path)
    rows = r.mods(old, new, out)
    assert [x["mod"] for x in rows] == ["GapNew1", "GapHidden1", "SoulCore:Gap One:All"]  # (a rune line too)
    hidden = next(x for x in rows if x["mod"] == "GapHidden1")
    assert hidden["silent_stats"] == ["gap1_hidden_damage_stat (undescribed)"] and hidden["lines"] == []
    lines = json.loads((out / "lines.json").read_text(encoding="utf-8"))
    # both roll ends, each part of the two-line description, and the joined form
    assert "7% increased Gap Damage" in lines and "9% increased Gap Damage" in lines
    assert "while testing" in lines and "9% increased Gap Damage while testing" in lines
    assert "+15 to maximum Life" in lines
    assert "+99 to maximum Life" not in lines and "+10 to maximum Life" not in lines  # (monster mod; 0.5's own)


def test_render_mod_two_stat_description(tmp_path):
    _, new, _ = pair(tmp_path)
    fire = next(m for m in new.table("Mods") if m["Id"] == "FireAdd1")
    lines, silent = r.render_mod(new, fire)
    assert lines == ["Adds 2 to 5 Fire Damage", "Adds 3 to 6 Fire Damage"] and silent == []


def test_gems_flags_a_new_unmapped_stat_and_not_a_mapped_one(tmp_path):
    old, new, out = pair(tmp_path)
    gaps = r.gems(old, new, out)
    keys = {(g["effect"], g["stat"], g["status"]) for g in gaps}
    assert ("FireballPlayer", "gap1_unmapped_skill_stat", "unmapped") in keys
    # base_skill_effect_duration is in PoB's SkillStatMap.lua: never a gap
    assert not any(g["stat"] == "base_skill_effect_duration" for g in gaps)
    row = next(g for g in gaps if g["stat"] == "gap1_unmapped_skill_stat")
    assert row["new"] == "new stat" and row["pob_has_skill"] is True and row["gem"] == "Fireball"


def test_granted_lists_skills_pob_lacks(tmp_path):
    old, new, out = pair(tmp_path)
    rows = r.granted(old, new, out)
    assert [x["effect"] for x in rows] == ["Gap1NewSkillPlayer"]
    assert rows[0]["gem"] == "Gap One" and rows[0]["rank"] == 3


def test_types_lists_new_skill_types_tags_and_domains(tmp_path):
    old, new, out = pair(tmp_path)
    rows = r.types(old, new, out)
    found = {(x["what"], x["id"]) for x in rows}
    assert ("ActiveSkillType", "Gap1Type") in found and ("GemTag", "gap1tag") in found
    assert ("ActiveSkillType", "Attack") not in found  # PoB's SkillType has it


def test_classify_statuses(tmp_path):
    parse = {"results": {
        "Gap line nothing reads": {"supported": False, "mods": 0, "parsed": []},
        "12% increased Gap Damage": {"supported": True, "mods": 1,
                                     "parsed": [{"name": "Gap1NameNoCalculationReads", "type": "INC"}]},
        "+10 to maximum Life": {"supported": True, "mods": 1, "parsed": [{"name": "Life", "type": "BASE"}]},
        "first half": {"supported": False, "mods": 0, "parsed": []},
        "first half second half": {"supported": True, "mods": 1, "parsed": [{"name": "Life", "type": "BASE"}]},
    }}
    f = tmp_path / "lines_parse.json"
    f.write_text(json.dumps(parse), encoding="utf-8")
    rows = {x["line"]: x for x in r.classify(f, tmp_path)}
    assert rows["Gap line nothing reads"]["status"] == "unread"
    assert rows["12% increased Gap Damage"]["status"] == "half-read"
    assert rows["12% increased Gap Damage"]["kind"] == "damage" and rows["12% increased Gap Damage"]["rank"] == 3
    assert rows["+10 to maximum Life"]["status"] == "pob"
    assert rows["first half"]["status"] == "pob-joined"
    assert (tmp_path / "lines_status.tsv").exists()


def test_weight_ranks_damage_over_defence_over_display():
    assert r.weight("active_skill_damage_+%_final")[1] == "damage"
    assert r.weight("base_maximum_energy_shield")[1] == "defence"
    assert r.weight("display_skill_icon_thing")[1] == "display"


def test_zero_roll_is_labelled_not_silent(tmp_path):
    _, new, _ = pair(tmp_path)
    zero = next(m for m in new.table("Mods") if m["Id"] == "GapZero1")
    assert r.render_mod(new, zero) == ([], ["base_maximum_life (zero-value)"])


def test_passive_granted_skill_via_skill_gems(tmp_path):
    _, new, _ = pair(tmp_path)
    effects = r.player_effects(new)
    assert effects["Gap1NewSkillPlayer"]["passives"] == ["Gap Node"]
    assert "passives" not in effects["FireballPlayer"]


def test_schema_check_flags_a_moved_link(tmp_path):
    old, new, out = pair(tmp_path)
    assert r.schema_check(old) == []
    rows = r.schema_check(new)
    assert [x["id"] for x in rows] == ["PassiveSkills.GrantedSkill"] and "GrantedEffects" in rows[0]["why"]
    assert r.types(old, new, out)[0]["what"] == "schema"


def test_item_context_statuses(tmp_path):
    parse = {"results": {
        "Adds 1 to 2 Gap Damage": {"supported": True, "mods": 1, "parsed": [{"name": "Life", "type": "BASE"}],
                                   "item": {"read": False, "bases": []}},
        "Adds 1 to 2 Gap Damage in Off Hand": {"supported": True, "mods": 1,
                                               "parsed": [{"name": "Life", "type": "BASE"}],
                                               "item": {"read": False, "bases": []}},
        "Gap local line only Item.lua reads": {"supported": False, "mods": 0, "parsed": [],
                                               "item": {"read": True, "bases": ["Shortsword"]}},
        "+10 to maximum Life": {"supported": True, "mods": 1, "parsed": [{"name": "Life", "type": "BASE"}],
                                "item": {"read": True, "bases": ["Chain Mail"]}},
    }}
    f = tmp_path / "lines_parse.json"
    f.write_text(json.dumps(parse), encoding="utf-8")
    rows = {x["line"]: x for x in r.classify(f, tmp_path)}
    assert rows["Adds 1 to 2 Gap Damage"]["status"] == "item-unread" and rows["Adds 1 to 2 Gap Damage"]["rank"] == 3
    assert rows["Adds 1 to 2 Gap Damage in Off Hand"]["status"] == "item-context"
    assert rows["Gap local line only Item.lua reads"]["status"] == "pob-item"
    assert rows["+10 to maximum Life"]["status"] == "pob"


def test_item_lua_is_wellformed():
    # (the item pass runs in real PoB on the probe server; here only that the chunk defines the bridge call and
    # builds each base with and without the line)
    assert "bridge.gap1ItemRead = function(args)" in r.ITEM_LUA
    assert r.ITEM_LUA.count("gap1Sig(gap1Item(") == 2 and r"\nImplicits: 0\n" in r.ITEM_LUA
