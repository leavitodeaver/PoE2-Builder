-- (MON1, U325) The monsters a player can raise as a Spectre or tame, from the game's own tables, for every game build
-- (run in the headless export environment BEFORE Scripts/skills.lua and Scripts/minions.lua:
-- run_export.py ... <this file's path> skills minions; regen_pob_data.py does it on each regeneration).
--
-- PoB's minions.lua exports only the monsters its hand-kept Export/Minions/Spectres.txt names, and skills.lua only the
-- monster skills its hand-kept Export/Skills/spectre.txt names. 1.0 added monsters neither file knows, so they were in no
-- list of ours. This walks MonsterVarieties and adds, in marked sections (a rerun replaces them):
--   Minions/Spectres.txt: "#spectre <id>" for every monster that can be had (below) and isn't named yet;
--   Skills/spectre.txt:   a "#skill" block for each of THEIR skills no template names and that does something the
--                         calculator can read, with every stat set and the flags read from its ActiveSkill's types.
-- and writes monsters.tsv next to src: every monster looked at, whether it was added, and the reason if it wasn't.
--
-- WHO CAN BE HAD. The game's own markers, the ones PoB's Scripts/spectreList.lua reads:
--   NotSpectre false; no boss health bar unless a Beast; not a player's minion; a real name, AI and skill; no mod
--   CannotBeUsedAsMinion; no tag unusable_corpse; SpectreOverrides: the form a corpse is raised as.
-- The monster's OWN NotSpectre decides first, then its raised form's marks (the note at `banned`).
-- NotSpectre holds for taming a Rare beast too (0.3.1: "The Bloodthief Queen Monster can no longer be Tamed or bound as a
-- Spectre"; 0.4.0: "The Frozen Mandibles monster can once again no longer be bound as a Spectre or Tamed Beast"; the table
-- has the flag on both, and on the Gilded Beetle and the Boulder Ant the notes disabled). poe2db's Tame Beast page lists 33
-- names the flag blocks, so a row there doesn't show that one can be tamed. It does NOT hold for a Unique beast under The
-- Natural Order: The Vermin Lord's tamed form carries it, and the 1.0.0 notes say that he can be tamed. Those come from
-- MON1_LEAGUE_PLACES (tools/pbexport/monster_places.txt, each line with its evidence), as "The Natural Order".
-- A monster that passes but stands in no pack of a named area is written to monsters.tsv as "no known place" and left out,
-- unless that file names its path.
-- Two varieties with one name, Spirit cost, life, damage and skills are one monster (spectreList.lua's signature, with the
-- two multipliers added): the first is kept.
--
-- A skill PoB lacks is given a block ONLY when none of the monsters PoB already names has it: PoB numbers a monster's skills
-- by the ones it has data for (CalcActiveSkill 1143-1147), and a pasted build saves that number, so a new block on an old
-- monster would move the skill a build chose. Those are listed in monsters.tsv ("skill left out").
local BEGIN, FINISH = "-- MON1 monsters from the game's tables (begin)", "-- MON1 monsters from the game's tables (end)"
local FLAG_OF = {
	Attack = "attack", Spell = "spell", Area = "area", Duration = "duration", Projectile = "projectile",
	Melee = "melee", Chains = "chaining", Triggerable = "triggerable",
}

local function readAll(path)
	local f = assert(io.open(path, "rb"))
	local text = f:read("*a")
	f:close()
	return text
end

local function writeAll(path, text)
	local f = assert(io.open(path, "wb"))
	f:write(text)
	f:close()
end

local function unmarked(text)
	return (text:gsub("\n?" .. BEGIN:gsub("%p", "%%%0") .. ".-" .. FINISH:gsub("%p", "%%%0") .. "\n?", "\n"))
end

-- What the templates name already ------------------------------------------------------------------------------------------
local monsterText = unmarked(readAll("Minions/Spectres.txt"))
local skillText = unmarked(readAll("Skills/spectre.txt"))
local named = { }
for id in monsterText:gmatch("#spectre (%S+)") do
	named[id] = true
end
local knownSkill = { }
for _, name in ipairs({ "act_str", "act_dex", "act_int", "other", "minion" }) do
	for id in readAll("Skills/" .. name .. ".txt"):gmatch("#skill (%w+)") do
		knownSkill[id] = true
	end
end
for id in skillText:gmatch("#skill (%w+)") do
	knownSkill[id] = true
end

-- Where each variety stands (minions.lua's three ways: a pack's entries, its bosses and its added monsters; an endgame map's
-- native packs), by row, so once for all --------------------------------------------------------------------------------
local places = { }
local function areaName(area)
	if area and area.Name == "The Ziggurat Refuge" then
		return "Found in Maps"  -- (minions.lua's name for it: the "chaos-..." packs with a map biome's tag name the endgame town)
	elseif area and area.Name ~= "NULL" and area.Name ~= "" and not area.Name:match("DNT") then
		return area.Name
	end
end
local function note(monster, name)
	if monster and name then
		local mine = places[monster._rowIndex] or { }
		places[monster._rowIndex] = mine
		if not mine[name] then
			mine[name] = true
			mine[#mine + 1] = name
		end
	end
end
local nativeAreas = { }
for map in dat("EndGameMaps"):Rows() do
	for _, pack in ipairs(map.NativePacks or { }) do
		nativeAreas[pack._rowIndex] = nativeAreas[pack._rowIndex] or { }
		table.insert(nativeAreas[pack._rowIndex], map.Id)
	end
end
local function packAreas(pack)
	local names = { }
	for _, area in ipairs(pack.WorldAreas or { }) do
		names[#names + 1] = areaName(area)
	end
	for _, area in ipairs(nativeAreas[pack._rowIndex] or { }) do
		names[#names + 1] = areaName(area)
	end
	return names
end
local areasOf = { }
for pack in dat("MonsterPacks"):Rows() do
	local names = packAreas(pack)
	areasOf[pack._rowIndex] = names
	for _, list in ipairs({ pack.BossMonsters or { }, pack.AdditionalMonsters or { } }) do
		for _, monster in ipairs(list) do
			for _, name in ipairs(names) do
				note(monster, name)
			end
		end
	end
end
for entry in dat("MonsterPackEntries"):Rows() do
	if entry.MonsterPacksKey and entry.MonsterVarietiesKey then
		for _, name in ipairs(areasOf[entry.MonsterPacksKey._rowIndex] or { }) do
			note(entry.MonsterVarietiesKey, name)
		end
	end
end
local leaguePlaces = { }  -- { Lua pattern of the id, the mechanic, its confidence }: lines "<pattern>\t<mechanic>\t<confidence>\t<evidence>"
do
	local path = os.getenv("MON1_LEAGUE_PLACES")
	local f = path and path ~= "" and io.open(path, "rb")
	if f then
		for line in f:read("*a"):gmatch("[^\r\n]+") do
			local pattern, mechanic, confidence = line:match("^([^#\t][^\t]*)\t([^\t]+)\t([^\t]+)")
			if pattern then
				leaguePlaces[#leaguePlaces + 1] = { pattern, mechanic, confidence }
			end
		end
		f:close()
	end
end
local function leaguePlace(id)
	for _, row in ipairs(leaguePlaces) do
		if id:find(row[1]) then
			row.used = true
			return row[2] .. " (" .. row[3] .. ")", row[2] == "The Natural Order"
		end
	end
end

-- Who can be had ----------------------------------------------------------------------------------------------------------
local override = { }
for row in dat("SpectreOverrides"):Rows() do
	if row.Monster and row.Spectre then
		override[row.Monster._rowIndex] = row.Spectre
	end
end
local function has(list, id)
	for _, row in ipairs(list or { }) do
		if row.Id == id then
			return true
		end
	end
end
local TEST_ID = { "NPC", "TestSpawn", "Mtx", "InsectTest", "GenericTest", "PhysicsTest", "Royale" }
local function why_not(m)
	local beast = m.MonsterCategory and m.MonsterCategory.Type == "Beast"
	if m.NotSpectre then
		return "the game's table says it can't be raised or tamed (NotSpectre)"
	elseif m.BossHealthBar and not beast then
		return "a boss (health bar)"
	elseif m.Type and m.Type.IsPlayerMinion then
		return "a player's minion"
	elseif m.Name == "" or m.Name:match("DNT") or m.Name:match("Daemon") or m.Name:match("Invisible") then
		return "no real monster (its name)"
	elseif (m.AIScript or ""):match("NoAI") then
		return "no AI"
	elseif #(m.GrantedEffects or { }) == 0 then
		return "no skill"
	elseif has(m.Mods, "CannotBeUsedAsMinion") or has(m.ModsKeys2, "CannotBeUsedAsMinion") or has(m.SpecialMods, "CannotBeUsedAsMinion") then
		return "a mod says it can't be used as a minion (CannotBeUsedAsMinion)"
	elseif has(m.Tags, "unusable_corpse") then
		return "its corpse can't be used (unusable_corpse)"
	end
	for _, part in ipairs(TEST_ID) do
		if m.Id:find(part, 1, true) then
			return "a test or shop entry (its id)"
		end
	end
end
local function signature(m)
	local skills = { }
	for _, skill in ipairs(m.GrantedEffects or { }) do
		skills[#skills + 1] = skill.Id
	end
	table.sort(skills)
	return table.concat({ m.Name, m.ExperienceMultiplier or 0, m.LifeMultiplier, m.DamageMultiplier, table.concat(skills, ",") }, "|")
end

local varieties = { }
for m in dat("MonsterVarieties"):Rows() do
	varieties[#varieties + 1] = m
end
local seen, oldSkill = { }, { }  -- signature -> the id that holds it; the skills of the monsters PoB names
for _, m in ipairs(varieties) do
	if named[m.Id] then
		seen[signature(m)] = seen[signature(m)] or m.Id
		for _, skill in ipairs(m.GrantedEffects or { }) do
			oldSkill[skill.Id] = true
		end
	end
end

local rows, added, addedId = { }, { }, { }
local count = { }
local function row(m, verdict, why, form)
	count[verdict] = (count[verdict] or 0) + 1
	local mine = places[m._rowIndex] or { }
	table.sort(mine)
	rows[#rows + 1] = table.concat({ m.Id, m.Name, m.MonsterCategory and m.MonsterCategory.Type or "", verdict, why or "",
		form and form.Id or "", tostring(m.LifeMultiplier), tostring(m.DamageMultiplier), table.concat(mine, " / ") }, "\t")
end
-- the monsters with a place first, so that of two alike the placed one is kept
local order = { }
for pass = 1, 2 do
	for _, m in ipairs(varieties) do
		if ((places[m._rowIndex] ~= nil) == (pass == 1)) then
			order[#order + 1] = m
		end
	end
end
for _, m in ipairs(order) do
	local form = override[m._rowIndex]
	local as = form or m  -- (what it is raised as: Vile Vulture -> VultureDemonSpectre)
	local league, tamedUnique = leaguePlace(as.Id)
	-- The monster's own NotSpectre decides before its raised form's: SpectreOverrides still has rows for the Frozen Mandibles
	-- (0.4.0: "can once again no longer be bound as a Spectre or Tamed Beast") and for monsters from Strongboxes (0.2.0: "can
	-- no longer be Spectred"), whose raised forms carry no flag because the plain monster is raised as them too.
	local banned = m.NotSpectre and not tamedUnique
	local why = not tamedUnique and (why_not(banned and m or as)) or nil
	if named[m.Id] then
		row(m, "in PoB's list", banned and "but the game's table says it can't be raised or tamed (NotSpectre)" or nil, form)
	elseif form and named[form.Id] and not banned then
		row(m, "in PoB's list", "raised as " .. form.Id, form)
	elseif why then
		row(m, "no", why, form)
	else
		local placed = places[m._rowIndex] ~= nil
		local sign = signature(as)
		if addedId[as.Id] then
			row(m, "added", "raised as " .. as.Id, form)
		elseif seen[sign] then
			row(m, "alike", "the same as " .. seen[sign], form)
		elseif not placed and not league then
			row(m, "no known place", "in no pack of a named area (UNVERIFIED that it can be met)", form)
		else
			seen[sign] = as.Id
			addedId[as.Id] = true
			added[#added + 1] = as
			row(m, "added", (tamedUnique or not placed) and league or nil, form)
		end
	end
end

-- Their skills ------------------------------------------------------------------------------------------------------------
local skillTypeName = { }
for t in dat("ActiveSkillType"):Rows() do
	skillTypeName[t._rowIndex] = t.Id
end
local function typesOf(granted)
	local types = { }
	for _, t in ipairs(granted.ActiveSkill and granted.ActiveSkill.SkillTypes or { }) do
		types[skillTypeName[t._rowIndex] or ""] = true
	end
	return types
end
local function setsOf(granted)
	local sets = { }
	if granted.GrantedEffectStatSets then
		sets[#sets + 1] = granted.GrantedEffectStatSets
	end
	for _, s in ipairs(granted.AdditionalStatSets or { }) do
		sets[#sets + 1] = s
	end
	return sets
end
-- What a skill does, by its stats: "damage" (a hit's own damage), "ground" (only damage over time of its own), "attack" (an
-- Attack takes the monster's damage), "curse"; nil: nothing the calculator reads (a leap, an emerge, an empty action, a summon)
local HIT_STAT, DOT_STAT = "minimum_base_%a+_damage$", "^base_%a+_damage_to_deal_per_minute$"
local function does(granted, types)
	if granted.IsSupport or not granted.ActiveSkill then
		return nil
	end
	local base, dot
	for _, set in ipairs(setsOf(granted)) do
		for _, level in ipairs(dat("GrantedEffectStatSetsPerLevel"):GetRowList("GrantedEffectStatSets", set) or { }) do
			for _, stat in ipairs(level.FloatStats or { }) do
				if stat.Id:match(HIT_STAT) then
					return "damage"
				end
				dot = dot or stat.Id:match(DOT_STAT)
			end
			base = level
		end
	end
	local id = granted.Id
	if types.Attack and base and not id:match("^EAA") and not id:match("^EmptyAction") and not id:match("^WalkEmerge")
			and not id:match("^DTT") and not id:match("^Teleport") then
		return "attack"
	elseif dot then
		return "ground"
	elseif types.AppliesCurse then
		return "curse"
	end
end
-- The flags are the game's types, by name. Against the 260 stat sets PoB's authors flagged by hand (scratch/mon1/flags.py):
-- they also call 37 sets "area" and 19 "melee" the game doesn't type so (25 of 47 "GA" slams, by no rule found), which here
-- leaves "increased Area Damage" off a new slam (an UNDERCOUNT); and they leave "projectile" off the plain melee attacks
-- (Melee..., MAAS...), whose type Projectile is for a ranged weapon: so does this.
-- Most monster skills have no name in the game (DisplayedName is empty), and the build guide would name the attack with nothing.
-- Such a one is named by its id in words, without the letters that say its kind: GSTwilightOverseerHolyFireRain -> "Twilight
-- Overseer Holy Fire Rain". skills.lua reads the id as letters and digits only, so an id with a "_" stays without.
local KINDS = { }
for kind in ("MPS MPW MPA GPS GPA EAS EAA EDS EGS GS GT GA TB TC CGE EG SO SSM DTT MAAS MAS MD ABTT EA"):gmatch("%u+") do
	KINDS[kind] = true
end
local function nameOf(granted)
	local id = granted.Id
	if (granted.ActiveSkill.DisplayName or "") ~= "" or not id:match("^%w+$") then
		return ""
	end
	local kind = id:match("^(%u+)%u%l")
	if kind and KINDS[kind] then
		id = id:sub(#kind + 1)
	end
	return " " .. (id:gsub("(%l)(%u)", "%1 %2"):gsub("(%u)(%u%l)", "%1 %2"):gsub("(%a)(%d)", "%1 %2"):gsub("(%d)(%u%l)", "%1 %2"))
end

local function block(granted, types, what)
	local flags, lines = { }, { "#skill " .. granted.Id .. nameOf(granted) }
	for _, t in ipairs(granted.ActiveSkill.SkillTypes or { }) do
		local flag = FLAG_OF[skillTypeName[t._rowIndex] or ""]
		if flag == "projectile" and types.Melee and (granted.Id:match("^Melee") or granted.Id:match("^MAAS")) then
			flag = nil
		end
		if flag and not flags[flag] then
			flags[flag] = true
			flags[#flags + 1] = flag
		end
	end
	if what == "damage" and not types.Attack then
		flags[#flags + 1] = "hit"
	elseif what == "curse" then
		flags[#flags + 1] = "curse"
	end
	for _, set in ipairs(setsOf(granted)) do
		lines[#lines + 1] = "#set " .. set.Id
		lines[#lines + 1] = "#flags " .. table.concat(flags, " ")
		lines[#lines + 1] = "#mods"
	end
	lines[#lines + 1] = "#skillEnd"
	return table.concat(lines, "\n")
end

local blocks, made, skillRows = { }, { }, { }
local nSkills = { damage = 0, ground = 0, attack = 0, curse = 0, none = 0, old = 0 }
for _, m in ipairs(added) do
	for _, granted in ipairs(m.GrantedEffects) do
		if not knownSkill[granted.Id] and not made[granted.Id] then
			made[granted.Id] = true
			local types = typesOf(granted)
			local what = does(granted, types)
			if what and oldSkill[granted.Id] then
				nSkills.old = nSkills.old + 1
				skillRows[#skillRows + 1] = table.concat({ granted.Id, "", "skill", "skill left out", what .. ", but a monster PoB names has it too", "", "", "", "" }, "\t")
			elseif what and #setsOf(granted) > 0 then
				nSkills[what] = nSkills[what] + 1
				blocks[#blocks + 1] = block(granted, types, what)
				skillRows[#skillRows + 1] = table.concat({ granted.Id, "", "skill", "skill added", what, "", "", "", "" }, "\t")
			else
				nSkills.none = nSkills.none + 1
				skillRows[#skillRows + 1] = table.concat({ granted.Id, "", "skill", "skill left out", "nothing the calculator reads", "", "", "", "" }, "\t")
			end
		end
	end
end

for _, place in ipairs(leaguePlaces) do
	if not place.used then
		print("MON1 WARNING: monster_places.txt names a monster this build doesn't have: " .. place[1])
	end
end
local lines = { }
for _, m in ipairs(added) do
	lines[#lines + 1] = "#spectre " .. m.Id .. "\n#emit\n"
end
local head, tail = monsterText:match("^(.*)\n(%s*return minions%s*end%s*)$")
assert(head, "Minions/Spectres.txt doesn't end with 'return minions' and 'end'")
writeAll("Minions/Spectres.txt", head .. "\n" .. BEGIN .. "\n" .. table.concat(lines, "\n") .. "\n" .. FINISH .. "\n" .. tail)
head, tail = skillText:match("^(.*)\n(end%s*)$")
assert(head, "Skills/spectre.txt doesn't end with 'end'")
writeAll("Skills/spectre.txt", head .. "\n" .. BEGIN .. "\n" .. table.concat(blocks, "\n\n") .. "\n" .. FINISH .. "\n" .. tail)
local out = assert(io.open("../../monsters.tsv", "wb"))
out:write("id\tname\tkind\tverdict\twhy\traised as\tlife%\tdamage%\tareas\n", table.concat(rows, "\n"), "\n", table.concat(skillRows, "\n"), "\n")
out:close()
print(string.format("MON1 monsters: %d looked at; %d in PoB's list, %d rows added (%d monsters), %d alike, %d without a known place, %d can't be had",
	#varieties, count["in PoB's list"] or 0, count.added or 0, #added, count.alike or 0, count["no known place"] or 0, count.no or 0))
print(string.format("MON1 skills of theirs: %d with hit damage, %d with damage over time only, %d attacks, %d curses added; %d left out because an older monster has them, %d do nothing the calculator reads",
	nSkills.damage, nSkills.ground, nSkills.attack, nSkills.curse, nSkills.old, nSkills.none))
