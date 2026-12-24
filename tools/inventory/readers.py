"""Who reads what: an index of our own code, the ledger, the tests and PoB's calculation (INVENTORY1).

    python tools/inventory/readers.py <out dir>        (from the repository root; about a minute, two processes)

Writes readers.json:
  stats    {stat id: [[file, line, function, how], ...]}   how = code (a string the program uses) / comment / doc
  regexes  [[pattern, file, line, function], ...]           every string constant that reads as a line pattern
  funcs    {function: {"at": "file:line", "refs": [names it uses], "mods": bool}}
  tests    {function or stat id: "file:line"}               the first test that names it
  pob      {modifier name: "File.lua:line"}                 where PoB's calculation asks for it
Text only: nothing is run, no PoB is started.
"""
from __future__ import annotations

import io
import json
import re
import sys
import tokenize
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAT = re.compile(r"[A-Za-z][A-Za-z0-9_%+\-]{6,}")
WORDY = re.compile(r"[A-Za-z]{3,}.*\s.*[A-Za-z]{3,}")
STATISH = re.compile(r"[a-z]+_[a-z_]+.*[\\^$(\[|*]|[\\^$(\[|*].*[a-z]+_[a-z_]+")
MOD_TEXT = re.compile(r"% (?:more|less|increased|reduced)|\bmod:|BASE|\bMORE\b|\bINC\b|Gain ")
START = re.compile(r"(?i)([rbuf]*)('''|\"\"\"|'|\")")


def scan(path: str) -> tuple:
    text = Path(path).read_text(encoding="utf-8")
    rel = Path(path).relative_to(ROOT).as_posix()
    stats, regexes, funcs = [], [], {}
    stack: list[tuple[int, str]] = []
    prev, want, level = tokenize.NEWLINE, False, 0
    const = ""  # the module-level name being set, so that a pattern kept in a constant has a user to follow
    fmiddle = getattr(tokenize, "FSTRING_MIDDLE", -1)
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        kind, s, line = tok.type, tok.string, tok.start[0]
        if kind == tokenize.INDENT:
            level += 1
        elif kind == tokenize.DEDENT:
            level -= 1
            while stack and stack[-1][0] > level:
                stack.pop()
        fn = stack[-1][1] if stack else const
        if kind == tokenize.NAME and not stack and level == 0 and tok.start[1] == 0:
            const = "" if s in ("def", "class", "import", "from", "if", "for", "try", "with") else s
            if const:
                funcs.setdefault(const, {"at": f"{rel}:{line}", "refs": set(), "mods": False})
            fn = const
        if kind == tokenize.NAME:
            if want:
                stack = [x for x in stack if x[0] <= level] + [(level + 1, s)]
                funcs.setdefault(s, {"at": f"{rel}:{line}", "refs": set(), "mods": False})
                want = False
            elif s == "def":
                want = True
            elif fn and fn != s:
                funcs[fn]["refs"].add(s)
        elif kind == tokenize.COMMENT:
            for w in set(STAT.findall(s)):
                if "_" in w:
                    stats.append((w, rel, line, fn, "comment"))
        elif kind in (tokenize.STRING, fmiddle):
            body, doc = s, False
            if kind == tokenize.STRING:
                m = START.match(s)
                body = s[m.end():-len(m.group(2))]
                if "r" not in m.group(1).lower():
                    body = body.replace("\\\\", "\\")
                doc = len(m.group(2)) == 3 and prev in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
            for w in set(STAT.findall(body)):
                if "_" in w:
                    stats.append((w, rel, line, fn, "doc" if doc else "code"))
            if not doc and 7 < len(body) < 900:
                if WORDY.search(body) or STATISH.search(body):
                    regexes.append((body, rel, line, fn))
                if fn and MOD_TEXT.search(body):
                    funcs[fn]["mods"] = True
        if kind not in (tokenize.COMMENT, tokenize.NL):
            prev = kind
    return stats, regexes, {k: {**v, "refs": sorted(v["refs"])} for k, v in funcs.items()}


def lua_stats(path: Path) -> list:
    rel, out = path.relative_to(ROOT).as_posix(), []
    for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        code, _, note = line.partition("--")
        for w in set(re.findall(r'"([a-z][A-Za-z0-9_%+\-]{6,})"', code)):
            out.append((w, rel, i, "", "code"))
        for w in set(STAT.findall(note)):
            if w.count("_") > 1:
                out.append((w, rel, i, "", "comment"))
    return out


def pob_reads() -> dict:
    src, out = ROOT / "vendor/PathOfBuilding-PoE2/src", {}
    ask = re.compile(r":(?:Sum|More|Flag|Override|List|Max|Min|Tabulate|HasMod|GetCondition|GetMultiplier|GetStat)\("
                     r"|calcLib\.(?:mod|val|mods)|calcLocal\(")
    files = sorted(src.glob("Modules/Calc*.lua")) + sorted(src.glob("Classes/Mod*.lua")) + [src / "Classes/Item.lua"]
    for f in files:
        for i, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if ask.search(line):
                for w in re.findall(r'"([A-Z][A-Za-z0-9]{2,})"', line):
                    out.setdefault(w, f"{f.name}:{i}")
    return out


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    files = sorted((p for p in (ROOT / "builder").rglob("*.py") if "__pycache__" not in p.parts),
                   key=lambda p: -p.stat().st_size)
    stats: dict[str, list] = {}
    regexes, funcs = [], {}
    with ProcessPoolExecutor(2) as pool:
        for s, r, f in pool.map(scan, map(str, files)):
            for w, rel, line, fn, how in s:
                stats.setdefault(w, []).append([rel, line, fn, how])
            regexes += [list(x) for x in r]
            for k, v in f.items():
                if k in funcs:
                    funcs[k]["refs"] = sorted(set(funcs[k]["refs"]) | set(v["refs"]))
                    funcs[k]["mods"] |= v["mods"]
                else:
                    funcs[k] = v
    for i, line in enumerate((ROOT / "engine/bridge.lua").read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        for w in re.findall(r"function\s+(?:\w+[.:])*(\w{4,})\s*\(|(\w{4,})\s*=\s*function", line.partition("--")[0]):
            funcs.setdefault(w[0] or w[1], {"at": f"engine/bridge.lua:{i}", "refs": [], "mods": True})
    for w, rel, line, fn, how in lua_stats(ROOT / "engine/bridge.lua"):
        stats.setdefault(w, []).append([rel, line, fn, how])
    tests: dict[str, str] = {}
    for p in sorted((ROOT / "tests").glob("*.py")):
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith(("#", "import", "from")):
                continue
            for w in set(re.findall(r"[A-Za-z_][A-Za-z0-9_%+\-]{4,}", line)):
                if w not in tests and (w in stats or w in funcs):
                    tests[w] = f"tests/{p.name}:{i}"
    data = {"stats": stats, "regexes": regexes, "funcs": funcs, "tests": tests, "pob": pob_reads()}
    (out / "readers.json").write_text(json.dumps(data), encoding="utf-8")
    print({k: len(v) for k, v in data.items()})


if __name__ == "__main__":
    main(Path(sys.argv[1]))
