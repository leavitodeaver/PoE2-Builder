-- (PBEXPORT1) PoB game data regenerated from the 1.0 game files (builder/pob/data10.py), laid over PoB's own src/Data.
--
-- Run by builder/pob/engine.py BEFORE bootstrap.lua, only when data10.active() (the 1.0 rules on and POE2_POB_DATA=1.0
-- and an overlay folder there). Every read of a relative "Data/..." path (loadfile, dofile, io.open for reading,
-- io.lines: PoB's LoadModule goes through the global loadfile) is served from <overlay>/Data/... when the overlay has
-- that file, else from PoB's own src/Data as always. Writes (PoB's ModCache.lua) are never redirected. No PoB file
-- is modified; the shared vendor checkout is never written.
local dir = ...
BRIDGE_DATA10 = { dir = dir, served = { }, count = 0 }
-- (PBEXPORT2, the manager's ruling 11 Dec 12:13) THE one switch for the bridge's 1.0 patches over PoB's 0.5 data: set
-- here, so it is true exactly when this overlay is loaded (data10.active() at boot, the Python side's same answer).
-- bridge.lua then leaves alone what the overlay already carries at 1.0 (the two-handed damage factor, the weapon-base
-- overrides) and maps / parses what PoB's code lacks for the overlay's new data (Derange's new stats, the Fox Idol's
-- "Other Idols ..." line). grep BRIDGE_POB_DATA_10.
BRIDGE_POB_DATA_10 = true

local l_open, l_loadfile, l_dofile, l_lines = io.open, loadfile, dofile, io.lines

-- (PBEXPORT5, AUDIT87 A80-45) the overlay's 0.5 -> 1.0 stat renames for OUR readers ([old] = { new [, fixed] }),
-- written by the regen (tools/pbexport/regen_pob_data.py write_bridge_stat_renames). bridge.statRenamed10 reads it.
-- An overlay made before it has none: an empty table (our 0.5-id readers then read 0 there, as before).
do
	local chunk = l_loadfile(dir .. "/Data/BridgeStatRenames10.lua")
	local ok, renames = false, nil
	if chunk then
		ok, renames = pcall(chunk)
	end
	BRIDGE_STAT_RENAMES_10 = (ok and type(renames) == "table") and renames or { }
end

local function overlaid(path)
	if type(path) ~= "string" then
		return nil
	end
	local rel = path:gsub("\\", "/"):gsub("^%./", "")
	if rel:sub(1, 5) ~= "Data/" then
		return nil
	end
	local candidate = dir .. "/" .. rel
	local f = l_open(candidate, "rb")
	if not f then
		return nil
	end
	f:close()
	if not BRIDGE_DATA10.served[rel] then
		BRIDGE_DATA10.served[rel] = true
		BRIDGE_DATA10.count = BRIDGE_DATA10.count + 1
	end
	return candidate
end

function loadfile(path, ...)
	return l_loadfile(overlaid(path) or path, ...)
end

function dofile(path, ...)
	return l_dofile(overlaid(path) or path, ...)
end

io.open = function(path, mode, ...)
	if mode == nil or tostring(mode):sub(1, 1) == "r" then
		return l_open(overlaid(path) or path, mode, ...)
	end
	return l_open(path, mode, ...)
end

io.lines = function(path, ...)
	if path == nil then
		return l_lines()
	end
	return l_lines(overlaid(path) or path, ...)
end
