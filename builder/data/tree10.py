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
- ascendancyId ("Warrior3") -> the ascendancy's name through classes[].ascendancies. Ascendancies GGG hasn't named
  (listed with no name: Ranger2, Duelist3, Shadow3, Druid3; UIBREAK2 T2: never offered or put in a request) and the ids
  no class lists (Marauder1-3, Templar1-3) are left out with their nameless nodes, counted in `dropped`.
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
LABEL = "1.0 tree (GGG's export of 11 Dec 2026)"  # (UI10; FRESH_AUDIT B6: it said preview after launch)

_TAGGED = re.compile(r"<[A-Za-z]+>\{([^{}]*)\}")  # "<underline>{Covenant of Beidat}" -> "Covenant of Beidat"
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
    """GGG's stat markup to plain text: "[Hit|Hits]" -> "Hits", "[Fire]" -> "Fire", "<underline>{X}" -> "X"."""
    previous = None
    while previous != text:
        previous, text = text, _MARKUP.sub(lambda m: m.group(2) if m.group(2) is not None else m.group(3), text)
        text = _TAGGED.sub(lambda m: m.group(1), text)
    return text


def _lines(stats) -> list[str]:
    out = []
    for stat in stats or []:
        out += [plain(part) for part in str(stat).split("\n") if part.strip()]
    return out


def _raw_lines(stats) -> list[str]:
    """The same lines as _lines, with GGG's markup kept (the page renders it: underlined skill names, keyword keys)."""
    out = []
    for stat in stats or []:
        out += [part for part in str(stat).split("\n") if part.strip()]
    return out


def with_markup(entry: dict, raw_stats, extra: int = 0) -> dict:
    """Adds "statsMarkup" (one line per line of entry["stats"]: GGG's text with its markup; the `extra` lines this module
    appended after them are plain) when any line carries markup."""
    raw = _raw_lines(raw_stats)
    lines = raw + entry["stats"][len(raw):]
    if len(lines) == len(entry["stats"]) and lines != entry["stats"]:
        entry["statsMarkup"] = lines
    return entry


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
    if node.get("isNotable") or node.get("isMultipleChoiceOption"):  # (an option of a choose-one node: pickable)
        return "Notable"
    return "Normal"


def _option_name(parent: str, index: int, stats: list[str]) -> str:
    for line in stats:
        for lead in ("Grants Skill: ", "Grants Item: "):
            if line.startswith(lead):
                return f"{parent}: {line[len(lead):]}"
    return f"{parent}: option {index}"


def _option_names(parent: str, stats: list[list[str]]) -> list[str]:
    """Names for a choose-one node's options: the skill or item each grants; else the few words that tell it from its
    siblings ("Implanted Gems: Dexterity"); else "option N"."""
    names = [_option_name(parent, i, lines) for i, lines in enumerate(stats, start=1)]
    if any(name.endswith(f"option {i}") for i, name in enumerate(names, start=1)) or len(set(names)) < len(names):
        words = [re.findall(r"[A-Za-z']+", " ".join(lines)) for lines in stats]
        common = set.intersection(*(set(w) for w in words)) if words else set()
        own = [[w for w in ws if w not in common and w.lower() not in ("a", "an", "the", "of")] for ws in words]
        if all(0 < len(o) <= 3 for o in own) and len({" ".join(o) for o in own}) == len(own):
            names = [f"{parent}: {' '.join(o)}" for o in own]
        elif len(set(names)) < len(names):
            names = [f"{parent}: option {i}" for i in range(1, len(stats) + 1)]
    return names


def add_choice_options(kept: dict[int, dict], nodes: dict[int, dict]) -> None:
    """A choose-one node's options (GGG's variantEffects: Implanted Gems' three attributes, Bannerlord's standards ...)
    become nodes of their own, on a small arc beyond the parent and linked to it, so the page can require or ban one.
    Ids: GGG's effect ids (unique passive ids; one that clashes gets 1_000_000 + id)."""
    import math

    for sid, n in kept.items():
        effects = n.get("variantEffects") or []
        if not effects or sid not in nodes:
            continue
        parent = nodes[sid]
        near = [nodes[o] for o in parent["linked"] if o in nodes]
        cx = sum(o["x"] for o in near) / len(near) if near else parent["x"]
        cy = sum(o["y"] for o in near) / len(near) if near else parent["y"] + 1
        away = math.atan2(parent["y"] - cy, parent["x"] - cx) if near else -math.pi / 2
        spread = math.radians(40)
        names = _option_names(parent["name"], [_lines(e.get("stats")) for e in effects])
        for index, effect in enumerate(effects, start=1):
            oid = int(effect.get("effect") or 0)
            if not oid or oid in nodes:
                oid = 1_000_000 + (oid or sid * 10 + index)
            angle = away + (index - (len(effects) + 1) / 2) * spread
            stats = _lines(effect.get("stats"))
            nodes[oid] = with_markup({"id": oid, "name": names[index - 1], "type": "Notable",
                          "stats": stats + [f"One of {len(effects)} choices for {parent['name']}"],
                          "x": parent["x"] + 330 * math.cos(angle), "y": parent["y"] + 330 * math.sin(angle),
                          "icon": parent["icon"], "iconSize": 37, "frameSize": 80, "linked": [sid],
                          "frame": {"alloc": "AscendancyFrameNormalAllocated", "path": "AscendancyFrameNormalCanAllocate",
                                    "unalloc": "AscendancyFrameNormalUnallocated"},
                          "isMultipleChoiceOption": True, "choiceOf": sid,
                          **({"ascendancy": parent["ascendancy"]} if parent.get("ascendancy") else {})}, effect.get("stats"))
            parent["linked"].append(oid)


def arc_centres(ggg: dict, kept: dict[int, dict]) -> dict[tuple[int, int], tuple[float, float]]:
    """Links the game draws as arcs: {(low id, high id): centre}. GGG's `connections` name a centre (orbitX, orbitY) when
    `orbit` isn't 0 (both ends sit at the same distance from it: checked, all 1991); a link between two nodes on the same
    orbit of the same group without one curves round the group's centre."""
    groups = ggg.get("groups") or {}
    arcs: dict[tuple[int, int], tuple[float, float]] = {}
    for sid, n in kept.items():
        for con in n.get("connections") or []:
            if con.get("orbit") and "orbitX" in con and con.get("to") not in (None, "root"):
                arcs[tuple(sorted((sid, int(con["to"]))))] = (con["orbitX"], con["orbitY"])
    for sid, n in kept.items():
        group = groups.get(str(n.get("group")))
        for other in n.get("out") or []:
            if other == "root":
                continue
            o = kept.get(int(other))
            key = tuple(sorted((sid, int(other))))
            if o and group and n.get("orbit") and o.get("group") == n.get("group") and o.get("orbit") == n.get("orbit")                     and key not in arcs:
                arcs[key] = (group["x"], group["y"])
    return arcs


def ascendancy_names(ggg: dict) -> dict[str, str]:
    """GGG's internal ascendancy id ("Warrior3") -> the name the page shows."""
    names = {}
    for cls in ggg["classes"]:
        for asc in cls.get("ascendancies") or []:
            if asc.get("name"):  # (an unnamed placeholder isn't offered: UIBREAK2 T2)
                names[asc["id"]] = asc["name"]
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
            stats.append(f"Choose one of {len(n['variantEffects'])} options (the nodes around it; each can be required or banned)")
        if n.get("isMultipleChoice"):
            stats.append("Choose one of the options linked to it")
        parents = [kept.get(int(o)) for o in (n.get("in") or []) if o != "root"]
        if any(pn and pn.get("weaponPassivePointsGranted") and pn.get("ascendancyId") == "Duelist1" for pn in parents):
            stats.append("Master at Arms weapon-set node: Manifold Master gives one free Weapon Mastery for each Weapon Set")
        if n.get("isFree"):
            stats.append("Free: allocating it costs no passive point")
        granted = n.get("grantedSkill")
        if isinstance(granted, dict) and (granted.get("typeLine") or granted.get("name")):
            line = f"Grants Skill: {plain(granted.get('typeLine') or granted.get('name'))}"
            if line not in stats:  # (its stats usually say it already: no second copy)
                stats.append(line)
        out = {"id": sid, "name": name, "type": kind, "stats": stats, "x": n["x"], "y": n["y"],
               "icon": n.get("icon") or "", "iconSize": icon_size, "linked": []}
        with_markup(out, n.get("stats"))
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
        if n.get("isBlighted") and not (n.get("in") or n.get("out")):
            # Not on the tree: Delirium anoints and the sockets a Voices / Zarokh's jewel adds (THE MANAGER 10 Dec 21:56:
            # hidden from the canvas, found by the tree search)
            out["offTree"] = "anoint-only" if "Anoint" in (n.get("id") or "") and kind != "Socket" else "jewel-granted socket"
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
    arcs = arc_centres(ggg, kept)
    add_choice_options(kept, nodes)
    for node in nodes.values():
        node["linked"].sort()
    overrides = ggg.get("skillOverrides") or {}

    def variant(oid) -> dict | None:
        o = overrides.get(str(oid))
        if not o:
            return None
        return with_markup({"id": int(o.get("skill") or oid), "name": plain(o.get("name") or ""),
                            "stats": _lines(o.get("stats")), "icon": o.get("icon") or ""}, o.get("stats"))

    classes = []
    starts: dict[int, int] = {}
    for sid, n in kept.items():
        for index in n.get("classStartIndex") or []:
            starts[int(index)] = sid
    missing_variants = 0
    for index, cls in enumerate(ggg["classes"]):
        ascs = []
        for a_index, asc in enumerate(cls.get("ascendancies") or [], start=1):
            if asc["id"] not in asc_names:
                continue
            name = asc_names[asc["id"]]
            start = next((sid for sid, n in kept.items() if n.get("isAscendancyStart") and n.get("ascendancyId") == asc["id"]), None)
            if start is None:  # no nodes of its own (Abyssal Lich): the twin whose id it extends ("Witch3b" -> "Witch3")
                twin = asc["id"].rstrip("abcdefghijklmnopqrstuvwxyz")
                start = next((sid for sid, n in kept.items() if n.get("isAscendancyStart") and n.get("ascendancyId") == twin), None)
            ascs.append({"id": a_index, "name": name, "startNode": start, "gggId": asc["id"]})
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
            "arcs": [[a, b, round(cx, 2), round(cy, 2)] for (a, b), (cx, cy) in sorted(arcs.items())
                     if a in nodes and b in nodes],
            "pageNotes": ["Ascendancies GGG hasn't named are hidden: Marauder and Templar have none in the 1.0 export, and "
                          f"{', '.join(sorted(k for k in dropped if not k.startswith(('Marauder', 'Templar'))))} are unnamed "
                          f"placeholders ({sum(dropped.values())} nameless nodes in all).",
                          "Delirium anoints and jewel-granted sockets aren't drawn (they aren't on the tree); "
                          "the search above still finds them."],
            "notes": {"dropped_nodes_of_unlisted_ascendancies": dropped, "missing_variants": missing_variants}}


def relabelled(tree: dict) -> dict:
    """(UI10; FRESH_AUDIT B6) A converted tree as loaded, with today's LABEL: the file keeps the label of the day it was
    written, so the page went on saying "preview, subject to change" after the code's label had changed. A file from
    another export (POE2_TREE_FILE, --source) keeps its own."""
    if SOURCE_COMMIT in str(tree.get("source")):
        tree["label"] = LABEL
    return tree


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
