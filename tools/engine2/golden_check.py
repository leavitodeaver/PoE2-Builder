r"""ENGINE3 (PLAN area H): offline checks on golden recordings. No PoB.

    python -X utf8 tools/engine2/golden_check.py compare <golden.json.zst> <candidate.json.zst> [--json out.json]
        PoB's recording against a candidate's answers to the same calls (golden.answer_with): the per-area summary and
        every unexplained difference (compare.Comparer: tolerances, pob_nondeterminism.tsv, expected_diffs.tsv).
    python -X utf8 tools/engine2/golden_check.py determinism <first.json.zst> <second.json.zst> [--json out.json]
        Two PoB recordings of the same build (record_golden.py --twice): EVERY output that differs, raw (strict: no
        tolerance, no normalising), each marked whether a pob_nondeterminism.tsv rule explains it; then whether the
        two runs made the same calls at all (our Python's own determinism).
    python -X utf8 tools/engine2/golden_check.py folders <pob folder> <candidate folder> [--json out.json]
        Every <name>.golden.json.zst in the first folder against its twin in the second: the per-area summary across
        builds ("A6: matches on N of M builds") and each build's unexplained differences.
    python -X utf8 tools/engine2/golden_check.py shadow <name.shadow.jsonl>
        A live shadow log (record_golden.py --shadow), grouped by call and path.
    python -X utf8 tools/engine2/golden_check.py info <golden.json.zst>
        What a recording holds: its code identity, sessions, calls per method.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from builder.engine2 import golden  # noqa: E402
from builder.engine2.compare import Comparer, compare_mods, summary, text_summary  # noqa: E402


def _shape(path: str) -> str:
    return re.sub(r"\[\d+\]", "[]", re.sub(r"#\d+$", "#", path))


def mods_report(first: golden.Recording, second: golden.Recording, limit: int = 30) -> dict:
    """The modifier level: each dump of the first recording against the same dump (same session, call, label) of the
    second, source by source (compare.compare_mods)."""
    pairs, unpaired, rows, compared = 0, [], [], {}
    for index, a in enumerate(first.mods):
        b = second.mods[index] if index < len(second.mods) else None
        if b is None or (a.session, a.at, a.label) != (b.session, b.at, b.label):
            unpaired.append([a.session, a.at, a.label])
            continue
        pairs += 1
        diffs, counts = compare_mods(a.dump, b.dump)
        for area, n in counts.items():
            compared[area] = compared.get(area, 0) + n
        for d in diffs:
            rows.append({"dump": [a.session, a.at, a.label], **d.row()})
    return {"dumps": [len(first.mods), len(second.mods)], "pairs": pairs, "unpaired": unpaired,
            "mods_compared": compared, "differences": len(rows), "examples": rows[:limit]}


def determinism(first: golden.Recording, second: golden.Recording) -> dict:
    raw = Comparer(order=[], strict=True).compare(first, second)
    normal = Comparer(strict=True).compare(first, second)
    left = {(d.session, d.index) for d in normal.diffs}  # calls the rules don't make equal
    groups: dict[tuple, dict] = {}
    for d in raw.diffs:
        key = (d.method, _shape(d.path), d.kind)
        row = groups.setdefault(key, {"method": d.method, "path": key[1], "kind": d.kind, "count": 0,
                                      "explained_by_rule": True, "example": None})
        row["count"] += 1
        if d.kind == "call" or (d.session, d.index) in left:
            row["explained_by_rule"] = False
        if row["example"] is None:
            row["example"] = {"session": d.session, "call": d.index, "path": d.path, "first": d.pob, "second": d.candidate}
    # after normalising, paths can shift (a sorted list's items move): what normalising leaves is the honest residue
    residue = collections.Counter((d.method, _shape(d.path), d.kind) for d in normal.diffs)
    calls_same = all(len(a.calls) == len(b.calls) and all(x.key() == y.key() for x, y in zip(a.calls, b.calls))
                     for a, b in zip(first.sessions, second.sessions)) and len(first.sessions) == len(second.sessions)
    return {"build": first.build.get("name"), "calls": [first.call_count(), second.call_count()],
            "same_calls": calls_same, "raw_differences": len(raw.diffs),
            "after_rules": len(normal.diffs),
            "groups": sorted(groups.values(), key=lambda r: (-r["count"], r["method"], r["path"])),
            "residue": [{"method": m, "path": p, "kind": k, "count": n} for (m, p, k), n in residue.most_common()],
            "mods": mods_report(first, second)}


def _print_mods(m: dict) -> None:
    print(f"modifier level: dumps {m['dumps']}, {m['pairs']} paired, unpaired {m['unpaired']}; "
          f"{sum(m['mods_compared'].values())} modifiers compared {m['mods_compared']}; {m['differences']} differences")
    for row in m["examples"]:
        print(f"  {row['dump']} {row['store']} {row['source']!r} [{row['area']}]: only first {row['only_pob'][:2]} "
              f"/ only second {row['only_candidate'][:2]}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=["compare", "folders", "determinism", "shadow", "info"])
    parser.add_argument("files", nargs="+")
    parser.add_argument("--json")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out: dict
    if args.what == "info":
        rec = golden.load(Path(args.files[0]))
        per = collections.Counter(c.method for s in rec.sessions for c in s.calls)
        out = {"build": {k: v for k, v in rec.build.items() if k != "request"}, "meta": rec.meta,
               "sessions": {s.name: len(s.calls) for s in rec.sessions}, "methods": dict(per.most_common())}
        print(json.dumps(out, indent=1, default=str))
    elif args.what == "compare":
        pob, cand = (golden.load(Path(f)) for f in args.files[:2])
        result = Comparer().compare(pob, cand)
        print(text_summary([result]))
        out = {"summary": summary([result]), "diffs": [d.row() for d in result.diffs], "mods": mods_report(pob, cand)}
        _print_mods(out["mods"])
    elif args.what == "folders":
        results, missing = [], []
        for path in sorted(Path(args.files[0]).glob("*.golden.json.zst")):
            twin = Path(args.files[1]) / path.name
            if not twin.exists():
                missing.append(path.name)
                continue
            results.append(Comparer().compare(golden.load(path), golden.load(twin)))
        print(text_summary(results))
        if missing:
            print(f"no candidate for: {missing}")
        out = {"summary": summary(results), "missing": missing,
               "builds": {r.build: {"calls": r.calls, "unexplained": [d.row() for d in r.unexplained()][:200]}
                          for r in results}}
    elif args.what == "determinism":
        first, second = (golden.load(Path(f)) for f in args.files[:2])
        out = determinism(first, second)
        print(f"{out['build']}: calls {out['calls']}, same calls: {out['same_calls']}; "
              f"{out['raw_differences']} raw differences, {out['after_rules']} after pob_nondeterminism.tsv")
        for row in out["groups"]:
            print(f"  {row['count']:5d} {row['method']} {row['path']} [{row['kind']}] "
                  f"{'explained by a rule' if row['explained_by_rule'] else 'NOT EXPLAINED'}: "
                  f"{json.dumps(row['example'], default=str)[:300]}")
        if out["residue"]:
            print("  left after the rules:")
            for row in out["residue"]:
                print(f"  {row['count']:5d} {row['method']} {row['path']} [{row['kind']}]")
        _print_mods(out["mods"])
    else:
        rows = [json.loads(line) for line in Path(args.files[0]).read_text(encoding="utf-8").splitlines() if line.strip()]
        groups = collections.Counter((r["method"], _shape(r["path"]), r["kind"]) for r in rows)
        out = {"rows": len(rows), "groups": [{"method": m, "path": p, "kind": k, "count": n}
                                             for (m, p, k), n in groups.most_common()]}
        print(f"{len(rows)} differences")
        for g in out["groups"]:
            print(f"  {g['count']:5d} {g['method']} {g['path']} [{g['kind']}]")
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
