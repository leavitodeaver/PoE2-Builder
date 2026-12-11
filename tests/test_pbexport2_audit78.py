"""PBEXPORT2: AUDIT78 A67-136 (a failed stub classification fails the overlay's check) and A67-137 (no liveness data
for the overlay's game build fails it: else every stub-added gem stays out of the search, silently). Pure."""
import json
import sys
from pathlib import Path

import pytest

from builder.pob import data10

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "pbexport"))

import regen_pob_data as regen  # noqa: E402


def _overlay(folder: Path, **info) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "manifest.json").write_text(json.dumps({"label": "t", "files": [], **info}), encoding="utf-8")
    return folder


@pytest.fixture
def game_root(monkeypatch, tmp_path):
    monkeypatch.setattr(data10, "ROOT", tmp_path)
    return tmp_path


def _live(root: Path, build: str) -> None:
    (root / "data" / f"game-{build}").mkdir(parents=True)
    (root / "data" / f"game-{build}" / "live.json").write_text('{"gems": {}}', encoding="utf-8")


CHECKS = {"export": "ok", "sweep": {"report": "r.md"}}


def test_a_failed_stub_classification_fails_the_check(game_root, tmp_path):
    _live(game_root, "27308842")
    bad = _overlay(tmp_path / "bad", stubs=True, game_build="27308842", checks=CHECKS,
                   stub_mappings="failed (classify_stubs.py): the stubs carry the hand statMaps only")
    assert not data10.checks_passed(bad)
    good = _overlay(tmp_path / "good", stubs=True, game_build="27308842", checks=CHECKS, stub_mappings="ok")
    assert data10.checks_passed(good)


def test_no_live_json_for_the_build_fails_the_check_until_it_exists(game_root, tmp_path):
    over = _overlay(tmp_path / "o", stubs=True, game_build="27308842", checks=CHECKS, stub_mappings="ok")
    assert not data10.checks_passed(over)
    assert data10.live_status("Flammability", over) == "no live.json for game build 27308842"
    _live(game_root, "27308842")
    assert data10.checks_passed(over)


def test_an_overlay_without_stubs_needs_neither(game_root, tmp_path):
    assert data10.checks_passed(_overlay(tmp_path / "n", stubs=False, game_build="1", checks=CHECKS))


@pytest.mark.parametrize("result, stubs, mapped, ok", [
    (0, True, "ok", True),
    (0, True, "failed (classify_stubs.py): ...", False),  # A67-136
    (0, True, "not run", False),
    (3, True, "ok", False),
    (0, False, "not run", True),  # --no-stubs
])
def test_regen_export_check(result, stubs, mapped, ok):
    # (live.json, A67-137, is read by data10.checks_passed at every ask, not baked into the export check)
    assert regen.export_check(result, stubs, mapped) is ok


def test_base_renames_by_id_and_whole_line_rewrite(tmp_path):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    old.write_text(json.dumps([{"Id": "Q13", "Name": "Wyrm Quarterstaff"}, {"Id": "A", "Name": "Same"},
                               {"Id": "B", "Name": "Dup"}, {"Id": "C", "Name": "Dup"}]), encoding="utf-8")
    new.write_text(json.dumps([{"Id": "Q13", "Name": "Aeonic Quarterstaff"}, {"Id": "A", "Name": "Same"},
                               {"Id": "B", "Name": "X"}, {"Id": "C", "Name": "Y"}]), encoding="utf-8")
    renames = regen.base_renames(old, new)
    assert renames == {"Wyrm Quarterstaff": "Aeonic Quarterstaff"}  # an old name on two ids is ambiguous: left
    uniques = tmp_path / "src" / "Export" / "Uniques"
    uniques.mkdir(parents=True)
    (uniques / "staff.lua").write_bytes(b"[[\nCollapsing Horizon\nWyrm Quarterstaff\r\nNot Wyrm Quarterstaff\n]]")
    done = regen.rename_unique_bases(tmp_path / "src", renames)
    text = (uniques / "staff.lua").read_bytes().decode("utf-8")
    assert done == ["staff.lua: Wyrm Quarterstaff -> Aeonic Quarterstaff"]
    assert "\nAeonic Quarterstaff\r\n" in text and "Not Wyrm Quarterstaff" in text


def test_renames_in_effect_on_a_reused_work_copy(tmp_path):
    """(PBEXPORT2, the manager's 10:07 ask) a second regen on the same --work makes no rename (they're already there), but
    the manifest still lists every rename the templates carry: game-27312575's manifest read [] before this."""
    renames = {"Wyrm Quarterstaff": "Aeonic Quarterstaff"}
    original = tmp_path / "vendor"
    original.mkdir()
    (original / "staff.lua").write_bytes(b"[[\nCollapsing Horizon\nWyrm Quarterstaff\r\n]]")
    uniques = tmp_path / "src" / "Export" / "Uniques"
    uniques.mkdir(parents=True)
    (uniques / "staff.lua").write_bytes((original / "staff.lua").read_bytes())
    assert regen.rename_unique_bases(tmp_path / "src", renames)  # first run: made
    assert regen.rename_unique_bases(tmp_path / "src", renames) == []  # reused work copy: nothing left to make
    assert regen.renames_in_effect(tmp_path / "src", renames, original) == [
        "staff.lua: Wyrm Quarterstaff -> Aeonic Quarterstaff"]


def test_extend_skill_types_appends_the_names_pob_lacks(tmp_path):
    """(PBEXPORT2, the 1.0 sweep) real PoB failed to boot on game-27312575: act_str.lua used SkillType.Hit etc., which
    PoB's hand-kept enum lacked (nil table index). Missing names go after the highest value; existing ones never move."""
    data = tmp_path / "src" / "Data"
    (data / "Skills").mkdir(parents=True)
    (data / "Global.lua").write_bytes(b"X = 1\r\nSkillType = {\r\n\tAttack = 1,\r\n\tSpell = 2, -- note\r\n}\r\nY = 2\r\n")
    (data / "Skills" / "act_str.lua").write_text(
        "skillTypes = { [SkillType.Attack] = true, [SkillType.Strike] = true, [SkillType.Hit] = true, }", encoding="utf-8")
    assert regen.extend_skill_types(tmp_path / "src") == ["Hit", "Strike"]
    text = (data / "Global.lua").read_bytes().decode("utf-8")
    assert "\tAttack = 1,\r\n\tSpell = 2, -- note\r\n\tHit = 3," in text and "\tStrike = 4," in text
    assert text.endswith("}\r\nY = 2\r\n")
    assert regen.extend_skill_types(tmp_path / "src") == []  # a second run adds nothing


def test_guard_vaal_named_gems(tmp_path):
    """(PBEXPORT2, the 1.0 sweep) PoB's Data.lua reads every gem id holding "Vaal" as a Vaal gem and indexes by its
    secondaryGrantedEffectId: 1.0's banner "Vaal Standard" had none (nil index, no boot). It gets its own effect id."""
    data = tmp_path / "src" / "Data"
    data.mkdir(parents=True)
    (data / "Gems.lua").write_bytes(
        b'return {\r\n\t["Metadata/Items/Gems/SkillGemCulturalBannerVaal"] = {\r\n\t\tname = "Vaal Standard",\r\n'
        b'\t\tgrantedEffectId = "CulturalBannerVaalPlayer",\r\n\t\ttags = {\r\n\t\t\tbuff = true,\r\n\t\t},\r\n\t},\r\n'
        b'\t["Metadata/Items/Gems/SkillGemVaalX"] = {\r\n\t\tgrantedEffectId = "X",\r\n'
        b'\t\tsecondaryGrantedEffectId = "VaalX",\r\n\t},\r\n}\r\n')
    assert regen.guard_vaal_named_gems(tmp_path / "src") == ["Metadata/Items/Gems/SkillGemCulturalBannerVaal"]
    text = (data / "Gems.lua").read_bytes().decode("utf-8")
    assert '\t\tgrantedEffectId = "CulturalBannerVaalPlayer",\r\n\t\tsecondaryGrantedEffectId = "CulturalBannerVaalPlayer",' in text
    assert text.count("secondaryGrantedEffectId") == 2  # a real Vaal gem keeps its own
    assert regen.guard_vaal_named_gems(tmp_path / "src") == []


def test_keep_read_constants(tmp_path):
    """(PBEXPORT2, the 1.0 sweep) a constant the build dropped that PoB's code reads keeps PoB's value (labelled);
    one PoB doesn't read is left out (1.0: CalcSetup's trap / mine limits were nil, so ModDB failed at boot)."""
    vendor = tmp_path / "vendor"
    (vendor / "Data").mkdir(parents=True)
    (vendor / "Modules").mkdir()
    (vendor / "Classes").mkdir()
    (vendor / "Modules" / "CalcSetup.lua").write_text('x = data.characterConstants["base_number_of_traps_allowed"]')
    (vendor / "Data" / "Misc.lua").write_bytes(
        b'data.characterConstants = {\r\n\t["life"] = 1,\r\n\t["base_number_of_traps_allowed"] = 15,\r\n'
        b'\t["number_of_banners_allowed"] = 1,\r\n}\r\n')
    src = tmp_path / "src"
    (src / "Data").mkdir(parents=True)
    (src / "Data" / "Misc.lua").write_bytes(b'data.characterConstants = {\r\n\t["life"] = 2,\r\n}\r\n')
    assert regen.keep_read_constants(src, vendor) == ["data.characterConstants.base_number_of_traps_allowed = 15"]
    text = (src / "Data" / "Misc.lua").read_bytes().decode("utf-8")
    assert '\t["life"] = 2,\r\n\t["base_number_of_traps_allowed"] = 15, -- (PBEXPORT2)' in text
    assert "banners" not in text
    assert regen.keep_read_constants(src, vendor) == []  # a second run adds nothing


def test_a_dropped_constant_the_game_states_takes_the_games_value(tmp_path):
    """(PBEXPORT2, AUDIT80 A80-22) 1.0 dropped base_number_of_traps_allowed from Character.ot but states it in KeywordPopups
    Trap ("Your Trap [Limit] is 5"): the game's 5, cited, not PoB's 0.5 15; a key the game states nowhere keeps PoB's."""
    vendor = tmp_path / "vendor"
    (vendor / "Data").mkdir(parents=True)
    (vendor / "Modules").mkdir()
    (vendor / "Classes").mkdir()
    (vendor / "Modules" / "CalcSetup.lua").write_text(
        'a = data.characterConstants["base_number_of_traps_allowed"] b = data.characterConstants["base_number_of_remote_mines_allowed"]')
    (vendor / "Data" / "Misc.lua").write_bytes(
        b'data.characterConstants = {\n\t["base_number_of_traps_allowed"] = 15,\n\t["base_number_of_remote_mines_allowed"] = 15,\n}\n')
    src = tmp_path / "src"
    (src / "Data").mkdir(parents=True)
    (src / "Data" / "Misc.lua").write_bytes(b'data.characterConstants = {\n\t["life"] = 2,\n}\n')
    tables = tmp_path / "tables"
    tables.mkdir()
    (tables / "KeywordPopups.json").write_text(json.dumps([{"Id": "Trap", "Description": "By default:\r\n• Your Trap [Limit] is 5\r\n"}]),
                                               encoding="utf-8")
    kept = regen.keep_read_constants(src, vendor, tables)
    assert kept[0].startswith("data.characterConstants.base_number_of_traps_allowed = 5 (the game's KeywordPopups Trap")
    assert kept[1] == "data.characterConstants.base_number_of_remote_mines_allowed = 15"
    text = (src / "Data" / "Misc.lua").read_text(encoding="utf-8")
    assert '["base_number_of_traps_allowed"] = 5, -- (PBEXPORT2) not in this build\'s tables; the game states it' in text
    assert regen.popup_constants(None) == {} and regen.popup_constants(tmp_path / "none") == {}


def test_a_base_rule_whose_abstract_item_the_build_moved_follows_it(tmp_path):
    """(the manager's ruling 11 Dec 12:13, 3) 1.0 moved the traps' abstract item (Metadata/Items/TrapTools/AbstractTrapTool
    -> .../Weapons/TwoHandWeapons/TwoHandTraps/AbstractTrapTool): PoB's rule matched nothing and traptool.lua came out
    empty. The rule follows the one new parent with the same last part; a rule that matched nothing before stays quiet."""
    bases = tmp_path / "src" / "Export" / "Bases"
    bases.mkdir(parents=True)
    (bases / "traptool.txt").write_text("#type TrapTool\n\n#baseMatch BaseType Metadata/Items/TrapTools/AbstractTrapTool\nend",
                                        encoding="utf-8")
    (bases / "ring.txt").write_text("#type Ring\n#baseMatch BaseType Metadata/Items/Rings/AbstractRing\n"
                                    "#baseMatch BaseType Metadata/Items/Rings/RingDemigods\n"
                                    "#baseMatch Metadata/Items/Rings/FourRing%d+\nend", encoding="utf-8")
    old, new = tmp_path / "old.json", tmp_path / "new.json"
    ring = {"Id": "Metadata/Items/Rings/FourRing1", "InheritsFrom": "Metadata/Items/Rings/AbstractRing"}
    old.write_text(json.dumps([ring, {"Id": "Metadata/Items/TrapTools/FourTrap1",
                                      "InheritsFrom": "Metadata/Items/TrapTools/AbstractTrapTool"}]), encoding="utf-8")
    new.write_text(json.dumps([ring, {"Id": "Metadata/Items/Weapons/TwoHandWeapons/Traps/FourTrap1",
                                      "InheritsFrom": "Metadata/Items/Weapons/TwoHandWeapons/TwoHandTraps/AbstractTrapTool"}]),
                   encoding="utf-8")
    moved, unmatched = regen.rematch_bases(tmp_path / "src", new, old)
    assert moved == ["traptool.txt: Metadata/Items/TrapTools/AbstractTrapTool -> "
                     "Metadata/Items/Weapons/TwoHandWeapons/TwoHandTraps/AbstractTrapTool"]
    assert unmatched == []  # RingDemigods matched nothing in the old build either
    assert "#baseMatch BaseType Metadata/Items/Weapons/TwoHandWeapons/TwoHandTraps/AbstractTrapTool\n" in (
        bases / "traptool.txt").read_text(encoding="utf-8")
    assert regen.rematch_bases(tmp_path / "src", new, old) == ([], [])  # a second run: nothing left to move
    # without the old build every unmatched rule is listed
    assert regen.rematch_bases(tmp_path / "src", new)[1] == ["ring.txt: Metadata/Items/Rings/RingDemigods (0 candidates)"]


def test_skills_granted_by_display_only_implicit_mods_become_grants_skill_lines(tmp_path):
    """1.0 grants Raise Shield / Parry / Shrapnel Trap through display-only implicit Mods (0.5: ItemInherentSkills, which
    PoB's bases.lua writes as "Grants Skill:"); PoB's script knows only the spear's, so the overlay's shields granted
    nothing. The step writes PoB's own line after a base's implicit lines, keeps CRLF, runs once, leaves the sword out."""
    tables = tmp_path / "tables"
    tables.mkdir()
    (tables / "Mods.json").write_text(json.dumps([{"Id": "ShieldImplicitDisplayRaiseShield1"},
                                                  {"Id": "BucklerImplicitDisplayParry1"},
                                                  {"Id": "SwordImplicitDisplayOffHandParry1"}, {"Id": "RunicWard"}]),
                                      encoding="utf-8")
    (tables / "BaseItemTypes.json").write_text(json.dumps([
        {"Name": "Braced Tower Shield", "Implicit_Mods": [3, 0]}, {"Name": "Hardwood Targe", "Implicit_Mods": [1]},
        {"Name": "Shortsword", "Implicit_Mods": [2]}]), encoding="utf-8")
    bases = tmp_path / "src" / "Data" / "Bases"
    bases.mkdir(parents=True)
    text = ('itemBases["Braced Tower Shield"] = {\n\ttype = "Shield",\n\timplicit = "Recover (15-25) Runic Ward when you Block",\n'
            '\timplicitModTypes = { },\n}\nitemBases["Hardwood Targe"] = {\n\ttype = "Shield",\n\timplicitModTypes = { },\n}\n'
            'itemBases["Shortsword"] = {\n\ttype = "One Hand Sword",\n\timplicitModTypes = { },\n}\n')
    (bases / "shield.lua").write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    assert regen.display_skill_implicits(tmp_path / "src", tables) == {"Raise Shield": 1, "Parry": 1}
    out = (bases / "shield.lua").read_bytes().decode("utf-8")
    assert "\r\n" in out and "\n" not in out.replace("\r\n", "")
    assert '\timplicit = "Recover (15-25) Runic Ward when you Block\\nGrants Skill: Raise Shield",\r\n' in out
    assert 'itemBases["Hardwood Targe"] = {\r\n\ttype = "Shield",\r\n\timplicit = "Grants Skill: Parry",\r\n' in out
    assert "Shortsword\"] = {\r\n\ttype = \"One Hand Sword\",\r\n\timplicitModTypes" in out  # the sword left out
    assert regen.display_skill_implicits(tmp_path / "src", tables) == {}  # once
    assert "SwordImplicitDisplayOffHandParry1" in regen.DISPLAY_SKILLS_LEFT_OUT


def test_1_0_added_attack_times_reach_the_overlay_as_pobs_own_stat(tmp_path):
    """(AUDIT83 A80-30) 1.0's Added Attack Time (GrantedEffectsPerLevel column 23, ms) has no column in PoB's skills.lua,
    so the overlay's Boneshatter had none and attacked ~x1.5 too fast. Written into every stat set's constantStats as
    PoB's additional_weapon_base_attack_time_ms; CRLF kept; once; a value that varies by level is listed, not written."""
    tables = tmp_path / "tables"
    tables.mkdir()
    (tables / "GrantedEffects.json").write_text(json.dumps([{"Id": "BoneshatterPlayer"}, {"Id": "OddPlayer"},
                                                            {"Id": "FireballPlayer"}]), encoding="utf-8")
    (tables / "GrantedEffectsPerLevel.json").write_text(json.dumps(
        [{"GrantedEffect": 0, "Level": 1, "_unnamed23": 450}, {"GrantedEffect": 0, "Level": 20, "_unnamed23": 450},
         {"GrantedEffect": 1, "Level": 1, "_unnamed23": 100}, {"GrantedEffect": 1, "Level": 2, "_unnamed23": 200},
         {"GrantedEffect": 2, "Level": 1, "_unnamed23": 0}]), encoding="utf-8")
    skills = tmp_path / "src" / "Data" / "Skills"
    skills.mkdir(parents=True)
    sets = "\t\t[%d] = {\n\t\t\tconstantStats = {\n\t\t\t\t{ \"x\", 1 },\n\t\t\t},\n\t\t},\n"
    text = ('skills["BoneshatterPlayer"] = {\n\tstatSets = {\n' + sets % 1 + sets % 2 + "\t}\n}\n"
            'skills["FireballPlayer"] = {\n\tstatSets = {\n' + sets % 1 + "\t}\n}\n"
            'skills["OddPlayer"] = {\n\tstatSets = {\n' + sets % 1 + "\t}\n}\n")
    (skills / "act_str.lua").write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    assert regen.added_attack_times(tmp_path / "src", tables) == ({"BoneshatterPlayer": 450}, ["OddPlayer"])
    out = (skills / "act_str.lua").read_bytes().decode("utf-8")
    line = '\t\t\t\t{ "additional_weapon_base_attack_time_ms", 450 },\r\n'
    assert out.count(line) == 2 and "\n" not in out.replace("\r\n", "")
    fireball = out[out.index('skills["FireballPlayer"]'):]
    assert "additional_weapon_base_attack_time_ms" not in fireball
    assert regen.added_attack_times(tmp_path / "src", tables) == ({}, ["OddPlayer"])  # once


def test_a_skill_type_the_build_renamed_keeps_pobs_value(tmp_path):
    """(AUDIT82 A67-168) The game names a skill type by its ActiveSkillType row; 1.0 renamed row 0 Damage -> Hit and row 9
    RequiresShield -> ShieldSkill. As new enum values PoB's code testing the old names (CalcActiveSkill 179: Damage sets
    the hit flag; 500: RequiresShield needs a shield) never fired on the overlay's skills. A renamed type takes the old
    name's value and is listed in SkillTypeAlias; a genuinely new type still goes after the top value."""
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    (old / "ActiveSkillType.json").write_text(json.dumps([{"Id": "Damage"}, {"Id": "Attack"}, {"Id": "RequiresShield"}]),
                                              encoding="utf-8")
    (new / "ActiveSkillType.json").write_text(json.dumps([{"Id": "Hit"}, {"Id": "Attack"}, {"Id": "ShieldSkill"},
                                                          {"Id": "Strike"}]), encoding="utf-8")
    aliases = regen.renamed_skill_types(old, new)
    assert aliases == {"Hit": "Damage", "ShieldSkill": "RequiresShield"}
    assert regen.renamed_skill_types(None, new) == {}
    data = tmp_path / "src" / "Data"
    (data / "Skills").mkdir(parents=True)
    (data / "Global.lua").write_bytes(b"SkillType = {\r\n\tDamage = 1,\r\n\tAttack = 2,\r\n\tRequiresShield = 10,\r\n}\r\n"
                                      b"KeywordFlag = { }\r\n")
    (data / "Skills" / "act_str.lua").write_text(
        "skillTypes = { [SkillType.Hit] = true, [SkillType.ShieldSkill] = true, [SkillType.Strike] = true, }",
        encoding="utf-8")
    assert regen.extend_skill_types(tmp_path / "src", aliases) == ["Hit", "ShieldSkill", "Strike"]
    text = (data / "Global.lua").read_bytes().decode("utf-8")
    assert "\tHit = 1, -- (PBEXPORT2) the game's new name for Damage\r\n" in text
    assert "\tShieldSkill = 10, -- (PBEXPORT2) the game's new name for RequiresShield\r\n" in text
    assert "\tStrike = 11, -- (PBEXPORT2) new in the game data" in text
    assert text.index("}\r\n") < text.index('SkillTypeAlias = { Hit = "Damage", ShieldSkill = "RequiresShield", }\r\n')
    assert text.endswith("KeywordFlag = { }\r\n")
