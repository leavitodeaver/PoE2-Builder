"""Compare PoB's dat layouts (Export/spec.lua) with the game files and the community dat-schema (PBEXPORT1).

    python -X utf8 schema_check.py --spec <PoB src>/Export/spec.lua --ggpk <raw game files> --schema <schema.min.json>
                                   [--out <report.json>] [--align-out <names.json>]

For every table in spec.lua whose .datc64 is in --ggpk: the file's real row size, PoB's spec width and dat-schema's
(PoE2 entry) width. A table whose PoB width exceeds the file's row is misread by PoB's scripts; a PoB width below the
row is read fine for the columns it names (Dat64File pads the rest), unless columns were inserted in the middle.
--align-out writes, for tables where both layouts fit the file, PoB column name <- dat-schema column name by byte
offset (the map that lets a later dat-schema be turned into PoB's names).
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the checkout (or worktree) holding this file
sys.path.insert(0, str(ROOT))
from builder.pob.lua import LuaState  # noqa: E402

POB_SIZE = {"Bool": 1, "Int": 4, "UInt16": 2, "UInt": 4, "Interval": 8, "Float": 4, "String": 8, "Enum": 4,
            "ShortKey": 8, "Key": 16}
DS_SIZE = {"bool": 1, "i32": 4, "u32": 4, "f32": 4, "i16": 2, "u16": 2, "string": 8, "enumrow": 4, "row": 8,
           "foreignrow": 16, "u8": 1, "i8": 1, "i64": 8, "u64": 8, "f64": 8}
MARKER = b"\xbb" * 8


def load_spec(path: Path, full: bool = False) -> dict:
    lua = LuaState(ROOT / "vendor" / "PathOfBuilding-PoE2" / "runtime")
    code = """
local path, rt, full = ...
local FULL = full == "1"
package.path = rt .. "/lua/?.lua;" .. package.path
local dkjson = require("dkjson")
local spec = dofile(path)
local out = { }
for name, cols in pairs(spec) do
	local list = { }
	for i, c in ipairs(cols) do
		if FULL then local d = { }; for k, v in pairs(c) do d[k] = v end; d.list = c.list and true or false; list[i] = d
		else list[i] = { name = c.name, type = c.type, list = c.list and true or false, refTo = c.refTo } end
	end
	out[name] = list
end
return dkjson.encode(out)
"""
    rt = str((ROOT / "vendor" / "PathOfBuilding-PoE2" / "runtime").resolve()).replace("\\", "/")
    return json.loads(lua.run(code, "=spec_dump", str(path).replace("\\", "/"), rt, "1" if full else "0")[0])


def row_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    rows = struct.unpack_from("<I", data, 0)[0]
    off = data.find(MARKER, 4)
    return rows, ((off - 4) // rows if rows else 0)


def pob_layout(cols: list) -> list[tuple[int, int, dict]]:
    out, off = [], 0
    for c in cols:
        size = 16 if c["list"] else POB_SIZE[c["type"]]
        out.append((off, size, c))
        off += size
    return out


def ds_layout(table: dict) -> list[tuple[int, int, dict]]:
    out, off = [], 0
    for c in table["columns"]:
        size = 16 if c["array"] else DS_SIZE[c["type"]] * (2 if c.get("interval") else 1)
        out.append((off, size, c))
        off += size
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True, type=Path)
    ap.add_argument("--ggpk", required=True, type=Path)
    ap.add_argument("--schema", required=True, type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--align-out", type=Path)
    a = ap.parse_args()
    spec = load_spec(a.spec)
    schema = json.loads(a.schema.read_text(encoding="utf-8"))
    ds = {}
    for t in schema["tables"]:
        key = t["name"].lower()
        if key not in ds or (t["validFor"] & 2 and not ds[key]["validFor"] & 2):
            ds[key] = t
    files = {p.stem.lower(): p for p in a.ggpk.rglob("*.datc64")}
    report, align = {}, {}
    counts = {"pob_fits": 0, "pob_short": 0, "pob_too_wide": 0, "no_file": 0, "empty": 0}
    for name, cols in sorted(spec.items()):
        f = files.get(name)
        if not f:
            counts["no_file"] += 1
            continue
        rows, size = row_size(f)
        pl = pob_layout(cols)
        pw = sum(s for _, s, _ in pl)
        t = ds.get(name)
        dl = ds_layout(t) if t else []
        dw = sum(s for _, s, _ in dl) if t else None
        if rows == 0:
            state = "empty"
        else:
            state = "pob_fits" if pw == size else "pob_short" if pw < size else "pob_too_wide"
        counts[state] += 1
        report[name] = {"rows": rows, "row": size, "pob": pw, "datschema": dw, "state": state,
                        "datschema_fits": (dw == size) if dw is not None else None}
        if t and rows and dw == size:
            by_off = {o: (s, c) for o, s, c in dl}
            m = {}
            ds_names = {c["name"].lower(): c["name"] for _, _, c in dl if c["name"]}
            for o, s, c in pl:
                if not c["name"]:
                    continue
                hit = by_off.get(o)
                if hit and hit[0] == s and hit[1]["name"]:
                    m[c["name"]] = hit[1]["name"]
                else:  # fall back to the name (dat-schema often adds "Key"/"sKey" to PoB's reference names)
                    n = c["name"].lower()
                    for cand in (n, n + "key", n + "skey", n + "s"):
                        if cand in ds_names:
                            m[c["name"]] = ds_names[cand]
                            break
            align[name] = m
    print(json.dumps(counts))
    bad = {k: v for k, v in report.items() if v["state"] == "pob_too_wide"}
    for k, v in sorted(bad.items()):
        print(f"POB TOO WIDE: {k} row {v['row']} pob {v['pob']} datschema {v['datschema']}")
    ds_bad = sorted(k for k, v in report.items() if v["datschema_fits"] is False and v["rows"])
    print(f"dat-schema width differs from the file for {len(ds_bad)} of {len(report)} tables: {ds_bad[:40]}")
    if a.out:
        a.out.write_text(json.dumps(report, indent=1))
    if a.align_out:
        a.align_out.write_text(json.dumps(align, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
