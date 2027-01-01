"""Regenerate Path of Building's game data (src/Data) from an installed game with PoB's OWN export scripts, headless,
into a PoB data overlay (builder/pob/data10.py) (PBEXPORT1).

    python -X utf8 tools/pbexport/regen_pob_data.py --work <folder> [--game <install>] [--label <name>]
        [--schema <dat-schema schema.min.json>] [--no-stubs] [--no-publish] [--rounds 4] [scripts ... | all]

In <work> (never in the shared vendor checkout; the game folder is only read):
 1. src/      a fresh copy of PoB's src from vendor (made once; a git repo whose first commit is PoB as shipped, so
              `git -C <work> diff` shows what the new game files change);
 2. ggpk/     raw game files: every table PoB's GGPKData lists and every stat description (tools/pbexport/
              extract_raw.mjs, standing in for PoB's bun_extract_file.exe), junctioned as src/Export/ggpk;
 3. spec      with --schema: tools/pbexport/schema_check.py lists tables whose PoB layout no longer fits the game
              file, spec_from_schema.py rebuilds those from dat-schema with PoB's column names
              (spec_align_0_5.json), and the export uses <work>/spec_fixed.lua;
 4. stubs     unless --no-stubs: tools/pbexport/stub_new_skills.lua adds skill blocks for gems PoB's templates don't
              name (list: <work>/pbexport1_stubs.tsv), stub_new_monsters.lua the monsters a player can raise or tame that
              PoB's list doesn't name, with their skills (list with reasons: <work>/monsters.tsv; MON1, U325);
 5. export    PoB's scripts (default: all), then the files they asked for and couldn't find (monster .ot files)
              are extracted and the export repeated, up to --rounds times;
 6. publish   unless --no-publish: builder.pob.data10.publish(): the files that differ from PoB's own src/Data
              go to data/pob-data-1_0/<label>/ and current.txt names it. Engines load them only under the 1.0 rules
              with POE2_POB_DATA=1.0.
Exit: 0 done; 2 extraction failed; 3 a script failed or files still missing (the overlay is still published,
see the logs in <work>).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the checkout (or worktree) holding this file
sys.path.insert(0, str(ROOT))
TOOLS = Path(__file__).resolve().parent
MAIN = Path(r"C:\PROJECTS\PoE2 Builder")  # worktrees have no tools/node: the main checkout's
NODE = next(iter(sorted([*(ROOT / "tools" / "node").glob("node-*/node.exe"),
                         *(MAIN / "tools" / "node").glob("node-*/node.exe")])), None)
# (PBEXPORT2) classify_stubs.py reads our ledger (yaml ...): the project venv's Python, not the one running this (a bare
# `python` in a queue booking is the system one, without the project's packages)
VENV_PY = next((p for p in (ROOT / ".venv" / "Scripts" / "python.exe", MAIN / ".venv" / "Scripts" / "python.exe")
                if p.is_file()), Path(sys.executable))
STEAM = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Path of Exile 2")
VENDOR_POB = ROOT / "vendor" / "PathOfBuilding-PoE2"
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


def run(cmd: list, log: Path | None = None, env: dict | None = None) -> int:
    print("+", " ".join(str(c) for c in cmd), flush=True)
    kw = dict(creationflags=NO_WINDOW, env=env)
    if log is None:
        return subprocess.run([str(c) for c in cmd], **kw).returncode
    with open(log, "w", encoding="utf-8") as out:
        return subprocess.run([str(c) for c in cmd], stdout=out, stderr=subprocess.STDOUT, **kw).returncode


def needed_lists(src: Path) -> dict:
    """Parse PoB's own GGPKData:GetNeededFiles (a PoB update's list is followed automatically)."""
    text = (src / "Export" / "Classes" / "GGPKData.lua").read_text(encoding="utf-8")
    dats = [m + "c64" for m in re.findall(r'^\s*"(Data/[^"]+\.dat)"', text, re.M)]
    its = re.findall(r'^\s*"(Metadata/Items/[^"]+\.it)"', text, re.M)
    csd = [r.replace("\\\\", "\\") for r in re.findall(r'"(\^Data/StatDescriptions/[^"]+)"', text)]
    return {"files": dats + its, "regex": csd, "roots": ["data/statdescriptions"], "skipExisting": True}


def missing_from(log: Path) -> list[str]:
    names = set()
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"Cannot Find File: .*?\\ggpk\\(.+?)\s*$", line)
        if m:
            names.add(m.group(1).replace("\\", "/"))
    return sorted(names)


def fresh_src(work: Path) -> Path:
    src = work / "src"
    if not src.exists():
        shutil.copytree(VENDOR_POB / "src", src, ignore=shutil.ignore_patterns("ggpk"))
        (src / "Export" / "ggpk").mkdir(exist_ok=True)
        git = ["git", "-C", str(work)]
        subprocess.run([*git, "init", "-q"], check=True, creationflags=NO_WINDOW)
        (work / ".git" / "info" / "exclude").write_text("src/Export/ggpk\n*.log\n*.json\n*.tsv\nggpk/\nspec_fixed.lua\n")
        subprocess.run([*git, "add", "-A", "src"], check=True, creationflags=NO_WINDOW, capture_output=True)
        subprocess.run([*git, "-c", "user.name=pbexport", "-c", "user.email=none", "commit", "-qm",
                        "PoB src as shipped (vendor)"], check=True, creationflags=NO_WINDOW)
    return src


def link_ggpk(src: Path, ggpk: Path) -> None:
    link = src / "Export" / "ggpk"
    if link.exists() and link.resolve() == ggpk.resolve():
        return
    if link.exists():
        leftover = [p for p in link.iterdir() if p.name.lower() != "readme.md"]
        if leftover:
            raise SystemExit(f"{link} holds files; move them first")
        for p in link.iterdir():
            p.unlink()
        link.rmdir()
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(ggpk)], check=True, creationflags=NO_WINDOW,
                   capture_output=True)


def raw_extract(raw: Path, out: Path, list_path: Path) -> int:
    """(PBEXPORT5; RESILIENCE, the manager's ruling 12 Dec 02:46) extract_raw.mjs's stand-in over a SAVED raw copy of a
    build (REL3's data/game-<build>/raw, RELEASE_DAY step 1): the same list (files; regex over roots, case-insensitive;
    skipExisting) and the same <out>/extract-report.json ({ok, missing}), the bytes copied from <raw> instead of read
    from the installed game's bundles. So a build stays regenerable after Steam moves on. Returns 0."""
    import shutil

    req = json.loads(Path(list_path).read_text(encoding="utf-8"))
    by_lower: dict[str, Path] = {}
    for f in raw.rglob("*"):
        if f.is_file():
            by_lower[f.relative_to(raw).as_posix().lower()] = f
    wanted = list(dict.fromkeys(req.get("files") or []))
    if req.get("regex"):
        pats = [re.compile(r, re.I) for r in req["regex"]]
        roots = [r.lower().rstrip("/") + "/" for r in (req.get("roots") or ["data/statdescriptions", "metadata/monsters",
                                                                              "metadata/characters"])]
        for low, f in sorted(by_lower.items()):
            if any(low.startswith(r) for r in roots) and any(pt.search(low) for pt in pats):
                wanted.append(f.relative_to(raw).as_posix())
        wanted = list(dict.fromkeys(wanted))
    ok, missing = 0, []
    for rel in wanted:
        target = out / rel
        if req.get("skipExisting") and target.exists():
            ok += 1
            continue
        src = by_lower.get(rel.lower())
        if src is None:
            missing.append(rel)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        ok += 1
    (out / "extract-report.json").write_text(json.dumps({"ok": ok, "missing": missing}, indent=1), encoding="utf-8")
    print(f"extracted {ok} from the raw copy {raw}, missing {len(missing)}", flush=True)
    return 0


def extract(a: argparse.Namespace, out: Path, list_path: Path) -> int:
    """the raw files a list asks for: from --raw when given, else from the installed game (extract_raw.mjs)"""
    if a.raw:
        return raw_extract(a.raw, out, list_path)
    return run([NODE, TOOLS / "extract_raw.mjs", a.game, out, list_path])


def the_build(a: argparse.Namespace) -> str:
    """--build, else the raw copy's build.txt (with --raw), else the install's appmanifest"""
    if getattr(a, "build", None):
        return str(a.build)
    if getattr(a, "raw", None):
        f = Path(a.raw) / "build.txt"
        return f.read_text(encoding="utf-8").strip() if f.is_file() else "?"
    return game_build(a.game)


def game_build(game: Path) -> str:
    manifest = game.parents[1] / "appmanifest_2694490.acf" if len(game.parents) > 1 else None
    if manifest and manifest.is_file():
        m = re.search(r'"buildid"\s+"(\d+)"', manifest.read_text(encoding="utf-8", errors="replace"))
        return m.group(1) if m else "?"
    return "?"


def base_renames(old_json: Path, new_json: Path) -> dict[str, str]:
    """(PBEXPORT2, RELEASE_DAY 1d on 27312575) {old name: new name} of the BaseItemTypes whose Id is in both builds and
    whose Name changed (1.0: FourQuarterstaff13 "Wyrm Quarterstaff" -> "Aeonic Quarterstaff"). Names held by more than one
    old Id, or by another Id in the new build, are left out (ambiguous)."""
    def names(path: Path) -> dict[str, str]:
        return {r["Id"]: r.get("Name") or "" for r in json.loads(path.read_text(encoding="utf-8"))}
    old, new = names(old_json), names(new_json)
    old_count: dict[str, int] = {}
    for n in old.values():
        old_count[n] = old_count.get(n, 0) + 1
    new_names = set(new.values())
    out = {}
    for i, o in old.items():
        n = new.get(i)
        if n and o and n != o and old_count[o] == 1 and o not in new_names:
            out[o] = n
    return out


def rename_unique_bases(src: Path, renames: dict[str, str]) -> list[str]:
    """Rewrite whole-line base names in the WORK copy's Export/Uniques/*.lua (PoB's hand-kept unique templates, which
    uModsToText.lua asserts against the regenerated bases: "Missing base type"). Returns "file: old -> new" per change."""
    done = []
    for f in sorted((src / "Export" / "Uniques").glob("*.lua")):
        lines = f.read_bytes().decode("utf-8").split("\n")  # exact newlines kept
        changed = False
        for i, line in enumerate(lines):
            key = line.rstrip("\r")
            if key in renames:
                lines[i] = renames[key] + line[len(key):]
                done.append(f"{f.name}: {key} -> {renames[key]}")
                changed = True
        if changed:
            f.write_bytes("\n".join(lines).encode("utf-8"))
    return done


def rematch_bases(src: Path, bases_json: Path, old_json: Path | None = None) -> tuple[list[str], list[str]]:
    """(PBEXPORT2, the manager's ruling 11 Dec 12:13, 3) PoB's base export rules (src/Export/Bases/*.txt) pick bases by the
    abstract item they inherit from ("#baseMatch BaseType <path>"; PoB's BaseType column = BaseItemTypes.InheritsFrom). A
    build that moved an abstract item matches nothing, and the export writes an empty file: 1.0 moved the traps from
    Metadata/Items/TrapTools/AbstractTrapTool to Metadata/Items/Weapons/TwoHandWeapons/TwoHandTraps/AbstractTrapTool
    (game-27312575: Data/Bases/traptool.lua had no base; PoB's own has 13). Each rule whose path no row of the new build
    inherits from is rewritten in the WORK copy to the one path the new build's rows inherit from with the same last
    part, if exactly one exists. Returns ("file: old -> new" rewrites, "file: path (why)" rules left unmatched); with
    old_json (the old build's BaseItemTypes), only the rules that matched there (PoB's own rules hold ~56 that match
    nothing in 0.5 either: unique / Demigods ids)."""
    def table(path: Path) -> tuple[set, set]:
        rows = json.loads(path.read_text(encoding="utf-8"))
        rows = [r for r in (rows if isinstance(rows, list) else rows.get("rows", [])) if isinstance(r, dict)]
        return {r.get("InheritsFrom") for r in rows if r.get("InheritsFrom")}, {r.get("Id") for r in rows}

    parents, ids = table(bases_json)
    before = table(old_json) if old_json is not None and old_json.is_file() else None
    moved, unmatched = [], []
    for txt in sorted((src / "Export" / "Bases").glob("*.txt")):
        text = txt.read_text(encoding="utf-8")
        changed = text
        for m in re.finditer(r"^#baseMatch(?: (\w+))? (\S+)[ \t]*$", text, re.M):
            column, path = m.group(1) or "Id", m.group(2)
            if column == "BaseType":
                if path in parents:
                    continue
                last = path.rsplit("/", 1)[-1]
                same = sorted(q for q in parents if q.rsplit("/", 1)[-1] == last)
                if len(same) == 1:
                    changed = changed.replace(m.group(0), m.group(0).replace(path, same[0]), 1)
                    moved.append(f"{txt.name}: {path} -> {same[0]}")
                elif before is None or path in before[0]:
                    unmatched.append(f"{txt.name}: {path} ({len(same)} candidates)")
            elif column == "Id":
                pattern = re.compile(path.replace("%d", r"\d").replace("%a", "[A-Za-z]"))  # (a Lua pattern: %d+ etc.)
                if not any(i and pattern.match(i) for i in ids) and (
                        before is None or any(i and pattern.match(i) for i in before[1])):
                    unmatched.append(f"{txt.name}: Id {path} (no row)")
        if changed != text:
            txt.write_text(changed, encoding="utf-8")
    return moved, unmatched


def renames_in_effect(src: Path, renames: dict[str, str], original: Path | None = None) -> list[str]:
    """(PBEXPORT2, the manager's 10:07 ask) The base renames the work copy's unique templates CARRY, against PoB's shipped
    templates (original: VENDOR_POB/src/Export/Uniques): "file: old -> new" whether rename_unique_bases made them in this
    run or in an earlier run on the same --work (then it returns none, and the manifest read [] on game-27312575)."""
    original = original or VENDOR_POB / "src" / "Export" / "Uniques"
    out = []
    for f in sorted((src / "Export" / "Uniques").glob("*.lua")):
        orig = original / f.name
        if not orig.is_file():
            continue
        now = f.read_bytes().decode("utf-8").split("\n")
        was = orig.read_bytes().decode("utf-8").split("\n")
        if len(now) != len(was):
            continue  # not a whole-line rewrite of this file: nothing of ours
        for old_line, new_line in zip(was, now):
            key = old_line.rstrip("\r")
            if key in renames and new_line.rstrip("\r") == renames[key]:
                out.append(f"{f.name}: {key} -> {renames[key]}")
    return out


def renamed_skill_types(old_tables: Path | None, new_tables: Path | None) -> dict[str, str]:
    """(PBEXPORT2, AUDIT82 A67-168) {new name: old name} for the ActiveSkillType rows a build renamed: the same row (the
    skill-type enum is the table's row order) with another Id, the old Id gone from the new table. 27312575: row 9
    RequiresShield (0.5) -> ShieldSkill (1.0), so PoB's code that tests SkillType.RequiresShield (CalcActiveSkill 500:
    a shield skill needs a shield; ModParser 5804 "cannot use shield skills") never fired on the overlay's skills."""
    def ids(tables: Path | None) -> list:
        path = tables / "ActiveSkillType.json" if tables else None
        if not path or not path.is_file():
            return []
        rows = json.loads(path.read_text(encoding="utf-8"))
        return [r.get("Id") if isinstance(r, dict) else None for r in rows]

    old, new = ids(old_tables), ids(new_tables)
    gone = set(old) - set(new)
    found = {n: o for o, n in zip(old, new) if o and n and o != n and o in gone and n not in old}
    # (PBEXPORT3, AUDIT83 A80-36) 1.0 removed and inserted rows, so a rename at a shifted row is missed by position
    # (0.5 MeleeSingleTarget -> 1.0 Strike: PoB's CalcOffence 1521 / 3460 and ModParser 5017 test the old name). Match
    # the rest by MEANING: the skills carrying the type (ActiveSkills.ActiveSkillTypes)
    found.update(renamed_by_carriers(old_tables, new_tables, old, new, set(found.values()), set(found)))
    return found


# (PBEXPORT3, the manager 11 Dec 23:51) gone types the carrier test can't decide, aliased by what PoB's code means by
# them (BEST JUDGMENT, labelled): {new: (old, why)}. 0.5 Trapped's 4 carriers (blade_trap, phys_cascade_trap,
# trap_ground_fire, vaal_fire_trap) carry neither 1.0 trap type (overlap 0 with ThrowsTrap's 9 and TriggeredByTrap's 8).
# PoB tests Trapped in two lines: ModParser 5899-5900 "skills which throw traps cost life instead of mana" (the THROW: the
# overlay's FireTrapThrowPlayer carries the Mana cost, FireTrapPlayer none) and 5707-5711 "you can't deal damage with
# skills yourself" (the triggered hit). Only the first is still worded in 1.0 (stat_descriptions:
# trap_throw_skills_have_blood_magic; the other text is in no 1.0 file), so Trapped -> ThrowsTrap. No 1.0 Mods row,
# passive or tree node grants the stat today (checked: every 27331740 table column naming a stat, the 1.0 tree; poe2db
# not checked: UNVERIFIED), so this moves no score yet; TriggeredByTrap stays unaliased (the damage exemption).
MEANING_ALIASES = {"ThrowsTrap": ("Trapped", "PoB's Trapped lines that 1.0 still words are about the throw (cost)")}


def meaning_aliases(old_tables: Path | None, new_tables: Path | None, found: dict[str, str]) -> dict[str, dict]:
    """MEANING_ALIASES that apply to this build (old gone, new present, neither already paired), each with the carrier
    overlap numbers for the manifest: {new: {"old", "why", "old_carriers", "new_carriers", "overlap", "jaccard"}}."""
    def table(tables: Path | None, name: str) -> list:
        path = tables / name if tables else None
        return json.loads(path.read_text(encoding="utf-8")) if path and path.is_file() else []

    def carriers(tables: Path | None) -> tuple[list, dict[str, set]]:
        types = [r.get("Id") if isinstance(r, dict) else None for r in table(tables, "ActiveSkillType.json")]
        by: dict[str, set] = {}
        for s in table(tables, "ActiveSkills.json"):
            for t in (s.get("ActiveSkillTypes") or []) if isinstance(s, dict) else []:
                if isinstance(t, int) and 0 <= t < len(types) and types[t]:
                    by.setdefault(types[t], set()).add(s.get("Id"))
        return types, by

    (old, was), (new, now) = carriers(old_tables), carriers(new_tables)
    out = {}
    for n, (o, why) in MEANING_ALIASES.items():
        if o in old and o not in new and n in new and n not in old and n not in found and o not in found.values():
            a, b = was.get(o, set()), now.get(n, set())
            out[n] = {"old": o, "why": why, "old_carriers": len(a), "new_carriers": len(b), "overlap": len(a & b),
                      "jaccard": round(len(a & b) / max(1, len(a | b)), 2), "label": "BEST JUDGMENT"}
    return out


# a gone type is a rename of a new type only when nearly all its carriers carry the new one and the sets mostly agree
CARRIER_COVER, CARRIER_JACCARD, CARRIER_MIN = 0.9, 0.5, 5


def renamed_by_carriers(old_tables: Path | None, new_tables: Path | None, old: list, new: list, taken_old: set,
                        taken_new: set) -> dict[str, str]:
    """(PBEXPORT3, AUDIT83 A80-36) {new name: old name} for gone ActiveSkillType ids whose carrier skills (by ActiveSkills
    Id) moved to one type new in this build: >= 90% of the old carriers carry it, Jaccard >= 0.5, >= 5 carriers, and it is
    the best such new type. 26744644 -> 27312575 / 27331740: MeleeSingleTarget -> Strike (99 of 100, 0.78) and Triggers ->
    TriggersOtherSkill (29 of 29, 0.67). Gone types with no such match (Trapped, Stance, RemoteMined, ...) stay unaliased
    (the manifest's skill_types_gone_unmatched lists those PoB's code reads)."""
    def carriers(tables: Path | None, types: list) -> dict[str, set]:
        path = tables / "ActiveSkills.json" if tables else None
        if not path or not path.is_file():
            return {}
        by: dict[str, set] = {}
        for s in json.loads(path.read_text(encoding="utf-8")):
            for t in (s.get("ActiveSkillTypes") or []) if isinstance(s, dict) else []:
                i = t if isinstance(t, int) else (t.get("_index", t.get("index")) if isinstance(t, dict) else None)
                if isinstance(i, int) and 0 <= i < len(types) and types[i]:
                    by.setdefault(types[i], set()).add(s.get("Id"))
        return by

    was, now = carriers(old_tables, old), carriers(new_tables, new)
    fresh = [n for n in new if n and n not in old and n not in taken_new]
    out = {}
    for o in old:
        a = was.get(o, set())
        if not o or o in new or o in taken_old or len(a) < CARRIER_MIN:
            continue
        best = max(((len(a & now.get(n, set())) / len(a | now.get(n, set())), n) for n in fresh), default=(0, None))
        j, n = best
        if n and n not in out and j >= CARRIER_JACCARD and len(a & now[n]) >= CARRIER_COVER * len(a):
            out[n] = o
    return out


def gone_types_pob_reads(src: Path, old_tables: Path | None, new_tables: Path | None, aliases: dict[str, str]) -> list[str]:
    """(PBEXPORT3, AUDIT83 A80-36) ActiveSkillType ids the build removed with no rename found that PoB's own code still
    tests (Modules / Classes: SkillType.<id>): over the overlay those tests never fire. Listed in the manifest, not
    guessed (27331740: RemoteMined, Stance, Trapped: 1.0 split traps into ThrowsTrap / TriggeredByTrap, UNVERIFIED which
    one PoB's trap lines mean)."""
    def ids(tables: Path | None) -> set:
        path = tables / "ActiveSkillType.json" if tables else None
        if not path or not path.is_file():
            return set()
        return {r.get("Id") for r in json.loads(path.read_text(encoding="utf-8")) if isinstance(r, dict)}

    gone = ids(old_tables) - ids(new_tables) - set(aliases.values())
    read = set()
    for d in ("Modules", "Classes"):
        for f in (src / d).rglob("*.lua"):
            read.update(re.findall(r"SkillType\.(\w+)", f.read_bytes().decode("utf-8", errors="replace")))
    return sorted(gone & read)


def extend_skill_types(src: Path, aliases: dict[str, str] | None = None) -> list[str]:
    """(PBEXPORT2, the 1.0 sweep, 11 Dec) PoB's SkillType enum lives in its HAND-KEPT src/Data/Global.lua, which no export
    script writes; the skills export writes `[SkillType.<ActiveSkillType Id>] = true` for every type a skill has. 1.0's
    new types (Hit, Strike, ShieldSkill, ...: 45 on 27312575) were nil keys, so real PoB failed to boot on the overlay
    ("act_str.lua:15: table index is nil"). Every SkillType.<name> the regenerated src/Data uses and the enum lacks is
    appended after the enum's highest value (existing values never move). Returns the names added."""
    glob_lua = src / "Data" / "Global.lua"
    text = glob_lua.read_bytes().decode("utf-8")
    m = re.search(r"^SkillType = \{\r?\n(.*?)^\}", text, re.S | re.M)
    if not m:
        raise SystemExit(f"no SkillType enum in {glob_lua}")
    body = m.group(1)
    have = set(re.findall(r"^\s*(\w+)\s*=", body, re.M))
    top = max(int(v) for v in re.findall(r"=\s*(\d+)", body))
    used = set()
    for f in (src / "Data").rglob("*.lua"):
        if f.name != "Global.lua":
            used.update(re.findall(r"SkillType\.(\w+)", f.read_bytes().decode("utf-8", errors="replace")))
    added = sorted(used - have)
    if added:
        nl = "\r\n" if "\r\n" in body else "\n"
        value = {name: int(v) for name, v in re.findall(r"^\s*(\w+)\s*=\s*(\d+)", body, re.M)}
        # (AUDIT82 A67-168) a type the build only RENAMED (renamed_skill_types) takes the old name's value, so PoB's code
        # testing the old name sees it; SkillTypeAlias (after the enum) names it for readers that map values to names
        renamed = {n: o for n, o in (aliases or {}).items() if n in added and o in value}
        fresh = [n for n in added if n not in renamed]
        extra = "".join(f"\t{name} = {value[renamed[name]]}, -- (PBEXPORT2) the game's new name for {renamed[name]}{nl}"
                        for name in sorted(renamed))
        extra += "".join(f"\t{name} = {top + i}, -- (PBEXPORT2) new in the game data, not in PoB's enum{nl}"
                         for i, name in enumerate(fresh, 1))
        after = ""
        if renamed:
            after = (f"-- (PBEXPORT2) SkillType names the game renamed: the new name -> PoB's (same value){nl}"
                     f"SkillTypeAlias = {{ " + "".join(f'{n} = "{o}", ' for n, o in sorted(renamed.items())) + f"}}{nl}")
        end = m.end()  # (after the enum's closing brace line)
        line_end = text.find("\n", end)
        line_end = len(text) if line_end < 0 else line_end + 1
        text = text[:m.end(1)] + extra + text[m.end(1):line_end] + after + text[line_end:]
        glob_lua.write_bytes(text.encode("utf-8"))
    return added


def apply_stat_renames(src: Path, old_tables: Path | None, new_tables: Path | None,
                       pairs_file: Path | None = None) -> tuple[list[str], list[str]]:
    """(PBEXPORT3, AUDIT85 A80-40) rewrite statMap keys in the work copy's skill templates (src/Export/Skills/*.txt) for
    the stats the build renamed (tools/pbexport/stat_renames.txt), so PoB's hand mapping reaches the new stat (1.0's
    Pursuit III / Retreat III: 2 s -> 4 s). A pair applies only when its old id is absent from the build's Stats table and
    its new id present. Returns (applied "file: old -> new", skipped pairs with the reason)."""
    pairs_file = pairs_file or TOOLS / "stat_renames.txt"

    def ids(tables: Path | None) -> set:
        path = tables / "Stats.json" if tables else None
        if not path or not path.is_file():
            return set()
        return {r.get("Id") for r in json.loads(path.read_text(encoding="utf-8")) if isinstance(r, dict)}

    have = ids(new_tables)
    pairs, skipped = [], []
    for line in pairs_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "->" not in line:
            continue
        old, new = (x.strip() for x in line.split("->", 1))
        if not have:
            skipped.append(f"{old}: no Stats table for this build")
        elif old in have or new not in have:
            skipped.append(f"{old} -> {new}: old {'present' if old in have else 'absent'}, new "
                           f"{'present' if new in have else 'absent'} in this build")
        else:
            pairs.append((old, new))
    applied = []
    # (PBEXPORT4, AUDIT85 A80-43) and PoB's global map, Data/SkillStatMap.lua, which the overlay then carries (publish
    # copies every Data file that differs from PoB's): 3 of A80-43's 4 renames (Rearm, Multiple Traps, Uhtred's
    # Constellation) are keys there, not in a template
    stat_map = src / "Data" / "SkillStatMap.lua"
    for f in sorted((src / "Export" / "Skills").glob("*.txt")) + ([stat_map] if stat_map.is_file() else []):
        raw = f.read_bytes().decode("utf-8")
        text = raw
        for old, new in pairs:
            key = f'["{old}"]'
            if key in text:
                if f == stat_map and f'["{new}"]' in text:
                    skipped.append(f"{old} -> {new}: {f.name} already maps {new}")
                    continue
                text = text.replace(key, f'["{new}"]')
                applied.append(f"{f.name}: {old} -> {new}")
        if text != raw:
            f.write_bytes(text.encode("utf-8"))
    return applied, skipped


BRIDGE_RENAMES_FILE = "BridgeStatRenames10.lua"


def write_bridge_stat_renames(src: Path, new_tables: Path | None, pairs_file: Path | None = None,
                              readers_file: Path | None = None) -> tuple[list[str], list[str]]:
    """(PBEXPORT5, AUDIT87 A80-45) write src/Data/BridgeStatRenames10.lua: every 0.5 stat id -> its 1.0 rename on the
    same skill, for OUR readers (bridge.statRenamed10 answers a 0.5 id a skill lacks with the new id's value, only over
    the overlay). The pairs: stat_renames.txt's (old absent from the build's Stats, new present: as apply_stat_renames)
    and reader_renames.txt's (new present; "= N" reads N where the new id is above 0). Returns (written "old -> new",
    skipped with the reason). The file is always written (empty without a Stats table) so a reused --work never keeps a
    stale one."""
    pairs_file = pairs_file or TOOLS / "stat_renames.txt"
    readers_file = readers_file or TOOLS / "reader_renames.txt"
    path = new_tables / "Stats.json" if new_tables else None
    have = ({r.get("Id") for r in json.loads(path.read_text(encoding="utf-8")) if isinstance(r, dict)}
            if path and path.is_file() else set())
    rows, written, skipped = {}, [], []
    for f, strict in ((pairs_file, True), (readers_file, False)):
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "->" not in line:
                continue
            old, new = (x.strip() for x in line.split("->", 1))
            fixed = None
            if "=" in new:
                new, fixed = (x.strip() for x in new.rsplit("=", 1))
                fixed = float(fixed)
            if not have:
                skipped.append(f"{old}: no Stats table for this build")
            elif new not in have or (strict and old in have):
                skipped.append(f"{old} -> {new}: old {'present' if old in have else 'absent'}, new "
                               f"{'present' if new in have else 'absent'} in this build ({f.name})")
            elif old in rows:
                skipped.append(f"{old} -> {new}: {old} already renamed to {rows[old][0]}")
            else:
                rows[old] = (new, fixed)
                written.append(f"{old} -> {new}" + (f" = {fixed:g}" if fixed is not None else ""))
    out = ["-- (PBEXPORT5, AUDIT87 A80-45) written by tools/pbexport/regen_pob_data.py from stat_renames.txt and",
           "-- reader_renames.txt: [0.5 id] = { 1.0 id [, the value the 0.5 id reads where the 1.0 id is above 0] }.",
           "-- Loaded by the bridge's engine/data10.lua (BRIDGE_STAT_RENAMES_10); PoB itself never reads it.",
           "return {"]
    for old in sorted(rows):
        new, fixed = rows[old]
        out.append(f'\t["{old}"] = {{ "{new}"' + (f", {fixed:g}" if fixed is not None else "") + " },")
    out.append("}")
    (src / "Data").mkdir(parents=True, exist_ok=True)
    (src / "Data" / BRIDGE_RENAMES_FILE).write_bytes(("\n".join(out) + "\n").encode("utf-8"))
    return written, skipped


def _entry_body(text: str, key: str) -> str | None:
    """The inside of PoB's statMap entry ["key"] = { ... } in `text` (a template section or SkillStatMap.lua), or None."""
    m = re.search(r'^([ \t]*)\["' + re.escape(key) + r'"\] = \{\r?\n(.*?)^\1\},?\r?$', text, re.S | re.M)
    return m.group(2) if m else None


def _skill_sections(src: Path, skill: str) -> list[tuple[Path, int, int]]:
    """(file, start, end) of every `#skill <skill>` ... `#skillEnd` section in the work copy's templates."""
    out = []
    for f in sorted((src / "Export" / "Skills").glob("*.txt")):
        text = f.read_bytes().decode("utf-8")
        for m in re.finditer(r'^#skill ' + re.escape(skill) + r'\r?$(.*?)^#skillEnd', text, re.S | re.M):
            out.append((f, m.start(), m.end()))
    return out


def apply_stat_maps_10(src: Path, new_tables: Path | None, maps_file: Path | None = None) -> tuple[list[str], list[str]]:
    """(PBEXPORT4, AUDIT85 A80-43) add PoB statMap entries for the stats a build gave a skill IN PLACE OF one PoB maps
    (tools/pbexport/stat_maps_10.txt): the new key gets the old key's own entry ("from <old>": the old id still exists
    in the build, so a rename would take its mapping from its other carriers) or the file's body (the build changed the
    meaning: more -> increased, spell -> all damage, a keyword's fixed value). Scope "SkillStatMap" adds it to
    Data/SkillStatMap.lua (before its closing brace), "skill:<Id>" to that skill's template statMap. An entry applies only
    when its new stat is in the build's Stats table and the scope doesn't map it yet (idempotent on a reused --work).
    Returns (applied "scope: new", skipped with the reason)."""
    maps_file = maps_file or TOOLS / "stat_maps_10.txt"
    path = new_tables / "Stats.json" if new_tables else None
    have = ({r.get("Id") for r in json.loads(path.read_text(encoding="utf-8")) if isinstance(r, dict)}
            if path and path.is_file() else set())
    entries, cur = [], None
    for line in maps_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("@@"):
            parts = [p.strip() for p in line[2:].split("|")]
            cur = {"new": parts[0], "scope": parts[1], "from": None, "body": []}
            for p in parts[2:]:
                if p.startswith("from "):
                    cur["from"] = p[5:].strip()
            entries.append(cur)
        elif cur is not None and line.strip() and not line.startswith("#"):
            cur["body"].append(line.rstrip())
    stat_map = src / "Data" / "SkillStatMap.lua"
    applied, skipped = [], []
    for e in entries:
        new, scope = e["new"], e["scope"]
        if not have:
            skipped.append(f"{new}: no Stats table for this build")
            continue
        if new not in have:
            skipped.append(f"{new} ({scope}): absent from this build's Stats")
            continue
        if scope == "SkillStatMap":
            targets = [(stat_map, 0, None)] if stat_map.is_file() else []
        elif scope.startswith("skill:"):
            secs = _skill_sections(src, scope[6:])
            with_map = [s for s in secs if "statMap = {" in s[0].read_bytes().decode("utf-8")[s[1]:s[2]]]
            plain = [s for s in secs if s[0].name != "SkillGemsExport.txt"]
            targets = with_map[:1] or plain[:1]
        else:
            skipped.append(f"{new}: unknown scope {scope}")
            continue
        if not targets:
            skipped.append(f"{new} ({scope}): no such file or template section")
            continue
        f, start, end = targets[0]
        text = f.read_bytes().decode("utf-8")
        nl = "\r\n" if "\r\n" in text else "\n"
        section = text[start:end] if end is not None else text
        if f'["{new}"]' in section:
            skipped.append(f"{new} ({scope}): already mapped")
            continue
        if e["from"]:
            # (the old entry: in the scope itself, else PoB's global map)
            body = _entry_body(section, e["from"])
            if body is None and stat_map.is_file():
                body = _entry_body(stat_map.read_bytes().decode("utf-8"), e["from"])
            if body is None:
                skipped.append(f"{new} ({scope}): PoB maps no {e['from']} to copy")
                continue
            body_lines = [ln.rstrip("\r") for ln in body.splitlines()]
            indent_from = len(body_lines[0]) - len(body_lines[0].lstrip("\t")) if body_lines else 1
            body_lines = [ln[indent_from:] if ln.startswith("\t" * indent_from) else ln.lstrip("\t") for ln in body_lines]
        else:
            body_lines = e["body"]
        tab = "" if scope == "SkillStatMap" else "\t"
        block = nl.join([f'{tab}["{new}"] = {{'] + [tab + "\t" + ln for ln in body_lines] + [f"{tab}}},"]) + nl
        if scope == "SkillStatMap":
            at = text.rstrip().rfind("}" + nl + "end") if text.rstrip().endswith("end") else -1
            if at < 0:
                skipped.append(f"{new}: {f.name} doesn't end in '}}' + 'end'")
                continue
            text = text[:at] + block + text[at:]
        else:
            m = re.search(r'^statMap = \{\r?\n', section, re.M)
            if m:
                pos = start + m.end()
                text = text[:pos] + block + text[pos:]
            else:
                m = re.search(r'^#set [^\r\n]*\r?\n', section, re.M)
                if not m:
                    skipped.append(f"{new} ({scope}): its section has no #set")
                    continue
                pos = start + m.end()
                text = text[:pos] + "statMap = {" + nl + block + "}," + nl + text[pos:]
        f.write_bytes(text.encode("utf-8"))
        applied.append(f"{scope}: {new}" + (f" (from {e['from']})" if e["from"] else ""))
    return applied, skipped


# (PBEXPORT9; ITEMS26's find, an UNDERCOUNT) PoB's Export/Scripts/bases.lua writes a weapon's damage per type as the
# base damage its hidden conversion implicit gives that type ("LightningMin = 25, LightningMax = 230") and THEN the
# hidden added min / max implicits as their own keys ("LightningMax = 67"): where one base has both for one type, the
# row holds that key twice and Lua keeps the last, so Runeforged Sturdy Crossbow came out Lightning 25-67 where the
# game's row is 25-297 (the converted 25-230 plus the added 0-67; checked: scratch/pbexport9/base_sweep.py, every
# 1.0 weapon row against the game's WeaponTypes and hidden implicits: that row is the only duplicate, in 27464856 and
# in PoB's own 0.5 data alike). The work copy's script is changed to write one sum per type.
BASES_DAMAGE_OLD = """			if conversion[type] ~= 0 then
				out:write(type, 'Min = ', math.floor(weaponType.DamageMin * conversion[type]), ', ', type, 'Max = ', math.floor(weaponType.DamageMax * conversion[type]), ', ')
			end
			if addedMin[type] ~= 0 then
				out:write(type, 'Min = ', addedMin[type], ', ')
			end
			if addedMax[type] ~= 0 then
				out:write(type,'Max = ', addedMax[type], ', ')
			end"""
BASES_DAMAGE_NEW = """			-- (PBEXPORT9, regen_pob_data.fix_bases_damage_sum) one key per type: converted base damage + hidden added
			if conversion[type] ~= 0 or addedMin[type] ~= 0 or addedMax[type] ~= 0 then
				local converted = conversion[type] ~= 0
				out:write(type, 'Min = ', (converted and math.floor(weaponType.DamageMin * conversion[type]) or 0) + addedMin[type], ', ',
					type, 'Max = ', (converted and math.floor(weaponType.DamageMax * conversion[type]) or 0) + addedMax[type], ', ')
			end"""


def fix_bases_damage_sum(src: Path) -> str:
    """Make the work copy's Export/Scripts/bases.lua write one summed Min / Max per damage type (the note above).
    Returns "fixed", "already" or "NOT FOUND" (PoB's script changed: look again before regenerating)."""
    script = src / "Export" / "Scripts" / "bases.lua"
    with open(script, encoding="utf-8", newline="") as f:  # (PoB's CRLF kept as it is)
        text = f.read()
    if BASES_DAMAGE_NEW in text or BASES_DAMAGE_NEW.replace("\n", "\r\n") in text:
        return "already"
    old = BASES_DAMAGE_OLD.replace("\n", "\r\n") if "\r\n" in text else BASES_DAMAGE_OLD
    if old not in text:
        return "NOT FOUND"
    new = BASES_DAMAGE_NEW.replace("\n", "\r\n") if "\r\n" in text else BASES_DAMAGE_NEW
    script.write_text(text.replace(old, new, 1), encoding="utf-8", newline="")
    return "fixed"


def fix_unique_templates(src: Path, tables: Path | None, fixes_file: Path | None = None) -> tuple[list[str], list[str]]:
    """(PBEXPORT3, RECHECK6 item 1, AUDIT85 A80-38) apply tools/pbexport/unique_mod_fixes.txt to the work copy's unique
    templates (src/Export/Uniques/*.lua), each fix only when its new mod id is a row of the build's Mods table. Idempotent.
    Returns (applied, skipped)."""
    fixes_file = fixes_file or TOOLS / "unique_mod_fixes.txt"
    path = tables / "Mods.json" if tables else None
    have = ({r.get("Id") for r in json.loads(path.read_text(encoding="utf-8")) if isinstance(r, dict)}
            if path and path.is_file() else set())
    applied, skipped = [], []
    udir = src / "Export" / "Uniques"
    for line in fixes_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        kind, _, rest = line.partition(" ")
        if kind == "rename":
            old, new = (x.strip() for x in rest.split("->", 1))
            if new not in have:
                skipped.append(f"rename {old}: {new} is not a Mods row of this build")
                continue
            pat = re.compile(r"^((?:\{[^}]*\})*)" + re.escape(old) + r"(?=[\[\r\n]|$)", re.M)
            for f in sorted(udir.glob("*.lua")):
                raw = f.read_bytes().decode("utf-8")
                text, n = pat.subn(lambda m: m.group(1) + new, raw)
                if n:
                    f.write_bytes(text.encode("utf-8"))
                    applied.append(f"{f.name}: {old} -> {new} ({n})")
        elif kind == "add":
            fname, name, after, new_line = (x.strip() for x in rest.split("|", 3))
            new_id = re.sub(r"^(?:\{[^}]*\})*", "", new_line).split("[")[0]
            if new_id not in have:
                skipped.append(f"add {name}: {new_id} is not a Mods row of this build")
                continue
            f = udir / fname
            raw = f.read_bytes().decode("utf-8")
            nl = "\r\n" if "\r\n" in raw else "\n"
            blocks = raw.split("]],[[")
            done = False
            for i, b in enumerate(blocks):
                rows = b.split(nl)
                if name not in [r.strip() for r in rows[:3]]:
                    continue
                if any(re.sub(r"^(?:\{[^}]*\})*", "", r).split("[")[0] == new_id for r in rows):
                    done = True  # already there (a reused --work)
                    break
                at = next((j for j, r in enumerate(rows) if re.sub(r"^(?:\{[^}]*\})*", "", r).split("[")[0] == after), None)
                if at is None:
                    break
                rows.insert(at + 1, new_line)
                blocks[i] = nl.join(rows)
                f.write_bytes("]],[[".join(blocks).encode("utf-8"))
                applied.append(f"{fname}: {name} + {new_line}")
                done = True
                break
            if not done:
                skipped.append(f"add {name}: unique or its line {after} not found in {fname}")
        else:
            skipped.append(f"unknown fix: {line}")
    return applied, skipped


RAW_ID_LINE = re.compile(r"^((?:\{[^}]*\})*)([A-Z][A-Za-z0-9_]*\d)(?:\[[^\]]*\])?\r?$")


def raw_id_unique_lines(src: Path, tables: Path | None) -> list[str]:
    """(PBEXPORT3, RECHECK6 item 1) the regenerated Data/Uniques lines that are a bare mod id (uModsToText found no worded
    row): PoB parses nothing from them. Listed in the manifest with why (not a Mods row of this build / the row shows
    nothing / not exported), never dropped."""
    mods = {}
    path = tables / "Mods.json" if tables else None
    stats = tables / "Stats.json" if tables else None
    if path and path.is_file():
        mods = {r.get("Id"): r for r in json.loads(path.read_text(encoding="utf-8")) if isinstance(r, dict)}
    stat_ids = ([r.get("Id") for r in json.loads(stats.read_text(encoding="utf-8"))] if stats and stats.is_file() else [])
    out = []
    for f in sorted((src / "Data" / "Uniques").glob("*.lua")):
        for n, line in enumerate(f.read_bytes().decode("utf-8", errors="replace").split("\n"), 1):
            m = RAW_ID_LINE.match(line)
            if not m or m.group(2) not in mods and not m.group(2).startswith("Unique"):
                continue
            row = mods.get(m.group(2))
            if row is None:
                why = "not a Mods row of this build"
            else:
                sids = [row.get(f"Stat{i}") for i in range(1, 9)]
                names = [stat_ids[i] for i in sids if isinstance(i, int) and i < len(stat_ids)]
                why = ("the row shows nothing (" + ", ".join(names) + ")" if names and
                       all(x.startswith("dummy_stat_display") for x in names) else "not exported (" + ", ".join(names) + ")")
            out.append(f"{f.name}:{n} {line.strip()}: {why}")
    return out


def guard_vaal_named_gems(src: Path) -> list[str]:
    """(PBEXPORT2, the 1.0 sweep, 11 Dec) PoB's Modules/Data.lua (1057-1059) treats EVERY gem whose id holds "Vaal" as a
    Vaal gem: data.gemGrantedEffectIdForVaalGemId[gem.secondaryGrantedEffectId] = gemId. 1.0's "Vaal Standard"
    (SkillGemCulturalBannerVaal) is a banner, not a Vaal gem, and has none: a nil index, so real PoB failed to boot on
    the overlay. PoB's code is never edited: such a gem gets secondaryGrantedEffectId = its own grantedEffectId (that
    field is read only by that loop, which then pairs the gem with itself; the pair table is read only for gems with
    vaalGem set: CalcTools.getGameIdFromGemName). Returns the gem ids guarded."""
    gems = src / "Data" / "Gems.lua"
    text = gems.read_bytes().decode("utf-8")
    done = []

    def fix(m: re.Match) -> str:
        block = m.group(0)
        if "secondaryGrantedEffectId" in block:
            return block
        g = re.search(r'^(\s*)grantedEffectId = "([^"]+)",(\r?\n)', block, re.M)
        if not g:
            return block
        done.append(m.group(1))
        line = f'{g.group(1)}secondaryGrantedEffectId = "{g.group(2)}", -- (PBEXPORT2) PoB reads every "Vaal" id as a Vaal gem{g.group(3)}'
        return block[:g.end()] + line + block[g.end():]

    text = re.sub(r'^\t\["([^"]*Vaal[^"]*)"\] = \{.*?^\t\},?', fix, text, flags=re.M | re.S)
    if done:
        gems.write_bytes(text.encode("utf-8"))
    return done


# (PBEXPORT2, AUDIT80 A80-22) constants a build no longer keeps in its tables but STATES in its own keyword popups:
# {Misc.lua key: (KeywordPopups Id, a pattern whose group 1 is the value)}. 1.0 (27312575): KeywordPopups Trap "By
# default: ... Your Trap [Limit] is 5" (0.5's popup has no limit line; 1.0 adds +1 / +2 trap-limit item mods).
POPUP_CONSTANTS = {"base_number_of_traps_allowed": ("Trap", r"Your Trap \[Limit\] is (\d+)")}


def popup_constants(tables: Path | None) -> dict[str, tuple[str, str]]:
    """{key: (value, citation)} for POPUP_CONSTANTS found in <tables>/KeywordPopups.json (none without the table)."""
    path = tables / "KeywordPopups.json" if tables else None
    if not path or not path.is_file():
        return {}
    rows = {r.get("Id"): r for r in json.loads(path.read_text(encoding="utf-8")) if isinstance(r, dict)}
    out = {}
    for key, (popup, pattern) in POPUP_CONSTANTS.items():
        text = " ".join(str(v) for v in (rows.get(popup) or {}).values() if isinstance(v, str))
        if m := re.search(pattern, text):
            out[key] = (m.group(1), f"KeywordPopups {popup}: {m.group(0)!r}")
    return out


# (PBEXPORT2, 11 Dec) 1.0 grants the shields', targes' / bucklers' and traps' own skills through display-only implicit Mods
# (no stat, no text: Mods.Stat1 None), where 0.5 used ItemInherentSkills, which PoB's bases.lua turns into "Grants Skill:"
# lines. PoB's script special-cases only the spear's (SpearImplicitDisplaySpearThrow1), so on the 1.0 overlay no shield
# granted Raise Shield (0 "Grants Skill" lines in Bases/shield.lua; PoB's own: 200) and no targe Parry, no trap Shrapnel
# Trap (checked on 27312575: Mods *ImplicitDisplay*: these four + the spear's; 0.5 has only the spear's; bases carrying
# them: 103 shields, 98 targes / bucklers, 22 traps, 23 swords). Each display mod -> the skill PoB's 1.0 data names for its
# granted effect (overlay Gems.lua: ShieldBlockPlayer "Raise Shield", ParryPlayer "Parry", ShrapnelTrapThrowPlayer
# "Shrapnel Trap"). NOT added: SwordImplicitDisplayOffHandParry1 (ActiveSkills parry_sword, GrantedEffects
# ParrySwordPlayer: PoB's 1.0 data has no gem or skill for it, and "Grants Skill: Parry" would give a sword the targe's
# Parry in either hand): an UNDERCOUNT for dual-wielded swords, named in the manifest.
DISPLAY_SKILLS = {"ShieldImplicitDisplayRaiseShield1": "Raise Shield", "BucklerImplicitDisplayParry1": "Parry",
                  "TrapImplicitDisplayShrapnelTrap1": "Shrapnel Trap"}
DISPLAY_SKILLS_LEFT_OUT = {"SwordImplicitDisplayOffHandParry1": "the sword's off-hand Parry (ParrySwordPlayer): not in "
                                                                "PoB's data"}


def display_skill_implicits(src: Path, tables: Path) -> dict[str, int]:
    """Add "Grants Skill: <name>" to each exported base (src/Data/Bases/*.lua) whose row in this build's BaseItemTypes
    carries a DISPLAY_SKILLS implicit mod, after its own implicit lines (as PoB's bases.lua places a granted skill).
    Returns {skill name: bases given it}. Idempotent (a base already carrying the line is left alone)."""
    mods = json.loads((tables / "Mods.json").read_text(encoding="utf-8"))
    rows = json.loads((tables / "BaseItemTypes.json").read_text(encoding="utf-8"))
    by_index = {i: m.get("Id") for i, m in enumerate(mods) if isinstance(m, dict)}
    grants: dict[str, str] = {}
    for row in rows:
        keys = row.get("Implicit_Mods") or row.get("Implicit_ModsKeys") or []
        for key in keys:
            key = key.get("index") if isinstance(key, dict) else key
            skill = DISPLAY_SKILLS.get(by_index.get(key))
            if skill and row.get("Name"):
                grants[row["Name"]] = skill
    added: dict[str, int] = {}
    block = re.compile(r'^itemBases\["((?:[^"\\]|\\.)*)"\] = \{\n(.*?)^\}', re.M | re.S)
    for path in sorted((src / "Data" / "Bases").glob("*.lua")):
        raw = path.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw  # (PoB's export writes CRLF on Windows: kept as found)
        text = raw.replace("\r\n", "\n")

        def fix(m: re.Match) -> str:
            name, body = m.group(1), m.group(2)
            skill = grants.get(name)
            line = f"Grants Skill: {skill}" if skill else None
            if not line or line in body:
                return m.group(0)
            added[skill] = added.get(skill, 0) + 1
            imp = re.search(r'^\timplicit = "(.*)",\n', body, re.M)
            if imp:
                body = body[:imp.start()] + f'\timplicit = "{imp.group(1)}\\n{line}",\n' + body[imp.end():]
            else:
                at = body.find("\timplicitModTypes = ")
                at = at if at >= 0 else len(body)
                body = body[:at] + f'\timplicit = "{line}",\n' + body[at:]
            return f'itemBases["{name}"] = {{\n{body}}}'

        new = block.sub(fix, text)
        if new != text:
            path.write_bytes((new.replace("\n", "\r\n") if crlf else new).encode("utf-8"))
    return added


# (PBEXPORT2, AUDIT83 A80-30) 1.0 replaced Total Attack Time with Added Attack Time (1.0.0 line 852). The game files hold it
# per granted effect in GrantedEffectsPerLevel's unnamed column 23 (ms; checked on 27312575: BoneshatterPlayer 450,
# EarthquakePlayer 200, WhirlingAssaultPlayer 1500, one value at every level for each of the 35 *Player effects that
# have one), but PoB's skills.lua has no column for it, so the overlay's skills carried no added time and over the
# overlay models.added_attack_time_1_0 (which corrects PoB's 0.5 Total Attack Time) finds nothing to correct: every such
# skill attacked too fast (Boneshatter ~x1.5). Written here as PoB's own stat additional_weapon_base_attack_time_ms
# (SkillStatMap 603: Speed BASE / 1000 on attacks, summed into the base time before the speed division, the 1.0 rule)
# into each stat set's constantStats of the skill, so PoB counts it itself and the model's correction stays off (its
# tells read 1.0 data). A skill whose value differs by level is left alone and listed (none on 27312575).
ADDED_TIME_COLUMNS = ("AddedAttackTime", "_unnamed23")


def added_attack_times(src: Path, tables: Path) -> tuple[dict[str, int], list[str]]:
    """{granted effect id: ms} written into src/Data/Skills/*.lua, and the ids left alone (value varies by level).
    Idempotent."""
    effects = json.loads((tables / "GrantedEffects.json").read_text(encoding="utf-8"))
    levels = json.loads((tables / "GrantedEffectsPerLevel.json").read_text(encoding="utf-8"))
    seen: dict[str, set] = {}
    for row in levels:
        value = next((row[c] for c in ADDED_TIME_COLUMNS if row.get(c)), 0)
        ge = row.get("GrantedEffect")
        ge = ge.get("index") if isinstance(ge, dict) else ge
        if value and isinstance(ge, int) and ge < len(effects):
            seen.setdefault(effects[ge]["Id"], set()).add(int(value))
    times = {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}
    varies = sorted(k for k, v in seen.items() if len(v) > 1)
    written: dict[str, int] = {}
    head = re.compile(r'^skills\["([^"]+)"\] = \{$', re.M)
    for path in sorted((src / "Data" / "Skills").glob("*.lua")):
        raw = path.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw
        text = raw.replace("\r\n", "\n")
        heads = list(head.finditer(text))
        out, last = [], 0
        for k, m in enumerate(heads):
            ms = times.get(m.group(1))
            end = heads[k + 1].start() if k + 1 < len(heads) else len(text)
            if not ms:
                continue
            block = text[m.start():end]
            if '"additional_weapon_base_attack_time_ms"' in block:
                continue
            new = block.replace("\t\t\tconstantStats = {\n",
                                f'\t\t\tconstantStats = {{\n\t\t\t\t{{ "additional_weapon_base_attack_time_ms", {ms} }},\n')
            if new != block:
                written[m.group(1)] = ms
                out.append(text[last:m.start()] + new)
                last = end
        if out:
            text = "".join(out) + text[last:]
            path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
    return written, varies


def keep_read_constants(src: Path, vendor_src: Path | None = None, tables: Path | None = None) -> list[str]:
    """(PBEXPORT2, the 1.0 sweep, 11 Dec) Data/Misc.lua's constant tables (data.characterConstants, data.gameConstants
    ...) are regenerated from the game; a key the new build DROPPED but PoB's code still reads becomes nil (1.0:
    CalcSetup.lua 989-990 reads characterConstants base_number_of_traps_allowed / base_number_of_remote_mines_allowed, so
    ModDB.lua:152 failed on a nil value and real PoB couldn't boot). Such a key keeps PoB's own (0.5) value, marked in the
    file and returned as "table.key = value": a LABELLED ASSUMPTION (the new build's own value is UNVERIFIED), never a 0."""
    vendor_src = vendor_src or VENDOR_POB / "src"
    misc = src / "Data" / "Misc.lua"
    text = misc.read_bytes().decode("utf-8")
    old = (vendor_src / "Data" / "Misc.lua").read_bytes().decode("utf-8")
    code = "\n".join(p.read_bytes().decode("utf-8", errors="replace")
                     for d in ("Modules", "Classes") for p in (vendor_src / d).glob("*.lua"))
    table_re = re.compile(r"^(data\.\w+) = \{\r?\n(.*?)^\}", re.M | re.S)
    entry_re = re.compile(r'^\t\["([^"]+)"\] = (.*?),\r?$', re.M)
    kept = []
    for m in table_re.finditer(old):
        name = m.group(1)
        new = re.search(r"^" + re.escape(name) + r" = \{\r?\n(.*?)^\}", text, re.M | re.S)
        if not new:
            continue
        have = set(re.findall(r'^\t\["([^"]+)"\] = ', new.group(1), re.M))  # (any line, a commented one too)
        add = [(k, v) for k, v in entry_re.findall(m.group(2)) if k not in have and f'"{k}"' in code]
        if not add:
            continue
        nl = "\r\n" if "\r\n" in new.group(1) else "\n"
        stated = popup_constants(tables)  # (A80-22) the build's own value, where its popups state one
        lines, done = "", []
        for k, v in add:
            if k in stated:
                value, cite = stated[k]
                lines += f'\t["{k}"] = {value}, -- (PBEXPORT2) not in this build\'s tables; the game states it: {cite}{nl}'
                done.append(f"{name}.{k} = {value} (the game's {cite})")
            else:
                lines += f'\t["{k}"] = {v}, -- (PBEXPORT2) not in this build\'s data; PoB\'s own value kept (PoB reads it){nl}'
                done.append(f"{name}.{k} = {v}")
        text = text[:new.end(1)] + lines + text[new.end(1):]
        kept += done
    if kept:
        misc.write_bytes(text.encode("utf-8"))
    return kept


def export_check(result: int, stubs: bool, mapped: str) -> bool:
    """(PBEXPORT2, AUDIT78) The manifest's checks.export: every script ok and no file missing (result 0) and, with stubs,
    the stub classification ran ("ok": A67-136). The build's live.json (A67-137) is NOT baked in here: an export made
    before RELEASE_DAY step 1 wrote it would otherwise stay failed for good; data10.checks_passed reads its presence at
    every ask instead (regen only warns)."""
    return result == 0 and (not stubs or mapped == "ok")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True, type=Path)
    ap.add_argument("--game", type=Path, default=STEAM)
    # (PBEXPORT5, RESILIENCE) a saved raw copy of the build (data/game-<build>/raw) instead of the install, and its id
    ap.add_argument("--raw", type=Path, help="read the game's raw files from this saved copy, never from --game")
    ap.add_argument("--build", help="the game build id (default: --raw's build.txt, else the install's appmanifest)")
    ap.add_argument("--label", help="overlay label (default: game-<Steam build id>)")
    ap.add_argument("--schema", type=Path, help="a dat-schema schema.min.json: fix PoB layouts that no longer fit")
    ap.add_argument("--align", type=Path, default=TOOLS / "spec_align_0_5.json")
    ap.add_argument("--no-stubs", action="store_true")
    ap.add_argument("--no-publish", action="store_true")
    ap.add_argument("--no-current", action="store_true", help="publish without naming it in current.txt (rehearsals)")
    ap.add_argument("--skip-base-extract", action="store_true")
    ap.add_argument("--rounds", type=int, default=4)
    ap.add_argument("--old-bases", type=Path, default=ROOT / "data" / "snapshot-26744644" / "tables" / "BaseItemTypes.json",
                    help="BaseItemTypes of the build PoB's unique templates were written for (base renames)")
    ap.add_argument("scripts", nargs="*", default=["all"])
    a = ap.parse_args()
    work = a.work.resolve()
    if "vendor" in [p.lower() for p in work.parts]:
        raise SystemExit("refusing: --work is inside the shared vendor checkout")
    if NODE is None:
        raise SystemExit("no portable Node.js under tools/node (here or in the main checkout)")
    started = time.time()
    work.mkdir(parents=True, exist_ok=True)
    src = fresh_src(work)
    ggpk = work / "ggpk"
    ggpk.mkdir(exist_ok=True)

    if not a.skip_base_extract:
        lst = work / "base_list.json"
        lst.write_text(json.dumps(needed_lists(src)))
        if extract(a, ggpk, lst):
            return 2
    link_ggpk(src, ggpk)

    spec_args = []
    if a.schema:
        if run([sys.executable, "-X", "utf8", TOOLS / "schema_check.py", "--spec", src / "Export" / "spec.lua",
                "--ggpk", ggpk, "--schema", a.schema, "--out", work / "schema_check.json"]) not in (0, 1):
            return 3
        if run([sys.executable, "-X", "utf8", TOOLS / "spec_from_schema.py", "--spec", src / "Export" / "spec.lua",
                "--ggpk", ggpk, "--schema", a.schema, "--align", a.align, "--out", work / "spec_fixed.lua",
                "--report", work / "spec_fix.json"]):
            return 3
        spec_args = ["--spec", work / "spec_fixed.lua"]

    # (PBEXPORT2) bases the new build renamed, rewritten in the work copy's unique templates (PoB keeps 0.5 names)
    build_now = the_build(a)
    new_bases = next((p for p in (ROOT / "data" / f"game-{build_now}" / "tables" / "BaseItemTypes.json",
                                  ROOT / "data" / f"snapshot-{build_now}" / "tables" / "BaseItemTypes.json") if p.is_file()),
                     None)
    renamed = []
    if new_bases and a.old_bases.is_file():
        pairs = base_renames(a.old_bases, new_bases)
        now = rename_unique_bases(src, pairs)
        renamed = renames_in_effect(src, pairs)  # the manifest lists every rename the templates carry, not just this run's
        print(f"PBEXPORT2 base renames in the unique templates: {len(renamed)} ({len(now)} made in this run)"
              + (" (" + "; ".join(renamed[:6]) + ")" if renamed else ""), flush=True)
    else:
        print(f"PBEXPORT2 base renames: not checked (no BaseItemTypes for build {build_now} or {a.old_bases})", flush=True)
    # (PBEXPORT2, ruling 3) base export rules whose abstract item the build moved (1.0's traps): start from PoB's own rules
    # (the work copy's first commit) so a reused --work lists every move in the manifest
    subprocess.run(["git", "-C", str(work), "checkout", "HEAD", "--", "src/Export/Bases"], creationflags=NO_WINDOW,
                   capture_output=True, check=True)
    base_moves, base_unmatched = rematch_bases(src, new_bases, a.old_bases) if new_bases else ([], ["not checked: no BaseItemTypes"])
    print(f"PBEXPORT2 base export rules moved to the build's abstract items: {len(base_moves)}"
          + (" (" + "; ".join(base_moves) + ")" if base_moves else "")
          + (f"; WARNING unmatched: {'; '.join(base_unmatched)}" if base_unmatched else ""), flush=True)

    # (PBEXPORT3, RECHECK6 / AUDIT85 A80-38) unique template rows the build replaced or added (unique_mod_fixes.txt)
    unique_fixed, unique_fix_skipped = fix_unique_templates(src, new_bases.parent if new_bases else None)
    print(f"PBEXPORT3 unique template fixes: {len(unique_fixed)}" + (" (" + "; ".join(unique_fixed) + ")" if unique_fixed else "")
          + (f"; skipped: {'; '.join(unique_fix_skipped)}" if unique_fix_skipped else ""), flush=True)
    # (PBEXPORT9) one summed damage key per type in a weapon row (fix_bases_damage_sum's note)
    bases_sum = fix_bases_damage_sum(src)
    print(f"PBEXPORT9 bases.lua damage sum: {bases_sum}" + (" WARNING: PoB's bases.lua changed, the fix wasn't applied"
                                                           if bases_sum == "NOT FOUND" else ""), flush=True)

    # (MON1, U325) the monsters after the skills: a monster skill the other templates name by then needs no block of its own
    pre = [] if a.no_stubs else [(TOOLS / "stub_new_skills.lua").as_posix(), (TOOLS / "stub_new_monsters.lua").as_posix()]
    # (GEMMAP1) the hand statMaps for stub gems, re-applied on every regeneration
    # (PBEXPORT2) PoB's hand blocks carried to the ids a build renamed (stub_new_skills.lua reads it)
    env = dict(os.environ, PBEXPORT1_STUB_STATMAPS=str(TOOLS / "stub_statmaps.txt"),
               PBEXPORT2_SKILL_RENAMES=str(TOOLS / "skill_renames.txt"),
               MON1_LEAGUE_PLACES=str(TOOLS / "monster_places.txt"))
    env.pop("PBEXPORT1_STUB_BORROW", None)
    if not a.no_stubs:
        # (PBEXPORT2) stub_new_skills.lua rewrites the work copy's skill templates in place (its stub section, the blocks
        # it drops or carries): start each run from PoB's own (the work copy's first commit is vendor's src), so a reused
        # --work still holds the blocks skill_renames.txt carries. (MON1) stub_new_monsters.lua the monster list too
        subprocess.run(["git", "-C", str(work), "checkout", "HEAD", "--", "src/Export/Skills", "src/Export/Minions"],
                       creationflags=NO_WINDOW, capture_output=True, check=True)
    # (PBEXPORT4) no export script writes Data/SkillStatMap.lua: start from PoB's own (the work copy's first commit), so
    # a reused --work gets the renames below once
    subprocess.run(["git", "-C", str(work), "checkout", "HEAD", "--", "src/Data/SkillStatMap.lua"],
                   creationflags=NO_WINDOW, capture_output=True, check=True)
    # (PBEXPORT3, AUDIT85 A80-40) PoB's statMap keys for stats the build renamed (idempotent on a reused --work)
    stat_renamed, stat_rename_skipped = apply_stat_renames(src, a.old_bases.parent if a.old_bases.is_file() else None,
                                                           new_bases.parent if new_bases else None)
    print(f"PBEXPORT3 statMap keys moved to the stats the build renamed: {len(stat_renamed)}"
          + (" (" + "; ".join(stat_renamed) + ")" if stat_renamed else "")
          + (f"; skipped: {'; '.join(stat_rename_skipped)}" if stat_rename_skipped else ""), flush=True)
    # (PBEXPORT4, AUDIT85 A80-43) statMap entries for the stats the build put in place of one PoB maps
    stat_maps_added, stat_maps_skipped = apply_stat_maps_10(src, new_bases.parent if new_bases else None)
    print(f"PBEXPORT4 statMap entries added for the build's replacement stats: {len(stat_maps_added)}"
          + (" (" + "; ".join(stat_maps_added) + ")" if stat_maps_added else "")
          + (f"; skipped: {'; '.join(stat_maps_skipped)}" if stat_maps_skipped else ""), flush=True)
    # (PBEXPORT5, AUDIT87 A80-45) the 0.5 -> 1.0 stat renames our own readers' 0.5 ids are answered with (bridge.lua)
    bridge_renames, bridge_renames_skipped = write_bridge_stat_renames(src, new_bases.parent if new_bases else None)
    print(f"PBEXPORT5 stat renames for our readers (Data/{BRIDGE_RENAMES_FILE}): {len(bridge_renames)}"
          + (f"; skipped: {'; '.join(bridge_renames_skipped)}" if bridge_renames_skipped else ""), flush=True)
    result = 0
    absent = []  # (PBEXPORT2) files a script asks for that the game itself doesn't hold (PoB's own export can't have them)
    for rnd in range(1, a.rounds + 2):
        log = work / f"export_round{rnd}.log"
        rc = run([sys.executable, "-X", "utf8", TOOLS / "run_export.py", "--src", src, *spec_args, *pre, *a.scripts],
                 log, env)
        miss = missing_from(log)
        print(f"round {rnd}: exit {rc}, {len(miss)} files asked for and missing", flush=True)
        if not miss or rnd > a.rounds:
            result = 0 if (rc == 0 and not miss) else 3
            break
        lst = work / f"missing_round{rnd}.json"
        lst.write_text(json.dumps({"files": miss, "skipExisting": True}))
        if extract(a, ggpk, lst):
            return 2
        still = json.loads((ggpk / "extract-report.json").read_text())["missing"]
        if len(still) == len(miss):
            absent = sorted(still)
            print(f"none of the {len(miss)} missing files are in the game; stopping (manifest absent_from_game: "
                  f"{', '.join(absent[:5])})", flush=True)
            result = 3 if rc else 0
            break
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("[") or "ERROR" in line or line.startswith(("PBEXPORT1 stubs", "GEMMAP1", "MON1")):
            print(line)

    # (PBEXPORT3, the 27331740 regen in a fresh --work) Run All's order puts uModsToText BEFORE bases, so each round's
    # unique text loads the PREVIOUS round's Data/Bases: in a fresh work folder round 3's bases stopped at a trap .it file
    # not yet extracted, and round 4's uModsToText failed on that half-written traptool.lua although round 4's own bases
    # came out whole (a reused --work hid it). When the last round's only failed script is uModsToText and its bases are
    # ok, run uModsToText once more alone, over the finished bases.
    text = log.read_text(encoding="utf-8", errors="replace")
    failed = set(re.findall(r"^\[(.+?)\] error", text, re.M))
    if failed == {"uModsToText"} and re.search(r"^\[bases\] ok", text, re.M) and "uModsToText" not in a.scripts:
        again = work / "export_uniques_again.log"
        rc_u = run([sys.executable, "-X", "utf8", TOOLS / "run_export.py", "--src", src, *spec_args, "uModsToText"],
                   again, env)
        again_text = again.read_text(encoding="utf-8", errors="replace")
        ok = rc_u == 0 and not re.search(r"^\[uModsToText\] error", again_text, re.M)
        print(f"PBEXPORT3 uModsToText re-run over the finished bases: {'ok' if ok else 'failed'} (exit {rc_u})", flush=True)
        for line in again_text.splitlines():
            if line.startswith("[") or "ERROR" in line:
                print(line)
        if ok:
            log = again  # (the Uniques check below reads the re-run's log)
            if result == 3 and (not miss or absent):
                result = 0  # (the round's one failure was this script; the files it missed aren't in the game)

    # (PBEXPORT2) uModsToText writes Data/Uniques/<type>.lua one by one; if it fails midway the overlay must not carry
    # a half-written file: put PoB's own back (the work copy's first commit is vendor's src)
    if re.search(r"^\[uModsToText\] error", log.read_text(encoding="utf-8", errors="replace"), re.M):
        subprocess.run(["git", "-C", str(work), "checkout", "HEAD", "--", "src/Data/Uniques"], creationflags=NO_WINDOW,
                       capture_output=True)
        print("PBEXPORT2: uModsToText failed: src/Data/Uniques restored to PoB's own", flush=True)
    mapped = "not run"  # (PBEXPORT2) the borrowed-statMap pass, recorded in the manifest
    if not a.no_stubs and (work / "pbexport1_stubs.tsv").is_file():
        # (GEMMAP1) classify the stubs (what calculates, what needs a hand: <work>/gemmap1_classes.tsv, ranked;
        # per stat: gemmap1_stats.tsv), write the borrowed statMaps, and re-export the skills with them
        borrow = work / "gemmap1_borrow.txt"
        if run([VENV_PY, "-X", "utf8", TOOLS / "classify_stubs.py", "--src", src,
                "--emit-borrow", borrow]) == 0 and borrow.is_file():
            env["PBEXPORT1_STUB_BORROW"] = str(borrow)
            log = work / "export_borrow.log"
            rc = run([sys.executable, "-X", "utf8", TOOLS / "run_export.py", "--src", src, *spec_args, *pre, "skills"],
                     log, env)
            for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("[") or "ERROR" in line or line.startswith(("PBEXPORT1 stubs", "GEMMAP1", "MON1")):
                    print(line)
            if rc:
                result = 3
            mapped = "failed (skills re-export)" if rc else "ok"
            run([VENV_PY, "-X", "utf8", TOOLS / "classify_stubs.py", "--src", src])  # the final classes
        else:
            mapped = "failed (classify_stubs.py): the stubs carry the hand statMaps only"
            print("GEMMAP1 WARNING: classify_stubs.py failed; the stubs carry the hand statMaps only (manifest "
                  "stub_mappings says so)")

    # (PBEXPORT2) the SkillType names the regenerated skills use that PoB's hand-kept enum lacks (else PoB can't boot)
    # no export script writes Data/Global.lua: start from PoB's own (the work copy's first commit), so a reused --work
    # lists every added name in the manifest, not just this run's (the base_renames gap again)
    subprocess.run(["git", "-C", str(work), "checkout", "HEAD", "--", "src/Data/Global.lua"], creationflags=NO_WINDOW,
                   capture_output=True, check=True)
    type_aliases = renamed_skill_types(a.old_bases.parent if a.old_bases.is_file() else None,
                                       new_bases.parent if new_bases else None)
    # (PBEXPORT3, the manager 23:51) aliases by meaning, where no carrier overlap decides (MEANING_ALIASES)
    by_meaning = meaning_aliases(a.old_bases.parent if a.old_bases.is_file() else None,
                                 new_bases.parent if new_bases else None, type_aliases)
    type_aliases = {**type_aliases, **{n: v["old"] for n, v in by_meaning.items()}}
    print(f"PBEXPORT3 SkillType aliases by meaning (BEST JUDGMENT): {by_meaning}", flush=True)
    new_types = extend_skill_types(src, type_aliases)
    types_unmatched = gone_types_pob_reads(src, a.old_bases.parent if a.old_bases.is_file() else None,
                                           new_bases.parent if new_bases else None, type_aliases)
    print(f"PBEXPORT3 SkillType names PoB's code tests that the build removed with no rename found (tests never fire): "
          f"{types_unmatched}", flush=True)
    print(f"PBEXPORT2 SkillType names the build renamed (aliases, same value): {type_aliases}", flush=True)
    print(f"PBEXPORT2 SkillType names added to Data/Global.lua: {len(new_types)}"
          + (" (" + ", ".join(new_types) + ")" if new_types else ""), flush=True)
    constants_kept = keep_read_constants(src, tables=new_bases.parent if new_bases else None)
    display_skills = display_skill_implicits(src, new_bases.parent) if new_bases else {}
    added_times, added_times_vary = added_attack_times(src, new_bases.parent) if new_bases else ({}, [])
    print(f"PBEXPORT2 1.0 Added Attack Times written as additional_weapon_base_attack_time_ms: {len(added_times)} skills"
          + (f"; WARNING left alone (value varies by level): {', '.join(added_times_vary)}" if added_times_vary else ""),
          flush=True)
    print(f"PBEXPORT2 skills 1.0 grants through display-only implicit mods, written as 'Grants Skill:' lines: "
          f"{display_skills} (left out: {'; '.join(DISPLAY_SKILLS_LEFT_OUT.values())})", flush=True)
    print(f"PBEXPORT2 constants this build dropped that PoB reads, PoB's value kept (UNVERIFIED for this build): "
          f"{len(constants_kept)}" + (" (" + "; ".join(constants_kept) + ")" if constants_kept else ""), flush=True)
    vaal_guarded = guard_vaal_named_gems(src)
    raw_unique = raw_id_unique_lines(src, new_bases.parent if new_bases else None)
    print(f"PBEXPORT3 unique lines left as a bare mod id (PoB parses nothing): {len(raw_unique)}"
          + (" (" + "; ".join(raw_unique) + ")" if raw_unique else ""), flush=True)
    print(f"PBEXPORT2 'Vaal'-named gems that aren't Vaal gems, guarded for PoB's Data.lua: {len(vaal_guarded)}"
          + (" (" + ", ".join(vaal_guarded) + ")" if vaal_guarded else ""), flush=True)

    if not a.no_publish:
        from builder.pob import data10

        label = a.label
        build = the_build(a)  # (PBEXPORT5: --build / --raw's build.txt / the install's appmanifest)
        label = label or f"game-{build}"
        # (PBEXPORT2, AUDIT78 A67-137) The search offers a stub-added gem only when data/game-<build>/live.json marks it
        # live (data10.stub_gems_not_live): with no live.json for THIS build every new gem stays out, silently. RELEASE_DAY
        # step 1 (builder.data.gamefiles on the same install) writes it; this run must come after.
        live = data10.live_json_path(build)
        if not a.no_stubs and not live.is_file():
            print(f"PBEXPORT2 WARNING: no {live} (RELEASE_DAY step 1, `uv run python -m builder.data.gamefiles`, must run "
                  "BEFORE this overlay can pass data10.checks_passed): until then every stub-added gem stays out of the search",
                  flush=True)
        # (AUDIT78 A67-136) a failed stub classification fails the export check: the borrowed statMaps are missing
        export_ok = export_check(result, not a.no_stubs, mapped)
        # (PBEXPORT2, 11 Dec 18:06: Steam moved the install to 27327997 before RELEASE_DAY step 1 ran for it) without this
        # build's tables every table-based step above is skipped (base renames, trap rule, display-skill grants, Added
        # Attack Times, skill-type aliases, popup constants): the overlay is PoB's export alone, so the export check fails
        if new_bases is None:
            export_ok = False
            print(f"PBEXPORT2 ERROR: no data/game-{build_now}/tables (RELEASE_DAY step 1 for this build): the table-based "
                  "steps were skipped; checks.export = failed", flush=True)
        # (PBEXPORT2, AUDIT80 A80-13 (b)) the columns spec_from_schema kept at PoB's own type (a same-size type change
        # would be read the 0.5 way): listed so each can be checked (1.0: SkillTotem, StatInterpolations, ObjectSize)
        try:
            kept_types = json.loads((work / "spec_fix.json").read_text(encoding="utf-8")).get("kept_pob_types", [])
        except (OSError, ValueError):
            kept_types = []
        pob_head = subprocess.run(["git", "-C", str(VENDOR_POB), "rev-parse", "--short", "HEAD"], capture_output=True,
                                  text=True, creationflags=NO_WINDOW).stdout.strip()
        out = data10.publish(src, label, {
            "game_build": build, "game": str(a.raw) if a.raw else str(a.game), "raw": bool(a.raw), "pob_commit": pob_head, "made": time.strftime("%Y-%m-%d %H:%M"),
            "spec": "dat-schema fixed (" + str(a.schema) + ")" if a.schema else "PoB's own spec.lua",
            "stubs": not a.no_stubs, "stub_mappings": mapped, "absent_from_game": absent, "base_renames": renamed, "skill_types_added": new_types, "skill_type_aliases": type_aliases, "skill_types_gone_unmatched": types_unmatched, "skill_type_aliases_by_meaning": by_meaning, "stat_renames": stat_renamed, "unique_template_fixes": unique_fixed, "unique_template_fixes_skipped": unique_fix_skipped, "unique_lines_bare_id": raw_unique, "stat_renames_skipped": stat_rename_skipped, "stat_maps_10": stat_maps_added, "stat_maps_10_skipped": stat_maps_skipped, "bridge_stat_renames": bridge_renames, "bridge_stat_renames_skipped": bridge_renames_skipped,"vaal_named_gems_guarded": vaal_guarded, "constants_kept_from_pob": constants_kept, "kept_pob_types": kept_types, "base_matches_moved": base_moves, "base_matches_unmatched": base_unmatched, "display_skill_implicits": display_skills, "display_skills_left_out": DISPLAY_SKILLS_LEFT_OUT, "added_attack_times": added_times, "added_attack_times_vary": added_times_vary, "scripts": a.scripts, "exit": result,
            # the export check (builder.pob.data10.checks_passed): every script ok and 0 files missing; the sweep check
            # is recorded separately (python -m builder.pob.data10 sweep <label> <report>)
            "checks": {"export": "ok" if export_ok else "failed", "sweep": None}}, make_current=not a.no_current)
        if result == 0 and not export_ok:
            result = 3  # (A67-136: a clean export whose stub mappings are missing isn't clean)
        files = json.loads((out / "manifest.json").read_text(encoding="utf-8"))["files"]
        print(f"published {len(files)} files to {out} ({'NOT current: --no-current' if a.no_current else 'current'}); "
              f"engines use it under the 1.0 rules with POE2_POB_DATA=1.0"
              f"{' once it is named in current.txt' if a.no_current else ''}; by default only after the sweep AND the "
              f"manager's approval marker (data/pob-data-1_0/APPROVED, builder.pob.data10.approved)")
    print(f"done in {time.time() - started:.0f} s, exit {result}")
    return result


if __name__ == "__main__":
    sys.exit(main())
