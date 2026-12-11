"""(PBEXPORT1) PoB's game data (src/Data) regenerated from the 1.0 game files with PoB's own export scripts, so 1.0
numbers count before PoB ships its 1.0 update (THE USER's 1.0 rule: "never waiting on PoB").

The regenerated files never go into the shared vendor checkout. They sit in an overlay folder,
data/pob-data-1_0/<label>/Data/... (data/ is not committed), holding only the files that differ from PoB's own src/Data,
with a manifest.json (game build, PoB commit, spec used, file list). engine/data10.lua serves PoB's reads of those
files from the overlay (everything else from src/Data as always) in engines started while active():
- the 1.0 rules on (builder.rules10) AND POE2_POB_DATA=1.0 (off by default: 0.5 and today's 1.0 runs are unchanged);
- an overlay there: POE2_POB_DATA_DIR=<folder holding Data/ and manifest.json>, else the label named in
  data/pob-data-1_0/current.txt.
The choice is made when an engine boots (PoB loads its data once, at boot); recorded answers are kept apart by
builder/pob/replay.rules_tag ("-d10-<stamp>").

Making an overlay: scratch/pbexport1/tools/regen_pob_data.py (PoB's exporter, headless) then publish() below.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

from builder import POB_DIR, ROOT

OUT_DIR = ROOT / "data" / "pob-data-1_0"
VARIABLE = "POE2_POB_DATA"  # "1.0": engines started under the 1.0 rules load the overlay
DIR_VARIABLE = "POE2_POB_DATA_DIR"  # a folder holding Data/ and manifest.json; "off" = none


def wanted() -> bool:
    from builder import rules10

    return os.environ.get(VARIABLE, "").strip() == "1.0" and rules10.on()


def overlay_dir() -> Path | None:
    """The overlay folder in use (holding Data/ and manifest.json), or None."""
    override = os.environ.get(DIR_VARIABLE, "").strip()
    if override.lower() == "off":
        return None
    if override:
        path = Path(override)
    else:
        current = OUT_DIR / "current.txt"
        if not current.is_file():
            return None
        path = OUT_DIR / current.read_text(encoding="utf-8").strip()
    return path if (path / "manifest.json").is_file() and (path / "Data").is_dir() else None


def active() -> bool:
    return wanted() and overlay_dir() is not None


def stamp() -> str:
    """A short stamp of the overlay in use (its manifest's bytes): "" without one."""
    folder = overlay_dir()
    if folder is None:
        return ""
    return hashlib.sha256((folder / "manifest.json").read_bytes()).hexdigest()[:8]


def publish(regenerated_src: Path, label: str, info: dict, pob_dir: Path = POB_DIR, make_current: bool = True) -> Path:
    """Copy every file under <regenerated_src>/Data that differs from PoB's own src/Data (or is new) into
    data/pob-data-1_0/<label>/Data, write manifest.json (info + the file list), and name it in current.txt."""
    base = Path(pob_dir) / "src" / "Data"
    src = Path(regenerated_src) / "Data"
    out = OUT_DIR / label
    if out.exists():
        shutil.rmtree(out)
    files = []
    for path in sorted(src.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(src)
        ref = base / rel
        if ref.is_file() and ref.stat().st_size == path.stat().st_size and ref.read_bytes() == path.read_bytes():
            continue
        target = out / "Data" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        files.append({"path": "Data/" + rel.as_posix(), "bytes": path.stat().st_size, "new": not ref.is_file(),
                      "sha256": hashlib.sha256(path.read_bytes()).hexdigest()[:16]})
    (out / "Data").mkdir(parents=True, exist_ok=True)
    manifest = dict(info, label=label, files=files)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    if make_current:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / "current.txt").write_text(label + "\n", encoding="utf-8")
    return out
