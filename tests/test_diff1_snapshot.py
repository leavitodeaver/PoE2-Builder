"""DIFF1: the full game snapshot (python -m builder.data.gamefiles --full; tools/datamine/export_full.mjs)."""

import json
from pathlib import Path

import pytest

from builder.data import gamefiles

ROOT = Path(__file__).resolve().parents[1]


def test_full_requests_cover_index_tables_and_text_files(tmp_path):
    reqs = gamefiles.full_requests(tmp_path / "snapshot-1", tmp_path / "schema.min.json", tmp_path / "lib")
    assert [r["phase"] for r in reqs] == ["list", "tables", "files", "files", "files"]
    files = reqs[2]
    # (R105-12) the animation set: every monster / pet / npc model .amd, every monster / pet / npc .ao + the .ao files
    # MonsterVarieties names elsewhere, each under its own report
    amd, ao = reqs[3], reqs[4]
    assert (amd["report"], amd["textExts"]) == ("anim-amd", [".amd"]) and "art/models/monsters/" in amd["dirs"]
    assert (ao["report"], ao["textExts"]) == ("anim-ao", [".ao"]) and "metadata/monsters/" in ao["dirs"]
    assert "paths" in ao
    for ext in (".csd", ".ot", ".it", ".psg"):
        assert ext in files["textExts"]
    assert files["dirs"] == ["data/", "metadata/"]
    assert all(r["out"].endswith("snapshot-1") for r in reqs)


def test_full_snapshot_goes_to_a_folder_no_newest_game_reader_picks(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(gamefiles, "steam_build", lambda: ("26744644", "4"))
    monkeypatch.setattr(gamefiles, "export_full", lambda out: seen.setdefault("out", out) and {})
    gamefiles.main(["--full"])
    assert seen["out"].name == "snapshot-26744644"
    # the readers' glob: a snapshot folder is never one of data/game-*
    (tmp_path / "snapshot-26744644").mkdir()
    (tmp_path / "game-26650308").mkdir()
    assert [p.name for p in tmp_path.glob("game-*")] == ["game-26650308"]


def test_full_snapshot_refuses_while_steam_updates(monkeypatch):
    monkeypatch.setattr(gamefiles, "steam_build", lambda: ("26744644", "1026"))
    monkeypatch.setattr(gamefiles, "export_full", lambda out: pytest.fail("exported while updating"))
    with pytest.raises(SystemExit):
        gamefiles.main(["--full"])


SNAP = ROOT / "data" / "snapshot-26744644"


@pytest.mark.skipif(not (SNAP / "export-report-tables.json").exists(), reason="no 26744644 snapshot in this checkout")
def test_the_26744644_snapshot_holds_every_table_its_report_says():
    report = json.loads((SNAP / "export-report-tables.json").read_text(encoding="utf-8"))["tables"]
    exported = {k: v for k, v in report.items() if not v.get("error")}
    assert len(exported) >= 1000
    for name in ("Mods", "Stats", "BaseItemTypes", "SkillGems", "GrantedEffectStatSetsPerLevel", "PassiveSkills",
                 "MonsterVarieties"):
        rows = json.loads((SNAP / "tables" / f"{name}.json").read_text(encoding="utf-8"))
        assert len(rows) == report[name]["rows"] > 0
    # the tables it could not export are only the ones with no schema, and every one of them is empty
    assert all(v["error"] == "no schema" and v["rows"] == 0 for v in report.values() if v.get("error"))


def test_monster_ao_files_come_from_monstervarieties(tmp_path):
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "MonsterVarieties.json").write_text(json.dumps(
        [{"AOFiles": ["Metadata/Effects/X.ao", "Metadata/Monsters/Y.ao"]}, {"AOFiles": ["Metadata/Effects/X.ao"]},
         {"AOFiles": None}]), encoding="utf-8")
    assert gamefiles.monster_ao_files(tmp_path) == ["Metadata/Effects/X.ao", "Metadata/Monsters/Y.ao"]
    assert gamefiles.monster_ao_files(tmp_path / "none") == []


@pytest.mark.skipif(not (SNAP / "export-report-anim-ao.json").exists(), reason="no animation set in the snapshot")
def test_the_26744644_snapshot_holds_the_animation_set():
    for name, least in (("anim-amd", 2500), ("anim-ao", 5300)):
        r = json.loads((SNAP / f"export-report-{name}.json").read_text(encoding="utf-8"))["files"]
        assert r["written"] >= least and not r["failed"]
    assert (SNAP / "files" / "art" / "models" / "monsters" / "breachbossdemonclaw" / "rig.amd").exists()
