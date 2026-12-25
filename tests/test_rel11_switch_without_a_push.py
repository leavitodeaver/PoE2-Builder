"""(REL11, patch 1.0.1) What a patch changes in the tables we commit is found by the live game build: the interim passive tree by
its from_build.txt, changed table rows beside that build's export. No code push, and nothing before the switch. No PoB."""
import json
import sys
from pathlib import Path

import pytest

from builder import data as game_data
from builder import live_build
from builder.pob import tree10
from builder.search import bloodforged, coins, items10, stonefist

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import refresh_league_mods10 as R  # noqa: E402


@pytest.fixture
def live(tmp_path, monkeypatch):
    """An empty export folder of build 28000000, live or not: live(True) / live(False)."""
    new, old = tmp_path / "game-28000000", tmp_path / "game-27491293"
    (new / "made").mkdir(parents=True)
    old.mkdir()
    state = {"dirs": (old,)}
    monkeypatch.setattr(live_build, "game_dirs", lambda root=None: state["dirs"])

    def switch(on: bool) -> Path:
        state["dirs"] = (new, old) if on else (old,)
        for cached in (coins._data, bloodforged._rows if hasattr(bloodforged, "_rows") else None, stonefist.unique_texts):
            if hasattr(cached, "cache_clear"):
                cached.cache_clear()
        monkeypatch.setattr(items10, "_IMPLICITS_10", None)
        return new

    yield switch
    monkeypatch.undo()
    coins._data.cache_clear()
    if hasattr(stonefist.unique_texts, "cache_clear"):
        stonefist.unique_texts.cache_clear()


def _made(folder, name, **told):
    (folder / "made" / name).write_text(json.dumps({"build": 28000000, **told}), encoding="utf-8")


def test_the_changed_rows_come_and_go_with_the_switch(live):
    live(False)  # (MISSING8: an earlier test of this process may have read the live build's table; read it again from here)
    before = coins._data()["mods"]
    first, second = before[0], before[1]
    _made(live(True), "prospero_coins_10.json", rows={"mods": {
        "key": "id", "set": [{**first, "lines": ["better"]}, {"id": "New", "kind": "Prefix", "name": "", "group": "G", "lines": ["x"]}],
        "gone": [second["id"]]}})
    now = {r["id"]: r for r in coins._data()["mods"]}
    assert now[first["id"]]["lines"] == ["better"] and "New" in now and second["id"] not in now
    assert len(now) == len(before) and [r["id"] for r in coins._data()["mods"]][:2] == [first["id"], before[2]["id"]]
    live(False)
    assert coins._data()["mods"] == before


def test_a_committed_table_of_that_build_or_later_needs_no_changes(live):
    _made(live(True), "x.json", maps={"1.0": {"A": "new"}})
    assert live_build.with_changes("x.json", {"1.0": {"A": "old", "B": "b"}})["1.0"] == {"A": "new", "B": "b"}
    held = {"_build": 28000000, "1.0": {"A": "fixed by hand"}}
    assert live_build.with_changes("x.json", held) is held
    assert live_build.with_changes("y.json", held) is held


def test_new_uniques_and_base_implicits_are_offered_from_the_switch(live):
    folder = live(True)
    known = {u["name"] for u in game_data.tool_uniques()}
    _made(folder, "tool_uniques.json", rows={"uniques": {"key": "name", "set": [{"name": "Goldshaper", "base": "X", "raw": "r"}]}})
    _made(folder, "base_implicits_10.json", maps={"1.0": {"Some New Amulet": "+5 to all Attributes"}})
    _made(folder, "stonefist_uniques.json", rows={"uniques": {"key": "name", "set": [{"name": "Caged Mammoth", "explicit": ["y"]}]}})
    live(True)
    assert {u["name"] for u in game_data.tool_uniques()} == known | {"Goldshaper"}
    assert items10.export_implicit_10("Some New Amulet") == (True, "+5 to all Attributes")
    assert stonefist.unique_texts()["Caged Mammoth"]["explicit"] == ["y"]
    live(False)
    assert {u["name"] for u in game_data.tool_uniques()} == known and items10.export_implicit_10("Some New Amulet") == (False, None)


def test_the_refresh_tool_writes_what_the_loader_reads(live):
    doc = {"_source": "s", "mods": [{"id": "A", "lines": ["1"]}, {"id": "B", "lines": ["2"]}, {"id": "C", "lines": ["3"]}]}
    out = {"_source": "s", "mods": [{"id": "A", "lines": ["9"]}, {"id": "C", "lines": ["3"]}, {"id": "D", "lines": ["4"]}]}
    told = R.changes(doc, out, "28000000")
    assert [r["id"] for r in told["rows"]["mods"]["set"]] == ["A", "D"] and told["rows"]["mods"]["gone"] == ["B"]
    (live(True) / "made" / "t.json").write_text(json.dumps(told), encoding="utf-8")
    assert live_build.with_changes("t.json", doc) == out


@pytest.fixture
def trees(tmp_path, monkeypatch):
    def add(label, first=None):
        (tmp_path / label).mkdir()
        (tmp_path / label / "data.json").write_text("{}", encoding="utf-8")
        if first:
            (tmp_path / label / "from_build.txt").write_text(f"{first}\n", encoding="utf-8")

    monkeypatch.setattr(tree10, "GGG_TREE_DIR", tmp_path)
    monkeypatch.setattr(live_build, "RECHECK_SECONDS", -1.0)
    add(tree10.SOURCE_10)
    return add


def test_the_tree_follows_the_live_build(trees, monkeypatch):
    build = {"now": 27491293}
    monkeypatch.setattr(live_build, "current", lambda: build["now"])
    trees("1.0.1-client-28000000", 28000000)
    assert tree10.source_10() == tree10.SOURCE_10  # (made, its build not live yet)
    before = tree10.out_dir()
    build["now"] = 28000000
    assert tree10.source_10() == "1.0.1-client-28000000" and tree10.out_dir() != before
    first = tree10.out_dir()  # (PATCH101: an interim tree made again under its name gets its own copy for PoB)
    (tree10.GGG_TREE_DIR / "1.0.1-client-28000000" / "data.json").write_text('{"again": 1}', encoding="utf-8")
    monkeypatch.setattr(tree10, "_OUT_DIRS", {})
    assert tree10.out_dir() not in (first, before)
    build["now"] = 28000500  # (a hotfix after it, no tree of its own)
    assert tree10.source_10() == "1.0.1-client-28000000"
    trees("1.0.1-abcdef0", 28000000)  # (GGG's own is out)
    assert tree10.source_10() == "1.0.1-abcdef0"
    build["now"] = 27491293  # (switched back)
    assert tree10.source_10() == tree10.SOURCE_10 and tree10.out_dir() == before
