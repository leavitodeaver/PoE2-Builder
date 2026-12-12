"""GAP2's release-day re-read of the game numbers our code hard-codes (the 0.5 values copied from the game tables).

    python -X utf8 tools/readiness10_numbers.py --game data/game-<1.0 build> --out <dir> [--extra-folder data/snapshot-<build>]

Each row of readiness10_numbers_spec.py names a code constant (file, name, path into it), the table row it was copied
from (GrantedEffects / -PerLevel, stat sets, KeywordPopups, Mods, Characters, DefaultMonsterStats ...) and the transform
(ms -> s, % -> share ...). The code's value is read from the source by AST (nothing is imported), the table's from the
export given; numbers.tsv lists every row: `yes` (same), `DIFFERS` (the game changed the number: the code is stale),
`no` + LOOKUP FAILED (the row / stat / keyword is gone or renamed: read these by hand first) or CODE NOT READ (the
constant moved). Made by GAP2's helper on 10 Dec from game 26650308 (410 rows: 390 yes, 20 with no table source,
0 differing); its notes: scratch/gap2/work/game_numbers_notes.md. A table the export lacks (DefaultMonsterStats until
gamefiles.TABLES carries it) is read from --extra-folder, else the folder the row names.
"""
from __future__ import annotations

import argparse
import ast
import functools
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import readiness10_numbers_spec as spec  # noqa: E402

GAME: Path = DATA / "game-26650308"
EXTRA: Path | None = None


def use(game: Path, extra: Path | None = None) -> None:
    """Point every lookup at an export (clears the caches)."""
    global GAME, EXTRA
    GAME, EXTRA = Path(game), (Path(extra) if extra else None)
    for f in (T, stat_ids, by_id, _gepl_index, _sspl_index):
        f.cache_clear()


@functools.lru_cache(None)
def T(name, build=None):
    """A table of the game export in use; `build` (a folder name the registry gives for a table the export lacks, e.g.
    snapshot-26744644's DefaultMonsterStats) is used only when the export doesn't hold that table: then --extra-folder,
    else data/<build>."""
    own = GAME / "tables" / f"{name}.json"
    if build is not None and not own.exists():
        own = (EXTRA or DATA / build) / "tables" / f"{name}.json"
    return json.loads(own.read_text(encoding="utf-8"))

@functools.lru_cache(None)
def stat_ids():
    return [r["Id"] for r in T("Stats")]

@functools.lru_cache(None)
def by_id(table):
    return {r["Id"]: r for r in T(table)}

def ge(gid):
    return by_id("GrantedEffects")[gid]

@functools.lru_cache(None)
def _gepl_index():
    out = {}
    for r in T("GrantedEffectsPerLevel"):
        out.setdefault(r["GrantedEffect"], {})[r["Level"]] = r
    return out

def gepl(gid, level):
    i = ge(gid)["_index"]
    rows = _gepl_index().get(i, {})
    if level in rows: return rows[level]
    # highest level <= requested
    ok = [l for l in rows if l <= level]
    return rows[max(ok)] if ok else None

@functools.lru_cache(None)
def _sspl_index():
    out = {}
    for r in T("GrantedEffectStatSetsPerLevel"):
        out.setdefault(r["StatSet"], {})[r["GemLevel"]] = r
    return out

def sspl(set_id, level):
    i = by_id("GrantedEffectStatSets")[set_id]["_index"]
    rows = _sspl_index().get(i, {})
    if level in rows: return rows[level]
    ok = [l for l in rows if l <= level]
    return rows[max(ok)] if ok else None

def stat_in_set(set_id, stat, level=1):
    """(value, array) of a stat in a stat set at a gem level: ConstantStats (set), AdditionalStats, FloatStats."""
    S = stat_ids()
    s = by_id("GrantedEffectStatSets")[set_id]
    hits = []
    for k, v in zip(s["ConstantStats"], s["ConstantStatsValues"]):
        if S[k] == stat: hits.append((v, "GrantedEffectStatSets.ConstantStatsValues"))
    if stat in [S[k] for k in s["ImplicitStats"]]:
        hits.append((1, "GrantedEffectStatSets.ImplicitStats(flag)"))
    p = sspl(set_id, level)
    if p:
        for k, v in zip(p["AdditionalStats"], p["AdditionalStatsValues"]):
            if S[k] == stat: hits.append((v, "AdditionalStatsValues"))
        for k, v in zip(p["FloatStats"], p["BaseResolvedValues"]):
            if S[k] == stat: hits.append((v, "BaseResolvedValues"))
        for k, v in zip(p["FloatStats"], p["FloatStatsValues"] or []):
            if S[k] == stat: hits.append((v, "FloatStatsValues"))
    return hits

def kw(kid):
    return by_id("KeywordPopups")[kid]["Definition"]

def sets_with_stat(stat, level=20):
    S = stat_ids(); si = S.index(stat)
    out = []
    for s in T("GrantedEffectStatSets"):
        if si in s["ConstantStats"] or si in s["ImplicitStats"]:
            out.append((s["Id"], stat_in_set(s["Id"], stat, level)))
        else:
            p = sspl(s["Id"], level)
            if p and (si in p["AdditionalStats"] or si in p["FloatStats"]):
                out.append((s["Id"], stat_in_set(s["Id"], stat, level)))
    return out


# ---------- code values ----------
_mods = {}


def _eval(node, ns):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, (ast.Tuple, ast.List)):
        return tuple(_eval(e, ns) for e in node.elts)
    if isinstance(node, ast.Dict):
        return {_eval(k, ns): _eval(v, ns) for k, v in zip(node.keys, node.values)}
    if isinstance(node, ast.Name):
        return ns[node.id]
    if isinstance(node, ast.Subscript):
        return _eval(node.value, ns)[_eval(node.slice, ns)]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_eval(node.operand, ns)
    if isinstance(node, ast.BinOp):
        a, b = _eval(node.left, ns), _eval(node.right, ns)
        return {ast.Add: lambda: a + b, ast.Sub: lambda: a - b, ast.Mult: lambda: a * b, ast.Div: lambda: a / b}[type(node.op)]()
    if isinstance(node, ast.Call):  # a dataclass row (DjinnCommand(...)): its positional args, unreadable ones None
        out = []
        for a in node.args:
            try:
                out.append(_eval(a, ns))
            except Exception:
                out.append(None)
        return tuple(out)
    if isinstance(node, ast.Attribute):  # models.X from another module: unresolved
        raise KeyError(ast.unparse(node))
    raise KeyError(type(node).__name__)


def module(file):
    if file in _mods:
        return _mods[file]
    tree = ast.parse((ROOT / file).read_text(encoding="utf-8"))
    ns, lines = {}, {}
    for st in tree.body:
        if isinstance(st, (ast.Assign, ast.AnnAssign)):
            targets = st.targets if isinstance(st, ast.Assign) else [st.target]
            if st.value is None:
                continue
            for t in targets:
                names = [t] if isinstance(t, ast.Name) else (list(t.elts) if isinstance(t, ast.Tuple) else [])
                try:
                    v = _eval(st.value, ns)
                except Exception:
                    v = None
                if isinstance(t, ast.Tuple):
                    vals = v if isinstance(v, tuple) and len(v) == len(names) else [None] * len(names)
                else:
                    vals = [v]
                for n, val in zip(names, vals):
                    if isinstance(n, ast.Name):
                        ns[n.id] = val
                        lines[n.id] = st.lineno
    _mods[file] = (ns, lines)
    return _mods[file]


def code_value(file, const, path):
    ns, lines = module(file)
    if const not in ns:
        raise KeyError(f"{const} not in {file}")
    v = ns[const]
    p = list(path)
    while p:
        k = p.pop(0)
        if k == "LIST":
            items = [v[key] for key in sorted(v)] if isinstance(v, dict) else list(v)
            if p:
                i = p.pop(0)
                items = [it[i] for it in items]
            v = items
        else:
            v = v[k]
    return v, lines[const]


# ---------- table values ----------
def stat_lookup(set_id, level, stat):
    hits = stat_in_set(set_id, stat, level)
    hits = [h for h in hits if not h[1].startswith("FloatStatsValues") and "ImplicitStats" not in h[1]]
    if not hits:
        raise KeyError(f"{stat} not in {set_id} at level {level}")
    return hits[0]


ARRAY = {"GrantedEffectStatSets.ConstantStatsValues": ("GrantedEffectStatSets", "ConstantStats+ConstantStatsValues"),
         "AdditionalStatsValues": ("GrantedEffectStatSetsPerLevel", "AdditionalStats+AdditionalStatsValues"),
         "BaseResolvedValues": ("GrantedEffectStatSetsPerLevel", "FloatStats+BaseResolvedValues")}


def resolve(lk):
    """-> (value, table, key_column, key_value, column, extra)"""
    kind = lk[0]
    if kind == "GE":
        _, gid, col = lk
        return ge(gid)[col], "GrantedEffects", "Id", gid, col, ""
    if kind == "GEPL":
        _, gid, lvl, col = lk
        row = gepl(gid, lvl)
        return row[col], "GrantedEffectsPerLevel", "GrantedEffect->GrantedEffects.Id", gid, col, f"Level={row['Level']}"
    if kind == "STAT":
        _, sid, lvl, stat = lk
        v, arr = stat_lookup(sid, lvl, stat)
        table, col = ARRAY[arr]
        extra = f"stat={stat}" + (f";GemLevel={sspl(sid, lvl)['GemLevel']}" if table.endswith("PerLevel") else "")
        return v, table, "GrantedEffectStatSets.Id" if table == "GrantedEffectStatSets" else "StatSet->GrantedEffectStatSets.Id", sid, col, extra
    if kind == "STATLIST":
        _, sid, (a, b), stat = lk
        vals, arrs = [], set()
        for lvl in range(a, b + 1):
            row = _sspl_index()[by_id("GrantedEffectStatSets")[sid]["_index"]].get(lvl)
            if row is None:
                raise KeyError(f"{sid} has no GemLevel {lvl}")
            v, arr = stat_lookup(sid, lvl, stat)
            vals.append(v); arrs.add(arr)
        table, col = ARRAY[arrs.pop()]
        return vals, table, "StatSet->GrantedEffectStatSets.Id", sid, col, f"stat={stat};GemLevel={a}..{b} (one value a level, a list)"
    if kind == "SSPLLIST":
        _, sid, (a, b), col = lk
        idx = by_id("GrantedEffectStatSets")[sid]["_index"]
        vals = [_sspl_index()[idx][lvl][col] for lvl in range(a, b + 1)]
        return vals, "GrantedEffectStatSetsPerLevel", "StatSet->GrantedEffectStatSets.Id", sid, col, f"GemLevel={a}..{b} (a list)"
    if kind == "SSPLCOL":
        _, sid, lvl, col = lk
        row = sspl(sid, lvl)
        return row[col], "GrantedEffectStatSetsPerLevel", "StatSet->GrantedEffectStatSets.Id", sid, col, f"GemLevel={row['GemLevel']}"
    if kind == "FIRSTLEVEL":  # the first GemLevel whose stat equals a value
        _, sid, stat, want = lk
        idx = by_id("GrantedEffectStatSets")[sid]["_index"]
        for lvl in sorted(_sspl_index()[idx]):
            v, _arr = stat_lookup(sid, lvl, stat)
            if v == want:
                return lvl, "GrantedEffectStatSetsPerLevel", "StatSet->GrantedEffectStatSets.Id", sid, "GemLevel", f"stat={stat};first GemLevel where the stat == {want}"
        raise KeyError(f"{stat} never {want} in {sid}")
    if kind == "SETCOL":
        _, sid, col = lk
        return by_id("GrantedEffectStatSets")[sid][col], "GrantedEffectStatSets", "Id", sid, col, ""
    if kind == "KW":
        _, kid, rx = lk
        text = kw(kid)
        m = re.search(rx, text)
        if not m:
            raise KeyError(f"regex {rx!r} not in KeywordPopups {kid}")
        return float(m.group(1).replace(",", "")), "KeywordPopups", "Id", kid, "Definition", f"regex={rx}"
    if kind == "QUAL":
        _, gid, stat, which = lk
        gi = ge(gid)["_index"]
        S = stat_ids()
        for q in T("GrantedEffectQualityStats"):
            if q["GrantedEffect"] == gi:
                vals = q["StatsValuesPermille"] if which == "Stats" else q["AltStatValuesPermille"]
                for k, v in zip(q[which], vals):
                    if S[k] == stat:
                        return v, "GrantedEffectQualityStats", "GrantedEffect->GrantedEffects.Id", gid, \
                            f"{which}+{'StatsValuesPermille' if which == 'Stats' else 'AltStatValuesPermille'}", f"stat={stat} (permille per quality point)"
        raise KeyError(f"{stat} not in quality of {gid}")
    if kind == "MOD":
        _, mid, stat, mm = lk
        row = by_id("Mods")[mid]
        S = stat_ids()
        for n in range(1, 9):
            k = row.get(f"Stat{n}")
            if k is not None and S[k] == stat:
                v = row[f"Stat{n}Value"][0 if mm == "min" else 1]
                return v, "Mods", "Id", mid, f"Stat{n}+Stat{n}Value", f"stat={stat};{mm}"
        raise KeyError(f"{stat} not on Mods {mid}: " + ", ".join(S[row[f'Stat{n}']] for n in range(1, 9) if row.get(f'Stat{n}') is not None))
    if kind == "ROW":
        _, table, kc, kv, col = lk
        row = next(r for r in T(table) if r[kc] == kv)
        return row[col], table, kc, kv, col, ""
    if kind == "SNAPROW":  # a table our game-<build> export lacks: read from data/<folder>/tables
        _, folder, table, kc, kv, col = lk
        row = next(r for r in T(table, folder) if r[kc] == kv)
        return row[col], table, kc, kv, col, f"folder=data/{folder}/tables (NOT in builder/data/gamefiles.TABLES: add it)"
    if kind == "SNAPCOL":  # a whole column in row order
        _, folder, table, col = lk
        return [r[col] for r in T(table, folder)], table, "_index", "all rows", col, f"folder=data/{folder}/tables (NOT in gamefiles.TABLES: add it); a list in row order (row i = DisplayLevel i+1)"
    raise ValueError(kind)


def apply(transform, v):
    f = lambda x: eval(transform, {"round": round}, {"x": x})
    return [f(x) for x in v] if isinstance(v, list) else f(v)


def close(a, b, tol):
    if isinstance(a, (list, tuple)) or isinstance(b, (list, tuple)):
        return isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b) and all(close(x, y, tol) for x, y in zip(a, b))
    try:
        return math.isclose(float(a), float(b), rel_tol=tol, abs_tol=tol * 1e-3)
    except (TypeError, ValueError):
        return False


def fmt(v):
    if isinstance(v, (list, tuple)):
        s = "[" + ", ".join(fmt(x) for x in v) + "]"
        return s
    if isinstance(v, float):
        return repr(round(v, 6))
    return str(v)


def main():
    out = []
    for file, const, path, lk, transform, impact, note in spec.ROWS:
        row = {"file": file, "constant": const + "".join(f"[{p!r}]" for p in path), "impact": impact, "note": note}
        try:
            cv, line = code_value(file, const, path)
        except Exception as e:
            cv, line = None, ""
            row["note"] = (note + "; " if note else "") + f"CODE NOT READ: {e}"
        row["line"], row["value_in_code"] = line, fmt(cv)
        if lk[0] == "NONE":
            row.update(table=lk[1], key_column="", key_value="", column="", extra="", value_in_0_5_table="", verified="no")
            row["note"] = "source not located in the exported tables (UNVERIFIED: searched the 59 tables of game-26650308 by stat id / name, not exhaustively): " + lk[2] + ((" | " + note) if note else "")
            out.append(row)
            continue
        try:
            tv, table, kc, kv, col, extra = resolve(lk)
            exp = apply(transform, tv)
            row.update(table=table, key_column=kc, key_value=kv, column=col,
                       extra=";".join(x for x in (extra, f"transform={transform}" if transform != "x" else "", f"code_path={list(path)}" if path else "") if x),
                       value_in_0_5_table=fmt(tv))
            if cv is None:
                row["verified"] = "no"
            elif close(cv, exp, 1e-9):
                row["verified"] = "yes"
            elif close(cv, exp, 0.02):
                row["verified"] = "approx"
            else:
                row["verified"] = "DIFFERS"
                row["note"] = (row["note"] + "; " if row["note"] else "") + f"table gives {fmt(exp)} after transform"
        except Exception as e:
            row.update(table=lk[0], key_column="", key_value=str(lk[1]), column="", extra="", value_in_0_5_table="", verified="no")
            row["note"] = (row["note"] + "; " if row["note"] else "") + f"LOOKUP FAILED: {e}"
        out.append(row)
    return out


COLS = ["file", "line", "constant", "value_in_code", "table", "key_column", "key_value", "column", "extra",
        "value_in_0_5_table", "verified", "impact", "note"]


def run(game: Path, out: Path, extra: Path | None = None) -> Counter:
    use(game, extra)
    rows = main()
    out.mkdir(parents=True, exist_ok=True)
    with (out / "numbers.tsv").open("w", encoding="utf-8", newline="") as f:
        f.write("\t".join(COLS) + "\n")
        for r in rows:
            f.write("\t".join(str(r.get(c, "")).replace("\t", " ").replace("\n", " ") for c in COLS) + "\n")
    counts = Counter(r["verified"] for r in rows)
    lines = [f"# readiness10_numbers: {Path(game).name}", "", f"- rows: {dict(counts)}", "",
             "## Not `yes` (DIFFERS = the game changed the number; LOOKUP FAILED = gone / renamed; read by hand)", ""]
    lines += [f"- {r['verified']} {r['file']}:{r['line']} {r['constant']} code {str(r['value_in_code'])[:60]} | table "
              f"{str(r['value_in_0_5_table'])[:60]} | {str(r['note'])[:200]}" for r in rows if r["verified"] != "yes"]
    (out / "numbers.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return counts


def cli(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game", type=Path, required=True, help="data/game-<build> (or a snapshot-<build>) folder")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--extra-folder", type=Path, help="a folder for tables the export lacks (DefaultMonsterStats)")
    a = ap.parse_args(argv)
    print(dict(run(a.game, a.out, a.extra_folder)))
    return 0


if __name__ == "__main__":
    sys.exit(cli())
