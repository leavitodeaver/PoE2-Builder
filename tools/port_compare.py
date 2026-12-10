r"""(PORT1, 10 Dec 2026) Same numbers on Windows and Linux: ask one PoB engine a fixed set of questions, save the
answers, and compare two saved sets number by number.

    python -X utf8 tools/port_compare.py dump <out.json>          (on each OS: the engine this OS runs)
    python -X utf8 tools/port_compare.py compare <a.json> <b.json> [--report <out.md>]

The questions, in one fixed order (the same calls in the same order on both, so a read that changes state changes it
the same way on both):
  - every build in benchmarks/builds/*.xml and benchmarks/reference/*.txt (PoB codes): loadXml, then the bridge's read
    methods (READS: PoB's whole output table, stats, groups, skills, rates, defences, config, items, tree...), the
    frontier's first FRONTIER_CASES passives as one nodeDeltas batch (the search's what-if numbers) and exportXml;
  - LuaJIT's math library on fixed inputs (MATH_INPUTS per function), the C math library the two OSes do NOT share
    (Windows: MSVC's UCRT; Linux: glibc's libm): bit-exact as %a hex;
  - Python's math module on the same inputs (the builder's own models run on it: same split);
  - PoB's zlib (Deflate / Inflate, build codes): zlib1.dll on Windows, the system libz.so.1 on Linux.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # this folder's builder/, not the venv's

from builder import ROOT  # noqa: E402

READS = ["outputAll", "stats", "summary", "facts", "groups", "sourceLines", "activeSkills", "useRates", "enemyResists",
         "enemyTaken", "costWarnings", "itemMods", "jewelSockets", "curseEffect", "cursesInflicted", "chargeGain",
         "cullSplit", "pointBudget", "equipped", "attributeNodes", "allocatedNodes", "conqueredNodes", "getConfig",
         "supportCandidates", "shockMagnitude", "flammabilityMagnitude", "noFlaskDps", "weaponDamage", "gemCounts",
         "characterRunes", "flaskData", "questOptions", "unsupportedInBuild"]
FRONTIER_CASES = 40
MATH_INPUTS = 3000
MATH_FUNCTIONS = ["exp", "log", "log10", "pow", "sin", "cos", "tan", "atan", "atan2", "asin", "acos", "sqrt", "fmod",
                  "sinh", "cosh", "tanh", "floor", "ceil"]

LUA_MATH = r"""
local n, names = tonumber((...)), { %s }
local out = { }
local seed = 12345
local function rnd()  -- a fixed LCG (exact in doubles: every step stays below 2^53)
  seed = (seed * 16807) %% 2147483647
  return seed / 2147483647
end
local xs, ys = { }, { }
for i = 1, n do
  local scale = 10 ^ (math.floor(rnd() * 12) - 4)
  xs[i] = (rnd() * 2 - 1) * scale
  ys[i] = (rnd() * 2 - 1) * 8
end
for _, name in ipairs(names) do
  local f, row = math[name], { }
  for i = 1, n do
    local x, y = xs[i], ys[i]
    local ok, v
    if name == "pow" then ok, v = pcall(function() return math.abs(x) ^ y end)
    elseif name == "atan2" or name == "fmod" then ok, v = pcall(f, x, y)
    elseif name == "log" or name == "log10" or name == "sqrt" then ok, v = pcall(f, math.abs(x))
    elseif name == "asin" or name == "acos" then ok, v = pcall(f, x %% 1)
    else ok, v = pcall(f, x) end
    row[i] = ok and string.format("%%a", v) or "error"
  end
  out[#out + 1] = name .. "=" .. table.concat(row, ",")
end
local inputs = { }
for i = 1, n do inputs[i] = string.format("%%a,%%a", xs[i], ys[i]) end
out[#out + 1] = "inputs=" .. table.concat(inputs, ";")
return table.concat(out, "\n")
"""

LUA_TREE = r"""
-- every node's position bit-exact (%a), and how close any node sits to any jewel radius's edge (PassiveTree.lua's
-- test: distSquared against outerSquared / innerSquared), as a relative margin: a margin far above the C math
-- library's last-bit noise (~1e-16) means no node can change sides of an edge between Windows and Linux
local tree = build.spec.tree
local coords, ids = { }, { }
for id in pairs(tree.nodes) do ids[#ids + 1] = id end
table.sort(ids)
for _, id in ipairs(ids) do
  local node = tree.nodes[id]
  if node.x then coords[#coords + 1] = string.format("%d:%a:%a", id, node.x, node.y) end
end
-- every radius edge any code tests is a base edge (PoB's inner / outer x PassiveTreeJewelDistanceMultiplier) times a
-- scale S: 1 (PoB, 0.5 rules) or the bridge's 1.0 radius scale 0.7 (bridge.lua's radius block), each times (1 + p/100)
-- for an enlarged radius of p% (bridge.lua enlargedNodes; p = 0..200 covers every sum of radius passives). A node
-- changes sides only if d^2 / base edge is within the noise of some S^2: the least relative gap to the nearest S^2,
-- over every centre the code uses: each node with nodesInRadius (jewel sockets and keystones, PassiveTree.lua 373 / 401)
local m = data.gameConstants["PassiveTreeJewelDistanceMultiplier"]
local edges = { }
for _, r in ipairs(data.jewelRadius) do
  for _, v in ipairs({ r.outer, r.inner }) do
    if v and v > 0 then edges[#edges + 1] = (v * m) ^ 2 end
  end
end
local squares = { }
for _, base in ipairs({ 1, 0.7 }) do
  for p = 0, 200 do squares[#squares + 1] = (base * (1 + p / 100)) ^ 2 end
end
table.sort(squares)
local function nearest(q)
  local lo, hi = 1, #squares
  while hi - lo > 1 do
    local mid = math.floor((lo + hi) / 2)
    if squares[mid] <= q then lo = mid else hi = mid end
  end
  local a, b = math.abs(q - squares[lo]) / squares[lo], math.abs(q - squares[hi]) / squares[hi]
  return a < b and a or b
end
local least, near, pairsTested = math.huge, 0, 0
local placed = { }
for _, node in pairs(tree.nodes) do
  if node.x and node.y then placed[#placed + 1] = node end
end
for _, centre in ipairs(placed) do if centre.nodesInRadius then
  for _, node in ipairs(placed) do
    if node ~= centre then
      local vX, vY = node.x - centre.x, node.y - centre.y
      local d = vX * vX + vY * vY
      for _, edge in ipairs(edges) do
        local q = d / edge
        if q < 10 and q > 0.4 then  -- (S^2 spans 0.49 .. 9: outside 0.4 .. 10 every gap is over 10%)
          pairsTested = pairsTested + 1
          local g = nearest(q)
          if g < least then least = g end
          if g < 1e-9 then near = near + 1 end
        end
      end
    end
  end
end end
return table.concat(coords, ","), string.format("%.6g", least), tostring(near), tostring(pairsTested)
"""


LUA_ZLIB = r"""
local text = { }
for i = 1, 4000 do text[i] = string.format("line %d: %.6f mods {%s}", i, math.sqrt(i), string.rep("ab", i % 17)) end
local data = table.concat(text, "\n")
local packed = Deflate(data)
local gz = Deflate(data, true)
local back = Inflate(packed)
local function hex(s) return (s:gsub(".", function(c) return string.format("%02x", c:byte()) end)) end
return string.format("%d %d %s %s", #packed, #gz, tostring(back == data), hex(packed:sub(1, 64)) .. ".." .. hex(packed:sub(-32)))
"""


def _builds() -> dict[str, str]:
    from builder.pob import codes

    builds = {p.stem: p.read_text(encoding="utf-8") for p in sorted((ROOT / "benchmarks" / "builds").glob("*.xml"))}
    for path in sorted((ROOT / "benchmarks" / "reference").glob("*.txt")):
        try:  # (as benchmarks/run_gates.py: "Reference builds.txt" is notes, not a code)
            builds["ref:" + path.stem] = codes.decode(path.read_text(encoding="utf-8"))
        except (ValueError, zlib.error):
            pass
    return builds


def _ask(engine, method: str, **args):
    try:
        return {"ok": engine.call(method, **args)}
    except Exception as error:  # an error is an answer too: both engines should give the same one
        return {"error": str(error).split("\n")[0][:400]}


def python_math(n: int) -> dict[str, list[str]]:
    """The same inputs as LUA_MATH's LCG, through Python's math module (the builder's models use it)."""
    seed, xs, ys = 12345, [], []

    def rnd() -> float:
        nonlocal seed
        seed = (seed * 16807) % 2147483647
        return seed / 2147483647

    for _ in range(n):
        scale = 10.0 ** (math.floor(rnd() * 12) - 4)
        xs.append((rnd() * 2 - 1) * scale)
        ys.append((rnd() * 2 - 1) * 8)
    out: dict[str, list[str]] = {}
    for name in MATH_FUNCTIONS:
        row = []
        for x, y in zip(xs, ys):
            try:
                if name == "pow":
                    v = math.pow(abs(x), y)
                elif name in ("atan2", "fmod"):
                    v = getattr(math, name)(x, y)
                elif name in ("log", "log10", "sqrt"):
                    v = getattr(math, name)(abs(x))
                elif name in ("asin", "acos"):
                    v = getattr(math, name)(x % 1)
                else:
                    v = getattr(math, name)(x)
                row.append(float(v).hex())
            except (ValueError, OverflowError):
                row.append("error")
        out[name] = row
    return out


def dump(out: Path) -> None:
    import builder
    from builder.pob.engine import PobEngine

    started = time.time()
    engine = PobEngine()
    result: dict = {"meta": {"platform": platform.platform(), "python": sys.version.split()[0],
                             "builder": builder.__file__, "boot_seconds": round(engine.boot_seconds, 2)}}
    lua = engine.lua
    result["meta"]["jit"] = lua.run("return jit.version .. ' ' .. jit.arch .. ' ' .. tostring(jit.status())", "v")[0].decode()
    print("builder from", builder.__file__, "|", result["meta"]["jit"], "|", result["meta"]["platform"], flush=True)
    text = lua.run(LUA_MATH % ", ".join(f'"{n}"' for n in MATH_FUNCTIONS), "port_math", str(MATH_INPUTS))[0].decode()
    result["lua_math"] = {k: v.split(",") if k != "inputs" else v.split(";") for k, v in
                          (line.split("=", 1) for line in text.split("\n"))}
    result["python_math"] = python_math(MATH_INPUTS)
    result["zlib"] = lua.run(LUA_ZLIB, "port_zlib")[0].decode()
    builds = {}
    for name, xml in _builds().items():
        t = time.time()
        answers = {"loadXml": _ask(engine, "loadXml", xml=xml)}
        for method in READS:
            answers[method] = _ask(engine, method)
        frontier = _ask(engine, "frontier", maxDistance=3)
        answers["frontier"] = frontier
        nodes = frontier.get("ok") or []
        ids = sorted({str(n["id"]) if isinstance(n, dict) and "id" in n else str(n) for n in
                      (nodes.get("nodes", []) if isinstance(nodes, dict) else nodes)})[:FRONTIER_CASES]
        answers["nodeDeltas"] = _ask(engine, "nodeDeltas", cases=[{"add": [int(i) if i.isdigit() else i], "addPaths": True}
                                                                    for i in ids])
        answers["exportXml"] = _ask(engine, "exportXml")
        if not builds:  # (after the first build: the tree is loaded)
            coords, least, near, tested = (v.decode() for v in lua.run(LUA_TREE, "port_tree"))
            result["tree"] = {"coords": coords.split(","), "least_margin": float(least), "near": int(near),
                              "tested": int(tested)}
        builds[name] = answers
        errors = sum(1 for a in answers.values() if "error" in a)
        print(f"{name}: {len(answers)} answers ({errors} errors), {time.time() - t:.1f}s", flush=True)
    result["builds"] = builds
    result["meta"]["seconds"] = round(time.time() - started, 1)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, sort_keys=True), encoding="utf-8")
    engine.close()
    print("wrote", out, f"{out.stat().st_size / 1e6:.1f} MB in {result['meta']['seconds']}s")


TIMING = {"seconds", "boot_seconds", "time", "elapsed"}
ROOTS: list[str] = []  # each side's project folder (from its meta.builder): an error message names it, and differs


def _rooted(text: str) -> str:
    for root in ROOTS:
        text = text.replace(root, "<ROOT>")
    return text


def _number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            try:
                return float.fromhex(value) if value.startswith(("0x", "-0x")) else None
            except ValueError:
                return None
    return None


def _ulps(a: float, b: float) -> float:
    if a == b:
        return 0.0
    if math.isnan(a) or math.isnan(b) or math.isinf(a) or math.isinf(b):
        return math.inf
    return abs(a - b) / max(math.ulp(max(abs(a), abs(b))), 5e-324)


def walk(a, b, path: str, diffs: list, counts: dict) -> None:
    """Every difference between two answers: numbers (relative size and ULPs), then anything else."""
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(set(a) | set(b)):
            if key in TIMING:
                continue
            if key not in a or key not in b:
                diffs.append({"path": f"{path}.{key}", "kind": "missing", "a": key in a, "b": key in b})
                continue
            walk(a[key], b[key], f"{path}.{key}", diffs, counts)
        return
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            diffs.append({"path": path, "kind": "length", "a": len(a), "b": len(b)})
        elif a != b:
            key = lambda item: json.dumps(item, sort_keys=True)  # noqa: E731
            if sorted(a, key=key) == sorted(b, key=key):
                # the same items in another order (a Lua table walked with pairs(): LuaJIT's string hashes are seeded
                # per process, so the order differs between two runs on ONE machine as well): counted once, then the
                # items compared in one canonical order
                diffs.append({"path": path, "kind": "order", "a": len(a), "b": len(b)})
                a, b = sorted(a, key=key), sorted(b, key=key)
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f"{path}[{i}]", diffs, counts)
        return
    na, nb = _number(a), _number(b)
    if na is not None and nb is not None:
        counts["numbers"] += 1
        if na != nb and not (math.isnan(na) and math.isnan(nb)):
            rel = abs(na - nb) / max(abs(na), abs(nb))
            diffs.append({"path": path, "kind": "number", "a": a, "b": b, "rel": rel, "ulps": _ulps(na, nb)})
        return
    counts["other"] += 1
    if isinstance(a, str) and isinstance(b, str):
        a, b = _rooted(a), _rooted(b)
    if a != b:
        diffs.append({"path": path, "kind": "value", "a": str(a)[:200], "b": str(b)[:200]})


def compare(a_path: Path, b_path: Path, report: Path | None) -> int:
    a, b = (json.loads(p.read_text(encoding="utf-8")) for p in (a_path, b_path))
    ROOTS[:] = sorted({side["meta"]["builder"].replace("\\", "/").rsplit("/", 2)[0] for side in (a, b)}, key=len,
                      reverse=True)
    lines = [f"# PORT1: {a_path.name} vs {b_path.name}", "",
             f"- A: {a['meta']['platform']} | {a['meta']['jit']} | Python {a['meta']['python']}",
             f"- B: {b['meta']['platform']} | {b['meta']['jit']} | Python {b['meta']['python']}", ""]
    worst = 0
    for section in ("lua_math", "python_math"):
        lines.append(f"## {section} ({MATH_INPUTS} inputs per function; bit-exact comparison)")
        for name in sorted(a[section]):
            if name == "inputs":
                same = a[section][name] == b[section][name]
                lines.append(f"- inputs identical: {same}")
                continue
            xs, ys = a[section][name], b[section].get(name, [])
            bad = [(i, x, y) for i, (x, y) in enumerate(zip(xs, ys)) if x != y]
            ulps = [_ulps(float.fromhex(x), float.fromhex(y)) for _, x, y in bad if "error" not in (x, y)]
            lines.append(f"- {name}: {len(bad)} of {len(xs)} differ" + (f", at most {max(ulps):.0f} ULP" if ulps else ""))
        lines.append("")
    ta, tb = a.get("tree", {}), b.get("tree", {})
    if ta and tb:
        moved = [(x, y) for x, y in zip(ta["coords"], tb["coords"]) if x != y]
        lines += ["## passive tree (node positions bit-exact; radius edges)",
                  f"- {len(moved)} of {len(ta['coords'])} nodes' positions differ in any bit: {moved[:5]}",
                  f"- radius tests (node x socket x radius edge): {ta['tested']}; least relative margin to an edge "
                  f"A {ta['least_margin']:.3g} / B {tb['least_margin']:.3g}; within 1e-9 of an edge: A {ta['near']} / "
                  f"B {tb['near']}", ""]
    lines += ["## zlib", f"- A: {a['zlib'][:60]}...", f"- B: {b['zlib'][:60]}...", f"- identical: {a['zlib'] == b['zlib']}", ""]
    lines.append("## PoB answers per build")
    total = {"numbers": 0, "other": 0, "diffs": 0}
    all_diffs = []
    for build in sorted(set(a["builds"]) | set(b["builds"])):
        diffs, counts = [], {"numbers": 0, "other": 0}
        walk(a["builds"].get(build), b["builds"].get(build), build, diffs, counts)
        numeric = [d for d in diffs if d["kind"] == "number"]
        rel = max((d["rel"] for d in numeric), default=0.0)
        lines.append(f"- {build}: {counts['numbers']} numbers, {counts['other']} other values; {len(numeric)} numbers "
                     f"differ (largest relative {rel:.3g}), {len(diffs) - len(numeric)} other differences")
        total["numbers"] += counts["numbers"]
        total["other"] += counts["other"]
        total["diffs"] += len(diffs)
        all_diffs += diffs
        worst = max(worst, len(diffs))
    lines += ["", f"**Total: {total['numbers']} numbers and {total['other']} other values; {total['diffs']} differences.**", ""]
    if all_diffs:
        lines.append("## Every difference (largest first)")
        for d in sorted(all_diffs, key=lambda d: -d.get("rel", 1.0))[:300]:
            lines.append(f"- {d}")
    text = "\n".join(lines)
    print(text)
    if report:
        report.write_text(text + "\n", encoding="utf-8")
    return 1 if total["diffs"] else 0


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("dump")
    d.add_argument("out", type=Path)
    c = sub.add_parser("compare")
    c.add_argument("a", type=Path)
    c.add_argument("b", type=Path)
    c.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.command == "dump":
        dump(args.out)
    else:
        sys.exit(compare(args.a, args.b, args.report))


if __name__ == "__main__":
    main()
