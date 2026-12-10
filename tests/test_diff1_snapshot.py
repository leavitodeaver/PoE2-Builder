"""DIFF1: the full game snapshot (python -m builder.data.gamefiles --full; tools/datamine/export_full.mjs)."""

import json
from pathlib import Path

import pytest

from builder.data import gamefiles

ROOT = Path(__file__).resolve().parents[1]


def test_full_requests_cover_index_tables_and_text_files(tmp_path):
    reqs = gamefiles.full_requests(tmp_path / "snapshot-1", tmp_path / "schema.min.json", tmp_path / "lib")
    assert [r["phase"] for r in reqs] == ["list", "tables", "files"]
    files = reqs[2]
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
