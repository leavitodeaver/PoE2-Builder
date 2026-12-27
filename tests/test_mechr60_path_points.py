"""(MECHR60, FRESH_AUDIT B3; an UNDERCOUNT) Pathfinder's Path of the Sorceress (12795) and Path of the Warrior (57253) grant
4 Passive Skill Points each on the 1.0 tree too. GGG's 1.0 export lists that line on the option alone, not on the choice
node's variant, and the converter (builder/pob/ggg_tree.py) kept the variant's lines only. Pure: no PoB."""
from __future__ import annotations

import json

import pytest

from builder.pob import ggg_tree, tree10
from test_ggg1_tree10 import TEMPLATE, _tiny_export, _tiny_template

REAL_10 = tree10.GGG_TREE_DIR / tree10.SOURCE_10 / "data.json"
REAL_05 = tree10.GGG_TREE_DIR / tree10.SOURCE_05 / "data.json"
PATHS = {12795: "Path of the Sorceress", 57253: "Path of the Warrior"}


def test_an_options_own_line_joins_its_variants_lines():
    export = _tiny_export()
    export["skillOverrides"]["901"]["stats"].append("Grants 4 [Passive|Passive Skill Points]")
    nodes = ggg_tree.convert(export, _tiny_template(), export)[0]["nodes"]
    # the variant's line once (the option repeats it), the option's own line after it, the parent's ("Pick one") left out
    assert nodes[901]["stats"] == ["15% more Damage", "Grants 4 Passive Skill Points"]
    assert nodes[900]["stats"] == ["Grants Skill: Forge"]


def test_u281_an_option_that_grants_a_start_is_linked_to_the_passives_next_to_it():
    """(MISSING13, U281) To the class start's main-tree neighbours, whichever side holds the link: never to the start itself nor to an
    ascendancy's; the other option gets none; a class with no start stops the conversion."""
    line = "Can Allocate [Passive|Passive Skills] from the Ranger's starting point"
    export = _tiny_export()
    export["skillOverrides"]["901"]["stats"].append(line)
    nodes = ggg_tree.convert(export, _tiny_template(), export)[0]["nodes"]
    assert nodes[901]["stats"][-1] == "Can Allocate Passive Skills from the Ranger's starting point"
    assert nodes[901]["connections"] == [{"id": 11, "orbit": 0}] and nodes[900]["connections"] == []
    export["skillOverrides"]["901"]["stats"][-1] = line.replace("Ranger", "Templar")
    with pytest.raises(KeyError, match="Templar"):
        ggg_tree.convert(export, _tiny_template(), export)


@pytest.mark.skipif(not (REAL_10.is_file() and REAL_05.is_file() and TEMPLATE.is_file()),
                    reason="GGG's exports are not in data/ggg-tree (data/ is not committed)")
@pytest.mark.parametrize("label", [tree10.SOURCE_10, tree10.source_10()])
def test_u281_both_paths_hold_the_links_ggg_gave_them_in_0_5(label):
    """The live tree's links are those of GGG's own 0.5 export, where the two were nodes with links of their own."""
    read = lambda p: json.loads(p.read_text(encoding="utf-8"))
    old = read(REAL_05)
    nodes = ggg_tree.convert(read(tree10.GGG_TREE_DIR / label / "data.json"), read(TEMPLATE), old)[0]["nodes"]
    for nid, name in PATHS.items():
        assert nodes[nid]["name"] == name
        assert {c["id"] for c in nodes[nid]["connections"]} == {int(i) for i in old["nodes"][str(nid)]["out"]} and old["nodes"][str(nid)]["out"]


@pytest.mark.skipif(not (REAL_10.is_file() and REAL_05.is_file() and TEMPLATE.is_file()),
                    reason="GGG's exports are not in data/ggg-tree (data/ is not committed)")
def test_the_real_export_gives_both_paths_their_four_points():
    from builder.search.tree import GRANTS_POINTS

    g10 = json.loads(REAL_10.read_text(encoding="utf-8"))
    nodes = ggg_tree.convert(g10, json.loads(TEMPLATE.read_text(encoding="utf-8")),
                             json.loads(REAL_05.read_text(encoding="utf-8")))[0]["nodes"]
    for nid, name in PATHS.items():
        stats = nodes[nid]["stats"]
        assert nodes[nid]["name"] == name and stats[0].startswith("Can Allocate Passive Skills from the ")
        assert [int(m.group(1)) for s in stats if (m := GRANTS_POINTS.match(s))] == [4]
    # every node GGG marks as granting points carries its line (the option records hold the mark for the two Paths)
    marked = {int(k): v["grantedPassivePoints"] for src in (g10["nodes"], g10["skillOverrides"])
              for k, v in src.items() if isinstance(v, dict) and v.get("grantedPassivePoints")}
    assert set(PATHS) <= set(marked)
    for nid, points in marked.items():
        if nid in nodes:
            got = [int(m.group(1)) for s in nodes[nid]["stats"] if (m := GRANTS_POINTS.match(s))]
            assert got == [points], (nid, nodes[nid]["name"])
