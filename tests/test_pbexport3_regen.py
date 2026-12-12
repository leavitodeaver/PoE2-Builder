"""(PBEXPORT3) The regen's pre-switch fixes, on small made-up tables (no game files needed):
- A80-36: a skill type the build renamed at a SHIFTED row is found by its carrier skills (MeleeSingleTarget -> Strike);
- A80-40: a statMap key whose stat the build renamed is moved to the new id (Retreat III's 2 s -> 4 s);
- RECHECK6 / A80-38: unique template rows the build replaced / added (Redblade's double Power, Original Sin's line), and
  the bare-id lines left are listed with why."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "pbexport"))

import regen_pob_data as regen  # noqa: E402


def _tables(path: Path, types: list[str], skills: dict[str, list[str]]) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "ActiveSkillType.json").write_text(json.dumps([{"Id": t} for t in types]))
    (path / "ActiveSkills.json").write_text(json.dumps(
        [{"Id": s, "ActiveSkillTypes": [types.index(t) for t in ts]} for s, ts in skills.items()]))
    return path


def test_a_rename_at_a_shifted_row_is_found_by_its_carriers(tmp_path):
    strikes = [f"strike{i}" for i in range(10)]
    old = _tables(tmp_path / "old", ["Attack", "Damage", "Trapped", "MeleeSingleTarget", "Melee"],
                  {**{s: ["Attack", "Damage", "MeleeSingleTarget", "Melee"] for s in strikes},
                   "trap": ["Trapped", "Damage"], "spin": ["Attack", "Melee"]})
    # 1.0: row 1 renamed in place (Damage -> Hit); MeleeSingleTarget gone, Strike added at another row; Trapped gone
    new = _tables(tmp_path / "new", ["Attack", "Hit", "Melee", "Strike", "ThrowsTrap"],
                  {**{s: ["Attack", "Hit", "Strike", "Melee"] for s in strikes},
                   "strike_new": ["Attack", "Strike", "Melee"], "trap": ["ThrowsTrap", "Hit"], "spin": ["Attack", "Melee"]})
    found = regen.renamed_skill_types(old, new)
    assert found == {"Hit": "Damage", "Strike": "MeleeSingleTarget"}  # Trapped: 1 carrier, too few to call a rename


def test_a_partial_carrier_match_is_not_a_rename(tmp_path):
    skills = [f"s{i}" for i in range(10)]
    old = _tables(tmp_path / "old", ["Old", "Attack"], {s: ["Attack", "Old"] for s in skills})  # (no row pairs by position)
    # only 8 of the 10 old carriers carry the new type: under 90%, no alias
    new = _tables(tmp_path / "new", ["Attack", "New"],
                  {s: ["Attack", "New"] if i < 8 else ["Attack"] for i, s in enumerate(skills)})
    assert regen.renamed_skill_types(old, new) == {}


def test_stat_renames_move_the_statmap_key_only_when_the_build_renamed_the_stat(tmp_path):
    src = tmp_path / "src"
    (src / "Export" / "Skills").mkdir(parents=True)
    tpl = src / "Export" / "Skills" / "sup_dex.txt"
    tpl.write_bytes(b'statMap = {\r\n\t["retreat_in_past_2_seconds"] = {\r\n\t\tmod("Damage", "MORE", nil),\r\n\t},\r\n}\r\n')
    pairs = tmp_path / "pairs.txt"
    pairs.write_text("# a comment\nretreat_in_past_2_seconds -> retreat_in_past_4_seconds\nkept_2 -> kept_4\n")
    tables = tmp_path / "t"
    tables.mkdir()
    (tables / "Stats.json").write_text(json.dumps([{"Id": "retreat_in_past_4_seconds"}, {"Id": "kept_2"},
                                                   {"Id": "kept_4"}]))
    applied, skipped = regen.apply_stat_renames(src, None, tables, pairs)
    assert applied == ["sup_dex.txt: retreat_in_past_2_seconds -> retreat_in_past_4_seconds"]
    assert len(skipped) == 1 and skipped[0].startswith("kept_2 -> kept_4: old present")
    assert b'["retreat_in_past_4_seconds"] = {\r\n' in tpl.read_bytes()  # (CRLF kept)
    assert regen.apply_stat_renames(src, None, tables, pairs)[0] == []  # a reused --work: nothing left to move


def test_the_real_stat_renames_are_pursuit_retreat_and_a80_43s():
    lines = [x for x in (ROOT / "tools" / "pbexport" / "stat_renames.txt").read_text(encoding="utf-8").splitlines()
             if x.strip() and not x.startswith("#")]
    pairs = dict(x.split(" -> ") for x in lines)
    assert len(pairs) == 11 and sum(k.endswith("_in_past_2_seconds") for k in pairs) == 2
    # (PBEXPORT4, AUDIT85 A80-43) Rearm, Multiple Traps, Culling Strike, Uhtred's Constellation, then Arakaali's cap,
    # Loyalty, Medved's Felling x2, Muster
    assert pairs["hazard_rearm_%_chance"] == "hazard_rearm_surpassing_%_chance"
    assert pairs["number_of_additional_traps_to_throw"] == "base_number_of_additional_traps_to_attempt_to_throw"
    assert pairs["support_culling_strike_vs_rare_or_unique_enemy"] == "culling_strike_vs_rare_or_unique_enemy"
    assert pairs["support_added_cooldown_count_if_not_instant"] == "added_cooldown_count_if_not_instant"
    assert pairs["support_debilitate_hit_damage_max_poison_stacks"] == "support_debilitate_hit_damage_+%_final_max"


def test_stat_renames_also_move_skillstatmap_keys(tmp_path):
    """(PBEXPORT4, A80-43) 3 of the 4 renames are keys in PoB's global Data/SkillStatMap.lua, not in a template."""
    src = tmp_path / "src"
    (src / "Export" / "Skills").mkdir(parents=True)
    (src / "Data").mkdir()
    ssm = src / "Data" / "SkillStatMap.lua"
    ssm.write_bytes(b'return function(mod, flag, skill)\r\nreturn {\r\n["hazard_rearm_%_chance"] = {\r\n'
                    b'\tmod("HazardRearmChance", "BASE", nil),\r\n},\r\n}\r\nend\r\n')
    pairs = tmp_path / "pairs.txt"
    pairs.write_text("hazard_rearm_%_chance -> hazard_rearm_surpassing_%_chance\n")
    tables = tmp_path / "t"
    tables.mkdir()
    (tables / "Stats.json").write_text(json.dumps([{"Id": "hazard_rearm_surpassing_%_chance"}]))
    applied, skipped = regen.apply_stat_renames(src, None, tables, pairs)
    assert applied == ["SkillStatMap.lua: hazard_rearm_%_chance -> hazard_rearm_surpassing_%_chance"] and skipped == []
    assert b'["hazard_rearm_surpassing_%_chance"] = {\r\n' in ssm.read_bytes()


def test_stat_maps_10_copy_or_write_the_entry_once(tmp_path):
    """(PBEXPORT4, A80-43) a copy of the old key's entry under the new key (the old stays: it still exists), a body
    into a skill's template statMap, a body into SkillStatMap; a reused --work adds nothing; a stat the build lacks is
    skipped."""
    src = tmp_path / "src"
    (src / "Export" / "Skills").mkdir(parents=True)
    (src / "Data").mkdir()
    ssm = src / "Data" / "SkillStatMap.lua"
    ssm.write_bytes(b'return function(mod, flag, skill)\r\nreturn {\r\n["cast_speed_old"] = {\r\n'
                    b'\tmod("Speed", "INC", nil, ModFlag.Cast),\r\n},\r\n}\r\nend\r\n')
    tpl = src / "Export" / "Skills" / "other.txt"
    tpl.write_bytes(b'#skill LeylinesPlayer\r\n#set LeylinesPlayer\r\nstatMap = {\r\n\t["leylines_spell"] = {\r\n'
                    b'\t\tmod("Damage", "MORE", nil, ModFlag.Spell),\r\n\t},\r\n},\r\n#mods\r\n#skillEnd\r\n\r\n'
                    b'#skill MysticismPlayer\r\n#set MysticismPlayer\r\n#mods\r\n#skillEnd\r\n')
    (src / "Export" / "Skills" / "SkillGemsExport.txt").write_bytes(b'#skill MysticismPlayer\r\n#set MysticismPlayer\r\n'
                                                                   b'#mods\r\n#skillEnd\r\n')
    maps = tmp_path / "maps.txt"
    maps.write_text("# c\n@@ cast_speed_new | SkillStatMap | from cast_speed_old\n\n"
                    "@@ leylines_all | skill:LeylinesPlayer\nmod(\"Damage\", \"MORE\", nil),\n"
                    "@@ mysticism | skill:MysticismPlayer\nmod(\"Damage\", \"MORE\", nil, ModFlag.Spell),\nvalue = 15,\n"
                    "@@ parry | SkillStatMap\nflag(\"CanParry\"),\nvalue = 50,\n"
                    "@@ not_in_build | SkillStatMap\nflag(\"X\"),\n")
    tables = tmp_path / "t"
    tables.mkdir()
    (tables / "Stats.json").write_text(json.dumps([{"Id": i} for i in
                                                   ("cast_speed_old", "cast_speed_new", "leylines_all", "mysticism", "parry")]))
    applied, skipped = regen.apply_stat_maps_10(src, tables, maps)
    assert applied == ["SkillStatMap: cast_speed_new (from cast_speed_old)", "skill:LeylinesPlayer: leylines_all",
                       "skill:MysticismPlayer: mysticism", "SkillStatMap: parry"]
    assert skipped == ["not_in_build (SkillStatMap): absent from this build's Stats"]
    s = ssm.read_bytes().decode()
    assert '["cast_speed_old"] = {' in s  # (kept: the old id still exists)
    assert '["cast_speed_new"] = {\r\n\tmod("Speed", "INC", nil, ModFlag.Cast),\r\n},\r\n' in s
    assert '["parry"] = {\r\n\tflag("CanParry"),\r\n\tvalue = 50,\r\n},\r\n}\r\nend\r\n' in s
    t = tpl.read_bytes().decode()
    assert 'statMap = {\r\n\t["leylines_all"] = {\r\n\t\tmod("Damage", "MORE", nil),\r\n\t},\r\n\t["leylines_spell"]' in t
    assert ('#set MysticismPlayer\r\nstatMap = {\r\n\t["mysticism"] = {\r\n\t\tmod("Damage", "MORE", nil, ModFlag.Spell),'
            '\r\n\t\tvalue = 15,\r\n\t},\r\n},\r\n#mods') in t
    assert b"statMap" not in (src / "Export" / "Skills" / "SkillGemsExport.txt").read_bytes()
    again, skipped2 = regen.apply_stat_maps_10(src, tables, maps)
    assert again == [] and len(skipped2) == 5 and all("already mapped" in x for x in skipped2[:4])


def test_the_real_stat_maps_10_parse_and_name_1_0_stats():
    """Every entry of the real file names a stat of the 1.0 overlay's build (27331740) when its tables are on disk."""
    tables = ROOT.parent.parent.parent / "data" / "game-27331740" / "tables"
    text = (ROOT / "tools" / "pbexport" / "stat_maps_10.txt").read_text(encoding="utf-8")
    news = [ln[2:].split("|")[0].strip() for ln in text.splitlines() if ln.startswith("@@")]
    assert "base_skill_applies_parry" in news and "inflict_impale_X_times_on_hit" in news
    assert len(news) == 18  # (PBEXPORT4's 13 - Mysticism's 2 (PBEXPORT5, A80-44) + REWORK1's Fresh Clip x2, Brutality
    # x2, Charge Inhibitor, Pin II, Olroth's Conviction; Innocence's Ambition's two taken out, the manager 12 Dec 02:08)
    # (PBEXPORT5, AUDIT87 A80-44) no Mysticism entry: MECHC103's recovery.mysticism_10 is the one owner of its MORE
    assert "you_have_mysticism_while_on_full_energy_shield" not in news
    if (tables / "Stats.json").is_file():
        have = {r["Id"] for r in json.loads((tables / "Stats.json").read_text(encoding="utf-8"))}
        assert [n for n in news if n not in have] == []


def test_unique_template_fixes_rename_and_add_once(tmp_path):
    src = tmp_path / "src"
    udir = src / "Export" / "Uniques"
    udir.mkdir(parents=True)
    (udir / "shield.lua").write_bytes(b"return {\r\n[[\r\nRedblade Banner\r\nHeraldric Tower Shield\r\n"
                                      b"UniqueStrength34\r\nUniqueEnemiesInPresenceMonsterPower1\r\n]],\r\n}\r\n")
    (udir / "ring.lua").write_bytes(b"return {\r\n[[\r\nOther Ring\r\nGold Ring\r\nUniqueElementalDamageConvertToChaos1\r\n"
                                    b"]],[[\r\nOriginal Sin\r\nAmethyst Ring\r\n{variant:2}UniqueChaosResist21\r\n"
                                    b"UniqueElementalDamageConvertToChaos1\r\n{variant:1}UniqueChaosResistanceIsZero1\r\n]],\r\n}\r\n")
    tables = tmp_path / "t"
    tables.mkdir()
    (tables / "Mods.json").write_text(json.dumps([{"Id": "UniqueEnemiesInPresenceMonsterPowerDoubled1"},
                                                  {"Id": "UniqueLoreweaveOriginalSin2"}]))
    applied, skipped = regen.fix_unique_templates(src, tables, ROOT / "tools" / "pbexport" / "unique_mod_fixes.txt")
    assert skipped == [] and len(applied) == 2
    shield = (udir / "shield.lua").read_bytes().decode()
    assert "\r\nUniqueEnemiesInPresenceMonsterPowerDoubled1\r\n" in shield and "MonsterPower1\r" not in shield
    ring = (udir / "ring.lua").read_bytes().decode()
    # added after the conversion line of Original Sin only, not of the ring before it
    assert ring.count("UniqueLoreweaveOriginalSin2") == 1
    assert "UniqueElementalDamageConvertToChaos1\r\n{variant:2}UniqueLoreweaveOriginalSin2\r\n{variant:1}" in ring
    assert regen.fix_unique_templates(src, tables, ROOT / "tools" / "pbexport" / "unique_mod_fixes.txt") == ([], [])


def test_a_fix_whose_new_row_the_build_lacks_is_skipped(tmp_path):
    src = tmp_path / "src"
    (src / "Export" / "Uniques").mkdir(parents=True)
    (src / "Export" / "Uniques" / "shield.lua").write_text("UniqueEnemiesInPresenceMonsterPower1\n")
    tables = tmp_path / "t"
    tables.mkdir()
    (tables / "Mods.json").write_text("[]")
    applied, skipped = regen.fix_unique_templates(src, tables, ROOT / "tools" / "pbexport" / "unique_mod_fixes.txt")
    assert applied == [] and len(skipped) == 2
    assert (src / "Export" / "Uniques" / "shield.lua").read_text() == "UniqueEnemiesInPresenceMonsterPower1\n"


def test_bare_id_unique_lines_are_listed_with_why(tmp_path):
    src = tmp_path / "src"
    (src / "Data" / "Uniques").mkdir(parents=True)
    (src / "Data" / "Uniques" / "gloves.lua").write_text(
        "Dreadfist\nBolstered Mitts\nCritical Hits inflict Impale\nUniqueCriticalsCannotConsumeImpale1\n"
        "{variant:1}UniqueGoneRow1\nAdds 1 to 2 Damage\n")
    tables = tmp_path / "t"
    tables.mkdir()
    (tables / "Mods.json").write_text(json.dumps([{"Id": "UniqueCriticalsCannotConsumeImpale1", "Stat1": 0}]))
    (tables / "Stats.json").write_text(json.dumps([{"Id": "dummy_stat_display_nothing"}]))
    got = regen.raw_id_unique_lines(src, tables)
    assert got == ["gloves.lua:4 UniqueCriticalsCannotConsumeImpale1: the row shows nothing (dummy_stat_display_nothing)",
                   "gloves.lua:5 {variant:1}UniqueGoneRow1: not a Mods row of this build"]


def test_trapped_is_aliased_to_throwstrap_by_meaning_with_its_numbers(tmp_path):
    """(the manager 23:51) Trapped's 0.5 carriers carry neither 1.0 trap type: the alias is by meaning (PoB's Trapped
    line 1.0 still words is the throw's cost), labelled BEST JUDGMENT, with the overlap numbers for the manifest."""
    old = _tables(tmp_path / "old", ["Trapped", "Attack"], {f"t{i}": ["Trapped"] for i in range(4)})
    new = _tables(tmp_path / "new", ["Attack", "ThrowsTrap", "TriggeredByTrap"],
                  {**{f"x{i}_throw": ["ThrowsTrap"] for i in range(9)}, **{f"x{i}": ["TriggeredByTrap"] for i in range(8)}})
    found = regen.renamed_skill_types(old, new)
    assert found == {}  # (no position pairs, no carrier overlap)
    got = regen.meaning_aliases(old, new, found)
    assert list(got) == ["ThrowsTrap"] and got["ThrowsTrap"]["old"] == "Trapped"
    assert (got["ThrowsTrap"]["old_carriers"], got["ThrowsTrap"]["new_carriers"], got["ThrowsTrap"]["overlap"]) == (4, 9, 0)
    assert got["ThrowsTrap"]["label"] == "BEST JUDGMENT"
    # a build where Trapped still exists: no alias
    assert regen.meaning_aliases(old, old, {}) == {}


def test_bridge_stat_renames_take_both_lists_by_the_builds_stats(tmp_path):
    """(PBEXPORT5, AUDIT87 A80-45) Data/BridgeStatRenames10.lua: stat_renames.txt's pairs need the old id gone and the
    new one present; reader_renames.txt's only the new one present; "= N" is written as the fixed value."""
    pairs = tmp_path / "pairs.txt"
    pairs.write_text("# c\nold_a -> new_a\nkept_b -> new_b\nold_c -> missing_c\n", encoding="utf-8")
    readers = tmp_path / "readers.txt"
    readers.write_text("kept_b -> new_b\nchance_% -> times_X = 100\nold_a -> new_z\n", encoding="utf-8")
    tables = tmp_path / "t"
    tables.mkdir()
    (tables / "Stats.json").write_text(json.dumps([{"Id": i} for i in ("new_a", "kept_b", "new_b", "times_X",
                                                                        "new_z")]))
    src = tmp_path / "src"
    written, skipped = regen.write_bridge_stat_renames(src, tables, pairs, readers)
    assert written == ["old_a -> new_a", "kept_b -> new_b", "chance_% -> times_X = 100"]
    assert len(skipped) == 3  # kept_b (strict: old present), old_c (new absent), old_a's second rename
    lua = (src / "Data" / regen.BRIDGE_RENAMES_FILE).read_text(encoding="utf-8")
    assert '\t["chance_%"] = { "times_X", 100 },' in lua and '\t["old_a"] = { "new_a" },' in lua
    # no Stats table: an empty table, so a reused --work never keeps the last build's file
    assert regen.write_bridge_stat_renames(src, None, pairs, readers)[0] == []
    assert '"new_a"' not in (src / "Data" / regen.BRIDGE_RENAMES_FILE).read_text(encoding="utf-8")


def test_the_real_reader_renames_cover_audit87s_nine_readers(tmp_path):
    """A80-45's nine readers' 0.5 ids are each answered over the 27331740 build (when its tables are on disk)."""
    tables = ROOT.parent.parent.parent / "data" / "game-27331740" / "tables"
    if not (tables / "Stats.json").is_file():
        import pytest
        pytest.skip("no 27331740 tables")
    written, skipped = regen.write_bridge_stat_renames(tmp_path, tables)
    olds = {w.split(" -> ")[0] for w in written}
    assert skipped == []
    assert {"support_debilitate_hit_damage_max_poison_stacks",  # pobaudit1.ARAKAALI_MAX
            "cast_speed_+%_per_num_unique_spells_cast_in_last_8_seconds",  # pobaudit1.RAPID_CASTING_STAT
            "support_elemental_damage_+%_final_per_different_elemental_skill_used_recently",  # models.RISING_TEMPEST_STAT
            "support_varied_troops_damage_+%_final_per_different_persistent_ominion",  # models.MUSTER_STAT
            "companion_takes_%_damage_before_you_from_support",  # recovery.COMPANION_REDIRECT_STAT
            "lose_x%_of_life_per_5_rage_on_supported_skill_use",  # models.MEDVED_STAT
            "support_grants_X_life_flask_charges_on_using_corpse",  # flasks.GORGE_STATS
            "support_grants_X_mana_flask_charges_on_using_corpse",
            "ice_crystal_explosion_impale_chance_%",  # models.CRYSTAL_IMPALE_STAT
            "incinerate_sustains_every_%_of_cast_time"} <= olds  # conditions.INCINERATE_SUSTAIN_STAT
    assert "ice_crystal_explosion_impale_chance_% -> ice_crystal_explosion_impales_X_times_on_hit = 100" in written


def test_raw_extract_follows_the_list_like_extract_raw(tmp_path):
    """(PBEXPORT5, RESILIENCE) --raw: files by path (any case), regex over roots, skipExisting, the same report."""
    import argparse

    raw = tmp_path / "raw"
    for rel, body in (("Data/Balance/Stats.datc64", b"s"), ("Data/statdescriptions/gem.csd", b"g"),
                      ("Data/statdescriptions/sub/x.csd", b"x"), ("Metadata/monsters/a.ot", b"m"), ("build.txt", b"27335028\n")):
        (raw / rel).parent.mkdir(parents=True, exist_ok=True)
        (raw / rel).write_bytes(body)
    out = tmp_path / "ggpk"
    out.mkdir()
    lst = tmp_path / "list.json"
    lst.write_text(json.dumps({"files": ["Data/Balance/stats.datc64", "Data/Balance/Gone.datc64"],
                               "regex": [r"^Data/StatDescriptions/\w+.csd$"], "roots": ["data/statdescriptions"],
                               "skipExisting": True}))
    assert regen.raw_extract(raw, out, lst) == 0
    report = json.loads((out / "extract-report.json").read_text())
    assert report == {"ok": 2, "missing": ["Data/Balance/Gone.datc64"]}
    assert (out / "Data/Balance/stats.datc64").read_bytes() == b"s" and (out / "Data/statdescriptions/gem.csd").is_file()
    assert not (out / "Data/statdescriptions/sub/x.csd").exists() and not (out / "Metadata").exists()
    a = argparse.Namespace(raw=raw, build=None, game=tmp_path / "nogame")
    assert regen.the_build(a) == "27335028"
    a.build = "1"
    assert regen.the_build(a) == "1"
