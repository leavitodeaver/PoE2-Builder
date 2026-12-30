"""Builds builder/data/timeless_draw.json (builder/timeless_draw.py) from the game's own files (SEEDS1).

python tools/build_timeless_draw.py <export folder of the live build> [output file]

From tables/ and the passive graph (files/Metadata/PassiveSkillGraph.psg): each jewel's notables with their weights in
table order; for every jewel socket its row in PassiveJewelSlots, the notables within a Very Large radius in the game's
order (distance as a 32-bit float, then the graph's own order: group, place in the group) and the sum the overrides use;
the override notables' passive numbers. The radius: PassiveJewelRadii VeryLarge x GameConstants
PassiveTreeJewelDistanceMultiplier (1500 x 0.84 since 1.0). An export without those two tables: the snapshot of the same
build beside it (data/snapshot-<build>) is read."""

from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from gamediff import parse_psg  # noqa: E402
from tree_from_client import RADII, STEPS  # noqa: E402  (the 1.0 graph's orbit sizes and steps)

OUT = ROOT / "builder" / "data" / "timeless_draw.json"
JEWELS = {6: ("Heroic Tragedy", "UniqueJewelAlternateTreeInRadiusKalguur"),
          7: ("Undying Hate", "UniqueJewelAlternateTreeInRadiusAbyssal")}
OVERRIDE = "AbyssJewelHistoricOverrideNotable"


def places(psg: bytes) -> dict[int, tuple[float, float, int, int]]:
    """{passive: (x, y, group, place in the group)}, unrounded (parse_psg keeps two decimals: some neighbours lie closer
    to a tie than that)."""
    roots = parse_psg(psg)["roots"]
    start = next(s for s in range(1, 64) if struct.unpack_from("<II", psg, s) == (len(roots), roots[0]))
    at, out = start + 4 + 8 * len(roots), {}
    groups, at = struct.unpack_from("<I", psg, at)[0], at + 4
    for g in range(groups):
        x, y = struct.unpack_from("<ff", psg, at)
        count, at = struct.unpack_from("<I", psg, at + 17)[0], at + 21
        for place in range(count):
            node, orbit, position, links = struct.unpack_from("<IIII", psg, at)
            at += 16 + 8 * links
            angle, radius = 2 * math.pi * position / STEPS.get(orbit, 72), RADII[orbit]
            out[node] = (x + radius * math.sin(angle), y - radius * math.cos(angle), g, place)
    if at != len(psg):
        raise SystemExit(f"the passive graph's layout changed: read {at} of {len(psg)} bytes")
    return out


def single(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def build(folder: Path) -> dict:
    number = folder.name.rsplit("-", 1)[-1]

    def table(name: str) -> list[dict]:
        for root in (folder, folder.parent / f"snapshot-{number}"):
            path = root / "tables" / f"{name}.json"
            if path.is_file():
                return json.loads(path.read_text(encoding="utf-8"))
        raise SystemExit(f"no {name}.json in {folder} or its snapshot")

    rows = table("PassiveSkills")
    by_id = {r["PassiveSkillGraphId"]: r for r in rows}
    radius = next(r["Radius"] for r in table("PassiveJewelRadii") if r["ID"] == "VeryLarge")
    share = next(r for r in table("GameConstants") if r["Id"] == "PassiveTreeJewelDistanceMultiplier")
    reach = radius * share["Value"] / share["Divisor"]
    wanted = {mod for _, mod in JEWELS.values()}
    mods = {m["Id"]: m for m in table("Mods") if m["Id"] in wanted}
    skills, jewels = sorted(table("AlternatePassiveSkills"), key=lambda r: r["_index"]), {}
    for version, (name, mod) in JEWELS.items():
        pool = [r for r in skills if r["AlternateTreeVersion"] == version and 3 in r["PassiveType"]]
        jewels[str(version)] = {"name": name, "seeds": mods[mod]["Stat2Value"], "ids": [r["Id"] for r in pool],
                                "names": [r["Name"] for r in pool], "weights": [r["SpawnWeight"] for r in pool]}
    psg = next(p for p in folder.glob("files/*/*") if p.name.lower() == "passiveskillgraph.psg")
    xy = places(psg.read_bytes())
    notable = {i for i in xy if (r := by_id.get(i)) and r["IsNotable"] and not r["IsJewelSocket"]
               and not r["Characters"] and r["Ascendancy"] is None}
    sockets = {}
    for slot in table("PassiveJewelSlots"):
        socket = rows[slot["Slot"]]
        node = socket["PassiveSkillGraphId"]
        # (the Sinister sockets, Zarokh's Gift among them, and the Witch's phylactery: #3194 leaves them out; no reading
        # from the game says what a Timeless jewel does there: UNVERIFIED)
        if node not in xy or slot["SinisterJewelSocket"] or socket["Ascendancy"] is not None:
            continue
        x, y = xy[node][:2]
        near = sorted((single(math.hypot(a - x, b - y)), g, k, i) for i, (a, b, g, k) in xy.items()
                      if i in notable and math.hypot(a - x, b - y) <= reach)
        parts = []  # what each notable adds to the sum: [a number of its own, whether its place in the order counts too]
        for *_, i in near:
            r = by_id[i]
            stats, last = len(r["Stats"]), i + r["Stat5Value"]
            placed = last > 0 and last % 7 == 6
            parts.append([r["Stat3Value"] + (stats if i % 2 == 0 else 0) + (i // 1000 if i % 3 == 0 else 0)
                          + (node % 47 + 7 if (stats + i) % 5 < 2 else 0) + (r["Stat2Value"] if placed else 0), int(placed)])
        total = sum(own + place * placed for place, (own, placed) in enumerate(parts, 1))
        sockets[str(node)] = {"row": slot["_index"], "notables": [i for *_, i in near], "sum": total % 2**32}
        # Notables most characters can't see (an Oracle's, or one another passive unlocks): `parts` lets the reading that
        # leaves them out be worked out too (timeless_draw.overridden's `unseen`)
        if any(by_id[i]["UnlockedBy"] or by_id[i]["VisibleForAscendancy"] is not None for *_, i in near):
            sockets[str(node)]["parts"] = parts
    return {"source": f"game build {number} (SEEDS1; tools/build_timeless_draw.py)", "build": int(number),
            "radius": reach, "jewels": jewels, "sockets": sockets,
            "overrides": {r["Name"]: r["PassiveSkillGraphId"] for r in rows if r["Id"].startswith(OVERRIDE)}}


def text(found: dict) -> str:
    """One line a jewel's field, a socket, the overrides: a patch's change reads in the diff."""
    def line(value) -> str:
        return json.dumps(value, ensure_ascii=False)

    jewels = ",\n  ".join(f'"{v}": {{' + ",\n   ".join(f'"{k}": {line(x)}' for k, x in j.items()) + "}"
                          for v, j in found["jewels"].items())
    sockets = ",\n  ".join(f'"{k}": {line(s)}' for k, s in found["sockets"].items())
    head = f'"source": {line(found["source"])}, "build": {found["build"]}, "radius": {line(found["radius"])}'
    return (f'{{{head},\n "jewels": {{\n  {jewels}}},\n "sockets": {{\n  {sockets}}},\n '
            f'"overrides": {line(found["overrides"])}}}\n')


def main(argv: list[str]) -> None:
    out, found = Path(argv[1]) if len(argv) > 1 else OUT, build(Path(argv[0]).resolve())
    shown = text(found)
    if json.loads(shown) != json.loads(json.dumps(found)):
        raise SystemExit("the file's text doesn't read back as the data")
    out.write_text(shown, encoding="utf-8")
    print(f"wrote {out}: build {found['build']}, radius {found['radius']:g}, {len(found['sockets'])} sockets, "
          f"{sum(len(s['notables']) for s in found['sockets'].values())} socket notables, "
          f"{len(found['overrides'])} overrides")


if __name__ == "__main__":
    main(sys.argv[1:])
