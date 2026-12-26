"""(GGG1) PoB's passive tree "1_0", made from GGG's own 1.0 tree export, so PoB can calculate on the 1.0 tree before
PoB ships it (THE USER's 1.0 rule: "never waiting on PoB").

Source: github.com/grindinggear/poe2-skilltree-export (GGG's official export; PoB's own converter reads the same
repo). The files sit in data/ggg-tree/<label>/data.json (data/ is not committed): SOURCE_10 is the 1.0 export,
SOURCE_05 the 0.5 one it is placed against (ascendancy offsets). builder/pob/ggg_tree.py converts them, with PoB's own
0_5 tree.json as the template, into data/pob-tree-1_0/tree.lua. engine/bridge.lua's GGG1 block registers it as PoB tree
version "1_0" (art from 0_5), and PoB builds new builds on it when the 1.0 rules are on, unless POE2_TREE=0.5 (U255).

(REL10, REL11) A folder of data/ggg-tree whose from_build.txt names the first game build it is right for is found by the live
build (source_10(); builder/live_build.py), with no code change. After a patch, until GGG pushes its export:
`python tools/tree_from_client.py make <old build> <new build>` writes <version>-client-<build>/ from the game's own files,
from_build.txt included; it counts from the moment that build is switched live. When GGG pushes a newer export: put its
data.json in data/ggg-tree/<new label>/ with a from_build.txt naming the patch's build (GGG's own then goes before the
interim one of the same build), and the next engine start builds the tree (data/pob-tree-1_0/<key>: one folder per
converter, sources and template). SOURCE_10 is the tree without any of that.
POE2_TREE10_DIR=<folder holding a tree.lua> uses that folder instead; POE2_TREE10_DIR=off loads no 1_0 tree.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from builder import POB_DIR, ROOT

GGG_TREE_DIR = ROOT / "data" / "ggg-tree"
SOURCE_10 = "1.0.0-preview-73854d1"  # GGG commit 73854d1d34 "1.0.0 preview", 2026-12-11 00:09 UTC (tag 1.0.0)
SOURCE_05 = "0.5.5h-3817b72"  # GGG commit 3817b72f52 "0.5.5h", 2026-12-10
CLIENT_LABEL = "-client-"  # (REL10) a label holding this is tools/tree_from_client.py's interim tree, not GGG's export
OUT_DIR = ROOT / "data" / "pob-tree-1_0"
DIR_VARIABLE = "POE2_TREE10_DIR"
TREE_VARIABLE = "POE2_TREE"  # unset or 1.0 ("1.0" / "1_0" / "1": builder.data.tree_switch): new PoB builds use tree 1_0 (with the 1.0 rules on); 0.5: PoB's old tree; shared with TREE10UI's page switch


def source_10() -> str:
    """(REL11) The folder of data/ggg-tree the 1_0 tree is made from: of those with a from_build.txt not after the live game
    build the newest (GGG's own before an interim one of the same build), else SOURCE_10."""
    from builder import live_build

    key = (live_build.current(), str(GGG_TREE_DIR), SOURCE_10)
    now, held = time.monotonic(), _SOURCES.get(key)
    if held is None or now - held[0] > live_build.RECHECK_SECONDS:
        best = (0, True, SOURCE_10)
        for path in GGG_TREE_DIR.glob("*/from_build.txt"):
            label, first = path.parent.name, path.read_text(encoding="utf-8").strip()
            if first.isdigit() and int(first) <= key[0] and (path.parent / "data.json").is_file():
                best = max(best, (int(first), CLIENT_LABEL not in label, label))
        held = _SOURCES[key] = (now, best[2])
    return held[1]


_SOURCES: dict[tuple, tuple[float, str]] = {}


def wanted() -> bool:
    """New builds on tree 1_0: the 1.0 rules on (builder.rules10), and POE2_TREE unset or 1.0."""
    from builder import rules10
    from builder.data import tree_switch  # (GGG2; AUDIT76 A67-124: the ONE reader of POE2_TREE)

    return tree_switch() is not None and rules10.on()


def ensure(pob_dir: Path = POB_DIR) -> Path | None:
    """The folder holding PoB's 1_0 tree.lua, built if missing or stale; None when there is no source (or it's off)."""
    override = os.environ.get(DIR_VARIABLE, "").strip()
    if override.lower() == "off":
        return None
    key = f"{override}|{pob_dir}|{source_10()}"
    if (found := _FOUND.get(key)) is not None:  # (once found, kept for the process: a search step asks often)
        return found
    found = _ensure(override, pob_dir)
    if found is not None:
        _FOUND[key] = found
    return found


_FOUND: dict[str, Path] = {}


def _ensure(override: str, pob_dir: Path) -> Path | None:
    if override:
        path = Path(override)
        return path if (path / "tree.lua").is_file() else None
    src10 = GGG_TREE_DIR / source_10() / "data.json"
    src05 = GGG_TREE_DIR / SOURCE_05 / "data.json"
    template = Path(pob_dir) / "src" / "TreeData" / "0_5" / "tree.json"
    if not (src10.is_file() and src05.is_file() and template.is_file()):
        return None
    out = out_dir(pob_dir)
    if not (out / "tree.lua").is_file():
        from builder.pob import ggg_tree

        g10 = json.loads(src10.read_text(encoding="utf-8"))
        tree, _notes = ggg_tree.convert(g10, json.loads(template.read_text(encoding="utf-8")),
                                        json.loads(src05.read_text(encoding="utf-8")))
        ggg_tree.write(tree, out)
    return out


_OUT_DIRS: dict[str, Path] = {}  # (out_dir per PoB folder, once a process: active() is asked on every search step)


def out_dir(pob_dir: Path = POB_DIR) -> Path:
    """data/pob-tree-1_0/<key>: one folder per converter text, source pair and template (data/ is shared by every
    worktree, and a worktree with another converter must not rebuild this one's tree: seen 10 Dec, a branch with an
    older ggg_tree.py rebuilt the shared folder mid-run). (PATCH101) An interim tree also by its content: it can be made
    again under the same name (24 Dec: PoB kept reading the copy made before the fix)."""
    import hashlib

    source = source_10()
    if (known := _OUT_DIRS.get(f"{pob_dir}|{source}")) is not None:
        return known
    digest = hashlib.sha256()
    digest.update(Path(__file__).with_name("ggg_tree.py").read_bytes())
    template = Path(pob_dir) / "src" / "TreeData" / "0_5" / "tree.json"
    stat = template.stat() if template.is_file() else None
    digest.update(f"{source}|{SOURCE_05}|{stat and stat.st_size}".encode())
    if CLIENT_LABEL in source:
        digest.update((GGG_TREE_DIR / source / "data.json").read_bytes())
    return _OUT_DIRS.setdefault(f"{pob_dir}|{source}", OUT_DIR / digest.hexdigest()[:12])


def active() -> bool:
    """New engines build on tree 1_0 now: wanted() and a 1_0 tree there to load (ensure(); the bridge registers it only
    then). The search's tree data (builder/data GameData.tree), builder/preview's virtual classes and the 0.5-tree
    shims follow this."""
    return wanted() and ensure() is not None


def preview_note() -> str | None:
    """(GGG1; GGG2) On tree 1_0 (active()) every result says, in its notes and in its PoB code's Notes tab, which tree it's
    planned on; None otherwise. (UI10; FRESH_AUDIT B6) It said "PREVIEW tree, subject to change before and at launch" after
    launch. The export is the released tree: its tag is 1.0.0 and it hasn't changed since, though the folder's name still
    says preview (checked: FRESH_AUDIT B6, GGG's export repository and the live game's own passive table, 21 Dec 2026)."""
    if not active():
        return None
    source = source_10()
    if CLIENT_LABEL in source:  # (REL10: tools/tree_from_client.py's interim tree)
        return (f"Passive tree: GGG's 1.0 tree with the newest patch's changes read from the game's own files ({source}), "
                "until GGG publishes that patch's tree; converted by this tool for the Path of Building version it runs.")
    return (f"Passive tree: GGG's 1.0 tree (their export {source}), converted by this tool for the Path of Building "
            "version it runs, which is older than the 1.0 tree.")


def stamp() -> str:
    """A short stamp of the 1_0 tree.lua PoB reads (size + mtime): changes whenever the tree is rebuilt. "" without one."""
    import hashlib

    folder = ensure()
    if folder is None:
        return ""
    if (known := _STAMPS.get(str(folder))) is not None:
        return known
    if not (folder / "tree.lua").is_file():
        return ""
    stat = (folder / "tree.lua").stat()
    return _STAMPS.setdefault(str(folder), hashlib.sha256(f"{stat.st_size}|{stat.st_mtime_ns}".encode()).hexdigest()[:8])


_STAMPS: dict[str, str] = {}  # (a keyed folder's tree.lua is written once: its stamp is kept for the process)
