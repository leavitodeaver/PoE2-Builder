"""(TREE10UI) GGG's official 1.0 passive tree export -> the tree.json shape PoB's dump gives us (data/pob-*/tree.json), so
the page (treedata.tree_payload), constraints.passive_rules and the GameData readers take it unchanged.

Source: github.com/grindinggear/poe2-skilltree-export, data.json (commit 73854d1d34, "1.0.0 preview", 11 Dec 2026 00:09 UTC).
The export is DATA: this module only reads it. Its art is GGG's and is never committed.

    python -m builder.data.tree10 <path to GGG data.json> [<out tree.json>] [--source <commit>]

What maps to what (GGG field -> ours):
- node key / `skill` -> id; x, y as given; `in` + `out` -> `linked` (both ends; the "root" pseudo-node is dropped)
- classStartIndex -> ClassStart (one node is the start of two classes, as in PoB); isAscendancyStart -> AscendClassStart;
  isJewelSocket -> Socket; isKeystone -> Keystone; isNotable -> Notable; isMastery -> OnlyImage (the page doesn't draw
  those); everything else -> Normal. isGenericAttribute -> isAttribute.
- ascendancyId ("Warrior3") -> the ascendancy's name through classes[].ascendancies. GGG's placeholder ascendancies
  (listed with no name: Ranger2, Duelist3, Shadow3, Druid3) keep their id as "<id> (unnamed placeholder)". Ascendancy
  ids no class lists (Marauder1-3, Templar1-3: placeholder nodes, all nameless) are left out and counted in `dropped`.
- classes[].overridePairs {base id: override id} + skillOverrides -> node["variants"][class name] = {id, name, stats, icon}
  (the ⇄ class versions); an ascendancy's overridePairs (Abyssal Lich on Lich's nodes) -> variants[ascendancy name], as
  the PoB dump keys them. An ascendancy with no nodes of its own (Abyssal Lich) gets its twin's start node.
- Stat text loses GGG's markup: "[Hit|Hits]" -> "Hits", "[Fire]" -> "Fire".
- A multiple-choice node with variantEffects (Gemling's Implanted Gems) shows its options as "Choose one: ..." lines.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SOURCE_COMMIT = "73854d1d34"
SOURCE = f"github.com/grindinggear/poe2-skilltree-export {SOURCE_COMMIT} (1.0.0 preview, 11 Dec 2026)"
ART_FILES = tuple(f"{stem}.{ext}" for stem in ("skills", "frame") for ext in ("json", "webp"))
LABEL = "1.0.0 preview tree (GGG 11 Dec), subject to change"

_MARKUP = re.compile(r"\[([^\[\]|]*)\|([^\[\]]*)\]|\[([^\[\]|]*)\]")
# PoB's sizes for each node kind (main tree, ascendancy), so the page's hit areas match what it draws for 0.5
_SIZES = {"Normal": ((37, 54), (37, 80)), "Notable": ((54, 80), (54, 100)), "Keystone": ((82, 120), (82, 120)),
          "Socket": ((76, 76), (76, 76)), "ClassStart": ((37, 1), (37, 1)), "AscendClassStart": ((0, 50), (0, 50)),
          "OnlyImage": ((380, 0), (380, 0))}
_FRAMES = {"Normal": ("PSSkillFrameActive", "PSSkillFrameHighlighted", "PSSkillFrame"),
           "Notable": ("NotableFrameAllocated", "NotableFrameCanAllocate", "NotableFrameUnallocated"),
           "Keystone": ("KeystoneFrameAllocated", "KeystoneFrameCanAllocate", "KeystoneFrameUnallocated"),
           "Socket": ("JewelFrameAllocated", "JewelFrameCanAllocate", "JewelFrameUnallocated")}


def plain(text: str) -> str:
    """GGG's stat markup to plain text: "[Hit|Hits]" -> "Hits", "[Fire]" -> "Fire"."""
    previous = None
    while previous != text:
        previous, text = text, _MARKUP.sub(lambda m: m.group(2) if m.group(2) is not None else m.group(3), text)
    return text


def _lines(stats) -> list[str]:
    out = []
    for stat in stats or []:
        out += [plain(part) for part in str(stat).split("\n") if part.strip()]
    return out


def node_type(node: dict) -> str:
    if "classStartIndex" in node:
        return "ClassStart"
    if node.get("isAscendancyStart"):
        return "AscendClassStart"
    if node.get("isJewelSocket"):
        return "Socket"
    if node.get("isKeystone"):
        return "Keystone"
    if node.get("isMastery"):
        return "OnlyImage"
    if node.get("isNotable"):
        return "Notable"
    return "Normal"


def ascendancy_names(ggg: dict) -> dict[str, str]:
    """GGG's internal ascendancy id ("Warrior3") -> the name the page shows."""
    names = {}
    for cls in ggg["classes"]:
        for asc in cls.get("ascendancies") or []:
            names[asc["id"]] = asc.get("name") or f"{asc['id']} (unnamed placeholder)"
    return names


def convert(ggg: dict, source: str = SOURCE) -> dict:
    asc_names = ascendancy_names(ggg)
    raw = {key: n for key, n in ggg["nodes"].items() if key != "root" and "skill" in n}
    dropped = {}
    kept: dict[int, dict] = {}
    for key, n in raw.items():
        asc_id = n.get("ascendancyId")
        if asc_id and asc_id not in asc_names:
            dropped[asc_id] = dropped.get(asc_id, 0) + 1
            continue
        kept[int(n["skill"])] = n
    nodes: dict[int, dict] = {}
    for sid, n in kept.items():
        kind = node_type(n)
        asc = asc_names.get(n.get("ascendancyId") or "")
        icon_size, frame_size = _SIZES[kind][1 if asc else 0]
        name = plain(n.get("name") or "")
        if kind == "Socket":
            name = "Jewel Socket"
        elif not name and kind != "OnlyImage":
            name = "Unnamed placeholder passive"
        stats = _lines(n.get("stats"))
        if n.get("variantEffects"):
            stats += [f"Choose one: {'; '.join(_lines(v.get('stats')))}" for v in n["variantEffects"]]
        if n.get("isMultipleChoice"):
            stats.append("(Choose one of the options linked to it)")
        granted = n.get("grantedSkill")
        if isinstance(granted, dict) and (granted.get("typeLine") or granted.get("name")):
            stats.append(f"Grants Skill: {plain(granted.get('typeLine') or granted.get('name'))}")
        out = {"id": sid, "name": name, "type": kind, "stats": stats, "x": n["x"], "y": n["y"],
               "icon": n.get("icon") or "", "iconSize": icon_size, "linked": []}
        if kind != "OnlyImage":
            out["frameSize"] = frame_size
        if kind in _FRAMES:
            alloc, path, unalloc = _FRAMES[kind]
            out["frame"] = {"alloc": alloc, "path": path, "unalloc": unalloc}
        if asc:
            out["ascendancy"] = asc
            # GGG's frame sheet names (frame.json): ascendancy nodes have their own frames
            style = "Multichoice" if n.get("isMultipleChoice") else "Notable" if kind == "Notable" else "Normal"
            out["frame"] = {"alloc": f"AscendancyFrame{style}Allocated", "path": f"AscendancyFrame{style}CanAllocate",
                            "unalloc": f"AscendancyFrame{style}Unallocated"}
            if kind == "AscendClassStart":
                out["frame"] = {"alloc": "AscendancyMiddle", "path": "AscendancyMiddle", "unalloc": "AscendancyMiddle"}
        elif n.get("isBlighted") and kind == "Notable":
            out["frame"] = {"alloc": "BlightedNotableFrameAllocated", "path": "BlightedNotableFrameCanAllocate",
                            "unalloc": "BlightedNotableFrameUnallocated"}
        if n.get("isGenericAttribute"):
            out["isAttribute"] = True
        if n.get("isMultipleChoice"):
            out["isMultipleChoice"] = True
        if n.get("isMultipleChoiceOption"):
            out["isMultipleChoiceOption"] = True
        for flag in ("isFree", "isBlighted", "unlockConstraint", "grantedPassivePoints", "passivePointsGranted",
                     "weaponPassivePointsGranted", "hideConnection"):
            if n.get(flag):
                out[flag] = n[flag]
        out["gggId"] = n.get("id")
        nodes[sid] = out
    # Links: GGG lists each from one end (out) and the other (in); ours lists both ends on each node
    for sid, n in kept.items():
        for other in list(n.get("out") or []) + list(n.get("in") or []):
            if other == "root":
                continue
            oid = int(other)
            if oid in nodes and oid != sid:
                if oid not in nodes[sid]["linked"]:
                    nodes[sid]["linked"].append(oid)
                if sid not in nodes[oid]["linked"]:
                    nodes[oid]["linked"].append(sid)
    for node in nodes.values():
        node["linked"].sort()
    overrides = ggg.get("skillOverrides") or {}

    def variant(oid) -> dict | None:
        o = overrides.get(str(oid))
        if not o:
            return None
        return {"id": int(o.get("skill") or oid), "name": plain(o.get("name") or ""), "stats": _lines(o.get("stats")),
                "icon": o.get("icon") or ""}

    classes = []
    starts: dict[int, int] = {}
    for sid, n in kept.items():
        for index in n.get("classStartIndex") or []:
            starts[int(index)] = sid
    missing_variants = 0
    for index, cls in enumerate(ggg["classes"]):
        ascs = []
        for a_index, asc in enumerate(cls.get("ascendancies") or [], start=1):
            name = asc_names[asc["id"]]
            start = next((sid for sid, n in kept.items() if n.get("isAscendancyStart") and n.get("ascendancyId") == asc["id"]), None)
            if start is None:  # no nodes of its own (Abyssal Lich): the twin whose id it extends ("Witch3b" -> "Witch3")
                twin = asc["id"].rstrip("abcdefghijklmnopqrstuvwxyz")
                start = next((sid for sid, n in kept.items() if n.get("isAscendancyStart") and n.get("ascendancyId") == twin), None)
            ascs.append({"id": a_index, "name": name, "startNode": start, "gggId": asc["id"],
                         **({"placeholder": True} if not asc.get("name") else {})})
            for base, oid in (asc.get("overridePairs") or {}).items():
                v = variant(oid)
                if v and int(base) in nodes:
                    nodes[int(base)].setdefault("variants", {})[name] = v
                else:
                    missing_variants += 1
        for base, oid in (cls.get("overridePairs") or {}).items():
            v = variant(oid)
            if v and int(base) in nodes:
                nodes[int(base)].setdefault("variants", {})[cls["name"]] = v
            else:
                missing_variants += 1
        classes.append({"id": index, "name": cls["name"], "startNode": starts.get(index), "ascendancies": ascs})
    return {"classes": classes, "nodes": sorted(nodes.values(), key=lambda n: n["id"]), "sprites": {},
            "treeVersion": "1_0", "label": LABEL, "source": source,
            "notes": {"dropped_nodes_of_unlisted_ascendancies": dropped, "missing_variants": missing_variants}}


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    source = SOURCE
    if "--source" in argv:
        source = argv[argv.index("--source") + 1]
        args.remove(source)
    if not args:
        print(__doc__)
        return 2
    src = Path(args[0])
    from builder.data import DATA_ROOT

    out = Path(args[1]) if len(args) > 1 else DATA_ROOT / f"tree-1_0-{SOURCE_COMMIT[:7]}" / "tree.json"
    tree = convert(json.loads(src.read_text(encoding="utf-8")), source)
    out.parent.mkdir(parents=True, exist_ok=True)
    # The art the page draws (builder/web/treeart.py): GGG's sprite sheets, copied next to the tree (local only, never
    # committed: data/ is ignored)
    assets = src.parent / "assets"
    if assets.is_dir():
        import shutil

        (out.parent / "assets").mkdir(parents=True, exist_ok=True)
        for name in ART_FILES:
            if (assets / name).exists():
                shutil.copyfile(assets / name, out.parent / "assets" / name)
        tree["assets"] = "assets"
    out.write_text(json.dumps(tree, ensure_ascii=False), encoding="utf-8")
    kinds: dict[str, int] = {}
    for n in tree["nodes"]:
        kinds[n["type"]] = kinds.get(n["type"], 0) + 1
    print(f"wrote {out}: {len(tree['nodes'])} nodes {kinds}; {sum(len(c['ascendancies']) for c in tree['classes'])} ascendancies;"
          f" notes {tree['notes']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
