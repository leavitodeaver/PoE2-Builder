"""GGG6 (the manager 12 Dec 06:08 item 2; REL3's test_gamefiles liveness failure): the liveness crosscheck reads the
tree that fits the game build's passive graph (0.5's PoB dump for a 0.5 export, the 1.0 tree for a 1.0 one), and a
choose-one option the game keeps outside its graph, with its own PassiveSkills row, counts as in the game."""
from __future__ import annotations

import json

from builder.data import liveness


def _tree(path, nodes):
    path.write_text(json.dumps({"nodes": nodes}), encoding="utf-8")
    return path


def test_the_tree_that_fits_the_graph_is_chosen_and_its_outside_options_count(tmp_path, monkeypatch):
    old = _tree(tmp_path / "old.json", [{"id": 1}, {"id": 2}, {"id": 3}, {"id": 9, "isMultipleChoiceOption": True}])
    new = _tree(tmp_path / "new.json", [{"id": 1}, {"id": 4}, {"id": 5, "isMultipleChoiceOption": True},
                                        {"id": 6, "isMultipleChoiceOption": True}])
    monkeypatch.setattr(liveness, "tree_files", lambda pob: [old, new])
    graph = {1, 4, 7}
    # (5 has a PassiveSkills row: an option outside the graph; 6 has none: missing; old misses 2, 3 and 9)
    path, ids, options = liveness.matching_tree(None, graph, rows={1, 4, 5, 7})
    assert path == new and ids == {1, 4, 5, 6} and options == {5}
    # (a graph the old tree fits: the old tree, its option inside the graph is no outside option)
    path, _, options = liveness.matching_tree(None, {1, 2, 3, 9}, rows={1, 2, 3, 9})
    assert path == old and options == set()


def test_no_tree_file_gives_no_tree(monkeypatch):
    monkeypatch.setattr(liveness, "tree_files", lambda pob: [])
    assert liveness.matching_tree(None, {1}, {1}) == (None, set(), set())


def test_the_interim_tree_of_a_patch_is_one_of_the_trees(tmp_path, monkeypatch):
    """(PATCH101) PoB's dump folder holds the dump of the 1.0 tree in use: after a patch, the interim one."""
    from builder.data import liveness

    (tmp_path / "tree.json").write_text("{}", encoding="utf-8")
    (tmp_path / "tree-1_0-0123abcd.json").write_text("{}", encoding="utf-8")
    names = [p.name for p in liveness.tree_files(tmp_path)]
    assert names[0] == "tree.json" and names[-1] == "tree-1_0-0123abcd.json"
