"""Run Path of Building's own data-export scripts (src/Export/Scripts/*.lua) headless (PBEXPORT1).

PoB's exporter ("Dat View") normally runs in PoB's window. This drives the same Main.lua, dat readers (Dat64File),
spec.lua and scripts on PoB's own LuaJIT (runtime/lua51.dll through builder.pob.lua), with no window:
- the GUI calls are the headless stubs of PoB's own _SimpleGraphic.def.lua;
- directory listings (NewFileSearch, and the scripts' `io.popen('dir ...')`) come from a table this driver builds
  in Python, so no cmd.exe is ever spawned;
- the game files are read from a folder of raw extracted files (tools/extract_raw.mjs, standing in for
  bun_extract_file.exe), which must be (or be junctioned as) <src>/Export/ggpk.

Usage: python run_export.py --src <a PoB src copy> [--runtime <PoB runtime dir>] [scripts ...]
  scripts default: statdesc skills mods. "all" = PoB's Run All (statdesc first, then the rest in its order).
Writes only inside <src> (the scripts write ../Data/...). NEVER point --src at the shared vendor checkout.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the checkout (or worktree) holding this file
sys.path.insert(0, str(ROOT))
from builder.pob.lua import LuaState  # noqa: E402

VENDOR = (ROOT / "vendor").resolve()

BOOT = r"""
local workDir, listingJson, runtimeDir, specPath = ...
package.path = runtimeDir .. "/lua/?.lua;" .. runtimeDir .. "/lua/?/init.lua;" .. package.path
package.cpath = runtimeDir .. "/?.dll;" .. package.cpath
dofile("../_SimpleGraphic.def.lua")
-- the real SimpleGraphic host returns a load error as PLoadModule's first result (the scripts rely on it to try the
-- next folder); the headless stub raises it instead
function PLoadModule(modName, ...)
	if not modName:match("%.lua") then modName = modName .. ".lua" end
	local func, err = loadfile(modName)
	if not func then return "PLoadModule() error loading '" .. modName .. "': " .. tostring(err) end
	return PCall(func, ...)
end
local dkjson = require("dkjson")
local listing = dkjson.decode(listingJson)   -- lower-case dir path (relative to Export, '/' separated) -> {files=..., dirs=...}
local l_require = require
function require(name)
	if name == "lcurl.safe" then return end
	return l_require(name)
end
function GetWorkDir() return workDir end
function IsKeyDown() return false end
function GetTime() return math.floor(os.clock() * 1000) end
function Copy() end
local function norm(p)
	p = p:gsub("\\", "/"):gsub("/+$", "")
	local wd = workDir:gsub("\\", "/")
	if p:lower():sub(1, #wd) == wd:lower() then p = p:sub(#wd + 2) end
	p = p:gsub("^%./", "")
	return p:lower()
end
local function glob2pat(g)
	return "^" .. g:gsub("[%.%-%+%[%]%(%)%^%$%%]", "%%%0"):gsub("%*", ".*"):gsub("%?", ".") .. "$"
end
function NewFileSearch(spec, findDirectories)
	spec = spec:gsub("\\", "/")
	local dir, pat = spec:match("^(.*)/([^/]*)$")
	if not dir then dir, pat = ".", spec end
	local entry = listing[norm(dir)]
	if not entry then return nil end
	local names = { }
	local p = glob2pat(pat:lower())
	for _, n in ipairs(findDirectories and entry.dirs or entry.files) do
		if n:lower():match(p) then names[#names + 1] = n end
	end
	if #names == 0 then return nil end
	local h = { i = 1 }
	function h:GetFileName() return names[self.i] end
	function h:NextFile() self.i = self.i + 1; return self.i <= #names end
	function h:GetFileModifiedTime() return 0 end
	function h:GetFileSize() return 0 end
	return h
end
-- the scripts' `dir "<path>" /b [/ad]` listings, answered from the table (no cmd.exe)
local l_popen = io.popen
io.popen = function(cmd, mode)
	local path, flags = cmd:match('^dir "([^"]+)"(.*)$')
	if not path then error("PBEXPORT1 headless: refusing to spawn: " .. cmd) end
	local entry = listing[norm(path)] or { files = { }, dirs = { } }
	local names = { }
	if not flags:match("/ad") then for _, n in ipairs(entry.files) do names[#names + 1] = n end end
	for _, n in ipairs(entry.dirs) do names[#names + 1] = n end
	local i = 0
	return { lines = function() return function() i = i + 1; return names[i] end end, close = function() end }
end
os.execute = function(cmd) error("PBEXPORT1 headless: refusing os.execute: " .. tostring(cmd)) end

launch = { devMode = true, subScripts = { } }
function launch:ShowErrMsg(fmt, ...) io.stdout:write("PBEXPORT1 launch error: ", string.format(fmt, ...), "\n") end
LoadModule("Main")   -- PoB's Export Main.lua: classes, the main object and its methods (Init is NOT run: it builds the window)
main.inputEvents = { }
main.popups = { }
main.scriptOutput = { }
main.datSpecs = (specPath ~= "" and dofile(specPath)) or LoadModule("spec")
io.stdout:write("PBEXPORT1: spec ", specPath ~= "" and specPath or "Export/spec.lua", "\n")
main.datFileList = { }
main.datFileByName = { }
main.reExportGGPKData = false
main.controls = setmetatable({ }, { __index = function() return { controls = { scrollBar = { } } } end })
main.datSource = { ggpkPath = "headless", datFilePath = workDir .. "\\ggpk\\", label = "headless", spec = "spec.lua" }
-- InitGGPK with a ggpkPath runs ExtractFiles(false): no extraction, but it runs Scripts/enums.lua, as in PoB
main.ggpk = new("GGPKData"):GGPKData("headless", nil, false)
main:LoadDat64Files()
io.stdout:write(string.format("PBEXPORT1: %d dat files loaded\n", #main.datFileList))

function print(text)
	for line in tostring(text):gmatch("[^\r\n]+") do
		io.stdout:write(line, "\n")
		main.scriptOutput[#main.scriptOutput + 1] = { "^7" .. line, height = 14 }
	end
	io.stdout:flush()
end
function printf(...) print(string.format(...)) end
-- copied from Export/Main.lua main:Init (local closures there), unchanged
function processTemplateFile(name, inDir, outDir, directiveTable)
	local state = { }
	local out = io.open(outDir..name..".lua", "w")
	out:write("-- This file is automatically generated, do not edit!\n")
	for line in io.lines(inDir..name..".txt") do
		local spec, args = line:match("#(%a+) ?(.*)")
		if spec then
			if directiveTable[spec] then
				directiveTable[spec](state, args, out)
			else
				printf("Unknown directive '%s'", spec)
			end
		else
			if line:match("^%-%-") or line:match("^local") or line == "" then
				out:write(line, "\n")
			elseif line:match("^legacy") then
				out:write("\t"..line, ",\n")
			else
				out:write("\t\t\t"..line, "\n")
			end
		end
	end
	out:close()
end
function dat(name)
	name = name:lower()
	if #main.datFileList == 0 then error("No .dat files loaded; set GGPK path first") end
	if not main.datFileByName[name] then error(name..".dat not found") end
	return main.datFileByName[name]
end
function getFile(name)
	name = name:lower()
	if not main.ggpk.txt[name] then
		local f = io.open(main.ggpk.oozPath .. name, 'rb')
		if f then
			main.ggpk.txt[name] = f:read("*all")
			f:close()
		else
			ConPrintf("Cannot Find File: %s", main.ggpk.oozPath .. name)
		end
	end
	return main.ggpk.txt[name]
end
function PBEXPORT1_run(script)
	local t0 = os.clock()
	local errMsg = PLoadModule(script:match("%.lua$") and script or ("Scripts/" .. script .. ".lua"))
	if errMsg then
		io.stdout:write("PBEXPORT1 ERROR in ", script, ": ", tostring(errMsg), "\n")
		return "error"
	end
	io.stdout:write(string.format("PBEXPORT1: %s done in %.1f s\n", script, os.clock() - t0))
	return "ok"
end
"""


def build_listing(export_dir: Path) -> dict:
    """Every directory under Export (ggpk included), keyed by its lower-case path relative to Export."""
    out: dict[str, dict] = {}
    for dirpath, dirnames, filenames in os.walk(export_dir, followlinks=True):
        rel = Path(dirpath).relative_to(export_dir).as_posix().lower()
        rel = "." if rel == "." else rel
        out[rel] = {"files": sorted(filenames, key=str.lower), "dirs": sorted(dirnames, key=str.lower)}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, type=Path)
    ap.add_argument("--runtime", type=Path, default=ROOT / "vendor" / "PathOfBuilding-PoE2" / "runtime")
    ap.add_argument("--spec", type=Path, help="a spec.lua to use instead of Export/spec.lua")
    ap.add_argument("scripts", nargs="*", default=["statdesc", "skills", "mods"])
    a = ap.parse_args()
    src = a.src.resolve()
    a.spec = a.spec.resolve() if a.spec else None
    if str(src).lower().startswith(str(VENDOR).lower()) or "vendor" in [p.lower() for p in a.src.parts]:
        raise SystemExit("refusing: --src is inside the shared vendor checkout")
    export = src / "Export"
    if not (export / "ggpk").exists():
        raise SystemExit(f"{export / 'ggpk'} missing: junction it to the extracted game files")
    # a script given as a .lua path (e.g. tools/stub_new_skills.lua) runs from there; names run Export/Scripts/<name>.lua
    scripts = [Path(s).resolve().as_posix() if s.endswith(".lua") else s for s in a.scripts]
    os.chdir(export)
    NOT_IN_ALL = {"passivetree", "assets"}
    if "all" in scripts:
        # NewFileSearch order is the OS's (NTFS: sorted). (PBEXPORT2) Not in "all": passivetree and assets, which shell out
        # to bun_extract_file.exe for tree art / asset sheets (the headless boot refuses os.execute) and write nothing the
        # engine reads (tree 1_0 comes from GGG's JSON via passivetree_ggg); name them to run them anyway. Before this
        # the release-day "all" always ended "error" twice, exit 3: the overlay could never pass checks.export.
        names = sorted(p.stem for p in (export / "Scripts").glob("*.lua") if p.stem not in NOT_IN_ALL)
        rest = [s for s in names if s != "statdesc"]
        at = scripts.index("all")  # main:OnFrame pops remainingScripts from the end
        scripts = scripts[:at] + ["statdesc"] + list(reversed(rest)) + scripts[at + 1:]
    lua = LuaState(a.runtime)
    listing = json.dumps(build_listing(export))
    spec = str(a.spec.resolve()).replace("\\", "/") if a.spec else ""
    lua.run(BOOT, "=pbexport1_boot", str(export), listing, str(a.runtime.resolve()).replace("\\", "/"), spec)
    bad = 0
    for s in scripts:
        t = time.time()
        r = lua.call("PBEXPORT1_run", s)
        print(f"[{s}] {r[0].decode() if r else '?'} ({time.time() - t:.1f}s wall)", flush=True)
        bad += bool(r and r[0] == b"error")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
