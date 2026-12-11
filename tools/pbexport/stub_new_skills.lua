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

-- (PBEXPORT2, RELEASE_DAY 1d on 27312575) A template block whose #skill id the game files no longer hold (1.0 renamed
-- GalvanicShards* to GalvanicRounds*) makes skills.lua crash (its #set reads a missing stat set: Common.lua 511 "table
-- index is nil"). In THIS work copy only, such blocks (with a "#noGem" line right before) are dropped and listed; the new
-- ids get auto stubs below, unless tools/pbexport/skill_renames.txt carries the block to them (carry() below).
local goneBlocks = { }
local goneSets = { }
local renameSplit, splitOut = { }, { }  -- (PBEXPORT2) "split <old set> -> <new skill>": filled from skill_renames.txt below
-- PBEXPORT2: inside a kept #skill block, drop each "#set <id>" section (its lines up to the next
-- #set or #skillEnd) whose stat set the build lacks (1.0 removed ToxicDomainPustuleExplosion,
-- AcidicConcoctionPoisonBurstPlayer, TriggeredEmpoweredSparkColdInfusedPlayer while keeping their
-- skills; skills.lua then crashes on a nil index). Returns nil when no #set is left.
local function dropGoneSets(block, name, skillId)
	local lines, kept, skipping, sets, split = { }, 0, false, 0, nil
	for line, nl in block:gmatch("([^\n]*)(\n?)") do
		if line == "" and nl == "" then
			break
		end
		local setId = line:match("^#set (%S+)")
		if setId then
			sets = sets + 1
			skipping = not dat("GrantedEffectStatSets"):GetRow("Id", setId)
			split = nil
			if skipping then
				local into = renameSplit[setId]
				if into and dat("GrantedEffects"):GetRow("Id", into) and dat("GrantedEffectStatSets"):GetRow("Id", into) then
					split = { "#skill " .. into .. nl, "#set " .. into .. nl }
					splitOut[#splitOut + 1] = split
					goneSets[#goneSets + 1] = name .. ":" .. skillId .. "/" .. setId .. " (split into #skill " .. into .. ")"
				else
					goneSets[#goneSets + 1] = name .. ":" .. skillId .. "/" .. setId
				end
			else
				kept = kept + 1
			end
		elseif line:match("^#skillEnd") then
			skipping = false
			split = nil
		elseif split then
			split[#split + 1] = line .. nl
		end
		if not skipping then
			lines[#lines + 1] = line .. nl
		end
	end
	for _, s in ipairs(splitOut) do  -- a split section becomes its own block, emitted after this one
		if not s.done then
			s.done = true
			local eol = s[1]:match("\r?\n$") or "\n"
			s[#s + 1] = "#skillEnd" .. eol
			lines[#lines + 1] = (lines[#lines] and lines[#lines]:match("\n$") and "" or eol) .. eol .. table.concat(s)
		end
	end
	if sets > 0 and kept == 0 then
		return nil
	end
	return table.concat(lines)
end
-- (PBEXPORT2, the manager's 11 Dec 10:07 ask) tools/pbexport/skill_renames.txt (path in PBEXPORT2_SKILL_RENAMES): a
-- gone block named there is carried to its new id(s) with its hand data (#flags, statMap, #baseMod ...), its #set ids
-- rewritten by the file's set pairs, instead of being dropped.
local renameSkill, renameSet, carried, carrySkipped = { }, { }, { }, { }
do
	local path = os.getenv("PBEXPORT2_SKILL_RENAMES")
	local f = path and io.open(path, "rb")
	if f then
		for line in f:read("*a"):gmatch("[^\r\n]+") do
			local kind, old, new = line:match("^(%a+)%s+(%S+)%s*%->%s*(.-)%s*$")
			if kind == "skill" then
				renameSkill[old] = { }
				for id in new:gmatch("[^,%s]+") do
					table.insert(renameSkill[old], id)
				end
			elseif kind == "set" then
				renameSet[old] = new
			elseif kind == "split" then
				renameSplit[old] = new
			end
		end
		f:close()
	end
end
local function carry(block, id, name)
	local targets = renameSkill[id]
	if not targets then
		return nil
	end
	for _, newId in ipairs(targets) do
		if not dat("GrantedEffects"):GetRow("Id", newId) then
			carrySkipped[#carrySkipped + 1] = name .. ":" .. id .. " (no " .. newId .. ")"
			return nil
		end
	end
	local out = { }
	for _, newId in ipairs(targets) do
		local b = block:gsub("^#skill " .. id, "#skill " .. newId, 1)
		b = b:gsub("\n#set (%S+)", function(set)
			return "\n#set " .. (renameSet[set] or set)
		end)
		b = dropGoneSets(b, name, newId)
		if b then
			out[#out + 1] = b
			carried[#carried + 1] = name .. ":" .. id .. "->" .. newId
		end
	end
	return #out > 0 and table.concat(out, "\n") or nil
end
local function dropGone(text, name)
	local out, pos = { }, 1
	while true do
		local s, e, id = text:find("#skill (%w+)", pos)
		if not s then
			break
		end
		local _, stop = text:find("#skillEnd", e + 1, true)
		stop = stop or #text
		local block
		if dat("GrantedEffects"):GetRow("Id", id) then
			block = dropGoneSets(text:sub(s, stop), name, id)
		else
			block = carry(text:sub(s, stop), id, name)
		end
		if block then
			out[#out + 1] = text:sub(pos, s - 1) .. block
		else
			local keep = text:sub(pos, s - 1)
			keep = keep:gsub("#noGem\r?\n$", "")
			out[#out + 1] = keep
			goneBlocks[#goneBlocks + 1] = name .. ":" .. id
		end
		pos = stop + 1
	end
	out[#out + 1] = text:sub(pos)
	return table.concat(out)
end

local known, texts = { }, { }
for _, name in ipairs(TEMPLATES) do
	local text = readAll("Skills/" .. name .. ".txt")
	-- drop an earlier run's section
	text = text:gsub("\n?" .. BEGIN:gsub("%p", "%%%0") .. ".-" .. FINISH:gsub("%p", "%%%0") .. "\n?", "\n")
	text = dropGone(text, name)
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
local skipped = { unreleased = 0, baseline = 0, noSupportRow = 0, nameTaken = 0 }
local noGemCount = { noSupportRow = 0, noTags = 0, itemMod = 0 }
-- GAP1's unreleased-name pattern (readiness10.py rank 0): "[DNT", "[UNUSED", Playtest, Coming Soon, "{0}"
local function unreleased(name)
	return name:match("%[DNT") or name:match("%[UNUSED") or name:match("Playtest") or name:match("Coming Soon")
		or name:match("{0}")
end

-- (GEMMAP1) Names of gems PoB already knows (a SkillGems row with an effect a template names). A stub for ANOTHER
-- SkillGems row with the same name (the Earthbound unique's triggered "Spark", the unique Heralds ...) would add a
-- second Gems.lua entry of that name, and PoB's lookup by name then misses the real gem (probe POE2T20250: plain
-- "Spark" fell back to Punch under the overlay). Those stubs are skipped and listed in the log.
local templateKnown = { }  -- frozen before any stub is added (add() marks stubs in `known`)
for id in pairs(known) do templateKnown[id] = true end
local function rowKnown(gem)
	for _, effect in ipairs(gem.GemEffects or { }) do
		if effect.GrantedEffect and templateKnown[effect.GrantedEffect.Id] then
			return true
		end
		for _, extra in ipairs(effect.AdditionalGrantedEffects or { }) do
			if templateKnown[extra.Id] then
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
	local nameTaken = takenNames[gemName] and not rowKnown(gem)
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
				elseif nameTaken then
					-- (GEMMAP1) a 2nd Gems.lua entry with a known gem's name breaks PoB's lookup of the real gem. The
					-- manager's ruling (11 Dec): these item-granted duplicates stay out of the gem list.
					skipped.nameTaken = skipped.nameTaken + 1
					takenSkipped[#takenSkipped + 1] = granted.Id .. " (" .. gemName .. ")"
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
print(string.format("GEMMAP1 stub mappings: %d stat sets from the hand file, %d from borrowed mappings", handUsed, borrowUsed))
print(string.format("PBEXPORT1 stubs: %d skill blocks added (list: pbexport1_stubs.tsv next to src); %d of them #noGem (%d gems with no named tag, %d item-mod skills; %d supports without a SupportGems row kept as gems, guarded); skipped: %d unreleased names, %d in the baseline, %d named like a gem PoB knows",
	#list, noGemCount.noTags + noGemCount.itemMod, noGemCount.noTags, noGemCount.itemMod,
	noGemCount.noSupportRow, skipped.unreleased, skipped.baseline, skipped.nameTaken))
if #takenSkipped > 0 then
	print("GEMMAP1 name-taken stubs skipped: " .. table.concat(takenSkipped, ", "))
end
if #carried > 0 then
	print("PBEXPORT2 template blocks carried to the build's renamed ids (skill_renames.txt): " .. table.concat(carried, ", "))
end
if #carrySkipped > 0 then
	print("PBEXPORT2 WARNING: skill_renames.txt lines skipped (a new id isn't in this build): " .. table.concat(carrySkipped, ", "))
end
if #goneSets > 0 then
	print("PBEXPORT2 template #set sections dropped (their stat set isn't in this build's GrantedEffectStatSets): " .. table.concat(goneSets, ", "))
end
if #goneBlocks > 0 then
	print("PBEXPORT2 template blocks dropped (their #skill id isn't in this build's GrantedEffects): " .. table.concat(goneBlocks, ", "))
end
