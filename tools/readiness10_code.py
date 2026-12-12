"""GAP2's release-day check: where OUR code still names 0.5 things the new game data no longer has.

    python -X utf8 tools/readiness10_code.py --out <dir> [--old-game data/game-<0.5>] [--new-game data/game-<1.0>]
        [--old-tree <GGG data.json>] [--new-tree <GGG data.json>] [--new-uniques <tsv>] [--new-lines <txt> ...]

A name, id or wording the code keys on that the new game lacks fails SILENTLY: a table row stops applying, a model
stops firing, a ledger translation stops matching (the PoB gap it closed comes back), a legality rule stops refusing.
This tool lists every such place, from what the two data sides say, so the owners can fix them in minutes:

1. names.tsv: every string literal in builder/, engine/*.lua, tools/*.py, ledger/entries, benchmarks/user_requests and
   builder/data/*.yaml|json that is exactly a 0.5 name or id (gem, unique, passive node, base type, granted effect,
   mod id, stat id) that the new side does NOT have. Each row says whether renames_1_0.yaml knows its new name and
   whether the same file already names the new one too (then the place is probably handled).
   A name inside a longer string (a regex, a sentence) is not seen: the counts are floors.
2. ledger.tsv: every ledger entry whose `match` matched a 0.5 line of a source (the passive tree; a unique the new side
   publishes) and matches no new line of that source (a reworded line: the entry is dead and its PoB gap is back).
   `gem_stat` entries are checked against the stat ids instead.
3. paths.tsv: code that hard-paths one data version (data/game-<build>, data/pob-<commit>, TreeData/0_5).
4. summary.md: counts per check and kind, the top files, and what each side held (a kind the new side doesn't give is
   NOT compared, and the summary says so: no silent "0 found").

Sides. The old side is the newest data/game-* export (or --old-game) plus GGG's 0.5 tree export; the new side is
whatever you give: --new-game (tomorrow's 1.0 export: every kind), --new-tree (GGG's 1.0 tree export: node names and
node text), --new-uniques (RESEARCH106's uniques_1_0.tsv: unique names and their published lines), --new-lines (any
file of 1.0 lines, one per line, compared as source "lines"). renames_1_0.yaml's renames are always read.
Release day: `python -X utf8 tools/readiness10_code.py --new-game data/game-<1.0 build> --new-tree <launch data.json>
--out scratch/manager/r10/gaps10/out-<build>` (GAP2, 10 Dec).
"""

from __future__ import annotations

import argparse
import ast
import csv
import difflib
import io
import json
import re
import sys
import tokenize
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RENAMES = ROOT / "builder" / "data" / "renames_1_0.yaml"
SCAN_DIRS = ("builder", "engine", "tools", "ledger/entries", "benchmarks/user_requests")
SCAN_SUFFIX = {".py", ".lua", ".yaml", ".yml", ".json", ".js", ".html"}
SKIP_PARTS = {"__pycache__", "node_modules", "vendor", "datamine"}
SKIP_FILES = {"readiness10_code.py"}
MAX_FILE = 3_000_000                       # bigger files are generated data, not code
KINDS = ("gem", "unique", "node", "base", "effect", "mod", "stat")
IDS = {"effect", "mod", "stat"}            # matched case-sensitively, never lower-cased


# ---------------------------------------------------------------------------------------------- the two data sides
def _table(folder: Path, name: str) -> list[dict] | None:
    path = folder / "tables" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def newest_game(root: Path = DATA) -> Path | None:
    """The newest data/game-<digits> export with tables (the same pick the search's readers make)."""
    found = [p for p in root.glob("game-*") if p.name[5:].isdigit() and (p / "tables").is_dir()]
    return max(found, key=lambda p: int(p.name[5:])) if found else None


def _strip(name: str) -> str:
    return name[:-8] if name.endswith(" Support") else name


def ids_from_game(folder: Path) -> dict[str, dict[str, str]]:
    """{kind: {stable id: name}} for the kinds whose rows keep an id across versions (gem and base: BaseItemTypes.Id;
    node: PassiveSkills.Id), so a name that vanished under a kept id is a RENAME, not a removal."""
    out: dict[str, dict[str, str]] = {}
    bases = _table(folder, "BaseItemTypes")
    if bases is not None:
        out["base"] = {b["Id"]: b["Name"] for b in bases if b.get("Name") and b.get("Id")}
        gems = _table(folder, "SkillGems")
        if gems is not None:
            out["gem"] = {bases[g["BaseItemType"]]["Id"]: _strip(bases[g["BaseItemType"]]["Name"])
                          for g in gems if g.get("BaseItemType") is not None and bases[g["BaseItemType"]].get("Name")}
    passives = _table(folder, "PassiveSkills")
    if passives is not None:
        out["node"] = {p["Id"]: p["Name"] for p in passives if p.get("Name") and p.get("Id")}
    return out


def renamed(old_ids: dict[str, dict[str, str]], new_ids: dict[str, dict[str, str]]) -> dict[str, set[str]]:
    """{old name: {new names}} where a stable id kept its row under another name."""
    out: dict[str, set[str]] = defaultdict(set)
    for kind in set(old_ids) & set(new_ids):
        for key, name in old_ids[kind].items():
            other = new_ids[kind].get(key)
            if other and other != name:
                out[name].add(other)
    return out


def names_from_game(folder: Path) -> dict[str, set[str]]:
    """Every kind's names / ids from a data/game-* export (a kind whose table is missing is left out)."""
    out: dict[str, set[str]] = {}
    bases = _table(folder, "BaseItemTypes")
    if bases is not None:
        out["base"] = {b["Name"] for b in bases if b.get("Name")}
        gems = _table(folder, "SkillGems")
        if gems is not None:
            names = {bases[g["BaseItemType"]]["Name"] for g in gems if g.get("BaseItemType") is not None}
            out["gem"] = {n for n in names if n} | {_strip(n) for n in names if n}
    effects = _table(folder, "GemEffects")
    if effects is not None and "gem" in out:
        out["gem"] |= {e["Name"] for e in effects if e.get("Name")}
    words, layout = _table(folder, "Words"), _table(folder, "UniqueStashLayout")
    if words is not None and layout is not None:
        # (GAP3) Text2 is the displayed name; Text the old internal one (RELEASE_DAY_RESULTS: the 5 unique renames live in Text2)
        out["unique"] = {(words[r["WordsKey"]].get("Text2") or words[r["WordsKey"]].get("Text")) for r in layout
                         if r.get("WordsKey") is not None} - {None, ""}
    passives = _table(folder, "PassiveSkills")
    if passives is not None:
        out["node"] = {p["Name"] for p in passives if p.get("Name")}
    for kind, table in (("effect", "GrantedEffects"), ("mod", "Mods"), ("stat", "Stats")):
        rows = _table(folder, table)
        if rows is not None:
            out[kind] = {r["Id"] for r in rows if r.get("Id")}
    return out


_MARKUP = re.compile(r"\[(?:[^\[\]|]*\|)?([^\[\]]*)\]")
_TAG = re.compile(r"<\w+>\{([^{}]*)\}")


def plain(line: str) -> str:
    """GGG's keyword markup dropped, as the game shows the line: "[Hit|Hits] against [Fire]" -> "Hits against Fire",
    "Grants Skill: <underline>{Pyromantic Pact}" -> "Grants Skill: Pyromantic Pact" (both forms in the 0.5 and 1.0 exports)."""
    return _TAG.sub(r"\1", _MARKUP.sub(r"\1", line))


def ggg_tree(path: Path) -> tuple[set[str], list[str], dict[str, str]]:
    """(node and option names, every node / option stat line, {node id: name}) from GGG's poe2-skilltree-export
    data.json (the id is the node's 'skill', kept across versions)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    lines: list[str] = []
    ids: dict[str, str] = {}
    nodes = data.get("nodes", {})
    for node in (nodes.values() if isinstance(nodes, dict) else nodes):
        if not isinstance(node, dict):
            continue
        if node.get("name"):
            names.add(node["name"])
            if node.get("skill") is not None:
                ids[str(node["skill"])] = node["name"]
        lines += [s for s in node.get("stats", []) or [] if isinstance(s, str)]
        for effect in node.get("variantEffects", []) or []:
            if isinstance(effect, dict):
                names.add(effect.get("name") or "")
                lines += [s for s in effect.get("stats", []) or [] if isinstance(s, str)]
    for over in (data.get("skillOverrides") or {}).values():
        if isinstance(over, dict):
            names.add(over.get("name") or "")
            lines += [s for s in over.get("stats", []) or [] if isinstance(s, str)]
    names.discard("")
    return names, [plain(line) for chunk in lines for line in chunk.split("\n") if line.strip()], ids


def published_uniques(path: Path) -> tuple[set[str], dict[str, list[str]]]:
    """(every 1.0 unique name, {name: its published lines}) from RESEARCH106's uniques_1_0.tsv (unpublished: no lines)."""
    names: set[str] = set()
    lines: dict[str, list[str]] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            name = (row.get("name") or "").strip()
            if not name:
                continue
            names.add(name)
            text = (row.get("mods_or_change") or "").strip()
            if text and not text.upper().startswith("NOT PUBLISHED") and (row.get("status") or "").upper() == "NEW":
                lines[name] = [part.strip() for part in text.split(";") if part.strip()]
    return names, lines


def old_unique_lines(pob_dir: Path) -> dict[str, list[str]]:
    """{unique name: its 0.5 lines} from PoB's dump (uniques.json 'raw'; {variant}/{range} tags dropped)."""
    path = pob_dir / "uniques.json"
    if not path.exists():
        return {}
    out: dict[str, list[str]] = defaultdict(list)
    for item in json.loads(path.read_text(encoding="utf-8")).get("uniques", []):
        for line in (item.get("raw") or "").split("\n")[2:]:
            line = re.sub(r"\{[^}]*\}", "", line).strip()
            if line and ":" not in line[:24]:
                out[item.get("name", "")].append(line)
    return out


def renames() -> list[dict]:
    """renames_1_0.yaml's renames, merged gems and deleted gems as {old, new, kind, line} (new = '' when none)."""
    import yaml  # the project's dependency
    data = yaml.safe_load(RENAMES.read_text(encoding="utf-8")) or {}
    rows = [dict(r) for r in data.get("renames", []) or []]
    for r in data.get("merged", []) or []:
        olds = r.get("old") or r.get("name")
        for old in (olds if isinstance(olds, list) else [olds]):
            rows.append({"old": old, "new": r.get("into") or r.get("new") or "", "kind": "merged", "line": r.get("line")})
    for r in data.get("deleted", []) or []:
        rows.append({"old": r.get("name"), "new": "", "kind": "deleted", "line": r.get("line")})
    return [r for r in rows if r.get("old")]


# ------------------------------------------------------------------------------------------------- the code side
def _files(root: Path) -> list[Path]:
    out = []
    for top in SCAN_DIRS:
        base = root / top
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if (path.suffix in SCAN_SUFFIX and path.is_file() and path.name not in SKIP_FILES
                    and not SKIP_PARTS & set(path.relative_to(root).parts) and path.stat().st_size < MAX_FILE):
                out.append(path)
    return out


_QUOTED = re.compile(r"""(?<![\w\\])(["'])((?:(?!\1)[^\\\n]|\\.){2,120})\1""")
_YAML_VALUE = re.compile(r"""^\s*(?:-\s+)?(?:[\w.-]+:\s+)?([^'"#{\[\n][^#\n]*?)\s*$""")


def literals(path: Path) -> list[tuple[int, str]]:
    """(line, text) of every string literal in a file: Python through tokenize (docstrings and comments skipped),
    Lua / JSON / YAML through a quote match, YAML's plain scalars (`skill: Arc`) too."""
    text = path.read_text(encoding="utf-8", errors="replace")
    out: list[tuple[int, str]] = []
    if path.suffix == ".py":
        try:
            prev = None
            for tok in tokenize.generate_tokens(io.StringIO(text).readline):
                if tok.type == tokenize.STRING and not (prev in (None, tokenize.NEWLINE, tokenize.INDENT,
                                                                 tokenize.DEDENT, tokenize.NL)):
                    try:
                        value = ast.literal_eval(tok.string)
                    except (ValueError, SyntaxError):
                        value = None
                    if isinstance(value, str) and 2 <= len(value) <= 120:
                        out.append((tok.start[0], value))
                if tok.type not in (tokenize.COMMENT, tokenize.NL):
                    prev = tok.type
            return out
        except (tokenize.TokenError, IndentationError, SyntaxError):
            pass
    for n, line in enumerate(text.splitlines(), 1):
        if path.suffix == ".lua" and line.lstrip().startswith("--"):
            continue
        if path.suffix in (".yaml", ".yml") and line.lstrip().startswith("#"):
            continue
        out += [(n, m.group(2)) for m in _QUOTED.finditer(line)]
        if path.suffix in (".yaml", ".yml") and (m := _YAML_VALUE.match(line)):
            out.append((n, m.group(1).strip()))
    return out


# ------------------------------------------------------------------------------------------------------ the checks
def check_names(root: Path, old: dict[str, set[str]], new: dict[str, set[str]], moves: list[dict],
                kept: dict[str, set[str]] | None = None) -> list[dict]:
    """Every literal naming a 0.5 name / id the new side lacks (kinds the new side gives only). `kept`: {old name:
    new names} from stable ids (a rename the data shows, whether or not the notes name it)."""
    kept = kept or {}
    compared = [k for k in KINDS if k in old and k in new]
    gone: dict[str, list[str]] = defaultdict(list)          # exact text -> kinds it vanished from
    for kind in compared:
        for name in old[kind] - new[kind]:
            if len(name) >= 4:
                gone[name].append(kind)
    known = {str(r["old"]): r for r in moves}
    for name in known:
        gone.setdefault(name, []).append("renames_1_0")
    gone_lower = {n.lower(): n for n in gone if " " in n}    # multi-word names also match lower-cased literals
    rows = []
    for path in _files(root):
        rel = path.relative_to(root).as_posix()
        lits = literals(path)
        texts = {t for _, t in lits}
        for line, text in lits:
            name = text if text in gone else gone_lower.get(text.lower()) if " " in text else None
            if name is None:
                continue
            move = known.get(name)
            new_name = str(move.get("new") or "") if move else " / ".join(sorted(kept.get(name, ())))
            in_new = any(new_name and new_name in new.get(k, set()) for k in compared) if new_name else False
            rows.append({
                "file": rel, "line": line, "name": name, "kinds": ",".join(sorted(set(gone[name]))),
                "renamed_to": new_name, "rename_line": move.get("line", "") if move else "",
                "rename_kind": move.get("kind", "") if move else "",
                "file_names_new": "yes" if new_name and any(n in texts for n in new_name.split(" / ")) else ("no" if new_name else ""),
                "rename_from": "notes" if move else ("data id" if name in kept else ""),
                "weak": "yes" if " " not in name and not move and "node" in gone[name] and set(gone[name]) <= {"node"} else "",
                "new_side_has_new_name": "yes" if in_new else "",
            })
    return rows


def check_ledger(old_sources: dict[str, list[str]], new_sources: dict[str, list[str]],
                 old_stats: set[str] | None, new_stats: set[str] | None, entries=None) -> list[dict]:
    """Ledger entries that matched a source's 0.5 lines and match none of its new lines (entries: the ledger's own
    unless given: objects with id, kind and a compiled `pattern`)."""
    if entries is None:
        sys.path.insert(0, str(ROOT))
        from builder import ledger
        entries = ledger.entries()
    rows = []
    for entry in entries:
        if entry.pattern is None:
            continue
        if entry.kind == "gem_stat":
            if old_stats is None or new_stats is None:
                continue
            hit_old = [s for s in old_stats if entry.pattern.search(s)]
            if hit_old and not any(entry.pattern.search(s) for s in new_stats):
                rows.append({"entry": entry.id, "kind": entry.kind, "source": "stat ids",
                             "old_hits": len(hit_old), "example_old": hit_old[0], "pattern": entry.pattern.pattern})
            continue
        for source, lines in old_sources.items():
            if source not in new_sources:
                continue
            hit_old = [line for line in lines if entry.pattern.search(line)]
            if hit_old and not any(entry.pattern.search(line) for line in new_sources[source]):
                near = difflib.get_close_matches(hit_old[0], new_sources[source], n=1, cutoff=0.6)
                rows.append({"entry": entry.id, "kind": entry.kind, "source": source, "old_hits": len(hit_old),
                             "example_old": hit_old[0][:160], "closest_new": near[0][:160] if near else "",
                             "pattern": entry.pattern.pattern[:200]})
    return rows


_PATHS = re.compile(r"game-2\d{7}|pob-[0-9a-f]{10}|snapshot-2\d{7}|TreeData[/\\]+\"?\s*,?\s*\"?0_5|\"0_5\"|'0_5'")


def check_paths(root: Path) -> list[dict]:
    """Code lines (not comments) that hard-path one data version."""
    rows = []
    for path in _files(root):
        if path.suffix not in (".py", ".lua"):
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            code = line.split("#", 1)[0] if path.suffix == ".py" else line.split("--", 1)[0]
            if (m := _PATHS.search(code)):
                rows.append({"file": path.relative_to(root).as_posix(), "line": n, "pins": m.group(0),
                             "text": line.strip()[:200]})
    return rows


# ------------------------------------------------------------------------------------------------------------ main
def _write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        if not rows:
            f.write("(none)\n")
            return
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def run(out: Path, old_game: Path | None = None, new_game: Path | None = None, old_tree: Path | None = None,
        new_tree: Path | None = None, new_uniques: Path | None = None, new_lines: list[Path] = (),
        root: Path = ROOT, pob_dir: Path | None = None, ledger_entries=None) -> dict:
    old_game = old_game or newest_game(root / "data")
    old = names_from_game(old_game) if old_game else {}
    new = names_from_game(new_game) if new_game else {}
    old_ids = ids_from_game(old_game) if old_game else {}
    new_ids = ids_from_game(new_game) if new_game else {}
    old_src: dict[str, list[str]] = {}
    new_src: dict[str, list[str]] = {}
    if new_tree:
        names, lines, t_ids = ggg_tree(new_tree)
        new["node"] = new.get("node", set()) | names
        new_src["tree"] = lines
        new_ids["tree"] = t_ids
        if old_tree:
            o_names, o_lines, o_ids = ggg_tree(old_tree)
            old_ids["tree"] = o_ids
            old_src["tree"] = o_lines
            # like with like: without a new game export, the new nodes are the tree file's only, so the old ones are
            # too (the game's PassiveSkills also names atlas / unused rows the tree file never shows)
            old["node"] = (old.get("node", set()) | o_names) if new_game else o_names
    if new_uniques:
        names, published = published_uniques(new_uniques)
        for name, lines in published.items():
            new_src[f"unique:{name}"] = lines
        pob = pob_dir or next(iter(sorted((root / "data").glob("pob-*/uniques.json"))), Path()).parent
        for name, lines in old_unique_lines(pob).items():
            if f"unique:{name}" in new_src:
                old_src[f"unique:{name}"] = lines
    if new_lines:
        new_src["lines"] = [l.strip() for p in new_lines for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    moves = renames()
    names_rows = check_names(root, old, new, moves, renamed(old_ids, new_ids))
    names_rows.sort(key=lambda r: (r["weak"] == "yes", r["file_names_new"] == "yes", r["file"], r["line"]))
    ledger_rows = check_ledger(old_src, new_src, old.get("stat"), new.get("stat"), ledger_entries)
    path_rows = check_paths(root)
    _write(out / "names.tsv", names_rows)
    _write(out / "ledger.tsv", ledger_rows)
    _write(out / "paths.tsv", path_rows)
    compared = [k for k in KINDS if k in old and k in new]
    summary = {
        "old_game": str(old_game or ""), "new_game": str(new_game or ""), "new_tree": str(new_tree or ""),
        "kinds_compared": compared, "kinds_not_compared": [k for k in KINDS if k not in compared],
        "vanished_per_kind": {k: len(old[k] - new[k]) for k in compared},
        "renames_read": len(moves),
        "names_rows": len(names_rows), "names_unhandled": sum(1 for r in names_rows if r["file_names_new"] != "yes" and r["weak"] != "yes"),
        "names_weak": sum(1 for r in names_rows if r["weak"] == "yes"),
        "ledger_sources_compared": sorted(s if not s.startswith("unique:") else "unique:*" for s in set(old_src) & set(new_src)),
        "ledger_rows": len(ledger_rows), "path_rows": len(path_rows),
        "top_files": Counter(r["file"] for r in names_rows if r["file_names_new"] != "yes" and r["weak"] != "yes").most_common(25),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    md = [f"# readiness10_code: {out.name}", "",
          f"- old game: {summary['old_game']}; new game: {summary['new_game'] or '(none given)'}; new tree: {summary['new_tree'] or '(none given)'}",
          f"- kinds compared: {', '.join(compared) or 'none'}; NOT compared (the new side doesn't give them): {', '.join(summary['kinds_not_compared'])}",
          f"- names that vanished per kind: {summary['vanished_per_kind']}; renames_1_0.yaml rows always checked: {len(moves)}",
          f"- names.tsv: {len(names_rows)} literals naming a vanished name; {summary['names_unhandled']} in a file that doesn't also name the new one (one-word node names, weak: {summary['names_weak']})",
          f"- ledger.tsv: {len(ledger_rows)} entries dead on the new lines (sources compared: {', '.join(summary['ledger_sources_compared']) or 'none'})",
          f"- paths.tsv: {len(path_rows)} code lines pinned to one data version", "", "## Files with the most unhandled names", ""]
    md += [f"- {f}: {n}" for f, n in summary["top_files"]]
    (out / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--old-game", type=Path)
    ap.add_argument("--new-game", type=Path)
    ap.add_argument("--old-tree", type=Path, default=DATA / "ggg-tree" / "0.5.5h-3817b72" / "data.json")
    ap.add_argument("--new-tree", type=Path)
    ap.add_argument("--new-uniques", type=Path)
    ap.add_argument("--new-lines", type=Path, nargs="*", default=[])
    a = ap.parse_args(argv)
    if not (a.new_game or a.new_tree or a.new_uniques or a.new_lines):
        ap.error("give at least one new side (--new-game / --new-tree / --new-uniques / --new-lines)")
    summary = run(a.out, a.old_game, a.new_game, a.old_tree if a.old_tree and a.old_tree.exists() else None,
                  a.new_tree, a.new_uniques, a.new_lines)
    print(json.dumps({k: v for k, v in summary.items() if k != "top_files"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
