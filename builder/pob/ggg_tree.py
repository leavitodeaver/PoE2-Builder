"""GGG1: convert GGG's passive-tree export (grindinggear/poe2-skilltree-export data.json) into a PoB
TreeData/<version>/tree.lua, so PoB can load the 1.0 tree before PoB ships it (1.0 rule: never wait on PoB).

It follows PoB's own converter, src/Export/Scripts/passivetree_ggg.lua (which can't read the 1.0 file:
1.0 dropped the top-level `edges` list and writes options as `variantEffects`), with these changes:
- links: every `out` id is a link; its arc comes from the node's `connections` entry for that id
  (1.0 lists only curved links there; checked: GGG1 conn_check.py, 1995 + 232 entries, none outside `out`);
- choice nodes in the 1.0 shape (isMultipleChoiceVariant + variantEffects -> skillOverrides) become
  PoB's 0.5 shape: the parent isMultipleChoice, one isMultipleChoiceOption node per option (id = the
  option's skillOverrides id, so unlockConstraint ids such as Lessons in War's 19007 resolve),
  stats = the option's own lines (variantEffects[i].stats, else its override's lines not on the parent); one that lets the tree start
  at another class too links to the passives next to that class's start (STARTS_FROM);
- everything PoB's converter reads from game files or images (constants, art tables, overlays, class
  backgrounds) is taken from PoB's own 0_5 tree.json (the template). Its orbit constants already hold
  every 1.0 orbit index (checked: max index + 1 per orbit <= skillsPerOrbit);
- ascendancies keep PoB's 0_5 placement (the template's start-group offset, applied to all the
  ascendancy's groups); new ones are placed on the same ring next to their class's siblings;
- nodes of unnamed ascendancies (placeholders such as Duelist3) are left out, as PoB 0_5 leaves them out.

Usage: python -X utf8 -m builder.pob.ggg_tree <1.0 data.json> <PoB 0_5 tree.json> <GGG 0.5 data.json> <out dir>
Writes <out dir>/tree.lua and <out dir>/tree.json; prints a check summary. Pure data: nothing is imported
from the GGG repo.
"""
from __future__ import annotations

import json
import math
import os
import re
import statistics
import sys
from pathlib import Path

ATTRIBUTE_OPTION_IDS = (26297, 14927, 57022)  # PoB's converter: the three "+5 to X" overrides
NEW_ASCENDANCY_MARGIN = 1500.0  # ring distance added for a new ascendancy (drawing + jewel-radius clearance)
STRAIGHT_ORBIT = 0x7FFFFFFF  # PoB's converter's value for a link with orbit 0 and no arc centre
# (MISSING13, U281; an UNDERCOUNT on every Pathfinder of the live tree) Pathfinder's Path of the Sorceress (12795) and Path of the
# Warrior (57253) let the tree start at that class's start too. In GGG's 0.5 export they are nodes and hold those links themselves
# ("out": 44871 and 4739; 38646 and 3936: the two main-tree passives next to that start). Its 1.0 export makes them options of Path
# Seeker (variantEffects -> skillOverrides), and an option has no links there: only its line still says it. Without them a build
# that took one had to walk there from the Ranger's start, and a pasted build lost the passives it holds there. (checked: every node and
# skillOverride of the 1.0.0 export and of the client's tree of game 27643583: these two alone say "starting point")
STARTS_FROM = re.compile(r"^Can Allocate Passive(?: Skill)?s from the (\w+)'s starting point$", re.I)
RECIPE_PREFIX = re.compile(r"^(?:Concentrated|Diluted|Potent)?Liquid")  # GGG's anoint item ids -> PoB's short names


def escape_ggg(text: str) -> str:
    """PoB's escapeGGGString (Modules/Common.lua): drop <tag>{x} -> x and [a|b] -> b, [a] -> a."""
    text = re.sub(r"<[^>]+>\{([^}]+)\}", r"\1", text)
    text = re.sub(r"\[([^|\]]+)\]", r"\1", text)
    text = re.sub(r"\[[^|]+\|([^|\]]+)\]", r"\1", text)
    return text


def dds(icon: str | None) -> str | None:
    """GGG's icons are .png; PoB's sprite tables name the same files .dds."""
    return icon[:-4] + ".dds" if icon and icon.endswith(".png") else icon


def arc_direction(src: dict, dst: dict, conn: dict) -> int:
    """PoB's arcDirection: the sign of the turn from src to dst around the arc's centre."""
    v1x, v1y = src["x"] - conn["orbitX"], src["y"] - conn["orbitY"]
    v2x, v2y = dst["x"] - conn["orbitX"], dst["y"] - conn["orbitY"]
    return -1 if v1x * v2y - v1y * v2x > 0 else 1


def link_orbit(src: dict, dst: dict, conn: dict | None) -> int:
    if conn is None or conn.get("orbit") is None:
        return 0
    if "orbitX" not in conn or "orbitY" not in conn:
        return STRAIGHT_ORBIT if conn["orbit"] == 0 else conn["orbit"] + 1
    if conn["orbit"] == 0:
        return STRAIGHT_ORBIT
    return (conn["orbit"] + 1) * arc_direction(src, dst, conn)


def lua(value, indent: str = "") -> str:
    """A Lua table literal (PoB loads tree.lua with loadstring)."""
    if value is None:
        return "nil"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value) if math.isfinite(value) else "0"
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "") + '"'
    inner = indent + "\t"
    if isinstance(value, list):
        if not value:
            return "{}"
        return "{\n" + ",\n".join(inner + lua(v, inner) for v in value) + "\n" + indent + "}"
    if isinstance(value, dict):
        if not value:
            return "{}"
        parts = []
        for k, v in value.items():
            if v is None:
                continue
            key = "[%d]" % k if isinstance(k, int) else "[" + lua(str(k)) + "]"
            parts.append(inner + key + "=" + lua(v, inner))
        return "{\n" + ",\n".join(parts) + "\n" + indent + "}"
    raise TypeError(type(value))


def overlay_for(asc_name: str, notable: bool, names: set[str], fallback: str) -> dict:
    size = "Large" if notable else "Small"
    for base in (asc_name, fallback):
        alloc = "%sFrame%sAllocated" % (base, size)
        if alloc in names:
            return {"alloc": alloc, "path": "%sFrame%sCanAllocate" % (base, size),
                    "unalloc": "%sFrame%sNormal" % (base, size)}
    raise KeyError("no overlay art for %s / %s" % (asc_name, fallback))


ORACLE_FRAME = "art/textures/interface/2d/2dart/uiimages/ingame/oraclepassiveskillscreen%sframe%s.dds"


def oracle_overlay(kind: str, names: set[str]) -> dict:
    """The frames PoB's 0_5 tree gives main-tree nodes an Oracle unlocks (kind "notable" or "passive")."""
    overlay = {"alloc": ORACLE_FRAME % (kind, "active"), "path": ORACLE_FRAME % (kind, "canallocate"),
               "unalloc": ORACLE_FRAME % (kind, "normal")}
    if overlay["alloc"] not in names:
        raise KeyError("no overlay art " + overlay["alloc"])
    return overlay


def orbit_radii(g10: dict, held: list) -> list:
    """(SEEDS1, U314) How far from its group's centre each orbit lies, read off the export: every node of the orbit says it
    by its own x / y. PoB places a node from these, and the 0_5 template's were 0.5's (82 162 335 493 662 846 251 1080 1322):
    on the 1.0 tree (82 164 334 488 657 839 250 1076 1320) they put passives up to 7 units off, and some on the wrong side
    of a jewel's circle. An orbit no node of the export lies on keeps the template's."""
    seen: dict[int, list[float]] = {}
    for n in g10["nodes"].values():
        g = g10["groups"].get(str(n.get("group")))
        if g and "x" in n and n.get("orbit"):
            seen.setdefault(n["orbit"], []).append(math.hypot(n["x"] - g["x"], n["y"] - g["y"]))
    return [round(statistics.median(seen[i])) if i in seen else r for i, r in enumerate(held)]


def convert(g10: dict, tmpl: dict, g05: dict) -> tuple[dict, list[str]]:
    notes: list[str] = []
    art_names = set(tmpl["assets"])
    for f in tmpl["ddsCoords"].values():
        art_names |= set(f)

    # ---- classes and ascendancies (named only; class shells from the template)
    t_classes = {c["name"]: c for c in tmpl["classes"]}
    t_asc = {a["internalId"]: a for c in tmpl["classes"] for a in c["ascendancies"]}
    asc_name_by_id: dict[str, str] = {}
    sibling_class: dict[str, str] = {}
    classes = []
    for i, cls in enumerate(g10["classes"]):
        named = [a for a in cls["ascendancies"] if a.get("name")]
        if not named:
            continue
        shell = t_classes.get(cls["name"])
        entry = {
            "ascendancies": [], "base_dex": cls["base_dex"], "base_int": cls["base_int"], "base_str": cls["base_str"],
            "integerId": i, "name": cls["name"],
            "background": json.loads(json.dumps(shell["background"])) if shell else {
                "active": {"height": 2000, "width": 2000}, "bg": {"height": 2000, "width": 2000}, "height": 1500,
                "image": "Classes" + cls["name"], "section": "AscendancyBackground", "width": 1500, "x": 0, "y": 0},
        }
        if shell and shell["integerId"] != i:
            notes.append("class %s integerId %d in PoB 0_5, %d in the export" % (cls["name"], shell["integerId"], i))
        for a in named:
            asc_name_by_id[a["id"]] = a["name"]
            if a["id"] in t_asc:
                entry["ascendancies"].append(json.loads(json.dumps(t_asc[a["id"]])))
            else:
                # (PoB draws every ascendancy's background, headless too: PassiveTreeView.lua 643 indexes the art by
                # name and a missing one stops the frame. A new ascendancy without art takes its class's, else
                # Tactician's: drawing only)
                image = next((name for name in ("Classes" + a["name"], "Classes" + cls["name"], "ClassesTactician")
                              if name in art_names), "Classes" + a["name"])
                entry["ascendancies"].append({
                    "background": {"height": 1500, "image": image, "section": "AscendancyBackground",
                                   "width": 1500, "x": 0, "y": 0},
                    "id": a["name"], "internalId": a["id"], "name": a["name"]})
                notes.append("new ascendancy %s (%s)" % (a["name"], a["id"]))
                if image != "Classes" + a["name"]:
                    notes.append("  no background art for %s in PoB 0_5: drawn with %s" % (a["name"], image))
        classes.append(entry)

    # classes sharing a start node (Duelist / Mercenary, Shadow / Monk): a new ascendancy's siblings
    start_classes: dict[str, list[str]] = {}
    for n in g10["nodes"].values():
        if "classStartIndex" in n:
            start_classes[n["id"]] = [g10["classes"][j]["name"] for j in n["classStartIndex"]]

    # ---- ascendancy placement: offset per ascendancy (template start group - GGG 0.5 start group)
    def start_of(data: dict, asc_id: str):
        for k, n in data["nodes"].items():
            if n.get("ascendancyId") == asc_id and n.get("isAscendancyStart"):
                return k, n
        return None, None

    t_groups = tmpl["groups"]  # PoB's tree.json: a list, index = group id - 1
    offsets: dict[str, tuple[float, float]] = {}
    for asc_id in asc_name_by_id:
        k05, n05 = start_of(g05, asc_id)
        if asc_id in t_asc and k05 and k05 in tmpl["nodes"]:
            tg = t_groups[tmpl["nodes"][k05]["group"] - 1]
            gg = g05["groups"][str(n05["group"])]
            offsets[asc_id] = (tg["x"] - gg["x"], tg["y"] - gg["y"])
    # new ones: on the ring of their class's start, beyond the siblings already there
    for asc_id, name in asc_name_by_id.items():
        if asc_id in offsets:
            continue
        if start_of(g10, asc_id)[0] is None:
            # no start node of its own (Abyssal Lich swaps Lich's nodes): its nodes, if any, sit with the one it replaces
            rep = (t_asc.get(asc_id) or {}).get("replace")
            rep_id = next((i for i, nm in asc_name_by_id.items() if nm == rep), None)
            if rep_id in offsets:
                offsets[asc_id] = offsets[rep_id]
            continue
        cls_name = next(c["name"] for c in g10["classes"] if any(a["id"] == asc_id for a in c["ascendancies"]))
        k10, n10 = start_of(g10, asc_id)
        sib = [a for c in g10["classes"] for a in c["ascendancies"]
               if a["id"] in offsets and any(cls_name in v and c["name"] in v for v in start_classes.values())]
        placed = []
        for a in sib:
            ks, ns = start_of(g10, a["id"])
            g = g10["groups"][str(ns["group"])]
            ox, oy = offsets[a["id"]]
            placed.append((math.atan2(g["y"] + oy, g["x"] + ox), math.hypot(g["x"] + ox, g["y"] + oy)))
        placed.sort()
        g = g10["groups"][str(n10["group"])]
        if placed:
            step = (placed[-1][0] - placed[0][0]) / max(1, len(placed) - 1) or math.radians(12)
            already = sum(1 for a2 in asc_name_by_id if a2 not in offsets and a2 < asc_id
                          and a2.rstrip("0123456789b") == asc_id.rstrip("0123456789b"))
            ang = placed[-1][0] + step * (1 + already)
            # 1500 further out than the siblings: clear of every main-tree jewel socket's largest radius
            # (checked by check_positions: PoB 0_5 keeps every ascendancy node > 2000 from a socket / keystone)
            rad = sum(p[1] for p in placed) / len(placed) + NEW_ASCENDANCY_MARGIN
        else:
            ang, rad = math.atan2(g["y"], g["x"]), 24000.0
        offsets[asc_id] = (rad * math.cos(ang) - g["x"], rad * math.sin(ang) - g["y"])
        sibling_class[asc_id] = cls_name
        notes.append("placed %s at angle %.1f deg, radius %.0f (beside %s)" % (name, math.degrees(ang), rad,
                                                                               [s["name"] for s in sib]))

    # ---- groups (translated for ascendancies)
    group_asc: dict[str, str] = {}
    for n in g10["nodes"].values():
        if n.get("ascendancyId") in asc_name_by_id:
            group_asc[str(n["group"])] = n["ascendancyId"]
    keep = {k for k, n in g10["nodes"].items()
            if n.get("id") is not None and (not n.get("ascendancyId") or n["ascendancyId"] in asc_name_by_id)}
    dropped = sum(1 for n in g10["nodes"].values() if n.get("id") is not None) - len(keep)
    notes.append("left out %d named nodes of unnamed ascendancies (their placeholders have no id: skipped, as PoB's converter skips them)" % dropped)
    groups = {}
    for gid, g in g10["groups"].items():
        ox, oy = offsets.get(group_asc.get(gid), (0.0, 0.0))
        groups[int(gid)] = {"x": round(g["x"] + ox, 2), "y": round(g["y"] + oy, 2), "orbits": g["orbits"],
                            "nodes": [int(x) for x in g["nodes"] if x in keep]}

    # ---- nodes
    overrides = g10["skillOverrides"]
    nodes: dict[int, dict] = {}
    min_x = min_y = math.inf
    max_x = max_y = -math.inf
    for k, n in g10["nodes"].items():
        if k not in keep:
            continue
        nid = int(k)
        asc = asc_name_by_id.get(n.get("ascendancyId"))
        d = {"group": n["group"], "orbit": n["orbit"], "orbitIndex": n["orbitIndex"], "skill": nid,
             "stringId": n["id"], "icon": dds(n.get("icon")), "name": escape_ggg(n.get("name") or ""),
             "isNotable": n.get("isNotable"), "isKeystone": n.get("isKeystone"),
             "isOnlyImage": n.get("isMastery"), "activeEffectImage": n.get("activeEffectImage"),
             "isAscendancyStart": n.get("isAscendancyStart"), "isMultipleChoice": n.get("isMultipleChoice"),
             "isMultipleChoiceOption": n.get("isMultipleChoiceOption"), "isFreeAllocate": n.get("isFree"),
             "ascendancyName": asc, "connections": []}
        # (art names as PoB's 0_5 art has them: mastery effects without ".png"; an icon the art lacks takes the
        # template node's where it has one. Drawing only: PoB skips an icon it can't find)
        effect = d["activeEffectImage"]
        if effect and effect not in art_names and effect.rsplit(".", 1)[0] in art_names:
            d["activeEffectImage"] = effect.rsplit(".", 1)[0]
        if d["icon"] and d["icon"] not in art_names and (tmpl["nodes"].get(k) or {}).get("icon") in art_names:
            d["icon"] = tmpl["nodes"][k]["icon"]
        if n.get("recipe"):
            # (PoB's passivetree.lua writes each Distilled Emotion's NameShort: "DilutedLiquidGreed" -> "Greed". All 856
            # nodes with a recipe in both exports keep it in 1.0; 104 are new)
            d["recipe"] = [RECIPE_PREFIX.sub("", r) for r in n["recipe"]]
        if asc:
            fallback = asc_name_by_id.get(next((a["id"] for c in g10["classes"] for a in c["ascendancies"]
                                                if c["name"] == sibling_class.get(n["ascendancyId"]) and a["id"] in t_asc), ""), "Tactician")
            if n.get("isJewelSocket"):
                d["containJewelSocket"] = True
                tn = tmpl["nodes"].get(k)
                d["nodeOverlay"] = (tn or {}).get("nodeOverlay") or overlay_for(asc, True, art_names, fallback)
            elif not n.get("isAscendancyStart"):
                d["nodeOverlay"] = overlay_for(asc, bool(n.get("isNotable")), art_names, fallback)
        else:
            d["isJewelSocket"] = n.get("isJewelSocket")
            if n.get("isJewelSocket") and n.get("isBlighted"):
                d["aliasPassiveSocket"] = n["id"]
                d["noRadius"] = True
            if n.get("isBlighted"):
                # (passivetree_ggg.lua names BlightedNotableFrame*, which PoB's 0_5 art lacks: the Oracle notable
                # frame stands in, art only)
                d["nodeOverlay"] = oracle_overlay("notable", art_names)
            g = groups[n["group"]]
            min_x, min_y = min(min_x, g["x"]), min(min_y, g["y"])
            max_x, max_y = max(max_x, g["x"]), max(max_y, g["y"])
        if n.get("flavourText"):
            d["flavourText"] = "\n".join(n["flavourText"])
        if n.get("stats"):
            d["stats"] = [escape_ggg(s) for s in n["stats"]]
        if n.get("isGenericAttribute"):
            d["isAttribute"] = True
            d["options"] = [{"id": oid, "name": overrides[str(oid)]["name"], "icon": dds(overrides[str(oid)]["icon"]),
                             "stats": [escape_ggg(s) for s in overrides[str(oid)]["stats"]]}
                            for oid in ATTRIBUTE_OPTION_IDS]
        if n.get("classStartIndex"):
            d["classesStart"] = [g10["classes"][j]["name"] for j in n["classStartIndex"]]
        conns = {str(c["to"]): c for c in n.get("connections", [])}
        for out in n.get("out", []):
            if out not in keep or out == "root":
                continue
            d["connections"].append({"id": int(out), "orbit": link_orbit(n, g10["nodes"][out], conns.get(out))})
        if n.get("unlockConstraint") is not None:
            uc = n["unlockConstraint"]
            d["connectionArt"] = "CharacterPlanned"
            d["unlockConstraint"] = {"ascendancy": asc_name_by_id.get(uc.get("ascendancy")), "nodes": uc.get("nodes")}
            if not n.get("isMastery") and not asc:
                # (PoB's 0_5 tree draws these with the Oracle screen's frames, by file path: passivetree_ggg.lua's
                # OracleFrame* names are not in its art)
                d["nodeOverlay"] = oracle_overlay("notable" if n.get("isNotable") else "passive", art_names)
        nodes[nid] = d

    # ---- 1.0 choice nodes -> PoB's parent + option nodes
    options_made = 0
    for k, n in g10["nodes"].items():
        if k not in keep or not n.get("isMultipleChoiceVariant"):
            continue
        parent = nodes[int(k)]
        parent["isMultipleChoice"] = True
        parent_lines = set(parent.get("stats", []))
        for slot, v in enumerate(n.get("variantEffects", [])):
            oid = int(v["effect"])
            ov = overrides.get(str(v["effect"]), {})
            lines = [escape_ggg(s) for s in (v.get("stats") or [])]
            # (MECHR60, FRESH_AUDIT B3; an UNDERCOUNT) plus the option's own lines that neither the variant nor the
            # parent shows. Pathfinder's Path of the Sorceress (12795) / Path of the Warrior (57253): the variant lists
            # "Can Allocate Passive Skills from ...", the option also "Grants 4 Passive Skill Points" (GGG's own
            # grantedPassivePoints 4; PassiveSkills.SkillPointsGranted 4 in games 26744644 and 27491293), so a
            # Pathfinder who took one read 4 points over. (checked: all 47 choice options of the 1.0.0 export: these two
            # are the ones this adds a line to; the rest list every line or no variant line at all)
            for text in ov.get("stats", []):
                line = escape_ggg(text)
                if line not in parent_lines and line not in lines:
                    lines.append(line)
            if oid in nodes:
                notes.append("option id %d is also a node: kept the node, linked it" % oid)
            else:
                nodes[oid] = {"group": parent["group"], "orbit": parent["orbit"], "orbitIndex": parent["orbitIndex"],
                              "skill": oid, "stringId": ov.get("id"), "icon": dds(ov.get("icon") or n.get("icon")),
                              "name": escape_ggg(ov.get("name") or parent["name"]), "isMultipleChoiceOption": True,
                              "ascendancyName": parent.get("ascendancyName"), "stats": lines, "connections": [],
                              "nodeOverlay": parent.get("nodeOverlay") and overlay_for(
                                  parent["ascendancyName"], False, art_names, "Tactician")}
                if ov.get("flavourText"):
                    nodes[oid]["flavourText"] = "\n".join(ov["flavourText"])
                groups[parent["group"]]["nodes"].append(oid)
                options_made += 1
            parent["connections"].append({"id": oid, "orbit": 0})
    notes.append("made %d option nodes from 1.0 variantEffects" % options_made)
    link_granted_starts(nodes, notes)

    # ---- class / ascendancy swaps (overridePairs -> isSwitchable options), as PoB's converter
    for cls in g10["classes"]:
        for owner, pairs in [(cls["name"], cls.get("overridePairs") or {})] + [
                (a.get("name"), a.get("overridePairs") or {}) for a in cls["ascendancies"] if a.get("name")]:
            for src, rep in (pairs.items() if isinstance(pairs, dict) else []):
                node = nodes.get(int(src))
                ov = overrides.get(str(rep))
                if node is None or ov is None:
                    notes.append("swap %s -> %s for %s: missing" % (src, rep, owner))
                    continue
                node["isSwitchable"] = True
                node.setdefault("options", {})
                opt = {"icon": dds(ov.get("icon")), "id": rep, "name": escape_ggg(ov["name"]),
                       "stats": [escape_ggg(s) for s in ov.get("stats", [])]}
                if owner != cls["name"]:
                    opt["ascendancyName"] = owner
                    opt["nodeOverlay"] = overlay_for(owner, bool(ov.get("isNotable")), art_names, "Lich")
                node["options"][owner] = opt

    tree = {"tree": g10["tree"], "classes": classes, "groups": groups, "nodes": nodes,
            "jewelSlots": [s for s in g10["jewelSlots"] if s in nodes],
            "min_x": min_x, "min_y": min_y, "max_x": max_x, "max_y": max_y}
    for key in ("assets", "ddsCoords", "nodeOverlay", "connectionArt"):
        tree[key] = tmpl[key]
    tree["constants"] = dict(tmpl["constants"], orbitRadii=orbit_radii(g10, tmpl["constants"]["orbitRadii"]))
    # An ascendancy that replaces another (Abyssal Lich: "replace" = "Lich") has no start node of its own: PoB's 0_5 tree
    # makes the replaced one's start switchable, with an option per replacer (PassiveTree.lua 239-243 gives the option
    # its startNodeId). GGG's export doesn't say so: the template's switch is kept where both start nodes match.
    asc_names = {a["name"] for c in classes for a in c["ascendancies"]}
    for nid, node in nodes.items():
        tn = tmpl["nodes"].get(str(nid)) or {}
        if node.get("isAscendancyStart") and tn.get("isAscendancyStart") and tn.get("isSwitchable") and not node.get("options"):
            options = {name: dict(opt) for name, opt in (tn.get("options") or {}).items() if name in asc_names}
            if options:
                node["isSwitchable"] = True
                node["options"] = options
                notes.append("start %s: switchable to %s (PoB 0_5's replacing ascendancy)" % (nid, ", ".join(options)))
    started = {n.get("ascendancyName") for n in nodes.values() if n.get("isAscendancyStart")}
    started |= {name for n in nodes.values() if n.get("isAscendancyStart") for name in (n.get("options") or {})}
    if asc_names - started:  # (PoB leaves such an ascendancy without startNodeId: the search can't place it)
        raise KeyError("ascendancies without a start node: " + ", ".join(sorted(asc_names - started)))
    # Two nodes of one group both at orbit 0 (a choice's options sit on their parent; some masteries share their
    # notable's centre) would be drawn as an "Orbit0" arc (PassiveTree.lua 691: same group, same orbit, link orbit
    # 0), and PoB has no Orbit0 art: they are drawn straight. A node linked to itself (GGG's export lists 2) is dropped.
    for nid, node in nodes.items():
        kept = []
        for c in node["connections"]:
            other = nodes.get(int(c["id"]))
            if int(c["id"]) == int(nid):
                continue
            if (other and c["orbit"] == 0 and node.get("group") == other.get("group")
                    and node.get("orbit") == other.get("orbit") == 0):
                c = dict(c, orbit=STRAIGHT_ORBIT)
            kept.append(c)
        node["connections"] = kept
    # PoB indexes every overlay's "alloc" art (PassiveTree.lua 555: a missing name is a crash at load)
    missing = sorted({o["alloc"] for n in nodes.values() for o in [n.get("nodeOverlay")] + [
        v.get("nodeOverlay") for v in (n["options"].values() if isinstance(n.get("options"), dict) else [])] if o
        and o["alloc"] not in art_names})
    # ... and every class's / ascendancy's background (PassiveTreeView.lua 612 / 644, drawn headless too)
    missing += sorted({bg["image"] for c in classes for bg in [c.get("background")] + [
        a.get("background") for a in c["ascendancies"]] if bg and bg.get("image") not in art_names})
    if missing:
        raise KeyError("art missing from the template: " + ", ".join(missing[:10]))
    return tree, notes


def link_granted_starts(nodes: dict[int, dict], notes: list[str]) -> None:
    """(STARTS_FROM's note) Links each option whose line grants another class's starting point to the main-tree passives next to that start,
    as GGG's 0.5 export and PoB's 0_5 tree do. The bridge's treeCheck (startGrantedTo) allows such a step from the option only."""
    starts = {name.lower(): nid for nid, n in nodes.items() for name in n.get("classesStart") or []}
    for nid, node in nodes.items():
        if not node.get("isMultipleChoiceOption"):
            continue
        for line in node.get("stats") or []:
            if not (m := STARTS_FROM.match(line)):
                continue
            start = starts.get(m.group(1).lower())
            if start is None:
                raise KeyError(f"{node['name']} ({nid}) starts from the {m.group(1)}, and no node is that class's start")
            near = {int(c["id"]) for c in nodes[start]["connections"]}
            near |= {i for i, n in nodes.items() if any(int(c["id"]) == start for c in n["connections"])}
            near = sorted(i for i in near if i in nodes and not nodes[i].get("ascendancyName") and not nodes[i].get("classesStart"))
            held = {int(c["id"]) for c in node["connections"]}
            node["connections"] += [{"id": i, "orbit": 0} for i in near if i not in held]
            notes.append("%s (%d): starts from the %s too: linked to %s" % (node["name"], nid, m.group(1), near))


def check_positions(tree: dict, g10: dict) -> list[str]:
    """PoB places a node from its group + orbit constants: compare with GGG's own x / y (main tree)."""
    c = tree["constants"]
    worst = 0.0
    for nid, n in tree["nodes"].items():
        if n.get("ascendancyName") or n.get("isMultipleChoiceOption"):
            continue
        src = g10["nodes"].get(str(nid))
        if not src or "x" not in src:
            continue
        g = tree["groups"][n["group"]]
        ang = c["orbitAnglesByOrbit"][n["orbit"]][n["orbitIndex"]]
        r = c["orbitRadii"][n["orbit"]]
        x, y = g["x"] + math.sin(ang) * r, g["y"] - math.cos(ang) * r
        worst = max(worst, math.hypot(x - src["x"], y - src["y"]))
    out = ["main-tree positions: worst distance from GGG's x / y = %.2f" % worst]
    # no ascendancy node may sit inside any main-tree jewel socket's largest radius
    sockets = [(n, tree["groups"][n["group"]]) for n in tree["nodes"].values() if n.get("isJewelSocket")]
    near = math.inf
    for n in tree["nodes"].values():
        if not n.get("ascendancyName"):
            continue
        g = tree["groups"][n["group"]]
        for s, sg in sockets:
            near = min(near, math.hypot(g["x"] - sg["x"], g["y"] - sg["y"]))
    out.append("closest ascendancy group to a main-tree jewel socket: %.0f" % near)
    return out


def write(tree: dict, out: Path) -> None:
    """tree.lua (what PoB loads) and tree.json (PoB's 0_5 shape: groups a list), each written whole then renamed,
    so an engine starting meanwhile never reads half a file."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    js = dict(tree, groups=[tree["groups"].get(i) for i in range(1, max(tree["groups"]) + 1)],
              nodes={str(k): v for k, v in tree["nodes"].items()})
    for name, text in (("tree.json", json.dumps(js)), ("tree.lua", "return " + lua(tree) + "\n")):
        tmp = out / ("%s.%d.tmp" % (name, os.getpid()))
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, out / name)


def main() -> None:
    g10 = json.load(open(sys.argv[1], encoding="utf-8"))
    tmpl = json.load(open(sys.argv[2], encoding="utf-8"))
    g05 = json.load(open(sys.argv[3], encoding="utf-8"))
    out = Path(sys.argv[4])
    tree, notes = convert(g10, tmpl, g05)
    notes += check_positions(tree, g10)
    write(tree, out)
    print("nodes %d, groups %d, classes %d, jewelSlots %d" % (len(tree["nodes"]), len(tree["groups"]),
                                                              len(tree["classes"]), len(tree["jewelSlots"])))
    for line in notes:
        print(" -", line)


if __name__ == "__main__":
    main()
