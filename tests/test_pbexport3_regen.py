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


def test_the_real_stat_renames_are_pursuit_and_retreat_iii():
    lines = [x for x in (ROOT / "tools" / "pbexport" / "stat_renames.txt").read_text(encoding="utf-8").splitlines()
             if x.strip() and not x.startswith("#")]
    assert len(lines) == 2 and all(x.split(" -> ")[0].endswith("_in_past_2_seconds") for x in lines)
    assert all(x.split(" -> ")[1].endswith("_in_past_4_seconds") for x in lines)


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
