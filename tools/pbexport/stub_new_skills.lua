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


-- PoB's skills.lua reads a support's SupportGems row unguarded (347-363, 985-986): a support gem with no such row (15 on
-- 0.5: Infusion, Invocation, Enervation, the Cast on X metas' supports ...) would crash it. In THIS work copy only (never
-- vendor), the three reads are guarded; outputs for every gem that has a row are unchanged.
do
	local path = "Scripts/skills.lua"
	local text = readAll(path)
	local n1, n2, n3
	text, n1 = text:gsub("for _, type in ipairs%(supportGem%.Family%) do", "for _, type in ipairs(supportGem and supportGem.Family or { }) do")
	text, n3 = text:gsub("if supportGem%.Lineage and supportGem%.FlavourText then", "if supportGem and supportGem.Lineage and supportGem.FlavourText then")
	local f = assert(io.open(path, "wb"))
	f:write(text)
	f:close()
	print(string.format("PBEXPORT1 stubs: skills.lua support-row guards: %d + %d (already guarded: 0 + 0 is fine)", n1, n3))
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
local skipped = { unreleased = 0, baseline = 0, noSupportRow = 0 }
local noGemCount = { noSupportRow = 0, noTags = 0, itemMod = 0 }
-- GAP1's unreleased-name pattern (readiness10.py rank 0): "[DNT", "[UNUSED", Playtest, Coming Soon, "{0}"
local function unreleased(name)
	return name:match("%[DNT") or name:match("%[UNUSED") or name:match("Playtest") or name:match("Coming Soon")
		or name:match("{0}")
end

local added, list = { }, { }
local function add(templateName, granted, noGem, why, label)
	local text = block(granted)
	if not text then
		return
	end
	known[granted.Id] = true
	added[templateName] = added[templateName] or { }
	-- #noGem: the skill is exported without a Gems.lua entry (item / passive grants, and gems whose game row PoB's gem
	-- writer can't take: no named tag, or a support without a SupportGems row)
	table.insert(added[templateName], (noGem and "#noGem\n" or "") .. text)
	list[#list + 1] = string.format("%s\t%s\t%s\t%s", templateName, granted.Id, label, noGem and ("noGem: " .. why) or "gem")
end

for gem in dat("SkillGems"):Rows() do
	local gemName = gem.BaseItemType and gem.BaseItemType.Name or ""
	for _, effect in ipairs(gem.GemEffects or { }) do
		local candidates = { effect.GrantedEffect }
		for _, extra in ipairs(effect.AdditionalGrantedEffects or { }) do
			candidates[#candidates + 1] = extra
		end
		for _, granted in ipairs(candidates) do
			if granted and granted.Id and not known[granted.Id] then
				local display = granted.ActiveSkill and granted.ActiveSkill.DisplayName or ""
				if unreleased(gemName) then  -- (display names hold templates like "Command: {0}")
					skipped.unreleased = skipped.unreleased + 1
				elseif baseline[granted.Id] then
					skipped.baseline = skipped.baseline + 1
				else
					-- the GemEffects row skills.lua's #skill will pick (its first match), not necessarily this one
					local picked = dat("GemEffects"):GetRow("GrantedEffect", granted)
						or dat("GemEffects"):GetRow("AdditionalGrantedEffects", granted)
					local named = not picked
					for _, tag in ipairs(picked and picked.Tags or { }) do
						if tag.Name and tag.Name ~= "" then named = true end
					end
					local why
					if not named then
						why = "noTags"  -- skills.lua's Gems.lua writer needs a named tag (gemType)
					elseif granted.IsSupport and not dat("SupportGems"):GetRow("SkillGem", gem) then
						why = "noSupportRow"  -- skills.lua reads the support's SupportGems row
					end
					if why then
						noGemCount[why] = noGemCount[why] + 1
					end
					if why == "noSupportRow" then
						why = nil  -- guarded above: the support keeps its gem entry
					end
					add(why and (granted.IsSupport and "sup_int" or "other") or templateFor(gem, granted), granted, why ~= nil,
						why, gemName)
				end
			end
		end
	end
end

-- Skills granted by item / jewel / flask / charm / limb mods (Mods.GrantedEffect -> GrantedEffectsPerLevel ->
-- GrantedEffect): uniques' "Grants Skill" lines. Player-side mod domains: GAP1's (readiness10.py PLAYER_DOMAINS, dat
-- numbering) and PoB's mods.lua Domains, which number Veiled 28 where GAP1 has 27: both kept. Passive-granted skills
-- (PassiveSkills.GrantedSkill) are SkillGems rows (GAP1 G1-10 a), so the loop above already covers them.
local PLAYER_DOMAINS = { [1] = true, [2] = true, [10] = true, [11] = true, [22] = true, [27] = true, [28] = true, [37] = true }
for mod in dat("Mods"):Rows() do
	if PLAYER_DOMAINS[mod.Domain] or mod.Id:match("Jewel") then
		for _, gel in ipairs(mod.GrantedEffect or { }) do
			local granted = gel.GrantedEffect
			if granted and granted.Id and not known[granted.Id] then
				local display = granted.ActiveSkill and granted.ActiveSkill.DisplayName or ""
				if unreleased(display) or unreleased(mod.Id) then
					skipped.unreleased = skipped.unreleased + 1
				else
					noGemCount.itemMod = noGemCount.itemMod + 1
					add(granted.IsSupport and "sup_int" or "other", granted, true, "itemMod " .. mod.Id, display)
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
out:write("template\teffect\tname\tkind\n", table.concat(list, "\n"), "\n")
out:close()
print(string.format("PBEXPORT1 stubs: %d skill blocks added (list: pbexport1_stubs.tsv next to src); %d of them #noGem (%d gems with no named tag, %d item-mod skills; %d supports without a SupportGems row kept as gems, guarded); skipped: %d unreleased names, %d in the baseline",
	#list, noGemCount.noTags + noGemCount.itemMod, noGemCount.noTags, noGemCount.itemMod,
	noGemCount.noSupportRow, skipped.unreleased, skipped.baseline))
