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
	for _, setId in ipairs(sets) do
		lines[#lines + 1] = "#set " .. setId
		lines[#lines + 1] = "#flags" .. (flags ~= "" and (" " .. flags) or "")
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
local skipped = { dnt = 0, baseline = 0, noSupportRow = 0, noTags = 0 }

local added, list = { }, { }
for gem in dat("SkillGems"):Rows() do
	local gemName = gem.BaseItemType and gem.BaseItemType.Name or ""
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
print(string.format("PBEXPORT1 stubs: %d skill blocks added (list: pbexport1_stubs.tsv next to src); skipped: %d DNT/UNUSED, %d in the baseline, %d supports without a SupportGems row, %d without a named tag", #list, skipped.dnt, skipped.baseline, skipped.noSupportRow, skipped.noTags))
