"""Game data exported from the pinned PoB, plus helpers to read it.

`dump()` boots an engine and writes one JSON file per part under data/pob-<commit>/; `GameData`
loads those files lazily. Nothing is parsed out of PoB's Lua sources; the data comes from PoB's
own loaded tables, so a PoB upgrade only needs a new dump.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from functools import cache, cached_property
from pathlib import Path
from typing import Any

from builder import ENGINE_DIR, ROOT

PARTS = ["gems", "tree", "bases", "uniques", "mods", "runes"]
DATA_ROOT = ROOT / "data"

WEAPON_TYPES = {
    "Bow", "Claw", "Crossbow", "Dagger", "Flail", "One Hand Axe", "One Hand Mace", "One Hand Sword",
    "Sceptre", "Spear", "Staff", "Talisman", "Two Hand Axe", "Two Hand Mace", "Two Hand Sword", "Wand",
    "TrapTool",  # (GAP2 G2-05) 1.0's two-handed Trap weapon (1.0.0 line 84; PoB's type name, game_rules.yaml rules_1_0)
}
OFFHAND_TYPES = {"Shield", "Focus", "Quiver"}


TREE_VARIABLE = "POE2_TREE"
TREE_SWITCH_10 = ("1.0", "1_0", "1")  # (GGG2; AUDIT76 A67-124) the ONE accepted set, for the page, the search and the bridge


def tree_asked() -> str:
    """What POE2_TREE says: "live" (unset or empty), "1.0" ("1.0", "1_0" or "1", spaces ignored), else "0.5" (anything else:
    PoB's own 0_5 tree; written POE2_TREE=0.5)."""
    raw = os.environ.get(TREE_VARIABLE, "").strip()
    return "live" if not raw else "1.0" if raw in TREE_SWITCH_10 else "0.5"


def tree_switch() -> str | None:
    """(GGG2; AUDIT76 A67-124) The ONE reader of POE2_TREE, shared by the page (tree_file_override), the search's PoB
    switch (builder/pob/tree10.wanted; the bridge's BRIDGE_TREE10_WANTED reads tree_asked()) and the recorded answers' tag
    (builder/pob/replay.rules_tag): "1.0" for the 1.0 tree, else None (PoB's own 0_5 tree).
    (MISSING13, U255) UNSET IS THE LIVE TREE, as "PoE2 Builder.bat" and start.sh set it: before, unset was PoB's old 0_5
    beside the live game's data, so our own searches and test runs stood on another tree than THE USER's (U216, Hollow Palm,
    went unseen that way). Whoever needs the old tree says POE2_TREE=0.5. Under the 0.5 rules (POE2_RULES=0.5) an unset
    switch is the 0_5 tree: the 1_0 tree needs the 1.0 rules, and only an asked-for 1.0 is refused there
    (search_tree_refusal)."""
    asked = tree_asked()
    if asked == "live":
        from builder import rules10

        return "1.0" if rules10.on() else None
    return "1.0" if asked == "1.0" else None


def tree_file_override() -> Path | None:
    """(TREE10UI) The tree file the PAGE draws: POE2_TREE_FILE's, or the converted 1.0 tree (builder/data/tree10.py, with
    GGG's art) when tree_switch() asks for 1.0; None: PoB's dump. (GGG2) The search plans on PoB's own 1_0 dump instead
    (GameData.tree) when PoB can build on 1_0; else this tree is look-only (search_tree_refusal)."""
    if os.environ.get("POE2_TREE_FILE"):
        return Path(os.environ["POE2_TREE_FILE"])
    if tree_switch():
        from builder.data.tree10 import SOURCE_COMMIT
        from builder.pob import tree10

        # (REL11) the live build's own tree (an interim one after a patch) where it was converted for the page too
        path = DATA_ROOT / f"tree-1_0-{tree10.source_10()}" / "tree.json"
        if not path.exists():
            path = DATA_ROOT / f"tree-1_0-{SOURCE_COMMIT[:7]}" / "tree.json"
        if not path.exists():
            raise FileNotFoundError(f"no 1.0 tree at {path}; run `python -m builder.data.tree10 <GGG data.json>`")
        return path
    return None


TREE_PREVIEW_REFUSAL = ("This server shows GGG's 1.0.0 preview tree, but the search can't run on it here: {why}. "
                        "Use the tree here to look and mark passives only.")


def search_tree_refusal() -> str | None:
    """(GGG2; AUDIT75 A67-121) Why no search may start on this process's tree, or None. EVERY search entry asks (the web's
    start / continue / steer, builder/search/run.Run: the CLI, the queue and the gate scripts): a tree the switch names
    that PoB can't build on would plan PoB 0_5 on 1.0 node ids silently.
    - POE2_TREE_FILE: a tree from a file is look-only (PoB never loads it);
    - POE2_TREE asks for 1.0 (or is unset, under the 1.0 rules) and PoB isn't on 1_0 (builder/pob/tree10.active(): the 1.0
      rules off, or no 1_0 tree to load: GGG's export missing from data/ggg-tree, or POE2_TREE10_DIR=off)."""
    if os.environ.get("POE2_TREE_FILE"):
        return TREE_PREVIEW_REFUSAL.format(why="POE2_TREE_FILE names a tree file PoB doesn't load")
    if tree_switch():
        from builder import rules10
        from builder.pob import tree10

        if not rules10.on():
            return TREE_PREVIEW_REFUSAL.format(why="the 1.0 tree needs the 1.0 rules (POE2_RULES is 0.5)")
        if not tree10.active():
            return TREE_PREVIEW_REFUSAL.format(why="PoB has no 1_0 tree to load (GGG's 1.0 export isn't in data/ggg-tree, "
                                               "or POE2_TREE10_DIR is off)")
    return None


def tool_uniques() -> list[dict]:
    """The uniques the tool adds where PoB's list has none (builder/data/tool_uniques.json, with their sources)"""
    from builder import live_build

    table = json.loads(Path(__file__).with_name("tool_uniques.json").read_text(encoding="utf-8"))
    return live_build.with_changes("tool_uniques.json", table)["uniques"]


def tool_uniques_for_rules() -> list[dict]:
    """(COV75, R10) tool_uniques() with each entry's 1.0 text under the 1.0 rules (builder/rules10.on()): an entry with
    "raw_1_0" offers that text in place of "raw" (a unique 1.0 reworked for new drops, existing items unaffected:
    Nebuloch, 1.0.0 line 286-288; a NEW league's character can find only the new text, memory league-obtainable-only),
    so the search, prices and the audit see the 1.0 item. POE2_RULES=0.5 keeps "raw" (0.5 builds, regression tests).
    An entry with "only_1_0" (a NEW 1.0 unique from its poe2db 1.0 card, PROVISIONAL) is left out under the 0.5 rules.
    An imported item keeps its own text either way (its legacy lines still read by their models).
    From PoB's 1.0 data on, an entry marked "retire_with_overlay" (PoB's own export carries its text: Rondel of
    Fragility) is left out while the overlay is the data in use (builder.pob.data10.active(); PBEXPORT6)."""
    from builder import rules10
    from builder.pob import data10

    rows = tool_uniques()
    if data10.active():
        rows = [row for row in rows if not row.get("retire_with_overlay")]
    if not rules10.on():  # ("only_1_0": a NEW 1.0 unique, 1.0.0 lines 125-189: not in 0.5)
        return [row for row in rows if not row.get("only_1_0")]
    return [_jewel_sockets_10(_base_names_10({**row, "raw": row["raw_1_0"]} if row.get("raw_1_0") else row)) for row in rows]


# (FIX5, U700; RCK1's find of 31 Dec 2026, an UNDERCOUNT: two jewels and two "per Ruby / Sapphire / Emerald / Diamond
# Socketed" lines) The jewel sockets of a "Bejewelled" base, where they aren't one. BaseItemTypes' unnamed field
# _unnamed34 is their count (MEDIUM-HIGH; checked: 27643583, all 5,957 rows: it is 0 on 5,953 and set on exactly the four
# rows that have the Bejewelled implicit, 1851: Twilight and Ornate Longsword 1, the Bejewelled Montante and Primordial
# Blade 3; second source for the 1: five of five live Oro's Sacrifice on the Twilight Longsword show one socket, trade
# 16 Dec; for the 3 none: nobody has the sword yet, context.WAITING_UNIQUES_10). The dropped Montante is another row, with
# no such implicit. POE2_BASE_JEWEL_SOCKETS=0: one for every base, as before.
JEWEL_SOCKETS_10 = {"Primordial Blade": 3} if os.environ.get("POE2_BASE_JEWEL_SOCKETS", "1") != "0" else {}


def _jewel_sockets_10(row: dict) -> dict:
    """(U700) A tool unique's "Sockets: J" line with as many J as its base has jewel sockets."""
    if (count := JEWEL_SOCKETS_10.get(row.get("base") or "")) is None:
        return row
    lines = [("Sockets: " + " ".join("J" * count)) if line.strip() == "Sockets: J" else line
             for line in (row.get("raw") or "").split("\n")]
    return {**row, "raw": "\n".join(lines)}


def _base_names_10(row: dict) -> dict:
    """(GAP4) A tool unique's base as the active PoB data names it (renames10.base_name_10: 1.0's name over PoB's 1.0
    data, Steeltoe Boots -> Studded Boots): its "base", "key" and the base line of its "raw" text."""
    from builder import renames10

    old = row.get("base") or ""
    new = renames10.base_name_10(old)
    if new == old:
        return row
    lines = (row.get("raw") or "").split("\n")
    lines = [new if k < 4 and line == old else line for k, line in enumerate(lines)]  # (Rarity, name, base)
    # (ITEMS18) and PoB's base-variant lines ("{base:1}Armoured Cap", "{base:2}Runemastered Armoured Cap": Alpha's
    # Howl), which pick the base PoB loads: the old name has no base in 1.0's data (live: Plumed Cap, 57 listings)
    def variant_base(line: str) -> str:
        if not line.startswith("{base:"):
            return line
        tags, _, name = line.rpartition("}")
        return f"{tags}}}{renames10.base_name_10(name)}"

    lines = [variant_base(line) for line in lines]
    key = row.get("key") or ""
    return {**row, "base": new, "raw": "\n".join(lines),
            "key": key[: -len(old)] + new if key.endswith(old) else key}


@cache
def new_1_0_uniques() -> frozenset[str]:
    """(ITEMS2) The names of tool_uniques.json's NEW 1.0 uniques ("only_1_0"): no market yet, so priced as the preview's
    new uniques are (builder/preview unique_price: unpriced, offered only with no divine cap or in SSF)."""
    return frozenset(row["name"] for row in tool_uniques() if row.get("only_1_0"))


def tool_gems() -> list[dict]:
    """The skills the tool adds where PoB's gem dump has none (builder/data/tool_gems.json, with their sources: Untether)"""
    return json.loads(Path(__file__).with_name("tool_gems.json").read_text(encoding="utf-8"))["gems"]


def pin() -> dict:
    return json.loads((ENGINE_DIR / "pob-pin.json").read_text(encoding="utf-8"))


def data_dir() -> Path:
    """data/pob-<commit>/; (PBEXPORT1) with PoB data regenerated from the 1.0 files active (builder/pob/data10.py),
    data/pob-<commit>-d10-<stamp>/, so that dump never overwrites, or is read as, the dump of PoB's own data."""
    from builder.pob import data10

    return DATA_ROOT / f"pob-{pin()['commit'][:10]}{data10.dump_suffix()}"


def dump(target: Path | None = None) -> Path:
    """Export every part from a fresh engine (run in a worker process: engines change the cwd)."""
    from builder.pob.pool import EnginePool

    target = target or data_dir()
    target.mkdir(parents=True, exist_ok=True)
    counts = {}
    # (GGG2; AUDIT76 A67-124) this folder is the one every 0.5 run reads: its tree, gaps and coverage are PoB's own 0_5
    # whatever POE2_TREE says (the 1_0 tree is dump_tree10's, in its own file); the engines inherit the env at start
    held = os.environ.get(TREE_VARIABLE)
    os.environ[TREE_VARIABLE] = "0.5"  # (U255: unset is the live tree)
    try:
        with EnginePool(1) as pool:
            counts = _dump_parts(target, pool)
    finally:
        if held is None:
            os.environ.pop(TREE_VARIABLE, None)
        else:
            os.environ[TREE_VARIABLE] = held
    manifest = {
        "pob": pin(),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "counts": counts,
    }
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return target


def _dump_parts(target: Path, pool) -> dict:
    counts = {}
    for part in PARTS:
        started = time.perf_counter()
        payload = pool.broadcast("dumpData", part=part)[0]
        (target / f"{part}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        counts[part] = {key: len(value) for key, value in payload.items() if isinstance(value, (list, dict))}
        print(f"{part}: {counts[part]} in {time.perf_counter() - started:.1f}s", flush=True)
    pool.broadcast("newBuild")
    gaps = pool.broadcast("auditUnsupported")[0]
    (target / "gaps.json").write_text(json.dumps(gaps, ensure_ascii=False), encoding="utf-8")
    counts["gaps"] = {key: len(value) for key, value in gaps.items()}
    print(f"gaps: {counts['gaps']} lines PoB can't calculate", flush=True)
    counts["coverage"] = dump_coverage(target, pool)
    return counts


TREE10_GAPS = "passiveGaps"  # (GGG1 3c) the 1_0 dump's key for its unread passive lines (dump_tree10)


GRANTS_SKILL_LINE = re.compile(r"^Grants Skill: (.+)$")


def name_same_named_options(tree: dict) -> dict:
    """(GGG3, BUILDTEST7 F1) Give each option of a choose-one node a name of its own where GGG's data names two or more
    options of ONE parent the same. On the 1.0.0 preview that's Infiltrator's 'Target: Cadigan's Forge' (15622): its four
    options are all named "Target: Cadigan's Forge" and differ only in their "Grants Skill:" line, so a request naming
    one required / banned all four. Each such option becomes "<name> (<granted skill>)" (else "(<first line>)", else
    "(node <id>)"), e.g. "Target: Cadigan's Forge (Leylines)", with PoB's own name kept as `pobName`. The tree is read
    by the request check (passive_names), the search (node names) and the page (page_tree takes the search's names), so
    all three know the same names. Other trees pass through unchanged (0.5 has no such set; checked: every
    isMultipleChoice parent of the 0_5 and 1_0 dumps, scratch/ggg1/scripts/ggg3_choice.py). Changes `tree` in place."""
    nodes = {n["id"]: n for n in tree.get("nodes") or []}
    for parent in nodes.values():
        if not parent.get("isMultipleChoice"):
            continue
        options = [nodes[j] for j in parent.get("linked") or [] if nodes.get(j, {}).get("isMultipleChoiceOption")]
        by_name: dict[str, list[dict]] = {}
        for option in options:
            by_name.setdefault(option.get("name") or "", []).append(option)
        for name, same in by_name.items():
            if len(same) < 2 or not name:
                continue
            for option in same:
                lines = option.get("stats") or []
                skill = next((m.group(1).strip() for line in lines if (m := GRANTS_SKILL_LINE.match(line))), None)
                label = skill or (lines[0] if lines else "node " + str(option["id"]))
                option["pobName"] = name
                option["name"] = f"{name} ({label})"
    return tree


def tree10_file(stamp: str) -> str:
    """(GGG1) PoB's tree 1_0 dumped beside the 0_5 dump's tree.json (data/pob-<commit>/), one file per 1_0 tree (its
    stamp: data/ is shared by every worktree, each may hold another converter's tree)"""
    return f"tree-1_0-{stamp}.json"


def dump_tree10(target: Path | None = None) -> Path:
    """(GGG1) PoB's tree 1_0 (builder/pob/tree10.py: GGG's 1.0 export as a PoB tree) as the search sees it: the bridge's
    "tree" part from an engine booted with POE2_TREE=1.0 and the 1.0 rules (a new build on 1_0), so its node ids are the
    ones PoB 1_0 allocates. Written to <dump>/tree-1_0-<stamp>.json with the tree's stamp (tree10.stamp()); the other parts
    (gems, bases, uniques, mods, runes) don't depend on the tree and stay shared."""
    import os

    from builder.pob import tree10
    from builder.pob.pool import EnginePool

    target = target or data_dir()
    target.mkdir(parents=True, exist_ok=True)
    if tree10.ensure() is None:
        raise FileNotFoundError("no PoB 1_0 tree to dump: GGG's 1.0 export isn't in data/ggg-tree (builder/pob/tree10.py)")
    old = {k: os.environ.get(k) for k in ("POE2_TREE", "POE2_RULES")}
    os.environ.update({"POE2_TREE": "1.0", "POE2_RULES": "1.0"})  # (spawned workers inherit them at start)
    try:
        with EnginePool(1) as pool:
            pool.broadcast("newBuild")
            payload = pool.broadcast("dumpData", part="tree")[0]
            # (GGG1 3c) the passive lines PoB 1_0 can't read, from the LOADED 1_0 tree (bridge auditUnsupported reads the
            # build's tree): the search's ledger corrections for tree lines (context.passive_corrections) come from here on
            # 1_0, not from the 0_5 gaps.json (new 1.0 nodes aren't in it, changed nodes carry 0.5 text there)
            payload[TREE10_GAPS] = pool.broadcast("auditUnsupported")[0]["passives"]
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    if payload.get("treeVersion") != "1_0":
        raise RuntimeError(f"the engine's new build was on tree {payload.get('treeVersion')!r}, not 1_0")
    payload["tree10Stamp"] = tree10.stamp()
    out = target / tree10_file(payload["tree10Stamp"])
    tmp = out.with_suffix(f".{os.getpid()}.tmp")  # (two workers dumping at once: AUDIT76 nit)
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, out)
    return out


def dump_coverage(target: Path | None = None, pool=None) -> dict:
    """PoB's side of the coverage audit (bridge `auditCoverage`, builder/ledger/coverage.py): every
    affix and rune line through the parser, every gem stat against its stat map, and the modifier
    names each parsed line produces. One engine, about a minute."""
    from builder.pob.pool import EnginePool

    target = target or data_dir()
    if pool is None:
        with EnginePool(1) as own:
            return dump_coverage(target, own)
    pool.broadcast("newBuild")
    payload = pool.broadcast("auditCoverage")[0]
    # Unique lines of variants the item's own parse doesn't select (Megalomaniac's notables, Grip of Kulemak's
    # Abyssal lines ...), through the same parser; old "Pre 0.x" variants are left out
    missing = unique_variant_lines(target, payload)
    results = pool.broadcast("auditLines", lines=[m["line"] for m in missing])[0]["results"] if missing else []
    payload["unique_variants"] = [{**m, **r} for m, r in zip(missing, results)]
    # base items' implicit lines (bases.json), through the same parser
    bases = json.loads((target / "bases.json").read_text(encoding="utf-8"))["bases"]
    implicits = [{"base": b["name"], "line": line} for b in bases if not b.get("hidden")
                 for line in (b.get("implicit") or "").splitlines() if line.strip()]
    # A variant base's line (Lament Amulet's "{variant:3}Grants Skill: ... Arctic Armour") is parsed untagged, as
    # the search writes it (context.implicit_variant: one variant, untagged); the record keeps the tagged text
    untagged = [re.sub(r"^\{variant:[\d,]+\}", "", i["line"]) for i in implicits]
    parsed = pool.broadcast("auditLines", lines=untagged)[0]["results"] if implicits else []
    payload["base_implicits"] = [{**i, **r, "line": i["line"]} for i, r in zip(implicits, parsed)]
    # audit item (e): each active skill alone on a plain character
    payload["skill_sweep"] = pool.broadcast("auditSkills")[0]["skills"]
    (target / "coverage.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    counts = {key: len(value) for key, value in payload.items()}
    print(f"coverage: {counts}", flush=True)
    return counts


def unique_variant_lines(target: Path, payload: dict) -> list[dict]:
    """Every current-variant line of every unique (uniques.json) that the audit's item parse didn't see."""
    import re

    seen: dict[str, set[str]] = {}
    for line in payload.get("uniques", []):
        seen.setdefault(line["unique"], set()).add(line["line"])
    gaps = json.loads((target / "gaps.json").read_text(encoding="utf-8")) if (target / "gaps.json").exists() else {}
    for line in gaps.get("uniques", []):
        seen.setdefault(line["unique"], set()).add(line["line"])
    found = []
    for item in json.loads((target / "uniques.json").read_text(encoding="utf-8"))["uniques"]:
        lines = item["raw"].splitlines()
        variants = [line[9:] for line in lines if line.startswith("Variant: ")]
        start = next((i + 1 for i, line in enumerate(lines) if line.startswith("Implicits:")), None)
        if start is None:  # (flasks and charms: no Implicits line; the lines start after the header)
            header = re.compile(r"^(Rarity|Variant|Selected Variant|Base Variant|Selected Base Variant|Requires|League|Source|"
                                r"Quality|Sockets|LevelReq|Radius|Limited|Item Level)\b|^\{base:")
            start = max([i + 1 for i, line in enumerate(lines) if header.search(line)] + [2])
        for raw in lines[start:]:
            m = re.match(r"^((?:\{[^}]*\})*)(.*)$", raw)
            text = m.group(2).strip()
            tag = re.search(r"\{variant:([\d,]+)\}", m.group(1))
            names = [variants[int(v) - 1] if 0 < int(v) <= len(variants) else "?" for v in tag.group(1).split(",")] if tag else []
            if not text or (names and all(n.startswith("Pre ") for n in names)) or text in seen.get(item["name"], ()):
                continue
            found.append({"unique": item["name"], "line": text, "variants": names})
    return found


class GameData:
    """Read-only view of a data dump. Parts load on first use."""

    def __init__(self, directory: Path | None = None) -> None:
        self.dir = directory or data_dir()
        if not (self.dir / "manifest.json").exists():
            raise FileNotFoundError(f"no game data at {self.dir}; run `uv run python -m builder.data dump`")

    def _part(self, name: str) -> Any:
        return json.loads((self.dir / f"{name}.json").read_text(encoding="utf-8"))

    @cached_property
    def manifest(self) -> dict:
        return self._part("manifest")

    @cached_property
    def gems(self) -> list[dict]:
        """PoB's gems, then the skills the bridge adds that PoB's dump lacks (tool_gems.json: Untether, COV35), each only
        while PoB has no gem of that name (MECHB33: lookups by name or skill id missed Untether). (GEMR38, FIXUP10 (4), a
        wrong offer) nor of that skill id: 1.0 renamed Empowered Sparks II to Polar Sparks with the same grantedEffectId
        (SupportEmpoweredSparksPlayerTwo, the 27491293 overlay's Gems.lua), so the 0.5 stand-in stayed beside it and
        gems_by_skill_id kept the stand-in."""
        gems = list(self._part("gems")["gems"])
        names = {g["name"] for g in gems}
        ids = {g.get("grantedEffectId") for g in gems} - {None}
        gems += [{k: v for k, v in extra.items() if k != "sources"} for extra in tool_gems()
                 if extra["name"] not in names and extra.get("grantedEffectId") not in ids]
        return gems

    @cached_property
    def tree(self) -> dict:
        """PoB's tree, as the SEARCH plans on it. (GGG1) With tree 1_0 active (builder/pob/tree10.active(): the 1.0 rules,
        and POE2_TREE unset or 1.0) PoB's 1_0 dump (tree-1_0-<stamp>.json, dumped on first need for each 1_0 tree), so the
        search's ids are the ones its engines' builds have. (TREE10UI; GGG2) Else a tree file the switch names
        (tree_file_override(): POE2_TREE_FILE, or the page's converted 1.0 tree when POE2_TREE asks for 1.0 but PoB can't
        build on 1_0): look-only, every search entry refuses (search_tree_refusal()). Else the 0_5 dump."""
        from builder.data.tree10 import relabelled
        from builder.pob import tree10

        if tree10.active() and not os.environ.get("POE2_TREE_FILE"):
            path = self.dir / tree10_file(tree10.stamp())
            tree = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
            if tree is None or tree.get("tree10Stamp") != tree10.stamp() or TREE10_GAPS not in tree:
                dump_tree10(self.dir)
                tree = json.loads(path.read_text(encoding="utf-8"))
            return name_same_named_options(tree)
        alt = tree_file_override()
        if alt is not None:
            return relabelled(json.loads(alt.read_text(encoding="utf-8")))
        return name_same_named_options(self._part("tree"))

    @cached_property
    def page_tree(self) -> dict:
        """(GGG2) The tree the PAGE draws (/api/tree, the art): the switch's tree file (tree_file_override(): TREE10UI's
        converted 1.0 tree with GGG's art, arcs, markup and off-tree flags) when there is one, else the search's tree.
        When the search plans on PoB's 1_0 dump (self.tree), each node the two share by id is NAMED as the search names it
        (54 of 5,469 differ on the 1.0.0 preview: TREE10UI's choice options read "Bannerlord: Karui Standard" where PoB
        reads "Bannerlord of the Karui"), so a passive the page requires or bans is one the request check and the search
        know (requests name passives); TREE10UI's label goes on as the option's description line."""
        from builder.data.tree10 import relabelled

        alt = tree_file_override()
        if alt is None:
            return self.tree
        page = relabelled(json.loads(alt.read_text(encoding="utf-8")))
        search = self.tree
        if search.get("treeVersion") == "1_0" and TREE10_GAPS in search:
            names = {n["id"]: n.get("name") for n in search["nodes"]}
            for node in page["nodes"]:
                name = names.get(node["id"])
                if name and node.get("name") != name:
                    node["pageName"] = node.get("name")
                    node["name"] = name
        return page

    @cached_property
    def gaps(self) -> dict:
        """PoB's own list of the passive and unique lines it doesn't calculate (gaps.json). (GGG1 3c) With tree 1_0 active
        the passive half is the loaded 1_0 tree's (the 1_0 dump's passiveGaps: dump_tree10), the unique half stays the
        shared one (uniques don't depend on the tree)."""
        from builder.ledger import gap_list
        from builder.pob import tree10

        gaps = gap_list(self.dir)
        if tree10.active() and TREE10_GAPS in self.tree:  # (GGG2: not a POE2_TREE_FILE tree, which is look-only)
            gaps = {**gaps, "passives": self.tree[TREE10_GAPS]}
        return gaps

    @cached_property
    def bases(self) -> list[dict]:
        # (ITEMS1; 1.0.0 line 1431) 1.0's Tower / Crest Shields, Targes and Bucklers read as type "Shield" (their class in
        # "shieldClass"), so every "Shield" check holds whatever the data calls them (builder/search/items10.py); and the
        # 1.0 weapon bases' attack speed / crit / reload (items10.BASE_OVERRIDES_10, 1.0.0 lines 1436-1487)
        from builder.pob import data10
        from builder.search.items10 import base_10

        pob10 = data10.active()  # (PBEXPORT2: the 1.0 overlay's bases are 1.0's already; asked once, not per base)
        return [base_10(b, pob10) for b in self._part("bases")["bases"]]

    @cached_property
    def uniques(self) -> list[dict]:
        """PoB's uniques, then the ones the game drops that PoB's list lacks (tool_uniques.json: The Master's Reach),
        each only while PoB has no unique of that name; and (GEM59) an entry marked "replaces" in place of PoB's copy of
        that name, whose text is out of date (Nightfall's Glacial Fortress and Soaring Midnight, Nebuloch's base, ...)."""
        from builder.search.items10 import unique_name_10, unique_10  # (ITEMS1: 1.0's delta-specified unique text changes)

        extras = tool_uniques_for_rules()
        # (ITEMS5) a tool entry naming a PoB unique in "replaces_1_0" is that unique's 1.0 item under its 1.0 name
        # (Aerisvane's Wings -> Pledge of Absolution, Kingsguard -> The Biting Gale: renames_1_0.yaml): PoB's 0.5 row
        # leaves the pool. Those entries are "only_1_0", so under the 0.5 rules nothing is replaced. Then (ITEMS5) a 1.0
        # rename that keeps the text (items10.UNIQUE_NAMES_10: Horns of Brynden, Vow of Naoma) renames PoB's row.
        gone = {extra["replaces_1_0"] for extra in extras if extra.get("replaces_1_0")}
        uniques = [unique_name_10(u) for u in self._part("uniques")["uniques"] if u["name"] not in gone]
        names = {u["name"] for u in uniques}
        newer = {extra["name"]: extra for extra in extras if extra.get("replaces")}
        uniques = [{key: newer[u["name"]][key] for key in ("base", "key", "name", "raw", "type")}
                   if u["name"] in newer else u for u in uniques]
        for extra in extras:
            if extra["name"] not in names:
                uniques.append({key: extra[key] for key in ("base", "key", "name", "raw", "type")})
        from builder.search.unique_lines10 import unique_lines_10  # (ITEMS9: the notes' grants / lines still missing)

        return [unique_lines_10(unique_10(u)) for u in uniques]

    @property
    def runes(self) -> list[dict]:
        """The augments under the rules in force NOW (A67-96: one list per rules10.on() value, so a process that switches
        POE2_RULES after a first read gets the new rules' text, limits and socket-binding, as sync_rules sends PoB)."""
        from builder import rules10
        from builder.search.items10 import rune_10  # (POBA3F: 1.0's augment limits / socket-binding, RUNE_FLAGS_10)

        by_rules = self.__dict__.setdefault("_runes_by_rules", {})
        on = rules10.on()
        if on not in by_rules:
            by_rules[on] = [rune_10(r) for r in self._part("runes")["runes"]]
        return by_rules[on]

    @cached_property
    def mods(self) -> dict[str, list[dict]]:
        return self._part("mods")["pools"]

    # Name lists used by the request form and the constraint compiler -------------------------

    @cached_property
    def active_skills(self) -> list[str]:
        return sorted({g["name"] for g in self.gems if not g["support"]})

    @cached_property
    def supports(self) -> list[str]:
        return sorted({g["name"] for g in self.gems if g["support"]})

    @cached_property
    def classes(self) -> dict[str, list[str]]:
        return {c["name"]: [a["name"] for a in c["ascendancies"]] for c in self.tree["classes"]}

    @cached_property
    def ascendancies(self) -> list[str]:
        return sorted(a for names in self.classes.values() for a in names)

    def nodes_of_type(self, node_type: str) -> list[str]:
        return sorted({n["name"] for n in self.tree["nodes"] if n["type"] == node_type and n.get("name") and not n.get("ascendancy")})

    @cached_property
    def keystones(self) -> list[str]:
        return self.nodes_of_type("Keystone")

    @cached_property
    def notables(self) -> list[str]:
        return self.nodes_of_type("Notable")

    @cached_property
    def unique_names(self) -> list[str]:
        return sorted({u["name"] for u in self.uniques})

    @cached_property
    def item_classes(self) -> list[str]:
        return sorted({b["type"] for b in self.bases if not b.get("hidden")})

    @property
    def weapon_types(self) -> list[str]:
        """The weapon classes a request / owned item / required item may name: those of PoB's visible bases, plus every
        weapon class the rules in force release (GAP2 G2-05: under 1.0 TrapTool, whose bases PoB 0.5's dump doesn't
        carry and the preview adds hidden, so 'weapon_type: TrapTool' was refused as unknown, an owned trap refused and
        a required trap unique not taken as a hand item; 1.0.0 line 84). Not cached: the rules can switch (POE2_RULES)."""
        from builder.data.rules import rules as game_rules

        released = {t for t in game_rules().released if t in WEAPON_TYPES}
        return sorted({t for t in self.item_classes if t in WEAPON_TYPES} | released)

    @cached_property
    def augments(self) -> list[str]:
        return sorted(r["name"] for r in self.runes)
