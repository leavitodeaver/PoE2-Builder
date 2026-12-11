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
