"""(REL11, AUDIT111's A67-577) Our models read the game build of the PoB data in use: an exported build nobody approved
changes nothing, the approval moves both sides at once, and a search keeps the data it started with. No real PoB."""
import json
import os

import pytest

from builder import live_build
from builder.pob import data10
from builder.search import live_stats, support10_data

GOOD = {"export": "ok", "sweep": {"report": "r.md"}}
OLD, NEW = "27491293", "28000000"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """data/ with two exported builds and an overlay for each; the old one approved."""
    for name in ("POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_RULES", "POE2_TREE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(live_build, "RECHECK_SECONDS", -1.0)
    overlays = tmp_path / "pob-data-1_0"
    monkeypatch.setattr(data10, "OUT_DIR", overlays)
    monkeypatch.setattr(data10, "_MEMO", {})
    for build in (OLD, NEW):
        (tmp_path / f"game-{build}" / "tables").mkdir(parents=True)
        (tmp_path / f"game-{build}" / "tables" / "Mods.json").write_text("[]", encoding="utf-8")
        (overlays / f"game-{build}" / "Data").mkdir(parents=True)
        (overlays / f"game-{build}" / "manifest.json").write_text(
            json.dumps({"game_build": build, "files": [], "checks": GOOD}), encoding="utf-8")
    (tmp_path / "game-26000000" / "tables").mkdir(parents=True)
    (tmp_path / "game-art-1" / "tables").mkdir(parents=True)
    _switch(overlays, OLD)
    return tmp_path


def _switch(overlays, build):
    (overlays / "current.txt").write_text(f"game-{build}\n", encoding="utf-8")
    (overlays / "APPROVED").write_text(f"game-{build} {data10.stamp_of(overlays / f'game-{build}')}", encoding="utf-8")


def _newest(root):
    return support10_data.newest_game_dir(root).name


def test_an_exported_build_changes_nothing_until_it_is_approved(world):
    assert _newest(world) == f"game-{OLD}"
    assert [p.name for p in live_build.game_dirs(world)] == [f"game-{OLD}", "game-26000000"]  # (never a newer one)
    _switch(world / "pob-data-1_0", NEW)
    assert _newest(world) == f"game-{NEW}" and data10.overlay_dir().name == f"game-{NEW}"
    _switch(world / "pob-data-1_0", OLD)  # (the approval taken back)
    assert _newest(world) == f"game-{OLD}"


@pytest.mark.parametrize("setting", [("POE2_RULES", "0.5"), ("POE2_POB_DATA", "off")])
def test_the_approved_build_stands_where_pob_reads_its_own_data(world, monkeypatch, setting):
    monkeypatch.setenv(*setting)
    assert not data10.active() and _newest(world) == f"game-{OLD}"


def test_a_new_overlay_named_but_not_approved_moves_nothing_of_ours(world):
    (world / "pob-data-1_0" / "current.txt").write_text(f"game-{NEW}\n", encoding="utf-8")
    assert not data10.active() and _newest(world) == f"game-{OLD}"


def test_a_forced_overlay_brings_its_own_build(world, monkeypatch):
    monkeypatch.setenv("POE2_POB_DATA", "1.0")  # (tonight.sh's tests and mech steps, before the switch)
    monkeypatch.setenv("POE2_POB_DATA_DIR", str(world / "pob-data-1_0" / f"game-{NEW}"))
    assert _newest(world) == f"game-{NEW}"


def test_without_an_approval_or_its_export_the_newest_is_read(world, tmp_path):
    (world / f"game-{OLD}" / "tables" / "Mods.json").unlink()
    (world / f"game-{OLD}" / "tables").rmdir()
    assert _newest(world) == f"game-{NEW}"
    (world / "pob-data-1_0" / "APPROVED").unlink()
    assert _newest(world) == f"game-{NEW}"


def test_a_folder_lacking_the_table_gives_way_to_an_older_one(world):
    assert live_build.game_dir(world, "Mods").name == f"game-{OLD}"
    (world / "game-26000000" / "tables" / "Stats.json").write_text("[]", encoding="utf-8")
    assert live_build.game_dir(world, "Stats").name == "game-26000000"
    assert live_build.game_dir(world, "NoSuchTable") is None


def test_a_search_keeps_the_data_it_started_with(world):
    overlays = world / "pob-data-1_0"
    with data10.held():
        tag = data10.tag()
        _switch(overlays, NEW)
        with data10.held():  # (a second search in the same process: the same data)
            assert data10.tag() == tag and _newest(world) == f"game-{OLD}"
        assert os.environ["POE2_POB_DATA_DIR"].endswith(f"game-{OLD}")  # (what a new engine worker takes over)
        assert data10.active() and data10.tag() == tag
    assert "POE2_POB_DATA" not in os.environ and "POE2_POB_DATA_DIR" not in os.environ
    assert data10.overlay_dir().name == _newest(world) == f"game-{NEW}"


def test_a_switch_set_by_hand_is_left_alone(world, monkeypatch):
    monkeypatch.setenv("POE2_POB_DATA", "off")
    with data10.held():
        assert os.environ["POE2_POB_DATA"] == "off" and "POE2_POB_DATA_DIR" not in os.environ
    assert os.environ["POE2_POB_DATA"] == "off"


def test_every_reader_of_the_real_folder_agrees_with_pobs_data():
    """The live checkout: the models' folder is the overlay's own build, whatever else is exported beside it."""
    if not data10.active():
        pytest.skip("no approved overlay here")
    build = data10.manifest(data10.overlay_dir()).get("game_build")
    if not (live_build.DATA / f"game-{build}" / "tables").is_dir():
        pytest.skip(f"no export of {build} here")
    from builder.ledger import coverage

    assert live_build.live_build() == build and live_stats.build_number() == int(build)
    assert coverage.game_tables_dir().parent.name == f"game-{build}"
