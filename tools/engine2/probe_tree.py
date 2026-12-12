r"""ENGINE2 (10 Dec 2026): record PoB's reading of the passive tree's lines ONCE, through the probe server (one slot):

    python tools/probe.py POE2T195xx 10 "ENGINE: ENGINE2 tree parse" -- uv run python -X utf8 tools/engine2/probe_tree.py

with UV_NO_SYNC=1, UV_PROJECT_ENVIRONMENT=C:\PROJECTS\PoE2 Builder\.venv and PYTHONPATH=<this worktree>.

Records, into tests/fixtures/engine2/tree_parse.json:
  full    modLib.parseMod (as the bridge has it) of every text in tree_lines.json, every modifier and tag field
  raw     the same through PoB's OWN parseMod: engine/bridge.lua wraps modLib.parseMod ~15 times (our parse
          corrections: tags added, lines PoB leaves unparsed read); the innermost function is found by walking the
          wrappers' upvalues (`parse` / `parseBefore`)
  nodes   PoB's PassiveTree:ProcessStats (the class method; applyPassiveCorrections is never called here) run on a
          copy of each node's lines (tree_nodes.json): per line {supported, combined, mods}, through the bridge's
          parseMod; nodes_raw the same through PoB's own
  wrappers  each wrapper's bridge.lua line; changed_by: for each text whose raw and full parses differ, the wrappers
          (bridge.lua line) that change it
and, for ENGINE1's affix table, tests/fixtures/engine2/pob_parse_raw.json: PoB's own parseMod of ENGINE1's lines.json
(ENGINE1 recorded them through the bridge's wrappers), with changed_by.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import builder  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "engine2"

LUA = r'''
local function clean(v, depth)
	if type(v) ~= "table" then
		if type(v) == "function" then return "<function>" end
		return v
	end
	if depth > 5 then return "<deep>" end
	local n, keys = #v, 0
	for _ in pairs(v) do keys = keys + 1 end
	if n > 0 and keys == n then
		local out = { }
		for i = 1, n do out[i] = clean(v[i], depth + 1) end
		return out
	end
	local out = { }
	for k, x in pairs(v) do
		out[type(k) == "string" and k or ("[" .. tostring(k) .. "]")] = clean(x, depth + 1)
	end
	return out
end
local function full(list)
	local mods = { }
	for _, mod in ipairs(list or { }) do
		local tags = { }
		for j, tag in ipairs(mod) do tags[j] = clean(tag, 1) end
		local fields = { }
		for k, x in pairs(mod) do
			if type(k) == "string" and k ~= "name" and k ~= "type" and k ~= "value" and k ~= "flags"
					and k ~= "keywordFlags" then
				fields[k] = clean(x, 1)
			end
		end
		mods[#mods + 1] = { name = mod.name, type = mod.type, value = clean(mod.value, 1), flags = mod.flags,
			keywordFlags = mod.keywordFlags, tags = tags, fields = next(fields) and fields or nil }
	end
	return mods
end
-- the chain of parseMod wrappers, outermost first, down to PoB's own
local chain = { }
do
	local f = modLib.parseMod
	while f do
		local info = debug.getinfo(f, "S")
		chain[#chain + 1] = { fn = f, line = info.linedefined, src = info.short_src }
		local inner
		for u = 1, 60 do
			local name, val = debug.getupvalue(f, u)
			if not name then break end
			if (name == "parse" or name == "parseBefore") and type(val) == "function" then
				inner = val
				break
			end
		end
		f = inner
	end
end
local raw = chain[#chain].fn
local function sig(list, extra)
	local out = { tostring(extra) }
	for _, mod in ipairs(list or { }) do out[#out + 1] = modLib.formatMod(mod) end
	return table.concat(out, ";")
end
local function parseWith(fn, line)
	local list, extra = fn(line)
	return { line = line, supported = list ~= nil and #list > 0 and not extra, has_list = list ~= nil, extra = extra,
		mods = full(list) }
end
bridge.engine2Wrappers = function(args)
	local out = { }
	for i, c in ipairs(chain) do out[i] = { line = c.line, src = c.src } end
	return { chain = out }
end
bridge.engine2Parse = function(args)
	local results = { }
	for i, line in ipairs(args.lines or { }) do
		local a = parseWith(chain[1].fn, line)
		local b = parseWith(raw, line)
		local changed = { }
		local la, ea = chain[1].fn(line)
		local lr, er = raw(line)
		if sig(la, ea) ~= sig(lr, er) then
			-- which wrappers change it: each level's answer against the level inside it
			for k = 1, #chain - 1 do
				local l1, e1 = chain[k].fn(line)
				local l2, e2 = chain[k + 1].fn(line)
				if sig(l1, e1) ~= sig(l2, e2) then changed[#changed + 1] = chain[k].line end
			end
		end
		results[i] = { line = line, full = a, raw = b, changed_by = changed }
	end
	return { results = results }
end
bridge.engine2Nodes = function(args)
	local tree = build.spec.tree
	local results = { }
	for _, unit in ipairs(args.units or { }) do
		local out = { }
		for pass, fn in ipairs({ chain[1].fn, raw }) do
			local saved = modLib.parseMod
			modLib.parseMod = fn
			local lines = { }
			for i, l in ipairs(unit.lines) do lines[i] = l end
			local copy = { sd = lines, id = 0, type = "Normal", dn = "engine2" }
			local ok, err = pcall(tree.ProcessStats, tree, copy)
			modLib.parseMod = saved
			local rec = { }
			if not ok then
				rec = { error = tostring(err) }
			else
				for i = 1, #copy.sd do
					local m = copy.mods[i] or { }
					rec[i] = { supported = m.list ~= nil and not m.extra and not m.combined, combined = m.combined or false,
						extra = m.extra, mods = (m.list and not m.extra) and full(m.list) or { } }
				end
			end
			out[pass] = rec
		end
		results[#results + 1] = { id = unit.id, bridge = out[1], raw = out[2] }
	end
	return { results = results, treeVersion = build.spec.treeVersion,
		patched = rawget(tree, "ProcessStats") ~= nil }
end
'''


def compact(out: dict) -> dict:
    """Keep PoB's own (raw) readings only where they differ from the bridge's: `raw` holds the texts in changed_by,
    `nodes_raw` the nodes whose reading differs (the rest are the same as `full` / `nodes`)."""
    out["raw"] = {t: out["raw"][t] for t in out.get("changed_by", {}) if t in out["raw"]}
    out["nodes_raw"] = {u: r for u, r in out.get("nodes_raw", {}).items() if r != out["nodes"].get(u)}
    out["compact"] = "raw / nodes_raw keep only the entries that differ from full / nodes"
    return out


def main(sub: str = "") -> None:
    """sub: a fixture sub-folder (`--dir tree10`: the 1.0 PREVIEW tree, tools/engine2/derive_tree10.py): its
    tree_lines.json / tree_nodes.json in, its tree_parse.json out; ENGINE1's affix re-recording is skipped."""
    global FIX
    if sub:
        FIX = FIX / sub
    print("builder from", builder.__file__, flush=True)
    from builder.pob.engine import PobEngine
    started = time.time()
    lines = json.loads((FIX / "tree_lines.json").read_text(encoding="utf-8"))
    nodes = json.loads((FIX / "tree_nodes.json").read_text(encoding="utf-8"))
    affix_lines = [] if sub else json.loads((FIX / "lines.json").read_text(encoding="utf-8"))
    eng = PobEngine()
    print(f"booted in {time.time() - started:.1f}s; {len(lines)} tree texts, {len(nodes)} nodes, "
          f"{len(affix_lines)} affix texts", flush=True)
    eng.lua.run(LUA, "engine2_parse")
    chain = eng.call("engine2Wrappers")["chain"]
    print("parseMod chain:", chain, flush=True)

    def parse_all(texts):
        full, raw, changed = {}, {}, {}
        for i in range(0, len(texts), 200):
            for res in eng.call("engine2Parse", lines=texts[i:i + 200])["results"]:
                full[res["line"]], raw[res["line"]] = res["full"], res["raw"]
                if res["changed_by"]:
                    changed[res["line"]] = res["changed_by"]
        return full, raw, changed

    full, raw, changed = parse_all(lines)
    units = [{"id": k, "lines": v} for k, v in sorted(nodes.items())]
    rec_nodes, rec_raw, meta = {}, {}, {}
    for i in range(0, len(units), 200):
        ans = eng.call("engine2Nodes", units=units[i:i + 200])
        meta = {"treeVersion": ans["treeVersion"], "patched": ans["patched"]}
        for r in ans["results"]:
            rec_nodes[r["id"]], rec_raw[r["id"]] = r["bridge"], r["raw"]
    pin = json.loads((ROOT / "engine" / "pob-pin.json").read_text(encoding="utf-8"))
    out = {"pob_pin": pin, "builder_file": builder.__file__, "recorded": time.strftime("%Y-%m-%d %H:%M:%S"),
           "how": "modLib.parseMod (bridge-wrapped: full; PoB's own: raw); PassiveTree:ProcessStats per node", **meta,
           "wrappers": chain, "full": full, "raw": raw, "changed_by": changed, "nodes": rec_nodes,
           "nodes_raw": rec_raw, "missing": [t for t in lines if t not in full]}
    (FIX / "tree_parse.json").write_text(json.dumps(compact(out), indent=0, sort_keys=True), encoding="utf-8")
    print(f"tree: {len(full)} texts, {len(rec_nodes)} nodes, raw differs on {len(changed)}; {meta}", flush=True)
    if sub:
        eng.close()
        return
    afull, araw, achanged = parse_all(affix_lines)
    (FIX / "pob_parse_raw.json").write_text(json.dumps(
        {"pob_pin": pin, "builder_file": builder.__file__, "recorded": out["recorded"], "wrappers": chain,
         "texts": len(araw), "raw": {t: araw[t] for t in achanged}, "changed_by": achanged}, indent=0, sort_keys=True),
        encoding="utf-8")
    print(f"affix: {len(araw)} texts, raw differs on {len(achanged)}; done in {time.time() - started:.1f}s",
          flush=True)
    eng.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["--compact"]:  # (re-compact a recording made before compact() existed: POE2T19550)
        for name in ("tree_parse.json", "pob_parse_raw.json"):
            doc = json.loads((FIX / name).read_text(encoding="utf-8"))
            if name == "tree_parse.json":
                doc = compact(doc)
            else:
                doc["texts"] = len(doc["raw"])
                doc["raw"] = {t: doc["raw"][t] for t in doc["changed_by"]}
            (FIX / name).write_text(json.dumps(doc, indent=0, sort_keys=True), encoding="utf-8")
    elif sys.argv[1:2] == ["--dir"]:
        main(sys.argv[2])
    else:
        main()
