r"""ENGINE1 (10 Dec 2026): record PoB's parse of every line in tests/fixtures/engine2/lines.json ONCE, through the probe
server (one slot, a few minutes):

    python tools/probe.py POE2T194xx 10 "ENGINE: ENGINE1 affix parse" -- uv run python -X utf8 tools/engine2/probe_parse.py

with UV_NO_SYNC=1, UV_PROJECT_ENVIRONMENT=C:\PROJECTS\PoE2 Builder\.venv and PYTHONPATH=<this worktree>.

Two readings per line, both PoB's modLib.parseMod (the function bridge.parseLines calls):
  * `parseLines`: bridge.parseLines' own answer (what the audit and the ledger read);
  * `full`: every field of each modifier and of each of its tags (div, limit, stat, threshold, actor ...), which
    parseLines leaves out, for the table. Added at run time as bridge.engine1Parse; engine/bridge.lua is not edited.
Writes tests/fixtures/engine2/pob_parse.json with the PoB pin (engine/pob-pin.json) and builder.__file__ inside.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import builder  # noqa: E402

print("builder from", builder.__file__, flush=True)
from builder.pob.engine import PobEngine  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "engine2"

LUA = r'''
local dkjson = require("dkjson")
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
bridge.engine1Parse = function(args)
	local results = { }
	for i, line in ipairs(args.lines or { }) do
		local list, extra = modLib.parseMod(line)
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
		results[i] = { line = line, supported = list ~= nil and #list > 0 and not extra, extra = extra, mods = mods }
	end
	return { results = results }
end
'''


def main() -> None:
    lines = json.loads((FIX / "lines.json").read_text(encoding="utf-8"))
    started = time.time()
    eng = PobEngine()
    print(f"booted in {time.time() - started:.1f}s; {len(lines)} lines", flush=True)
    eng.lua.run(LUA, "engine1_parse")
    full, plain = {}, {}
    for i in range(0, len(lines), 200):
        chunk = lines[i:i + 200]
        for res in eng.call("engine1Parse", lines=chunk)["results"]:
            full[res["line"]] = res
        for res in eng.call("parseLines", lines=chunk)["results"]:
            plain[res["line"]] = res
    missing = [line for line in lines if line not in full or line not in plain]
    pin = json.loads((ROOT / "engine" / "pob-pin.json").read_text(encoding="utf-8"))
    out = {"pob_pin": pin, "builder_file": builder.__file__, "recorded": time.strftime("%Y-%m-%d %H:%M:%S"),
           "how": "modLib.parseMod via bridge.parseLines (parseLines) and bridge.engine1Parse (full, added at run time)",
           "lines": len(lines), "missing": missing, "full": full, "parseLines": plain}
    (FIX / "pob_parse.json").write_text(json.dumps(out, indent=0, sort_keys=True), encoding="utf-8")
    print(f"parsed {len(full)} lines in {time.time() - started:.1f}s; unsupported "
          f"{sum(1 for v in full.values() if not v['supported'])}; missing {len(missing)}", flush=True)
    eng.close()


if __name__ == "__main__":
    main()
