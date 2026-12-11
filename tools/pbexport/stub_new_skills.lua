-- (PBEXPORT1) Auto-stub skill blocks for gems PoB's skill templates don't name yet (run in the headless export
-- environment, BEFORE Scripts/skills.lua: run_export.py ... <this file's path> skills).
--
-- PoB's skills.lua exports only the skills its hand-kept templates (Export/Skills/*.txt) name with "#skill <id>". A
-- gem new in the game files is therefore missing from PoB until someone adds its block. This adds, for every gem
-- effect in SkillGems whose granted effect (or additional granted effect) no template names, a block with every stat
-- set and flags read from its ActiveSkill's skill types, and NO statMap: PoB's global SkillStatMap then maps its
-- generic stats; skill-specific stats stay unmapped (as for any skill PoB hasn't hand-mapped).
-- The stubs sit in a marked section before each template's final "end"; a rerun replaces the section.
local TEMPLATES = { "act_str", "act_dex", "act_int", "other", "minion", "spectre", "sup_str", "sup_dex", "sup_int" }
local BEGIN, FINISH = "-- PBEXPORT1 auto stubs (begin)", "-- PBEXPORT1 auto stubs (end)"
local FLAG_OF = {
	Attack = "attack", Spell = "spell", Area = "area", Duration = "duration", Projectile = "projectile",
	Melee = "melee", Minion = "minion", Totem = "totem", Chains = "chaining", Warcry = "warcry", Aura = "aura",
	Buff = "buff",
}

local function readAll(path)
	local f = assert(io.open(path, "rb"))
	local text = f:read("*a")
	f:close()
	return text
end

local known, texts = { }, { }
for _, name in ipairs(TEMPLATES) do
	local text = readAll("Skills/" .. name .. ".txt")
	-- drop an earlier run's section
	text = text:gsub("\n?" .. BEGIN:gsub("%p", "%%%0") .. ".-" .. FINISH:gsub("%p", "%%%0") .. "\n?", "\n")
	texts[name] = text
	for id in text:gmatch("#skill (%w+)") do
		known[id] = true
	end
end

local skillTypeName = { }
for row in dat("ActiveSkillType"):Rows() do
	skillTypeName[row._rowIndex] = row.Id
end

local function flagsOf(granted)
	local flags, seen = { }, { }
	local active = granted.ActiveSkill
	if active and active.SkillTypes then
		for _, t in ipairs(active.SkillTypes) do
			local flag = FLAG_OF[skillTypeName[t._rowIndex] or ""]
			if flag and not seen[flag] then
				seen[flag] = true
				flags[#flags + 1] = flag
			end
		end
	end
	return table.concat(flags, " ")
end

-- (GEMMAP1) Per-set lines for stub blocks: statMap / #baseMod lines (and an optional "#flags" line replacing the
-- auto flags), from two files in the template syntax ("#skill <id>", "#set <stat set id>", lines, "#skillEnd"):
--   PBEXPORT1_STUB_STATMAPS  the hand file (tools/pbexport/stub_statmaps.txt: GEMMAP1's mappings, each proven in real
--                            PoB), and
--   PBEXPORT1_STUB_BORROW    the borrowed mappings classify_stubs.py --emit-borrow wrote (a stat another skill's
--                            statMap in PoB's own templates maps the same way everywhere).
-- A set the hand file names takes the hand lines only; otherwise the borrowed ones.
local function readSetLines(path)
	local out = { }
	if not path or path == "" then
		return out
	end
	local f = io.open(path, "rb")
	if not f then
		return out
	end
	local skill, set
	for line in f:lines() do
		line = line:gsub("\r$", "")
		local id = line:match("^#skill%s+(%S+)")
		local setId = line:match("^#set%s+(%S+)")
		if id then
			skill, set = id, nil
			out[skill] = out[skill] or { }
		elseif setId and skill then
			set = { lines = { } }
			out[skill][setId] = set
		elseif line:match("^#skillEnd") then
			skill, set = nil, nil
		elseif set then
			local flags = line:match("^#flags(.*)$")
			if flags then
				set.flags = flags:gsub("^%s+", "")
			elseif not line:match("^%-%-") then
				table.insert(set.lines, line)
			end
		end
	end
	f:close()
	return out
end
local handLines = readSetLines(os.getenv("PBEXPORT1_STUB_STATMAPS"))
local borrowLines = readSetLines(os.getenv("PBEXPORT1_STUB_BORROW"))
local handUsed, borrowUsed = 0, 0

local function block(granted)
	local lines = { "#skill " .. granted.Id }
	local sets = { }
	if granted.GrantedEffectStatSets then
		sets[#sets + 1] = granted.GrantedEffectStatSets.Id
	end
	for _, s in ipairs(granted.AdditionalStatSets or { }) do
		sets[#sets + 1] = s.Id
	end
	if #sets == 0 then
		return nil
	end
	local flags = granted.IsSupport and "" or flagsOf(granted)
	local hand, borrow = handLines[granted.Id] or { }, borrowLines[granted.Id] or { }
	for _, setId in ipairs(sets) do
		local extra = hand[setId] or borrow[setId]
		if hand[setId] then
			handUsed = handUsed + 1
		elseif borrow[setId] then
			borrowUsed = borrowUsed + 1
		end
		local setFlags = extra and extra.flags or flags
		lines[#lines + 1] = "#set " .. setId
		lines[#lines + 1] = "#flags" .. (setFlags ~= "" and (" " .. setFlags) or "")
		for _, l in ipairs(extra and extra.lines or { }) do
			lines[#lines + 1] = l
		end
		lines[#lines + 1] = "#mods"
	end
	lines[#lines + 1] = "#skillEnd"
	return table.concat(lines, "\n")
end

local function templateFor(gem, granted)
	local colour = gem.Str >= 50 and "str" or gem.Dex >= 50 and "dex" or gem.Int >= 50 and "int" or nil
	if granted.IsSupport then
		return "sup_" .. (colour or "int")
	end
	return colour and ("act_" .. colour) or "other"
end

-- Gems PoB left out on purpose in the build the templates were written for (unreleased, removed): their ids, one per
-- line (first column of a TSV), from PBEXPORT1_STUB_BASELINE. Only gems NEW since then get stubs.
local baseline = { }
local baselinePath = os.getenv("PBEXPORT1_STUB_BASELINE")
if baselinePath and baselinePath ~= "" then
	for line in io.lines(baselinePath) do
		local id = line:match("^[^\t]*\t([^\t]+)") or line:match("^(%w+)")
		if id then baseline[id] = true end
	end
end
local skipped = { dnt = 0, baseline = 0, noSupportRow = 0, noTags = 0, nameTaken = 0 }

-- (GEMMAP1) Names of gems PoB already knows (a SkillGems row with an effect a template names). A stub for ANOTHER
-- SkillGems row with the same name (the Earthbound unique's triggered "Spark", the unique Heralds ...) would add a
-- second Gems.lua entry of that name, and PoB's lookup by name then misses the real gem (probe POE2T20250: plain
-- "Spark" fell back to Punch under the overlay). Those stubs are skipped and listed in the log.
local function rowKnown(gem)
	for _, effect in ipairs(gem.GemEffects or { }) do
		if effect.GrantedEffect and known[effect.GrantedEffect.Id] then
			return true
		end
		for _, extra in ipairs(effect.AdditionalGrantedEffects or { }) do
			if known[extra.Id] then
				return true
			end
		end
	end
	return false
end
local takenNames, takenSkipped = { }, { }
for gem in dat("SkillGems"):Rows() do
	local gemName = gem.BaseItemType and gem.BaseItemType.Name or ""
	if gemName ~= "" and rowKnown(gem) then
		takenNames[gemName] = true
	end
end

local added, list = { }, { }
for gem in dat("SkillGems"):Rows() do
	local gemName = gem.BaseItemType and gem.BaseItemType.Name or ""
	local nameTaken = takenNames[gemName] and not rowKnown(gem)
	for _, effect in ipairs(gem.GemEffects or { }) do
		local candidates = { effect.GrantedEffect }
		for _, extra in ipairs(effect.AdditionalGrantedEffects or { }) do
			candidates[#candidates + 1] = extra
		end
		for _, granted in ipairs(candidates) do
			local ok = granted and granted.Id and not known[granted.Id]
			if ok and (gemName:match("%[DNT") or gemName:match("%[UNUSED")) then
				ok = false
				skipped.dnt = skipped.dnt + 1
			elseif ok and nameTaken then
				ok = false
				skipped.nameTaken = skipped.nameTaken + 1
				takenSkipped[#takenSkipped + 1] = granted.Id .. " (" .. gemName .. ")"
			elseif ok and baseline[granted.Id] then
				ok = false
				skipped.baseline = skipped.baseline + 1
			elseif ok and not (function()
				-- the GemEffects row skills.lua's #skill will pick (its first match), not necessarily this one
				local picked = dat("GemEffects"):GetRow("GrantedEffect", granted)
					or dat("GemEffects"):GetRow("AdditionalGrantedEffects", granted)
				if not picked then return true end  -- no gem row: skills.lua writes the skill, no Gems.lua entry
				for _, tag in ipairs(picked.Tags or { }) do
					if tag.Name and tag.Name ~= "" then return true end
				end
			end)() then
				ok = false  -- skills.lua's Gems.lua writer needs a named tag (gemType); placeholders have none
				skipped.noTags = skipped.noTags + 1
			elseif ok and granted.IsSupport and not dat("SupportGems"):GetRow("SkillGem", gem) then
				ok = false  -- skills.lua reads the support's SupportGems row (line ~350)
				skipped.noSupportRow = skipped.noSupportRow + 1
			end
			if ok then
				local text = block(granted)
				if text then
					known[granted.Id] = true
					local name = templateFor(gem, granted)
					added[name] = added[name] or { }
					table.insert(added[name], text)
					list[#list + 1] = string.format("%s\t%s\t%s", name, granted.Id, gem.BaseItemType and gem.BaseItemType.Name or "?")
				end
			end
		end
	end
end

for _, name in ipairs(TEMPLATES) do
	local text = texts[name]
	if added[name] then
		local body = table.concat(added[name], "\n\n")
		local head, tail = text:match("^(.*)\n(end%s*)$")
		assert(head, "template " .. name .. " does not end with 'end'")
		text = head .. "\n" .. BEGIN .. "\n" .. body .. "\n" .. FINISH .. "\n" .. tail
	end
	local f = assert(io.open("Skills/" .. name .. ".txt", "wb"))
	f:write(text)
	f:close()
end
local out = assert(io.open("../../pbexport1_stubs.tsv", "w"))
out:write(table.concat(list, "\n"), "\n")
out:close()
print(string.format("GEMMAP1 stub mappings: %d stat sets from the hand file, %d from borrowed mappings", handUsed, borrowUsed))
print(string.format("PBEXPORT1 stubs: %d skill blocks added (list: pbexport1_stubs.tsv next to src); skipped: %d DNT/UNUSED, %d in the baseline, %d supports without a SupportGems row, %d without a named tag, %d named like a gem PoB knows", #list, skipped.dnt, skipped.baseline, skipped.noSupportRow, skipped.noTags, skipped.nameTaken))
if #takenSkipped > 0 then
	print("GEMMAP1 name-taken stubs skipped: " .. table.concat(takenSkipped, ", "))
end
