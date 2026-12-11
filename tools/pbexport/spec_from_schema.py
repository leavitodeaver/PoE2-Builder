"""Update PoB's Export/spec.lua from the community dat-schema where PoB's layout no longer fits the game (PBEXPORT1).

    python -X utf8 spec_from_schema.py --spec <old spec.lua> --ggpk <raw game files> --schema <schema.min.json>
                                       --align <spec_align.json from schema_check.py> --out <new spec.lua>
                                       [--report <json>]

Per PoB table (the scripts only read tables spec.lua names):
- no file / no rows, or PoB's width == the file's row size: kept as it is;
- else, when dat-schema's PoE2 layout == the file's row size: rebuilt from dat-schema, each column named by the
  alignment map (PoB name <- dat-schema name, taken where both layouts fitted an earlier build), else dat-schema's
  name; a named PoB column with no counterpart is reported (a script reading it would fail loudly: "Unknown key");
- else: kept and reported UNRESOLVED (needs dat-schema to catch up, or a hand fix).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from schema_check import ds_layout, load_spec, pob_layout, row_size  # noqa: E402

DS_TO_POB = {"foreignrow": "Key", "row": "ShortKey", "enumrow": "Enum", "string": "String", "bool": "Bool",
             "i32": "Int", "u32": "UInt", "f32": "Float", "i16": "UInt16", "u16": "UInt16"}
FILLER = {1: "Bool", 2: "UInt16", 4: "Int", 8: "Interval", 16: "Key"}


def ds_column(c: dict, pob_name: str | None, old: dict | None) -> list[dict]:
    t = c["type"]
    if c["array"]:
        col = {"type": DS_TO_POB.get(t, "Int"), "list": True}
    elif c.get("interval") and t in ("i32", "u32"):
        col = {"type": "Interval", "list": False}
    elif t in DS_TO_POB:
        col = {"type": DS_TO_POB[t], "list": False}
    else:  # u8/i8/u64/i64/f64: no PoB type; an unnamed filler of the same size keeps the offsets right
        size = {"u8": 1, "i8": 1, "u64": 8, "i64": 8, "f64": 8}[t] * (2 if c.get("interval") else 1)
        return [{"name": "", "type": FILLER[size], "list": False, "refTo": "", "width": 150}]
    ref = (c.get("references") or {}).get("table") or ""
    if col["type"] not in ("Key", "ShortKey", "Enum"):
        ref = ""
    if old and old.get("refTo") and col["type"] in ("Key", "ShortKey", "Enum"):
        ref = old["refTo"]  # PoB's own spelling of the table
    col.update(name=pob_name if pob_name is not None else (c["name"] or ""), refTo=ref,
               width=(old or {}).get("width", 150))
    if col["type"] == "Enum" and old and "enumBase" in old:
        col["enumBase"] = old["enumBase"]
    # (PBEXPORT2, RELEASE_DAY 1d on 27312575) PoB's scripts depend on its own representation of a column: dat-schema's
    # ActiveSkills.SkillTotemId is an enumrow (-> a row object, nil when empty) where PoB reads SkillTotem as an Int and
    # compares it with 25 (skills.lua 429: "attempt to compare nil with number"). Where the PoB column it aligns to has
    # the same byte size and list-ness, keep PoB's type and refTo: the offsets stay dat-schema's, the reading PoB's.
    if old and old.get("type") and bool(old.get("list")) == col["list"] and old["type"] != col["type"]             and (col["list"] or TYPE_SIZE.get(old["type"]) == TYPE_SIZE.get(col["type"])):
        KEPT_POB_TYPES.append(f'{col["name"]}: {col["type"]} -> PoB {old["type"]}')
        col["type"], col["refTo"] = old["type"], old.get("refTo", "")
        if "enumBase" in old:
            col["enumBase"] = old["enumBase"]
        elif "enumBase" in col and col["type"] != "Enum":
            del col["enumBase"]
    return [col]


TYPE_SIZE = {"Bool": 1, "UInt16": 2, "Int": 4, "UInt": 4, "Float": 4, "Enum": 4, "ShortKey": 8, "String": 8,
             "Interval": 8, "Key": 16}
KEPT_POB_TYPES: list[str] = []


def lua_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def write_spec(spec: dict, path: Path) -> None:
    out = ["return {"]
    for name in sorted(spec):
        out.append(f"\t{name}={{")
        for i, c in enumerate(spec[name], 1):
            out.append(f"\t\t[{i}]={{")
            for k in sorted(c):
                v = c[k]
                val = ("true" if v else "false") if isinstance(v, bool) else str(v) if isinstance(v, (int, float)) else lua_str(v)
                out.append(f"\t\t\t{k}={val},")
            out[-1] = out[-1].rstrip(",")
            out.append("\t\t},")
        out[-1] = out[-1].rstrip(",")
        out.append("\t},")
    out[-1] = out[-1].rstrip(",")
    out.append("}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True, type=Path)
    ap.add_argument("--ggpk", required=True, type=Path)
    ap.add_argument("--schema", required=True, type=Path)
    ap.add_argument("--align", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--report", type=Path)
    a = ap.parse_args()
    spec = load_spec(a.spec, full=True)
    align = json.loads(a.align.read_text(encoding="utf-8"))
    schema = json.loads(a.schema.read_text(encoding="utf-8"))
    ds = {}
    for t in schema["tables"]:
        key = t["name"].lower()
        if key not in ds or (t["validFor"] & 2 and not ds[key]["validFor"] & 2):
            ds[key] = t
    files = {p.stem.lower(): p for p in a.ggpk.rglob("*.datc64")}
    report = {"kept": 0, "rebuilt": {}, "unresolved": {}}
    new = {}
    for name, cols in spec.items():
        new[name] = cols
        f = files.get(name)
        if not f:
            report["kept"] += 1
            continue
        rows, size = row_size(f)
        pw = sum(s for _, s, _ in pob_layout(cols))
        if rows == 0 or pw == size:
            report["kept"] += 1
            continue
        t = ds.get(name)
        dw = sum(s for _, s, _ in ds_layout(t)) if t else None
        if dw != size:
            report["unresolved"][name] = {"row": size, "pob": pw, "datschema": dw}
            continue
        inv = {d: p for p, d in align.get(name, {}).items()}
        old_by_name = {c["name"]: c for c in cols if c["name"]}
        rebuilt = []
        kept_before = len(KEPT_POB_TYPES)
        for c in t["columns"]:
            pn = inv.get(c["name"])
            rebuilt += ds_column(c, pn, old_by_name.get(pn) if pn else None)
        KEPT_POB_TYPES[kept_before:] = [f"{name}.{k}" for k in KEPT_POB_TYPES[kept_before:]]  # (AUDIT80 A80-13 (b))
        lost = sorted(n for n in old_by_name if n not in {c["name"] for c in rebuilt})
        new[name] = rebuilt
        report["rebuilt"][name] = {"row": size, "pob_was": pw, "pob_columns_without_counterpart": lost}
    write_spec(new, a.out)
    report["kept_pob_types"] = KEPT_POB_TYPES  # (PBEXPORT2)
    print(json.dumps({"kept": report["kept"], "rebuilt": len(report["rebuilt"]), "kept_pob_types": len(KEPT_POB_TYPES),
                      "unresolved": report["unresolved"]}, indent=1))
    for n, r in report["rebuilt"].items():
        if r["pob_columns_without_counterpart"]:
            print(f"rebuilt {n}: PoB columns with no dat-schema counterpart: {r['pob_columns_without_counterpart']}")
    if a.report:
        a.report.write_text(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
