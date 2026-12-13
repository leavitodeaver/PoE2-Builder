"""Write builder/data/base_renames_1_0.json: the item bases 1.0 renamed, keyed on the game's BaseItemTypes Id (GAP4).

A base keeps its Id across the two exports while its Name changes. 1.0 also swaps names between bases (Enlightened
Robe <-> Arcane Raiment: FourBodyInt14 / 15; Greatbow <-> Double Limb Bow) and moves an old name to another base
(Falchion: 0.5 FourOneHandSword7, 1.0 FourOneHandSword13), so a 0.5 name maps to the 1.0 name of ITS Id, never to the
base that carries the old name in 1.0. Left out: [DNT] rows, gems / quest items / currency (not bases), and a 0.5 name
two Ids share (ambiguous; listed under "ambiguous").

    uv run python tools/base_renames_10.py [OLD_SNAPSHOT_DIR NEW_SNAPSHOT_DIR]
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path("C:/PROJECTS/PoE2 Builder/data")
KINDS = ("/Armours/", "/Weapons/", "/Rings/", "/Amulets/", "/Belts/", "/Flasks/", "/Quivers/", "/Jewels/", "/Charms/")


def rows(snapshot: Path) -> list[dict]:
    got = json.loads((snapshot / "tables" / "BaseItemTypes.json").read_text(encoding="utf-8"))
    return got.get("rows", got) if isinstance(got, dict) else got


def build(old_dir: Path, new_dir: Path) -> dict:
    old = {r["Id"]: r.get("Name") or "" for r in rows(old_dir)}
    new = {r["Id"]: r.get("Name") or "" for r in rows(new_dir)}
    by_old = defaultdict(set)
    for i, name in old.items():
        if name and any(k in i for k in KINDS):
            by_old[name].add(i)
    renames, ambiguous = {}, {}
    for i, name in sorted(old.items()):
        if not any(k in i for k in KINDS) or i not in new or not name or not new[i] or name == new[i]:
            continue
        if name.startswith("[DNT") or new[i].startswith("[DNT"):
            continue
        if len(by_old[name]) > 1:
            ambiguous[name] = sorted(by_old[name])
            continue
        renames[name] = {"new": new[i], "id": i}
    return {"about": ("Item bases 1.0 renamed, by BaseItemTypes Id (tools/base_renames_10.py; old "
                      f"{old_dir.name}, new {new_dir.name}). renames10.base_name_10 reads it."),
            "renames": renames, "ambiguous": ambiguous}


if __name__ == "__main__":
    old_dir = Path(sys.argv[1]) if len(sys.argv) > 2 else DATA / "snapshot-26744644"
    new_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else DATA / "snapshot-27312575"
    doc = build(old_dir, new_dir)
    out = ROOT / "builder" / "data" / "base_renames_1_0.json"
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(doc['renames'])} renames, {len(doc['ambiguous'])} ambiguous -> {out}")
