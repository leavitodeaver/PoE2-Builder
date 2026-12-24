"""(REL10, 1.0.1) An interim passive tree from the game's own files, for the time between a patch and GGG's tree export.

GGG publishes the tree (github.com/grindinggear/poe2-skilltree-export) some time after a patch; the client has it at once:
`Metadata/PassiveSkillGraph.psg` (groups, orbits, links) and `PassiveSkills.json` with the stat descriptions (names and
lines). This tool takes GGG's newest export and patches into it ONLY what differs between the build that export was made
for and the new build, so every node the patch didn't touch stays GGG's own:

    python -X utf8 tools/tree_from_client.py check 27491293              # how well the client's files give GGG's export
    python -X utf8 tools/tree_from_client.py make 27491293 <new build>   # data/ggg-tree/1.0.1-client-<build>/data.json

`make` prints every changed node, every changed row that is no node of its own (the choices inside a choice node, the class
versions of a node: GGG's skillOverrides; (REL11, AUDIT111 A67-579) before, a change there was carried nowhere and said
nowhere), and what it couldn't carry. A link of GGG's export that the new build no longer has is dropped, whenever the game
dropped it (37084 - 58815 went in the 16 December patch, before the build we compare with). The search takes the folder from
the moment the new build is live (its from_build.txt; builder/pob/tree10.source_10); GGG's own export goes before it.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from builder.engine2 import statdesc  # noqa: E402
from gamediff import parse_psg  # noqa: E402

RADII = {0: 0.0, 1: 82.0, 2: 164.0, 3: 334.0, 4: 488.0, 5: 657.0, 6: 839.0, 7: 250.0, 8: 1076.0, 9: 1320.0}
STEPS = {0: 1, 1: 12, 2: 24, 3: 24, 7: 24, 9: 144}  # positions on an orbit; the others have 72
STRAIGHT = 2147483647  # a link drawn straight although both nodes share an orbit
FLAGS = {"isNotable": "IsNotable", "isKeystone": "IsKeystone", "isJewelSocket": "IsJewelSocket",
         "isMastery": "IsJustIcon", "isGenericAttribute": "IsAttribute", "isAscendancyStart": "IsAscendancyStartingNode",
         "isFree": "IsFree", "isMultipleChoiceOption": "IsMultipleChoiceOption"}
POINTS = {"grantedPassivePoints": "SkillPointsGranted", "weaponPassivePointsGranted": "WeaponPointsGranted"}
FILES = ("passive_skill_stat_descriptions.csd", "stat_descriptions.csd")
GRANTS = S, D, I = ("grantedStrength", "grantedDexterity", "grantedIntelligence")
ATTRIBUTE_GRANTS = {"base_strength": (S,), "base_dexterity": (D,), "base_intelligence": (I,),
                    "base_strength_and_dexterity": (S, D), "base_strength_and_intelligence": (S, I),
                    "base_dexterity_and_intelligence": (D, I), "additional_all_attributes": GRANTS}


def plain(line: str) -> str:
    from builder.pob.ggg_tree import escape_ggg

    return " ".join(escape_ggg(line).split())


class Client:
    """One build's passive tree, in the shape of GGG's export."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.graph = parse_psg((self.folder / "files/Metadata/PassiveSkillGraph.psg").read_bytes())["nodes"]
        self.stats = [r["Id"] for r in self.table("Stats")]
        self.rows = {r["PassiveSkillGraphId"]: r for r in self.table("PassiveSkills")}
        self.ascendancies = {r["_index"]: r["Id"] for r in self.table("Ascendancy")}
        self.index = statdesc.load(str(self.folder / "files/data/statdescriptions"), FILES)
        self.unrendered: dict[int, list[str]] = {}

    def table(self, name: str) -> list[dict]:
        path = self.folder / "tables" / f"{name}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []

    def values(self, gid: int) -> dict[str, float]:
        row = self.rows.get(gid) or {}
        return {self.stats[s]: row.get(f"Stat{i + 1}Value", 0) for i, s in enumerate(row.get("Stats") or [])}

    def lines(self, gid: int) -> list[str]:
        """The node's stat lines as the game writes them (no markup), in the order of the description files."""
        values, done, found = self.values(gid), set(), []
        for stat in values:
            if stat in done:
                continue
            for desc in self.index.get(stat, []):
                text = statdesc.render_desc(desc, values)
                done.update(desc.stats)
                if text:
                    found.append((FILES.index(desc.file), desc.line_no, [" ".join(t.split()) for t in text.split("\n")]))
                break
            else:
                if values[stat]:
                    self.unrendered.setdefault(gid, []).append(stat)
        return [t for *_, texts in sorted(found) for t in texts]

    def xy(self, gid: int) -> tuple[float, float]:
        n = self.graph[gid]
        angle = 2 * math.pi * n["position"] / STEPS.get(n["radius"], 72)
        r = RADII[n["radius"]]
        return round(n["x"] + r * math.sin(angle), 2), round(n["y"] - r * math.cos(angle), 2)

    def facts(self, gid: int) -> dict:
        """The passive itself, wherever it sits (a choice or a class version sits nowhere of its own)."""
        row = self.rows.get(gid) or {}
        out = {"id": row.get("Id", ""), "skill": gid, "name": row.get("Name", ""),
               "icon": (row.get("Icon_DDSFile") or "").replace(".dds", ".png")}
        out.update({ours: True for ours, theirs in FLAGS.items() if row.get(theirs)})
        if row.get("Ascendancy") is not None:
            out["ascendancyId"] = self.ascendancies.get(row["Ascendancy"], "")
        for stat, value in self.values(gid).items():
            for ours in ATTRIBUTE_GRANTS.get(stat, ()) if value else ():
                out[ours] = out.get(ours, 0) + value
        out.update({ours: row[theirs] for ours, theirs in POINTS.items() if row.get(theirs)})
        return {**out, "stats": self.lines(gid)}

    def node(self, gid: int) -> dict:
        place, (x, y) = self.graph[gid], self.xy(gid)
        return {**self.facts(gid), "orbit": place["radius"], "orbitIndex": place["position"], "x": x, "y": y}

    def versions(self) -> dict[tuple[str, str], object]:
        """{(table, row): the row without its number}: which class or ascendancy has its own version of which node."""
        return {(t, json.dumps({k: v for k, v in r.items() if k != "_index"}, sort_keys=True)): r["_index"]
                for t in ("ClassPassiveSkillOverrides", "AscendancyPassiveSkillOverrides") for r in self.table(t)}

    def connection(self, gid: int, other: int) -> dict | None:
        """GGG's `connections` entry of a curved link: the arc's orbit and its centre; None for a plain one."""
        curve = self.graph[gid]["links"][other]
        if curve == 0 or other not in self.graph:
            return None
        if abs(curve) == STRAIGHT:
            return {"to": str(other), "orbit": 0}
        orbit = abs(curve) - 1  # (GGG writes the arc's orbit less one: the arc has the radius of orbit |curve|)
        (x1, y1), (x2, y2), r = self.xy(gid), self.xy(other), RADII.get(abs(curve), 0.0)
        dx, dy = x2 - x1, y2 - y1
        d = math.hypot(dx, dy)
        if not d or not r:
            return {"to": str(other), "orbit": orbit}
        h = math.sqrt(max(0.0, r * r - d * d / 4)) * (1 if curve > 0 else -1)
        return {"to": str(other), "orbit": orbit, "orbitX": round((x1 + x2) / 2 + h * dy / d, 2),
                "orbitY": round((y1 + y2) / 2 - h * dx / d, 2)}


def compare(client: Client, ggg: dict) -> tuple[Counter, dict[str, list]]:
    """What the client's files give against GGG's own export of the same build: field -> count, and examples."""
    count: Counter = Counter()
    examples: dict[str, list] = {}

    def bad(field: str, *what) -> None:
        count[field] += 1
        examples.setdefault(field, []).append(what)

    for key, node in ggg["nodes"].items():
        if key == "root" or not node.get("name"):
            continue
        gid = int(key)
        count["nodes"] += 1
        if gid not in client.graph:
            bad("missing", gid, node["name"])
            continue
        mine = client.node(gid)
        for field in ("id", "name", "icon", "ascendancyId", "orbit", "orbitIndex", *FLAGS, *GRANTS):
            if (mine.get(field) or None) != (node.get(field) or None):
                bad(field, gid, node["name"], mine.get(field), node.get(field))
        if abs(mine["x"] - node["x"]) > 0.6 or abs(mine["y"] - node["y"]) > 0.6:
            bad("xy", gid, node["name"], (mine["x"], mine["y"]), (node["x"], node["y"]))
        theirs = [plain(t) for s in node.get("stats", []) for t in s.split("\n")]
        ours = [plain(t) for t in mine["stats"]]
        if ours != theirs:
            bad("stats (order)" if sorted(ours) == sorted(theirs) else "stats", gid, node["name"], ours, theirs)
        known = {c["to"]: c for c in node.get("connections", [])}
        for other in node.get("out", []):
            count["links"] += 1
            if int(other) not in client.graph[gid]["links"]:
                bad("link", gid, other)
                continue
            a, b = client.connection(gid, int(other)), known.get(other)
            if (a is None) != (b is None) or a and (a["orbit"] != b["orbit"] or any(
                    abs(a.get(k, 0) - b.get(k, 0)) > 2 for k in ("orbitX", "orbitY"))):
                bad("arc", gid, other, client.graph[gid]["links"][int(other)], a, b)
    for key, row in (ggg.get("skillOverrides") or {}).items():
        count["choices / class versions"] += 1
        mine = client.facts(int(key))
        ours, theirs = ([plain(t) for s in r.get("stats") or [] for t in s.split("\n")] for r in (mine, row))
        if (mine["id"], mine["name"]) != (row.get("id"), row.get("name")) or sorted(ours) != sorted(theirs):
            bad("choice / class version", int(key), row.get("name"), mine["name"], ours, theirs)
    return count, examples


def mastery_pictures(ggg: dict, new: Client):
    """(PATCH101) The picture behind a mastery (GGG's `activeEffectImage`), which the client's PassiveSkills rows don't name: the
    one GGG gives the other masteries of the same MasteryGroup, else those with the same icon, else the tree's commonest one.
    Every mastery has one (checked: all 435 of GGG's 1.0.0 export); without it PoB stops at the first drawing of the tree
    (PassiveTree.lua 815, "table index is nil": 1.0.1's two new masteries, 21855 and 61529, stopped every 1_0 build).
    Returns f(graph id, icon) -> (picture, whether a group or an icon named it)."""
    by_group, by_icon, every = {}, {}, Counter()
    for key, node in ggg["nodes"].items():
        picture = node.get("activeEffectImage")
        if not node.get("isMastery") or not picture:
            continue
        every[picture] += 1
        by_icon.setdefault(node.get("icon") or "", Counter())[picture] += 1
        group = (new.rows.get(int(key)) or {}).get("MasteryGroup")
        if group is not None:
            by_group.setdefault(group, Counter())[picture] += 1

    def find(gid: int, icon: str) -> tuple[str, bool]:
        group = (new.rows.get(gid) or {}).get("MasteryGroup")
        found = by_group.get(group) or (by_icon.get(icon) if icon else None)
        return (found or every).most_common(1)[0][0], bool(found)
    return find


def patch(ggg: dict, old: Client, new: Client) -> tuple[dict, list[str]]:
    """GGG's export with everything that differs between the two builds carried over; and a line per change."""
    out = copy.deepcopy(ggg)
    nodes, log = out["nodes"], []

    def name(g: int) -> str:
        return f"{g} {(new.rows.get(g) or old.rows.get(g) or {}).get('Name', '')}"

    shown = {int(k) for k in nodes if k != "root"}
    wanted = (shown | (set(new.graph) - set(old.graph))) & set(new.graph)
    for gid in sorted(shown - wanted):
        log.append(f"REMOVED {name(gid)}")
        del nodes[str(gid)]
    pictures = mastery_pictures(ggg, new)
    for gid in sorted(wanted):
        fresh = new.node(gid)
        if gid not in shown:
            if fresh.get("isMastery"):
                fresh["activeEffectImage"], sure = pictures(gid, fresh.get("icon", ""))
                if not sure:
                    log.append(f"  CHECK BY HAND {name(gid)}: no mastery of GGG's shares its group or icon; its picture is a stand-in")
            nodes[str(gid)] = {**fresh, "out": [], "in": []}
            log.append(f"ADDED {name(gid)}: {' / '.join(fresh['stats'])}")
            continue
        node = nodes[str(gid)]
        before = old.node(gid)
        if not node.get("name"):  # (an unreleased ascendancy's place: GGG blanks its text, and so do we)
            fresh, before = ({k: d[k] for k in ("orbit", "orbitIndex", "x", "y")} for d in (fresh, before))
        for field in sorted(set(fresh) | set(before)):
            if fresh.get(field) == before.get(field):
                continue
            log.append(f"CHANGED {name(gid)} {field}: {before.get(field)!r} -> {fresh.get(field)!r}")
            if field in fresh:
                node[field] = fresh[field]
            else:
                node.pop(field, None)
            if field == "stats" and node.get("variantEffects"):
                log.append(f"  CHECK BY HAND {name(gid)}: a choice node; its choices' own rows are compared below")
    # links: the pairs that differ between the builds, or whose nodes moved (GGG hides a few links the client has)
    fresh_ids = wanted - shown
    moved = {g for g in wanted & shown if old.xy(g) != new.xy(g)}
    for gid in sorted(wanted):
        node = nodes[str(gid)]
        was, now = (c.graph[gid]["links"] if gid in c.graph else {} for c in (old, new))
        for other in sorted(set(was) | set(now)):
            key = str(other)
            if was.get(other) == now.get(other) and not {gid, other} & moved and not {gid, other} & fresh_ids:
                continue
            if was.get(other) == now.get(other) and key not in node.get("out", []) and not {gid, other} & fresh_ids:
                continue  # (a link GGG doesn't show, unchanged)
            node["out"] = [o for o in node.get("out", []) if o != key]
            arcs = [c for c in node.get("connections", []) if c["to"] != key]
            there = nodes.get(key)
            if there is not None:
                there["in"] = [o for o in there.get("in", []) if o != str(gid)]
                if other in now:
                    node["out"].append(key)
                    there["in"].append(str(gid))
                    if arc := new.connection(gid, other):
                        arcs.append(arc)
            node.pop("connections", None)
            if arcs:
                node["connections"] = arcs
            if (other in was) != (other in now):
                log.append(f"LINK {'+' if other in now else '-'} {name(gid)} -> {name(other)}")
    for gid in sorted(wanted):  # GGG's links the game dropped before the old build
        node, links = nodes[str(gid)], new.graph[gid]["links"]
        for key in [o for o in node.get("out", []) if int(o) not in links and int(o) in new.graph]:
            node["out"].remove(key)
            nodes[key]["in"] = [o for o in nodes[key].get("in", []) if o != str(gid)]
            if arcs := [c for c in node.pop("connections", []) if c["to"] != key]:
                node["connections"] = arcs
            log.append(f"LINK - {name(gid)} -> {name(int(key))} (dropped since GGG's export, before the old build)")
    options(out, old, new, log, name)
    for node in nodes.values():  # links to a node that is gone
        for side in ("out", "in"):
            node[side] = [o for o in node.get(side, []) if o in nodes]
        if "connections" in node:
            node["connections"] = [c for c in node["connections"] if c["to"] in nodes]
    regroup(out, ggg, new)
    slots = [s for s in ggg["jewelSlots"] if s not in shown - wanted and (
        str(s) not in nodes or nodes[str(s)].get("isJewelSocket"))]  # (GGG lists one slot, 43398, that has no node)
    out["jewelSlots"] = slots + [g for g in sorted(fresh_ids) if nodes[str(g)].get("isJewelSocket")]
    for gid, stats in sorted(new.unrendered.items()):
        if gid in wanted and stats != old.unrendered.get(gid):
            log.append(f"  NO TEXT {name(gid)}: {stats}")
    return out, log


def options(out: dict, old: Client, new: Client, log: list[str], name) -> None:
    """GGG's skillOverrides (the choices of a choice node, the class versions of a node) and the lines a choice node shows
    for each choice: what differs between the builds is carried and said; which class has which version is only said."""
    rows, shown = out.get("skillOverrides") or {}, {}
    for node in out["nodes"].values():
        for choice in node.get("variantEffects") or []:
            shown.setdefault(int(choice["effect"]), []).append(choice)
    for gid in sorted({int(k) for k in rows} | set(shown)):
        before, fresh = old.facts(gid), new.facts(gid)
        if gid not in new.rows:
            log.append(f"  CHECK BY HAND choice / class version {name(gid)}: its row is gone")
            continue
        for field in sorted(f for f in set(fresh) | set(before) if fresh.get(f) != before.get(f)):
            log.append(f"CHANGED choice / class version {name(gid)} {field}: {before.get(field)!r} -> {fresh.get(field)!r}")
            for row in [rows[str(gid)]] if str(gid) in rows else []:
                if field in fresh:
                    row[field] = fresh[field]
                else:
                    row.pop(field, None)
            for choice in shown.get(gid, []) if field == "stats" else []:
                if [plain(t) for t in choice.get("stats") or []] == [plain(t) for t in before["stats"]]:
                    choice["stats"] = list(fresh["stats"])
                elif choice.get("stats"):
                    log.append(f"  CHECK BY HAND {name(gid)}: the choice node shows {choice['stats']}")
    was, now = old.versions(), new.versions()
    for sign, there, other in (("-", was, now), ("+", now, was)):
        for table, row in sorted(set(there) - set(other)):
            log.append(f"  CHECK BY HAND {sign} {table} {row}")


def regroup(out: dict, ggg: dict, new: Client) -> None:
    """Each node's group by its place in the client's graph: GGG's own number where a group sits there, else a new one."""
    groups = {k: {**g, "nodes": []} for k, g in ggg["groups"].items()}
    place = {(round(g["x"]), round(g["y"])): k for k, g in groups.items()}
    for key, node in out["nodes"].items():
        if key == "root":
            continue
        at = new.graph[int(key)]
        was = groups.get(str(node.get("group")))
        if was is not None and abs(was["x"] - at["x"]) < 1 and abs(was["y"] - at["y"]) < 1:
            gid = str(node["group"])
        else:
            spot = (round(at["x"]), round(at["y"]))
            gid = place.get(spot)
            if gid is None:
                gid = place[spot] = str(max(map(int, groups)) + 1)
                groups[gid] = {"x": at["x"], "y": at["y"], "orbits": [], "nodes": []}
            node["group"] = int(gid)
        groups[gid]["nodes"].append(key)
    for k, g in groups.items():
        if sorted(g["nodes"]) == sorted(ggg["groups"].get(k, {}).get("nodes", [])):
            g["nodes"] = list(ggg["groups"][k]["nodes"]) if k in ggg["groups"] else g["nodes"]
        else:
            g["orbits"] = sorted({out["nodes"][n]["orbit"] for n in g["nodes"]})
    out["groups"] = {k: g for k, g in groups.items() if g["nodes"] or not ggg["groups"].get(k, {}).get("nodes", [1])}


def export(build: str) -> Path:
    """The build's export: data/game-<build>, or data/staging-game-<build> before it is switched live."""
    live = ROOT / "data" / f"game-{build}"
    return live if live.is_dir() else ROOT / "data" / f"staging-game-{build}"


def main() -> int:
    from builder.pob import tree10

    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("check", "make"))
    ap.add_argument("old", help="the build GGG's export was made for")
    ap.add_argument("new", nargs="?")
    ap.add_argument("--source", default=tree10.SOURCE_10, help="GGG's export (a folder of data/ggg-tree)")
    ap.add_argument("--label", help="the folder to write (default 1.0.1-client-<build>)")
    ap.add_argument("--examples", type=int, default=4)
    a = ap.parse_args()
    ggg = json.loads((tree10.GGG_TREE_DIR / a.source / "data.json").read_text(encoding="utf-8"))
    old = Client(export(a.old))
    if a.what == "check":
        count, examples = compare(old, ggg)
        print(dict(count))
        for field, rows in examples.items():
            print(f"-- {field}: {len(rows)}")
            for r in rows[:a.examples]:
                print("   ", str(r)[:400])
        return 0
    tree, log = patch(ggg, old, Client(export(a.new)))
    out = tree10.GGG_TREE_DIR / (a.label or f"1.0.1-client-{a.new}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "data.json").write_text(json.dumps(tree, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (out / "from_build.txt").write_text(f"{a.new}\n", encoding="utf-8")  # (builder/pob/tree10.source_10 finds it by this)
    (out / "changes.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    print("\n".join(log))
    print(f"{len(log)} lines; {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
