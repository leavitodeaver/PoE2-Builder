"""DIFF1: tools/pobdiff.py on two small PoB-like folders (pure: git diff --no-index only)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pobdiff", ROOT / "tools" / "pobdiff.py")
pd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pd)

SKILLS_OLD = 'skills["Fireball"] = {\n\tcastTime = 1,\n}\nskills["Frostbolt"] = {\n\tcastTime = 1,\n}\n'
SKILLS_NEW = 'skills["Fireball"] = {\n\tcastTime = 0.8,\n}\nskills["Frostbolt"] = {\n\tcastTime = 1,\n}\n'
UNIQUES_OLD = 'return {\n[[\nKingsguard\nFull Plate\n+10 to Armour\n]],\n}\n'
UNIQUES_NEW = 'return {\n[[\nKingsguard\nFull Plate\n+20 to Armour\n]],\n}\n'


def checkout(root: Path, skills: str, uniques: str) -> Path:
    for rel, text in (("src/Data/Skills/act_int.lua", skills), ("src/Data/Uniques/body.lua", uniques),
                      ("src/Data/Same.lua", "x = 1\n")):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


def test_two_pob_folders_changed_files_and_blocks(tmp_path):
    old = checkout(tmp_path / "old pob", SKILLS_OLD, UNIQUES_OLD)  # a space in the path, as C:/PROJECTS/PoE2 Builder
    new = checkout(tmp_path / "new pob", SKILLS_NEW, UNIQUES_NEW)
    notes = tmp_path / "1.0.0.md"
    notes.write_text("- Text: x\n- Kingsguard now grants more Armour.\n", encoding="utf-8")
    r = pd.run(tmp_path, str(old), str(new), [notes])
    files = {f["file"]: f for fs in r["folders"].values() for f in fs}
    assert set(files) == {"src/Data/Skills/act_int.lua", "src/Data/Uniques/body.lua"}  # Same.lua unchanged
    assert files["src/Data/Skills/act_int.lua"]["names"] == ["Fireball"]
    assert files["src/Data/Skills/act_int.lua"]["names_no_note"] == ["Fireball"]
    assert files["src/Data/Uniques/body.lua"]["names"] == ["Kingsguard"]
    assert files["src/Data/Uniques/body.lua"]["notes"] == {"Kingsguard": ["1.0.0 line 2"]}
    assert "src/Data/Skills" in r["folders"] and "Fireball" in pd.markdown(r)


def test_relative_paths_from_windows_git():
    assert pd.relative('"C://PROJECTS//PoE2 Builder//vendor//PoB//src//Data/Bases/amulet.lua"') == "src/Data/Bases/amulet.lua"
    assert pd.relative("src/Data/{Old => New}/a.lua") == "src/Data/New/a.lua"


TWO_OLD = 'return {\n[[\nThe Anvil\nAmulet\n+1 to Life\n]],[[\nAstramentis\nAmulet\n+80 to all Attributes\n]],\n}\n'
TWO_NEW = 'return {\n[[\nThe Anvil\nAmulet\n+1 to Life\n]],[[\nAstramentis\nAmulet\n+100 to all Attributes\n]],\n}\n'


def test_a_change_to_a_files_second_unique_is_named_after_it(tmp_path):
    """AUDIT74 A67-109: every unique after a file's first opens on ']],[['."""
    assert pd.block_names(TWO_OLD)[8] == "Astramentis"
    old = checkout(tmp_path / "o", SKILLS_OLD, TWO_OLD)
    new = checkout(tmp_path / "n", SKILLS_OLD, TWO_NEW)
    files = {f["file"]: f for fs in pd.run(tmp_path, str(old), str(new))["folders"].values() for f in fs}
    assert files["src/Data/Uniques/body.lua"]["names"] == ["Astramentis"]
