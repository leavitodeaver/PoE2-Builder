"""Read-only datamining of the installed game: `python -m builder.data.gamefiles [--analyse-only]`.

Exports the data tables and stat description files the builder needs from the Steam install's Bundles2 into
data/game-<steam build id>/ (tables/*.json, files/...), then marks what the current game can still reach
(live.json; the rules are in builder.data.liveness). The game folder is only ever read: the exporter is
tools/datamine/export.mjs (SnosMe's pathofexile-dat on a portable Node.js under tools/node/), whose loader opens
bundle files with fs.readFile, and nothing runs while Steam is updating the game. Table layouts come from the
community dat-schema (poe-tool-dev), pinned per build in schema.min.json; a table whose schema is wider than the
file's rows is reported and left out rather than misread.

Set-up, once (approved 7 Nov 2026, everything inside the project): Node.js from nodejs.org unpacked under
tools/node/, and `npm install` in tools/datamine/ (package.json there pins pathofexile-dat).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WINDOWS_GAME = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Path of Exile 2")
# (PORT1) Steam's own folders on Linux (native package, its ~/.steam/steam link, the Flatpak); the game runs through
# Proton there but its files sit in the same steamapps/common/<game> layout, beside the same appmanifest
LINUX_STEAMS = (".local/share/Steam", ".steam/steam", ".var/app/com.valvesoftware.Steam/.local/share/Steam")


def default_game(windows: bool | None = None, home: Path | None = None) -> Path:
    """The game folder when POE2_PATH doesn't name one: Steam's default library on this OS (on Linux the first of
    LINUX_STEAMS that holds the game, else the first)."""
    if os.name == "nt" if windows is None else windows:
        return WINDOWS_GAME
    home = Path.home() if home is None else home
    games = [home / steam / "steamapps" / "common" / "Path of Exile 2" for steam in LINUX_STEAMS]
    return next((game for game in games if game.is_dir()), games[0])


GAME = Path(os.environ.get("POE2_PATH") or default_game())
APP_ID = 2694490
SCHEMA_URL = "https://github.com/poe-tool-dev/dat-schema/releases/download/latest/schema.min.json"
EXPORTER = ROOT / "tools" / "datamine" / "export.mjs"

TABLES = [
    # gems and skills
    "SkillGems", "UncutGems", "GemEffects", "GemTags", "GrantedEffects", "GrantedEffectsPerLevel",
    "GrantedEffectStatSets", "GrantedEffectStatSetsPerLevel", "GrantedEffectQualityStats", "ActiveSkills",
    "ActiveSkillType", "IndexableSupportGems", "SupportGems", "SkillGemSupports", "SupportGemFamily",
    "Expedition2Runes", "Expedition2RemnantRewardPerArea", "Expedition2Recipes", "QuestRewards", "QuestRewardType", "ArchetypeRewards",
    "ItemInherentSkills", "ModGrantedSkills", "CharacterShapeShiftBasicSkills", "CharacterMeleeSkills",
    # stats, mods, keywords
    "Stats", "Tags", "Mods", "ModType", "ModFamily", "KeywordPopups", "Essences", "EssenceMods",
    # items
    "BaseItemTypes", "ItemClasses", "ItemClassCategories", "ArmourTypes", "WeaponTypes", "ShieldTypes", "Flasks",
    "UtilityFlaskBuffs", "Words", "UniqueStashLayout", "UniqueStashTypes",
    "SoulCores", "SoulCoreStats", "SoulCoreStatCategories", "SoulCoreTypes", "SoulCoreLimits",
    # anoints ("instilling"): which Liquid Emotions allocate which notable
    "BlightCraftingRecipes", "BlightCraftingResults", "BlightCraftingItems", "BlightCraftingTypes",
    # passive tree and classes
    "PassiveSkills", "PassiveSkillTrees", "Ascendancy", "Characters", "PassiveJewelSlots",
    "ClassPassiveSkillOverrides", "AscendancyPassiveSkillOverrides",
    # Timeless jewels (Heroic Tragedy, Undying Hate): what a conquered passive can become, and the jewel-stat extras
    # (Undying Hate's desecrated Historic mods); TIMELESS1. AlternateTreeVersionKeystones is not in build 26744644
    "AlternateTreeVersions", "AlternatePassiveSkills", "AlternatePassiveAdditions",
    "AlternateTreeExtraAdditionsFromJewelStats", "AlternateTreeExtraPassiveOverridesFromJewelStats",
    # (R10 REL1, 11 Dec readiness) the generated tables' other inputs, so a new game build's export carries them (they
    # came from research scratch exports before): tools/build_beast_mods.py (MonsterVarieties, MonsterTypes,
    # MonsterCategories, BuffTemplates, BuffDefinitions, GeometryAttack, GroundEffectTypes), tools/build_cultivated.py
    # (Incursion2MutatedUniqueModsClient, Incursion2Crafting) and cultivated.py's KEYSTONE_TABLE (PassiveKeystoneList).
    # All ten are in the dat-schema build 26650308 used (checked: its schema.min.json).
    "MonsterVarieties", "MonsterTypes", "MonsterCategories", "BuffTemplates", "BuffDefinitions", "GeometryAttack",
    "GroundEffectTypes", "Incursion2MutatedUniqueModsClient", "Incursion2Crafting", "PassiveKeystoneList",
    # (GAP2, 10 Dec) monster damage / armour / evasion / leech resistance by level: boss_hits.BASE_DAMAGE, LEVEL_MORE,
    # bosses.MONSTER_ARMOUR_82 / _EVASION_82, recovery.MONSTER_LEECH_RESISTANCE copy it (tools/readiness10_numbers.py
    # re-reads them); in the schema 26744644's snapshot used (checked: its schema.min.json)
    "DefaultMonsterStats",
]
FILES = ["Metadata/PassiveSkillGraph.psg"]
FILE_DIRS = ["data/statdescriptions"]  # every stat description file, found by listing the index


def steam_build() -> tuple[str, str]:
    """(build id, state flags) from Steam's app manifest; flags 4 = fully installed, anything else = updating."""
    manifest = GAME.parents[1] / f"appmanifest_{APP_ID}.acf"
    text = manifest.read_text(encoding="utf-8", errors="replace")
    build = re.search(r'"buildid"\s+"(\d+)"', text)
    flags = re.search(r'"StateFlags"\s+"(\d+)"', text)
    if not build:
        raise SystemExit(f"no build id in {manifest}")
    return build.group(1), flags.group(1) if flags else "?"


def node(windows: bool | None = None) -> Path:
    """The portable Node.js under tools/node/ (node-*/node.exe on Windows, node-*/bin/node on Linux: nodejs.org's
    layouts), else (PORT1) a `node` on PATH (e.g. a distribution's nodejs package)."""
    windows = os.name == "nt" if windows is None else windows
    found = sorted((ROOT / "tools" / "node").glob("node-*/node.exe" if windows else "node-*/bin/node"))
    if found:
        return found[-1]
    system = shutil.which("node")
    if not system:
        raise SystemExit("no Node.js: unpack one under tools/node/ or install it (see this module's docstring)")
    return Path(system)


def export(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    schema = out / "schema.min.json"
    if not schema.exists():
        urllib.request.urlretrieve(SCHEMA_URL, schema)
    request = out / "export-request.json"

    def run(body: dict) -> None:
        request.write_text(json.dumps(body), encoding="utf-8")
        subprocess.run([str(node()), str(EXPORTER), str(request)], stdin=subprocess.DEVNULL, check=True, cwd=ROOT)

    base = {"game": str(GAME), "schema": str(schema), "out": str(out)}
    run({**base, "tables": [], "files": [], "list": FILE_DIRS})
    listed = json.loads((out / "export-report.json").read_text(encoding="utf-8"))["lists"]
    files = FILES + sorted(f for d in FILE_DIRS for f in listed[d] if f.endswith(".csd"))
    run({**base, "tables": TABLES, "files": files, "list": []})
    return json.loads((out / "export-report.json").read_text(encoding="utf-8"))


FULL_EXPORTER = ROOT / "tools" / "datamine" / "export_full.mjs"
# (DIFF1) the client's text files a full snapshot keeps: stat descriptions, object / item templates (.ot / .it),
# passive graphs (.psg), actions, graphs; under data/ and metadata/ only (art, models, sound: the index's sizes only)
FULL_TEXT_EXTS = [".csd", ".ot", ".it", ".psg", ".json", ".gt", ".act", ".geal", ".slg", ".pjd"]
FULL_DIRS = ["data/", "metadata/"]


# (DIFF1, RESEARCH105 R105-12, 10 Dec) the monsters' / minions' animation timing: a boss skill's GrantedEffects.Animation
# -> MonsterVarieties.ACTFiles .act (in FULL_TEXT_EXTS) -> the model's rig .amd (animation lengths, ms) -> the
# MonsterVarieties.AOFiles .ao (event / hit times). All text. Every .amd of monster, pet and npc models, every .ao under
# metadata/monsters, pet and npc, plus each .ao MonsterVarieties names elsewhere (Effects, Characters, Terrain).
ANIM_AMD_DIRS = ["art/models/monsters/", "art/models/pet/", "art/models/npc/"]
ANIM_AO_DIRS = ["metadata/monsters/", "metadata/pet/", "metadata/npc/"]


def monster_ao_files(out: Path) -> list[str]:
    """Every .ao MonsterVarieties.AOFiles names (from the snapshot's tables: run after the tables phase)."""
    path = out / "tables" / "MonsterVarieties.json"
    if not path.exists():
        return []
    rows = json.loads(path.read_text(encoding="utf-8"))
    return sorted({f for r in rows for f in (r.get("AOFiles") or []) if isinstance(f, str)})


def full_requests(out: Path, schema: Path, lib: Path) -> list[dict]:
    """The export_full.mjs runs of a full snapshot: the file index, every table, the text files, then the animation
    set (its .ao part lists MonsterVarieties' .ao paths, so it is built once the tables are out: see export_full)."""
    base = {"game": GAME.as_posix(), "schema": schema.as_posix(), "out": out.as_posix(), "lib": lib.as_posix()}
    return [{**base, "phase": "list"}, {**base, "phase": "tables"},
            {**base, "phase": "files", "textExts": FULL_TEXT_EXTS, "dirs": FULL_DIRS},
            {**base, "phase": "files", "report": "anim-amd", "textExts": [".amd"], "dirs": ANIM_AMD_DIRS},
            {**base, "phase": "files", "report": "anim-ao", "textExts": [".ao"], "dirs": ANIM_AO_DIRS, "paths": None}]


def export_full(out: Path) -> dict:
    """A FULL snapshot for tools/gamediff.py (DIFF1): every path in the bundle index (index/paths.tsv), every table the
    dat-schema covers (tables/), the text files (files/). Its folder is data/snapshot-<build>, NOT data/game-<build>:
    the builder's readers pick the newest data/game-* folder (legality, screen_order, coverage, complements,
    build_beast_mods, build_cultivated), and a snapshot there would switch their data."""
    out.mkdir(parents=True, exist_ok=True)
    schema = out / "schema.min.json"
    if not schema.exists():
        urllib.request.urlretrieve(SCHEMA_URL, schema)
    lib = ROOT / "tools" / "datamine" / "node_modules" / "pathofexile-dat" / "dist"
    report = {}
    for body in full_requests(out, schema, lib):
        name = body.get("report", body["phase"])
        if "paths" in body:
            body["paths"] = monster_ao_files(out)
        request = out / f"export-request-{name}.json"
        request.write_text(json.dumps(body), encoding="utf-8")
        subprocess.run([str(node()), "--max-old-space-size=6000", str(FULL_EXPORTER), str(request)],
                       stdin=subprocess.DEVNULL, check=True, cwd=ROOT)
        path = out / f"export-report-{name}.json"
        if path.exists():
            report[name] = json.loads(path.read_text(encoding="utf-8"))
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--analyse-only", action="store_true", help="reuse the exported tables; only redo live.json")
    parser.add_argument("--full", action="store_true",
                        help="(DIFF1) a FULL snapshot into data/snapshot-<build> for tools/gamediff.py, nothing else")
    args = parser.parse_args(argv)
    build, flags = steam_build()
    if flags != "4":
        raise SystemExit(f"Steam is updating the game (StateFlags {flags}); try again when it's done")
    if args.full:
        report = export_full(ROOT / "data" / f"snapshot-{build}")
        tables = report.get("tables", {}).get("tables", {})
        bad = {k: v["error"] for k, v in tables.items() if v.get("error")}
        print(f"snapshot {build}: {len(tables) - len(bad)} of {len(tables)} tables, "
              f"{report.get('files', {}).get('files', {}).get('written')} text files; not exported: {bad}")
        return
    out = ROOT / "data" / f"game-{build}"
    if not args.analyse_only:
        report = export(out)
        bad = {name: entry["error"] for name, entry in report["tables"].items() if entry.get("error")}
        print(f"build {build}: {len(report['tables']) - len(bad)} tables, {len(report['files'])} files exported")
        for name, error in bad.items():
            print(f"  not exported: {name}: {error}")
    from builder.data import liveness

    summary = liveness.write(out)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    sys.exit(main())
