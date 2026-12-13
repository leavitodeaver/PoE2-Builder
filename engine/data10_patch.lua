-- (R10 MODEL20) Fixes to PoB's 1.0 data (the overlay, engine/data10.lua) made as it loads: no PoB file and no overlay
-- file is changed. Run by data10.lua around Data/SkillStatMap.lua and Data/Skills/*.lua; off with POE2_DATA10_PATCH=off.
--
-- 1. LABELS_10: stat-set labels the 1.0 export renamed, given back the names our models and the bridge look sets up by
--    (PoB stores a socket group's set by INDEX, SkillsTab.lua 349 / 509, so a label is only a name to find it by).
--    PoB 0.5 -> the 1.0 overlay (data/pob-data-1_0/game-27335028): Gas Arrow ("Poison Cloud" -> "Gas Cloud"), Gas
--    Grenade ("Impact" -> "Primary Grenade", "Poison Cloud" -> "Gas Cloud"), Decompose and the Gas Arrow skeleton
--    sniper ("Poison Cloud" -> "Gas Cloud"). The models read these sets by label (models.GAS_ARROW_SETS, LIMIT_SET,
--    NO_HIT_PLAIN, conditions.NO_HIT_STAT_SETS, Assumptions' cloud readers): over the 1.0 data every one missed, so a
--    scored "Gas Cloud" set counted its fake hit (779% Attack Damage at 20) as damage and an Explosion-scored Gas Arrow
--    read no cloud Poison. (The survey of every label PoB 0.5 has and the overlay doesn't: scratch/model20/labels.py,
--    in the MODEL20 report; the other renames there are labels no code looks a set up by.)
-- 2. STAT_MAP_10: "display_fake_attack_hit_gas_poison", 1.0's name on the gas clouds' fake hit (Gas Arrow, Gas Grenade,
--    Poison Trap, Pestilent Volley, Release Toxins and Acidic Concoction's cloud), has no entry in the overlay's
--    SkillStatMap, while 0.5's "display_fake_attack_hit_poison" (what those sets carried in 0.5) is "PoisonChance BASE
--    100 for Attacks" (SkillStatMap.lua 1321). Unmapped, a 1.0 cloud Poisons only with the build's own Poison chance.
--    The same entry is given (an entry PoB already has is never replaced).
-- 3. engine/data10_sets.lua (tools/pbexport/extra_sets10.py, from the game files): stat sets the 1.0 game gives a skill
--    whose template doesn't name them (Acidic Concoction's Gas Cloud and Explosion). Each is built, as PoB's exporter
--    builds a set after the first (Export/Scripts/skills.lua 557-566: the base set's stats merged in), on a copy of
--    the skill's first set, then given the set's own label, flags, effectiveness, stats and per-level BaseMultiplier.
--    Added only while the skill has exactly the sets PoB's export gave it (`have`), so a PoB that exports them itself
--    gets nothing twice.
local M = { applied = { labels = 0, statMap = 0, sets = 0 } }

M.LABELS_10 = {
	GasArrowPlayer = { ["Gas Cloud"] = "Poison Cloud" },
	ToxicGrenadePlayer = { ["Primary Grenade"] = "Impact", ["Gas Cloud"] = "Poison Cloud" },
	CorpseCloudPlayer = { ["Gas Cloud"] = "Poison Cloud" },
	GasShotSkeletonSniperMinion = { ["Gas Cloud"] = "Poison Cloud" },
}

local function statMap10(mod, flag, skill)
	return {
		["display_fake_attack_hit_gas_poison"] = {
			mod("PoisonChance", "BASE", nil, ModFlag.Attack),
			value = 100,
		},
	}
end

local function copy(t)
	if type(t) ~= "table" then
		return t
	end
	local out = { }
	for k, v in pairs(t) do
		out[k] = copy(v)
	end
	return out
end

function M.statMap(map, mod, flag, skill)
	for name, entry in pairs(statMap10(mod, flag, skill)) do
		if map[name] == nil then
			map[name] = entry
			M.applied.statMap = M.applied.statMap + 1
		end
	end
	return map
end

local extra
local function extraSets()
	if extra == nil then
		local path = (BRIDGE_DATA10_PATCH_DIR or ".") .. "/data10_sets.lua"
		local chunk = loadfile(path)
		extra = chunk and chunk() or { skills = { } }
	end
	return extra
end

function M.skills(file, skills)
	for id, renames in pairs(M.LABELS_10) do
		local granted = skills[id]
		if granted and granted.statSets then
			for _, set in ipairs(granted.statSets) do
				if set.label and renames[set.label] then
					set.label = renames[set.label]
					M.applied.labels = M.applied.labels + 1
				end
			end
		end
	end
	for id, want in pairs(extraSets().skills) do
		local granted = skills[id]
		if want.file == file and granted and granted.statSets and #granted.statSets == want.have then
			local base = granted.statSets[1]
			for _, add in ipairs(want.add) do
				local set = copy(base)
				set.label = add.label
				set.baseEffectiveness = add.baseEffectiveness
				set.incrementalEffectiveness = add.incrementalEffectiveness
				set.baseFlags = copy(add.baseFlags)
				set.statMap = nil
				set.constantStats = set.constantStats or { }
				for _, pair in ipairs(add.constantStats) do
					local found = false
					for _, have in ipairs(set.constantStats) do
						if have[1] == pair[1] then
							have[2] = pair[2]
							found = true
						end
					end
					if not found then
						table.insert(set.constantStats, { pair[1], pair[2] })
					end
				end
				set.stats = set.stats or { }
				for _, name in ipairs(add.stats) do
					local found = false
					for _, have in ipairs(set.stats) do
						found = found or have == name
					end
					if not found then
						table.insert(set.stats, name)  -- (after the per-level values' stats: their positions stay)
					end
				end
				for level, row in pairs(set.levels or { }) do
					row.baseMultiplier = add.baseMultiplier[level]
				end
				table.insert(granted.statSets, set)
				M.applied.sets = M.applied.sets + 1
			end
		end
	end
	return skills
end

return M
