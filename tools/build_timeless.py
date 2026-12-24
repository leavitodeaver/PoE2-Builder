"""Builds builder/data/timeless.json from the game's exported timeless tables (TIMELESS1).

python tools/build_timeless.py --made <export folder>   (PATCH101: only the Historic rows a patch changed against
                                                    timeless10.json, into <export folder>/made/timeless10.json: they count
                                                    from the moment that build is live, builder/live_build.with_changes)
python tools/build_timeless.py [tables folder]    (default: the newest data/timeless-*/tables or data/game-*/tables
                                                    holding AlternatePassiveSkills.json)

What a Timeless jewel does to each conquered passive, for the two PoE2 jewels (AlternateTreeVersions 6 Kalguuran =
Heroic Tragedy, 7 Abyss = Undying Hate; the other five versions are PoE1 jewels with no PoE2 item):
- keystones by ConquerorIndex (the jewel's conqueror name; Mods local_unique_jewel_alternate_tree_keystone);
- the notables a conquered notable can become, with their spawn weights and fixed stat values (min = max in every
  row, checked here: a row with min < max stops the build, since a rolled value would need the seed draw too);
- the small-passive replacement and the attribute-passive addition;
- Undying Hate's desecrated Historic mods (AlternateTreeExtraAdditionsFromJewelStats, ...PassiveOverridesFromJewelStats).
Each entry carries PoB's legion node id (Data/TimelessJewelData/LegionPassives.lua uses the game's Ids), and the build
checks PoB's stat values against the game's: a mismatch stops it (the game decides; fix the bridge's lines first).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "builder" / "data" / "timeless.json"
DESCRIPTIONS = "files/data/statdescriptions/stat_descriptions.csd"  # under a data/game-*/ export
LEGION = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "TimelessJewelData" / "LegionPassives.lua"
JEWELS = {6: ("Heroic Tragedy", "kalguur", "UniqueJewelAlternateTreeInRadiusKalguur"),
          7: ("Undying Hate", "abyss", "UniqueJewelAlternateTreeInRadiusAbyssal")}
SMALL_ATTRIBUTE, SMALL_NORMAL, NOTABLE, KEYSTONE = 1, 2, 3, 4


def tables_folder(arg: str | None) -> Path:
    if arg:
        return Path(arg)
    for pattern in ("timeless-*", "game-*"):
        found = sorted(p for p in (ROOT / "data").glob(f"{pattern}/tables") if (p / "AlternatePassiveSkills.json").exists())
        if found:
            return found[-1]
    raise SystemExit("no exported AlternatePassiveSkills.json under data/ (python -m builder.data.gamefiles)")


def descriptions_file(folder: Path) -> Path | None:
    """The game's stat_descriptions.csd: beside the tables (data/game-*/files) or the newest game export's."""
    for root in [folder.parent] + sorted((ROOT / "data").glob("game-*"), reverse=True):
        path = root / DESCRIPTIONS
        if path.exists():
            return path
    return None


def describe(text: str, stat: str, value: float) -> str | None:
    """The game's English line for one stat at one value (stat_descriptions.csd; a single-stat description only):
    the first variant whose range holds the value, "{0}" / "{0:+d}" filled, "negate" / "divide_by_one_hundred" /
    "per_minute_to_per_second" applied, "[Key|Shown]" read as Shown. None when the stat has no such description."""
    block = re.search(r"description\s*\n\s*1 " + re.escape(stat) + r"\s*\n\s*\d+\s*\n(.*?)(?:\n\s*lang|\ndescription|\Z)",
                      text, re.S)
    if not block:
        return None
    for line in block.group(1).splitlines():
        found = re.match(r'\s*(\S+)\s+"([^"]*)"(.*)$', line)
        if not found:
            continue
        span, shown, handlers = found.groups()
        low, _, high = span.partition("|")
        high = high or low
        if (low != "#" and value < float(low)) or (high != "#" and value > float(high)):
            continue
        number = -value if "negate" in handlers else value
        if "divide_by_one_hundred" in handlers:
            number /= 100
        if "per_minute_to_per_second" in handlers:
            number /= 60
        number = int(number) if float(number).is_integer() else round(number, 2)
        shown = re.sub(r"\{0?:\+d\}", f"{number:+}", shown)
        shown = re.sub(r"\{0?\}", str(number), shown)
        return re.sub(r"\[(?:[^|\]]*\|)?([^\]]*)\]", r"\1", shown)
    return None


def pob_values() -> dict[str, dict[str, tuple[float, float]]]:
    """PoB's legion node id -> {stat: (min, max)} (read from LegionPassives.lua's text; MIT)."""
    text = LEGION.read_text(encoding="utf-8")
    out: dict[str, dict[str, tuple[float, float]]] = {}
    for block in re.split(r'\n\t\t\{\n', text):
        ident = re.search(r'\["id"\] = "([^"]+)"', block)
        if not ident:
            continue
        stats = {}
        for name, body in re.findall(r'\["([^"]+)"\] = \{\n((?:\t{5}\[.*\n)+)\t{4}\}', block):
            low = re.search(r'\["min"\] = (-?[\d.]+)', body)
            high = re.search(r'\["max"\] = (-?[\d.]+)', body)
            if low and high:
                stats[name] = (float(low.group(1)), float(high.group(1)))
        out[ident.group(1)] = stats
    return out


def build(folder: Path) -> dict:
    load = lambda name: json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
    stats = [s["Id"] for s in load("Stats")]
    versions = load("AlternateTreeVersions")
    skills = load("AlternatePassiveSkills")
    additions = load("AlternatePassiveAdditions")
    mods = {m["Id"]: m for m in load("Mods")}
    passives = load("PassiveSkills")
    pob = pob_values()
    problems: list[str] = []

    def values(row: dict, count: int) -> dict[str, float]:
        out = {}
        for i, stat in enumerate(row["Stats"][:count]):
            low, high = row[f"Stat{i + 1}"]
            if low != high:
                problems.append(f"{row['Id']}: {stats[stat]} rolls {low}-{high} (a seed-rolled value: not modelled)")
            out[stats[stat]] = low
        return out

    def check(row_id: str, game: dict[str, float]) -> None:
        mine = pob.get(row_id)
        if mine is None:
            problems.append(f"{row_id}: not in PoB's LegionPassives")
            return
        for stat, value in game.items():
            # PoB stores the shown number: per-minute stats per second, permyriad as %, "reduced" as a positive value
            shown = abs(value / 60 if "per_minute" in stat else value / 100 if "permyriad" in stat else value)
            if stat not in mine or mine[stat] != (shown, shown):
                problems.append(f"{row_id}: {stat} game {value}, PoB {mine.get(stat)}")

    out: dict = {"source": f"game tables {folder.parent.name} (TIMELESS1; tools/build_timeless.py)", "jewels": {}}
    for version, (name, conqueror, mod_id) in JEWELS.items():
        tree = versions[version]
        mod = mods[mod_id]
        seed = mod["Stat2Value"]
        rows = [r for r in skills if r["AlternateTreeVersion"] == version]
        entry = {
            "name": name, "conqueror": conqueror, "version": version, "seed": seed,
            "small_attribute_replaced": tree["SmallAttributeReplaced"],
            "small_normal_replaced": tree["SmallNormalPassiveReplaced"],
            "notable_replacement_weight": tree["NotableReplacementSpawnWeight"],
            "additions": {"small_attribute": tree["SmallAttributePassiveSkillAdditions"],
                          "small_normal": tree["SmallNormalPassiveSkillAdditions"],
                          "notable": tree["NotableAdditions"]},
            "keystones": {}, "notables": [], "small": [], "attribute_additions": [],
        }
        for r in rows:
            row_stats = values(r, 6)
            if KEYSTONE in r["PassiveType"]:
                entry["keystones"][str(r["ConquerorIndex"])] = {"id": r["Id"], "name": r["Name"]}
            elif NOTABLE in r["PassiveType"]:
                entry["notables"].append({"id": r["Id"], "name": r["Name"], "weight": r["SpawnWeight"],
                                          "stats": row_stats})
                check(r["Id"], row_stats)
            elif SMALL_NORMAL in r["PassiveType"] or SMALL_ATTRIBUTE in r["PassiveType"]:
                entry["small"].append({"id": r["Id"], "name": r["Name"], "weight": r["SpawnWeight"],
                                       "types": r["PassiveType"], "stats": row_stats})
                check(r["Id"], row_stats)
        for r in additions:
            if r["AlternateTreeVersion"] == version:
                entry["attribute_additions" if r["PassiveType"] == [SMALL_ATTRIBUTE] else "small"].append(
                    {"id": r["Id"], "weight": r["SpawnWeight"], "types": r["PassiveType"], "stats": values(r, 3)})
        out["jewels"][str(version)] = entry
    out["historic_additions"] = [
        {"jewel_stat": stats[r["Id"]], "stat": stats[r["Stat"]], "node_type": {1: "attribute", 2: "small"}[r["NodeType"]],
         "version": r["JewelType"]}
        for r in load("AlternateTreeExtraAdditionsFromJewelStats")]
    # (TIMELESS2, A42-3) An override notable ("One Conquered Notable Passive Skill becomes <X>") is a PassiveSkills row
    # PoB has no data for: its stats and the game's English lines go in, so the bridge can parse them with PoB's own
    # ModParser (a line PoB can't parse is listed, never guessed)
    csd = descriptions_file(folder)
    raw = csd.read_bytes() if csd else b""
    text = raw.decode("utf-16-le") if raw[1:2] == bytes(1) else raw.decode("utf-8-sig")
    if not csd:
        problems.append("no stat_descriptions.csd: the Historic overrides' lines can't be written")
    out["historic_overrides"] = []
    for r in load("AlternateTreeExtraPassiveOverridesFromJewelStats"):
        passive = passives[r["PassiveSkill"]]
        row_stats = {stats[s]: passive[f"Stat{i + 1}Value"] for i, s in enumerate(passive["Stats"])}
        lines = []
        for stat, value in row_stats.items():
            line = describe(text, stat, value)
            if line is None and csd:
                problems.append(f"{passive['Id']}: no English line for {stat}")
            lines.append(line)
        out["historic_overrides"].append({"id": r["Id"], "passive": passive["Id"], "name": passive["Name"],
                                          "stats": row_stats, "lines": lines})
    if problems:
        raise SystemExit("timeless data problems (nothing written):\n  " + "\n  ".join(problems))
    return out


def changed(data: dict, saved: dict, build_id: int) -> dict:
    """(PATCH101) The made/timeless10.json of an export: the Historic rows that differ from the committed table. A change
    in the jewels' own tables isn't a list of rows: it stops here (refresh the committed file instead)."""
    if json.loads(json.dumps(data["jewels"])) != saved["jewels"]:
        raise SystemExit("the jewels' own tables changed: refresh builder/data/timeless10.json with this tool")
    rows = {}
    for field, key in (("historic_additions", "jewel_stat"), ("historic_overrides", "id")):
        was, now = ({r[key]: r for r in d[field]} for d in (saved, json.loads(json.dumps(data))))
        rows[field] = {"key": key, "set": [r for i, r in now.items() if was.get(i) != r], "gone": sorted(set(was) - set(now))}
    return {"build": build_id, "made_by": "tools/build_timeless.py --made", "rows": rows}


def made(folder: Path) -> None:
    told = changed(build(folder / "tables"), json.loads((OUT.parent / "timeless10.json").read_text(encoding="utf-8")),
                   int(folder.name.rsplit("-", 1)[-1]))
    (folder / "made").mkdir(exist_ok=True)
    (folder / "made" / "timeless10.json").write_text(json.dumps(told, indent=1) + "\n", encoding="utf-8")
    for field, part in told["rows"].items():
        print(field, "set", [r[part["key"]] for r in part["set"]], "gone", part["gone"])


def main(argv: list[str]) -> None:
    """argv: [tables folder] [output file] (MECHR24: the 1.0 file is builder/data/timeless10.json from the 1.0 export's
    tables; the 0.5 file stays timeless.json; builder.search.timeless.data_file() picks by rules10.on())."""
    if argv[:1] == ["--made"]:
        return made(Path(argv[1]))
    out_file = Path(argv[1]) if len(argv) > 1 else OUT
    data = build(tables_folder(argv[0] if argv else None))
    # Real outcomes read from the game (a character's skill_overrides) are kept across rebuilds: the tables can't give them
    data["observed"] = json.loads(out_file.read_text(encoding="utf-8")).get("observed", []) if out_file.exists() else []
    out_file.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    counts = {v["name"]: len(v["notables"]) for v in data["jewels"].values()}
    print(f"wrote {out_file}: notables {counts}, {len(data['historic_additions'])} Historic additions, "
          f"{len(data['historic_overrides'])} Historic overrides; PoB's legion values agree with the game's")


if __name__ == "__main__":
    main(sys.argv[1:])
