"""(GGG1) PoB's passive tree "1_0", made from GGG's own 1.0 tree export, so PoB can calculate on the 1.0 tree before
PoB ships it (THE USER's 1.0 rule: "never waiting on PoB").

Source: github.com/grindinggear/poe2-skilltree-export (GGG's official export; PoB's own converter reads the same
repo). The files sit in data/ggg-tree/<label>/data.json (data/ is not committed): SOURCE_10 is the 1.0 export,
SOURCE_05 the 0.5 one it is placed against (ascendancy offsets). builder/pob/ggg_tree.py converts them, with PoB's own
0_5 tree.json as the template, into data/pob-tree-1_0/tree.lua. engine/bridge.lua's GGG1 block registers it as PoB tree
version "1_0" (art from 0_5), and PoB builds new builds on it when the 1.0 rules are on and POE2_TREE=1.0.

When GGG pushes a newer export: put its data.json in data/ggg-tree/<new label>/, point SOURCE_10 at it, and the next
engine start rebuilds the tree (the output is rebuilt whenever a source or the converter is newer than it).
POE2_TREE10_DIR=<folder holding a tree.lua> uses that folder instead; POE2_TREE10_DIR=off loads no 1_0 tree.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from builder import POB_DIR, ROOT

GGG_TREE_DIR = ROOT / "data" / "ggg-tree"
SOURCE_10 = "1.0.0-preview-73854d1"  # GGG commit 73854d1d34 "1.0.0 preview", 2026-12-11 00:09 UTC (tag 1.0.0)
SOURCE_05 = "0.5.5h-3817b72"  # GGG commit 3817b72f52 "0.5.5h", 2026-12-10
OUT_DIR = ROOT / "data" / "pob-tree-1_0"
DIR_VARIABLE = "POE2_TREE10_DIR"
TREE_VARIABLE = "POE2_TREE"  # "1.0": new PoB builds use tree 1_0 (with the 1.0 rules on); shared with TREE10UI's page switch


def wanted() -> bool:
    """New builds on tree 1_0: POE2_TREE=1.0 and the 1.0 rules on (builder.rules10)."""
    from builder import rules10

    return os.environ.get(TREE_VARIABLE, "").strip() == "1.0" and rules10.on()


def ensure(pob_dir: Path = POB_DIR) -> Path | None:
    """The folder holding PoB's 1_0 tree.lua, built if missing or stale; None when there is no source (or it's off)."""
    override = os.environ.get(DIR_VARIABLE, "").strip()
    if override.lower() == "off":
        return None
    if override:
        path = Path(override)
        return path if (path / "tree.lua").is_file() else None
    src10 = GGG_TREE_DIR / SOURCE_10 / "data.json"
    src05 = GGG_TREE_DIR / SOURCE_05 / "data.json"
    template = Path(pob_dir) / "src" / "TreeData" / "0_5" / "tree.json"
    out = OUT_DIR / "tree.lua"
    if not (src10.is_file() and src05.is_file() and template.is_file()):
        return OUT_DIR if out.is_file() else None
    converter = Path(__file__).with_name("ggg_tree.py")
    newest = max(p.stat().st_mtime for p in (src10, src05, template, converter))
    if not out.is_file() or out.stat().st_mtime < newest:
        from builder.pob import ggg_tree

        g10 = json.loads(src10.read_text(encoding="utf-8"))
        tree, _notes = ggg_tree.convert(g10, json.loads(template.read_text(encoding="utf-8")),
                                        json.loads(src05.read_text(encoding="utf-8")))
        ggg_tree.write(tree, OUT_DIR)
    return OUT_DIR
