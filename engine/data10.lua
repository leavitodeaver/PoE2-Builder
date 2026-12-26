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

-- (R10 MODEL20) engine/data10_patch.lua: fixes to the 1.0 data as it loads (its note); POE2_DATA10_PATCH=off: none.
local patch
if (os.getenv("POE2_DATA10_PATCH") or ""):lower() ~= "off" then
	local here = (debug.getinfo(1, "S").source or ""):gsub("^@", ""):gsub("\\", "/"):match("^(.*)/[^/]*$") or "."
	BRIDGE_DATA10_PATCH_DIR = here
	local chunk, err = l_loadfile(here .. "/data10_patch.lua")
	if not chunk then
		error("data10_patch.lua: " .. tostring(err))
	end
	patch = chunk()
	BRIDGE_DATA10.patch = patch.applied
end

local function patched(path, chunk)
	if not patch or not chunk or type(path) ~= "string" then
		return chunk
	end
	local rel = path:gsub("\\", "/"):gsub("^%./", "")
	if rel == "Data/SkillStatMap.lua" then
		return function(...)
			local make = chunk(...)
			if type(make) ~= "function" then
				return make
			end
			return function(mod, flag, skill)
				return patch.statMap(make(mod, flag, skill), mod, flag, skill)
			end
		end
	end
	local file = rel:match("^Data/Skills/([%w_]+)%.lua$")
	if file then
		return function(...)
			local fill = chunk(...)
			if type(fill) ~= "function" then
				return fill
			end
			return function(skills, ...)
				local out = fill(skills, ...)
				patch.skills(file, skills)
				return out
			end
		end
	end
	-- (PBEXPORT11) Data/Gems.lua, whose chunk returns the gem table: data10_patch.gems adds the game's weapon-pair
	-- Parry gem (its note 4b)
	if rel == "Data/Gems.lua" and patch.gems then
		return function(...)
			local gems = chunk(...)
			if type(gems) == "table" then
				patch.gems(gems)
			end
			return gems
		end
	end
	-- (U231) Data/CharacterMeleeSkills.lua, whose chunk returns the table: data10_patch.characterMeleeSkills lets an off
	-- hand without a row of its own read the game's "Any" row (its note 4c)
	if rel == "Data/CharacterMeleeSkills.lua" and patch.characterMeleeSkills then
		return function(...)
			local skills = chunk(...)
			if type(skills) == "table" then
				patch.characterMeleeSkills(skills)
			end
			return skills
		end
	end
	-- (PBEXPORT9) Data/Bases/<type>.lua, called by PoB's Data.lua with data.itemBases: data10_patch.bases
	local baseFile = rel:match("^Data/Bases/([%w_]+)%.lua$")
	if baseFile and patch.bases then
		return function(...)
			local fill = chunk(...)
			if type(fill) ~= "function" then
				return fill
			end
			return function(itemBases, ...)
				local out = fill(itemBases, ...)
				patch.bases(baseFile, itemBases)
				return out
			end
		end
	end
	return chunk
end

function loadfile(path, ...)
	local chunk, err = l_loadfile(overlaid(path) or path, ...)
	return patched(path, chunk), err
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
