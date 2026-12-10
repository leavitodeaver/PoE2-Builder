"""What a new PoB version changed in its DATA (DIFF1, release-day step 1c): PoB's src/Data, old -> new.

    python tools/pobdiff.py OLD NEW --out DIR [--repo vendor/PathOfBuilding-PoE2] [--notes 1.0.0.md ...]

OLD / NEW: two PoB checkout FOLDERS (e.g. vendor/PathOfBuilding-PoE2-v0.23.1 and vendor/PathOfBuilding-PoE2), or two
commits of --repo (both must already be in it: this never fetches; moving PoB's pin is the manager's step).
Writes DIR/pobdiff.json and DIR/pobdiff.md: per data folder (Uniques, Skills, Bases, ...), the files changed with their
+/- line counts, the changed lines (capped), and the names of the blocks the changed lines sit in (a unique's name, a
skill's id, a base's name, a mod-cache line), with the patch-note lines naming each (tools/gamediff.py's strong-name
rule) and the names NO note line names.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("gamediff", Path(__file__).with_name("gamediff.py"))
gamediff = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gamediff)

DATA = "src/Data"
# a block's name in PoB's data files: skills["Id"] = {, itemBases["Name"] = {, a unique ([[ or, for every unique
# after a file's first, ]],[[ (AUDIT74 A67-109), then its name on the next line), name = "...", a mod-cache key c["..."]=
NAME_PATTERNS = [re.compile(r'^\s*skills\["([^"]+)"\]\s*='), re.compile(r'^\s*itemBases\["([^"]+)"\]\s*='),
                 re.compile(r'^\s*(?:\]\],\s*)?\[\[\s*$'), re.compile(r'^\s*name\s*=\s*"([^"]+)"'), re.compile(r'^c\["([^"]+)"\]')]
RENAME = re.compile(r"\{[^{}]* => ([^{}]*)\}")


def _run(args: list[str], ok=(0,)) -> str:
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL)
    if r.returncode not in ok:
        raise subprocess.CalledProcessError(r.returncode, args, r.stdout, r.stderr)
    return r.stdout


def is_folders(old: str, new: str) -> bool:
    return Path(old).is_dir() and Path(new).is_dir()


def git_diff(repo: Path, old: str, new: str, *args: str, path: str = DATA) -> str:
    """git diff between two commits of repo, or between two PoB folders (--no-index; exit 1 = they differ)."""
    if is_folders(old, new):
        return _run(["git", "diff", "--no-index", *args, str(Path(old) / path), str(Path(new) / path)], ok=(0, 1))
    return _run(["git", "-C", str(repo), "diff", *args, old, new, "--", path])


def show(repo: Path, ref: str, file: str) -> str:
    if Path(ref).is_dir():
        return (Path(ref) / file).read_text(encoding="utf-8", errors="replace")
    return _run(["git", "-C", str(repo), "show", f"{ref}:{file}"])


def relative(name: str) -> str:
    """A diff path made relative to its PoB folder (src/Data/...); a rename line keeps its new side."""
    name = RENAME.sub(r"\1", name).split(" => ")[-1].strip().strip('"').replace("\\", "/")
    name = re.sub(r"/+", "/", name)  # git on Windows quotes a path with a space and doubles its slashes
    i = name.find(DATA)
    return name[i:] if i >= 0 else name


def changed_files(repo: Path, old: str, new: str) -> list[dict]:
    out = []
    for line in git_diff(repo, old, new, "--numstat").splitlines():
        plus, minus, name = line.split("\t", 2)
        out.append({"file": relative(name), "plus": int(plus) if plus.isdigit() else None,
                    "minus": int(minus) if minus.isdigit() else None})
    return out


def block_names(text: str) -> list[str | None]:
    """For each line of a PoB data file, the name of the block it sits in (None before the first)."""
    names, current, after_open = [], None, False
    for line in text.splitlines():
        if after_open and line.strip():
            current, after_open = line.strip(), False
        for p in NAME_PATTERNS:
            m = p.match(line)
            if m:
                if m.groups():
                    current = m.group(1)
                else:
                    after_open = True
                break
        names.append(current)
    return names


def file_changes(repo: Path, old: str, new: str, file: str, cap: int = 40) -> dict:
    diff = git_diff(repo, old, new, "-U0", path=file)
    names_of = {}
    for side, ref in (("old", old), ("new", new)):
        try:
            names_of[side] = block_names(show(repo, ref, file))
        except (subprocess.CalledProcessError, OSError):
            names_of[side] = []
    lines, names = [], []
    o = n = 0
    for line in diff.splitlines():
        m = re.match(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
        if m:
            o, n = int(m.group(1)), int(m.group(2))
            continue
        if line.startswith(("---", "+++", "diff ", "index ", "new file", "deleted file")):
            continue
        if line.startswith("-"):
            if 0 < o <= len(names_of["old"]) and names_of["old"][o - 1]:
                names.append(names_of["old"][o - 1])
            o += 1
        elif line.startswith("+"):
            if 0 < n <= len(names_of["new"]) and names_of["new"][n - 1]:
                names.append(names_of["new"][n - 1])
            n += 1
        else:
            continue
        if len(lines) < cap:
            lines.append(line[:300])
    return {"lines": lines, "names": sorted(set(names))}


def folder_of(file: str) -> str:
    parts = file.split("/")
    return "/".join(parts[:3]) if len(parts) > 3 else file


def run(repo: Path, old: str, new: str, notes: list[Path] | None = None) -> dict:
    files = changed_files(repo, old, new)
    note_text = {}
    for path in notes or []:
        note_text.update(gamediff.note_lines(path))
    index = gamediff.LineIndex(note_text) if note_text else None
    by = defaultdict(list)
    for f in files:
        f.update(file_changes(repo, old, new, f["file"]))
        if index:
            hits = {}
            for name in f["names"]:
                refs = index.find(name)
                if 0 < len(refs) <= gamediff.MAX_NOTE_HITS and gamediff.strong_name(name):
                    hits[name] = sorted(refs, key=gamediff._ref_order)
            f["notes"] = hits
            f["names_no_note"] = [x for x in f["names"] if x not in hits]
        by[folder_of(f["file"])].append(f)
    return {"repo": str(repo), "old": old, "new": new, "folders": dict(sorted(by.items()))}


def markdown(r: dict) -> str:
    out = [f"# PoB data diff: {r['old']} -> {r['new']}", "",
           "Covers src/Data only (not src/Modules: ModParser / Calc* changes are not listed). A renamed file is diffed "
           "under its new path (it reads as all added).", ""]
    for folder, files in r["folders"].items():
        out.append(f"## {folder} ({len(files)} files)")
        for f in files:
            out.append(f"- {f['file']}: +{f['plus']} -{f['minus']}; blocks: {gamediff.fmt(', '.join(f['names']), 600)}")
            if f.get("notes"):
                out.append(f"  - named by note lines: {gamediff.fmt(f['notes'], 400)}")
            if f.get("names_no_note"):
                out.append(f"  - named by NO note line: {gamediff.fmt(', '.join(f['names_no_note']), 600)}")
        out.append("")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--repo", type=Path, default=ROOT / "vendor" / "PathOfBuilding-PoE2")
    ap.add_argument("--notes", type=Path, action="append")
    a = ap.parse_args(argv)
    r = run(a.repo, a.old, a.new, a.notes)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "pobdiff.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    (a.out / "pobdiff.md").write_text(markdown(r), encoding="utf-8")
    print(f"{sum(len(v) for v in r['folders'].values())} data files changed -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
