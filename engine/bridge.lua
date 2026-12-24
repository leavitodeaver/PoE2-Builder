-- The only code that reaches into Path of Building internals. Everything the optimizer needs
-- from PoB goes through `bridge_dispatch(method, jsonArgs)`, so a PoB upgrade only has to be
-- checked here.
--
-- Two kinds of evaluation:
--   * Commits change the loaded build and recalculate through PoB's normal path
--     (buildFlag + OnFrame), exactly as the GUI does.
--   * Deltas ask PoB's misc calculator "what if" questions (the same calculator behind node
--     power and item/gem comparison tooltips) without changing the build.
local dkjson = require("dkjson")

bridge = { }

-- (R10 REL1, AUDIT65 A65-12(b) / A65-50(a)) THE one Lua copy of builder/rules10.py on(): true (the 1.0 rules, the
-- default) unless POE2_RULES is 0.5 (end spaces trimmed, as Python's .strip()). Every Lua reader of the rules switch calls
-- this; no other line reads the environment variable itself. `value` (tests only) stands in for the environment's.
-- (The manager 8 Dec, TRAIN_BINDINGS: THE one Lua accessor.) The per-call flag comes first: BRIDGE_RULES10 (true / false),
-- which ITEMS1's PobEngine.sync_rules sets from builder.rules10.on() before each call, so a Python-side switch reaches this
-- engine. Unset (nil), POE2_RULES as the process has it NOW, read through the Windows API (bridge_env): the engine is
-- LuaJIT loaded into the Python process (builder/pob/lua.py, ctypes), and LuaJIT's os.getenv reads lua51.dll's C runtime
-- copy of the environment, which misses a variable Python set after start (TREE1's finding, f5007b28d); os.getenv only
-- where the API isn't there.
function bridge_env(name)
	local ok, value = pcall(function()
		local ffi = require("ffi")
		pcall(ffi.cdef, "uint32_t GetEnvironmentVariableA(const char *name, char *buffer, uint32_t size);")
		local buffer = ffi.new("char[?]", 256)
		local size = ffi.C.GetEnvironmentVariableA(name, buffer, 256)
		return size > 0 and size < 256 and ffi.string(buffer, size) or nil
	end)
	if ok then
		return value
	end
	return os.getenv(name)
end

function rules10_on(value)
	if value == nil then
		local flag = rawget(_G, "BRIDGE_RULES10")
		if flag ~= nil then
			return flag and true or false
		end
		value = bridge_env("POE2_RULES")
	end
	return (value or "1.0"):match("^%s*(.-)%s*$") ~= "0.5"
end

-- (GGG6; AFTER_LAUNCH "quest rewards by request level", the manager 12 Dec 06:08 item 3) A quest reward counts once the
-- character's level reaches the quest: PoB's own AreaLevel for each campaign reward (Data/QuestRewards.lua: 2 .. 64),
-- ENDGAME_LEVEL for the endgame Expedition Boons (Remnant encounters are in maps; maps start at area level 65: a
-- labelled assumption, MEDIUM). Before, every reward counted at any level (GGG5's finding, 11 Dec): a campaign / leveling
-- request got the whole campaign's quest points, choice rewards, fixed rewards and the Boons (an OVERCOUNT below level
-- 64; no change at 64 and up, the request's default 95). The AreaLevels are PoB 0.5's: the 1.0 campaign's own levels
-- are UNVERIFIED (the 1.0 game's QuestRewards table is the second source to read). Readers: the passive budget
-- (pointsOver, pointBudget: quest points; weapon-set points), BRIDGE_R10.endgameBoons, bridge.questOptions (its
-- `reached` flags: conditions.choose_quests sets an unreached reward to None / unticked). POE2_QUEST_BY_LEVEL=0: as before.
BRIDGE_QUEST = BRIDGE_QUEST or { }
BRIDGE_QUEST.ENDGAME_LEVEL = 65

function BRIDGE_QUEST.on()
	return (bridge_env("POE2_QUEST_BY_LEVEL") or "1"):match("^%s*(.-)%s*$") ~= "0"
end

function BRIDGE_QUEST.reached(areaLevel)
	if not BRIDGE_QUEST.on() then
		return true
	end
	local level = build and build.characterLevel or 100
	return (areaLevel or 0) <= level
end

-- (GGG6 turn 2, the manager 07:53 (3)) Under the 1.0 rules a campaign reward's area level is the 1.0 game's own
-- (WorldAreas.AreaLevel, raw game-27335028 read by scratch/ggg6/read_worldareas.py: Clearfell 2, Trial of the Sekhemas 22
-- match PoB's, so the layout reads right), by PoB's area name, where it differs from PoB 0.5's. Every other reward keeps
-- PoB's: the same in 1.0 (Clearfell .. Ogham Manor, Deshar, Spires of Deshar 30, Venom Crypts 35, Jungle Ruins,
-- Machinarium, Aggorat, Trial of the Ancestors 51), or the Interludes' (61 .. 64), whose areas 1.0 removed (1.0.0.md
-- line 26: their content moved elsewhere; Acts 5 and 6 are area level 54 .. 64): UNVERIFIED where each reward went.
BRIDGE_QUEST.AREA_LEVEL_10 = {
	["Keth"] = 21, ["Valley of the Titans"] = 21, ["Azak Bog"] = 40, ["Isle Of Kin"] = 46, ["Eye of Hinekora"] = 46,
	["Halls Of The Dead"] = 47, ["Abandoned Prison"] = 46,
}
-- (Kingsmarch, 53 in 1.0, left out: its only reward, Siege Of Oriath, gives nothing under 1.0, BRIDGE_QUEST.GONE_10;
-- AUDIT89 A67-201)

function BRIDGE_QUEST.areaLevel(quest)
	if rules10_on() and BRIDGE_QUEST.AREA_LEVEL_10[quest.Area or ""] then
		return BRIDGE_QUEST.AREA_LEVEL_10[quest.Area]
	end
	return quest.AreaLevel
end

-- (GGG6 turn 2, the manager 07:53 (2); an OVERCOUNT before: 8 at any level) The 4 sets of 2 Ascendancy Points (the
-- game's own keyword AscendancyPoints, the same text in 0.5 game-26650308 and 1.0 game-27335028: set N for floor N of
-- the Trial of the Sekhemas, or the Trials of Chaos), each from the area level where a character first can earn it:
-- set 1 the Act 2 Trial of the Sekhemas (WorldAreas G2_13, 22 in PoB 0.5's Data/WorldAreas.lua and the 1.0 game's;
-- Balbala's Barya, 0.2.1 line 105, BaseItemTypes DropLevel 22 in both), set 2 the Act 3 Trial of Chaos (G3_10, 38 in
-- both), set 3 Elzarah's guaranteed Barya in Sel Khari Sanctuary (0.3.1 line
-- 144 "your third set"; PoB's WorldAreas 55; an Interlude area 1.0 removed: UNVERIFIED for 1.0, where it moved is not
-- in WorldAreas), set 4 the endgame (floor 4's Test of Time Barya drops from level 65, BaseItemTypes SanctumFloor4
-- DropLevel 65, both builds read; MEDIUM). poe2wiki refuses automated readers and poe2db's page is gone: no web
-- second source this turn (UNVERIFIED beyond the game files and patch notes).
BRIDGE_QUEST.ASCENDANCY_SETS = { 22, 38, 55, 65 }

function BRIDGE_QUEST.ascendancyPoints()
	local points = 0
	for _, level in ipairs(BRIDGE_QUEST.ASCENDANCY_SETS) do
		if BRIDGE_QUEST.reached(level) then
			points = points + 2
		end
	end
	return points
end

-- (GGG6 turns 3-5; the manager 08:11 / 09:56 / 10:31; AUDIT82's open "1.0 quest weapon-set point total") The quest
-- passive / weapon-set points under the 1.0 rules. The game's own grants: QuestStaticRewards, one row a "<book>Used"
-- quest flag giving 2 passive and 2 weapon-set points (columns _unnamed1 / _unnamed7). They are the SAME 12 book rows in
-- 0.5 (snapshot-26744644) and 1.0 (snapshot-27335028), 24 points each, PoB's 12 rewards. 1.0 kept the four Interlude
-- books' flag rows and gave them to new Act 5 / 6 bosses (QuestFlags, same rows, renamed):
--   1001 InterludeFrozenPrisonerBossSkillBookUsed (PoB "Oswin", Interlude 1)    -> CyclopsBoss-InterludePart1SkillBookUsed
--   1002 InterludePart2SkillBookUsed (PoB "Clearing The Way", Interlude 2)      -> DwarvenPipeBoss-InterludePart2SkillBookUsed
--   1003 IceTusksSkillBookUsed (PoB "Abominable Yeti", Interlude 3)             -> Oriana-InterludePart3SkillBookUsed
--   1004 InterludeFinalSkillBookUsed (PoB "Siege Of Oriath", Epilog)            -> BeastKilled-InterludeFinalSkillBookUsed
-- (the 1.0 QuestRewardType BookOfSpecialisation4 / 5 / 6 point at flags 1002 / 1003 / 1004, 7 / 8 / 9 at the Cyclops',
-- the Beast's and the Dwarven Pipe's own "Used" flags; 1.0.0.md line 1603 disables Clearing the Way, Howling Winds and
-- Siege of Oriath, the quests of the old slots). Second source: poe2db's Book of Specialisation page lists the
-- Cyclops', Dwarven Pipe's, Oriana's and the Beast's books, "Grants two Weapon Set Passive Skill Points" (no version
-- marker; it still lists the Interlude items, as it keeps deprecated entries). So under 1.0:
-- - GONE_10: PoB's four Interlude rewards, whose points moved (the manager's ruling 12 Dec 10:44, AUDIT89 A67-201:
--   listed in questOptions.uncounted, "not counted: Interlude removed in 1.0"; their areas, Wolvenhold, Khari Bazaar,
--   Howling Caves, are in no 1.0 WorldAreas, and the 1.0 QuestStaticRewards has no row for their own "Used" flags);
-- - NEW_10: the four Act 5 / 6 books at their bosses' area levels (WorldAreas Bosses): Thrax, Cyclops of Trarthus in
--   The Grand Arena 56 (G5_6), Armando, the Showman (DwarvenPipeBoss) in Den of Pleasure 59 (G5_4), the Countess in
--   Oriana's Dream 63 (G6_5), the Beast in Nexus of Nightmare 64 (G6_6_2).
-- Net on 1.0: 24, as PoB's 0.5. Not counted, in both builds alike (as before): LogbookQuestRune1Used 1 / 1 (an
-- Expedition logbook) and G5_6_7_FishCaught 1 passive point (UNVERIFIED what they are).
-- (`counted = false` on a NEW_10 row would list it in questOptions.uncounted, not counted: none now.)
BRIDGE_QUEST.GONE_10 = {
	["Oswin"] = "not counted: Interlude removed in 1.0 (1.0.0.md line 1603; its area is in no 1.0 WorldAreas); its book's points moved to Thrax, Cyclops of Trarthus (quest flag 1001)",
	["Clearing The Way"] = "not counted: Interlude removed in 1.0 (1.0.0.md line 1603; its area is in no 1.0 WorldAreas); its book's points moved to Armando, the Showman (quest flag 1002)",
	["Abominable Yeti"] = "not counted: Interlude removed in 1.0 (1.0.0.md line 1603; its area is in no 1.0 WorldAreas); its book's points moved to Oriana (quest flag 1003)",
	["Siege Of Oriath"] = "not counted: Interlude removed in 1.0 (1.0.0.md line 1603; its area is in no 1.0 WorldAreas); its book's points moved to the Beast (quest flag 1004)",
}
BRIDGE_QUEST.NEW_10 = {
	{ Description = "Act 5", Area = "The Grand Arena", Info = "Book of Specialisation (Thrax, Cyclops of Trarthus)", AreaLevel = 56, questPoints = 2 },
	{ Description = "Act 5", Area = "Den of Pleasure", Info = "Book of Specialisation (Armando, the Showman)", AreaLevel = 59, questPoints = 2 },
	{ Description = "Act 6", Area = "Oriana's Dream", Info = "Book of Specialisation (Oriana)", AreaLevel = 63, questPoints = 2 },
	{ Description = "Act 6", Area = "Nexus of Nightmare", Info = "Book of Specialisation (the Beast)", AreaLevel = 64, questPoints = 2 },
}

-- The quest rewards that give points under the rules in force: PoB's list, under 1.0 less GONE_10 and plus NEW_10's
-- counted books (`uncounted`: true for the NEW_10 books not counted, listed for the result)
function BRIDGE_QUEST.pointRewards(uncounted)
	local list = { }
	local on10 = rules10_on()
	for _, quest in ipairs(data.questRewards) do
		if quest.questPoints and not (on10 and BRIDGE_QUEST.GONE_10[quest.Info or ""]) then
			list[#list + 1] = quest
		end
	end
	if on10 then
		for _, quest in ipairs(BRIDGE_QUEST.NEW_10) do
			if (quest.counted == false) == (uncounted == true) then
				list[#list + 1] = quest
			end
		end
	end
	return list
end

-- The quest passive points this character has (each is also a weapon-set point, as PoB's acts table counts them). With
-- POE2_QUEST_BY_LEVEL=0 every reward is reached: PoB's total under 0.5 (its acts table), the 1.0 list's under 1.0.
function BRIDGE_QUEST.points()
	local points = 0
	for _, quest in ipairs(BRIDGE_QUEST.pointRewards()) do
		if BRIDGE_QUEST.reached(BRIDGE_QUEST.areaLevel(quest)) then
			points = points + quest.questPoints
		end
	end
	return points
end

-- Correction to PoB's copyTableSafe (Modules/Common.lua), installed at runtime; no PoB file is
-- edited. PoB gives the copy its metatable before filling it in. Class objects keep parent-class
-- proxies that are their own metatables with __newindex pointing at the object, so deep-copying
-- one wrote every proxy field into the ORIGINAL object. Every build load switches attribute
-- nodes through such deep copies of the shared passive tree (PassiveSpec:SwitchAttributeNode), so
-- the shared tree's ModLists grew with each load, sometimes doubling, until loads took seconds
-- and a worker ran out of memory (PLAN.md Phase 2 findings). This version fills the copy with
-- rawset, so the original is never touched; the copy itself is identical.
do
	local subTableMap = { }
	function copyTableSafe(tbl, noRecurse, preserveMeta, isSubTable)
		local out = { }
		if not noRecurse then
			subTableMap[tbl] = out
		end
		if preserveMeta then
			setmetatable(out, getmetatable(tbl))
		end
		for k, v in pairs(tbl) do
			if not noRecurse and type(v) == "table" then
				rawset(out, k, subTableMap[v] or copyTableSafe(v, false, preserveMeta, true))
			else
				rawset(out, k, v)
			end
		end
		if not noRecurse and not isSubTable then
			wipeTable(subTableMap)
		end
		return out
	end
end

-- (COV82, from POBA3's finding 6) Tag lists with a gap at the start. PoB's modLib.createMod puts a mod's tags at
-- select(tagStart, ...), so a rule written mod(name, type, value, nil, tag, tag) (the nil a source PoB never passes)
-- stores mod[1] = nil, mod[2] = tag, mod[3] = tag. Every reader walks tags with ipairs (ModStore:EvalMod 495, Item.lua's
-- {Hand} substitution 2463), which stops at the nil, so the mod applies with NO tags. Doomfletch's "Attacks with this
-- Weapon gain N% of Physical damage as Extra damage of each Element" (ModParser 3742-3746, ModCache 6678-6679) then
-- applied to every skill, spells and either hand's attacks too (an OVERCOUNT). The tags are moved down to close the gap,
-- on every parse from now on; this runs before every other parseMod wrapper here, so they all see the closed list.
-- (checked: the rules that pass nil before a tag, ModParser 3743-3745, 4942-4945, 5592, 6141, 6144; ModCache lines
-- whose mod table starts at [2] or later: only these two; the others' lines are in no PoE2 data: grep of Data/ and the
-- tree for "sacrificial zeal", "charges used by charms granted", the PoE1 skill names)
function bridge.closeTagGaps(list)
	for _, mod in ipairs(list or { }) do
		local last = table.maxn(mod)
		if last > 0 and (mod[1] == nil or #mod ~= last) then
			local tags = { }
			for i = 1, last do
				if mod[i] ~= nil then
					tags[#tags + 1] = mod[i]
				end
				mod[i] = nil
			end
			for i, tag in ipairs(tags) do
				mod[i] = tag
			end
		end
		if type(mod.value) == "table" and type(mod.value.mod) == "table" then
			bridge.closeTagGaps({ mod.value.mod })
		end
	end
	return list
end
-- (COV82; probes POE2T17407 / 17409) With its tags read, the gain-as line's Condition {Hand}Attack reached no attack:
-- PoB builds a skill's conversion / gain table once, with skillCfg (CalcOffence 2432-2500), and only the per-hand pass
-- cfgs carry MainHandAttack / OffHandAttack (CalcActiveSkill 705-714): Rain of Arrows with Doomfletch 128.9 -> 128.9
-- (PoB as shipped, the tags lost: 902.5, spells too). So on a gain-as / conversion mod the hand condition becomes "an
-- attack that uses a weapon" (SkillType NonWeaponAttack negated, beside the line's own Attack tag): Doomfletch's attacks
-- gain, spells don't. Left: with two weapons, the other hand's attacks gain it too (an OVERCOUNT for a dual wielder of
-- a hand-wraps / one-hand carrier; labelled in COV82's report; Doomfletch is a two-handed bow)
local GAIN_NAME = { "^PhysicalDamageGainAs", "^DamageGainAs", "^%a+DamageGainAs", "^%a+DamageConvertTo" }
function bridge.weaponGainScope(list)
	for _, mod in ipairs(list or { }) do
		local named = false
		for _, pattern in ipairs(GAIN_NAME) do
			if type(mod.name) == "string" and mod.name:find(pattern) then
				named = true
				break
			end
		end
		if named then
			for i, tag in ipairs(mod) do
				if tag.type == "Condition" and tag.var == "{Hand}Attack" and not tag.neg then
					mod[i] = { type = "SkillType", skillType = SkillType.NonWeaponAttack, neg = true }
				end
			end
		end
	end
	return list
end
do
	local parse = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parse(line, ...)
		if type(list) == "table" then
			bridge.closeTagGaps(list)
			bridge.weaponGainScope(list)
		end
		return list, extra
	end
end

-- Correction to PoB's parse of "while a (Rare or) Unique Enemy is in your Presence" and "while a Pinnacle Atlas Boss is
-- in your Presence" (Modules/ModParser.lua): PoB tags them with the enemy's rarity only, so a boss counted as in your
-- Presence at any distance. Such a modifier also needs PoB's own EnemyInPresence condition (CalcPerform: the Presence
-- radius against the Configuration's distance to the enemy, which the condition resolver sets). Added to the modifier
-- itself (not to one nested for an enemy or a minion), on every parse from now on and on the passive trees parsed at
-- startup. Only modifiers already tagged with the enemy's rarity are touched, so another line combined with it isn't.
do
	local function gate(list)
		for _, mod in ipairs(list or { }) do
			local rarity, gated = false, false
			for _, tag in ipairs(mod) do
				if tag.type == "ActorCondition" and tag.actor == "enemy" then
					for _, var in ipairs(tag.varList or { tag.var }) do
						rarity = rarity or var == "RareOrUnique" or var == "PinnacleBoss"
					end
				elseif tag.type == "Condition" and tag.var == "EnemyInPresence" then
					gated = true
				end
			end
			if rarity and not gated then
				mod[#mod + 1] = { type = "Condition", var = "EnemyInPresence" }
			end
		end
	end
	local function bossInPresence(line)
		local lower = type(line) == "string" and line:lower() or ""
		return lower:find("unique enemy is in your presence", 1, true) or lower:find("pinnacle atlas boss is in your presence", 1, true)
	end
	local parse = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parse(line, ...)
		if list and bossInPresence(line) then
			gate(list)
		end
		-- (POBAFIX2; POBA4 ranks 881 / 883, OVERCOUNT) the item auras "Nearby Enemies are Blinded", "... are Hindered,
		-- with N% reduced / increased Movement Speed", "... are Covered in Ash" (20% increased Fire Damage taken), "...
		-- take N Lightning Damage per second" and "... cannot deal Critical Hits": PoB (ModParser 1398-1401 + 4660)
		-- applies them at ANY distance. The game defines no "Nearby" radius; RESEARCH103 R103-10's best judgment
		-- (LOW-MEDIUM, RE-CHECK at 1.0) is your Presence, as PoB's own "Enemies in your Presence are Hindered" (ModParser
		-- 4374) is gated. So each of their modifiers gains PoB's EnemyInPresence condition (CalcPerform 526: Presence
		-- radius vs the distance to the enemy). The lines are item-only (checked: PoB's TreeData holds none; Data:
		-- ModItemExclusive DisplayBlindAuraUnique__1, DisplayNearbyEnemiesAreSlowedUnique__1,
		-- CasterOffHandNearbyEnemiesAreCoveredInAshImplicit___, LightningDegenAuraUniqueDisplay__1,
		-- NearbyEnemiesCannotCritUnique__1); our own injected "Nearby Enemies take N% increased ... / deal N% reduced
		-- Damage" lines don't match. POE2_NEARBY_ANY_DISTANCE=1: PoB's reading (the "any distance" row).
		-- (RECHECK1, 11 Dec: the 1.0 export, build 27312575) "Nearby" has no KeywordPopups entry, but each of these item
		-- auras carries its own radius in the game's BuffTemplates.AuraRadius (10 units a metre, PoB's enemyDistance
		-- units): BlindAuraUnique__1 25, NearbyEnemiesAreHinderedUnique__1 35, LightningDegenAuraUnique__1 32,
		-- NearbyEnemiesCannotCritUnique__1 60, CoverInAshNearbyEnemies 30 (the same in 0.5's BuffTemplates; the Covered
		-- in Ash carrier CasterOffHandNearbyEnemiesAreCoveredInAshImplicit___ is gone from the 1.0 Mods). So the gate is
		-- the boss within that aura's radius (PoB's enemyDistance), not your Presence (RESEARCH103's LOW-MEDIUM reading).
		-- Whether Presence / aura area modifiers grow these radii: UNVERIFIED (not in the files); taken as fixed.
		if list and bridge_env("POE2_NEARBY_ANY_DISTANCE") ~= "1" and type(line) == "string" then
			local lower = line:lower()
			local radius = (lower:match("^nearby enemies are blinded$") and 25)
				or (lower:match("^nearby enemies are hindered, with %d+%% %a+ movement speed$") and 35)
				or (lower:match("^nearby enemies are covered in ash$") and 30)
				or (lower:match("^nearby enemies take %d+ lightning damage per second$") and 32)
				or (lower:match("^nearby enemies cannot deal critical hits$") and 60)
			if radius then
				for _, mod in ipairs(list) do
					local tagged = false  -- (AUDIT71's NIT: once only, as gate() checks; PoB hands back a copy anyway)
					for _, tag in ipairs(mod) do
						tagged = tagged or (tag.type == "MultiplierThreshold" and tag.var == "enemyDistance")
					end
					if not tagged then
						mod[#mod + 1] = { type = "MultiplierThreshold", var = "enemyDistance", threshold = radius, upper = true }
					end
				end
			end
		end
		return list, extra
	end
	for _, tree in pairs(__mainObject__.main.tree or { }) do
		for _, node in pairs(tree.nodes or { }) do
			for i, entry in pairs(node.mods or { }) do
				if node.sd and (bossInPresence(node.sd[i]) or bossInPresence(node.sd[i + 1])) then
					gate(entry.list)
				end
			end
		end
	end
end

-- Electrocute counts as an Ailment and an Elemental Ailment on the enemy (MECH80; PATCH_CHECK L4-3, an UNDERCOUNT where
-- Electrocute is the boss's only ailment). The game: KeywordPopups Ailments "The list of Ailments is: Bleeding, Ignite,
-- Chill, Freeze, Shock, Electrocute, and Poison", ElementalAilments "Ignite, Chill, Freeze, Shock, and Electrocute";
-- patch 0.2.0 "Fixed a bug where conditional effects that looked for ailments on the target didn't count electrocute",
-- 0.2.0e "... Electrocute was not counting towards "per Elemental Ailment on the Enemy"". PoB's lists for "against
-- enemies (that are) affected by (no) (elemental) ailments" and "you and enemies in your presence count as moving while
-- affected by elemental ailments" (ModParser 2154-2157, 2497-2498) leave Electrocuted out; its own "while affected by
-- an ailment" (1917), the per-type lines (3876-3892) and the Armour Break line (4341) have it. A list that names Frozen,
-- Chilled, Shocked and Ignited (a whole elemental-ailment list) gains Electrocuted, on every parse from now on and on
-- the passive trees parsed at startup; lists naming a few (e.g. "frozen, shocked or ignited") are left as written.
do
	local function addElectrocuted(list)
		for _, mod in ipairs(list or { }) do
			local tags = { }
			for _, tag in ipairs(mod) do
				tags[#tags + 1] = tag
			end
			if type(mod.value) == "table" and type(mod.value.mod) == "table" then  -- (an EnemyModifier's inner mod)
				for _, tag in ipairs(mod.value.mod) do
					tags[#tags + 1] = tag
				end
			end
			for _, tag in ipairs(tags) do
				if (tag.type == "ActorCondition" or tag.type == "Condition") and tag.varList then
					local has = { }
					for _, var in ipairs(tag.varList) do
						has[var] = true
					end
					if has.Frozen and has.Chilled and has.Shocked and has.Ignited and not has.Electrocuted then
						local vars = copyTable(tag.varList)
						vars[#vars + 1] = "Electrocuted"
						tag.varList = vars
					end
				end
			end
		end
	end
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if list then
			addElectrocuted(list)
		end
		return list, extra
	end
	for _, tree in pairs(__mainObject__.main.tree or { }) do
		for _, node in pairs(tree.nodes or { }) do
			for _, entry in pairs(node.mods or { }) do
				if type(entry) == "table" then
					addElectrocuted(entry.list)
				end
			end
		end
	end
end

-- Lucky spell crits (MECHB10; COV8's tested patch, POE2T2401; RESEARCH3's undercount): PoB parses "N% chance for Spell
-- Damage with Critical Hits to be Lucky" only in part (ModCache: Damage BASE with " for    to be Lucky " left over), so
-- never applies it. As PoB's own LuckyHitsChance on spell hits in the crit pass (CalcOffence 4205 sets
-- Condition:CriticalStrike there; 4259-4269 rolls min/3 + 2max/3 for the Lucky share): Spark L20 at 36% crit, 100% ->
-- x1.1594, the formula's x1.1594. Lands with COV-A's retire of lucky-spell-crits (pob-gaps-boss.yaml).
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if (not list or extra) and type(line) == "string" then
			local n = line:match("^(%d+)%% chance for Spell Damage with Critical Hits to be Lucky$")
			if n then
				return { modLib.createMod("LuckyHitsChance", "BASE", tonumber(n), "Lucky spell crits", ModFlag.Spell,
					{ type = "Condition", var = "CriticalStrike" }) }, nil
			end
		end
		return list, extra
	end
end

-- (MECHR19; the manager 06:17 item 3, the half-parse sweep scratch/mechr19/halfparse.json) 1.0's Sniper (Deadeye tree)
-- "Arrows gain Critical Damage Bonus as they travel farther, up to N% increased Critical Damage Bonus after 7 metres"
-- (two tree lines, joined by PassiveTree's combine pass). PoB knows only the 0.x Critical Hit CHANCE form (ModParser 4995:
-- CritChance INC on KeywordFlag.Arrow with DistanceRamp {35,0},{70,1}); for 1.0's text it parsed the second half alone and
-- dropped it (text over), so the node counted 0 (an UNDERCOUNT). Read as PoB's own form on CritMultiplier (Critical Damage
-- Bonus), the same ramp: none within 3.5 m, all of it from 7 m, at the build's enemyDistance (ModStore DistanceRamp,
-- cfg.skillDist). Nothing on the six lane tips read it (checked: "travel farther", "after 7 metres", "Sniper").
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if (not list or extra) and type(line) == "string" then
			local n = line:lower():match("^arrows gain critical damage bonus as they travel farther, up to (%d+)%% increased critical damage bonus after 7 metres$")
			if n then
				return { modLib.createMod("CritMultiplier", "INC", tonumber(n), "Sniper (1.0)", 0, KeywordFlag.Arrow,
					{ type = "DistanceRamp", ramp = { {35,0},{70,1} } }) }, nil
			end
		end
		return list, extra
	end
end

-- (MECHR20; the half-parse sweep's downside rows, scratch/mechr19/halfparse_triage.tsv, an OVERCOUNT) 1.0's radius-jewel
-- prefix JewelRadiusLargeSize ("Grand": "Upgrades Radius to Large" + "25% reduced Effect of Small Passive Skills in
-- Radius", weight 1 on every Time-Lost jewel, and the outcome of Ancient Potent Liquid Melancholy, LiquidEmotions.lua).
-- PoB's pattern (ModParser 7154) reads only "increased": the reduced line half-parsed and was dropped, so the natural
-- prefix's larger radius counted with no cost, and an imported jewel's too. Read as ModParser's own handler with the
-- value negated (JewelSmallPassiveSkillEffect on non-attribute Small Passives); smallPassiveEffectNet (below) makes
-- CalcSetup apply a negative or summed value. The only 1.0 holder (checked: every Data/*.lua of game-27434897 for
-- "reduced Effect of Small Passive Skills"; poe2db not consulted: UNVERIFIED there).
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if (not list or extra) and type(line) == "string" then
			local n = line:lower():match("^(%d+)%% reduced effect of small passive skills in radius$")
			if n then
				local value = -tonumber(n)
				return { modLib.createMod("JewelFunc", "LIST", { type = "Other", func = function(node, out, data)
					if node and node.type == "Normal" and not node.isAttribute then
						out:NewMod("JewelSmallPassiveSkillEffect", "INC", value, data.modSource,
							{ type = "GlobalEffect", effectType = "Global", unscalable = true })
						out[#out].parsedLine = n .. "% reduced Effect"
					end
				end }) }, nil
			end
		end
		return list, extra
	end
end

-- Zerphi's Infamy (POBA2B, POBA1 ranks 533-534). The game (26650308 GrantedEffectStatSets SupportZerphisLegacyPlayer:
-- constants support_zerphis_legacy_area_of_effect_+% 50 and support_zerphis_legacy_damage_+%_final 50, no other stat;
-- gem_stat_descriptions "Supported Skills have {0}% increased Area of Effect" and "Supported Skills deal {0}% more
-- Damage"; poe2db Zerphi's Infamy prints the same two lines, no type limit) gives EVERY supported skill (an Attack or
-- Warcry you use yourself) 50% more Damage and 50% INCREASED Area. PoB's sup_str.lua maps both as MORE gated on
-- SkillType Warcry or Area: an UNDERCOUNT of 50% more Damage on an attack with neither type (Rapid Shot, Snipe, ...)
-- and an OVERCOUNT of Area (50% more instead of increased) on the rest. Corrected in place on PoB's own mods (their
-- source stays the gem's, as Data.lua processMod set it): the Area mod INC, both without the type gate.
do
	local skill = data.skills.SupportZerphisLegacyPlayer
	for _, set in ipairs(skill and skill.statSets or { }) do
		for stat, kind in pairs({ ["support_zerphis_legacy_area_of_effect_+%"] = "INC",
				["support_zerphis_legacy_damage_+%_final"] = "MORE" }) do
			for _, m in ipairs(rawget(set.statMap or { }, stat) or { }) do
				if m.name then
					m.type = kind
					for i = #m, 1, -1 do
						if type(m[i]) == "table" and m[i].type == "SkillType" then
							table.remove(m, i)
						end
					end
				end
			end
		end
	end
end

-- Styrn's Mountain (POBA2B, POBA1 rank 404): "[Melee] Skills that don't raise a Shield deal {0}% more Damage if you've
-- Blocked while using Supported Skills Recently" (gem_stat_descriptions, game 26650308; 20). PoB's mod (other.lua 17848)
-- gates it on not-ActiveBlock and BlockedRecently but not on Melee, so a spell or ranged main got it too: an OVERCOUNT.
-- The Melee gate is added in place (SkillType Melee: the skill's Melee type, as the text's [Melee] Skills).
do
	local skill = data.skills.SupportStyrnsMountain
	local stat = "knights_legacy_non_active_blocking_melee_skill_damage_+%_final_to_grant_if_active_blocked_with_supported_skills_recently"
	for _, set in ipairs(skill and skill.statSets or { }) do
		for _, m in ipairs(rawget(set.statMap or { }, stat) or { }) do
			if m.name == "Damage" then
				table.insert(m, { type = "SkillType", skillType = SkillType.Melee })
			end
		end
	end
end

-- Poisons dealt slower (POBA3F, 1.0.0 line 1428: the Idol of Thruldana in a martial weapon, "Poisons you inflict deal
-- Damage 10% slower", the 1.0 text BRIDGE_R10.setRuneOverrides swaps in). PoB's parser has only the "faster" wording
-- (ModParser 4213: PoisonFaster INC); its engine already divides the ailment rate by <Ailment>Slower (CalcOffence 5243:
-- rateMod = Faster / Slower, then duration / rateMod 5248, DPS x rateMod 5400), so it is handed over as PoisonSlower
-- INC N: each Poison deals x1/(1 + N/100) per second for x(1 + N/100) as long. Only the 1.0 table holds this line, so
-- 0.5 is untouched. Real PoB: POE2T18244.
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if (not list or extra) and type(line) == "string" then
			local n = line:match("^Poisons you inflict deal Damage (%d+)%% slower$")
			if n then
				return { modLib.createMod("PoisonSlower", "INC", tonumber(n), "Poisons slower") }, nil
			end
		end
		return list, extra
	end
end

-- (PBEXPORT3, BRIDGE_POB_DATA_10) 1.0's Stone Runes read "+50/80/110/140 to Stun and Ailment Threshold" (the overlay's
-- ModRunes; 1.0.0 line 1419). PoB's parser has "stun threshold" and "ailment threshold" (ModParser 452 / 459) but not the
-- joined form, so the line counted nothing over the overlay (over 0.5 data the bridge's rune override splits it in two).
-- Handed over as PoB's own two mods, only when PoB's parse leaves the line unread.
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if BRIDGE_POB_DATA_10 and (not list or extra) and type(line) == "string" then
			local n = line:match("^%+(%d+) to [Ss]tun and [Aa]ilment [Tt]hreshold$")
			if n then
				return { modLib.createMod("StunThreshold", "BASE", tonumber(n), "Stun and Ailment Threshold"),
					modLib.createMod("AilmentThreshold", "BASE", tonumber(n), "Stun and Ailment Threshold") }, nil
			end
		end
		return list, extra
	end
end

-- The Fox Idol's 1.0 line (PBEXPORT2, BRIDGE_POB_DATA_10): the 1.0 overlay's ModRunes (game-27312575 ModRunes.lua 9702)
-- reads "Other Idols socketed in this item gain the benefits of their Bonded modifiers" (PoB's 0.5 data: "Idols ...").
-- PoB's parser has only the 0.5 wording (ModParser 3458: flag SocketedIdolsUseBondedModifiers) and its scan leaves
-- "other " as extra text, so Item.lua drops the line: no Idol's Bonded line would count. Handed over as PoB's own flag;
-- "Other" (the Fox Idol's own Bonded line excluded) is bridge.installFoxIdolOwnBonded's rule already.
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if BRIDGE_POB_DATA_10 and (not list or extra) and type(line) == "string"
				and line:lower() == "other idols socketed in this item gain the benefits of their bonded modifiers" then
			return { modLib.createMod("SocketedIdolsUseBondedModifiers", "FLAG", true, "Fox Idol") }, nil
		end
		return list, extra
	end
end

-- Leech against an Ignited / Burning / ... enemy (MECHC103, R10, 1.0.0 line 394: Corona of the Red Sun 1.0's "Leech
-- 5-15% of Physical Attack Damage as Life against Ignited Enemies"). PoB parses the line without its tail (ModCache 8403-
-- 8408) but not with "against <X> Enemies" (probe POE2T14502: supported false), so it counted 0. As PoB's own
-- "leech N% of <type> attack damage as life" (ModParser 2729: <Type>DamageLifeLeech BASE, ModFlag.Attack) with its own
-- enemy tag for the tail (ModParser 2135-2139: ActorCondition enemy <X>), so the conditions' Ignited share weighs it.
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if (not list or extra) and type(line) == "string" then
			local n, kind, state = line:match("^Leech ([%d%.]+)%% of (%a+) Attack Damage as Life against (%a+) Enemies$")
			if n then
				return { modLib.createMod(kind .. "DamageLifeLeech", "BASE", tonumber(n), "Leech against " .. state,
					ModFlag.Attack, { type = "ActorCondition", actor = "enemy", var = state }) }, nil
			end
		end
		return list, extra
	end
end

-- Emergent Instinct (MECH90; the coverage audit's never-on row, MECH89's Handover step 3): the helmet rune's "Targets
-- that are Blinded, Maimed, and Bleeding cannot Evade your Hits" (game stat hits_cannot_be_evaded_vs_blinded_maimed_
-- bleeding_enemies). PoB parses it (ModParser 2884) to the enemy's CannotEvade under all three of its conditions
-- (ActorCondition Blinded, Maimed, Bleeding), so with the three boxes on at part shares the search's weighing (each box
-- off alone, the effects taken as independent) took the whole gain off three times (builder/search/conditions.py
-- EMERGENT_VAR's comment). Handed to PoB here under one condition instead: the player's Condition:BlindedMaimedBleeding,
-- read from the enemy's side (actor "enemy" of the enemy's mods is the player), which conditions.py sets
-- (bridgeConditionBlindedMaimedBleeding) at the share of the fight all three hold. Matched by the parsed mod (a
-- CannotEvade enemy modifier whose tags are exactly those three conditions), on every parse from now on and on the passive
-- trees parsed at startup, whatever the source.
do
	local EMERGENT = { Blinded = true, Maimed = true, Bleeding = true }
	local function oneCondition(list)
		for _, mod in ipairs(list or { }) do
			local inner = mod.name == "EnemyModifier" and type(mod.value) == "table" and mod.value.mod
			if type(inner) == "table" and inner.name == "CannotEvade" and #inner == 3 then
				local seen = 0
				for _, tag in ipairs(inner) do
					if tag.type == "ActorCondition" and not tag.actor and EMERGENT[tag.var] then
						seen = seen + 1
					end
				end
				if seen == 3 then
					mod.value = { mod = modLib.createMod("CannotEvade", "FLAG", true,
						{ type = "ActorCondition", actor = "enemy", var = "BlindedMaimedBleeding" }) }
				end
			end
		end
	end
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if list then
			oneCondition(list)
		end
		return list, extra
	end
	for _, tree in pairs(__mainObject__.main.tree or { }) do
		for _, node in pairs(tree.nodes or { }) do
			for _, entry in pairs(node.mods or { }) do
				if type(entry) == "table" then
					oneCondition(entry.list)
				end
			end
		end
	end
end

-- Idol of Egrin's bonded "Curse zones erupt after 20% reduced delay" (MECH90; RESEARCH33 R33-9, HIGH: it is the stat
-- base_curse_delay_+%, the curse activation delay, which PoB maps to CurseDelay INC for gems, SkillStatMap 2769-2770, and
-- CalcOffence 1577-1580 reads; ModParser / ModCache have no "erupt after" form, so PoB dropped the item's line, an
-- UNDERCOUNT). Parsed here as that INC (reduced: negative), on every parse from now on; PoB's own bonded-mod rules decide
-- when the line is active. models.curse_uses reads PoB's CurseDelay (the bridge's activeSkills curseDelay).
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if (not list or extra) and type(line) == "string" then
			local n, way = line:lower():match("^%s*curse zones erupt after (%d+%.?%d*)%% (%a+) delay%s*$")
			if n and (way == "reduced" or way == "increased") then
				return { modLib.createMod("CurseDelay", "INC", (way == "reduced" and -1 or 1) * tonumber(n), "Curse zone delay") }, nil
			end
		end
		return list, extra
	end
end

-- (REL10, patch 1.0.1) Entwined Realities (Oracle) "now allows allocation of passives within a Very Large radius of allocated
-- Keystones (previously Medium radius)". PoB's ModParser 5596 reads the line by the literal words "medium radius", so any
-- other radius word was no mod at all (the node worth nothing: an UNDERCOUNT from that patch on). Any radius word PoB's
-- jewel radius list names (data.jewelRadius labels) is read here as that radius; "medium" stays PoB's own.
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if (not list or extra) and type(line) == "string" then
			local word = line:lower():match("^%s*non%-keystone passive skills in ([%a ]+) radius of allocated keystone passive skills can be allocated without being connected to your tree%s*$")
			for index, info in ipairs(word and data.jewelRadius or { }) do
				if info.label and info.label:lower() == word then
					return { modLib.createMod("AllocateFromNodeRadius", "LIST",
						{ from = "Keystone", radiusIndex = index, to = { "Notable", "Normal" } }) }, nil
				end
			end
		end
		return list, extra
	end
end

-- (R10 MODEL23; PARSE1's design via the manager 12 Dec 12:35 / 22:18, an UNDERCOUNT) 1.0's Impale-count item lines,
-- which PoB's ModParser / ModCache don't read (checked: vendor ModCache.lua, every form below). setImpale reads them:
--   "Hits with this Weapon Impale N times" (Belmund's Bane, UniqueLocalHitsInflictXImpales1): the weapon's hits always
--     Impale, N Impales a hit (a SET, not +N): LedgerImpaleWeaponTimes BASE N on that weapon's attacks ({Hand}Attack,
--     as PoB's own "with this weapon" tag, Item.lua resolving {Hand}; read through the skill's weapon1Cfg);
--   "Hits with this Weapon Impale Frozen Enemies N times" / "Hits Impale Frozen Enemies N times" (the two Frozen
--     uniques): their own stats, LedgerImpale(Weapon)FrozenTimes, published as LedgerImpaleFrozenTimes and split by
--     the build's own Freeze in models.impale_frozen (PARSE10; the box reading, all or nothing, gave 0 under 1.0);
--   "Hits Impale N times": LedgerImpaleTimes BASE N on every hit;
--   "Extract(s) an additional Impale on Hit" (the dagger implicit DaggerImplicitExtractAdditionalImpale1, and the plain
--     stat): one more Impale an Extracting hit, LedgerImpaleExtraExtract BASE 100 (the Surpassing sum's %, r10_models10).
-- NOT read (an UNDERCOUNT each, said in setImpale's note): "Critical Hits Impale N times", "Hits with Empowered Attacks
-- Impale N times", "Impales N times on Hit with Slam Skills". (MECHR1: "Impales inflicted with this Weapon are
-- Electrified" and "Impales you inflict are Electrified" are read now: LedgerImpaleElectrified, setImpale.)
do
	local parseBefore = modLib.parseMod
	local hand = { type = "Condition", var = "{Hand}Attack" }
	local forms = {
		{ "^hits with this weapon impale (%d+) times?$", "LedgerImpaleWeaponTimes", { hand } },
		-- (PARSE10, an UNDERCOUNT: 0 before) the Frozen forms are their own stats, NOT tagged Frozen: under 1.0's cap (a
		-- hit that can Impale can't Extract) one box state gave 0 either way (on: every hit Impales, none Extracts; off:
		-- none Impales). setImpale publishes LedgerImpaleFrozenTimes; models.impale_frozen splits the hits by the build's
		-- own Freeze (the Impales put on while it is Frozen, Extracted by the hits after)
		{ "^hits with this weapon impale frozen enemies (%d+) times?$", "LedgerImpaleWeaponFrozenTimes", { hand } },
		{ "^hits impale frozen enemies (%d+) times?$", "LedgerImpaleFrozenTimes", { } },
		{ "^hits impale (%d+) times?$", "LedgerImpaleTimes", { } },
		-- (MECHR1) 1.0 Electrified Impales (KeywordPopups ElectrifiedImpale): the dagger implicit's local line (its
		-- weapon's hits) and the global stat; a flag (BASE 1) setImpale reads as the Impaling hits' Electrified share
		{ "^impales inflicted with this weapon are (electrified)$", "LedgerImpaleElectrified", { hand } },
		{ "^impales you inflict are (electrified)$", "LedgerImpaleElectrified", { } },
	}
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if (not list or extra) and type(line) == "string" then
			local text = line:lower():gsub("^%s+", ""):gsub("%s+$", "")
			for _, form in ipairs(forms) do
				local got = text:match(form[1])
				local n = tonumber(got) or (got == "electrified" and 1) or nil  -- (MECHR1: the Electrified forms)
				if n then
					local mod = modLib.createMod(form[2], "BASE", n, "Impale count", 0, 0)
					for _, tag in ipairs(form[3]) do
						mod[#mod + 1] = copyTable(tag)
					end
					return { mod }, nil
				end
			end
			-- (R10 MODEL24, AUDIT92 A67-255, an OVERCOUNT) "Extracts ..." is the LOCAL stat
			-- (local_extract_up_to_X_additional_impale_stacks_on_hit: the dagger implicit, group
			-- ExtractAdditionalImpaleLocal), so it counts for that weapon's hits only ({Hand}Attack, read through the
			-- skill's weapon cfgs in setImpale); "Extract ..." is the global stat (extract_up_to_X_..., gem text; no 1.0
			-- item mod carries it: checked, grep of game-27335028 Mod*.lua)
			local whole = text:match("^extracts? an additional impale on hit$") and 1
				or tonumber(text:match("^extracts? up to (%d+) additional impales on hit$"))
			if whole then
				local mod = modLib.createMod("LedgerImpaleExtraExtract", "BASE", 100 * whole, "Impale extract")
				if text:match("^extracts ") then
					mod[#mod + 1] = copyTable(hand)
				end
				return { mod }, nil
			end
		end
		return list, extra
	end
end

-- Raw ledger modifiers (COV25; builder/ledger RAW_MOD): a ledger line "mod:<Name> <TYPE> <value>" (a passive's, through
-- applyLedger) or its item form "LedgerMod:<Name> <TYPE> <value>" (ledger.item_lines) is PoB's modifier <Name> of that
-- type and value, for a line no PoB text can carry: Rune of Reach's "Remnants you create have 25% reduced effect" is
-- RemnantEffect INC -25 (ModParser 5628-5629 read only "increased", and "-25% increased" doesn't match their "(%d+)").
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		if type(line) == "string" then
			local name, kind, value = line:match("^LedgerMod:([%w:]+)%s+(%u+)%s+(%-?[%d%.]+)$")
			if not name then
				name, kind, value = line:match("^mod:([%w:]+)%s+(%u+)%s+(%-?[%d%.]+)$")
			end
			-- (ITEMS24) a weapon row line (bridge.installLedgerWeaponBase reads it from the item's lines): a marker
			-- modifier "LedgerWeaponBase<Field>" no reader asks for, so the line counts as read (POE2T31651 / 31652)
			local field, row = line:match("^LedgerWeaponBase:(%u%a+)%s+(%-?[%d%.]+)$")
			if field and tonumber(row) then
				return { modLib.createMod("LedgerWeaponBase" .. field, "BASE", tonumber(row), "Ledger") }, nil
			end
			-- (PARSE11: OVERRIDE too, e.g. LightningResist OVERRIDE 0 as ModParser's "chaos resistance is zero")
			if name and (kind == "BASE" or kind == "INC" or kind == "MORE" or kind == "FLAG" or kind == "OVERRIDE")
					and tonumber(value) then
				local v = tonumber(value)
				if kind == "FLAG" then
					v = v ~= 0
				end
				return { modLib.createMod(name, kind, v, "Ledger") }, nil
			end
		end
		return parseBefore(line, ...)
	end
end

-- Tagged ledger lines (TREAD4, the 1.0 tree's lines PoB can't read; probe POE2T19952): "<Kind>:<Name> <line>" is <line>
-- as PoB parses it, each of its modifiers given one more tag, for a 1.0 condition PoB has but no text of its own reaches:
--   LedgerCond:<Var>        Condition <Var>                ("while wielding a Martial Weapon": UsingMartialWeapon,
--                                                            which CalcPerform 313-316 sets for a weapon-base item held)
--   LedgerEnemyCond:<Var>   ActorCondition enemy <Var>     ("of Pinned Enemy Monsters": Pinned)
--   LedgerSkillType:<Name>  SkillType SkillType[<Name>]    ("with Shield Skills": RequiresShield)
--   LedgerSlot:<Slot>       SlotName <Slot> (_ for space)  ("from Equipped Boots": Boots)
-- The prefix is the ledger's, never the game's, so a tree or item line is never read this way by PoB's own parse (no
-- double count when PoB re-parses a node). A line whose rest doesn't parse whole stays unparsed (the audit shows it).
do
	local parseBefore = modLib.parseMod
	local kinds = {
		LedgerCond = function(v) return { type = "Condition", var = v } end,
		LedgerEnemyCond = function(v) return { type = "ActorCondition", actor = "enemy", var = v } end,
		LedgerSkillType = function(v) return SkillType and SkillType[v] and { type = "SkillType", skillType = SkillType[v] } end,
		LedgerSlot = function(v) return { type = "SlotName", slotName = (v:gsub("_", " ")) } end,
		-- (ITEMS7) LedgerPerStat:<Stat>_<div>  PerStat <Stat> div <div>  ("per 10 Unreserved Spirit": SpiritUnreserved,
		-- an output CalcPerform sets with the reservations, before the offence sums read it; ModParser has no such words)
		-- (ITEMS29) a decimal divisor written with "p" for the point: EffectiveLootRarityMod_0p02 is div 0.02
		LedgerPerStat = function(v)
			local stat, div = v:match("^(%a+)_(%d+)$")
			if not stat then
				local whole, frac
				stat, whole, frac = v:match("^(%a+)_(%d+)p(%d+)$")
				div = stat and (whole .. "." .. frac)
			end
			return stat and tonumber(div) and tonumber(div) > 0 and { type = "PerStat", stat = stat, div = tonumber(div) }
		end,
	}
	modLib.parseMod = function(line, ...)
		if type(line) == "string" then
			local kind, name, rest = line:match("^(Ledger%a+):([%w_]+)%s+(.+)$")
			local make = kind and kinds[kind]
			if make then
				local tag = make(name)
				local list, extra = modLib.parseMod(rest, ...)
				if tag and type(list) == "table" and #list > 0 and not extra then
					for _, mod in ipairs(list) do
						mod[#mod + 1] = copyTable(tag)
					end
					return list, nil
				end
				return nil, line
			end
		end
		return parseBefore(line, ...)
	end
end

-- (POBAFIX5; ENGINE2B's find, an UNDERCOUNT) "Gain Physical Thorns damage equal to N% of Item Armour on Equipped Body
-- Armour" with a decimal N: the corruption upgrade CorruptionUpgradeThornsFromPercentBodyArmour rolls the permyriad stat
-- base_body_armour_permyriad_to_gain_as_physical_thorns_damage 5-10, shown divide_by_one_hundred as 0.05-0.1% (game
-- 26650308; PoB's stat_descriptions 4688). PoB's tag "equal to (%d+)% of ... armour on equipped body armour" (ModParser
-- 1615) takes whole numbers only, so the line left text over and added nothing (ModCache 7790). Here it is parsed as the
-- whole-number line with the tag's percent set to N (the same PercentStat ArmourOnBody Armour; the Heart prefix's 4-6%
-- and the getting_hit9 passive already parse).
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		if type(line) == "string" then
			local n = line:lower():match("^%s*gain physical thorns damage equal to (%d*%.%d+)%% of item armour on equipped body armour%s*$")
			if n and tonumber(n) then
				local list, extra = parseBefore("Gain Physical Thorns damage equal to 1% of Item Armour on Equipped Body Armour", ...)
				if type(list) == "table" and not extra then
					for _, mod in ipairs(list) do
						for _, tag in ipairs(mod) do
							if type(tag) == "table" and tag.type == "PercentStat" then
								tag.percent = tonumber(n)
							end
						end
					end
					return list, nil
				end
			end
		end
		return parseBefore(line, ...)
	end
end

-- (POBA3B, probes POE2T18206 / 18207; an UNDERCOUNT) "Empowered Attacks deal N% increased Damage" is PoB's EmpoweredIncrease INC
-- tagged Condition:Empowered (ModParser 2705). CalcOffence 3747-3757 already applies it only at the Empowered uptime
-- (ExertedAttackUptimeRatio: Infernal Cry and the Ancestral sources), but sums it under the condition, which nothing in
-- our runs sets (only the "Is the skill Empowered?" box, which would switch every Empowered-only line on at 100%), so it
-- counted 0: Rolling Slam + Infernal Cry (38% uptime) + a 50% line, 1.354 DPS with or without the line, 1.539 with the
-- box. The tag is dropped here; the uptime scaling stays PoB's. Our models that add Empowered shares above PoB's
-- (models.py kalguur_empowered_model, the Shapeshift boosted Strikes) already take PoB's count at that uptime.
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		for _, mod in ipairs(type(list) == "table" and list or { }) do
			if mod.name == "EmpoweredIncrease" then
				for i = #mod, 1, -1 do
					if type(mod[i]) == "table" and mod[i].type == "Condition" and mod[i].var == "Empowered" then
						table.remove(mod, i)
					end
				end
			end
		end
		return list, extra
	end
end

-- (MECHR67, D76, an OVERCOUNT) "Temporary Minion Skills have +N to Limit of Minions summoned": PoB gives it to every minion
-- skill WITHOUT its duration flag (ModParser 4909), so a Wolf Pack (a Companion, which revives) got 2 more "minions", read as
-- 2 more packs: 6 wolves -> 12 -> 18 (real PoB, POE2T37200). The game: "A Temporary Minion is a Minion that does not revive
-- after it dies" and "Companions are a type of Reviving Minion" (KeywordPopups). So the line goes to the skills whose minions
-- the game's own data doesn't mark as reviving (is_resummoning_minion; bridge.markRevivingMinions; the same test as
-- inner.temporary_minions). Raise Zombie, Raging Spirits, Unearth keep it; Raise Husk, Azmerian Swarms, Wardbound Minions
-- and the other non-reviving ones PoB flags with a duration get it now (an UNDERCOUNT before).
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if type(list) == "table" and type(line) == "string" and line:lower():match("^temporary minion skills have %+%d+ to limit") then
			for _, mod in ipairs(list) do
				for _, tag in ipairs(mod.name == "ActiveMinionLimit" and mod or { }) do
					if type(tag) == "table" and tag.type == "BaseFlag" and tag.baseFlag == "duration" then
						tag.baseFlag = "ledgerReviving"
					end
				end
			end
		end
		return list, extra
	end
end

-- (POBA3B, probes POE2T18208 / 18209; an OVERCOUNT) "Minions deal N% increased Damage if you've Hit Recently" (game stat
-- minion_damage_+%_if_enemy_hit_recently: YOUR hits) is PoB's MinionModifier { Damage INC, Condition:HitRecently }: the
-- condition is read on the minion, whose own hits set it (CalcPerform 418-419), so a summoner who never hits had it
-- whole (Skeletal Warrior, 30% line: 37.42 -> 49.76 DPS, as a plain 30% line; your Hit Recently box changed nothing).
-- Here the condition is read on you (ActorCondition, actor parent: the minion's owner), so PoB's own rule (your main
-- skill hits) and our conditionHitRecently box (conditions._you_hit_recently: your hits in other groups) decide it.
-- The only cached minion line with a "you" condition inside (checked: every ModCache MinionModifier whose inner mod
-- carries a Condition tag and whose text names you; the other, Command Skills, is the minion's own skill).
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if type(list) == "table" and type(line) == "string" and line:lower():match("^minions .* if you've hit recently$") then
			for _, mod in ipairs(list) do
				local inner = mod.name == "MinionModifier" and type(mod.value) == "table" and mod.value.mod
				for _, tag in ipairs(type(inner) == "table" and inner or { }) do
					if type(tag) == "table" and tag.type == "Condition" and tag.var == "HitRecently" and not tag.actor then
						tag.type, tag.actor = "ActorCondition", "parent"
					end
				end
			end
		end
		return list, extra
	end
end

-- (POBA3E, probe POE2T18231; a WRONG-SCOPE OVERCOUNT) Two weapon-local Culling Strike lines: Frostbreath's "Culling Strike
-- against Frozen Enemies" (game stat local_cull_frozen_enemies_on_hit) and the Vaal-mutated "Hits with this Weapon have
-- Culling Strike against Bleeding Enemies" (local_culling_strike_vs_bleeding_enemies), both IsLocal / IsWeaponLocal in
-- the game's Stats table. PoB's ModCache 7051 / 8253 give an untagged CanCull, so every skill Culled: Spark cast with the
-- mace x1.053 (CullMultiplier, the 5% Unique threshold). Here they get the tags ModParser 1292 gives a "Hits with this
-- weapon have" line, Condition {Hand}Attack + SkillType Attack (Item.lua 2473 fills in the weapon's hand), so only
-- attacks with that weapon Cull. Idempotent: a parse PoB serves from its cache isn't tagged twice.
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		local lower = type(line) == "string" and line:lower() or ""
		if type(list) == "table" and (lower == "culling strike against frozen enemies"
				or lower == "hits with this weapon have culling strike against bleeding enemies") then
			for _, mod in ipairs(list) do
				local tagged = false
				for _, tag in ipairs(mod) do
					tagged = tagged or (type(tag) == "table" and tag.type == "Condition" and tag.var == "{Hand}Attack")
				end
				if mod.name == "CanCull" and not tagged then
					mod[#mod + 1] = { type = "Condition", var = "{Hand}Attack" }
					mod[#mod + 1] = { type = "SkillType", skillType = SkillType.Attack }
				end
			end
		end
		return list, extra
	end
end

-- (POBA3B, probes POE2T18212 / 18213; UNDERCOUNTs) A radius jewel's "(Notable|Small) Passive Skills in Radius also grant X"
-- and "Conquered X Passive Skills also grant Y" (ModParser 7170-7203) parse their inner line with ModParser's own LOCAL
-- parseMod, which neither the ledger's line fixes nor the modLib.parseMod wrappers above reach, and add it once per
-- allocated node of that type in radius (CalcSetup 205-222). So the inner Mark-effect line was still a flask's
-- LocalEffect (no Mark reads it: pob-audit-3-mark-skill-effect) and the inner Empowered line still needed the
-- Condition:Empowered nothing sets (above). Here the jewel function is wrapped, and the mods it adds get the same fixes:
-- LocalEffect on SkillType Mark -> CurseEffect (PoB's own gem map of mark_effect_+%, SkillStatMap 2750; a radius jewel
-- has no flask of its own), EmpoweredIncrease without Condition:Empowered, and a minion "if you've Hit Recently" read
-- on you. Only the "also grant" functions are wrapped (each parse makes a fresh closure, ModParser 6656).
do
	local function fixRadiusMods(out, start, line)
		for i = start + 1, #out do
			local mod = out[i]
			if type(mod) == "table" then
				if mod.name == "LocalEffect" then
					for _, tag in ipairs(mod) do
						if type(tag) == "table" and tag.type == "SkillType" and tag.skillType == SkillType.Mark then
							mod.name = "CurseEffect"
						end
					end
				elseif mod.name == "EmpoweredIncrease" then
					for t = #mod, 1, -1 do
						if type(mod[t]) == "table" and mod[t].type == "Condition" and mod[t].var == "Empowered" then
							table.remove(mod, t)
						end
					end
				elseif mod.name == "MinionModifier" and type(mod.value) == "table" and type(mod.value.mod) == "table"
						and tostring(line or mod.parsedLine or ""):lower():match("^minions .* if you've hit recently$") then
					for _, tag in ipairs(mod.value.mod) do
						if type(tag) == "table" and tag.type == "Condition" and tag.var == "HitRecently" and not tag.actor then
							tag.type, tag.actor = "ActorCondition", "parent"
						end
					end
				end
			end
		end
	end
	bridge.fixRadiusMods = fixRadiusMods
	-- (POBA3B, AUDIT69 A67-72; probes POE2T18219 / 18220) the passive trees PoB loaded BEFORE the parse wrappers above were
	-- installed keep PoB's raw parse: 15 nodes' "Empowered Attacks deal N% increased Damage" (Bolstering Yell, Internal
	-- Bleeding, Explosive Empowerment, the 16% smalls) still carried Condition:Empowered, and the tree's "Minions deal 30%
	-- increased Damage if you've Hit Recently" the minion's own condition. The same fixes on every loaded node's parsed
	-- lines (as the Electrocuted / boss-presence blocks do); a node PoB re-parses later goes through the wrappers. A tree
	-- Mark line converted here is the same mod object the ledger's pob_wrong drop removes (dropLedgerLines), so the Mark
	-- is never counted twice.
	for _, tree in pairs(__mainObject__.main.tree or { }) do
		for _, node in pairs(tree.nodes or { }) do
			for i, entry in pairs(node.mods or { }) do
				if type(entry) == "table" and type(entry.list) == "table" then
					fixRadiusMods(entry.list, 0, node.sd and node.sd[i])
				end
			end
		end
	end
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if type(list) == "table" and type(line) == "string" and line:lower():match("also grant ") then
			for k, mod in ipairs(list) do
				if mod.name == "JewelFunc" and type(mod.value) == "table" and type(mod.value.func) == "function" then
					local value = { }
					for key, v in pairs(mod.value) do
						value[key] = v
					end
					local func = mod.value.func
					value.func = function(node, out, data)
						local start = #out
						func(node, out, data)
						fixRadiusMods(out, start)
					end
					mod.value = value
				end
			end
		end
		return list, extra
	end
end

-- "<a line PoB parses> per Rune Socketed in Equipped Items" (COV42; Emergent Possibility in gloves, MECHB37 item 1): the
-- game wraps it over two lines, which PoB parses apart ("... random Element per" and "Rune Socketed in Equipped
-- Items", each to nothing). The ledger hands the item the joined sentence (items-cov42.yaml); here its first part is
-- parsed as PoB would and counted per Rune, Multiplier RunesInEquipment (setAugmentCounts: Runes only).
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		if type(line) == "string" then
			local head = line:match("^(.-)%s+per Rune Socketed in Equipped Items$")
			if head then
				local list, extra = parseBefore(head, ...)
				if list and not extra and #list > 0 then
					for _, mod in ipairs(list) do
						mod[#mod + 1] = { type = "Multiplier", var = "RunesInEquipment", actor = "player" }
					end
					return list, nil
				end
			end
		end
		return parseBefore(line, ...)
	end
end

-- (POBA4C; the PoB-readings audit, ranks 778 / 769) two unique lines PoB parses short of the game's words, fixed on
-- PoB's own parse (copies: the parse cache's tables are shared):
-- * Decree of Loyalty's "Convert N% of maximum Life to twice as much Armour per M% Chaos Resistance above 0%" (ModParser
--   6344-6346: LifeConvertToArmour + LifeGainAsArmour BASE, PerStat ChaosResist, no floor): at NEGATIVE Chaos Resistance
--   the conversion went negative and multiplied base Life UP (CalcDefence 93 / 999: base x (1 - conv / 100)), free Life
--   with Pragmatism's -17%; "above 0%" means nothing at 0% or below. Each mod gets StatThreshold ChaosResist >= 1 (the
--   same output.ChaosResist the PerStat reads, so the line's positive side is unchanged).
-- * "Cannot inflict Elemental Ailments" (Plaguefinger; ModParser 3953-3961: Ignite / Chill / Freeze / Shock + three PoE1
--   flags): KeywordPopups ElementalAilments "Elemental Ailments are Ignite, Chill, Freeze, Shock, and Electrocute", so
--   CannotElectrocute too (CalcOffence 5584 zeroes ElectrocuteBuildupAvg on it; PoB's own "Cannot Immobilise enemies",
--   ModParser 5887, sets the same flag).
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if type(line) ~= "string" or not list or extra then
			return list, extra
		end
		local lower = line:lower()
		if lower:match("^convert [%d%.]+%% of maximum life to twice as much armour per [%d%.]+%% chaos resistance above 0%%$") then
			local tagged = { }
			for _, mod in ipairs(list) do
				local copy = copyTable(mod)
				copy[#copy + 1] = { type = "StatThreshold", stat = "ChaosResist", threshold = 1 }
				tagged[#tagged + 1] = copy
			end
			return tagged, extra
		elseif lower == "cannot inflict elemental ailments" then
			local more = { }
			for i, mod in ipairs(list) do
				more[i] = mod
			end
			more[#more + 1] = modLib.createMod("CannotElectrocute", "FLAG", true)
			return more, extra
		end
		return list, extra
	end
end

-- (COV79) Corpse Beetle (Kelari's Malediction's minion) carries immune_to_auras_from_other_entities, which PoB leaves as a
-- comment, so it applied your auras and allies' buffs to the beetle's Sandblast (an OVERCOUNT). PoB reads the same stat
-- on the Tactician's Artillery Squad, Raven Conspiracy's Mist Raven and the Azmerian swarm through their HiddenMonster
-- flag (Data/Minions.lua: each pairs the two rows), which keeps auras, ally buffs, links and warcries off them
-- (CalcPerform 2168-3236). The beetle gets the same flag (checked: BeetleMinion's modList has the immunity row and no
-- HiddenMonster; tests/test_cov79_engine.py). So does the Manifested Demon spectre (Spectres.lua), the fifth carrier.
do
	for _, monster in ipairs({ data and data.minions and data.minions.BeetleMinion,
			data and data.spectres and data.spectres["Metadata/Monsters/LeagueDelirium/DeliriumDemonColdIceSpear"] }) do
		if monster and monster.modList then
			local hidden = false
			for _, mod in ipairs(monster.modList) do
				hidden = hidden or mod.name == "HiddenMonster"
			end
			if not hidden then
				table.insert(monster.modList, { name = "HiddenMonster", type = "FLAG", value = 1, flags = 0, keywordFlags = 0 })
			end
		end
	end
end

-- (COV79) Innate monster mods PoB leaves as comments on spectre / companion monsters (coverage.INNATE_RULINGS), put
-- into the monster's modList as the mods PoB parses for the player's own line, so PoB scores them on the minion:
--   TamedMonsterDamageAsRandomElement1 / 2 [non_skill_base_all_damage_%_to_gain_as_random_element 25 / 50] ->
--     DamageGainAsRandom BASE (ModCache "Gain N% of Damage as Extra Damage of a random Element");
--   TamedMonsterElementalAilmentMagnitude [elemental_ailment_magnitude_+% 200] -> AilmentMagnitude INC under the
--     Ignite keyword (CalcOffence 5206-5213 builds the ignite config with KeywordFlag.Ignite; 5353 reads it), and
--     EnemyShockMagnitude / EnemyChillMagnitude INC (CalcOffence 5687 / 5731), the Elemental ailments PoB sizes;
--   MonsterConvertToLightningDamage2 [non_skill_base_physical_damage_%_to_convert_to_lightning 50] ->
--     PhysicalDamageConvertToLightning BASE (ModCache "50% of Physical Damage Converted to Lightning Damage").
-- Values and monsters from Data/Spectres.lua's comments (checked: coverage.innate_monster_rows). Each added once.
do
	local IGNITE = KeywordFlag and KeywordFlag.Ignite or 0x00800000
	local function m(name, kind, value, keywordFlags)
		return { name = name, type = kind, value = value, flags = 0, keywordFlags = keywordFlags or 0, source = "Innate (COV79)" }
	end
	local function ailments(v)
		return { m("AilmentMagnitude", "INC", v, IGNITE), m("EnemyShockMagnitude", "INC", v), m("EnemyChillMagnitude", "INC", v) }
	end
	local INNATE = {
		["Metadata/Monsters/ChimeraWetlandsBoss/ChimeraWetlandsBossMinion1"] = { m("DamageGainAsRandom", "BASE", 25), ailments(200) },
		["Metadata/Monsters/ChimeraWetlandsBoss/ChimeraWetlandsBossMinion2"] = { m("DamageGainAsRandom", "BASE", 25), ailments(200) },
		["Metadata/Monsters/Ultimatum/ChimeraUltimatumBossMinion1"] = { m("DamageGainAsRandom", "BASE", 50) },
		["Metadata/Monsters/Ultimatum/ChimeraUltimatumBossMinion2"] = { m("DamageGainAsRandom", "BASE", 50) },
		["Metadata/Monsters/TwilightOrder/TwilightOrderExcavators/Cleaver/ExcavatorCleaver"] = {
			m("PhysicalDamageConvertToLightning", "BASE", 50) },
	}
	for id, mods in pairs(INNATE) do
		local monster = data and data.spectres and data.spectres[id]
		if monster and monster.modList then
			local done = false
			for _, mod in ipairs(monster.modList) do
				done = done or mod.source == "Innate (COV79)"
			end
			for _, entry in ipairs(done and { } or mods) do
				for _, mod in ipairs(entry.name and { entry } or entry) do
					table.insert(monster.modList, mod)
				end
			end
		end
	end
end

-- Untether, the skill The Master's Reach grants (COV34; H5-3 part 1): PoB has no skill for it (only the trade site's
-- "Grants Skill: Level # Untether"), so the line parsed to nothing and the gloves granted no skill. It is added here as
-- AbyssalLivingBomb, from the game's own rows (build 26476662): ActiveSkills 826 abyssal_living_bomb ("Untether"; types
-- Spell, Damage, Area, Trappable, Totemable, Mineable, AreaSpell, Limit, Physical, UsableWhileMoving, Duration,
-- Triggerable), GrantedEffects 7733 (cast time 600 ms; GrantedEffectsPerLevel: cost 0 at every level),
-- GrantedEffectStatSets 7538 (base effectiveness 4; duration 6000 ms, radius 21, 5 seeds allowed, explodes at 100% of
-- the Ailment Threshold) and GrantedEffectStatSetsPerLevel (13% crit, spell physical damage per level, resolved values
-- as PoB writes Living Bomb's); quality: +0.2 radius per 1% (GrantedEffectQualityStats 158). poe2db's Untether page
-- gives the same (12-601 to 19-902 Physical, 2.1 m, 6 s, Limit 5, 100%). Shaped like PoB's LivingBombPlayer
-- (act_int.lua 14704), its regular sibling. PoB scores the explosion as a hit when cast; how often seeds explode (the
-- threshold, the 5-seed limit) is MECH-B's model, not PoB's (PoB reads no living_bomb_* stat for Living Bomb either).
-- "Grants Skill: Level N Untether" grants it (ModParser's gemIdLookup is built from data.gems when ModParser loads,
-- before this runs, so the line is matched here).
do
	local base = data.skills.LivingBombPlayer
	if base and not data.skills.AbyssalLivingBomb then
		local levels = { }
		for level = 1, 40 do
			local from = base.levels[level] or { }
			levels[level] = { critChance = 13, levelRequirement = from.levelRequirement or 0, cost = { } }
		end
		local skill = {
			name = "Untether",
			baseTypeName = "Untether",
			icon = "Art/2DArt/SkillIcons/AbyssalLivingBomb.dds",
			fromItem = true,
			color = 3,
			description = "Plant a seed of Abyssal Energy on the enemy's heart. Dealing enough damage to the enemy, or killing it outright, causes their heart to explode, dealing Physical damage in an area.",
			skillTypes = { [SkillType.Spell] = true, [SkillType.Damage] = true, [SkillType.Area] = true, [SkillType.Trappable] = true,
				[SkillType.Totemable] = true, [SkillType.Mineable] = true, [SkillType.AreaSpell] = true, [SkillType.Limit] = true,
				[SkillType.Physical] = true, [SkillType.UsableWhileMoving] = true, [SkillType.Duration] = true, [SkillType.Triggerable] = true, },
			castTime = 0.6,
			qualityStats = {
				{ "active_skill_base_area_of_effect_radius", 0.2, {  } },
			},
			levels = levels,
			statSets = {
				[1] = {
					label = "Untether",
					baseEffectiveness = 4,
					incrementalEffectiveness = 0.17000000178814,
					damageIncrementalEffectiveness = 0.010599999688566,
					statDescriptionScope = "living_bomb_player",
					baseFlags = { spell = true, area = true, duration = true, },
					constantStats = {
						{ "base_skill_effect_duration", 6000 },
						{ "active_skill_base_area_of_effect_radius", 21 },
						{ "living_bomb_base_number_of_bombs_allowed", 5 },
						{ "movement_speed_+%_final_while_performing_action", -70 },
						{ "movement_speed_acceleration_+%_per_second_while_performing_action", 160 },
						{ "movement_speed_while_performing_action_locked_duration_%", 50 },
						{ "living_bomb_damage_threshold_%_of_ailment_threshold", 100 },
					},
					stats = {
						"spell_minimum_base_physical_damage",
						"spell_maximum_base_physical_damage",
						"base_skill_show_average_damage_instead_of_dps",
						"is_area_damage",
						"can_perform_skill_while_moving",
					},
					notMinionStat = {
						"spell_minimum_base_physical_damage",
						"spell_maximum_base_physical_damage",
					},
					levels = {
			[1] = { 12, 19, actorLevel = 1 },
			[2] = { 18, 27, actorLevel = 3.451999903 },
			[3] = { 26, 39, actorLevel = 6.767000198 },
			[4] = { 35, 53, actorLevel = 10.30799961 },
			[5] = { 46, 69, actorLevel = 14.07499981 },
			[6] = { 58, 87, actorLevel = 18.06800079 },
			[7] = { 72, 108, actorLevel = 22.28700066 },
			[8] = { 88, 131, actorLevel = 26.73200035 },
			[9] = { 106, 159, actorLevel = 31.40299988 },
			[10] = { 126, 189, actorLevel = 36.29999924 },
			[11] = { 150, 225, actorLevel = 41.42300034 },
			[12] = { 177, 265, actorLevel = 46.77199936 },
			[13] = { 208, 312, actorLevel = 52.34700012 },
			[14] = { 243, 365, actorLevel = 58.14799881 },
			[15] = { 284, 426, actorLevel = 64.17500305 },
			[16] = { 331, 496, actorLevel = 70.4280014 },
			[17] = { 385, 577, actorLevel = 76.90699768 },
			[18] = { 447, 670, actorLevel = 83.61199951 },
			[19] = { 518, 778, actorLevel = 90.54299927 },
			[20] = { 601, 902, actorLevel = 97.69999695 },
			[21] = { 696, 1045, actorLevel = 105.0830002 },
			[22] = { 807, 1210, actorLevel = 112.6920013 },
			[23] = { 935, 1402, actorLevel = 120.5270004 },
			[24] = { 1083, 1625, actorLevel = 128.5879974 },
			[25] = { 1255, 1883, actorLevel = 136.875 },
			[26] = { 1456, 2184, actorLevel = 145.3880005 },
			[27] = { 1689, 2534, actorLevel = 154.1269989 },
			[28] = { 1961, 2942, actorLevel = 163.0919952 },
			[29] = { 2279, 3419, actorLevel = 172.2830048 },
			[30] = { 2651, 3976, actorLevel = 181.6999969 },
			[31] = { 3086, 4629, actorLevel = 191.3430023 },
			[32] = { 3597, 5395, actorLevel = 201.2120056 },
			[33] = { 4197, 6295, actorLevel = 211.3070068 },
			[34] = { 4903, 7354, actorLevel = 221.628006 },
			[35] = { 5734, 8602, actorLevel = 232.1750031 },
			[36] = { 6716, 10074, actorLevel = 242.947998 },
			[37] = { 7877, 11815, actorLevel = 253.9470062 },
			[38] = { 9251, 13876, actorLevel = 265.1719971 },
			[39] = { 10881, 16321, actorLevel = 276.6229858 },
			[40] = { 12817, 19225, actorLevel = 288.2999878 },
					},
				},
			},
		}
		for level, row in pairs(skill.statSets[1].levels) do
			row.statInterpolation = { 1, 1, }
		end
		-- as Data.lua 929-965 sets up every skill it loads (none of these statSets carries mods to source)
		skill.id = "AbyssalLivingBomb"
		skill.modSource = "Skill:AbyssalLivingBomb"
		for _, statSet in pairs(tableConcat({ skill }, skill.statSets)) do
			statSet.statMap = statSet.statMap or { }
			setmetatable(statSet.statMap, data.skillStatMapMeta)
			statSet.statMap._grantedEffect = skill
		end
		data.skills.AbyssalLivingBomb = skill
		-- Its gem row, as the game has one (SkillGems: BaseItemType Metadata/Items/Gem/SkillGemAbyssalLivingBomb,
		-- "Untether", Intelligence 100%, as Living Bomb's), set up as Data.lua's setupGem does, so PoB scores the
		-- granted skill at the highest level up to the item's rolled one ("Level (1-20)" since COV75; poe2db's 15 is one
		-- copy's roll, ROLLCHECK1) whose level and Intelligence requirements the character meets (CalcSetup
		-- getGrantedSkillLevel reads the gem's reqInt; without a gem row it stayed at the line's level whatever the
		-- character). Tier 0 and fromItem: no gem list the search offers takes it (Context.gems offers a fromItem skill
		-- only from ITEM_SKILL_GEMS; gems.json is PoB's own dump).
		local gemId = "Metadata/Items/Gems/SkillGemAbyssalLivingBomb"
		if not data.gems[gemId] then
			local gem = {
				name = "Untether", baseTypeName = "Untether", gameId = "Metadata/Items/Gem/SkillGemAbyssalLivingBomb",
				variantId = "AbyssalLivingBomb", grantedEffectId = "AbyssalLivingBomb",
				tags = { intelligence = true, grants_active_skill = true, spell = true, area = true, physical = true, duration = true, },
				gemType = "Spell", tagString = "AoE, Physical, Duration", reqStr = 0, reqDex = 0, reqInt = 100, Tier = 0,
				naturalMaxLevel = 20,
			}
			gem.id = gemId
			gem.grantedEffect = skill
			gem.additionalGrantedEffects = { }
			gem.grantedEffectList = { skill }
			data.gems[gemId] = gem
			data.gemForSkill[skill] = gemId
			data.gemsByGameId[gem.gameId] = data.gemsByGameId[gem.gameId] or { }
			data.gemsByGameId[gem.gameId][gem.variantId] = gem
			data.gemNameForModSource[skill.modSource] = gem.name
			data.gemForBaseName["untether"] = gemId
		end
	end
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		if type(line) == "string" and data.skills.AbyssalLivingBomb then
			local level = line:match("^[Gg]rants [Ss]kill: [Ll]evel (%d+) [Uu]ntether$")
			if level then
				return { modLib.createMod("ExtraSkill", "LIST", { skillId = "AbyssalLivingBomb", level = tonumber(level) }) }, nil
			end
		end
		return parseBefore(line, ...)
	end
end

-- Queen's Procession (MECHR8, the manager 16 Dec 18:40): the Ritualist's "Devotion to the King" (tree 38813,
-- AscendancyHuntress3Notable8, quest-locked: flag 5708) reads "Grants Skill: Queen's Procession", which PoB's ModCache
-- holds as {nil} (vendor ModCache.lua 8132; ModParser's "grants skill: (%D+)" finds no gem of that name in 0.5's data),
-- so the node granted nothing and the swarm never got a group (an UNDERCOUNT for every Ritualist with the node). The 1.0
-- overlay has the skill (Skills/other.lua QueensProcessionReservationPlayer, Gems.lua SkillGemQueensProcessionReservation,
-- the game's GrantedEffects 9649 / stat set 9635), so over the overlay the line grants it; a tree grant's level is
-- PoB's getGrantedSkillLevel from the character level (CalcSetup 1874-1879), so the 1 here is replaced. Without the
-- overlay (0.5 data: no such skill) the line stays PoB's own.
do
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		if type(line) == "string" and data.skills.QueensProcessionReservationPlayer
				and line:lower() == "grants skill: queen's procession" then
			return { modLib.createMod("ExtraSkill", "LIST", { skillId = "QueensProcessionReservationPlayer", level = 1 }) }, nil
		end
		return parseBefore(line, ...)
	end
end

-- Empowered Sparks II (GEM28; RESEARCH36 R36-16: obtainable in 0.5, MEDIUM-HIGH: SkillGems 1101, CraftingTypes [11] as
-- I's, CraftingLevel 4, poe2db "From: Uncut Support Gem", Tier 4, no legacy marker): PoB has no such gem (checked: PoB
-- src Data/Gems.lua and Data/Skills/*.lua hold "Empowered Sparks I" only; the game's BaseItemTypes 5034
-- Metadata/Items/Gems/SupportGemEmpoweredSparksTwo "Empowered Sparks II"). The game's rows (build 26650308): GemEffects
-- 1103 EmpoweredSparksSupportTwo, the same support effect as I's (GrantedEffects 1138 SupportEmpoweredSparksPlayer, its
-- text and stat skill_has_empowered_spark_support) and the same Empower skill (512 TriggeredSparkEmpowerPlayer), with
-- its own Spark, 514 TriggeredEmpoweredSparkPlayerTwo: GrantedEffectStatSets 649 against I's 651 the same constants and
-- effectiveness, and GrantedEffectStatSetsPerLevel the same damage at every level 1-40, base_number_of_projectiles 2
-- higher at every level (6 vs 4 at level 1, 11 vs 9 at 20, 15 vs 13 at 40; checked level by level). Added here as I's
-- rows with that one change; the support gets an id of its own (SupportEmpoweredSparksPlayerTwo, a copy of I's)
-- because PoB keys a gem by its granted effect (Data.lua setupGem: gemForSkill, gemNameForModSource). PoB scores a
-- triggered Spark as one hit whatever its projectile count (CalcOffence reads ProjectileCount for output only), so II
-- scores as I in PoB; how many sparks reach the boss is the Empowered Sparks model's row (models.empowered_sparks_model).
-- Tier 4 (PoB's Tier is the game's CraftingLevel: Minion Pact I / II 1 / 4, Empowered Sparks I 2).
do
	local support, spark = data.skills.SupportEmpoweredSparksPlayer, data.skills.TriggeredEmpoweredSparkPlayer
	local gemId = "Metadata/Items/Gems/SkillGemEmpoweredSparksSupportTwo"
	local function copySkill(from, id, name)
		local skill = { }
		for k, v in pairs(from) do
			skill[k] = v
		end
		skill.name = name or from.name
		skill.statSets = { }
		for i, set in ipairs(from.statSets or { }) do
			local copy = { }
			for k, v in pairs(set) do
				copy[k] = v
			end
			copy.levels = { }
			for level, row in pairs(set.levels or { }) do
				local r = { }
				for k, v in pairs(row) do
					r[k] = v
				end
				copy.levels[level] = r
			end
			copy.statMap = { }
			for k, v in pairs(set.statMap or { }) do
				if k ~= "_grantedEffect" then
					copy.statMap[k] = v
				end
			end
			skill.statSets[i] = copy
		end
		skill.statMap = { }
		for k, v in pairs(from.statMap or { }) do
			if k ~= "_grantedEffect" then
				skill.statMap[k] = v
			end
		end
		-- as Data.lua 929-965 sets up every skill it loads
		skill.id = id
		skill.modSource = "Skill:" .. id
		for _, statSet in pairs(tableConcat({ skill }, skill.statSets)) do
			setmetatable(statSet.statMap, data.skillStatMapMeta)
			statSet.statMap._grantedEffect = skill
		end
		data.skills[id] = skill
		return skill
	end
	if support and spark and data.skills.TriggeredSparkEmpowerPlayer and not data.gems[gemId]
			and not data.skills.SupportEmpoweredSparksPlayerTwo then
		local supportTwo = copySkill(support, "SupportEmpoweredSparksPlayerTwo", "Empowered Sparks II")
		if supportTwo.statSets[1] then
			supportTwo.statSets[1].label = "Empowered Sparks II"
		end
		local sparkTwo = copySkill(spark, "TriggeredEmpoweredSparkPlayerTwo")
		for _, set in ipairs(sparkTwo.statSets) do
			local at
			for i, stat in ipairs(set.stats or { }) do
				if stat == "base_number_of_projectiles" then
					at = i
				end
			end
			if at then
				for _, row in pairs(set.levels) do
					if type(row[at]) == "number" then
						row[at] = row[at] + 2
					end
				end
			end
		end
		local gem = {
			name = "Empowered Sparks II", gameId = "Metadata/Items/Gems/SupportGemEmpoweredSparksTwo",
			variantId = "EmpoweredSparksSupportTwo", grantedEffectId = "SupportEmpoweredSparksPlayerTwo",
			additionalGrantedEffectId1 = "TriggeredSparkEmpowerPlayer",
			additionalGrantedEffectId2 = "TriggeredEmpoweredSparkPlayerTwo",
			grantedEffectDisplayOrder = { 1, 2 },
			tags = { support = true, grants_active_skill = true, projectile = true, trigger = true, lightning = true, duration = true, },
			gemType = "Support", gemFamily = "Empowered Sparks", tagString = "Projectile, Trigger, Lightning, Duration",
			reqStr = 0, reqDex = 0, reqInt = 100, Tier = 4, naturalMaxLevel = 1,
		}
		-- set up as Data.lua's setupGem does
		gem.id = gemId
		gem.grantedEffect = supportTwo
		gem.additionalGrantedEffects = { data.skills.TriggeredSparkEmpowerPlayer, sparkTwo }
		-- (grantedEffectDisplayOrder { 1, 2 }, as setupGem orders I's list: the Empower skill, the Spark, then the support)
		gem.grantedEffectList = { data.skills.TriggeredSparkEmpowerPlayer, sparkTwo, supportTwo }
		data.gems[gemId] = gem
		data.gemForSkill[supportTwo] = gemId
		data.gemsByGameId[gem.gameId] = data.gemsByGameId[gem.gameId] or { }
		data.gemsByGameId[gem.gameId][gem.variantId] = gem
		data.gemNameForModSource[supportTwo.modSource] = gem.name
		data.gemForBaseName["empowered sparks ii support"] = gemId
	end
end

-- (R10 GEMB1, 1.0.0 line 680; an OVERCOUNT of spare Spirit) 1.0's rules (builder/rules10.py: POE2_RULES unset or not
-- "0.5"): Mirage Archer (1.0's Projected Mirage) "Now has 20% Increased Reservation Efficiency (previously 40%)" (the
-- Gemling Legionnaire's Advanced Thaumaturgy list, values at 20 quality). PoB's data (bb52d6b368) carries 0.5's +2% a
-- quality point (act_dex.lua MetaMirageArcherPlayer altQualityStats base_reservation_efficiency_+% 2); under 1.0's
-- rules it is +1% a point, so PoB's own Spirit sums (SpiritUnreserved, every check that reads it) reserve 1.0's 50 of
-- 60 at 20% quality, not 0.5's ~43. Only for a build with that alternate quality (PoB's GemlingQuality); nothing moves
-- otherwise. The 11 Dec export / PoB's 1.0 data replace it: set MIRAGE_ALT_PER_POINT_1_0 to nil then (one place).
do
	local MIRAGE_ALT_PER_POINT_1_0 = 1
	local skill = data.skills.MetaMirageArcherPlayer
	if MIRAGE_ALT_PER_POINT_1_0 and rules10_on() and skill and skill.altQualityStats then
		for _, row in ipairs(skill.altQualityStats) do
			if row[1] == "base_reservation_efficiency_+%" and row[2] == 2 then
				row[2] = MIRAGE_ALT_PER_POINT_1_0
			end
		end
	end
end

-- Verisium Manifestations' minion (MECHB42; RESEARCH33 R33-10, research/verisium-manifestation-numbers.md): the gem's
-- Manifest Rune (TriggeredManifestRunePlayer) summons a "Verisium Manifestation", but PoB has no minion for it, so it
-- scored 0. Added here from the game's rows (build 26650308): MonsterVarieties 2792 (DamageMultiplier 70, AttackSpeed
-- 1000 ms, LifeMultiplier 25), MonsterTypes 457 (DamageSpread 20, resistances 0), its one granted skill
-- MPAKalguuranManifestation (a projectile attack, BaseMultiplier 5000: x1.5 by PoB's own conversion of monster skills;
-- no conversion or added damage, so Physical). PoB's minion path then gives the hit with the build's minion modifiers
-- (minion level = minionLevelTable[the skill's level], PoB's convention: MEDIUM). Its attack time is the monster's 1.0 s
-- (MEDIUM-LOW: the attack uses its animation length). How many are alive (up to 10, 8 s each, one a 0.5 s cooldown on an
-- attack hit while Runic Ward pays 30 at level 20) is MECH-B's model (models.verisium_model), not PoB's.
do
	if data.skills.TriggeredManifestRunePlayer and not data.skills.MPAKalguuranManifestation then
		local skill = {
			name = "Manifestation Attack",
			hidden = true,
			description = "A Verisium Manifestation's projectile attack.",
			skillTypes = { [SkillType.Attack] = true, [SkillType.RangedAttack] = true, [SkillType.Projectile] = true,
				[SkillType.ProjectilesFromUser] = true, [SkillType.AttackInPlace] = true, },
			castTime = 1,
			qualityStats = { },
			altQualityStats = { },
			levels = { [1] = { baseMultiplier = 1.5, levelRequirement = 0, }, },
			statSets = {
				[1] = {
					label = "Manifestation Attack",
					incrementalEffectiveness = 0.054999999701977,
					statDescriptionScope = "skill_stat_descriptions",
					baseFlags = { attack = true, projectile = true, },
					constantStats = { },
					stats = { "base_is_projectile", },
					levels = { [1] = { actorLevel = 1, }, },
				},
			},
		}
		-- as Data.lua 916-955 sets up every skill it loads (no mods to source)
		skill.id = "MPAKalguuranManifestation"
		skill.modSource = "Skill:MPAKalguuranManifestation"
		for _, statSet in pairs(tableConcat({ skill }, skill.statSets)) do
			statSet.statMap = statSet.statMap or { }
			setmetatable(statSet.statMap, data.skillStatMapMeta)
			statSet.statMap._grantedEffect = skill
		end
		data.skills.MPAKalguuranManifestation = skill
		data.minions.VerisiumManifestation = {
			name = "Verisium Manifestation",
			monsterTags = { "construct", "is_unarmed", "ranged", "physical_affinity", },
			life = 0.25,
			fireResist = 0, coldResist = 0, lightningResist = 0, chaosResist = 0,
			companionFireResist = 0, companionColdResist = 0, companionLightningResist = 0, companionChaosResist = 0,
			damage = 0.7,
			damageSpread = 0.2,
			attackTime = 1,
			attackRange = 50,
			accuracy = 1,
			critChance = 5,
			baseMovementSpeed = 37,
			spectreReservation = 50,
			companionReservation = 30,
			monsterCategory = "Construct",
			spawnLocation = { },
			skillList = { "MPAKalguuranManifestation", },
			modList = { },
		}
		data.skills.TriggeredManifestRunePlayer.minionList = { "VerisiumManifestation", }
	end
end

-- (R10 GEM77) 1.0's wider support types, under the 1.0 rules only (POE2_RULES not "0.5", as builder/rules10.py; read at
-- each call, as MECHB118's Infernal Hound flag): PoB's calcLib.canGrantedEffectSupportActiveSkill is the one check both
-- the search's offers (bridge.supportCandidates) and PoB's calc (CalcActiveSkill, CalcTriggers) use, so the support is
-- offered AND applied. Each entry drops skill types from the gem's excludeSkillTypes (a plain list: OR; a list holding
-- an AND / OR / NOT operator is left as it is):
-- - Derange (1.0.0 line 1228): "It can now also support Channelled Skills" (PoB 0.5 excludes SkillType.Channel);
-- - Ice Bite I / II (lines 1268, 1269): "Can now support Skills you use or Trigger yourself (previously only those you
--   use yourself)" (PoB 0.5 excludes SkillType.Triggered; UsedByProxy and Persistent stay excluded).
-- Their 1.0 numbers (Derange's 30% more non-Ailment DoT, ES cost; Ice Bite's 6 s / Unique buff duration) are other rows.
do  -- (inside the block: the file's main chunk is at Lua's 200-local limit)
	local GEM77_WIDER_SUPPORTS_10 = {
		SupportDerangePlayer = { [SkillType.Channel] = true },
		SupportIceBitePlayer = { [SkillType.Triggered] = true },
		SupportIceBitePlayerTwo = { [SkillType.Triggered] = true },
	}
	local canSupport = calcLib.canGrantedEffectSupportActiveSkill
	local widened = setmetatable({ }, { __mode = "k" })
	local function rules10()
		return rules10_on()  -- (TRAIN171: REL1's one accessor, the manager's 21:11 ruling)
	end
	local function plain(list)
		for _, t in ipairs(list) do
			if t == SkillType.AND or t == SkillType.OR or t == SkillType.NOT then
				return false
			end
		end
		return true
	end
	calcLib.canGrantedEffectSupportActiveSkill = function(grantedEffect, activeSkill)
		local drop = grantedEffect and GEM77_WIDER_SUPPORTS_10[grantedEffect.id]
		if not drop or not rules10() or not plain(grantedEffect.excludeSkillTypes or { }) then
			return canSupport(grantedEffect, activeSkill)
		end
		local wide = widened[grantedEffect]
		if not wide then
			wide = setmetatable({ excludeSkillTypes = { } }, { __index = grantedEffect })
			for _, t in ipairs(grantedEffect.excludeSkillTypes) do
				if not drop[t] then
					table.insert(wide.excludeSkillTypes, t)
				end
			end
			widened[grantedEffect] = wide
		end
		return canSupport(wide, activeSkill)
	end
end

-- (R10 GAP5) PoB's 1.0 data (the overlay, engine/data10.lua) names a support's triggered skill with the game's context
-- template: "Mana Flare (<<support_context_spell>>)", "Fan the Flames (<<support_context_attack>>)", "Static Shocks
-- (...)", "Coursing Current (...)", "Accelerated Growth (...)", "Shocking Rift (...)" (Data/Skills sup_*.lua /
-- act_*.lua; 0.5's data: "Mana Flare", "Fan the Flames", ...). PoB's Data.lua runs sanitiseText over each name, which
-- drops the <<...>> tag and leaves "Mana Flare ()" / "Mana Flare()" (checked on real PoB over the overlay: GAP5
-- POE2T21210, scratch/gap5/names_probe.py). Every name lookup in the tool (models' MANA_FLARE, FAN_THE_FLAMES,
-- STATIC_SHOCKS, the ledger's skill lists) then missed it: the triggered skill's models never ran (an UNDERCOUNT).
-- The empty "()" is stripped here, once at load and only over the overlay, so the names are 0.5's again; a filled
-- context ("(Attack)") is never touched.
do
	if BRIDGE_DATA10 and data and data.skills then
		for _, effect in pairs(data.skills) do
			if type(effect) == "table" and type(effect.name) == "string" then
				effect.name = effect.name:gsub("%s*%(%s*%)%s*$", "")
			end
		end
	end
end

-- (MECHR60; an OVERCOUNT of survival) Sorcery Ward's Barrier: "Barrier can take Elemental Damage equal to 30% of your
-- Armour and Evasion Rating, up to a maximum of 5,000 (previously 32,000)" (1.0.0 line 632; the 1.0 stat
-- aegis_unique_shield_max_value_unscalable_cap 5000 on SorceryWardPlayer, game 27491293). PoB's hand-written map gives
-- 30% with no maximum at all (0.5's 32,000 needed 106,667 Armour + Evasion), so 40,000 of them made a 12,000 Barrier in
-- its hit pools and in recovery.aegis_taken. The cap the 1.0 data carries is put on both of the map's modifiers
-- (Elemental, and Ceremonial Ablution's every-type one) as PoB's own PercentStat limit on the total; once at load, only
-- over the overlay (0.5's data has no such stat).
do
	local ward = BRIDGE_DATA10 and data and data.skills and data.skills.SorceryWardPlayer
	for _, set in ipairs(ward and ward.statSets or { }) do
		local cap
		for _, stat in ipairs(set.constantStats or { }) do
			if stat[1] == "aegis_unique_shield_max_value_unscalable_cap" then
				cap = tonumber(stat[2])
			end
		end
		for _, m in ipairs(cap and set.statMap and set.statMap["aegis_unique_shield_max_value_from_%_armour_evasion"] or { }) do
			for _, tag in ipairs(m) do
				if tag.type == "PercentStat" then
					tag.limit, tag.limitTotal = cap, true
					BRIDGE_DATA10.barrierCap = cap
				end
			end
		end
	end
end

-- (PBEXPORT6, the manager 12 Dec 06:40, from RECHECK2B) PoB's 1.0 data splits each trap gem in two: the THROW
-- (<X>TrapThrowPlayer, SkillType.ThrowsTrap: castTime, cost, cooldown, storedUses) and the damage the trap triggers
-- (<X>TrapPlayer, TriggeredByTrap / InbuiltTrigger: no cooldown), the gem's additionalGrantedEffectId<n>. The damage
-- skill is the main, and PoB read it at its own attack rate (Fire Trap L13: 1.75 a second, where the throw's 6 s
-- cooldown allows 0.167: an OVERCOUNT x10 on every 1.0 trap main). Each trap goes off once a throw, so the damage
-- skill's uses are the throw's: here, once at load and only over the overlay, every triggered effect a ThrowsTrap gem
-- grants (none with a cooldown of its own) takes the throw's cooldown and stored uses at each level, and PoB's own
-- cooldown cap (CalcOffence: Speed = min(Speed, 1 / Cooldown)) holds it to the throw rate, with the skill's cooldown
-- recovery. The same rule as traps.throw_speed (RECHECK2B bfbed007e) for the trap weapons' granted skills.
-- Multitrap ("Each Trap thrown spends a Cooldown use") moves no sustained rate under this rule. Freezing Trap's Ice
-- Fragments (no TriggeredByTrap type, a projectile volley the trap's burst triggers) is capped the same way (MEDIUM:
-- one volley a throw; RE-CHECK at 1.0 in game). Checked (27335028 overlay, Data/Gems.lua): 9 ThrowsTrap gems; 8 with
-- a cooldown (Shrapnel 3 s / 4 uses, Poison 3 / 3, Fire 6 / 2, Concussive 6 / 3, Freezing 6 / 2, Electrocution 5 / 2,
-- Null 5 / 1, Cluster 8 / 1); Weaver Trap's throw has none and grants a support, so it is untouched.
do
	if BRIDGE_DATA10 and data and data.gems then
		local patched = { }
		for _, gem in pairs(data.gems) do
			local throw = type(gem) == "table" and gem.grantedEffect
			if throw and throw.skillTypes and throw.skillTypes[SkillType.ThrowsTrap] and throw.levels then
				for _, effect in ipairs(gem.additionalGrantedEffects or { }) do
					local types = effect.skillTypes or { }
					local own = false
					for _, lvl in pairs(effect.levels or { }) do
						if lvl.cooldown then own = true end
					end
					if not effect.support and not own and not patched[effect]
							and (types[SkillType.TriggeredByTrap] or types[SkillType.InbuiltTrigger]) then
						for k, lvl in pairs(effect.levels or { }) do
							local src = throw.levels[k]
							if src and src.cooldown then
								lvl.cooldown, lvl.storedUses = src.cooldown, src.storedUses
							end
						end
						patched[effect] = throw.id or true
					end
				end
			end
		end
		BRIDGE_DATA10.trapThrowRate = patched
		-- (PBEXPORT6, A80-47 follow-up) the game's ActiveSkills rows for both halves of every 1.0 trap carry
		-- WeaponRequirements 61 = ActiveSkillWeaponRequirement 'Trap' (item class TrapTool, "Traps"), but PoB's
		-- exporter maps weapon classes through Export/Scripts/skills.lua's weaponClassMap, which has no TrapTool, so
		-- the overlay's trap skills carry no weaponTypes and PoB scored them with ANY weapon (Fire Trap L13 with a
		-- Cinquedea: 5.79 DPS, an OVERCOUNT: a trap skill needs a trap). Only over the overlay and only where the
		-- skill has no weaponTypes of its own: the throw and the damage halves it grants take PoB's TrapTool type (the
		-- overlay's Data/Bases/traptool.lua type; the preview's traps.TRAP_TYPE on 0.5).
		local trapTool = { }
		for _, gem in pairs(data.gems) do
			local throw = type(gem) == "table" and gem.grantedEffect
			if throw and throw.skillTypes and throw.skillTypes[SkillType.ThrowsTrap] then
				local halves = { throw }
				for _, effect in ipairs(gem.additionalGrantedEffects or { }) do
					local types = effect.skillTypes or { }
					if not effect.support and (types[SkillType.TriggeredByTrap] or types[SkillType.InbuiltTrigger]) then
						table.insert(halves, effect)
					end
				end
				for _, effect in ipairs(halves) do
					if not effect.weaponTypes and not trapTool[effect] then
						effect.weaponTypes = { ["TrapTool"] = true }
						trapTool[effect] = throw.id or true
					end
				end
			end
		end
		BRIDGE_DATA10.trapWeapon = trapTool
		-- (PBEXPORT6, AUDIT88 A80-47; the manager 13 Dec 07:44) Rearm I / II ("Hazards created by Supported Skills have
		-- a chance to be rearmed", hazard_rearm_surpassing_%_chance 25 / 35) require SkillType.Hazard, which in the 1.0
		-- split only the THROW carries; so they never linked to the trap's DAMAGE half (TriggeredByTrap), whose re-arm
		-- PoB alone prices (CalcOffence 1647-1649: DPS MORE by HazardRearmChance, behind CanCreateHazards): over the
		-- overlay a trap main lost x1.25 / x1.35 (an UNDERCOUNT; AUDIT88 pass 36, queue AUDIT88 07:35: Fire Trap + Rune Gear 6.59
		-- with and without Rearm I). A re-armed trap goes off again, so its damage repeats: here the two Rearm supports
		-- also take TriggeredByTrap skills (the game's own pattern: Delayed Reaction's requireSkillTypes list Hazard and
		-- TriggeredByTrap, Data/Skills/sup_dex.lua), and their stat's re-arm reaches that half with CanCreateHazards
		-- (as traps.py's base Rearm line does, RECHECK2B bbdf09d0c). The damage half is NOT given the Hazard type, so
		-- Controlled Hazard (Hazard only) and every other Hazard-tagged line stay as the export has them.
		local rearmStat = "hazard_rearm_surpassing_%_chance"
		if data.skillStatMap and data.skillStatMap[rearmStat] and SkillType.TriggeredByTrap then
			local damage = { type = "SkillType", skillType = SkillType.TriggeredByTrap }
			data.skillStatMap[rearmStat] = {
				{ name = "HazardRearmChance", type = "BASE", flags = 0, keywordFlags = 0,
					{ type = "SkillType", skillTypeList = { SkillType.Hazard, SkillType.TriggeredByTrap } } },
				{ name = "CanCreateHazards", type = "FLAG", flags = 0, keywordFlags = 0, damage },
			}
			local widened = { }
			for _, id in ipairs({ "SupportRearmPlayer", "SupportRearmPlayerTwo" }) do
				local support = data.skills[id]
				if support and support.requireSkillTypes then
					local has = false
					for _, t in ipairs(support.requireSkillTypes) do
						has = has or t == SkillType.TriggeredByTrap
					end
					if not has then
						table.insert(support.requireSkillTypes, SkillType.TriggeredByTrap)
					end
					for _, set in pairs(support.statSets or { }) do
						if set.statMap then
							rawset(set.statMap, rearmStat, nil)  -- (a copy made before this patch: read again from the map)
						end
					end
					widened[#widened + 1] = id
				end
			end
			BRIDGE_DATA10.rearmToTrapDamage = widened
		end
		-- PoB gives a skill its Trap keyword only from skillFlags.trap (CalcActiveSkill 651), which no 1.0 trap skill
		-- sets (the export's baseFlags: attack / area), so "increased Trap Damage" (jewels) and "increased Cooldown
		-- Recovery Rate for throwing Traps" (trap weapons, jewels; ModParser: KeywordFlag.Trap) reached neither half
		-- (an UNDERCOUNT; checked: the overlay's ModItem / ModJewel lines, no KeywordFlag.Trap set on any branch). Both
		-- halves (ThrowsTrap, TriggeredByTrap, and the triggered effects patched above) take the keyword; skillFlags.trap
		-- itself stays off (it would switch on PoB's PoE1 trap-throw path, whose own cooldown branch drops the cap above).
		local calcs = require("Modules.CalcBase")
		local original = calcs.buildActiveSkillModList
		if original and KeywordFlag and KeywordFlag.Trap then
			calcs.buildActiveSkillModList = function(env, activeSkill, ...)
				local results = { original(env, activeSkill, ...) }
				local types = activeSkill and activeSkill.skillTypes or { }
				local effect = activeSkill and activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
				if types[SkillType.ThrowsTrap] or types[SkillType.TriggeredByTrap] or (effect and patched[effect]) then
					for _, key in ipairs({ "skillCfg", "weapon1Cfg", "weapon2Cfg" }) do
						local cfg = activeSkill[key]
						if cfg then
							cfg.keywordFlags = bit.bor(cfg.keywordFlags or 0, KeywordFlag.Trap)
						end
					end
				end
				return unpack(results)
			end
		end
	end
end

-- (REL11, patch 1.0.1, an OVERCOUNT from that patch on) Multitrap "now also grants -1 to cooldown count, which can cause
-- supported skills to be unusable if they have no cooldowns available" (its notes). PoB adds the uses up (CalcOffence
-- 1838-1841: storedUses + AdditionalCooldownUses) and still scores a skill left with none in full: Null Trap and Cluster
-- Trap (one use each, the count above). Two parts:
-- 1. bridge.mapCooldownCounts: a SUPPORT's cooldown-count stat PoB maps nowhere is read as AdditionalCooldownUses, by meaning:
--    the game's trap one (trap_skill_added_cooldown_count: trap bases and a passive have it today, no support) and any id
--    holding "cooldown_count". On 1.0.0c's data no support has an unmapped one (checked: every GrantedEffectStatSets and
--    per-level row of game-27491293), so nothing moves there.
-- 2. a player's skill whose own uses + the build's (trap bases' "+1 Cooldown Use", passives, supports) come to less than
--    one, because of a negative line, can't be used: PoB's own "disabled" (its damage 0), with the reason. A trap's damage half
--    goes by its THROW, which alone takes the support. Counted when the skill is calculated, not earlier: a trap base's
--    line waits for the UsingTrap condition, which PoB sets after it has built the skills' lists.
function bridge.mapCooldownCounts()
	local mapped = { }
	for _, effect in pairs(data and data.skills or { }) do
		for _, set in ipairs(effect.support and effect.statSets or { }) do
			local ids = { }
			for _, row in ipairs(set.constantStats or { }) do ids[#ids + 1] = row[1] end
			for _, id in ipairs(set.stats or { }) do ids[#ids + 1] = id end
			for _, id in ipairs(ids) do
				if type(id) == "string" and id:find("cooldown_count", 1, true) and not (set.statMap and set.statMap[id]) then
					data.skillStatMap[id] = { { name = "AdditionalCooldownUses", type = "BASE", flags = 0, keywordFlags = 0 } }
					mapped[#mapped + 1] = id
				end
			end
		end
	end
	return { mapped = mapped }
end
function bridge.cooldownUsesLeft(activeSkill)  -- (uses left, its own); nil for a skill with no counted uses
	local own = activeSkill and activeSkill.skillData and activeSkill.skillData.storedUses
	if type(own) == "number" and own >= 1 and activeSkill.skillModList then
		local list, cfg = activeSkill.skillModList, activeSkill.skillCfg
		local added = list:Sum("BASE", cfg, "AdditionalCooldownUses")
		if own + added < 1 then
			-- (AUDIT111 A67-581, POE2T37359 / 37360) PoB counts "+1 to Limit" as one more use and our own -1 (POBA2's correction) takes
			-- it off again, by skill name. A trial that takes the +1 out keeps our -1 until the next settle, so every swap of
			-- Overabundance on a one-use skill (Cluster Trap, Null Trap, Frost Bomb, Forge Hammer, Tempest Bell) read 0 damage and the
			-- search could never drop it. Ours counts for at most the uses added that are there
			local plus, ours = 0, 0
			for _, entry in ipairs(list:Tabulate("BASE", cfg, "AdditionalCooldownUses")) do
				if tostring(entry.mod.source or "") == "Assumption:POBA2LimitNotUses" then
					ours = ours - entry.value
				elseif entry.value > 0 then
					plus = plus + entry.value
				end
			end
			added = added + math.max(ours - plus, 0)
		end
		return own + added, own
	end
end
do
	local calcs = require("Modules.CalcBase")
	if BRIDGE_DATA10 and data and data.skillStatMap and calcs and calcs.offence and not calcs.ledgerNoUsesLeft then
		calcs.ledgerNoUsesLeft = true
		bridge.mapCooldownCounts()
		local offence = calcs.offence
		calcs.offence = function(env, actor, activeSkill, ...)
			local effect = activeSkill and activeSkill.activeEffect
			if actor and actor == env.player and effect and effect.grantedEffect then
				local user = activeSkill
				local throwId = BRIDGE_DATA10.trapThrowRate and BRIDGE_DATA10.trapThrowRate[effect.grantedEffect]
				for _, other in ipairs(throwId and actor.activeSkillList or { }) do
					if other.socketGroup == activeSkill.socketGroup and other.activeEffect.srcInstance == effect.srcInstance
							and other.activeEffect.grantedEffect.id == throwId then
						user = other
					end
				end
				local left, own = bridge.cooldownUsesLeft(user)
				if left and left < 1 then
					local flags = env.mode == "CALCS" and effect.statSetCalcs.skillFlags or effect.statSet.skillFlags
					flags.disable = true
					activeSkill.disableReason = string.format("No Cooldown use left (%d of its own, %d from the build)", own, left - own)
					actor.output.LedgerNoUsesLeft = own - left
				end
			end
			return offence(env, actor, activeSkill, ...)
		end
	end
end

-- (R10 GEM77) 1.0's own numbers for GEM's supports A-K, patched into PoB 0.5's data at load under the 1.0 rules
-- (POE2_RULES not "0.5" when the bridge loads; a provisional value from the 1.0 notes + poe2db's 1.0 rows, 8 Dec):
-- - Derange (1.0.0 line 1228): "No longer has Supported Skills gain an Energy Shield cost equal to your Intelligence, or
--   ... 8% more non-Ailment Damage over time per 100 Intelligence. It now has Supported Skills Gain 100% of Mana Cost as
--   Extra Energy Shield Cost, and Supported Skills deal 30% more non-Ailment Damage over time." PoB's own Dot MORE mod
--   loses its per-100-Intelligence tag and reads 30; gain_energy_shield_cost_equal_to_intelligence goes; a new stat on
--   the gem maps to PoB's ManaCostAsEnergyShieldCost (its Replica Covenant cost: "base energy shield cost equal to N% of
--   base mana cost"), 100.
-- - Ice Bite I (line 1268): its buff lasts 6 s (was 5): support_ice_bite_base_buff_duration 6000. (Its 50% more buff
--   duration on a Unique: assumptions.ice_bite_10, with the uptime.)
-- - Inferno (Eternal Flame III, line 1243: "no longer shares the same Support gem category as Eternal Flame"): its
--   gemFamily becomes its own, so PoB's CalcSetup (addBestSupport: one support a family on a skill) keeps it beside
--   Eternal Flame I / II (the search's own family check: context.py's Context.gems, the same rule).
do
	if rules10_on() and data and data.skills then  -- (TRAIN171: the one accessor)
		local derange = data.skills.SupportDerangePlayer
		local set = derange and derange.statSets and derange.statSets[1]
		if set then
			local perInt = "support_shield_sacrifice_damage_over_time_+%_final_per_100_intelligence"
			for _, m in ipairs(rawget(set.statMap, perInt) or { }) do
				for k = #m, 1, -1 do
					if type(m[k]) == "table" and m[k].type == "PerStat" and m[k].stat == "Int" then
						table.remove(m, k)
					end
				end
			end
			for _, row in ipairs(set.constantStats or { }) do
				if row[1] == perInt then
					row[2] = 30
				end
			end
			-- (PBEXPORT2, BRIDGE_POB_DATA_10) the 1.0 overlay's Derange carries 1.0's own two stats (game-27312575
			-- sup_int.lua: support_derange_damage_over_time_+%_final 30, base_skill_gain_es_cost_%_of_mana_cost 100) and
			-- no per-Int row, but PoB's code maps neither (checked: vendor SkillStatMap.lua and the overlay's statMap): each
			-- is mapped here to PoB's own mod for it (the per-Int row's Dot MORE without its PerStat tag; Replica
			-- Covenant's ManaCostAsEnergyShieldCost), only where nothing maps it yet and the set carries it, so the
			-- 0.5-data edits above find nothing and the 1.0 numbers come from the data, once.
			local carried = { }
			for _, row in ipairs(set.constantStats or { }) do
				carried[row[1]] = true
			end
			local newDot, newCost = "support_derange_damage_over_time_+%_final", "base_skill_gain_es_cost_%_of_mana_cost"
			if BRIDGE_POB_DATA_10 and carried[newDot] and not set.statMap[newDot] then
				rawset(set.statMap, newDot, { { name = "Damage", type = "MORE", flags = ModFlag.Dot, keywordFlags = 0,
					source = derange.modSource } })
			end
			if BRIDGE_POB_DATA_10 and carried[newCost] then
				if not set.statMap[newCost] then
					rawset(set.statMap, newCost, { { name = "ManaCostAsEnergyShieldCost", type = "BASE", flags = 0,
						keywordFlags = 0, source = derange.modSource } })
				end
			else
				local esCost = "gem77_derange_mana_cost_as_energy_shield_cost_%_r10"
				rawset(set.statMap, esCost, { { name = "ManaCostAsEnergyShieldCost", type = "BASE", flags = 0,
					keywordFlags = 0, source = derange.modSource } })
				table.insert(set.constantStats, { esCost, 100 })
			end
			for k = #(set.stats or { }), 1, -1 do
				if set.stats[k] == "gain_energy_shield_cost_equal_to_intelligence" then
					table.remove(set.stats, k)
				end
			end
		end
		local bite = data.skills.SupportIceBitePlayer
		for _, row in ipairs((bite and bite.statSets and bite.statSets[1] or { }).constantStats or { }) do
			if row[1] == "support_ice_bite_base_buff_duration" then
				row[2] = 6000
			end
		end
		-- (GEMR30; MECHR26 rows 384 / 419) two 1.0 support stats PoB maps nowhere (checked: the 1.0 overlay's
		-- SkillStatMap.lua and vendor src: no key, no "acrimony" / "support_decay_" anywhere; git grep over gem-10, mech-r1,
		-- parse-3, items-17, roles-1, fixup-2, pbexport-8, main: no reader): Acrimony (sup_int.lua SupportAcrimonyPlayer,
		-- support_acrimony_damage_over_time_+%_final 20: "Non-Ailment damage over time from Supported Skills deals more
		-- damage", an UNDERCOUNT) and Decay (SupportDecayPlayer, support_decay_damage_+%_final -25: "causing the Skill to
		-- apply more Decay but deal less damage", an OVERCOUNT of the supported skill's damage). Acrimony's MORE is PoB's Dot
		-- MORE with a counter MORE on Dot + Ailment taking it back out of the skill's ailments (a mod can't say "not an
		-- ailment": 1.2 x 1/1.2 = 1). Decay's "less damage" is all the skill's damage. Mapped only where nothing maps it yet
		-- and the set carries it. Decay's other stat (support_decay_decay_inflicted_+%_final 100, more Decay inflicted) feeds
		-- Decay-consuming skills: not read here (the report's FOR item).
		for _, spec in ipairs({ { id = "SupportAcrimonyPlayer", stat = "support_acrimony_damage_over_time_+%_final" },
				{ id = "SupportDecayPlayer", stat = "support_decay_damage_+%_final" } }) do
			local gem = data.skills[spec.id]
			local gset = gem and gem.statSets and gem.statSets[1]
			local value
			for _, row in ipairs(gset and gset.constantStats or { }) do
				if row[1] == spec.stat then
					value = row[2]
				end
			end
			if value and gset.statMap and not gset.statMap[spec.stat] then
				if spec.id == "SupportAcrimonyPlayer" then
					rawset(gset.statMap, spec.stat, {
						{ name = "Damage", type = "MORE", flags = ModFlag.Dot, keywordFlags = 0 },
						{ { name = "Damage", type = "MORE", flags = bit.bor(ModFlag.Dot, ModFlag.Ailment), keywordFlags = 0 },
							value = -100 * value / (100 + value) } })
				else
					rawset(gset.statMap, spec.stat, { { name = "Damage", type = "MORE", flags = 0, keywordFlags = 0 } })
				end
			end
		end
		-- (GEMR30; MECHR26 row 281, an UNDERCOUNT) Chayula's Grasp (other.lua ChayulasGraspPlayer, its Crushing Vacuum set:
		-- active_skill_gain_%_of_damage_as_extra_chaos_per_curse_on_target 30, + 0.25 a quality; "Crushing vacuums deal extra
		-- Chaos damage for every Curse inflicted on targets"): PoB maps it nowhere (checked: the 1.0 overlay's SkillStatMap
		-- and vendor src; no reader on any lane tip by id or by "Chayula's Grasp" + curse). Mapped to PoB's own reading of
		-- "per Curse on target" (ModParser: Multiplier:CurseOnEnemy, CalcPerform: the build's Curses in curse slots, Marks
		-- excluded) on DamageGainAsChaos, in each of its sets that carries the stat or none yet maps it.
		local grasp = data.skills.ChayulasGraspPlayer
		local graspStat = "active_skill_gain_%_of_damage_as_extra_chaos_per_curse_on_target"
		for _, gset in ipairs(grasp and grasp.statSets or { }) do
			if gset.statMap and not gset.statMap[graspStat] then
				rawset(gset.statMap, graspStat, { { name = "DamageGainAsChaos", type = "BASE", flags = 0, keywordFlags = 0,
					{ type = "Multiplier", var = "CurseOnEnemy" } } })
			end
		end
		local inferno = data.skills.SupportIgniteDurationPlayerThree
		if inferno then
			inferno.gemFamily = { "Inferno" }
		end
		-- Eternal Flame I (1.0.0 line 1242; poe2db's 1.0 row the same): "No longer has 25% less Flammability Magnitude. It
		-- now has 75% increased duration of Ignites on Enemies (previously 100%)": ignite_duration_+% 75, and its
		-- support_eternal_flame_chance_to_ignite_+%_final (-25, PoB's EnemyIgniteChance MORE) goes.
		local flame = data.skills.SupportIgniteDurationPlayer
		local rows = (flame and flame.statSets and flame.statSets[1] or { }).constantStats or { }
		for k = #rows, 1, -1 do
			if rows[k][1] == "ignite_duration_+%" then
				rows[k][2] = 75
			elseif rows[k][1] == "support_eternal_flame_chance_to_ignite_+%_final" then
				table.remove(rows, k)
			end
		end
	end
end

-- The Auspex's Mist Raven (MECHB44): PoB's SummonMistRavenPlayer has no minionList, so it scored 0 (an UNDERCOUNT; probe
-- POE2T4643: "the skill summons no minion"). PoB's own "MistRaven" minion is Spiraling Conspiracy's flock ("Raven
-- Conspiracy", MonsterVarieties 2734, Tangmazu's Winged Entropy / Mad Flight), not this raven. Added here from the
-- game's rows (build 26650308; MonsterVarieties from RESEARCH33's read-only export, scratch/research33/gx2):
-- MonsterVarieties 1622 MistRavenCompanion "Mist Raven" (DamageMultiplier 150, AttackSpeed 1000 ms, LifeMultiplier 150,
-- AttackCrit 5%, attack distance 3-9, GrantedEffects 1259 / 1260 only), MonsterTypes 245 (DamageSpread 20, resistances 0).
-- Its skills: MistRavenDriveByAttack (its basic attack, ActiveSkills 40 "melee"; BaseMultiplier 20000 = x3 by PoB's own
-- conversion of monster skills, as GreatHuntPackleaderMinion's 90000 = x10; is_area_damage; 70% Physical to Chaos) and
-- MistRavenCommandDiveBomb "Mirror Breaker" (the Command; BaseMultiplier 90000 = x10, Cooldown 12 s, 1 stored use,
-- radius 25, 70% Physical to Chaos). Both use their animation length (action_attack_or_cast_time_uses_animation_length):
-- RESEARCH35 R35-5 / R35-6 (auspex-mist-raven-rate-dive-level.md): the drive-by's animation is 1,500 ms and the dive's
-- 2,666 ms (MEDIUM), not the monster's 1.0 s. The monster's 1.0 s still sets the hit's base damage (CalcActiveSkill
-- 983-988: damage x attackTime), so the rate alone is slowed, by each skill's attackSpeedMultiplier (CalcOffence 2874:
-- AttackRate x (1 + m / 100)): 1 / 1.5 and 1 / 2.666 of the monster's. PoB's minion path gives the drive-by's DPS (its
-- first skill); Mirror Breaker's press is MECH-B's model (models.mist_raven_model) through bridge.minionSkillHit.
do
	if data.skills.SummonMistRavenPlayer and not data.skills.MistRavenDriveByAttack then
		local function ravenSkill(id, name, mult, extra, types, levelExtra)
			local level = { baseMultiplier = mult, levelRequirement = 0, }
			for k, v in pairs(levelExtra or { }) do level[k] = v end
			local skill = {
				name = name,
				hidden = true,
				description = "The Mist Raven's " .. name .. ".",
				skillTypes = types,
				castTime = 1,
				qualityStats = { },
				altQualityStats = { },
				levels = { [1] = level, },
				statSets = {
					[1] = {
						label = name,
						incrementalEffectiveness = 0.054999999701977,
						statDescriptionScope = "skill_stat_descriptions",
						baseFlags = { attack = true, melee = true, area = true, },
						constantStats = extra,
						stats = { "is_area_damage", "action_attack_or_cast_time_uses_animation_length", },
						levels = { [1] = { actorLevel = 1, }, },
					},
				},
			}
			-- as Data.lua 916-955 sets up every skill it loads (no mods to source)
			skill.id = id
			skill.modSource = "Skill:" .. id
			for _, statSet in pairs(tableConcat({ skill }, skill.statSets)) do
				statSet.statMap = statSet.statMap or { }
				setmetatable(statSet.statMap, data.skillStatMapMeta)
				statSet.statMap._grantedEffect = skill
			end
			data.skills[id] = skill
		end
		ravenSkill("MistRavenDriveByAttack", "Drive-by Attack", 3,
			{ { "attack_maximum_action_distance_+", 50 }, { "active_skill_base_physical_damage_%_to_convert_to_chaos", 70 }, },
			{ [SkillType.Attack] = true, [SkillType.Melee] = true, [SkillType.Area] = true, [SkillType.Damage] = true,
				[SkillType.Physical] = true, [SkillType.Chaos] = true, },
			{ attackSpeedMultiplier = (1 / 1.5 - 1) * 100, })  -- (R35-5: a 1,500 ms animation)
		ravenSkill("MistRavenCommandDiveBomb", "Mirror Breaker", 10,
			{ { "attack_maximum_action_distance_+", 120 }, { "active_skill_base_area_of_effect_radius", 25 },
				{ "active_skill_base_physical_damage_%_to_convert_to_chaos", 70 }, },
			{ [SkillType.Attack] = true, [SkillType.Area] = true, [SkillType.Damage] = true, [SkillType.Cooldown] = true,
				[SkillType.Physical] = true, [SkillType.Chaos] = true, },
			{ cooldown = 12, storedUses = 1, attackSpeedMultiplier = (1 / 2.666 - 1) * 100, })  -- (R35-6: 2,666 ms)
		data.minions.MistRavenCompanion = {
			name = "Mist Raven",
			monsterTags = { "ranged", },
			life = 1.5,
			fireResist = 0, coldResist = 0, lightningResist = 0, chaosResist = 0,
			companionFireResist = 0, companionColdResist = 0, companionLightningResist = 0, companionChaosResist = 0,
			damage = 1.5,
			damageSpread = 0.2,
			attackTime = 1,
			attackRange = 9,
			accuracy = 1,
			critChance = 5,
			baseMovementSpeed = 36,
			spectreReservation = 50,
			companionReservation = 30,
			spawnLocation = { },
			skillList = { "MistRavenDriveByAttack", "MistRavenCommandDiveBomb", },
			modList = { },
		}
		data.skills.SummonMistRavenPlayer.minionList = { "MistRavenCompanion", }
	end
end

-- Concussive Runes' Runic Shockwave (MECHB79, an UNDERCOUNT: 0 before). PoB's gem "Concussive Runes"
-- (SkillGemConcussiveRunesSupport) names additionalGrantedEffectId1 = "ConcussiveRunesPlayer", but PoB has no such skill,
-- so Data.lua 1001-1027 adds nothing and the shockwave was never made (checked: no ConcussiveRunesPlayer in PoB's
-- Data/Skills). The game (build 26650308): SupportConcussiveRunesPlayer "Supports Attacks, causing a Runic Shockwave to
-- erupt under enemies they Heavy Stun. The Shockwave costs Runic Ward, and will not Trigger if you do not have enough
-- Runic Ward." (PoB's description, the gem's); GrantedEffects 533 ConcussiveRunesPlayer (ActiveSkills 1109
-- concussive_runes: Attack, Slam, Triggerable, Triggered, InbuiltTrigger, SkillGrantedBySupport, Area, Melee; CostTypes
-- Ward); GrantedEffectStatSets 672: is_area_damage, base_skill_show_average_damage_instead_of_dps,
-- active_skill_base_area_of_effect_radius 20, triggered_by_pummel_support_% 100,
-- active_skill_hit_damage_stun_multiplier_+%_final -100 (its own hits build no Stun); 40 levels (GrantedEffectsPerLevel
-- CostAmounts 7 Ward at level 1 to 117 at 40; GrantedEffectStatSetsPerLevel BaseMultiplier 3000 -> 225300, read as
-- PoB reads them: 1 + n / 10000, the same table as PoB's Smash to Smithereens, 1.30 to 5.31 at level 20). Defined here
-- from those rows (generated by scratch/mechb79/gen_concussive.py); it takes the supported skill's level through
-- installGrantedLevel (MECHB16). How often it erupts is MECH-B's model (models.concussive_runes_model: the boss's Heavy
-- Stuns that group's hits land, held to the Runic Ward by Assumptions.ward_paid): named "Runic Shockwave" (the support's
-- own words) so its name-keyed lines never reach the support gem "Concussive Runes".
do
	local gem = data.gems and data.gems["Metadata/Items/Gems/SkillGemConcussiveRunesSupport"]
	if data.skills.SupportConcussiveRunesPlayer and not data.skills.ConcussiveRunesPlayer and gem then
		local levels, setLevels = { }, { }
		for level, row in ipairs({
			{ 1.3, 7, 1 },
			{ 1.43, 8, 3.452 },
			{ 1.58, 9, 6.767 },
			{ 1.73, 10, 10.308 },
			{ 1.89, 11, 14.075 },
			{ 2.04, 12, 18.068 },
			{ 2.21, 13, 22.287 },
			{ 2.36, 15, 26.732 },
			{ 2.51, 16, 31.403 },
			{ 2.67, 18, 36.3 },
			{ 2.84, 19, 41.423 },
			{ 3.03, 21, 46.772 },
			{ 3.24, 23, 52.347 },
			{ 3.46, 24, 58.148 },
			{ 3.7, 26, 64.175 },
			{ 3.97, 28, 70.428 },
			{ 4.26, 31, 76.907 },
			{ 4.58, 33, 83.612 },
			{ 4.93, 35, 90.543 },
			{ 5.31, 37, 97.7 },
			{ 5.72, 40, 105.083 },
			{ 6.16, 43, 112.692 },
			{ 6.64, 45, 120.527 },
			{ 7.15, 48, 128.588 },
			{ 7.7, 51, 136.875 },
			{ 8.3, 54, 145.388 },
			{ 8.94, 58, 154.127 },
			{ 9.63, 61, 163.092 },
			{ 10.37, 65, 172.283 },
			{ 11.17, 69, 181.7 },
			{ 12.04, 73, 191.343 },
			{ 12.97, 77, 201.212 },
			{ 13.97, 81, 211.307 },
			{ 15.05, 85, 221.628 },
			{ 16.21, 90, 232.175 },
			{ 17.47, 95, 242.948 },
			{ 18.82, 100, 253.947 },
			{ 20.27, 105, 265.172 },
			{ 21.84, 111, 276.623 },
			{ 23.53, 117, 288.3 },
		}) do
			levels[level] = { baseMultiplier = row[1], levelRequirement = 0, cost = { Ward = row[2], }, }
			setLevels[level] = { actorLevel = row[3], }
		end
		local skill = {
			name = "Runic Shockwave",
			hidden = true,
			fromSupport = true,
			color = 4,
			description = "A Runic Shockwave erupts under an enemy a Concussive Runes-supported Attack Heavy Stuns.",
			skillTypes = { [SkillType.Attack] = true, [SkillType.Slam] = true, [SkillType.Triggerable] = true,
				[SkillType.Triggered] = true, [SkillType.InbuiltTrigger] = true, [SkillType.SkillGrantedBySupport] = true,
				[SkillType.Area] = true, [SkillType.Melee] = true, },
			castTime = 1,
			qualityStats = { },
			altQualityStats = { },
			levels = levels,
			statSets = {
				[1] = {
					label = "Runic Shockwave",
					incrementalEffectiveness = 0.054999999701977,
					statDescriptionScope = "skill_stat_descriptions",
					baseFlags = { attack = true, area = true, melee = true, },
					constantStats = {
						{ "active_skill_base_area_of_effect_radius", 20 },
						{ "active_skill_hit_damage_stun_multiplier_+%_final", -100 },
					},
					stats = { "is_area_damage", "base_skill_show_average_damage_instead_of_dps", },
					levels = setLevels,
				},
			},
		}
		-- as Data.lua 916-955 sets up every skill it loads (no mods to source)
		skill.id = "ConcussiveRunesPlayer"
		skill.modSource = "Skill:ConcussiveRunesPlayer"
		for _, statSet in pairs(tableConcat({ skill }, skill.statSets)) do
			statSet.statMap = statSet.statMap or { }
			setmetatable(statSet.statMap, data.skillStatMapMeta)
			statSet.statMap._grantedEffect = skill
		end
		data.skills.ConcussiveRunesPlayer = skill
		-- as Data.lua 1026-1027 would have added it
		gem.grantedEffectList = gem.grantedEffectList or { gem.grantedEffect }
		table.insert(gem.grantedEffectList, skill)
		gem.additionalGrantedEffects = gem.additionalGrantedEffects or { }
		table.insert(gem.additionalGrantedEffects, skill)
	end
end

local DEFAULT_FIELDS = {
	"FullDPS", "CombinedDPS", "TotalDPS", "TotalDotDPS", "Life", "EnergyShield", "Mana",
	"TotalEHP", "Armour", "Evasion", "FireResist", "ColdResist", "LightningResist", "ChaosResist",
	"Spirit", "SpiritUnreserved", "Str", "Dex", "Int", "ReqStr", "ReqDex", "ReqInt",
}

-- Non-finite numbers aren't valid JSON; report them as strings
local function jsonNumber(value)
	if value ~= value then
		return "nan"
	elseif value == math.huge then
		return "inf"
	elseif value == -math.huge then
		return "-inf"
	end
	return value
end

-- (MECH86; the manager 22:55 from GEM19, an UNDERCOUNT of Shock in every build with chance to Shock) PoB never writes
-- ShockChancePerHit: it writes <ailment>ChancePerHit only in calcDamagingAilmentOutputs, for Bleed, Poison and Ignite
-- (CalcOffence 5226), and output.ShockChance only in calcAilmentDamage, which Shock never runs (5111-5118); Shock's
-- chances are ShockChanceOnHit / ShockChanceOnCrit (5613-5633, per hand for an attack). So every reader got 0. Built
-- here as PoB builds the others' per-hit chance (5226): OnHit x (1 - crit) + OnCrit x crit, a dual-wield attack's two
-- hands averaged (PoB's combineStat "AVERAGE" for ShockChance, 5956).
-- (MECH110; COV58's offense row 37) Esh's Prowess, lightning_damage_roll_always_min_or_max: "Supported Skills only roll
-- the minimum or maximum Damage value for Lightning Damage" (gem_stat_descriptions, 26650308). PoB's Shock chance is its
-- formula at the AVERAGE hit, capped at 100% (CalcOffence 5617-5628: (hit / threshold x ShockChanceMultiplier + base) x
-- (1 + inc) x more), so where the maximum roll's chance would pass 100% the two rolls' mean chance is lower than PoB's
-- (the cap wastes the maximum's excess; the minimum keeps its low chance); below the cap the formula is linear and the
-- mean is PoB's. For a skill whose effects carry the stat (`skill`, its active effect or a support), each hit's chance is
-- the mean of that formula at the Lightning minimum and maximum (PoB's own ShockLightningMin / Max, its buildup "more"
-- in them; a crit's from LightningStoredCritMin / Max times the same factor), the other damage types that Shock at their
-- average, each capped at 100%: equal odds of the two rolls (MECH111: HIGH, KeywordPopups
-- BooleanDamageRoll "with a 50% chance for each", RESEARCH61 R61-12; 75% maximum when Lucky). A zero chance stays zero (PoB's Cannot Shock, crit-only mode). `enemyDB` the enemy's mods (its
-- SelfShockChance terms, as CalcOffence). Electrocute's buildup is linear in the hit (CalcOffence 5571-5577): unchanged.
-- (MECH111; the manager's 16:25 approval of MECH110's candidate, an OVERCOUNT) The same holds for EVERY skill's ordinary
-- roll: a hit rolls between its minimum and maximum, so where the top of the range would pass 100% the mean of the
-- capped chance is below PoB's chance at the average hit (E[min(100, a x D + b)] < min(100, a x E[D] + b)). Each hit's
-- chance is now that mean over the hit's roll (a closed form for one rolling type: the linear part's mean up to the
-- 100% point, 100 past it), a crit's over its own range (PoB's <Type>StoredCritMin / Max x the type's Shock buildup
-- factor). Each type that Shocks rolls apart ("Each Damage Type has its damage value rolled separately", KeywordPopups
-- BooleanDamageRoll, RESEARCH61 R61-12; PoB sums them into one range): the widest in closed form, the others as points
-- (Esh's Prowess's two rolls; an even roll at 16 midpoints; past two such, the rest summed into the closed-form range,
-- the lower reading). (MECH111, item 5) Lucky damage ("the better of two rolls", PoB's LuckyHits / <Type>LuckyHitsChance
-- / LightningNoCritLucky / CritLucky / ElementalLuckHits, as its damage pass reads them, CalcOffence 4259-4266) weights
-- the roll toward the top: PoB's own Shock chance never reads it (its hitAvg is (min + max) / 2, an UNDERCOUNT below
-- the cap for a Lucky build); Esh's maximum then 75%. Below the cap and with no Lucky, nothing moves (the mean of a
-- linear chance is the chance at the mean). A guard keeps PoB's own number wherever the ranges don't give back PoB's
-- chance at the average (an override of the hit damage, "Ailments are never from Critical Hits").
-- (MECH112; the manager's approval of MECH111's candidate, an OVERCOUNT past the cap) Ignite's chance is built the same
-- way (CalcOffence 5614-5633: a hit's Flammability, (hit / threshold x IgniteChanceMultiplier 20 + base) x (1 + inc) x
-- more at the AVERAGE hit, capped at 100%), so `ailment` "Ignite" gives the same mean over the roll from PoB's Ignite<Type>
-- Min / Max (calcMinMaxUnmitigatedAilmentSourceDamage). `roll` (a table): the hit's spread is also appended to it as
-- { uncapped chance %, weight } points (crits at the crit chance, the two hands at half each), for a reader that adds
-- live Flammability before the cap (conditions.ignite_roll_chance: E[min(100, X + live)] < min(100, E[min(100, X)] + live)).
local function ailmentChancePerHit(output, skill, enemyDB, ailment, roll)
	ailment = ailment or "Shock"
	local esh = false
	for _, effect in ipairs(skill and skill.effectList or { }) do
		for _, set in ipairs(effect.grantedEffect and effect.grantedEffect.statSets or { }) do
			for _, name in ipairs(set.stats or { }) do
				esh = esh or name == "lightning_damage_roll_always_min_or_max"
			end
		end
	end
	local function of(out, weight)
		if type(out) ~= "table" or type(out[ailment .. "ChanceOnHit"]) ~= "number" then
			return nil
		end
		local crit = (out.CritChance or 0) / 100
		local onHit, onCrit = out[ailment .. "ChanceOnHit"], out[ailment .. "ChanceOnCrit"] or 0
		local hitPts, critPts = { { onHit, 1 } }, { { onCrit, 1 } }  -- (MECH112: the roll's points, PoB's own by default)
		local threshold = out.EnemyAilmentThreshold or output.EnemyAilmentThreshold or 0
		if threshold > 0 and (onHit > 0 or onCrit > 0) and skill and skill.skillModList then
			local mods, cfg = skill.skillModList, skill.skillCfg
			local base = mods:Sum("BASE", cfg, "Enemy" .. ailment .. "Chance", "AilmentChance")
				+ (enemyDB and enemyDB:Sum("BASE", nil, "Self" .. ailment .. "Chance") or 0)
			local inc = mods:Sum("INC", cfg, "Enemy" .. ailment .. "Chance", "AilmentChance")
				+ (enemyDB and enemyDB:Sum("INC", nil, "Self" .. ailment .. "Chance") or 0)
			local more = mods:More(cfg, "Enemy" .. ailment .. "Chance", "AilmentChance")
				* (enemyDB and enemyDB:More(nil, "Self" .. ailment .. "Chance") or 1)
			local mult = data.gameConstants[ailment .. "ChanceMultiplier"] or (ailment == "Ignite" and 20 or 25)
			-- PoB's chance is slope x damage + offset, capped at 100 (CalcOffence 5617-5628)
			local slope, offset = mult / threshold * (1 + inc / 100) * more, base * (1 + inc / 100) * more
			local function chance(damage)
				return math.min(100, math.max(0, slope * damage + offset))
			end
			-- (MECH111) the mean of the capped chance for a hit rolled between lo and hi: evenly (the linear part's mean
			-- up to where the chance reaches 100%, 100 past it, 0 below where it is 0), or with chance p Lucky (the
			-- better of two rolls: density 2 (x - lo) / w^2), the two mixed
			local function mean(lo, hi, p)
				if hi <= lo or slope <= 0 then
					return chance((lo + hi) / 2)
				end
				local w = hi - lo
				local zero, full = -offset / slope, (100 - offset) / slope
				local a, b = math.max(lo, zero), math.min(hi, full)
				local top = math.max(lo, full)
				local even = b > a and (slope * (b * b - a * a) / 2 + offset * (b - a)) or 0
				local lucky = 0
				if b > a then
					local function f(x)
						return slope * (x * x * x / 3 - lo * x * x / 2) + offset * (x * x / 2 - lo * x)
					end
					lucky = 2 * (f(b) - f(a)) / (w * w)
				end
				if hi > top then
					even = even + 100 * (hi - top)
					lucky = lucky + 100 * (1 - ((top - lo) / w) ^ 2)
				end
				return (1 - (p or 0)) * even / w + (p or 0) * lucky
			end
			-- each type's chance to roll Lucky, as PoB's damage pass reads it (CalcOffence 4259-4266). (MECH113, RESEARCH64
			-- R64-5, correcting d9fc7df8's "no Lightning-only Lucky stat": the game's Lucky stats hold "extra_damage_roll",
			-- not "luck") <Type>LuckyHitsChance / LuckyHitsChance carry chance_for_extra_damage_roll_with_lightning_damage_%
			-- (the Lightning Rod notable 30%, an anoint; Heart of the Well's prefix 15-25%; Lightning Arrow's and Gathering
			-- Storm's alternate quality, 1500 permille a point: 1.5% a point, the reading UNVERIFIED per R64-5) and
			-- chance_for_extra_damage_roll_% (The Spring Hare notable 20%, all hit damage, an anoint) through PoB's
			-- SkillStatMap 797-802 and ModCache lines (checked: every 26650308 table's stat columns for Stats ids holding
			-- extra_damage_roll / luck: the other dealt-Lucky rows are Defy / the hand wrap while Surrounded, the Heavy
			-- Stunned / Low Life notables, spell crits' Lucky uniques, a Soul Core's Thorns; the rest are damage TAKEN,
			-- monsters' or have no carrier; second source RESEARCH64 R64-5, poe2db agreeing on Heart of the Well). Probe
			-- (POE2T8989, Lightning Rod anointed): b01's Shock 32.77% -> 35.09% a hit, b14 76.18 -> 77.31, b16 94.71 ->
			-- 94.99; b05 unchanged (already Lucky: Defy II).
			local function luck(kind, crits)
				if mods:Flag(cfg, "LuckyHits") or (not crits and kind == "Lightning" and mods:Flag(cfg, "LightningNoCritLucky"))
					or (crits and mods:Flag(cfg, "CritLucky"))
					or ((kind == "Lightning" or kind == "Cold" or kind == "Fire") and mods:Flag(cfg, "ElementalLuckHits")) then
					return 1
				end
				return math.min(mods:Sum("BASE", cfg, kind .. "LuckyHitsChance", "LuckyHitsChance"), 100) / 100
			end
			-- the types that Shock (PoB's ShockXMin / Max; a crit's from XStoredCritMin / Max x the type's Shock buildup
			-- factor), each rolled apart: "Each Damage Type has its damage value rolled separately" (KeywordPopups
			-- BooleanDamageRoll; RESEARCH61 R61-12). Esh's Prowess's Lightning rolls its minimum or maximum, the maximum
			-- at 50% (HIGH: the keyword's "with a 50% chance for each"), 75% when Lucky ("picking the maximum if either
			-- roll had that result"); no source makes damage dealt Unlucky (checked: every Stats id holding "luck" or
			-- "extra_damage_roll", 26650308, through every table's stat columns: a negative base_extra_damage_rolls ("Damage
			-- with Hits is Unlucky") has no Mods row and only monster skills' stat sets; the other Unlucky lines are damage /
			-- crits TAKEN; MECH113 widened MECH111's "luck" search after R64-5).
			local function over(pob, crits, pts)
				local fixed, varying, avg = 0, { }, 0
				for _, kind in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
					local lo, hi = out[ailment .. kind .. "Min"] or 0, out[ailment .. kind .. "Max"] or 0
					if crits then
						local storedLo, storedHi = out[kind .. "StoredHitMin"] or 0, out[kind .. "StoredHitMax"] or 0
						local k = storedHi > 0 and hi / storedHi or (storedLo > 0 and lo / storedLo or 1)
						lo, hi = (out[kind .. "StoredCritMin"] or 0) * k, (out[kind .. "StoredCritMax"] or 0) * k
					end
					avg = avg + (lo + hi) / 2
					if hi > lo then
						varying[#varying + 1] = { lo = lo, hi = hi, p = luck(kind, crits), two = esh and kind == "Lightning" }
					else
						fixed = fixed + lo
					end
				end
				-- a guard: PoB's own chance at the average hit must come back from these ranges, else PoB's is kept (an
				-- override of the hit damage, "Ailments are never from Critical Hits": what this doesn't read)
				if math.abs(chance(avg) - pob) > 1e-6 * math.max(1, pob) then
					return pob
				end
				-- the widest even roll in closed form; the others as points: Esh's two, an even roll at 16 midpoints
				-- (Lucky weighting them), past two such types the rest summed into the closed-form range (the lower
				-- reading: a wider spread loses more past the cap)
				local exact
				for _, v in ipairs(varying) do
					if not v.two and (not exact or v.hi - v.lo > exact.hi - exact.lo) then
						exact = v
					end
				end
				local points, discrete = { { fixed, 1 } }, 0
				for _, v in ipairs(varying) do
					if v ~= exact then
						local new = { }
						if v.two then
							local q = 0.5 + 0.25 * v.p
							for _, pt in ipairs(points) do
								new[#new + 1] = { pt[1] + v.lo, pt[2] * (1 - q) }
								new[#new + 1] = { pt[1] + v.hi, pt[2] * q }
							end
						elseif discrete >= 2 then
							exact = { lo = exact.lo + v.lo, hi = exact.hi + v.hi, p = math.min(exact.p, v.p) }
							new = points
						else
							discrete = discrete + 1
							for _, pt in ipairs(points) do
								for i = 1, 16 do
									local u = (i - 0.5) / 16
									new[#new + 1] = { pt[1] + v.lo + u * (v.hi - v.lo), pt[2] * ((1 - v.p) + v.p * 2 * u) / 16 }
								end
							end
						end
						points = new
					end
				end
				local total = 0
				for _, pt in ipairs(points) do
					total = total + pt[2] * (exact and mean(exact.lo + pt[1], exact.hi + pt[1], exact.p) or chance(pt[1]))
				end
				if pts then
					-- (MECH112) the spread as points of the UNCAPPED chance: the closed-form range at 16 midpoints too
					-- (Lucky weighting them, as above)
					for i = #pts, 1, -1 do
						pts[i] = nil
					end
					for _, pt in ipairs(points) do
						if exact then
							for i = 1, 16 do
								local u = (i - 0.5) / 16
								pts[#pts + 1] = { math.max(0, slope * (pt[1] + exact.lo + u * (exact.hi - exact.lo)) + offset),
									pt[2] * ((1 - exact.p) + exact.p * 2 * u) / 16 }
							end
						else
							pts[#pts + 1] = { math.max(0, slope * pt[1] + offset), pt[2] }
						end
					end
				end
				return total
			end
			if onHit > 0 then
				onHit = over(onHit, false, roll and hitPts)
			end
			if onCrit > 0 then
				onCrit = over(onCrit, true, roll and critPts)
			end
		end
		if roll then
			for _, pt in ipairs(hitPts) do
				roll[#roll + 1] = { pt[1], pt[2] * (1 - crit) * weight }
			end
			for _, pt in ipairs(critPts) do
				roll[#roll + 1] = { pt[1], pt[2] * crit * weight }
			end
		end
		return onHit * (1 - crit) + onCrit * crit
	end
	local function pick()
		local own = of(output, 1)
		if own then
			return own
		end
		local hand = function(name)
			return type(output) == "table" and type(output[name]) == "table" and output[name] or nil
		end
		local both = hand("MainHand") and hand("OffHand") and hand("MainHand")[ailment .. "ChanceOnHit"] ~= nil
			and hand("OffHand")[ailment .. "ChanceOnHit"] ~= nil
		local main, off = of(hand("MainHand"), both and 0.5 or 1), of(hand("OffHand"), both and 0.5 or 1)
		if main and off then
			return (main + off) / 2
		end
		return main or off
	end
	local value = pick()
	if roll and #roll > 32 then
		-- (MECH112) at most 32 points: sorted, merged into buckets of equal weight (each at its weighted mean)
		table.sort(roll, function(a, b) return a[1] < b[1] end)
		local sum = 0
		for _, pt in ipairs(roll) do
			sum = sum + pt[2]
		end
		local merged, acc, w, x = { }, 0, 0, 0
		for i, pt in ipairs(roll) do
			acc, w, x = acc + pt[2], w + pt[2], x + pt[1] * pt[2]
			if (sum > 0 and acc >= sum * (#merged + 1) / 32 - 1e-12) or i == #roll then
				if w > 0 then
					merged[#merged + 1] = { x / w, w }
				end
				w, x = 0, 0
			end
		end
		for i = #roll, 1, -1 do
			roll[i] = nil
		end
		for i, pt in ipairs(merged) do
			roll[i] = pt
		end
	end
	return value
end

-- (MECH95, RESEARCH36 R36-18; models.bloodhound_fill) The main skill's own multiplier on its Hits' Heavy Stun buildup,
-- as CalcOffence 5573-5575 build it: (1 + INC EnemyHeavyStunBuildup / EnemyImmobilisationBuildup) x their skill-side
-- MORE (the build's "increased Stun Buildup" lines, Melee's 50% more from CalcSetup 999). The boss-side terms (its
-- threshold, Daze's HeavyStunBuildup on the enemy) aren't in it. Bloodhound's Mark's buildup from Blood Loss isn't a
-- Hit, so the models take this out of the bar per damage they read from HeavyStunBuildupAvg. Read from the main
-- skill's mod list as "Flag:" fields are (a what-if reads the committed build's, as those do).
local function heavyStunHitMult()
	local env = build.calcsTab and build.calcsTab.mainEnv
	local skill = env and env.player and env.player.mainSkill
	if not (skill and skill.skillModList) then
		return nil
	end
	local list, cfg = skill.skillModList, skill.skillCfg
	local inc = list:Sum("INC", cfg, "EnemyHeavyStunBuildup", "EnemyImmobilisationBuildup")
	local more = list:More(cfg, "EnemyHeavyStunBuildup", "EnemyImmobilisationBuildup")
	return (1 + inc / 100) * more
end

-- (GEM31, RESEARCH42 R42-28c) PoB's alternate gem quality: the Gemling Legionnaire's Advanced Thaumaturgy ("Gem
-- quality grants socketed skills an additional effect": ModParser's GemlingQuality flag, CalcSetup 1142) makes PoB's own
-- calc add each gem's altQualityStats (CalcActiveSkill 81 / 574 pass env.useAltGemQualityStats). The bridge's stat
-- readers built the stats without it, so a model reading a gem's stats missed them for that ascendancy (Lightning
-- Conduit: +0.2 bolts a quality point, +4 at 20%: an UNDERCOUNT). nil without the flag, so nothing moves for others.
local function altGemQuality()
	local env = build.calcsTab and build.calcsTab.mainEnv
	return env and env.useAltGemQualityStats or nil
end

-- (SEARCH29, MECHC40's item (a)) A build's own LedgerAddedDPS, summed from its output as derivedCalc sums a what-if's
-- (assigned below DERIVED; nil when no added source is set)
local committedAddedDPS
-- (MECHR31; MECH114's Chill chance first) fields PoB writes for an Attack in each hand's pass only (CalcOffence's per-hand
-- ailment chances, not in its combineStat list; checked on real PoB: POE2T32225, top level absent, MainHand set), read
-- here from the hands so a top-level reader of an Attack main doesn't read 0 (an UNDERCOUNT: Arbiter's Ignition,
-- models.hit_events / energy_gain / ignite_self_damage / burning_explode_model, Knockback's readers). A Spell keeps them
-- at the top level, so it reads as before. Switch: POE2_HAND_FIELDS=0 (all but MECH114's Chill chance, as before).
-- (MECHR45, TRAIN187A 19 Dec 11:40 (1): a field of bridge, not a top-level local: LANE_RULES, the 190-local bar)
bridge.HAND_MEAN_FIELDS = { ChillChanceOnHit = true, ChillChanceOnCrit = true, IgniteChanceOnHit = true,
	IgniteChanceOnCrit = true, ShockChanceOnHit = true, ShockChanceOnCrit = true, FreezeChanceOnHit = true,
	FreezeChanceOnCrit = true, BleedChanceOnHit = true, BleedChanceOnCrit = true, PoisonChanceOnHit = true,
	PoisonChanceOnCrit = true, KnockbackChanceOnHit = true, KnockbackChanceOnCrit = true,
	-- (an Attack's average hit: every Python reader takes "AverageHit or MainHand.AverageHit"; the hands' mean when both
	-- hit, the main hand's alone otherwise, as before)
	AverageHit = true }
-- (MECHR31) an Attack's <Type>HitAverage / CritAverage too: the hands' mean, the same as models.typed_averages' own hand
-- reading (MECH122), so its top-level path gives the same numbers, and the readers that skip it (models.archon_sources'
-- non-elemental check, STORM_FIELDS, conditions' Bleed read) stop reading 0 for an Attack
for _, kind in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
	bridge.HAND_MEAN_FIELDS[kind .. "HitAverage"] = true
	bridge.HAND_MEAN_FIELDS[kind .. "CritAverage"] = true
end
local function pickStats(output, fields)
	-- An object even when empty (dkjson would otherwise encode {} as an array)
	local picked = setmetatable({ }, { __jsontype = "object" })
	for _, field in ipairs(fields or DEFAULT_FIELDS) do
		local value = output
		for part in field:gmatch("[^%.]+") do
			value = type(value) == "table" and value[part] or nil
		end
		if value == nil then
			-- Saved stats join a parent and child stat into one name, e.g. MainHandAccuracy
			local parent, child = field:match("^(MainHand)(.+)$")
			if not parent then
				parent, child = field:match("^(OffHand)(.+)$")
			end
			if parent and type(output[parent]) == "table" then
				value = output[parent][child]
			end
		end
		if value == nil and field == "LedgerAddedDPS" and committedAddedDPS then
			value = committedAddedDPS(output)  -- (SEARCH29: a committed build's added sources from its own output, as a what-if's)
		end
		if value == nil and (field:match("^%u%l+ChanceOnHit$") or field:match("^%u%l+ChanceOnCrit$")
				or (bridge.HAND_MEAN_FIELDS[field] and bridge_env("POE2_HAND_FIELDS") ~= "0")) then
			-- (MECHR31, the per-hand class sweep: POE2T32225's outputAll on a Leap Slam lists 124 fields an Attack keeps in
			-- output.MainHand / OffHand only) the ailment / Knockback chances below, as the Chill chance's MECH114 reading:
			-- the hands' own, their mean when both hands hit (PoB's combineStat AVERAGE for an ailment Chance)
			-- (MECH114, an UNDERCOUNT: b01's Twister read no Chill) PoB writes an attack's Chill chance per hand only
			-- (CalcOffence 5550-5559 run in each hand's pass; its combineStat list holds ChillEffectMod / ChillDuration but
			-- not the chance), so every attack main skill's ChillChanceOnHit read 0 here: the hands' own, their mean when
			-- both hands hit (as ailmentChancePerHit's hands)
			-- (FIXUP3, an UNDERCOUNT on every Attack) the same holds for EVERY <X>ChanceOnHit / OnCrit: each is written in
			-- the hand's pass (CalcOffence 5113-5652: Bleed / Poison / Ignite / Shock / Freeze / Chill; 5523-5527
			-- Knockback; 4985 Impale) and combineStat (2600, its calls 3176-5963) combines only the plain <X>Chance of
			-- Bleed / Poison / Ignite / Shock / Freeze / Impale, never an OnHit / OnCrit field (checked: every combineStat
			-- call in CalcOffence). So the Full Life share's Bleed / Poison (conditions), Sunder's and the knockback
			-- models' KnockbackChanceOnHit read 0 on an Attack.
			local mh = type(output.MainHand) == "table" and output.MainHand[field] or nil
			local oh = type(output.OffHand) == "table" and output.OffHand[field] or nil
			if type(mh) == "number" and type(oh) == "number" then
				value = (mh + oh) / 2
			elseif type(mh) == "number" then
				value = mh
			elseif type(oh) == "number" then
				value = oh
			end
		end
		if value == nil and field == "ShockChancePerHit" then
			local env = build.calcsTab and build.calcsTab.mainEnv  -- (MECH110: the main skill, for Esh's Prowess; a what-if
			-- reads the committed build's skill, as the Flag: fields do)
			value = ailmentChancePerHit(output, env and env.player and env.player.mainSkill, env and env.enemy and env.enemy.modDB)
		end
		if value == nil and field == "Minion.UseTime" and type(output.Minion) == "table" then
			-- (MECHB84, for RAMP4; RAMP3's 6c8d6111 gap, probe POE2T4555: Minion.CastRate None, Minion.Time = the cooldown)
			-- the minion's counted skill's own use time in seconds: 1 / PoB's CastRate, its use rate BEFORE the cooldown cap
			-- (CalcOffence 2980-2987; the cap at 3008 lowers Speed only). An attack writes CastRate per hand (that pass's
			-- output): the main hand's, else the off hand's, their mean when both. nil when PoB set no CastRate (a
			-- triggered or time-overridden skill: CalcOffence 2849-2869)
			local m = output.Minion
			local rate = type(m.CastRate) == "number" and m.CastRate or nil
			if not rate then
				local mh = type(m.MainHand) == "table" and type(m.MainHand.CastRate) == "number" and m.MainHand.CastRate or nil
				local oh = type(m.OffHand) == "table" and type(m.OffHand.CastRate) == "number" and m.OffHand.CastRate or nil
				rate = (mh and oh) and (mh + oh) / 2 or mh or oh
			end
			if rate and rate > 0 then
				value = 1 / rate
			end
		end
		if field == "IgniteChancePerHit" and type(value) == "number" or field == "IgniteChanceRoll" then
			-- (MECH112) Ignite's chance as the mean over the hit's roll (ailmentChancePerHit), only where PoB wrote one
			-- (a zero, or no Ignite pass, stays PoB's); IgniteChanceRoll its spread, { { uncapped chance %, weight } }
			local env = build.calcsTab and build.calcsTab.mainEnv
			local roll = field == "IgniteChanceRoll" and { } or nil
			local own = (field == "IgniteChanceRoll" or value > 0) and ailmentChancePerHit(output,
				env and env.player and env.player.mainSkill, env and env.enemy and env.enemy.modDB, "Ignite", roll)
			if roll then
				value = (own and #roll > 0 and type(output.IgniteChancePerHit) == "number" and output.IgniteChancePerHit > 0)
					and roll or nil
			elseif own then
				value = own
			end
		end
		if value == nil and field == "HeavyStunHitMult" then
			value = heavyStunHitMult()  -- (MECH95: Blood Loss isn't a Hit; models.bloodhound_fill)
		end
		if value == nil and field == "ElectrocuteDurationMod" then
			-- (POBAFIX2; POBA4 ranks 151 / 165 / 463, UNDERCOUNT) the main skill's Electrocute length factor, which PoB
			-- never computes (it has a FreezeDurationMod, CalcOffence 5712, and no Electrocute duration at all), so
			-- models.immobilise_duration held Electrocute at a flat 5 s. The game files' KeywordPopups (26650308) make
			-- Electrocute an Ailment, an Elemental Ailment and a Lightning Ailment (Ailments, ElementalAilments,
			-- LightningAilment), so their duration lines lengthen it: PoB's EnemyAilmentDuration and
			-- EnemyElementalAilmentDuration, and "increased Duration of Lightning Ailments" (ModParser 824: Shock + Sap;
			-- EnemySapDuration has no other source, so it reads exactly those lines), plus the boss's own Self lines, as
			-- FreezeDurationMod adds them; x the MORE of the same names (Unending Ailments' final duration). No mod,
			-- passive or soul core in 0.5 carries electrocute_duration_+% / electrocute_duration_ms_+ (checked: every
			-- exported table's stat columns, 26650308), so no Electrocute-only line is missed.
			local env = build.calcsTab and build.calcsTab.mainEnv
			local skill = env and env.player and env.player.mainSkill
			if skill and skill.skillModList then
				local names = { "EnemyAilmentDuration", "EnemyElementalAilmentDuration", "EnemySapDuration",
					"EnemyElectrocuteDuration" }  -- (R10 TREAD2: the 1.0 tree's "increased Electrocution Duration", a raw ledger mod)
				local inc = skill.skillModList:Sum("INC", skill.skillCfg, unpack(names))
					+ (env.enemyDB and env.enemyDB:Sum("INC", nil, "SelfAilmentDuration", "SelfElementalAilmentDuration") or 0)
				value = math.max(0, (1 + inc / 100) * skill.skillModList:More(skill.skillCfg, unpack(names)))
			end
		end
		if value == nil and field == "HeavyStunPerDamage" then
			-- (MECH122; models.bloodhound_fill) the boss's Heavy Stun bar a point of damage brings, % of the bar, from the
			-- boss's side only, as CalcOffence 5569-5574 build it: HeavyStunDamageScale / the boss's Heavy Stun poise
			-- threshold (the level's table x PoiseThreshold / HeavyStunThreshold / EnemyStunThreshold) x the enemy's own
			-- HeavyStunBuildup / ImmobilisationBuildup / StunBuildup (Daze, "reduced Stun Threshold" there). No Hit
			-- modifier: Blood Loss isn't a Hit. Read before from the main skill's hits, so a main skill whose own hits build
			-- no stun (Boneshatter's Initial Strike, -100%) gave the Mark's Blood Loss no buildup at all
			local env = build.calcsTab and build.calcsTab.mainEnv
			local base = env and env.enemyDB and env.enemyLevel and data.monsterPoiseThresholdTable[env.enemyLevel]
			if base then
				local poise = math.floor(base * calcLib.mod(env.enemyDB, nil, "PoiseThreshold", "HeavyStunThreshold",
					"EnemyStunThreshold"))
				if poise > 0 then
					value = data.gameConstants.HeavyStunDamageScale / poise
						* calcLib.mod(env.enemyDB, nil, "HeavyStunBuildup", "ImmobilisationBuildup", "StunBuildup") * 100
				end
			end
		end
		if value == nil and field == "HeavyStunColdShare" then
			-- (MECH122) the Cold share of the hit's Heavy Stun buildup AS POB COUNTED IT: its own per-type
			-- HeavyStun<Type>Max (CalcOffence 5085-5087: each type's hit x its buildup MORE), at the top level (spells) or
			-- summed over the hands (an attack's passes write output.MainHand / OffHand and leave the top level empty).
			-- The game: "Cold hits ... cannot build up Heavy Stun" (KeywordPopups Cold, 26650308), and PoB agrees: every
			-- actor gets ColdCannotHeavyStun (CalcSetup 104, initModDB), so canDoAilment drops Cold and this reads 0. The
			-- readers took Cold's share out AGAIN from <Type>HitAverage (models.stun_uncold), an UNDERCOUNT of Heavy Stun
			-- for every spell mixing Cold in (probes POE2T6865 / 6866: Comet 32%, Frostbolt 43% of its buildup cut
			-- twice); an attack's empty top level spared it. nil where no type builds any (the readers' weighting then)
			local function sources(o)
				local total, cold = 0, 0
				if type(o) == "table" then
					for _, t in ipairs({ "Physical", "Fire", "Cold", "Lightning", "Chaos" }) do
						local v = tonumber(o["HeavyStun" .. t .. "Max"]) or 0
						total = total + v
						if t == "Cold" then
							cold = v
						end
					end
				end
				return total, cold
			end
			local total, cold = sources(output)
			if total <= 0 then
				local mainTotal, mainCold = sources(output.MainHand)
				local offTotal, offCold = sources(output.OffHand)
				total, cold = mainTotal + offTotal, mainCold + offCold
			end
			value = total > 0 and cold / total or nil
		end
		if value == nil and field:match("^Flag:") then
			-- (MECH84) "Flag:<Name>": whether the main skill's mod list holds that PoB flag (models.light_stun_rate reads
			-- Flag:CannotStun, which conditions.cannot_stun_mods sets for "Your Hits cannot Stun enemies")
			local env = build.calcsTab and build.calcsTab.mainEnv
			local skill = env and env.player and env.player.mainSkill
			value = skill and skill.skillModList and skill.skillModList:Flag(skill.skillCfg, field:sub(6)) or false
		end
		if type(value) == "number" and value > 0 and field:match("^%a+BuildupAvg$") then
			-- (MECH120, MECHC74's find via the manager 29 Nov 15:35) PoB writes <ailment>BuildupAvg into globalOutput INSIDE
			-- each hand's pass (CalcOffence 5568-5588), so with two weapons the OFF hand's pass, run last, overwrites the
			-- main hand's: THE USER's Boyfist read its Blight Crack's alone (probe POE2T6827: 0.107 with Blight Crack, 0.013
			-- with a plain mace, 0.030 the main hand alone). Each hand keeps its source damage per type (<ailment><type>Max,
			-- 5087: the hit average x the type's buildup more), so the main hand's buildup is the off hand's x their ratio
			-- (the same skill scale; the crit mix taken as the hands' hits: MEDIUM). Alternating hands: their mean a hit;
			-- a skill hitting with both weapons each use (doubleHitsWhenDualWielding): their SUM, a use (the readers count
			-- Speed, uses a second)
			local ailment = field:match("^(%a+)BuildupAvg$")
			local env = build.calcsTab and build.calcsTab.mainEnv
			local skill = env and env.player and env.player.mainSkill
			local flags = skill and (skill.skillFlags or ((skill.activeEffect or { }).statSet or { }).skillFlags) or { }
			if flags.bothWeaponAttack and type(output.MainHand) == "table" and type(output.OffHand) == "table" then
				local function source(hand)
					local sum = 0
					for _, damageType in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
						sum = sum + (tonumber(hand[ailment .. damageType .. "Max"]) or 0)
					end
					return sum
				end
				local main, off = source(output.MainHand), source(output.OffHand)
				if off > 0 then
					local both = skill.skillData and skill.skillData.doubleHitsWhenDualWielding
					value = value * (main + off) / (both and off or 2 * off)
				end
			end
		end
		if value == nil and field == "DualWieldDoubleHits" then
			-- (MECH120) whether the main skill hits with BOTH weapons each use (PoB's bothWeaponAttack with the skill's
			-- doubleHitsWhenDualWielding, CalcOffence 1287: its second hit is only a "DPS" MORE 100, while its Speed stays
			-- uses a second, 3208): conditions.dual_wield_hits_per_use reads it (a what-if reads the committed build's skill)
			local env = build.calcsTab and build.calcsTab.mainEnv
			local skill = env and env.player and env.player.mainSkill
			-- (current PoB keeps the flags on the stat set, as activeSkills' 7458; activeSkill.skillFlags is v0.23's)
			local flags = skill and (skill.skillFlags or ((skill.activeEffect or { }).statSet or { }).skillFlags) or { }
			value = (flags.bothWeaponAttack and skill.skillData and skill.skillData.doubleHitsWhenDualWielding) and true
				or false
		end
		if value == nil and field:match("^ModSum:") then
			-- (COV49) "ModSum:<TYPE>:<Name>": the COMMITTED build's player modDB total of that mod with no skill config
			-- (unflagged mods only; a what-if's stats still read the committed build here), for checks such as the radius damage transforms moving increases between types
			local modType, name = field:match("^ModSum:(%u+):(.+)$")
			-- (MECHR21) "ModSum:<TYPE>:<Name>:<KeywordFlag>" sums with that keyword flag in the config, so keyword mods
			-- (AilmentMagnitude with KeywordFlag.Bleed, ModParser 795) count too, beside the unflagged ones
			local kwName = name and name:match(":(%a+)$")
			local kwCfg = kwName and KeywordFlag[kwName] and { keywordFlags = KeywordFlag[kwName] } or nil
			if kwCfg then name = name:gsub(":%a+$", "") end
			local env = build.calcsTab and build.calcsTab.mainEnv
			value = modType and env and env.player and env.player.modDB and env.player.modDB:Sum(modType, kwCfg, name) or 0
		end
		if value == nil and (field == "EnemySelfBleedChance:Incision" or field == "EnemySelfBleedChance:Other") then
			-- (POBA2B) the committed build's enemy "chance to be inflicted with Bleeding when Hit" (BASE SelfBleedChance),
			-- split into Incision's stacks (CalcPerform 721, source "Incision", x Multiplier:IncisionStack) and the rest
			-- (Serpent Clan's Vulnerability curse): CalcOffence 5540 adds both to EVERY hitting skill's Bleed chance, so
			-- PoB's BleedChancePerHit already holds the configured stacks' chance (conditions.incision_state takes it off)
			local env = build.calcsTab and build.calcsTab.mainEnv
			local enemyMods = env and env.enemy and env.enemy.modDB
			value = 0
			for _, row in ipairs(enemyMods and enemyMods:Tabulate("BASE", nil, "SelfBleedChance") or { }) do
				if (row.mod.source == "Incision") == (field == "EnemySelfBleedChance:Incision") then
					value = value + (row.value or 0)
				end
			end
		end
		if value == nil and (field == "NotPoisoned:Magnitude" or field == "NotPoisoned:Chance") then
			-- (POBA2B, A67-76) what the committed build's player modDB applies from mods gated "not Poisoned"
			-- (MultiplierThreshold enemy PoisonStacks, upper: ModParser 2159-2160): Poison AilmentMagnitude INC or
			-- PoisonChance BASE, from items, passives and Plague Bearer's alternate-quality buff alike, at the values PoB
			-- uses (gem quality from the tree included); pob_audit2.not_poisoned_lines takes them off for the Poisoned share
			local env = build.calcsTab and build.calcsTab.mainEnv
			local playerMods = env and env.player and env.player.modDB
			local magnitude = field == "NotPoisoned:Magnitude"
			value = 0
			for _, row in ipairs(playerMods and playerMods:Tabulate(magnitude and "INC" or "BASE",
					magnitude and { keywordFlags = KeywordFlag.Poison } or nil,
					magnitude and "AilmentMagnitude" or "PoisonChance") or { }) do
				for _, tag in ipairs(row.mod) do
					if tag.type == "MultiplierThreshold" and tag.var == "PoisonStacks" and tag.actor == "enemy" and tag.upper then
						value = value + (row.value or 0)
						break
					end
				end
			end
		end
		if type(value) == "number" then
			picked[field] = jsonNumber(value)
		elseif type(value) == "string" or type(value) == "boolean" then
			picked[field] = value
		elseif type(value) == "table" and field == "IgniteChanceRoll" then
			local pts = { }
			for i, pt in ipairs(value) do
				pts[i] = { jsonNumber(pt[1]), jsonNumber(pt[2]) }
			end
			picked[field] = pts
		elseif type(value) == "table" and field == "SkillDPS" then
			-- Full DPS broken down by skill (and best ailment, with the skill it came from)
			local skills = { }
			for _, entry in ipairs(value) do
				-- (MECHB62) Skyfall's Comet-Spawn under its own name (installSkyfallMinion): PoB names a skill's minion entry
				-- and its own hit's entry alike (Calcs.lua calcFullDPS), and the count model (models.skyfall_minion_model)
				-- already holds Skyfall's casts, so a press scale on "Skyfall" (models.press_model) must miss the minions
				local name = entry.name
				if type(entry.skillPart) == "string" and entry.skillPart:find("^Verisium Comet%-Spawn: ") then
					name = "Verisium Comet-Spawn"
				end
				skills[#skills + 1] = { name = name, dps = jsonNumber(entry.dps or 0), count = entry.count or 1,
					source = entry.source ~= "" and entry.source or nil }
				if name == "" then  -- (FIXUP2 row 3, F41) an unnamed skill's entry: a label to show (bridge.skillLabel)
					local labels, seen = { }, { }
					local env = build.calcsTab.mainEnv
					for _, skill in ipairs(env and env.player and env.player.activeSkillList or { }) do
						local group = skill.socketGroup
						local effect = skill.activeEffect and skill.activeEffect.grantedEffect
						if effect and effect.name == "" and not effect.support and (not group or group.includeInFullDPS) then
							local label = bridge.skillLabel(skill)
							if label and not seen[label] then
								seen[label] = true
								labels[#labels + 1] = label
							end
						end
					end
					skills[#skills].label = #labels > 0 and table.concat(labels, " / ") or nil
				end
			end
			picked[field] = skills
		elseif type(value) == "table" and field:match("WarningList$") then
			-- e.g. LifeCostWarningList: skills whose cost the pool can't pay; report how many
			local count = 0
			for _ in pairs(value) do
				count = count + 1
			end
			picked[field] = count
		end
	end
	for _, field in ipairs(fields or { }) do
		if type(field) == "string" and (field:match("^%a+TakenHit$") or field == "EvadeChance") then
			bridge.shiftFields(output, picked)  -- (MECHD33: the moved damage's source types, boss_hits.taken_weights)
			break
		end
	end
	if fields and output.LedgerNoHit == 1 then
		picked.LedgerNoHit = 1  -- (R10 MECH148: every reading of a main skill that doesn't Hit carries it, bridge.setNoHitDamage)
	end
	if fields and output.LedgerSpreadHits then
		picked.LedgerSpreadHits = output.LedgerSpreadHits  -- (MECHR65: models.SPREAD_KEY's note, bridge.setSpreadHits)
		picked.LedgerSpreadLife = output.LedgerSpreadLife
	end
	return picked
end

-- PoB v0.23 and earlier pass constructor arguments through new(); current PoB forbids that and
-- expects new("Item"):Item(raw). Supporting both lets the release serve as a cross-check.
-- (PARSE2) `where` given (equip, itemDeltas): an item whose base PoB's loaded data doesn't hold is an error, not an
-- item. PoB parses it with item.base nil, builds no mod list for it, and Item:GetModList then fails inside the
-- recalculation (Classes/Item.lua 2253, "attempt to index field 'slotModList' (a nil value)": probe POE2T24324).
-- That failure happens in PoB's OnFrame, which Launch.lua 113 catches into promptMsg, so before this the numbers
-- silently stayed as they were before the equip (PARSE1 POE2T24316 / 24322 / 24323: no assumption line moved them).
local function makeItem(raw, where)
	local ok, item = pcall(new, "Item", raw)
	if not (ok and item) then
		item = new("Item"):Item(raw)
	end
	if where and item and not item.base then
		local lines = { }
		for line in tostring(raw):gmatch("[^\r\n]+") do
			line = line:match("^%s*(.-)%s*$")
			if line ~= "" then
				lines[#lines + 1] = line
			end
		end
		local at = 1
		for i, line in ipairs(lines) do
			if line:match("^Rarity:") then
				at = i
				break
			end
		end
		local rarity = (lines[at] or ""):match("^Rarity:%s*(%a+)") or ""
		local named = rarity:upper() == "RARE" or rarity:upper() == "UNIQUE"
		local base = lines[at + (named and 2 or 1)] or "?"
		-- (level 0: no bridge.lua position, so loadXml can show the message as it is)
		error(string.format("%s: unknown base '%s' (item '%s'): PoB's loaded data has no such base", where, base,
			named and (lines[at + 1] or "?") or base), 0)
	end
	return item
end

local function nodeById(id)
	local node = build.spec.nodes[tonumber(id)]
	if not node then
		error("unknown passive node " .. tostring(id))
	end
	return node
end

-- Unallocated attribute nodes carry no stats until an attribute is chosen. Allocation picks one
-- (PoB's AllocNode defaults to option 1, Strength), so what-if questions must use the same
-- choice or they undercount every path through attribute nodes. Copies are cached per tree.
local switchedAttributeNodes = setmetatable({ }, { __mode = "k" })

-- Pathfinder's Traveller's Wisdom: "Attribute Passive Skills can instead grant ..." (PoB ignores
-- it). Options 4-6 are those choices. The node keeps Strength's name, so PoB saves it as a
-- Strength node; exportXml/loadXml carry the real choice. Its stats count only while Traveller's
-- Wisdom is allocated (the ledger's flag:TravellersWisdom on that notable).
local TRAVELLER = {
	[4] = "5% increased Damage",
	[5] = "5% increased Armour, Evasion and Energy Shield",
	[6] = "5% increased Cost Efficiency",
}

local function attributeNode(spec, id, attribute)
	local copy = copyTableSafe(spec.tree.nodes[id], false, true)
	spec:ReplaceNode(copy, copy.options[TRAVELLER[attribute] and 1 or attribute])
	if TRAVELLER[attribute] then
		copy.sd = { TRAVELLER[attribute] }
		spec.tree:ProcessStats(copy)
		local list = new("ModList")
		for _, mod in ipairs(copy.modList) do
			local conditional = copyTable(mod)
			conditional[#conditional + 1] = { type = "Condition", var = "LedgerTravellersWisdom" }
			list:AddMod(conditional)
		end
		copy.modList = list
		copy.travellerChoice = attribute
	else
		spec.tree:ProcessStats(copy)
	end
	return copy
end

local function withAttribute(node, attribute, evenIfAllocated)
	if not node.isAttribute or (node.alloc and not evenIfAllocated) then
		return node
	end
	local spec = build.spec
	local cache = switchedAttributeNodes[spec]
	if not cache then
		cache = { }
		switchedAttributeNodes[spec] = cache
	end
	local key = node.id * 8 + attribute
	if not cache[key] then
		cache[key] = attributeNode(spec, node.id, attribute)
	end
	return cache[key]
end

-- A node a socketed jewel lets the tree allocate without a connection (Controlled
-- Metamorphosis's radius, From Nothing's keystone radius): PassiveSpec flags it and AllocNode
-- then takes the node alone, not its path
local function unconnectedOk(node)
	return node.intuitiveLeapLikesAffecting and #node.intuitiveLeapLikesAffecting > 0
end

local function nodeSet(ids, withPaths, attribute)
	local set = { }
	for _, id in ipairs(ids or { }) do
		local node = nodeById(id)
		if withPaths and not node.alloc and unconnectedOk(node) then
			set[withAttribute(node, attribute)] = true
		elseif withPaths and not node.alloc then
			if not node.path then
				error("passive node " .. id .. " has no path from the allocated tree")
			end
			for _, pathNode in ipairs(node.path) do
				set[withAttribute(pathNode, attribute)] = true
			end
		else
			set[withAttribute(node, attribute)] = true
		end
	end
	return set
end

-- (SEARCHD5) The points a tree spends: weapon-set passives come in pairs that cost one normal point between them
-- (PoB's Build.lua 1029, "normalPassives = PointsUsed - m_min(weaponSet1Used, weaponSet2Used)"; pointsOver nets them the
-- same way), so the smaller set's count comes off. Before, pointBudget counted every weapon-set node: example build 15
-- (19 nodes on each set) read 19 over and setup_seed trimmed 20 passives off a legal character (POE2T6129)
local function countAllocated()
	local used, ascUsed, _, _, set1, set2 = build.spec:CountAllocNodes()
	return used - math.min(set1 or 0, set2 or 0), ascUsed
end

local function mainSkillName()
	local env = build.calcsTab.mainEnv
	local skill = env and env.player and env.player.mainSkill
	return skill and skill.activeEffect and skill.activeEffect.grantedEffect and skill.activeEffect.grantedEffect.name or nil
end

-- The larger Time-Lost radius model (below): its calcs.initEnv wrapper, and the radius increase in
-- effect for a calculation
local installRadiusModel, radiusIncrease

-- Model inputs the bridge works out on every calculation, so a what-if sees them without a trial
-- (the what-if limit): set by setAssumptions as { kind = "Derived", name = n, fn = f, args = {...},
-- value = v }. Each is PoB multiplier Ledger<n> (a whole number: fractions come x DERIVED_UNIT), read by
-- the model's lines through `per = n`. fn "resistItems" counts the equipped items with a
-- resistance modifier of args.element (Safrin's Resolve and its kin), from the calculation's own
-- items; the others follow the output (DERIVED below): a what-if calculates once with the build's
-- values and, if its own output moves them, once more with its own.
local derivedInputs = { }
local derivedValues = { }  -- name -> value in effect for output-derived inputs
local DERIVED = { }

local DERIVED_UNIT = 1000000  -- (models.UNIT)
local RESIST_ELEMENTS = { "fire", "cold", "lightning", "chaos" }

-- The user's rule (6 Nov 2026): its own element, all Elemental, a two-element modifier with it, or
-- a socketed rune; never a maximum resistance line
local function hasResistance(item, element)
	for _, kind in ipairs({ "enchantModLines", "runeModLines", "implicitModLines", "explicitModLines" }) do
		for _, modLine in ipairs(item[kind] or { }) do
			local text = type(modLine.line) == "string" and modLine.line:lower() or ""
			if not text:find("maximum", 1, true) then
				if text:find("to all elemental resistance", 1, true) or text:find("to " .. element .. " resistance", 1, true) then
					return true
				end
				for _, other in ipairs(RESIST_ELEMENTS) do
					if text:find("to " .. element .. " and " .. other .. " resistance", 1, true)
							or text:find("to " .. other .. " and " .. element .. " resistance", 1, true) then
						return true
					end
				end
			end
		end
	end
	return false
end

local function resistItems(env, element)
	local count = 0
	for _, item in pairs(env.player and env.player.itemList or { }) do
		if type(item) == "table" and hasResistance(item, element:lower()) then
			count = count + 1
		end
	end
	return count
end

local function num(value)
	return type(value) == "number" and value == value and value or 0
end

-- Mana Tempest (models.mana_tempest_uptime): the storm drains 1% of maximum Mana per second plus
-- args.spent of the Mana and Life you spend; it lasts while Mana lasts, then refills without it; nothing for a main skill
-- that costs no Mana (it Empowers only Mana-costing Spells)
function DERIVED.manaTempest(out, a)
	local mana, regen, spend = num(out.Mana), num(out.ManaRegenRecovery), num(out.ManaPerSecondCost)
	if mana <= 0 or spend <= 0 then
		return 0
	end
	local drain = 0.01 * mana + (a.spent or 0.3) * (spend + num(out.LifePerSecondCost))
	local deficit = spend + drain - regen
	if deficit <= 0 then
		return DERIVED_UNIT
	end
	local refill = regen - spend
	if refill <= 0 then
		return 0
	end
	local on, off = mana / deficit, mana / refill
	-- (MECHC31: its effects linger args.linger s after the storm: 2 s plus its quality's 0.1 s per 1%)
	return math.floor(DERIVED_UNIT * math.min(1, (on + (a.linger or 2)) / (on + off)) + 0.5)
end

-- Lunar Blessing (models.lunar_blessing_uptime): its duration plus args.perRage per Rage, against
-- args.cooldown
function DERIVED.lunarBlessing(out, a)
	local length = (a.duration or 5) + (a.perRage or 0.2) * num(out.MaximumRage)
	local cooldown = math.max(a.cooldown or 22, length)
	return math.floor(DERIVED_UNIT * math.min(1, length / cooldown) + 0.5)
end

-- Sanguine Tides (models.sanguine_model): % of damage gained as Physical, x DERIVED_UNIT
function DERIVED.sanguine(out, a)
	local life, spent = num(out.Life), num(out.LifePerSecondCost)
	if life <= 0 or spent <= 0 then
		return 0
	end
	local gain = (a.perPercent or 2.5) * spent / life * 100
	if a.cap then  -- 40% of the Life Flask's maximum charges: the buff refreshes, it doesn't stack (models.sanguine_model)
		gain = math.min(gain, a.cap)
	end
	return math.floor(DERIVED_UNIT * gain + 0.5)
end

-- Guided Hand (models.guided_hand_model): share of attacks after a Heavy Stun, the boss's Heavy Stuns per second as
-- models.heavy_stun_rate works them out (the hit's buildup less its Cold share, the game files' threshold, +500% for
-- a.window s after each stun)
local HEAVY_STUN_TYPES = { "Physical", "Fire", "Cold", "Lightning", "Chaos" }

function DERIVED.guidedHand(out, a)
	local speed = num(out.Speed)
	local hits = num(out.LedgerNoHit) == 1 and 0 or speed * num(out.HitChance) / 100  -- (R10 MECH148: no hits)
		* math.max(num(out.LedgerSpreadHits), 1)  -- (MECHR65: a use's hits over time)
	local perHit = num(out.HeavyStunBuildupAvg) / 100
	if speed <= 0 or hits <= 0 or perHit <= 0 then
		return 0
	end
	local crit = math.min(num(out.CritChance), 100) / 100
	local total, cold = 0, 0
	for _, t in ipairs(HEAVY_STUN_TYPES) do
		local w = (num(out[t .. "HitAverage"]) * (1 - crit) + num(out[t .. "CritAverage"]) * crit) * (t == "Physical" and a.physical or 1)
		total = total + w
		if t == "Cold" then
			cold = w
		end
	end
	local uncold = total > 0 and 1 - cold / total or 1
	-- (MECH122) the Cold share PoB itself counted (0: its ColdCannotHeavyStun, pickStats' HeavyStunColdShare note), not
	-- Cold taken out again: its per-type sources at the top level, else the hands' (self-contained: tests run this alone)
	local function sources(o)
		local all, coldOnly = 0, 0
		if type(o) == "table" then
			for _, t in ipairs(HEAVY_STUN_TYPES) do
				local v = num(o["HeavyStun" .. t .. "Max"])
				all = all + v
				if t == "Cold" then
					coldOnly = v
				end
			end
		end
		return all, coldOnly
	end
	local sourced, sourcedCold = sources(out)
	if sourced <= 0 then
		local mainAll, mainCold = sources(out.MainHand)
		local offAll, offCold = sources(out.OffHand)
		sourced, sourcedCold = mainAll + offAll, mainCold + offCold
	end
	if sourced > 0 then
		uncold = 1 - sourcedCold / sourced
	end
	local fill = perHit * uncold * a.boss * hits
	if fill <= 0 then
		return 0
	end
	local t = 1 / fill
	-- (MECH80, RESEARCH26 R26-45: the bar doesn't fill during the a.stun s stun; x(times) for what's left of the window)
	local stun = a.stun or 0
	local window = math.max(a.window - stun, 0)
	local every = stun + (a.times * t <= window and a.times * t or window + (1 - window / (a.times * t)) * t)
	return math.floor(DERIVED_UNIT * math.min(1, (1 / every) / speed) + 0.5)
end

-- Harmony Within (models.harmony_model): on while unreserved Mana is above Life
function DERIVED.harmony(out)
	return num(out.ManaUnreserved) > num(out.Life) and 1 or 0
end

-- Mana spent Recently (COV32, PATCH_CHECK MB-4: Indigon's "for each 200 total Mana (you have) Spent Recently" lines,
-- builder/search/assumptions.py mana_spent_stacks; must give what it gives): the average whole a.per's of Mana the main
-- skill spent in the past 4 s, x100 (a ledger share in whole percent, read as Multiplier:LedgerShare<name>). 4 s x the
-- Mana it spends a second, no more than regeneration pays (Indigon: no other Mana recovery); the 4 s sum moves by one
-- use's cost, so the whole a.per's are averaged over that spread. From the what-if's own output, so the cost line's own
-- rise feeds back (derivedCalc's second run)
local MANA_SPENT_SAMPLES = 20
function DERIVED.manaSpent(out, a)
	local per, spend, regen, cost = a.per or 200, num(out.ManaPerSecondCost), num(out.ManaRegenRecovery), num(out.ManaCost)
	local spent = 4 * math.min(spend, regen)
	if per <= 0 or spent <= 0 then
		return 0
	end
	local total = 0
	for i = 1, MANA_SPENT_SAMPLES do
		total = total + math.floor(math.max(0, spent + cost * ((i - 0.5) / MANA_SPENT_SAMPLES - 0.5)) / per)
	end
	return math.floor(100 * total / MANA_SPENT_SAMPLES + 0.5)
end

-- Melting Maelstrom (models.maelstrom_model): added boss DPS, not a modifier (reported as
-- LedgerAddedDPS, which the objective adds). (MECHC71) a.side: the build's other skills' Mana a second, the resolve's
-- (assumptions.side_mana_spend), added to the what-if's own main-skill spend
function DERIVED.maelstrom(out, a)
	return math.floor((num(out.ManaPerSecondCost) + (a.side or 0)) * (a.share or 1) * (1 - (a.chaosResist or 0) / 100) * 100 + 0.5)
end

-- Damage computed outside PoB's main skill (models.added_input, MECHB20: Thorns, Eternal Hunt), in hundredths of DPS:
-- a.field x a.factor from the what-if's own output, else the resolve's fixed a.fixed. Every function in ADDED_DPS is
-- summed into LedgerAddedDPS, which the objective adds to the boss DPS. No modifier reads them (their Ledger<name>
-- multipliers are set but unused), so a moved value never calculates the what-if a second time.
local ADDED_DPS = { maelstrom = true, added = true, impale = true, owndot = true }  -- (MECH76: impale; COV76: owndot)

-- (COV76 build test bt1) The main skill's own damage over time at its uptime, in hundredths of DPS (<= 0): PoB scores a
-- skill DoT as one instance up all fight (CalcOffence 6174-6180: TotalDot = TotalDotInstance; nothing in PoB PoE2 sets
-- DotCanStack), whatever its uses a second, so a DoT on a cooldown (Hourglass: 10 s) counted in full while it is up
-- Duration x uses a second of the fight. From the what-if's own output: TotalDot x (min(1, Duration x rate) - 1), the
-- rate PoB's Speed (a.via "trap" / "mine": its throwing / laying speed). No duration: 0; no rate: the whole DoT when
-- the main is never used (LedgerNoUse), else 0 (no cut, no source).
function DERIVED.owndot(out, a)
	local dot, duration = num(out.TotalDot), num(out.Duration)
	local rate = num(out.Speed)
	if a.via == "trap" and num(out.TrapThrowingSpeed) > 0 then
		rate = num(out.TrapThrowingSpeed)
	elseif a.via == "mine" and num(out.MineLayingSpeed) > 0 then
		rate = num(out.MineLayingSpeed)
	end
	if dot <= 0 or duration <= 0 then
		return 0
	end
	if rate <= 0 then
		-- (BUILDTEST5; the manager's 9 Dec 07:30 order) a main used 0 times a second under MECH148's conditions (no use
		-- rate, not an instant skill on its Cooldown, not triggered on death: bridge.setNoUseAilments' LedgerNoUse) never applies its DoT: all of
		-- it goes (SEARCHD12's POE2T17144: Profane Ritual / Detonate Dead at Speed 0 on a lone boss kept theirs);
		-- otherwise no rate read: no cut, as before
		return num(out.LedgerNoUse) > 0 and -math.floor(dot * 100 + 0.5) or 0
	end
	-- (BUILDTEST5 bt29, an OVERCOUNT: a Lich Essence Drain paying x0.000 of its Energy Shield cost kept its whole 5,351
	-- DoT DPS) the search's cuts on the main's USES (the cost cap, Assumptions.mana_cap; the Combo / walking share,
	-- Assumptions.main_cap) are "DPS" MORE lines, which PoB applies to hits and to a STACKING DoT only (CalcOffence
	-- 6138), never to a skill's one DoT instance: here they are fewer uses. ONLY those two lines (AUDIT78 A67-141: the
	-- other ~140 "DPS" MORE lines, damage shares, repeats, PoB's own, are not uses): bridge.setUseShare's LedgerUseShare,
	-- in [0, 1]; none read: 1, as before.
	local k = out.LedgerUseShare
	k = (type(k) == "number" and k == k) and math.max(0, math.min(1, k)) or 1
	return math.floor(dot * (math.min(1, duration * rate * k) - 1) * 100 + 0.5)
end

-- (SEARCH29, MECHC40's item (a): the manager's 18 Nov 17:55 ruling, "commits and what-ifs must compute the same way")
-- The sum derivedCalc gives a what-if, from a committed build's own output (pickStats' LedgerAddedDPS): before it, a
-- committed score kept its added sources from the last resolve (Objective.added_dps) while a what-if of the same build
-- worked them out from its output, so a field-following source that moved after the resolve split the two.
committedAddedDPS = function(output)
	local total
	for _, input in ipairs(derivedInputs) do
		if ADDED_DPS[input.fn] then
			local fn = DERIVED[input.fn]
			total = (total or 0) + (fn and fn(output, input.args or { }) or derivedValues[input.name] or 0) / 100
		end
	end
	return total
end
function DERIVED.added(out, a)
	local base = a.field and num(out[a.field]) * (a.factor or 1) or (a.fixed or 0)
	-- (MECHR30) a.steps: {{str, dex, int, dps}, ...} by rising gem level, an item-granted skill's added DPS at each level
	-- the character level allows: the highest whose attribute requirements this output's Str / Dex / Int meet (the game's
	-- rule, 0.5.4 line 49, as CalcSetup getGrantedSkillLevel), so a tree / gear trial that adds attributes moves it
	if a.steps and not a.field then
		for _, s in ipairs(a.steps) do
			if num(out.Str) >= num(s[1]) and num(out.Dex) >= num(s[2]) and num(out.Int) >= num(s[3]) then
				base = num(s[4])
			end
		end
	end
	return math.floor(base * 100 + 0.5)
end

-- Impale's added damage (MECH76: models.impale_model is the same sum, its note the rules), in hundredths of DPS, from the
-- what-if's own output (setImpale's Ledger fields): the main skill's hits a second (TotalDPS / AverageHit: PoB's rate,
-- hit chance, DPS and quantity multipliers), each Extracting min(Impales inflicted a hit, its Extracting share) Impales
-- of 30% x LedgerImpaleEffect of the Impaling hit's Physical damage (crit-weighted by which hits Impale), taken by the
-- boss at the main skill's own Physical after / before mitigation (PhysicalHitAverage / PhysicalCritAverage are after).
-- a.base: the stored share (KeywordPopups Impale "stores 30%").
function DERIVED.impale(out, a)
	local hand = type(out.MainHand) == "table" and out.MainHand or { }
	local function field(name)
		return num(out[name] ~= nil and out[name] or hand[name])
	end
	local average = num(out.AverageHit ~= nil and out.AverageHit or hand.AverageHit)
	local extract, count = num(out.LedgerImpaleExtract), num(out.LedgerImpaleCount)
	-- (R10 MODEL10) 1.0's "N% Surpassing chance to extract an additional Impale": Impales an Extracting hit takes
	local each = num(out.LedgerImpaleExtractEach)
	extract = extract * (each > 0 and each or 1)
	if average <= 0 or extract <= 0 or count <= 0 then
		return 0
	end
	local c = math.min(field("CritChance"), 100) / 100
	local pn, pc = num(out.LedgerImpaleChance) / 100, num(out.LedgerImpaleChanceCrit) / 100
	local p = pn * (1 - c) + pc * c
	if p <= 0 then
		return 0
	end
	local stored = (pn * (1 - c) * field("PhysicalHitAverage") + pc * c * field("PhysicalCritAverage")) / p
	-- (MECHR1, models.impale_parts' same mix) 1.0 Electrified Impales: the Electrifying share stores the PRE-mitigation
	-- Physical (StoredHitAvg / StoredCritAvg) and is taken at the boss's Lightning multiplier, x1.4 with the explosion
	local electrified = num(out.LedgerImpaleElectrified)
	if electrified > 0 and out.LedgerImpaleLightningMult ~= nil and rules10_on() then
		local pre = (pn * (1 - c) * field("PhysicalStoredHitAvg") + pc * c * field("PhysicalStoredCritAvg")) / p
		stored = (1 - electrified) * stored + electrified * pre * num(out.LedgerImpaleLightningMult) * 1.4
	end
	-- (TRAIN185 merge) the Electrified mix above is on the Physical part (as models.impale_parts); PARSE4's cold part is added after it at its own reading (UNVERIFIED: whether an Electrified Impale also re-reads it)
	if a.cold then  -- (PARSE4: "Treat Cold Damage as though it was Physical for determining Impale Magnitude")
		stored = stored + (pn * (1 - c) * field("ColdHitAverage") + pc * c * field("ColdCritAverage")) / p
	end
	local per = math.min(p * count, extract) * (a.base or 0.3) * num(out.LedgerImpaleEffect) * stored
	return math.floor(num(out.TotalDPS) / average * per * 100 + 0.5)
end

-- No Mercy (builder/search/passive_models.py no_mercy_more, COV-B): its average more Damage % x DERIVED_UNIT over a
-- fight from full Life, from the main skill's Hit share (only Hits break Concentration)
function DERIVED.noMercy(out, a)
	local combined, hits = num(out.CombinedDPS), num(out.TotalDPS)
	local B, C, b = (a.maximum or 0) / 100, (a.concentration or 30) / 100, (a.broken or 100) / 100
	if combined <= 0 or hits <= 0 or B <= 0 or C <= 0 or b <= 0 then
		return 0
	end
	local h = math.min(hits / combined, 1)
	local k = B * h * b / C
	local rampEnd = C / (h * b)
	local t
	if rampEnd >= 1 then
		t = math.log(1 + k) / k
	else
		t = math.log(1 + B) / k + (1 - rampEnd) / (1 + B)
	end
	return math.floor(DERIVED_UNIT * (1 / t - 1) * 100 + 0.5)
end

-- Rhythm of Ice (passive_models.rhythm_speed, COV-B): increased Cast Speed % x DERIVED_UNIT from the main spell's
-- Echoes in the past 4 s, a.per each up to a.cap; its cooldown caps its uses
function DERIVED.rhythmOfIce(out, a)
	local rate, cooldown = num(out.Speed), num(out.Cooldown)
	if cooldown > 0 then
		rate = math.min(rate, 1 / cooldown)
	end
	-- echoed per second: the uses that Echo by chance, and of the rest one per Tul's Avalanche Seal (echoed_per_second)
	rate = math.max(rate, 0)
	local chance = a.chance or 0
	local echoed = rate * chance + (1 - chance) * math.min(rate, math.max(a.seals or 0, 0))
	local gain = math.min(a.cap or 0, (a.per or 0) * 4 * echoed)
	return math.floor(DERIVED_UNIT * gain + 0.5)
end

local function setDerived(env)
	local modDB = env and env.modDB
	if not modDB or #derivedInputs == 0 or env.build ~= build then
		return
	end
	for _, input in ipairs(derivedInputs) do
		local value
		if input.fn == "resistItems" then
			value = resistItems(env, input.args and input.args.element or "")
		else
			value = derivedValues[input.name] or input.value or 0
		end
		modDB.multipliers["Ledger" .. input.name] = value
		local a = input.args
		if input.fn == "wardShare" and a and a.skill and a.planned and a.committed and a.cost then
			-- (MECHB73; SEARCH44's option (ii), the manager 27 Nov 13:43; models.ward_share_input, Assumptions.ward_paid)
			-- Runic Ward pays for a TRIGGERED skill's Ward cost: its share of the planned rate is worked out again here, before
			-- each calculation, from the skill's own Ward-cost factors (PoB's CalcOffence cost step: the supports'
			-- SupportManaMultiplier MORE, INC WardCost / Cost, MORE WardCost and MORE Cost, over WardCostEfficiency /
			-- CostEfficiency; PoB's whole-number rounding left out) against the committed build's (input.wardBase, taken on the
			-- first calculation after setAssumptions: the commit itself): its cost a use = a.cost x factor / base; share =
			-- min(1, a.income / (a.others + a.planned x that)). a.others (the other Ward users' spend) and a.income (the build's
			-- Ward recovery) are held at the build's. Every copy of a.skill gets planned x share (the committed
			-- rate itself when the factor is the committed one), and Ledger<name> carries the share x DERIVED_UNIT. CalcOffence
			-- 738-743 reads the SkillData list again at offence time, so the committed triggerRate mod's own value table (a LIST
			-- mod hands it back as is; found on the skill's mod list or a parent of it, by its SkillName tag) carries the rate too.
			local skill = tostring(a.skill):lower()
			local share, exact
			for _, activeSkill in ipairs(env.player and env.player.activeSkillList or { }) do
				local effect = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
				local data, list, cfg = activeSkill.skillData, activeSkill.skillModList, activeSkill.skillCfg
				if effect and effect.name and effect.name:lower() == skill and data and data.triggerRate and list then
					if not share then
						local efficiency = calcLib.mod(list, cfg, "WardCostEfficiency", "CostEfficiency")
						local factor = math.floor(list:More(cfg, "SupportManaMultiplier") * 10000) / 10000
							* (1 + list:Sum("INC", cfg, "WardCost", "Cost") / 100) * list:More(cfg, "WardCost")
							* list:More(cfg, "Cost") / (efficiency > 0 and efficiency or 1)
						input.wardBase = input.wardBase or factor
						local cost = input.wardBase > 0 and a.cost * factor / input.wardBase or a.cost
						local need = (a.others or 0) + a.planned * cost
						share = need > 0 and math.min(1, math.max(a.income or 0, 0) / need) or 1
						exact = math.abs(factor - input.wardBase) < 1e-9
						modDB.multipliers["Ledger" .. input.name] = math.floor(DERIVED_UNIT * share + 0.5)
					end
					data.triggerRate = exact and a.committed or a.planned * share
				end
			end
			-- CalcOffence 738-743 reads the SkillData list again at offence time (the committed triggerRate mod would win over
			-- skillData): so that mod's own value table (a LIST mod hands it back as is) carries this calculation's rate. The
			-- committed build's factor gives back exactly the committed rate (no rounding drift between calculations).
			if share then
				local rate = exact and a.committed or a.planned * share
				local done = { }
				local function update(mods)  -- (one list of mods: an array, or a ModDB's by-name list)
					for _, mod in ipairs(mods or { }) do
						local v, tag = mod.value, mod[1]
						if mod.name == "SkillData" and type(v) == "table" and v.key == "triggerRate" and not done[v] and tag
								and tag.type == "SkillName" and tostring(tag.skillName or ""):lower() == skill
								and (v.bridgeWard or math.abs((v.value or 0) - a.committed) <= 1e-6 * math.max(1, a.committed)) then
							v.value, v.bridgeWard, done[v] = rate, true, true
						end
					end
				end
				for _, activeSkill in ipairs(env.player and env.player.activeSkillList or { }) do
					local effect = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
					if effect and effect.name and effect.name:lower() == skill then
						local node, depth = activeSkill.skillModList, 0
						while node and depth < 8 do
							update(node.mods and node.mods.SkillData or node)
							node, depth = node.parent, depth + 1
						end
					end
				end
				update(modDB.mods and modDB.mods.SkillData)
			end
		end
	end
end

-- (MECHB118, AUDIT65 A65-50 (a)) bridge.rules10On: the one Lua copy of the R10 rules switch: true unless POE2_RULES is "0.5", as
-- builder/rules10.py on(). FOR REL1: every Lua 1.0 branch reads this helper (A65-12 (b)); none reads the variable itself. (A field, not a local: the main chunk is at Lua's 200-local limit.)
function bridge.rules10On()
	return rules10_on()  -- (TRAIN171: a pass-through to REL1's one accessor, the manager's 21:11 ruling)
end

-- (MECHB118, R10: 1.0.0 line 754; AUDIT65 A65-50 (c)) "The Summoned Infernal Hound granted by the Loyal Hellhound
-- Ascendancy Passive Skill is no longer considered a Companion": under the 1.0 rules its skill loses the Companion and
-- CreatesCompanion types in PoB's data, so PoB's own "Companions ..." mods (ModParser's addToMinionTag SkillType
-- CreatesCompanion), the Companion life pool and Strength / Dexterity to Companions leave it out, and so do the tool's
-- Companion readers (activeSkills' companion flag, read from the same types).
function bridge.installNotCompanions()
	if not (data and data.skills and bridge.rules10On()) then
		return
	end
	for _, id in ipairs({ "SummonInfernalHoundPlayer" }) do
		local skill = data.skills[id]
		if skill and skill.skillTypes then
			skill.skillTypes[SkillType.Companion] = nil
			skill.skillTypes[SkillType.CreatesCompanion] = nil
		end
	end
end

-- (PBEXPORT9, ITEMS26's UNDERCOUNT) The game's off-hand dagger Parry (ParryDaggerPlayer, added to the 1.0 data by
-- engine/data10_patch.lua from tools/pbexport/weapon_parry10.py: weaponParry10.offHand) attacks with the off-hand
-- Parrying Dagger alone. PoB has no off-hand-only attack but the buckler's shieldAttack (CalcActiveSkill 515: a
-- Weapon 2 attack), which it disables without a Shield in Weapon 2 (line 500). So while PoB builds that one skill
-- with a Dagger in Weapon 2, the Weapon 2 entry it reads the type from says "Shield" (a stand-in reading the real
-- item for everything else; put back at once, also on an error). Line 500 is the only itemList read in
-- CalcActiveSkill (checked: grep). Not given (lower, labelled): Dagger-typed modifiers (PoB's shieldAttack attack
-- gets weapon2Flags 0). Installed once per engine (a field on calcs, TRAIN185B's rule).
-- { id, from } of the weapon Parry a base's implicit grants (data10_patch's weaponParry10.bases), or nil (a field:
-- the main chunk is at Lua's local limit; the map is read once from data.skills)
function bridge.weaponParryOf(baseName)
	if not baseName or not (data and data.skills) then
		return nil
	end
	if not bridge.weaponParryBases then
		local map = { }
		for id, skill in pairs(data.skills) do
			local parry = type(skill) == "table" and skill.weaponParry10
			for _, base in ipairs(parry and parry.bases or { }) do
				map[base] = { id = id, from = parry.from }
			end
		end
		bridge.weaponParryBases = map
	end
	return bridge.weaponParryBases[baseName]
end

-- (PBEXPORT9, the manager 17 Dec 12:09 (b); an UNDERCOUNT under the 0.5 rules) PoB's OWN 0.5 data carries the same
-- export fault as the 1.0 overlay (engine/data10_patch.lua WEAPON_ROWS_10): its bases.lua wrote Runeforged Sturdy
-- Crossbow's Lightning key twice ("LightningMax = 234, LightningMax = 67"), so 26-67 where the game's 0.5 row is 26-301
-- (game 26650308: the converted 26-234 plus the hidden added 0-67; scratch/pbexport9/base_sweep.py over every 0.5
-- weapon row: the only one). With the overlay off (it fixes its own rows at load) the row is put right once, only while
-- it still holds the wrong values; BRIDGE_R10.setBaseOverrides saves and restores this corrected row around 1.0's.
bridge.WEAPON_ROWS_05 = {
	["Runeforged Sturdy Crossbow"] = { wrong = { LightningMin = 26, LightningMax = 67 },
		right = { LightningMin = 26, LightningMax = 301 } },
}
function bridge.installWeaponRows05()
	if BRIDGE_POB_DATA_10 or not (data and data.itemBases) then
		return
	end
	for name, fix in pairs(bridge.WEAPON_ROWS_05) do
		local weapon = data.itemBases[name] and data.itemBases[name].weapon
		if weapon then
			local still = true
			for k, v in pairs(fix.wrong) do
				still = still and weapon[k] == v
			end
			if still then
				for k, v in pairs(fix.right) do
					weapon[k] = v
				end
			end
		end
	end
end

-- (PBEXPORT11) each off-hand weapon Parry and the Weapon 2 type it attacks with alone: the Parrying Dagger's and the
-- one-hand sword's (ParrySwordPlayer, a dual-sword default skill: engine/data10_patch.lua note 4b). Its own type only:
-- a main-hand Parrying Dagger beside an off-hand sword keeps its dagger Parry disabled (the game: off hand only).
bridge.WEAPON_PARRY_OFF_HAND = { ParryDaggerPlayer = "Dagger", ParrySwordPlayer = "One Hand Sword" }

function bridge.installWeaponParryOffHand()
	-- (PBEXPORT11) the dual-sword Parry gem shares the name "Parry" with the buckler's: the name keeps the buckler's
	-- (Data.lua's gemForBaseName is filled in pairs() order, so either could have won)
	if data and data.gems and data.gemForBaseName then
		for id, gem in pairs(data.gems) do
			if gem.grantedEffectId == "ParryPlayer" and not gem.weaponParry10Gem then
				data.gemForBaseName["parry"] = id
			end
		end
	end
	local calcs = require("Modules.CalcBase")
	if not calcs or not calcs.buildActiveSkillModList or calcs.pbexport9WeaponParry then
		return
	end
	local build = calcs.buildActiveSkillModList
	calcs.pbexport9WeaponParry = true
	calcs.buildActiveSkillModList = function(env, activeSkill, ...)
		local effect = activeSkill and activeSkill.activeEffect
		local parry = effect and effect.grantedEffect and effect.grantedEffect.weaponParry10
		local items = parry and parry.offHand and activeSkill.actor and activeSkill.actor.itemList
		local dagger = items and items["Weapon 2"]
		if not dagger or dagger.type ~= bridge.WEAPON_PARRY_OFF_HAND[effect.grantedEffect.id or ""] then
			return build(env, activeSkill, ...)
		end
		items["Weapon 2"] = setmetatable({ type = "Shield" }, { __index = dagger })
		local result = { n = 0 }
		local function keep(...)
			result = { n = select("#", ...), ... }
		end
		keep(pcall(build, env, activeSkill, ...))
		items["Weapon 2"] = dagger
		if not result[1] then
			error(result[2], 0)
		end
		return unpack(result, 2, result.n)
	end
end

-- (MECHR65, AUDIT109 A67-553: an OVERCOUNT with Attack Speed or a fast weapon) "This Skill's Attack Speed cannot be modified"
-- (attack_speed_cannot_be_modified): the skill has its own attack time (its level's attackTime: Perfect Draw 1.5 s, Supercharged
-- Slam 0.85 s), and PoB maps nothing for the stat (checked: the 27491293 overlay's SkillStatMap and Data/Skills, vendor PoB's
-- Modules; second source: the stat's own text in skill_stat_descriptions.lua). PoB timed the main hand by the weapon x Attack
-- Speed (it reads attackTime on its off-hand pass alone): a main Perfect Draw read 1,955 / 2,905 / 3,883 DPS at +0 / 50 / 100%
-- increased Attack Speed (real PoB POE2T37180). Here, while calcs.offence runs such a skill, its weapon's AttackRate is
-- 1000 / attackTime and its Speed modifiers count nothing, so its rate, its costs a second and a side copy's presses all follow.
-- (calcs.perform makes a new skillModList each time, so the skill's own list is changed here, not where it is built.)
-- Action Speed (MEDIUM, UNVERIFIED): a bonus isn't counted ("cannot be modified", as GEMR21 reads Supercharged Slam), a Slow on
-- you still slows it: the lower reading of each. Stampede carries the stat with no attackTime: its use is timed by movement
-- speed (models.stampede_use_time). POE2_FIXED_ATTACK_TIME=0: PoB's, as before.
function bridge.fixedAttackTime(activeSkill)
	local known = bridge.fixedAttackTimeKnown or { }
	bridge.fixedAttackTimeKnown = known
	local effect = activeSkill and activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
	if not effect then
		return nil
	end
	if known[effect] == nil then
		known[effect] = false
		for _, set in ipairs(effect.statSets or { }) do
			for _, stat in ipairs(set.stats or { }) do
				known[effect] = known[effect] or stat == "attack_speed_cannot_be_modified"
			end
		end
	end
	local own = known[effect] and activeSkill.skillData and tonumber(activeSkill.skillData.attackTime)
	return own and own > 0 and own or nil
end

function bridge.installFixedAttackTime()
	local calcs = require("Modules.CalcBase")
	if bridge.fixedAttackTimeInstalled or not calcs or not calcs.offence
			or bridge_env("POE2_FIXED_ATTACK_TIME") == "0" then
		return
	end
	bridge.fixedAttackTimeInstalled = true
	local offence = calcs.offence
	calcs.offence = function(env, actor, activeSkill, ...)
		local own = bridge.fixedAttackTime(activeSkill)
		local list = own and activeSkill.skillModList
		if not list or not actor then
			return offence(env, actor, activeSkill, ...)
		end
		local sum, more, weapon, before = list.Sum, list.More, actor.weaponData1, activeSkill.skillData.attackTime
		local rawSum, rawMore = rawget(list, "Sum"), rawget(list, "More")
		list.Sum = function(self, modType, cfg, ...)
			if select("#", ...) == 1 and (...) == "Speed" then
				return 0
			end
			return sum(self, modType, cfg, ...)
		end
		list.More = function(self, cfg, ...)
			if select("#", ...) == 1 and (...) == "Speed" then
				return 1
			end
			return more(self, cfg, ...)
		end
		-- (calcs.offence multiplies a used skill's rate by Action Speed: a bonus is taken back out)
		local action = actor.output and tonumber(actor.output.ActionSpeedMod) or 1
		local time = own * math.max(action, 1)
		if type(weapon) == "table" then
			local mine = { }
			for key, value in pairs(weapon) do
				mine[key] = value
			end
			mine.AttackRate = 1000 / time
			actor.weaponData1 = setmetatable(mine, getmetatable(weapon))
		end
		activeSkill.skillData.attackTime = time  -- (the off-hand pass)
		local results = { n = 0 }
		local function keep(...)
			results = { n = select("#", ...), ... }
		end
		keep(offence(env, actor, activeSkill, ...))
		list.Sum, list.More, actor.weaponData1, activeSkill.skillData.attackTime = rawSum, rawMore, weapon, before
		return unpack(results, 1, results.n)
	end
end

local wrappedPerform
-- Spirit Vessel (Forgotten Warden's granted skill): a companion that uses copies of the Bear, Werewolf and Wyvern
-- skills socketed with it, 20% more damage per different socketed skill. PoB has neither its monster nor a minion list
-- for it, so it prices nothing. The monster's numbers are the game files' (MonsterVarieties
-- Metadata/Monsters/Companions/SpiritVessel: DamageMultiplier 210, LifeMultiplier 210, AttackSpeed 1000 ms,
-- AttackCrit 5%, mod UniqueSpiritVesselMonsterModAttackSpeed1 +25% attack speed). Its level is PoB's minion rule, the
-- game files' MinionGemLevelScaling (32 at gem level 16), inferred for Spirit Vessel. ASSUMED (the builder's guide says
-- so): the copies are minion skills, with the group's supports as PoB
-- gives any minion's skills; damage spread 20% (it only moves min and max, not the average); resistances 0.
local SPIRIT_VESSEL_TYPES = { "Bear", "Wolf", "Wyvern" }
local spiritVesselInstalled = false
local function installSpiritVessel()
	if spiritVesselInstalled or not (data and data.skills and data.minions and data.skills.SpiritVesselPlayer) then
		return
	end
	spiritVesselInstalled = true
	data.minions.SpiritVessel = {
		name = "Spirit Vessel", monsterTags = { }, life = 2.1, damage = 2.1, damageSpread = 0.2, attackTime = 1,
		attackRange = 6, accuracy = 1, critChance = 5, baseDamageIgnoresAttackSpeed = true,
		fireResist = 0, coldResist = 0, lightningResist = 0, chaosResist = 0,
		companionFireResist = 0, companionColdResist = 0, companionLightningResist = 0, companionChaosResist = 0,
		weaponType1 = "None", baseMovementSpeed = 30, monsterCategory = "Construct", spawnLocation = { },
		skillList = { },
		modList = { modLib.createMod("Speed", "INC", 25, "Spirit Vessel", ModFlag.Attack) },
	}
	data.skills.SpiritVesselPlayer.minionList = { "SpiritVessel" }
	local calcs = require("Modules.CalcBase")
	local create = calcs.createMinionSkills
	calcs.createMinionSkills = function(env, activeSkill)
		local minion = activeSkill.minion
		if not (minion and minion.type == "SpiritVessel" and activeSkill.socketGroup) then
			return create(env, activeSkill)
		end
		local ids, seen = { }, { }
		for _, gem in ipairs(activeSkill.socketGroup.gemList or { }) do
			local effect = gem.enabled ~= false and ((gem.gemData and gem.gemData.grantedEffect) or gem.grantedEffect)
			if effect and not effect.support and effect.skillTypes and not seen[effect.id] then
				for _, kind in ipairs(SPIRIT_VESSEL_TYPES) do
					if effect.skillTypes[SkillType[kind]] then
						seen[effect.id] = true
						ids[#ids + 1] = effect.id
						break
					end
				end
			end
		end
		minion.minionData.skillList = ids
		create(env, activeSkill)
		for _, minionSkill in ipairs(minion.activeSkillList) do
			if #ids == 0 then  -- nothing socketed: the companion does nothing (PoB would give it a melee hit)
				minionSkill.skillModList:NewMod("Damage", "MORE", -100, "Spirit Vessel: no socketed skill")
			else
				minionSkill.skillModList:NewMod("Damage", "MORE", 20 * #ids, "Spirit Vessel: per different socketed skill")
			end
		end
	end
	-- Its hidden support makes the socketed skills unusable for you (skill_unusable, which PoB doesn't read)
	local buildModList = calcs.buildActiveSkillModList
	calcs.buildActiveSkillModList = function(env, activeSkill)
		buildModList(env, activeSkill)
		local group = activeSkill.socketGroup
		if activeSkill.actor ~= env.player or not group or activeSkill.activeEffect.grantedEffect.id == "SpiritVesselPlayer" then
			return
		end
		local vessel = false
		for _, gem in ipairs(group.gemList or { }) do
			local effect = (gem.gemData and gem.gemData.grantedEffect) or gem.grantedEffect
			vessel = vessel or (effect and effect.id == "SpiritVesselPlayer")
		end
		if not vessel then
			return
		end
		for _, kind in ipairs(SPIRIT_VESSEL_TYPES) do
			if activeSkill.skillTypes[SkillType[kind]] then
				local flags = env.mode == "CALCS" and activeSkill.activeEffect.statSetCalcs.skillFlags
					or activeSkill.activeEffect.statSet.skillFlags
				flags.disable = true
				activeSkill.disableReason = "Socketed in Spirit Vessel: only its companion uses it"
				return
			end
		end
	end
end

-- (MECHB62; RESEARCH58 R58-7, scratch/manager/research/skyfall-comet-spawn-r58.md, HIGH except the duration) Skyfall's
-- minions, the "Verisium Comet-Spawn" (MonsterVarieties Metadata/Monsters/LeagueExpeditionNew/PlayerSummoned/
-- OctopusParasitePlayerSummoned, game build 26744644; poe2db Verisium_Comet-Spawn): PoB has no minion for it
-- (SkyfallPlayer lists minionSkillTypes but no minionList; no Verisium monster in Data/Minions.lua; probe POE2T4961:
-- summon nil, no SkillDPS entry), so its minions scored 0. Its numbers: damage x1.2, life x1.2, attack time 1 s
-- (AttackSpeed 1000; its skills use the animation's length: MEDIUM), +-20% spread, 5% crit (its +30% critical damage
-- bonus not set: the lower reading), evasion +33%, Cold 75 / Fire -30 resistances (they don't move its damage). Skills:
-- a basic melee attack (MeleeAtAnimationSpeedComboTEMP, PoB's) and GAExpedition2OctopusSlam (95% damage, 2 s cooldown,
-- 60% Physical as Cold, an area), which PoB lacks: the slam is models.skyfall_minion_model's factor, not a skill here.
-- Level: PoB's minion rule, data.minionLevelTable at the gem's level (2 x gem level: R58-7, the game's
-- MinionGemLevelScaling). Damage: PoB's ally damage table x 1.2 (R58-7: level 68, 968.76 x 1.2 = 1,163, poe2db's
-- figure). Template: PoB's Ylth Grabber (Spectres.lua 20850). How many stand: models.skyfall_minion_model.
local skyfallInstalled = false
local function installSkyfallMinion()
	if skyfallInstalled or not (data and data.skills and data.minions and data.skills.SkyfallPlayer) then
		return
	end
	skyfallInstalled = true
	data.minions.VerisiumCometSpawn = {
		name = "Verisium Comet-Spawn", monsterTags = { "beast", "cold_affinity", "crustacean_beast", "medium_movement" },
		life = 1.2, damage = 1.2, damageSpread = 0.2, attackTime = 1, attackRange = 15, accuracy = 1, critChance = 5,
		baseDamageIgnoresAttackSpeed = true, evasion = 0.33,
		fireResist = -30, coldResist = 75, lightningResist = 0, chaosResist = 0,
		companionFireResist = -30, companionColdResist = 75, companionLightningResist = 0, companionChaosResist = 0,
		baseMovementSpeed = 32, monsterCategory = "Beast", spawnLocation = { },
		skillList = { "MeleeAtAnimationSpeedComboTEMP" },
		modList = { },
	}
	data.skills.SkyfallPlayer.minionList = { "VerisiumCometSpawn" }
end

-- (MISSING2 U5, 24 Dec 2026; an UNDERCOUNT to 0) Werewolf Pack (Alpha's Howl), "Activate to summon a Pack of Werewolf
-- Companions. Werewolves explode dealing Cold Damage on death": PoB lists the skill (WerewolfPackPlayer) with no minionList,
-- so it scored 0. The monster: MonsterVarieties Metadata/Monsters/Werewolves/WerewolfCompanionPlayerSummoned "Werewolf
-- Companion", matched by its name and its death skill GSBaronWolfSummonDeathExplodeMinion (Cold), MEDIUM-HIGH: the
-- export has no MinionType table to follow the skill's MinionType 116 by. Its row, the same in game 27491293 and 27643583:
-- damage and life x1.05, attack time 1.17 s (PoB's attackTime is the game's AttackSpeed / 1000 on all 604 monsters both
-- hold), 5% crit, +-20% spread, evasion +45%, range 9; the resistances of PoB's Court Werewolf (the same resistance rows).
-- Skills: the plain attack and MAASBaronEndgameBasic (the same hit, 30% Maim and 50% Bleed); which it uses how often is in
-- its AI file, not read. The death explosion is NOT in the list: PoB would score it as an attack used nonstop
-- (missing2.werewolf_note says so). How many: skill_werewolf_pack_size (2 at level 1, 3 at 6, 4 at 15, 5 at 25; quality
-- +0.05 a point) as this minion's limit, PoB's own way for the hyenas (skill_hyena_cackle_size: HyenaLimit), which
-- models.minion_alive_count reads.
function bridge.installWerewolfPack()  -- (not a local: the main chunk is at Lua's 200-local limit)
	local skill = data and data.skills and data.minions and data.skillStatMap and data.skills.WerewolfPackPlayer
	if not skill or skill.minionList then  -- (PoB's own, once it has one, is kept)
		return
	end
	data.minions.WerewolfCompanion = {
		name = "Werewolf Companion", monsterTags = { "beast", "Beast_onhit_audio", "fast_movement", "humanoid",
			"mammal_beast", "not_int", "not_str", "red_blood" },
		life = 1.05, damage = 1.05, damageSpread = 0.2, attackTime = 1.17, attackRange = 9, accuracy = 1, critChance = 5,
		baseDamageIgnoresAttackSpeed = true, evasion = 0.45,
		fireResist = -30, coldResist = 0, lightningResist = 0, chaosResist = 0,
		companionFireResist = -30, companionColdResist = 0, companionLightningResist = 0, companionChaosResist = 0,
		baseMovementSpeed = 42, monsterCategory = "Beast", spawnLocation = { }, limit = "WerewolfLimit",
		skillList = { "MeleeAtAnimationSpeed", "MAASBaronEndgameBasic" },
		modList = { },
	}
	if not data.skillStatMap.skill_werewolf_pack_size then
		data.skillStatMap.skill_werewolf_pack_size = { { name = "WerewolfLimit", type = "BASE", flags = 0, keywordFlags = 0 } }
	end
	skill.minionList = { "WerewolfCompanion" }
end

-- (MISSING2 U13, 24 Dec 2026; an UNDERCOUNT to 0) Skittering Stone I / II's and the Bloodforged suffix's minion: PoB lists
-- the three triggered skills with their limit (maximum_hatching_elementals_allowed: ActiveSkitteringStoneLimit) and the
-- "1% increased Damage per 1 Strength" of yours mapped, but no minionList. The monster: MonsterVarieties
-- Metadata/Monsters/Bugbot/BugbotRockyNoEmergePlayerSummoned "Skittering Stone", the same in game 27491293 and 27643583:
-- damage x1, life x1.5, attack time 0.67 s, 5% crit, +-20% spread, armour +60%, range 10, the plain attack; resistances of
-- PoB's Skitter Golem (they don't move its damage). How many fight, and that PoB's own one never counts beside them:
-- missing2.skittering_stones.
function bridge.installSkitteringStone()
	if not (data and data.skills and data.minions) then
		return
	end
	for _, id in ipairs({ "TriggeredSkitteringStonePlayer", "TriggeredSkitteringStonePlayerTwo",
			"TriggeredSkitteringStoneOnSlamPlayer" }) do
		local skill = data.skills[id]
		if skill and not skill.minionList then  -- (PoB's own, once it has one, is kept)
			data.minions.SkitteringStone = data.minions.SkitteringStone or {
				name = "Skittering Stone", monsterTags = { "construct", "medium_movement", "melee", "not_dex", "not_int",
					"physical_affinity", "StaffWood_onhit_audio" },
				life = 1.5, damage = 1, damageSpread = 0.2, attackTime = 0.67, attackRange = 10, accuracy = 1, critChance = 5,
				baseDamageIgnoresAttackSpeed = true, armour = 0.6,
				fireResist = 30, coldResist = 0, lightningResist = 0, chaosResist = 0,
				companionFireResist = 30, companionColdResist = 0, companionLightningResist = 0, companionChaosResist = 0,
				baseMovementSpeed = 41, monsterCategory = "Construct", spawnLocation = { },
				limit = "ActiveSkitteringStoneLimit", skillList = { "MeleeAtAnimationSpeed" }, modList = { },
			}
			skill.minionList = { "SkitteringStone" }
		end
	end
end

-- (META1, R10 1.0; MODEL14's named UNDERCOUNTS) 1.0's companion Meta gems that use their SOCKETED skills, which PoB
-- prices at 0 (probe POE2T24400 on the 1.0 overlay 27335028: Demon Magus + Fireball, Keeper of the Flame + Falling
-- Thunder both TotalDPS 0; PoB has no minion for either and no code reads their stats: checked vendor src for
-- skill_disabled_unless_cloned / used_by_demon_magus / socketed_into_minion: no hit). The pattern is Spirit Vessel's
-- (above): a minion whose skill list is the group's socketed skills of the allowed types, more damage per DIFFERENT
-- socketed skill, and the socketed skills disabled for you. Numbers (game 27340507):
--   Demon Magus: ActiveSkills summon_demon_magus "Summon a Reviving Demon Magus which casts socketed Spells";
--     DemonMagusPlayer damage_+%_final_per_skill_socketed_into_minion_gem 15 (poe2db: "Minion deals 15% more Damage per
--     different socketed Skill"); SupportDemonMagusPlayer requires Spell, excludes Triggered / Persistent / Meta /
--     CreatesMinion / HasUsageCondition / InbuiltTrigger, its stat skill_disabled_unless_cloned (you can't cast them);
--     MonsterVarieties Metadata/Monsters/Companions/DemonMagusPlayerSummoned: LifeMultiplier 300, DamageMultiplier 100,
--     AttackSpeed 1000 ms, AttackCrit 5% (a spell's damage is its own base, so the monster's damage multiplier moves
--     nothing: PoB applies it to minion Attacks only).
--   Keeper of the Flame: ActiveSkills chayula_clone "The Keeper will use socketed Quarterstaff Skills";
--     ChayulaClonePlayer damage_+%_final_per_skill_socketed_into_minion_gem 20, attacks_do_not_cost_mana;
--     ChayulaCloneSupport requires Melee, SupportWeaponRestrictions Quarterstaff, skill_unusable;
--     Metadata/Monsters/SummonedChayulaClone: LifeMultiplier 150, DamageMultiplier 100, AttackSpeed 720 ms, AttackCrit 5%.
--     ASSUMED (MEDIUM): it hits with a monster's base damage as a Quarterstaff (PoB's minion weapon: the ally damage
--     table x 1.0 x attack time), as Spirit Vessel's companion does; its weapon is in no game table.
-- The minion's copy of a socketed skill takes THAT GEM's level and quality as you have them (item +levels included),
-- but no higher than PoB's own minion rule allows (AUDIT90 A67-220): the highest gem level whose levelRequirement the
-- companion's minion level meets (CalcActiveSkill createMinionSkills; a level-20 Magus is minion level 40, which
-- allows Fireball 10: it needs 36 at 10, 41 at 11). The game's squish_dynamic_minion_effects_levels_if_level_insufficient
-- (an implicit stat of DemonMagusPlayer, ChayulaClonePlayer, SpiritVesselPlayer and SquireCompanionPlayer, no
-- description text) says a too-low companion cuts the copies' levels; its exact rule UNVERIFIED: PoB's rule, MEDIUM.
-- Which socketed skill it uses: PoB's minion main skill (the first socketed one, as Spirit Vessel); the companion AI's
-- rotation over several is in no data (RE-CHECK at 1.0, scratch/manager/r10/recheck/META1.md).
-- GAPS, said: the Demon Magus' spell costs are YOURS (parent_pays_for_me, active_skill_minion_mana_cost_+%_final -50:
-- "Cost of Spells cast by Minion are paid by you", 50% less) and NOTHING charges them yet (AUDIT90 A67-221: an
-- OVERCOUNT where Mana is short; a GAP said in the companion's note); Summon Squire (its own equipment) is not here.
-- fits() excludes what the supports exclude (SupportDemonMagusPlayer: Triggered / Persistent / Meta / CreatesMinion /
-- HasUsageCondition / InbuiltTrigger) and holds the Keeper to Quarterstaff skills (ChayulaCloneSupport's
-- SupportWeaponRestrictions), as models.companion_uses does for the search (A67-222: imported groups too).
-- (META1, R10 1.0) Weaver's Trap (WeaverTrapThrowPlayer, the 1.0 overlay's act_dex.lua from game 27335028): "Throws all
-- Socketed Traps at once, expending their cooldowns"; its Throw set carries meta_skill_base_costs_equals_%_total_base_
-- costs_from_all_socketed_skills 70 and its own level cost is 0, so one use costs 70% of the socketed skills' base costs.
-- PoB reads neither the stat nor the meta (checked: the overlay's statMap and vendor src: no reader; probe POE2T24420:
-- each socketed throw charged in full, Fire Trap 51 Mana, Poison Trap 43, Weaver 0). The socketed throws (ThrowsTrap in
-- a group led by Weaver's Trap) take 30% less Cost here, so their sum is the game's 70% (MEDIUM: the game applies the
-- Weaver's own cost modifiers to that sum, here each throw's own; the same where the build's modifiers are global).
-- (META2, research) That a trap the Weaver throws pays NOTHING of its own beyond the 70% stays MEDIUM (UNVERIFIED): the
-- stat's text, "This Skill's base cost is equal to 70% of the base costs of Socketed Skills" (skill_stat_descriptions,
-- game 27353744), and poe2db Weavers_Trap (the same line; "Cost: 0 Mana" for the gem itself) say only what the Weaver
-- costs; neither says the thrown traps are or aren't charged. The hidden support carries no skill_unusable (poe2db
-- the same), so the traps can still be thrown by hand at their own cost. Its cooldown speed runs -9% (level 1) to +10%
-- (level 20); the gem drops at level 13 (+3%, poe2db).
-- PoB already prices the rest right (POE2T24420): each socketed trap at its throw's cooldown rate with the hidden
-- SupportWeaverTrapPlayer's base_cooldown_speed_+% (10 at level 20), and the Weaver's own Throw set deals no damage
-- (SEARCH35's noDamageSets: POE2T24424).
-- (META2, AUDIT93 A67-293, the manager 15:55 / 16:42) THE GAME'S WORDING READ LITERALLY: "This Skill's base cost is
-- equal to 70% of the base costs of Socketed Skills" (meta_skill_base_costs_equals_%_total_base_costs_from_all_socketed_
-- skills): ONE Weaver use costs 70% of the SUM of every socketed trap's base cost, then the use's own cost modifiers.
-- META1's reading charged each throw 70% of its OWN base cost; the main trap's (PoB's ManaPerSecondCost, which the Mana
-- cap and the cost readers take) left the other socketed traps' costs uncharged (the side-spend readers skip the main
-- group): an OVERCOUNT where Mana binds, larger since META2's weaver_merge puts traps with different cooldowns in one
-- group. Now each socketed throw also carries the OTHER socketed throws' level costs as <Resource>CostBase (CalcOffence
-- 2231 adds it to the base before the supports' multiplier, INC and MORE), so a throw's cost is 70% of the sum x its
-- own cost modifiers: the Weaver use's are taken as the main throw's (the same supports and global lines; a support
-- that can't support one of the traps, or a line naming one trap, differs: MEDIUM). The use rate stays the main
-- throw's (one Weaver press throws them all). UNVERIFIED (not in-game tested; poe2db Weavers_Trap carries the same
-- line). "Base cost" here is the level table's cost (as PoB's own base), the supports' multiplier then applied to the
-- sum, which equals MECH140's Animus reading (base x multiplier, summed) where the traps share the group's supports.
-- The other reading (each throw 70% of its own) is the result note's row (models.weaver_cost_notes) via useRates'
-- weaverOwnShare. Costs are summed per env: a throw rebuilt in a copied env (CalcActiveSkill copyActiveSkill) sees only
-- the throws built in it (its own: the old reading there).
function bridge.weaverLevelCosts(activeSkill)  -- (not a local: the main chunk is at Lua's 200-local limit)
	local effect = activeSkill.activeEffect
	local grantedEffect = effect and effect.grantedEffect
	local level = effect and (effect.grantedEffectLevel
		or (grantedEffect and grantedEffect.levels and grantedEffect.levels[effect.level]))
	local out = { }
	for resource, value in pairs(level and level.cost or { }) do
		local cost = data.costs and data.costs[resource]
		if type(value) == "number" and cost then
			out[resource] = value / (cost.Divisor or 1)
		end
	end
	return out
end

function bridge.weaverSumCosts(env, activeSkill)
	if not (env and activeSkill.socketGroup and activeSkill.skillModList) then
		return
	end
	env.weaverThrows = env.weaverThrows or { }
	local list = env.weaverThrows[activeSkill.socketGroup] or { }
	env.weaverThrows[activeSkill.socketGroup] = list
	for k = #list, 1, -1 do  -- (a rebuilt throw: its old mod list is gone)
		if list[k].skill == activeSkill then
			table.remove(list, k)
		end
	end
	table.insert(list, { skill = activeSkill, costs = bridge.weaverLevelCosts(activeSkill), mods = { } })
	local total = { }
	for _, entry in ipairs(list) do
		for resource, value in pairs(entry.costs) do
			total[resource] = (total[resource] or 0) + value
		end
	end
	for _, entry in ipairs(list) do
		for resource, value in pairs(total) do
			local mod = entry.mods[resource]
			if not mod then
				mod = modLib.createMod(resource .. "CostBase", "BASE", 0,
					"Weaver's Trap: the other socketed traps' base costs (one use pays 70% of their sum)")
				entry.mods[resource] = mod
				entry.skill.skillModList:AddMod(mod)
			end
			mod.value = value - (entry.costs[resource] or 0)
		end
		local mana = total.Mana or 0
		entry.skill.weaverOwnShare = mana > 0 and (entry.costs.Mana or 0) / mana or nil
	end
end

function bridge.installWeaverTrapCost()
	if bridge.weaverTrapCost or not (data and data.skills and data.skills.WeaverTrapThrowPlayer) then
		return
	end
	bridge.weaverTrapCost = 70
	for _, set in ipairs(data.skills.WeaverTrapThrowPlayer.statSets or { }) do
		for _, row in ipairs(set.constantStats or { }) do
			if row[1] == "meta_skill_base_costs_equals_%_total_base_costs_from_all_socketed_skills" then
				bridge.weaverTrapCost = row[2]
			end
		end
	end
	local calcs = require("Modules.CalcBase")
	local buildModList = calcs.buildActiveSkillModList
	calcs.buildActiveSkillModList = function(env, activeSkill, ...)
		local results = { buildModList(env, activeSkill, ...) }
		local effect = activeSkill and activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
		local types = activeSkill and activeSkill.skillTypes or { }
		if effect and effect.id ~= "WeaverTrapThrowPlayer" and types[SkillType.ThrowsTrap] and activeSkill.socketGroup
				and activeSkill.skillModList then
			for _, gem in ipairs(activeSkill.socketGroup.gemList or { }) do
				local granted = (gem.gemData and gem.gemData.grantedEffect) or gem.grantedEffect
				if gem.enabled ~= false and granted and granted.id == "WeaverTrapThrowPlayer" then
					activeSkill.skillModList:NewMod("Cost", "MORE", bridge.weaverTrapCost - 100,
						"Weaver's Trap: its use costs " .. bridge.weaverTrapCost .. "% of the socketed skills' base costs")
					bridge.weaverSumCosts(env, activeSkill)
					break
				end
			end
		end
		return unpack(results)
	end
end

-- (META2, R10 1.0) Summon Squire (the Knight; game 27353744): SquireCompanionPlayer "Summon a Reviving Companion to aid
-- you in combat. Your Squire can be given equipment in the Skills Panel and will use socketed Skills". PoB has no minion
-- for it (the overlay's entry has no minionList, Minions.lua no Squire): it priced 0, an UNDERCOUNT. Its lines
-- (squire_companion.lua; poe2db Summon_Squire, the same text): "Squire is one level lower than you"
-- (mercenary_companion_level_equals_player_level_minus_1: YOUR level - 1; checked: game stat + poe2db header; not
-- in-game tested. AUDIT93 A67-295, RESEARCH112: poe2db's "40 at gem 20" is its generic minion-level column, which
-- this stat overrides; the gem level only raises its attributes); "Can only use Non-Talisman Melee Martial
-- Weapons / Can only use Melee Attacks, Warcries and Marks / Cannot use Skills granted by Equipment"; "Squire deals 20%
-- more Damage for each different Skill they have used in the past 8 seconds" (dynamic_minion_skills_used_in_8_seconds_
-- damage_+%_final; it does NOT carry the Magus' per-socketed-skill stat); "Squire takes 80% less Damage"; +30% to all
-- Elemental Resistances; attributes from its level and +25 per socketed gem of that attribute (for its gear's
-- requirements: they move no damage here). SquireCompanionSupport requires Melee / Warcry / Mark, excludes
-- InbuiltTrigger / SummonsTotem, skill_unusable (you can't use them). MonsterVarieties Metadata/Monsters/Companions/
-- SquirePlayerSummoned: DamageMultiplier 45, LifeMultiplier 10, AttackSpeed 1000 ms, no skills of its own.
-- ASSUMED (MEDIUM-LOW, labelled in models' note): its weapon is a copy of your main-hand weapon where that is one it may
-- wield, a STAND-IN for its own weapon (RESEARCH113: the Squire has its own gear, so a second weapon is bought for it); its own equipment is chosen in the Skills Panel and the search can't pick
-- it yet (a FOR item). Where yours is not one (a bow, crossbow, wand, sceptre, caster staff, talisman, focus, trap tool)
-- it is taken as UNARMED (its monster damage x0.45; a skill naming its weapons doesn't fit: a lower bound). Its off-hand
-- and armour aren't read (the low side). The 20% more per different skill: each different socketed skill that fits
-- taken as used within 8 s (MEDIUM: the companion's rotation is in no data); its Command skills' own uses (Rapid
-- Reposition, Bolstered Bulwark, Fervent Cry: commanded innate skills) aren't counted (UNVERIFIED, the low side).
function bridge.installSocketCompanions()
	if bridge.socketCompanions or not (data and data.skills and data.minions) then
		return
	end
	-- the 1.0 melee martial weapon types (Data/Bases: no Claw base in 1.0; a Quarterstaff is Staff / Warstaff)
	local SQUIRE_WEAPONS = { ["One Hand Mace"] = true, ["Two Hand Mace"] = true, ["One Hand Sword"] = true,
		["Two Hand Sword"] = true, ["One Hand Axe"] = true, ["Two Hand Axe"] = true, Dagger = true, Spear = true,
		Flail = true, Staff = true, Claw = true }
	bridge.socketCompanions = { }
	local kinds = {
		DemonMagusPlayer = { minion = "DemonMagusMeta", types = { "Spell" }, more = 15, label = "Demon Magus",
			reason = "Socketed in Demon Magus: only its Magus casts it",
			data = { name = "Demon Magus", monsterTags = { "demon", "caster" }, life = 3, damage = 1, damageSpread = 0.2,
				attackTime = 1, attackRange = 80, accuracy = 1, critChance = 5, baseDamageIgnoresAttackSpeed = true,
				weaponType1 = "None", monsterCategory = "Demon" } },
		ChayulaClonePlayer = { minion = "KeeperOfTheFlameMeta", types = { "Melee" }, weapon = "Staff", more = 20, label = "Keeper of the Flame",
			reason = "Socketed in Keeper of the Flame: only the Keeper uses it",
			data = { name = "Keeper of the Flame", monsterTags = { "human" }, life = 1.5, damage = 1, damageSpread = 0,
				attackTime = 0.72, attackRange = 6, accuracy = 1, critChance = 5, weaponType1 = "Staff",
				baseDamageIgnoresAttackSpeed = true } },  -- (AUDIT91 A67-237: MonsterTypes SummonedChayulaClone has it)
		-- (META2) Summon Squire: see the note above installSocketCompanions. `moreStat`: its more is per different skill USED in 8 s
		SquireCompanionPlayer = { minion = "SquireMeta", types = { "Melee", "Warcry", "Mark" }, squire = true, more = 20,
			moreStat = "dynamic_minion_skills_used_in_8_seconds_damage_+%_final", label = "Squire",
			exclude = { "InbuiltTrigger", "SummonsTotem" }, reason = "Socketed in Summon Squire: only your Squire uses it",
			data = { name = "Squire", monsterTags = { "human" }, life = 0.1, damage = 0.45, damageSpread = 0.2,
				attackTime = 1, attackRange = 6, accuracy = 1, critChance = 5, weaponType1 = "None" } },
	}
	for id, kind in pairs(kinds) do
		local skill = data.skills[id]
		if skill then
			for _, set in ipairs(skill.statSets or { }) do  -- the game's own "more per socketed skill" where it has one
				for _, row in ipairs(set.constantStats or { }) do
					if row[1] == (kind.moreStat or "damage_+%_final_per_skill_socketed_into_minion_gem") then
						kind.more = row[2]
					end
				end
			end
			local entry = kind.data
			entry.fireResist, entry.coldResist, entry.lightningResist, entry.chaosResist = 0, 0, 0, 0
			entry.companionFireResist, entry.companionColdResist = 0, 0
			entry.companionLightningResist, entry.companionChaosResist = 0, 0
			entry.baseMovementSpeed, entry.spawnLocation = 37, { }
			entry.monsterCategory = entry.monsterCategory or "Humanoid"
			entry.skillList, entry.modList = { }, { }
			data.minions[kind.minion] = entry
			skill.minionList = { kind.minion }
			bridge.socketCompanions[id] = kind
			bridge.socketCompanions[kind.minion] = kind
		end
	end
	local function companionOf(group)
		for _, gem in ipairs(group and group.gemList or { }) do
			local effect = (gem.gemData and gem.gemData.grantedEffect) or gem.grantedEffect
			if effect and gem.enabled ~= false and bridge.socketCompanions[effect.id] then
				return bridge.socketCompanions[effect.id], effect.id
			end
		end
	end
	local function fits(kind, effect)
		if not effect or effect.support or not effect.skillTypes or bridge.socketCompanions[effect.id] then
			return false
		end
		if not kind.squire and (effect.skillTypes[SkillType.Meta] or effect.skillTypes[SkillType.Persistent]
			or effect.skillTypes[SkillType.CreatesMinion] or effect.skillTypes[SkillType.Triggered]
			or effect.skillTypes[SkillType.HasUsageCondition] or effect.skillTypes[SkillType.InbuiltTrigger]) then
			return false
		end
		for _, name in ipairs(kind.exclude or { }) do  -- (META2) SquireCompanionSupport's own excludes, in place of the above
			if SkillType[name] and effect.skillTypes[SkillType[name]] then
				return false
			end
		end
		local weapon = kind.weapon
		if kind.squire then  -- (META2) the Squire's weapon: a copy of yours where it may wield it, else none
			weapon = bridge.squireWeapon or "None"
		end
		if weapon then  -- (A67-222) the Keeper: a skill that names its weapons must allow a Quarterstaff
			local weapons = effect.weaponTypes
			if weapons and next(weapons) and not weapons[weapon] then
				return false
			end
		end
		for _, name in ipairs(kind.types) do
			if effect.skillTypes[SkillType[name]] then
				return true
			end
		end
		return false
	end
	bridge.socketCompanionFits = fits
	local calcs = require("Modules.CalcBase")
	local create = calcs.createMinionSkills
	calcs.createMinionSkills = function(env, activeSkill)
		local minion = activeSkill.minion
		local kind = minion and bridge.socketCompanions[minion.type]
		if not (kind and activeSkill.socketGroup) then
			return create(env, activeSkill)
		end
		local ids, seen, levels = { }, { }, { }
		for _, gem in ipairs(activeSkill.socketGroup.gemList or { }) do
			local effect = gem.enabled ~= false and ((gem.gemData and gem.gemData.grantedEffect) or gem.grantedEffect)
			if effect and fits(kind, effect) and not seen[effect.id] then
				seen[effect.id] = true
				ids[#ids + 1] = effect.id
				levels[effect.id] = { level = gem.level or 1, quality = gem.quality or 0 }
			end
		end
		-- your own (disabled) copy of the gem carries its level with item / passive +levels: take that where found
		for _, other in ipairs(env.player.activeSkillList or { }) do
			local effect = other.activeEffect
			if other.socketGroup == activeSkill.socketGroup and effect and levels[effect.grantedEffect.id] then
				levels[effect.grantedEffect.id] = { level = effect.level, quality = effect.quality }
			end
		end
		minion.minionData.skillList = ids
		local plain = calcs.createActiveSkill
		calcs.createActiveSkill = function(effect, ...)
			local want = effect and effect.grantedEffect and levels[effect.grantedEffect.id]
			-- (AUDIT90 A67-220: the socketed gem's level, but no higher than PoB's minion rule allows, which has set
			-- effect.level already: the highest level whose requirement the companion's minion level meets,
			-- CalcActiveSkill 1171-1176. The game's squish_dynamic_minion_effects_levels_if_level_insufficient on all
			-- four companions says a too-low companion cuts the copies' levels; its exact rule UNVERIFIED, MEDIUM)
			if want and effect.grantedEffect.levels and effect.grantedEffect.levels[want.level] then
				effect.level, effect.quality = math.min(want.level, effect.level or want.level), want.quality
			end
			return plain(effect, ...)
		end
		local ok, err = pcall(create, env, activeSkill)
		calcs.createActiveSkill = plain
		if not ok then
			error(err)
		end
		for _, minionSkill in ipairs(minion.activeSkillList) do
			if #ids == 0 then  -- nothing socketed: it does nothing (PoB would give it a basic hit)
				minionSkill.skillModList:NewMod("Damage", "MORE", -100, kind.label .. ": no socketed skill")
			else
				minionSkill.skillModList:NewMod("Damage", "MORE", kind.more * #ids, kind.label .. ": per different socketed skill")
			end
			if kind.squire then  -- (ITEMS22) the Squire's own gear (bridge.setSquireGear): its items' mods on its skills
				for _, slotName in ipairs(bridge.squireGearSlots or { }) do
					for _, mod in ipairs(bridge.squireGear[slotName].mods) do
						minionSkill.skillModList:AddMod(mod)
					end
				end
			end
		end
	end
	local buildModList = calcs.buildActiveSkillModList
	calcs.buildActiveSkillModList = function(env, activeSkill)
		local squire = data.skills.SquireCompanionPlayer
		if squire and env.player then
			-- (META2) per calculation: your weapon, if the Squire may wield it, is its copy (PoB's minionUses with no
			-- item set: CalcActiveSkill uses env.player.weaponData1, CalcPerform adds the item's mods to the minion)
			local item = env.player.itemList and env.player.itemList["Weapon 1"]
			local base = item and item.base
			local kindName = base and base.type
			if kindName == "Staff" then
				kindName = (base.subType == "Warstaff") and "Staff" or nil
			end
			bridge.squireWeapon = kindName and SQUIRE_WEAPONS[kindName] and kindName or nil
			squire.minionUses = bridge.squireWeapon and { ["Weapon 1"] = true } or nil
			if env.build and not env.squireLevelMod then  -- "Squire is one level lower than you"
				env.squireLevelMod = true
				env.modDB:NewMod("SkillData", "LIST", { key = "minionLevel",
					value = math.max(1, (env.build.characterLevel or 1) - 1) }, "Summon Squire: one level lower than you",
					{ type = "SkillId", skillId = "SquireCompanionPlayer" })
			end
		end
		buildModList(env, activeSkill)
		if activeSkill.actor ~= env.player or not activeSkill.socketGroup then
			return
		end
		local kind = companionOf(activeSkill.socketGroup)
		local effect = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
		if kind and fits(kind, effect) then
			local flags = env.mode == "CALCS" and activeSkill.activeEffect.statSetCalcs.skillFlags
				or activeSkill.activeEffect.statSet.skillFlags
			flags.disable = true
			activeSkill.disableReason = kind.reason
		end
	end
end

-- Augments socketed in the equipment (COV-B, COVB3), for the lines PoB parses with a multiplier it never sets:
-- Idolatry's "per Idol in your Equipment" / "per non-Idol Augment in your Equipment" (Multiplier IdolsInEquipment,
-- NonIdolAugmentsInEquipment) and the Carved Majesty rune's "+3 to Spirit per Idol socketed in your Equipment".
-- Counted from the items of each calculation (what-ifs included), as PoB reads sockets (Item:BuildModList: runes
-- 1..itemSocketCount, "None" empty). An augment is an Idol when its ModRunes entry is of type "Idol"; every other
-- socketed augment (Rune, SoulCore, AbyssalEye, and the Raven-Touched Shard, type CongealedMist) is non-Idol: the
-- game's KeywordPopups "Augment" is "items which can be placed into Augment sockets" and names Runes, Soul Cores,
-- Abyssal Eyes and Idols as augments. The shard is ASSUMED to count (it goes in an augment socket; no game text
-- says either way). Only the active weapon set's items are in PoB's item list: a swap set's augments aren't
-- counted (UNVERIFIED whether the game counts them).
-- (COV42) Runes alone, for Emergent Possibility's "Gain 1% of Damage as Extra Damage of a random Element per Rune
-- Socketed in Equipped Items" (game stat non_skill_base_all_damage_%_to_gain_as_random_element_per_socketed_rune,
-- SoulCoreStats 362; the game's own count is num_socketed_runes, SoulCoreTypes Rune's SocketedStat): Multiplier
-- RunesInEquipment counts the socketed augments whose ModRunes entry is of type "Rune" (SoulCores.Type 0, 221 rows in
-- game 26650308, the 213 live ones all in PoB's data), not Soul Cores, Idols, Abyssal Eyes or Congealed Mist, which
-- NonIdolAugmentsInEquipment also counts (an OVERCOUNT for this line). The rune carrying the line counts itself.
local function setAugmentCounts(env)
	local modDB = env and env.modDB
	if not modDB or not env.player then
		return
	end
	local idols, others, runeCount = 0, 0, 0
	local runes = data.itemMods and data.itemMods.Runes or { }
	for _, item in pairs(env.player.itemList or { }) do
		if type(item) == "table" and item.runes then
			for i = 1, item.itemSocketCount or 0 do
				local name = item.runes[i]
				if name and name ~= "None" then
					local isIdol, isRune = false, false
					for _, entry in pairs(runes[name] or { }) do
						if type(entry) == "table" and entry.type == "Idol" then
							isIdol = true
						elseif type(entry) == "table" and entry.type == "Rune" then
							isRune = true
						end
					end
					if isRune then
						runeCount = runeCount + 1
					end
					if isIdol then
						idols = idols + 1
					else
						others = others + 1
					end
				end
			end
		end
	end
	modDB.multipliers["IdolsInEquipment"] = idols
	modDB.multipliers["NonIdolAugmentsInEquipment"] = others
	-- (COV43; RESEARCH32 R32-5, MEDIUM-HIGH: patch 0.5.4 fixed Runes tattooed with Martial Artist's Runic Meridians to
	-- "count towards the total number of Runes you had socketed") plus the Runes in the character rune slots, counted
	-- when PoB socketed them (its SocketRunesOnCharacter flag) by the initEnv wrapper (characterRuneCount)
	if env.bridgeCharacterRunes and modDB:Flag(nil, "SocketRunesOnCharacter") then
		runeCount = runeCount + env.bridgeCharacterRunes
	end
	modDB.multipliers["RunesInEquipment"] = runeCount
end

-- (COV44) Necromantic Talisman granted by an equipped item (Flesh Crucible's keystone variant / its Vaal Cultivation
-- outcome: a Keystone LIST mod). PoB moves the Amulet's mods to the minions only when node 39935 itself is allocated
-- (CalcSetup 1549: env.allocNodes[39935]), so with the item's Talisman the Amulet stayed on the player (probe POE2T3918:
-- Life 1470 -> 1523 with a "+50 to maximum Life" Amulet; 1575 either way with the node). Returns the tree's node when an
-- active item (a what-if's replacement included; a jewel only in an allocated socket) grants it and the node isn't
-- allocated; the initEnv wrapper puts that node in spec.allocNodes for the call, so PoB's own Talisman code runs. The
-- node's own mods are its keystone mod (deduplicated by mergeKeystones' keystonesAdded) and its line, which parses to
-- nothing (ModCache 5611).
local function grantedTalismanNode(override)
	local spec = build and build.spec
	local node = spec and spec.nodes and spec.nodes[39935]
	if not node or node.dn ~= "Necromantic Talisman" or spec.allocNodes[39935] then
		return nil
	end
	for slotName, slot in pairs(build.itemsTab.slots) do
		local item = slot.selItemId and build.itemsTab.items[slot.selItemId]
		if override and override.repSlotName == slotName then
			item = override.repItem
		end
		local socket = slot.nodeId and spec.nodes[slot.nodeId]
		local socketOn = not slot.nodeId or (spec.allocNodes[slot.nodeId] and not (override and override.removeNodes
			and override.removeNodes[socket])) or (override and override.addNodes and socket and override.addNodes[socket])
		if item and not slot.inactive and socketOn then
			for _, mod in ipairs(item.modList or { }) do
				if mod.name == "Keystone" and mod.value == "Necromantic Talisman" then
					return node
				end
			end
		end
	end
	return nil
end

-- Runes (ModRunes type "Rune") in the character rune slots (Runic Meridians), with a what-if's replaced slot as PoB's
-- CalcSetup 1195-1207 reads it (override.repSlotName / repRune); 0 without the slots
local function characterRuneCount(override)
	local slots = build and build.itemsTab and build.itemsTab.runeSlots
	if not slots then
		return 0
	end
	local runes = data.itemMods and data.itemMods.Runes or { }
	local count = 0
	for slotName, slot in pairs(slots) do
		local rune = slot.GetSelValue and slot:GetSelValue()
		if override and slotName == override.repSlotName then
			rune = override.repRune
		end
		local name = rune and rune.name
		if name and name ~= "None" then
			for _, entry in pairs(runes[name] or { }) do
				if type(entry) == "table" and entry.type == "Rune" then
					count = count + 1
					break
				end
			end
		end
	end
	return count
end

-- "Your Critical Hit Chance cannot be Rerolled" (Maligaro's Virtuosity; MECH53, an OVERCOUNT). KeywordPopups RerollCrit
-- (game 26476662): "Any mechanic where the calculation of a single Hit would roll Critical Hit Chance more than once is
-- considered to be Rerolling. This includes anything that makes Critical Hit Chance Lucky, Unlucky, Bifurcated, or
-- Inevitable." PoB leaves the line unparsed (ModCache.lua 9961: nil) and keeps the FLAG mods CritChanceLucky / BifurcateCrit
-- (also from SkillStatMap 1037's attacks_roll_crits_twice) / InevitableCriticalHits (CalcOffence 3900-3925). FLAG mods
-- can't be cancelled by adding mods, and perform rebuilds each skill's mod list (CalcPerform 1205), so the player's mod
-- stores answer false for the three flags while an equipped item holds the line (wrapped Flag on the ModList / ModDB
-- classes: methods are copied into each class, Common.lua newClass). Minions keep theirs: "Your" is the player's chance.
-- (PoB has no "Unlucky crit" flag: checked grep CritChanceUnlucky in its Modules and Data, none.) Any item holding the
-- line counts, not one named unique: matched by its text.
local REROLL_CRIT_FLAGS = { CritChanceLucky = true, BifurcateCrit = true, InevitableCriticalHits = true }
local noCritRerollDB = nil -- the player's modDB while the line is equipped, for the perform running now
local function isPlayerStore(store)
	local depth = 0
	while store and depth < 8 do
		if store == noCritRerollDB then
			return true
		end
		store = store.parent
		depth = depth + 1
	end
	return false
end
-- (GEM40; the manager's ruling 24 Nov 14:09 on GEM39's proposal; widened to EVERY name by MODEL20, the manager's ruling
-- 12 Dec 07:30 on RECHECK2 turn 6) PoB rounds each mod layer's product of MORE mods to two decimals (ModDB / ModList
-- MoreInternal and MoreInternalMulti: round(product, 2) a name, per layer, or its highPrecisionMods floor; PoB PR #4641,
-- 2022, from PoE1 tooltip screenshots of one flask, "as done ingame"; unsettled for PoE2 damage: RESEARCH R59). Our
-- models' MORE lines (source "Assumption...") are computed factors, so rounding them moves a build by up to 0.005 / the
-- layer's product: under 0.5% vanishes, 0.5%+ becomes 1% (GEM39's probe POE2T7330: Hailstorm Rounds' x0.22494 read as
-- 0.22, +2.24% when exact; GGG6's CI Stun Threshold; RECHECK2's close calls). GEM40 kept "DPS" exact only; Damage (read
-- through MoreInternalMulti with its type names), Speed, Duration, StunThreshold, ... stayed rounded. Now, on any name,
-- a layer holding one of our MORE lines keeps PoB's own mods' rounding exactly as PoB does it (per name, the precision
-- carried across names as MoreInternalMulti does) and multiplies ours in exact; a layer with none of ours goes to PoB's
-- own function untouched (the same answer, and the fast path).
local moreRoundInstalled = false
local function installExactDpsMore()
	if moreRoundInstalled or not common or not common.classes then
		return
	end
	local function ours(mod)
		return mod.type == "MORE" and type(mod.source) == "string" and mod.source:sub(1, 10) == "Assumption"
	end
	local function holdsOurs(isDB, self, modName)
		if isDB then
			local modList = self.mods[modName]
			for i = 1, modList and #modList or 0 do
				if ours(modList[i]) then
					return true
				end
			end
			return false
		end
		for i = 1, #self do
			local mod = self[i]
			if mod.name == modName and ours(mod) then
				return true
			end
		end
		return false
	end
	local function value(isDB, mod, context, cfg, limits)
		if mod[1] then
			if isDB then
				return context:EvalMod(mod, cfg, limits) or 0
			end
			return context:EvalMod(mod, cfg) or 0
		end
		return mod.value or 0
	end
	local function layer(isDB, self, context, cfg, flags, keywordFlags, source, names, count)
		local result, exact, precision, limits = 1, 1, nil, isDB and { } or nil
		for k = 1, count do
			local modName, own = names[k], 1
			local modList = isDB and self.mods[modName] or self
			for i = 1, modList and #modList or 0 do
				local mod = modList[i]
				if (isDB or mod.name == modName) and mod.type == "MORE" and AND64(flags, mod.flags) == mod.flags
						and MatchKeywordFlags(keywordFlags, mod.keywordFlags)
						and (not source or mod.source:match("[^:]+") == source) then
					local v = value(isDB, mod, context, cfg, limits)
					if ours(mod) then
						exact = exact * (1 + v / 100)
					else
						own = own * (1 + v / 100)
						local p = data.highPrecisionMods[mod.name] and data.highPrecisionMods[mod.name][mod.type]
						if precision then
							precision = math.max(precision, p or precision)
						else
							precision = p
						end
					end
				end
			end
			if precision then
				local power = 10 ^ precision
				result = math.floor(result * own * power) / power
			else
				result = result * round(own, 2)
			end
		end
		return result * exact
	end
	for _, className in ipairs({ "ModList", "ModDB" }) do
		local class = common.classes[className]
		if class and class.MoreInternal and class.MoreInternalMulti then
			local single, multi = class.MoreInternal, class.MoreInternalMulti
			local isDB = className == "ModDB"
			class.MoreInternal = function(self, context, cfg, flags, keywordFlags, source, modName)
				if not holdsOurs(isDB, self, modName) then
					return single(self, context, cfg, flags, keywordFlags, source, modName)
				end
				local result = layer(isDB, self, context, cfg, flags, keywordFlags, source, { modName }, 1)
				if self.parent then
					result = result * self.parent:MoreInternal(context, cfg, flags, keywordFlags, source, modName)
				end
				return result
			end
			class.MoreInternalMulti = function(self, context, cfg, flags, keywordFlags, source, argCount, n1, n2, n3, n4, n5, n6, n7, n8)
				local names = { n1, n2, n3, n4, n5, n6, n7, n8 }
				local held = false
				for k = 1, argCount do
					if holdsOurs(isDB, self, names[k]) then
						held = true
						break
					end
				end
				if not held then
					return multi(self, context, cfg, flags, keywordFlags, source, argCount, n1, n2, n3, n4, n5, n6, n7, n8)
				end
				local result = layer(isDB, self, context, cfg, flags, keywordFlags, source, names, argCount)
				if self.parent then
					result = result * self.parent:MoreInternalMulti(context, cfg, flags, keywordFlags, source, argCount,
						n1, n2, n3, n4, n5, n6, n7, n8)
				end
				return result
			end
		end
	end
	moreRoundInstalled = true
end
local critRerollInstalled = false
local function installNoCritReroll()
	if critRerollInstalled or not common or not common.classes then
		return
	end
	for _, className in ipairs({ "ModList", "ModDB" }) do
		local class = common.classes[className]
		if class and class.Flag then
			local flag = class.Flag
			class.Flag = function(self, cfg, ...)
				if noCritRerollDB and isPlayerStore(self) then
					local n = select("#", ...)
					local kept = { }
					for i = 1, n do
						local name = select(i, ...)
						if not REROLL_CRIT_FLAGS[name] then
							kept[#kept + 1] = name
						end
					end
					if #kept == 0 then
						return false
					elseif #kept < n then
						return flag(self, cfg, unpack(kept))
					end
				end
				return flag(self, cfg, ...)
			end
		end
	end
	critRerollInstalled = true
end
local function setNoCritReroll(env)
	noCritRerollDB = nil
	if not env or not env.modDB or not env.player then
		return
	end
	for _, item in pairs(env.player.itemList or { }) do
		if type(item) == "table" then
			for _, lines in ipairs({ item.explicitModLines or { }, item.implicitModLines or { } }) do
				for _, modLine in ipairs(lines) do
					-- (MECH88; COV42's routed item) PoB's own variant test (Item.lua 1336: the selected variant, alt variants,
					-- variant groups and versions), as sourceLines uses; the plain variantList check missed alt variants
					local inVariant
					if item.CheckModLineVariant then
						inVariant = item:CheckModLineVariant(modLine)
					else
						inVariant = not item.variant or not modLine.variantList or modLine.variantList[item.variant]
					end
					if inVariant and type(modLine.line) == "string"
						and modLine.line:lower():find("critical hit chance cannot be rerolled", 1, true) then
						noCritRerollDB = env.modDB
						return
					end
				end
			end
		end
	end
end

-- The boss's Slow taken (MECHD2; MECH-D's bosses.Boss.slow_taken). The game's Slow (KeywordPopups "Slow"): "Slows are
-- always multiplicative with each other ... 50% less Slow effect on Unique monsters ... monsters cannot be slowed below
-- 25% of their base speed"; Chill and Temporal Chains are Slows (KeywordPopups "Chill", "TemporalChains"). PoB's boss
-- presets add SlowEffectOnSelf MORE -50 (ConfigOptions.lua, MonsterUnique11 slow_potency_+%_final_from_rarity) but
-- nothing in PoB reads it (checked: grep SlowEffectOnSelf over PoB's src/: only ConfigOptions.lua and ModJewel.lua's
-- affix text), and calcs.actionSpeedMod sums Slows in full and additively: the boss acted slower than in game, so
-- enemySkillTime (its hit rate: survival time, boss_hits, every "when hit" model) was overstated. For an actor with a
-- SlowEffectOnSelf MORE, each negative ActionSpeed mod (Freeze excepted: a stop, not a Slow) and the capped Temporal
-- Chains sum count at that potency, multiplied together, floored at 25%; any other actor keeps PoB's own function.
-- A Chill counts once, the strongest: PoB adds a configured Chill to the boss twice (two -30 rows for a 30% Chill,
-- summed to -60: a probe, 12 Nov), and a target carries one Chill (KeywordPopups "Debuff": "Unless otherwise stated,
-- Debuffs of the same type do not stack - only the copy with the strongest effect applies"; "Ailments" lists Chill).
-- Temporal Chains' slow takes both the curse halving (CurseEffectOnSelf) and this one: both are target-side terms, which
-- multiply with the applier's magnitudes (KeywordPopups BuffMagnitude; RESEARCH36 R36-21, MEDIUM for this part).
-- Freeze (MECH55, MECHD3's note): PoB's Freeze row is a steady -70% action speed (CalcPerform 767-770) whenever the
-- Frozen box is on, so the boss hit at 0.3x its rate all fight whatever its Frozen share. The game's Freeze is a stop
-- (KeywordPopups "Freeze": a Frozen target can't act) for the share of the fight it lasts: with the share the conditions
-- resolver writes (config input mechFreezeShare, conditions.FREEZE_SHARE_INPUT: the Frozen box's uptime) the speed is
-- x (1 - share), the fight average (an UNDERCOUNT of the boss's hits below a 70% share, an overcount above it, before).
-- Without it, PoB's row as before.
-- Stacking Chills (MECH84; MECH83's question, probed in POE2T4043): with "Targets can be affected by two of your Chills
-- at the same time" (PoB's ChillCanStack), CalcPerform 3281-3287 sets CurrentChill (the Chill x the stacks, its
-- ChillStacks box capped at ChillStacksMax) but adds its stacked ActionSpeed row only in its breakdown pass. The boss is
-- still slowed by one Chill (the "Is the enemy Chilled?" box's own row: probe, a Frostbolt build, enemySkillTime 0.51 ->
-- 0.68 s Chilled, with or without the line and at 2 stacks), so MECH83's "no Chill slow at all" is refuted; the second
-- Chill's Slow was missing (an UNDERCOUNT of the boss's Slow). Here, with ChillCanStack and a Chill row, each stack past
-- the first counts as another Chill Slow of the same size, multiplied with the rest (KeywordPopups Slow: "always
-- multiplicative"; the line's own "affected by two of your Chills" overrides the Debuff rule that same-type Debuffs
-- don't stack; MEDIUM).
-- Slow Magnitude (MECH94; models.SLOW_MAGNITUDE's note): "Debuffs you inflict have N% increased Slow Magnitude"
-- reaches the player's modDB as MECH_SLOW_MAGNITUDE INC (PoB parses none of it); each Slow the build puts on the
-- boss (the Chill, held at its maximum; Temporal Chains, before its cap; the other negative ActionSpeed rows; not
-- Freeze, a stop) is scaled by (1 + N%) before the potency and the floor.
-- (MECH95) The Chill's hold at its maximum: RESEARCH36 R36-20 (MEDIUM; checked: KeywordPopups Chill "a default maximum
-- of 50%", SlowMagnitudeModifier "scales only the specific Magnitude that slows the target"; only the "Your Chills can
-- Slow targets by up to a maximum of N%" overrides, PoB's ChillMax, lift it; no source or test says otherwise).
-- Temporal Chains (MECH95, RESEARCH36 R36-21, HIGH; an OVERCOUNT of the boss's Slow before, defence only): its curse
-- magnitude and slow magnitude ADD (GGG corrected the 0.2.0 notes on 3 Apr 2025, "Old: ... multiplicative" -> "New:
-- ... additive with each other for Temporal Chains"; KeywordPopups BuffMagnitude: an applier's magnitude modifiers sum,
-- and multiply with the target's effect terms). PoB's TemporalChainsActionSpeed is already x(1 + the curse's INC)
-- (CalcPerform 2503-2510: CurseEffect INC + the enemy's CurseEffectOnSelf INC, x its MORE terms), so the Slow
-- Magnitude enters as (1 + c + s) / (1 + c). No Temporal Chains skill found (the curse from elsewhere): c read as 0,
-- which is the multiplied reading (the higher Slow, said in the code).
local FREEZE_SHARE_INPUT = "mechFreezeShare"
local bossSlowInstalled = false

-- (MECH95, the note above) the INC PoB scaled Temporal Chains' curse by (CalcPerform 2503), or nil
local function chainsCurseInc(player, enemyDB)
	for _, skill in ipairs(player.activeSkillList or { }) do
		local effect = skill.activeEffect and skill.activeEffect.grantedEffect
		if effect and effect.name == "Temporal Chains" and skill.skillModList then
			return skill.skillModList:Sum("INC", skill.skillCfg, "CurseEffect") + enemyDB:Sum("INC", nil, "CurseEffectOnSelf")
		end
	end
	return nil
end
-- (MECHC103, R10, 1.0.0 line 279: The Biting Gale's DEFENCE side; MECH148's conditions.BITING_GALE note) "Deflect all
-- Hits you take while you have Endurance Charges": PoB 0.5 has no such line, and its Deflect chance comes from Deflection
-- Rating alone (CalcDefence 1565-1570, capped at data.misc.DeflectionChanceCap 95). The tool hands PoB the share of the
-- landing hits that find an Endurance Charge held (the item's own spending: conditions._charges_held's "share of their
-- uses that find a charge") as the player mod MECHC103_DEFLECT_ALL_SHARE (BASE, in %); while calcs.defence runs for
-- that actor, calcs.deflectChance returns share x 100 + (1 - share) x PoB's own chance, so every Deflection reader
-- (PoB's EHP, DeflectChance, the tool's boss_taken and its other readers) sees the blend. Its "-10% to Amount of Damage
-- Prevented by Deflection" is PoB's own (ModParser 370: DeflectEffect BASE).
bridge.installBitingGaleDeflect = function()
	if bridge.bitingGaleDeflectInstalled then
		return
	end
	local calcs = require("Modules.CalcBase")
	local defence, chance = calcs.defence, calcs.deflectChance
	if not defence or not chance then
		return
	end
	bridge.bitingGaleDeflectInstalled = true
	calcs.defence = function(env, actor)
		local share = actor and actor.modDB and actor.modDB:Sum("BASE", nil, "MECHC103_DEFLECT_ALL_SHARE") or 0
		if share <= 0 then
			return defence(env, actor)
		end
		share = math.min(share, 100) / 100
		calcs.deflectChance = function(deflection, accuracy)
			return share * 100 + (1 - share) * chance(deflection, accuracy)
		end
		local ok, err = pcall(defence, env, actor)
		calcs.deflectChance = chance
		if not ok then
			error(err, 0)
		end
	end
end
-- (MECHR55 row 1; an UNDERCOUNT: a minion skill read nothing) PoB runs calcs.triggers on the minion only (CalcPerform
-- 3525; the player's call is commented out there). It looks up a trigger config by the minion skill's own NAME, and its
-- table holds PoE1 trigger names. Three 1.0 monster skills share one: The Ravenous Fang's Shockwave
-- (GAArenaBeastBossShockwave) and the Risen / Black Scythe Arbalests' Snipe (checked: every name in the 1.0 overlay's
-- Skills/minion.lua, spectre.lua, other.lua and sup_*.lua against CalcTriggers' 61 configTable keys; those three
-- monster skills match by name, plus three player skills that never reach this call (Combust, Doom Blast, Uul-Netol's Embrace)).
-- The "shockwave" handler then reads actor.mainSkill.skillFlags, which current PoB never sets (the flags live on the
-- stat set, CalcActiveSkill 170-177). PoB's whole calculation fails, and monsterRates / setMonster lose that skill:
-- real PoB POE2T36150 gave the Fang's 8th skill an empty row. The "snipe" handler reads and writes the PLAYER's main skill
-- instead (a PoE1 channel), which is wrong too. So for a minion, only the trigger-support (triggeredBy) and unique
-- lookups run, as for every other minion skill: its own name is hidden for the call. The skill's flags are also lent as
-- actor.mainSkill.skillFlags for that call (a legit config would read them there). Both are put back after the call.
-- POE2_MINION_TRIGGER_NAMES=0: PoB's own call, as before.
bridge.installMinionTriggerNames = function()
	if bridge.minionTriggerNamesInstalled or os.getenv("POE2_MINION_TRIGGER_NAMES") == "0" then
		return
	end
	local calcs = require("Modules.CalcBase")
	local original = calcs.triggers
	if not original then
		return
	end
	-- (CalcTriggers' configTable is a file-level local: calcs.triggers holds it as an upvalue)
	local configs
	for i = 1, 64 do
		local name, value = debug.getupvalue(original, i)
		if name == nil then
			break
		elseif name == "configTable" and type(value) == "table" then
			configs = value
		end
	end
	bridge.minionTriggerNamesInstalled = true
	bridge.minionTriggerConfigsFound = configs ~= nil
	calcs.triggers = function(env, actor)
		local skill = actor and actor.mainSkill
		if not skill or actor == env.player or not skill.activeEffect or not skill.activeEffect.grantedEffect then
			return original(env, actor)
		end
		local effect = skill.activeEffect
		local set = env.mode == "CALCS" and effect.statSetCalcs or effect.statSet
		local lent = skill.skillFlags == nil and set and set.skillFlags or nil
		if lent then
			skill.skillFlags = lent
		end
		local key = type(effect.grantedEffect.name) == "string" and effect.grantedEffect.name:lower() or nil
		local hidden = configs and key and configs[key] or nil
		if hidden then
			configs[key] = nil
		end
		local ok, err = pcall(original, env, actor)
		if hidden then
			configs[key] = hidden
		end
		if lent then
			skill.skillFlags = nil
		end
		if not ok then
			error(err, 0)
		end
	end
end
local function installBossSlow()
	if bossSlowInstalled then
		return
	end
	local calcs = require("Modules.CalcBase")
	local original = calcs.actionSpeedMod
	if not original then
		return
	end
	bossSlowInstalled = true
	calcs.actionSpeedMod = function(actor)
		local modDB = actor.modDB
		local potency = modDB:More(nil, "SlowEffectOnSelf")
		if potency == 1 then
			return original(actor)
		end
		local unaffected = modDB:Flag(nil, "UnaffectedBySlows")
		local positive, mult, chill, frozen = 0, 1, 0, 0
		local player = actor.enemy
		local magnitude = 1  -- (MECH94: Slow Magnitude, the note above)
		if player and player.modDB then
			magnitude = math.max(0, 1 + player.modDB:Sum("INC", nil, "MECH_SLOW_MAGNITUDE") / 100)
			-- (MECH96: Gruelling Madness's Slowing Potency on the boss, models.madness_slow_mods: x(1 + N%) on its own
			-- potency, the Unique's 50% less included, before the floor)
			potency = potency * math.max(0, 1 + player.modDB:Sum("INC", nil, "MECH_MADNESS_POTENCY") / 100)
		end
		local freezeShare = tonumber(build and build.configTab and build.configTab.input[FREEZE_SHARE_INPUT])
		for _, row in ipairs(modDB:Tabulate("INC", nil, "ActionSpeed")) do
			local value = row.value or 0
			local source = row.mod and row.mod.source or ""
			if value < 0 and source:match("^Chill") then
				chill = math.min(chill, value)  -- one Chill on a target, the strongest (PoB adds a configured Chill twice)
			elseif value >= 0 then
				positive = positive + value
			elseif row.mod and row.mod.source == "Freeze" then
				if not unaffected and freezeShare then
					frozen = math.min(1, math.max(0, freezeShare))  -- a stop for its share of the fight
				elseif not unaffected then
					positive = positive + value
				end
			elseif not unaffected then
				mult = mult * math.max(0, 1 + value * magnitude * potency / 100)
			end
		end
		if chill < 0 and magnitude ~= 1 then  -- (MECH94: held at the Chill's maximum)
			local most = (player and player.modDB and player.modDB:Override(nil, "ChillMax"))
				or (data.nonDamagingAilment and data.nonDamagingAilment.Chill and data.nonDamagingAilment.Chill.max) or 50
			chill = math.max(-most, chill * magnitude)
		end
		if chill < 0 and not unaffected then
			local each = math.max(0, 1 + chill * potency / 100)
			mult = mult * each
			-- (MECH84: stacking Chills, the note above; `player` is actor.enemy)
			if player and player.modDB and player.modDB:Flag(nil, "ChillCanStack") then
				local cap = player.modDB:Override(nil, "ChillStacksMax") or player.modDB:Sum("BASE", nil, "ChillStacksMax")
				local extra = math.min(modDB:Sum("BASE", nil, "Multiplier:ChillStacks"), cap) - 1
				if extra > 0 then
					mult = mult * each ^ extra
				end
			end
		end
		local chains = modDB:Sum("INC", nil, "TemporalChainsActionSpeed")
		if chains >= 0 then
			positive = positive + chains
		elseif not unaffected then
			local chainsMagnitude = magnitude
			if magnitude ~= 1 and player then  -- (MECH95, R36-21: curse and slow magnitude add, the note above)
				local base = 1 + (chainsCurseInc(player, modDB) or 0) / 100
				if base > 0 then
					chainsMagnitude = math.max(0, base + magnitude - 1) / base
				end
			end
			mult = mult * math.max(0, 1 + math.max(-data.misc.TemporalChainsEffectCap, chains * chainsMagnitude) * potency / 100)
		end
		-- (MECHD10, AUDIT48 A48-1) Electrocute, Heavy Stun and Light Stuns stop the boss too (KeywordPopups: "prevents them
		-- performing any action", "cannot act", "preventing them from taking actions"): the share the conditions resolver
		-- writes (config input mechStopShare, bosses.STOP_SHARE_INPUT / act_stops: those three joined, Freeze left out)
		-- is a stop like Freeze's, joined with it as independent (x (1 - frozen) x (1 - stopped)). Not a Slow: it holds
		-- with "Unaffected by Slows" and below the 25% floor. Without it, as before.
		local stopped = tonumber(build and build.configTab and build.configTab.input["mechStopShare"]) or 0
		stopped = math.min(1, math.max(0, stopped))
		local speed = (1 + positive / 100) * math.max(0.25, mult) * (1 - frozen) * (1 - stopped)
		speed = math.max((modDB:Max(nil, "MinimumActionSpeed") or 0) / 100, speed)
		local maxReduction = modDB:Max(nil, "MaximumActionSpeedReduction")
		if maxReduction then
			speed = math.min((100 - maxReduction) / 100, speed)
		end
		return speed
	end
end

-- Passive points over the level's budget (SEARCH8, Defect C: gate 2b75b delivered a tree 19 points over, which no
-- search check saw). Counted as PoB's CountAllocNodes and its "too many passive points" warning count them (Build.lua
-- 1053: points used less the smaller weapon set's, over level - 1 + quest points + ExtraPoints; a weapon set over its
-- own allowance; ascendancy points over 8), from a calculation's own allocated nodes, so a what-if adding nodes counts
-- them too. treeCheck reports the same numbers for the committed tree.
-- (SEARCH38, R54-7) the extra passive points (0-2: the Martyr of the First Edict, Olroth's Boon), which no build file
-- records; every Search sets them (bridge.setExtraPoints), so a task resumed on another engine keeps them
local extraPassivePoints = 0
-- (SEARCH39, the manager's 24 Nov ruling; RESEARCH56 R56-13) the extra WEAPON-SET passive points (Olroth's Boon:
-- "Grants one Weapon Set Passive Skill Point", HIGH): they raise each weapon set's allowance, not the main budget
local extraWeaponSetPoints = 0

local function pointsOver(allocNodes, output, granted)
	local used, ascUsed, set1, set2 = 0, 0, 0, 0
	for id, node in pairs(allocNodes or { }) do
		-- (a passive an item grants, "Allocates X": CalcSetup's addGrantedPassiveNode, no point spent)
		local spent = not (granted and granted[id] and not build.spec.allocNodes[id])
		if spent and node.type ~= "ClassStart" and node.type ~= "AscendClassStart" and node.isFreeAllocate == nil then
			if not node.ascendancyName then
				used = used + 1
			elseif not node.isMultipleChoiceOption and not (build.spec.tree.secondaryAscendNameMap
				and build.spec.tree.secondaryAscendNameMap[node.ascendancyName]) then
				ascUsed = ascUsed + 1
			end
		end
		if spent and node.allocMode == 1 then
			set1 = set1 + 1
		elseif spent and node.allocMode == 2 then
			set2 = set2 + 1
		end
	end
	output = output or { }
	-- (GGG6) the quests this character's level has reached (BRIDGE_QUEST.points; PoB's maxWeaponSets is the same total
	-- over every quest)
	local questPoints = BRIDGE_QUEST.points()
	local passives = math.max(build.characterLevel - 1, 0) + questPoints + extraPassivePoints
	local setPoints = questPoints + (output.PassivePointsToWeaponSetPoints or 0) + extraWeaponSetPoints
	local over = math.max(used - math.min(set1, set2) - passives - (output.ExtraPoints or 0), 0)
	over = over + math.max(set1 - setPoints, 0) + math.max(set2 - setPoints, 0)
	return over, math.max(ascUsed - BRIDGE_QUEST.ascendancyPoints(), 0)  -- (GGG6: the sets reached)
end

-- PassivePointsOver on every calculation's output (objective.py: a hard deficit)
local function setPointsOver(env)
	local output = env and env.player and env.player.output
	if output then
		-- (SEARCH38, R53-3, probe POE2T7454: PoB fills output.ExtraPoints / PassivePointsToWeaponSetPoints only in
		-- buildOutput's MAIN block, Calcs.lua 562-564, after perform: here they are still nil. Read as that block does)
		local granted = {
			ExtraPoints = env.modDB:Sum("BASE", nil, "ExtraPoints"),
			PassivePointsToWeaponSetPoints = env.modDB:Sum("BASE", nil, "PassivePointsToWeaponSetPoints"),
		}
		local over, overAscendancy = pointsOver(env.allocNodes or build.spec.allocNodes, granted, env.grantedPassives)
		output.PassivePointsOver = over + overAscendancy
		-- (SEARCH38) the build's skill slots (PoB: 9 + SkillSlots mods, CalcSetup 728: Unset Ring, Bursting Decay,
		-- Augmented Flesh) and the gem groups that use one (the search's own count: not from an item)
		-- (SEARCH39; RESEARCH56 R56-14, MEDIUM-HIGH: forum reports 3970030 / 3974217 / 3787840) Kalandra's Touch copies
		-- the other ring's lines but NOT its Skill Slot in the game; PoB copies it (CalcSetup's Kalandra branch), one slot
		-- too many. The count leaves the copy out; PoB's own reading stays as LedgerSkillSlotsPoB (a row)
		local pobSlots = env.modDB:Sum("BASE", nil, "SkillSlots")
		local copied = 0
		local list = env.player and env.player.itemList or { }
		for _, pair in ipairs({ { "Ring 1", "Ring 2" }, { "Ring 2", "Ring 1" } }) do
			local touch, other = list[pair[1]], list[pair[2]]
			if touch and touch.name and touch.name:match("Kalandra's Touch") and other
				and not (other.name and other.name:match("Kalandra's Touch")) then
				-- (as PoB's Kalandra branch reads it: a ring's lines are in slotModList by the Touch's slot number)
				local slot = build.itemsTab.slots[pair[1]]
				local mods = other.modList or (other.slotModList and slot and other.slotModList[slot.slotNum]) or { }
				for _, mod in ipairs(mods) do
					if mod.name == "SkillSlots" and mod.type == "BASE" then
						copied = copied + (tonumber(mod.value) or 0)
					end
				end
			end
		end
		output.LedgerSkillSlotsPoB = pobSlots
		output.LedgerSkillSlots = pobSlots - copied
		-- (SEARCH51; THE USER 30 Nov: "an item-granted skill adds a skill slot and then immediately fills that slot with
		-- its skill"; RESEARCH76 R76-3: an active gem socketed into an item- / tree-granted META skill takes no slot of its
		-- own, the group costs 0 of the 9) A group whose first skill gem is item- or tree-granted: the grant adds one
		-- slot (LedgerGrantedSlots) and its skill uses it, net 0 against the slots; a granted Meta's socketed actives
		-- are inside it. PoB's counter (SkillsTab.lua UpdateGlobalGemCountAssignments) charges such a group once a
		-- non-granted active sits in it: 2b75b's reference read 11 groups of 9 (the wand's Spellslinger holding
		-- Detonate Dead, Bijouborne's Cast on Charm Use holding Ball Lightning; MECHC81 POE2T0791-0797). A granted
		-- skill that is NOT a Meta with another active gem in its group: that gem is its own skill and uses a slot.
		local function provided(gem)
			local effect = gem.grantedEffect or (gem.gemData and gem.gemData.grantedEffect)
			return (gem.fromItem or gem.fromTree or (effect and (effect.fromItem or effect.fromTree))) and true or false
		end
		local function isSupport(gem)
			local effect = gem.grantedEffect or (gem.gemData and gem.gemData.grantedEffect)
			return effect and effect.support
		end
		-- the group's slot use: "granted" (its own added slot), "slot" (one of the build's), or nil (no active gem)
		local function slotUse(group, enabledOnly)
			local first
			for _, gem in ipairs(group.gemList or { }) do
				if (gem.enabled or not enabledOnly) and not isSupport(gem) then
					if first == nil then
						first = gem
						if not provided(gem) then
							return "slot"
						end
						local effect = gem.grantedEffect or (gem.gemData and gem.gemData.grantedEffect)
						if effect and effect.skillTypes and effect.skillTypes[SkillType.Meta] then
							return "granted"
						end
					elseif not provided(gem) then
						return "slot"
					end
				end
			end
			return first and "granted" or nil
		end
		local groups = 0
		for _, group in ipairs(build.skillsTab.socketGroupList) do
			if group.source == nil and slotUse(group, false) ~= "granted" then
				groups = groups + 1
			end
		end
		output.LedgerGemGroups = groups
		-- (SEARCH48; SEARCHD5's b07: a seeded line went to 10 groups of 9) PoB's own count, as
		-- SkillsTabClass:UpdateGlobalGemCountAssignments has it (SkillsTab.lua 1805-1850): an ENABLED group with an enabled
		-- non-support gem not provided by an item or the tree. PoB refreshes its GemGroupCount only when the Skills tab
		-- redraws, so it is counted here (a group counts once any enabled active gem in it is not so provided, as PoB's
		-- loop keeps looking until one is). objective.py holds seeded lines to the slots by it (a seed may carry
		-- disabled groups, which LedgerGemGroups counts). (SEARCHD6: inner.fit_seed_limits fits a pasted build to it too,
		-- and bridge.facts makes the "too many gem groups" warning from it: one count)
		-- (SEARCH51: a granted skill's group as above: its own added slot, so not here either)
		local pobGroups, grantedSlots = 0, 0
		for _, group in ipairs(build.skillsTab.socketGroupList) do
			local use = group.enabled and slotUse(group, true)
			if use == "slot" then
				pobGroups = pobGroups + 1
			elseif use == "granted" then
				grantedSlots = grantedSlots + 1  -- (the slot its grant adds, filled by its skill: in neither count)
			end
		end
		output.LedgerGrantedSlots = grantedSlots
		output.LedgerGemGroupsPoB = pobGroups
	end
end

-- Cat O' Nine Tails (MECHC8; MECHC6's design): "Life Recovery other than Flasks cannot Recover Life to above Low Life"
-- (Mods UniqueCannotRecoverAboveLowLifeExceptFlasks1, stat cannot_recover_above_low_life_except_flasks; PoB parses it to
-- nothing). Its stat is on that one mod and on no passive or skill stat set (checked: game 26476662 Mods,
-- PassiveSkills, GrantedEffectStatSets by stat index); matched here by its text on any equipped item, so another item
-- that gains it is caught too. Sets output.LowLifeRecoveryCap = 1 for models.with_darkness (max hit from Low Life).
local LOW_LIFE_CAP_TEXT = "cannot recover life to above low life"
local function setLowLifeCap(env, output)
	if not env or not env.player or not output then
		return
	end
	local found = 0
	for _, item in pairs(env.player.itemList or { }) do
		if type(item) == "table" then
			for _, list in ipairs({ item.implicitModLines, item.explicitModLines, item.enchantModLines,
				item.runeModLines, item.crucibleModLines }) do
				for _, line in ipairs(list or { }) do
					if type(line) == "table" and type(line.line) == "string" and line.line:lower():find(LOW_LIFE_CAP_TEXT, 1, true) then
						found = 1
					end
				end
			end
		end
	end
	output.LowLifeRecoveryCap = found
end

-- "N% of Damage taken from Hits bypasses Energy Shield if Energy Shield is below half" (MECHC22; COV26 section 3, the
-- split-pool model the manager accepted 14 Nov). Stat hit_damage_bypass_energy_shield_%_when_below_half_energy_shield
-- (checked: game 26476662 Stats by id keywords bypass + energy_shield + half / below; its users in Mods, PassiveSkills,
-- GrantedEffectStatSets, SoulCoreStats: The Unleashed's UniqueHitDamageBypassesEnergyShieldWhileBelowHalfEnergyShield1
-- (15-25)% and the Legacy rune's 25% (SoulCoreStats), the same stat, so they add; no passive or skill stat set holds
-- it. Patch notes: The Unleashed new in 0.5.0, no later change found; 0.5.1 moved the Runemastered Revered Vestments'
-- 10-15% to Energy Shield Recharge, and the current Mods hold no such implicit). PoB parses it with leftover text and so
-- never applies it: its hit pools counted all the Energy Shield from full, an OVERCOUNT on low-Life / CI builds.
-- Matched by its text on any equipped item line (rune lines too). From full, Energy Shield above half takes its share
-- of each hit as before; below half, b more of each hit goes to Life (added to the type's own bypass, as PoB sums its
-- EnergyShieldBypass). Damage to die (no Life recovery): ES/2 first, then the split, then Life alone; with no other
-- bypass min(ES + L, ES/2 + L/b) (COV26). The {Type}TotalHitPool loses the difference (its Ward, Aegis, Guard and other
-- additions are kept), and {Type}MaximumHitTaken is scaled by the same ratio, as models.with_darkness scales it (armour
-- isn't linear in the hit: approximate). Whether a single hit from full is split mid-hit or only checked at its start is
-- UNVERIFIED: the floors use the split pool, the build meeting the boss's big hit after earlier hits. Sets
-- output.EsBypassBelowHalf (b, %) and output.EsBypassPoolLost (the Physical hit pool lost) for the build's notes.
local ES_BYPASS_HALF_TEXT = "(%d+%.?%d*)%% of damage taken from hits bypasses energy shield if energy shield is below half"

-- Damage taken before Life runs out: Energy Shield `above` (over half) at Life share s1, then `below` at share s2, then
-- Life alone (each in damage units; s = the share of a hit Life takes)
local function splitPoolDamage(above, below, life, s1, s2)
	local done = 0
	for _, phase in ipairs({ { above, s1 }, { below, s2 } }) do
		local es, s = phase[1], phase[2]
		if es > 0 then
			if s >= 1 then
				return done + life
			end
			local esLasts = es / (1 - s)
			if s > 0 and life / s <= esLasts then
				return done + life / s
			end
			done = done + esLasts
			life = life - s * esLasts
		end
	end
	return done + math.max(life, 0)
end

local function setEsBypassBelowHalf(env, output)
	if not env or not env.player or not output then
		return
	end
	local b = 0
	for _, item in pairs(env.player.itemList or { }) do
		if type(item) == "table" then
			for _, list in ipairs({ item.implicitModLines, item.explicitModLines, item.enchantModLines,
				item.runeModLines, item.crucibleModLines }) do
				for _, line in ipairs(list or { }) do
					if type(line) == "table" and type(line.line) == "string" then
						-- (MECHC34; COV38's probe POE2T3814, an OVERCOUNT of defence: a unique's line is kept as its range,
						-- "(15-25)% of Damage ...", which the pattern never matched, so The Unleashed's bypass was lost;
						-- resolved at the line's own roll as PoB does, Item.lua 1290 / this file's 5184)
						local text = line.line
						if text:find("%((%-?%d+%.?%d*)%-(%-?%d+%.?%d*)%)") then
							text = itemLib.applyRange(text, line.range or main.defaultItemAffixQuality or 0.5,
								line.valueScalar, line.corruptedRange)
						end
						local value = text:lower():match(ES_BYPASS_HALF_TEXT)
						if value then
							b = b + (tonumber(value) or 0)
						end
					end
				end
			end
		end
	end
	output.EsBypassBelowHalf = b
	output.EsBypassPoolLost = 0
	local cap, maximum = output.EnergyShieldRecoveryCap or 0, output.EnergyShield or 0
	if b <= 0 or cap <= 0 or maximum <= 0 or env.player.modDB:Flag(nil, "EternalLife") then
		return
	end
	for _, damageType in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
		local e = (output[damageType.."EnergyShieldBypass"] or 0) / 100
		local life = output[damageType.."MoMHitPool"]
		local pool = output[damageType.."TotalHitPool"]
		if e < 1 and life and pool and pool > 0 then
			local doubled = damageType == "Chaos" and not env.player.modDB:Flag(nil, "ChaosNotDoubleESDamage") and 2 or 1
			local above = math.max(cap - maximum / 2, 0) / doubled
			local below = math.min(cap, maximum / 2) / doubled
			local lost = splitPoolDamage(above, below, life, e, e)
				- splitPoolDamage(above, below, life, e, math.min(e + b / 100, 1))
			if lost > 0 then
				local newPool = math.max(pool - lost, 0)
				local hit = output[damageType.."MaximumHitTaken"]
				if type(hit) == "number" and hit == hit and hit < math.huge then
					output[damageType.."MaximumHitTaken"] = hit * newPool / pool
				end
				output[damageType.."TotalHitPool"] = newPool
				if damageType == "Physical" then
					output.EsBypassPoolLost = lost
				end
			end
		end
	end
end

-- (MECHD33; POBA4 batch 31, ranks 227 / 228 / 468 / 469 / 695 / 699 / 702 / 703: "X Damage (from Hits) taken as Y")
-- PoB's {Type}TakenHit is the damage AFTER the shift: each destination type's TakenDamage sums every source type's
-- EnemyDamage x damageShiftTable[source][destination] / 100 (CalcDefence 2390-2440), so boss_hits.taken_weights must weight
-- the moved part by its SOURCE type's share of the boss's hits, not its destination's. Writes the shift table's entries
-- that differ from no shift (100 to itself, 0 elsewhere) as output.DamageShift<Source>To<Destination>; pickStats adds them
-- to any reading that asks for a {Type}TakenHit (bridge.shiftFields). Table fields, not new top-level locals.
bridge.SHIFT_TYPES = { "Physical", "Lightning", "Cold", "Fire", "Chaos" }
function bridge.setDamageShift(env)
	local actor = env and env.player
	local output = actor and actor.output
	if not output then
		return
	end
	local shift = actor.damageShiftTable or { }
	for _, source in ipairs(bridge.SHIFT_TYPES) do
		for _, dest in ipairs(bridge.SHIFT_TYPES) do
			local value = type(shift[source]) == "table" and shift[source][dest] or nil
			local plain = source == dest and 100 or 0
			output["DamageShift"..source.."To"..dest] = (type(value) == "number" and value ~= plain) and value or nil
		end
	end
end
function bridge.shiftFields(output, into)
	into = into or setmetatable({ }, { __jsontype = "object" })
	for _, source in ipairs(bridge.SHIFT_TYPES) do
		for _, dest in ipairs(bridge.SHIFT_TYPES) do
			local key = "DamageShift"..source.."To"..dest
			if type(output[key]) == "number" then
				into[key] = output[key]
			end
		end
		-- (MECHD33; POBA4 ranks 496 / 601 / 605 / 606: "chance to Avoid <Type> Damage from Hits", PoB's EHP pass only)
		local avoid = "Avoid"..source.."DamageChance"
		if type(output[avoid]) == "number" and output[avoid] > 0 then
			into[avoid] = output[avoid]
		end
	end
	-- (MECHD33; POBA4 rank 611: "chance to avoid Projectiles", and "avoid All Damage from Hits": boss_hits.land_share)
	for _, key in ipairs({ "AvoidProjectilesChance", "AvoidAllDamageFromHitsChance" }) do
		if type(output[key]) == "number" and output[key] > 0 then
			into[key] = output[key]
		end
	end
	return into
end

-- Everlasting Sacrifice (MECHC36; recovery.everlasting_sacrifice): "When you reach full Energy Shield, Sacrifice all
-- Energy Shield to gain +5% to all Maximum Resistances for 4 seconds". PoB sets Condition:EverlastingSacrifice from the
-- line (ModCache 7404) and counts the whole Energy Shield in its hit pools. Assumptions.models sends the share of maximum
-- Energy Shield a boss hit doesn't meet (a raw EverlastingEsLost BASE, %, under that condition, so a what-if without the
-- shield keeps its full pool); each {Type}TotalHitPool loses the difference (Energy Shield taken first at the type's
-- own bypass, Chaos doubled on it, as setEsBypassBelowHalf's split without the half), and {Type}MaximumHitTaken is
-- scaled by the same ratio. Read after setEsBypassBelowHalf: with both lines the two cuts stack approximately (named).
-- Sets output.EverlastingSacrifice (1 with the line) for recovery.full_es_share and output.EverlastingEsPoolLost (the
-- Physical hit pool lost) for the build's notes.
local function setEverlastingSacrifice(env, output)
	if not env or not env.player or not output then
		return
	end
	local modDB = env.player.modDB
	output.EverlastingSacrifice = 0
	output.EverlastingEsPoolLost = 0
	if not modDB:Flag(nil, "Condition:EverlastingSacrifice") then
		return
	end
	output.EverlastingSacrifice = 1
	local share = math.min(math.max(modDB:Sum("BASE", nil, "EverlastingEsLost") / 100, 0), 1)
	local cap = math.min(output.EnergyShieldRecoveryCap or output.EnergyShield or 0, output.EnergyShield or 0)
	if share <= 0 or cap <= 0 or modDB:Flag(nil, "EternalLife") then
		return
	end
	for _, damageType in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
		local e = (output[damageType.."EnergyShieldBypass"] or 0) / 100
		local life = output[damageType.."MoMHitPool"]
		local pool = output[damageType.."TotalHitPool"]
		if e < 1 and life and pool and pool > 0 then
			local doubled = damageType == "Chaos" and not modDB:Flag(nil, "ChaosNotDoubleESDamage") and 2 or 1
			local es = cap / doubled
			local lost = splitPoolDamage(es, 0, life, e, e) - splitPoolDamage(es * (1 - share), 0, life, e, e)
			if lost > 0 then
				local newPool = math.max(pool - lost, 0)
				local hit = output[damageType.."MaximumHitTaken"]
				if type(hit) == "number" and hit == hit and hit < math.huge then
					output[damageType.."MaximumHitTaken"] = hit * newPool / pool
				end
				output[damageType.."TotalHitPool"] = newPool
				if damageType == "Physical" then
					output.EverlastingEsPoolLost = lost
				end
			end
		end
	end
end

-- Indigon's "Mana Recovery other than Regeneration cannot Recover Mana" (MECHC14; COV17, an OVERCOUNT): PoB parses it to no
-- mod (ModCache: {nil, "<the whole line>"}), so its Mana leech, Mana on Hit / Kill / Block and Mana Recoup outputs stayed
-- in the sustain and recovery floors. Zeroed here after PoB's calculation; regeneration stays. Mana flasks: chargeGain's
-- manaRegenOnly (flasks.recovery_per_second). (checked: Mods.json has one mod with the stat,
-- UniqueCannotRecoverManaExceptRegen1, on Indigon; PassiveSkills.json none; so items are scanned)
local MANA_REGEN_ONLY_TEXT = "mana recovery other than regeneration cannot recover mana"
local MANA_RECOVERY_OUTPUTS = { "ManaLeechRate", "ManaLeechGainRate", "ManaLeechInstantRate", "ManaLeechPerHit",
	"ManaLeechInstanceRate", "ManaOnHit", "ManaOnHitRate", "ManaOnKill", "ManaOnBlock", "ManaRecoup",
	"PhysicalManaRecoup", "FireManaRecoup", "ColdManaRecoup", "LightningManaRecoup", "ChaosManaRecoup",
	"ElementalManaRecoup", "PhysicalDamageMitigatedManaPseudoRecoup", "ManaRecoupRecoveryAvg" }
local function itemHasLine(env, text)
	for _, item in pairs(env.player.itemList or { }) do
		if type(item) == "table" then
			for _, list in ipairs({ item.implicitModLines, item.explicitModLines, item.enchantModLines,
				item.runeModLines, item.crucibleModLines }) do
				for _, line in ipairs(list or { }) do
					if type(line) == "table" and type(line.line) == "string" and line.line:lower():find(text, 1, true) then
						return true
					end
				end
			end
		end
	end
	return false
end
-- The base-chance swap (MECH96; an UNDERCOUNT and an OVERCOUNT): "Chance to Poison is calculated from your base chance
-- to inflict Bleeding instead" (stat base_poison_chance_is_bleed_chance_instead) and its mirror "Chance to inflict
-- Bleeding is calculated from your base chance to Poison instead" (base_bleed_chance_is_poison_chance_instead). PoB
-- parses neither (no ModCache entry; ModScalability lists them with no mods; SkillStatMap has neither stat), so Poison
-- kept its own base: a build with Bleed base chance and the line got no Poison (lower than the game), and one with its
-- own Poison base kept it (higher). With the line on any equipped item, PoB's flat-ailment base for the swapped ailment
-- (CalcOffence 5540: skillModList:Sum("BASE", cfg, "<Ailment>Chance", "AilmentChance")) reads the other ailment's base
-- instead, on the player's own stores only; its increases and MORE terms stay its own (CalcOffence 5541-5543), as the
-- wording says ("calculated from your base chance ... instead"). Both lines at once: each reads the other's own base
-- (UNVERIFIED in game; no source says). The enemy's SelfPoisonChance / SelfBleedChance isn't "your" chance: kept.
-- (checked: Stats.json ids holding "instead" with poison / bleed (5: the two above, two Bleeding-as-Fire, one stored
-- Poison); Mods Stat1-6: only HandWrapsAbyssModGlovesUlamanSuffixPoisonChance / BleedChance (spawn weight 0: Way of the
-- Stonefist's transform of the Desecrated gloves suffixes, builder/search/stonefist.py); PassiveSkills, SoulCoreStats,
-- GrantedEffectStatSetsPerLevel, GrantedEffectQualityStats: none; GrantedEffectStatSets: SupportMaladyPlayer (Malady,
-- both stats), drop-disabled and shut out of the search (context.py), NOT handled here: an imported build with Malady
-- keeps PoB's reading; second source PoB's own ModItem.lua 2137-2138 texts; poe2db NOT checked.)
-- (META2, 13 Dec: LuaJIT's 200-local limit; tests/test_bridge_locals_limit.py) this section's own locals live in a
-- do-block; only its entry points used later are top-level locals.
local installBaseChanceSwap, setBaseChanceSwap
do
local BASE_CHANCE_SWAPS = {
	{ text = "chance to poison is calculated from your base chance to inflict bleeding instead",
	  ailment = "PoisonChance", from = "BleedChance" },
	{ text = "chance to inflict bleeding is calculated from your base chance to poison instead",
	  ailment = "BleedChance", from = "PoisonChance" },
}
local baseSwapDB = nil -- the player's modDB while a swap line is equipped
local baseSwapFrom = { } -- ailment chance name -> the chance name its base is read from
local function inBaseSwapStore(store)
	local depth = 0
	while store and depth < 8 do
		if store == baseSwapDB then
			return true
		end
		store = store.parent
		depth = depth + 1
	end
	return false
end
local baseSwapInstalled = false
function installBaseChanceSwap()
	if baseSwapInstalled or not common or not common.classes then
		return
	end
	for _, className in ipairs({ "ModList", "ModDB" }) do
		local class = common.classes[className]
		if class and class.Sum then
			local sum = class.Sum
			class.Sum = function(self, modType, cfg, ...)
				if baseSwapDB and modType == "BASE" and select("#", ...) == 2 then
					local name, second = ...
					local from = baseSwapFrom[name]
					if from and second == "AilmentChance" and inBaseSwapStore(self) then
						return sum(self, modType, cfg, from, second)
					end
				end
				return sum(self, modType, cfg, ...)
			end
		end
	end
	baseSwapInstalled = true
end
function setBaseChanceSwap(env)
	baseSwapDB = nil
	baseSwapFrom = { }
	if not env or not env.modDB or not env.player then
		return
	end
	for _, swap in ipairs(BASE_CHANCE_SWAPS) do
		if itemHasLine(env, swap.text) then
			baseSwapFrom[swap.ailment] = swap.from
			baseSwapDB = env.modDB
		end
	end
end
end  -- (the base chance swaps' do-block)
-- Life Recharge (SEARCH15; AUDIT28 A28-3, an UNDERCOUNT): Tetzlapokal's Desire's "Life Recharges" (Mods
-- UniqueLifeRecharge1, stat base_life_recharges_like_energy_shield) parses to nothing in PoB (ModParser has only "life
-- recharges instead of energy shield", Eternal Youth's flag, which also turns Energy Shield Recharge off). The game
-- (KeywordPopups LifeRecharge): "Lost Life will start Recharging at a rate of 12.5% per second after a base delay of 4
-- seconds. Further loss of Life resets this delay ... Modifiers to Energy Shield Recharge Rate or to how fast it starts
-- will also apply to Life Recharge." So, beside Energy Shield Recharge, LifeRecharge here is PoB's own Eternal Youth sum
-- (CalcDefence 1795-1800: Life x EnergyShieldRechargeBase x the Energy Shield Recharge increases and more, x the Life
-- recovery rate), skipped where PoB set one (Eternal Youth). LifeRechargeDelay is the Energy Shield Recharge delay (PoB's
-- own sum, CalcDefence 1837-1838) for either. (checked: the stat ids holding "life_recharge" in Stats.json are on two
-- mods, UniqueLifeRecharge1 and HandWrapsUniqueVaalPact1 (keystone_eternal_youth), and one passive,
-- passive_keystone_eternal_youth; matched by the line's exact text on any equipped item, so another item that gains it
-- is caught too; second source: poe2db's Tetzlapokal's Desire page, "Life Recharges", stat base life recharges like
-- energy shield, value 1, no rate given). Energy Shield Recharge is kept beside it: the stat says "like", Eternal Youth's
-- says "instead of" (UNVERIFIED in game whether both run; poe2db doesn't say).)
local LIFE_RECHARGES_TEXT = "life recharges"
local function setLifeRecharge(env)
	local output = env and env.player and env.player.output
	local modDB = env and env.player and env.player.modDB
	if not output or not modDB then
		return
	end
	local found = output.LifeRecharge ~= nil
	if not found then
		for _, item in pairs(env.player.itemList or { }) do
			if type(item) == "table" then
				for _, list in ipairs({ item.implicitModLines, item.explicitModLines, item.enchantModLines,
					item.runeModLines, item.crucibleModLines }) do
					for _, line in ipairs(list or { }) do
						if type(line) == "table" and type(line.line) == "string"
							and line.line:lower():match("^%s*(.-)%.?%s*$") == LIFE_RECHARGES_TEXT then
							found = true
						end
					end
				end
			end
		end
		if found and not modDB:Flag(nil, "CannotRecoverLifeOutsideLeech") then
			local inc = modDB:Sum("INC", nil, "EnergyShieldRecharge")
			local more = modDB:More(nil, "EnergyShieldRecharge")
			output.LifeRecharge = round((output.Life or 0) * data.misc.EnergyShieldRechargeBase * (1 + inc / 100) * more
				* (output.LifeRecoveryRateMod or 1), 1)
		end
	end
	if output.LifeRecharge then
		local base = modDB:Override(nil, "EnergyShieldRechargeBase")
			or (data.misc.EnergyShieldRechargeDelay + modDB:Sum("BASE", nil, "EnergyShieldRechargeFaster"))
		output.LifeRechargeDelay = output.EnergyShieldRechargeDelay
			or base / (1 + modDB:Sum("INC", nil, "EnergyShieldRechargeFaster") / 100)
	end
end

local function setManaRegenOnly(env)
	local output = env and env.player and env.player.output
	if not output then
		return
	end
	if not itemHasLine(env, MANA_REGEN_ONLY_TEXT) then
		output.ManaRegenOnly = 0
		return
	end
	output.ManaRegenOnly = 1
	for _, name in ipairs(MANA_RECOVERY_OUTPUTS) do
		if output[name] ~= nil then
			output[name] = 0
		end
	end
end

-- ShowAverage (SEARCH7, the manager's ruling 12 Nov): 1 when PoB shows the main skill's damage per use (skillData.showAverage:
-- Sunder, Earthquake and other slams), so its CombinedDPS is AverageDamage, blind to attack speed and DPS multipliers
-- (CalcOffence.lua 6265); objective.main_dps then reads the per-second damage. The minion's under Minion.ShowAverage.
-- The main skill's Chill-able hit (MECH54, AUDIT25 A25): PoB sums, for Chill's magnitude, the HitAverage / CritAverage
-- of every damage type that can Chill (CalcOffence 5022-5033 calcAverageUnmitigatedSourceDamage; canDoAilment 4999-5016:
-- Cold unless <Type>CannotChill / CannotChill, any other type with <Type>CanChill / CanChill, e.g. Shaper of Winter or
-- the uniques letting Physical or all damage Chill; crits off with AilmentsAreNeverFromCrit). Those are locals of
-- CalcOffence, so the same rule is applied here to its outputs: output.ChillHitDamage / ChillCritDamage, read by
-- conditions.chill_effect for the game's 30% floor.
local CHILL_TYPES = { "Physical", "Lightning", "Cold", "Fire", "Chaos" }
local function setChillDamage(env)
	local skill = env and env.player and env.player.mainSkill
	local output = env and env.player and env.player.output
	if not skill or not output or not skill.skillModList then
		return
	end
	local mods, cfg = skill.skillModList, skill.skillCfg
	local canCrit = not mods:Flag(cfg, "AilmentsAreNeverFromCrit")
	local hit, crit = 0, 0
	for _, t in ipairs(CHILL_TYPES) do
		local allowed
		if t == "Cold" then
			allowed = not (mods:Flag(cfg, "ColdCannotChill") or mods:Flag(cfg, "CannotChill"))
		else
			allowed = mods:Flag(cfg, t .. "CanChill") or mods:Flag(cfg, "CanChill")
		end
		if allowed then
			local hand = type(output.MainHand) == "table" and output.MainHand or { }
			hit = hit + num(output[t .. "HitAverage"] or hand[t .. "HitAverage"])
			if canCrit then
				crit = crit + num(output[t .. "CritAverage"] or hand[t .. "CritAverage"])
			end
		end
	end
	output.ChillHitDamage, output.ChillCritDamage = hit, crit
end

-- Impale (MECH76; an UNDERCOUNT for every Impale build before): PoB-PoE2 sets output.ImpaleChance = 0 on every pass
-- ("Legacy PoE1 ailments (to be removed later)", CalcOffence.lua 4983-4984; its only assignment), so it scores no Impale
-- at all (MECH75's probe POE2T3087: a 100% Impale ring on Boneshatter gave 0 at any stack count). Published here for
-- the main skill of every calculation, from its own modifier list, for DERIVED.impale and models.impale_model:
--   LedgerImpaleChance / LedgerImpaleChanceCrit: % on a non-critical / critical hit (PoB's ImpaleChance BASE sums, the
--     second under Condition:CriticalStrike: SkillStatMap's spell_impale_on_crit, and models.raw_mod's
--     "Critical Hits inflict Impale", a line PoB leaves unparsed);
--   LedgerImpaleEffect: x on the stored 30% (ImpaleEffect INC / MORE, plus the active gem's impale_magnitude_+% and
--     active_skill_impale_magnitude_+%_final, which SkillStatMap doesn't map: His Vile Intrusion's 100%, Bonestorm's
--     200% more);
--   LedgerImpaleCount: Impales a hit inflicts (1 + number_of_additional_impaled_debuffs_to_apply, unmapped: His Vile
--     Intrusion 2 at gem level 20, 3 at 25, patch 0.5.0);
--   LedgerImpaleExtract: the share of the skill's hits that Extract: 0 unless an Attack (KeywordPopups Impale:
--     "Subsequent Attack Hits against Impaled targets will Extract"), 0 with a "cannot Extract Impale" gem on it, the
--     non-crit share with LedgerImpaleNoCritExtract ("Critical Hits cannot Extract Impale", unparsed by PoB:
--     models.raw_mod). The flag is cannot_consume_impale in 0.5 (the Impale and Crystalline Shards supports) and
--     cannot_extract_impale in 1.0 (MECHR67 row 9, FRESHFIX1 D5; an OVERCOUNT: only the 0.5 name was read, so Graven
--     Stakes and a skill under Crystalline Shards Extracted Impales). In game-27491293 it sits on Crystalline Shards and
--     on ONE stat set of an active skill each: Graven Stakes' Projectile (not its Explosion), Blade Vortex' two Blades
--     sets and Maligaro's Blades (not their Extraction: that set takes the Impales in), so an active gem is read on the
--     stat set being scored only (checked: every Data/Skills file for both names, scratch/mechr67/impset.py).
local IMPALE_NO_EXTRACT = { "cannot_extract_impale", "cannot_consume_impale" }
local function effectCarries(granted, stat, only)
	for _, set in ipairs(only and { only } or granted and granted.statSets or { }) do
		for _, name in ipairs(set.stats or { }) do
			if name == stat then
				return true
			end
		end
		for _, pair in ipairs(set.constantStats or { }) do
			if pair[1] == stat then
				return true
			end
		end
	end
	return false
end

local function setImpale(env)
	local skill = env and env.player and env.player.mainSkill
	local output = env and env.player and env.player.output
	if not skill or not output or not skill.skillModList then
		return
	end
	local mods, cfg = skill.skillModList, skill.skillCfg
	local critCfg = copyTable(cfg or { }, true)
	critCfg.skillCond = copyTable((cfg and cfg.skillCond) or { }, true)
	critCfg.skillCond.CriticalStrike = true
	local chance = math.min(100, math.max(0, mods:Sum("BASE", cfg, "ImpaleChance")))
	local crit = math.min(100, math.max(0, mods:Sum("BASE", critCfg, "ImpaleChance")))
	-- (the Extracting share is published for every Attack, Impaling or not: it Extracts other skills' Impales)
	-- (MECHR54 row 1) current PoB keeps the flags on the stat set (CalcActiveSkill 170-177); skill.skillFlags is v0.23's
	-- and nil there, so bothWeaponAttack read nil and a dual wielder's weapon-local Impale lines read the main hand's only
	local flags = skill.skillFlags or ((skill.activeEffect or { }).statSet or { }).skillFlags or { }
	local attack = flags.attack or (skill.skillTypes and skill.skillTypes[SkillType.Attack])
	-- (R10 MODEL23: the item lines' Impale counts, the parse hook's note at the top of this file) "Impale N times" means
	-- the hit always Impales, N times: a weapon's own line read through the main hand's cfg (PoB's MainHandAttack; the
	-- off hand's is not read, the lower reading)
	local times = math.max(0, mods:Sum("BASE", cfg, "LedgerImpaleTimes"))
	if attack and skill.weapon1Cfg then
		times = math.max(times, mods:Sum("BASE", skill.weapon1Cfg, "LedgerImpaleWeaponTimes"))
	end
	if times > 0 then
		chance, crit = 100, 100
	end
	-- (PARSE10) "Hits [with this Weapon] Impale Frozen Enemies N times": published apart, the chance and Extracting
	-- share left as the unfrozen hits have them (models.impale_frozen reads the split)
	local frozenTimes = math.max(0, mods:Sum("BASE", cfg, "LedgerImpaleFrozenTimes"))
	if attack and skill.weapon1Cfg then
		frozenTimes = math.max(frozenTimes, mods:Sum("BASE", skill.weapon1Cfg, "LedgerImpaleWeaponFrozenTimes"))
	end
	output.LedgerImpaleFrozenTimes = frozenTimes > 0
		and frozenTimes + math.max(0, mods:Sum("BASE", cfg, "LedgerImpaleExtraCount")) or nil
	output.LedgerImpaleChance, output.LedgerImpaleChanceCrit = chance, crit
	local extract = attack and 1 or 0
	output.LedgerImpaleNoExtractGem = nil
	local scored = skill.activeEffect and skill.activeEffect.statSet
	scored = type(scored) == "table" and type(scored.statSet) == "table" and scored.statSet or scored
	scored = type(scored) == "table" and (scored.stats or scored.constantStats) and scored or nil
	for _, effect in ipairs(skill.effectList or { }) do
		for _, stat in ipairs(IMPALE_NO_EXTRACT) do
			if extract > 0 and effectCarries(effect.grantedEffect, stat, effect == skill.activeEffect and scored or nil) then
				extract = 0
				output.LedgerImpaleNoExtractGem = effect.grantedEffect.name  -- (which gem stops it, for the note)
			end
		end
	end
	local critShare = math.min(num(output.CritChance or (type(output.MainHand) == "table" and output.MainHand.CritChance)), 100) / 100
	-- (AUDIT65 A65-12 (b): REL1's one accessor rules10_on() once the train brings it; until then the env read it replaces)
	if rules10_on() then  -- (TRAIN171: REL1's accessor is on the train; the env fallback dropped)
		-- (R10 MECHBB1, 1.0.0 line 565: "Hits that can inflict Impale are now always prevented from extracting Impale";
		-- Dreadfist's "Critical Hits cannot Extract Impale" became "an automatic consequence" of its crit Impale line.
		-- Read per hit kind: a non-critical hit with any Impale chance, a critical hit with any crit Impale chance, can't
		-- Extract (the "can" = a chance above 0 reading, the lower one; a per-roll reading would let the hits that didn't
		-- Impale Extract: RESEARCH101 R101-46 settled the chance reading, MEDIUM-HIGH). models.impale_parts applies the
		-- same cap (idempotent).)
		local allowed = (chance > 0 and 0 or (1 - critShare)) + (crit > 0 and 0 or critShare)
		extract = math.min(extract, allowed)
	elseif extract > 0 and mods:Flag(cfg, "LedgerImpaleNoCritExtract") then
		extract = 1 - critShare
	end
	output.LedgerImpaleExtract = extract
	-- (R10 MODEL10; builder/search/r10_models10.py's Impale note) Impales an Extracting hit takes: 1 + the summed
	-- Surpassing chance (models.raw_mod LedgerImpaleExtraExtract BASE, from the 1.0 tree line), after the cap above
	-- (R10 MODEL23) + a support's extract_up_to_X_additional_impale_stacks_on_hit ("remove an additional Impale on Hit",
	-- sup_dex.lua's 1.0 support; SkillStatMap maps nothing for it): X whole Impales more, as the dagger implicit's line
	local extraWhole = 0
	for _, effect in ipairs(skill.effectList or { }) do
		local granted = effect.grantedEffect
		if granted and granted.support and effectCarries(granted, "extract_up_to_X_additional_impale_stacks_on_hit") then
			local supSet = granted.statSets and granted.statSets[1]
			local ok, built = pcall(calcLib.buildSkillInstanceStats, effect, granted, supSet, altGemQuality())
			extraWhole = extraWhole + (ok and built and num(built["extract_up_to_X_additional_impale_stacks_on_hit"]) or 0)
		end
	end
	-- (R10 MODEL24, AUDIT92 A67-255) the weapon's own line ("Extracts ...", tagged {Hand}Attack by the parse hook) counts
	-- on that weapon's hits: the main hand's, averaged with the off hand's when the skill strikes with both (PoB combines
	-- a dual-wield skill's per-hit stats as the AVERAGE of the two passes, CalcOffence combineStat)
	local localExtra = 0
	if attack and skill.weapon1Cfg then
		local mh = mods:Sum("BASE", skill.weapon1Cfg, "LedgerImpaleExtraExtract") - mods:Sum("BASE", cfg, "LedgerImpaleExtraExtract")
		localExtra = mh
		if skill.weapon2Cfg and flags.bothWeaponAttack then
			local oh = mods:Sum("BASE", skill.weapon2Cfg, "LedgerImpaleExtraExtract") - mods:Sum("BASE", cfg, "LedgerImpaleExtraExtract")
			localExtra = (mh + oh) / 2
		end
	end
	output.LedgerImpaleExtractEach = 1 + math.max(0, mods:Sum("BASE", cfg, "LedgerImpaleExtraExtract") + localExtra) / 100
		+ extraWhole
	if chance <= 0 and crit <= 0 and frozenTimes <= 0 then  -- (PARSE10: a Frozen-only Impale needs its magnitude)
		output.LedgerImpaleEffect, output.LedgerImpaleCount = 0, 0
		return
	end
	local gem = { }
	local set = skill.activeEffect and skill.activeEffect.statSet
	set = set and (set.statSet or set)
	if set and (set.constantStats or set.stats) then
		local ok, built = pcall(calcLib.buildSkillInstanceStats, skill.activeEffect, skill.activeEffect.grantedEffect, set,
			altGemQuality())
		gem = ok and built or { }
	end
	-- (PBEXPORT4, AUDIT85 A80-43) 1.0's skills say how many: inflict_impale_X_times_on_hit ("Impale X times on Hit":
	-- Impaling Blade III and Cluster Trap 3, the rest 1; the overlay maps it to ImpaleChance 100, tools/pbexport/
	-- stat_maps_10.txt): X - 1 more Impales a hit, read below as additional ones. Absent from PoB's 0.5 data (checked:
	-- vendor Data/Skills, 26744644 Stats), so 0.5 is unchanged.
	-- (MECHR55 row 4) the additional count before this fold, for the notes' row below (LedgerImpaleCountNotes)
	local additionalOwn = num(gem["number_of_additional_impaled_debuffs_to_apply"])
	gem["number_of_additional_impaled_debuffs_to_apply"] = num(gem["number_of_additional_impaled_debuffs_to_apply"])
		+ math.max(0, num(gem["inflict_impale_X_times_on_hit"]) - 1)

	local inc = mods:Sum("INC", cfg, "ImpaleEffect") + num(gem["impale_magnitude_+%"])
	local more = mods:More(cfg, "ImpaleEffect") * (1 + num(gem["active_skill_impale_magnitude_+%_final"]) / 100)
	output.LedgerImpaleEffect = math.max(0, (1 + inc / 100) * more)
	-- (MECHR1) 1.0 Electrified Impales (KeywordPopups ElectrifiedImpale: Extracted as unscalable Lightning instead of
	-- Physical, plus an explosion of 40% of the stored damage at the target): the share of the Impaling hits that
	-- Electrify (1 with the global stat; else the main hand's line, averaged with the off hand's for a both-weapon
	-- attack, as LedgerImpaleExtraExtract above), the pre-mitigation Physical hit Impale stores (PoB's StoredHitAvg /
	-- StoredCritAvg, CalcOffence 4271-4281) and the boss's Lightning multiplier for the hit (calcResistForType's sum and
	-- max, calcPenResist's penetration; damage-taken modifiers not read): models.impale_parts reads them
	do
		local share = mods:Sum("BASE", cfg, "LedgerImpaleElectrified") > 0 and 1 or 0
		if share == 0 and attack and skill.weapon1Cfg then
			share = mods:Sum("BASE", skill.weapon1Cfg, "LedgerImpaleElectrified") > 0 and 1 or 0
			if skill.weapon2Cfg and flags.bothWeaponAttack then
				share = (share + (mods:Sum("BASE", skill.weapon2Cfg, "LedgerImpaleElectrified") > 0 and 1 or 0)) / 2
			end
		end
		output.LedgerImpaleElectrified = share
		if share > 0 then
			local enemy = env.enemyDB
			local ok, mult = pcall(function()
				local resist = enemy:Override(cfg, "LightningResist")
				if not resist then
					resist = enemy:Sum("BASE", cfg, "LightningResist", "ElementalResist")
						* math.max(calcLib.mod(enemy, cfg, "LightningResist", "ElementalResist"), 0)
				end
				local maxResist = enemy:Flag(nil, "DoNotChangeMaxResFromConfig") and data.misc.EnemyMaxResist
					or math.min(math.max(env.configInput.enemyLightningResist or data.misc.EnemyMaxResist, data.misc.EnemyMaxResist),
						data.misc.MaxResistCap)
				resist = math.max(math.min(resist, maxResist), data.misc.ResistFloor)
				local pen = mods:Sum("BASE", cfg, "LightningPenetration", "ElementalPenetration")
				local minPen = mods:Sum("BASE", cfg, "LightningPenetrationMinimum", "ElementalPenetrationMinimum")
				if resist > minPen then
					resist = math.max(resist - pen, minPen)
				end
				return 1 - resist / 100
			end)
			output.LedgerImpaleLightningMult = ok and mult or nil
		end
	end
	-- (RECHECK2B) + "Impaling Hits with this Weapon Impale +N times" (the 1.0 Spike Trap base / Rune Gear: traps.py's
	-- parse hook, LedgerImpaleExtraCount BASE on the trap weapon's skills)
	-- (R10 MODEL23, an UNDERCOUNT) 1.0's gems carry the count as inflict_impale_X_times_on_hit (His Vile Intrusion's
	-- levels, Shrapnel Trap 3, Impaling Blade's third, Cluster Trap 3: the 1.0 overlay's Skills/*.lua), which SkillStatMap
	-- maps to ImpaleChance 100 only, so their X was never the count; and the item lines' N (times, above). A SET each, so
	-- the largest of 0.5's 1 + additional, the gem's X and the items' N, then the "+N times" lines on top
	output.LedgerImpaleCount = math.max(1 + num(gem["number_of_additional_impaled_debuffs_to_apply"]),
			num(gem["inflict_impale_X_times_on_hit"]), times)
		+ math.max(0, mods:Sum("BASE", cfg, "LedgerImpaleExtraCount"))
	-- (R10 MODEL24, AUDIT92 A67-256, the manager's ruling 13 Dec 06:35) His Vile Intrusion (VileDisruptionPlayer) holds
	-- inflict_impale_X_times_on_hit both as a constant 1 and per level (1 at levels 1-19, 2 at 20, 3 at 25: the 1.0
	-- overlay's act_int.lua), which buildSkillInstanceStats sums: 2 / 3 / 4, the HEADLINE (the game files; poe2db's level
	-- table shows the same). The 1.0.0 patch notes read 1 / 2 / 3 (the per-level part alone): published as the row's
	-- count, LedgerImpaleCountNotes, for a gem whose set carries the stat both ways (nil otherwise)
	output.LedgerImpaleCountNotes = nil
	if set and gem["inflict_impale_X_times_on_hit"] then
		local constant, leveled = 0, false
		for _, c in ipairs(set.constantStats or { }) do
			if c[1] == "inflict_impale_X_times_on_hit" then
				constant = constant + num(c[2])
			end
		end
		for _, s in ipairs(set.stats or { }) do
			if s == "inflict_impale_X_times_on_hit" then
				leveled = true
			end
		end
		local perLevel = num(gem["inflict_impale_X_times_on_hit"]) - constant
		if leveled and constant > 0 and perLevel > 0 then
			-- (MECHR55 row 4; TRAIN180's model10 x main finding: PBEXPORT4's fold above put the gem's whole X into the
			-- additional count, so this row read the headline, 2 / 3 / 4: the count before that fold)
			output.LedgerImpaleCountNotes = math.max(1 + additionalOwn, perLevel, times)
				+ math.max(0, mods:Sum("BASE", cfg, "LedgerImpaleExtraCount"))
		end
	end
end

local function markShowAverage(env)
	for _, actor in ipairs({ env.player, env.minion }) do
		local skill = actor and actor.mainSkill
		if actor.output then
			actor.output.ShowAverage = (skill and skill.skillData and skill.skillData.showAverage) and 1 or 0
		end
	end
end

-- Icestorm's "cold_damage_cannot_chill" (its GrantedEffectStatSets ImplicitStats, game 26476662; MECH54, an OVERCOUNT):
-- PoB's SkillStatMap has no entry for it, so PoB Chills with Icestorm's cold hits (ChillChanceOnHit 100 above a 1%
-- Chill). Mapped to the ColdCannotChill flag CalcOffence's canDoAilment reads (damageType.."Cannot"..ailment, line
-- 5006). In the game files only Icestorm carries the stat (checked: Stats.json ids holding "chill" with cannot / never;
-- GrantedEffectStatSets implicit and constant stats, Mods Stat1-4, PassiveSkills; never_freeze_or_chill, Frost Darts',
-- is PoB-mapped already; never_ignite_chill_freeze_shock has no carrier there).
local function installCannotChill()
	if data and data.skillStatMap and not data.skillStatMap.cold_damage_cannot_chill then
		data.skillStatMap.cold_damage_cannot_chill = { { name = "ColdCannotChill", type = "FLAG", value = true, flags = 0, keywordFlags = 0 } }
	end
end

-- (RECHECK3E; RECHECK3C's helper, MECHBB3 line 77) Overwhelming Presence in 1.0: its two Aura stats are
-- skill_overwhelming_pressure_aura_enemy_{ailment,stun}_threshold_+%_final, "less" (the 1.0 export; the 1.0 PoB overlay's
-- act_str.lua 15003-15004), where 0.5's are the +% ids, "reduced" (L20 -24 / -25 both). PoB's SkillStatMap maps only the
-- 0.5 ids, so with the 1.0 data the aura lowered no threshold (an UNDERCOUNT). Mapped as the 0.5 entries' mods with MORE
-- in place of INC (CalcOffence reads the enemy's EnemyAilmentThreshold / EnemyStunThreshold through calcLib.mod, INC and
-- MORE alike: with PoB 0.5's data, its only mapped source, the same number).
function bridge.installOverwhelmingFinal()  -- (a bridge field: the main chunk is at LuaJIT's 200 locals)
	local map = data and data.skillStatMap
	if not map then
		return
	end
	for _, kind in ipairs({ "ailment", "stun" }) do
		local old = rawget(map, "skill_overwhelming_pressure_aura_enemy_" .. kind .. "_threshold_+%")
		local new = "skill_overwhelming_pressure_aura_enemy_" .. kind .. "_threshold_+%_final"
		if old and not rawget(map, new) then
			local entry = copyTable(old)
			for _, m in ipairs(entry) do
				if m.type == "INC" then
					m.type = "MORE"
				end
			end
			map[new] = entry
		end
	end
end

-- (RECHECK3E) the mods SkillStatMap maps a stat to, as {name, type} pairs (the test of installOverwhelmingFinal)
function bridge.statMapTypes(params)
	local out = { }
	for _, m in ipairs((data and data.skillStatMap and rawget(data.skillStatMap, params.stat)) or { }) do
		out[#out + 1] = { name = m.name, type = m.type }
	end
	return { mods = out }
end

-- Arctic Armour's burst (MECHB55; the manager 10:15 22 Nov, an UNDERCOUNT): "Deals {0} to {1} Cold Damage per Stage"
-- (arctic_armour_minimum / maximum_added_cold_damage_per_stack, its one stat set ArcticArmourPlayer, game 26650308) has no
-- entry in PoB's SkillStatMap or the set's statMap (checked: act_int.lua ArcticArmourPlayer, SkillStatMap.lua), so PoB
-- gave the burst no damage. Mapped as the skill's base Cold damage (spell_minimum / maximum_base_cold_damage's own
-- mods): PoB then scores one burst (one stage's damage) as a Cold Spell hit; its rate is models.arctic_armour_model's.
local function installArcticArmourBurst()
	if data and data.skillStatMap and not data.skillStatMap.arctic_armour_minimum_added_cold_damage_per_stack then
		data.skillStatMap.arctic_armour_minimum_added_cold_damage_per_stack = data.skillStatMap.spell_minimum_base_cold_damage
		data.skillStatMap.arctic_armour_maximum_added_cold_damage_per_stack = data.skillStatMap.spell_maximum_base_cold_damage
	end
	-- (MISSING2 U11, 24 Dec 2026; an UNDERCOUNT to 0) Icetomb's Arctic Force, the same case: "arctic_tomb_minimum /
	-- maximum_added_cold_damage_per_stage" (TriggeredArcticTombPlayer; 68-102 at gem level 20 in game 27491293 and
	-- 27643583) has no entry in PoB's SkillStatMap, 0.5's or 1.0's. One stage's damage as the skill's base Cold damage; how
	-- many stages and how often: missing2.arctic_tomb
	if data and data.skillStatMap and not data.skillStatMap.arctic_tomb_minimum_added_cold_damage_per_stage then
		data.skillStatMap.arctic_tomb_minimum_added_cold_damage_per_stage = data.skillStatMap.spell_minimum_base_cold_damage
		data.skillStatMap.arctic_tomb_maximum_added_cold_damage_per_stage = data.skillStatMap.spell_maximum_base_cold_damage
	end
end

-- (MECH140; MECH139's claimed GAP, an UNDERCOUNT) base_lightning_damage_to_deal_per_minute: PoB's SkillStatMap maps the
-- physical / fire / cold / chaos per-minute stats to SkillData <Type>Dot (div 60) but not the lightning one, though
-- CalcOffence's DoT loop (6076-6125) reads skillData.LightningDot like the others. In PoB's data only The Ravenous Fang's
-- Sulphur Gas (spectre.lua CGEArenaBeastBossSulpurGas, ArenaBeastBossMinion1_ / 2) carries it, beside an equal
-- physical part PoB already scores, so its lightning half scored 0 (checked: grep of Data/Skills for the stat; game
-- 26650308 GrantedEffectStatSetsPerLevel FloatStats holds it on 31 stat sets: monster-only skills and the tamed-beast
-- PlayerMonsterMod* auras, none of them in PoB's data). Mapped as the cold one is, with the key LightningDot.
function bridge.installLightningDotPerMinute()  -- (a bridge field: the main chunk is at LuaJIT's 200 locals)
	local cold = data and data.skillStatMap and data.skillStatMap.base_cold_damage_to_deal_per_minute
	if cold and not data.skillStatMap.base_lightning_damage_to_deal_per_minute then
		local entry = copyTable(cold)
		entry[1].value.key = "LightningDot"
		data.skillStatMap.base_lightning_damage_to_deal_per_minute = entry
	end
end

-- Damage a skill deals only "as though" (R10 MECH148, the manager's ruling 9 Dec 00:16; an OVERCOUNT before): the game's
-- text for a stat set's base damage reads "Ignites as though dealing {0} to {1} Fire damage" (Chills, for Bitter Dead), so
-- that damage never Hits (0.3.0 notes line 157: Incinerate doesn't Hit and Ignites only through the 50% Flammability gate),
-- but PoB scores it as a hit at the skill's rate (the bare Incinerate gem: 219 of its 248 Full DPS, probe POE2T14136).
-- Found by the stat set's own description scope, not by name: every Specific_Skill_Stat_Descriptions scope whose
-- <x>_minimum_base_<type>_damage line holds " as though dealing {0} to {1} " (checked: grep of PoB's StatDescriptions for
-- "as though dealing", 9 Dec: incinerate_player_statset_0 / _1, flame_wall (Flame Wall's two sets), solar_orb_statset_1,
-- volatile_dead_statset_2, bitter_dead_statset_2 (Cold, Chill), ball_lightning_statset_2 (its Fire only; its Lightning
-- hits); firewall's scope is used by no PoB skill; the other "as though" lines are grounds or a % of a stat, not a stat
-- set's base damage). After PoB's calculation, the share of the hit those types make (their <Type>HitAverage over all
-- types') leaves TotalDPS, AverageDamage, AverageHit, the With<ailment>DPS, CombinedAvg / CombinedDPS (at PoB's cull and
-- reservation multipliers, CalcOffence 6470) and the on-hit and leech rates; the ailments PoB built from it (IgniteDPS,
-- the Chill) stay: PoB's DpsMultiplier would cut those too (CalcOffence 4067 / 5399, POE2T14136). LedgerNoHitShare is
-- that share; LedgerNoHit = 1 when it's all of the hit, read by models.hits_per_second / crits_per_second (no hits, no
-- crits). Both rule sets alike (it hasn't Hit since 0.3.0). (A mirage's copy isn't cut: none of these skills has one.)
bridge.noHitCache = { }
bridge.NO_HIT_TYPES = { "Physical", "Lightning", "Cold", "Fire", "Chaos" }
function bridge.noHitTypes(set)
	set = type(set) == "table" and type(set.statSet) == "table" and set.statSet or set  -- (activeEffect.statSet wraps the
	-- granted effect's set: { statSet, index, skillFlags }, probe POE2T14139)
	local scope = set and set.statDescriptionScope
	if type(scope) ~= "string" then
		return nil
	end
	if bridge.noHitCache[scope] == nil then
		local types = { }
		local ok, desc = pcall(LoadModule, "Data/StatDescriptions/Specific_Skill_Stat_Descriptions/" .. scope)
		for _, entry in ipairs(ok and type(desc) == "table" and desc or { }) do
			for _, variant in ipairs(type(entry) == "table" and type(entry[1]) == "table" and entry[1] or { }) do
				if type(variant) == "table" and type(variant.text) == "string"
						and variant.text:find(" as though dealing {0} to {1} ", 1, true) then
					for _, stat in ipairs(entry.stats or { }) do
						local t = type(stat) == "string" and stat:match("_minimum_base_(%a+)_damage$")
						if t then
							types[t:sub(1, 1):upper() .. t:sub(2)] = true
						end
					end
				end
			end
		end
		bridge.noHitCache[scope] = types
	end
	return bridge.noHitCache[scope]
end
-- (MECHR65; models.SPREAD_KEY's note) The hits a use the search's SkillData ledgerSpreadHits gives the main skill (a main
-- Sandblast's Sand Disk), put on its output for the on-hit readers; PoB's Speed stays its uses. Above 1 only.
function bridge.setSpreadHits(env)
	local skill = env and env.player and env.player.mainSkill
	local output = env and env.player and env.player.output
	local hits = skill and skill.skillData and skill.skillData.ledgerSpreadHits
	if output and type(hits) == "number" and hits > 1 then
		output.LedgerSpreadHits = hits
		output.LedgerSpreadLife = type(skill.skillData.ledgerSpreadLife) == "number" and skill.skillData.ledgerSpreadLife or nil
	end
end
function bridge.setNoHitDamage(env)
	local skill = env and env.player and env.player.mainSkill
	local output = env and env.player and env.player.output
	local types = output and bridge.noHitTypes(skill and skill.activeEffect and skill.activeEffect.statSet)
	if not types or not next(types) then
		return
	end
	local all, gone = 0, 0
	for _, t in ipairs(bridge.NO_HIT_TYPES) do
		local v = num(output[t .. "HitAverage"])
		all = all + v
		gone = gone + (types[t] and v or 0)
	end
	if all <= 0 or gone <= 0 then
		return
	end
	local share = math.min(gone / all, 1)
	local keep = share > 0.999 and 0 or 1 - share
	local base = (skill.skillData and skill.skillData.showAverage) and num(output.AverageDamage) or num(output.TotalDPS)
	local cut = base * (1 - keep)
	output.LedgerNoHitShare = share
	output.LedgerNoHit = keep == 0 and 1 or 0
	for _, name in ipairs({ "TotalDPS", "AverageDamage", "AverageHit", "LifeOnHitRate", "ManaOnHitRate",
			"EnergyShieldOnHitRate", "LifeLeechRate", "ManaLeechRate", "EnergyShieldLeechRate" }) do
		if type(output[name]) == "number" then
			output[name] = output[name] * keep
		end
	end
	for _, name in ipairs({ "WithDotDPS", "WithBleedDPS", "WithPoisonDPS", "WithIgniteDPS", "CombinedAvg" }) do
		if type(output[name]) == "number" then
			output[name] = math.max(output[name] - cut, 0)
		end
	end
	if type(output.CombinedDPS) == "number" then
		local cull = type(output.CullMultiplier) == "number" and output.CullMultiplier or 1
		local reserve = type(output.ReservationDpsMultiplier) == "number" and output.ReservationDpsMultiplier or 1
		output.CombinedDPS = math.max(output.CombinedDPS - cut * cull * reserve, 0)
	end
end

-- (R10 ITEMS15, the manager 13 Dec 16:55: Feasting Blade, r10_models10.FEASTING_BLADE's note) Leech restores Life only in
-- Blood Harvest: with the search's LedgerLifeLeechWindow flag, the main skill's LifeLeechRate (and LifeLeechGainRate)
-- becomes LedgerLifeLeechWindowShare / 100 of itself (the Harvest share x the window's rate over the build's own: the
-- assumptions' feasting_blade sets it), after the calculation, so every reader of the output sees Leech only in the
-- window. LedgerLifeLeechRateRaw: the rate before it, the Tithe the build's Leech gathers a second outside the window.
-- (MECHR27 item 2; pickStats' MECH120 note) a dual-wield Attack's <ailment>BuildupAvg as both hands give it: PoB writes
-- it into globalOutput inside each hand's pass, the off hand's last; each hand keeps its source damage per type
-- (<ailment><type>Max), so the main hand's is the off hand's x their ratio. Alternating hands: their mean a hit; a skill
-- hitting with both weapons each use (doubleHitsWhenDualWielding): their sum a use. Anything else: `value` as it is.
function bridge.handBuildup(output, skill, field, value)
	local ailment = field:match("^(%a+)BuildupAvg$")
	local flags = skill and (skill.skillFlags or ((skill.activeEffect or { }).statSet or { }).skillFlags) or { }
	if not ailment or type(value) ~= "number" or not flags.bothWeaponAttack or type(output.MainHand) ~= "table"
		or type(output.OffHand) ~= "table" then
		return value
	end
	local function source(hand)
		local sum = 0
		for _, damageType in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
			sum = sum + (tonumber(hand[ailment .. damageType .. "Max"]) or 0)
		end
		return sum
	end
	local main, off = source(output.MainHand), source(output.OffHand)
	if off <= 0 then
		return value
	end
	local both = skill.skillData and skill.skillData.doubleHitsWhenDualWielding
	return value * (main + off) / (both and off or 2 * off)
end

function bridge.setLeechWindow(env)
	local output = env and env.player and env.player.output
	local modDB = env and env.player and env.player.modDB
	if not output or not modDB then
		return
	end
	local raw = type(output.LifeLeechRate) == "number" and output.LifeLeechRate or 0
	output.LedgerLifeLeechRateRaw = raw
	if not modDB:Flag(nil, "LedgerLifeLeechWindow") then
		return
	end
	local share = math.max(modDB:Sum("BASE", nil, "LedgerLifeLeechWindowShare"), 0) / 100
	output.LifeLeechRate = raw * share
	if type(output.LifeLeechGainRate) == "number" then
		output.LifeLeechGainRate = math.max(output.LifeLeechGainRate - raw + raw * share, 0)
	end
	output.LedgerLifeLeechWindow = share
end

-- Ailments of a main skill used 0 times a second (R10 MECH148, the manager's 05:58 order; COV76 build test bt3, an
-- OVERCOUNT: an Infernalist's Detonate Dead with no corpse on a lone boss, Speed 0, still scored Bleed 784 + Poison 494 +
-- Ignite 36). PoB's ailment stacks (CalcOffence 5253-5262) scale by Duration x uses a second (or Duration / max(Cooldown,
-- use time)), so a one-stack ailment already sits at its uptime, min(1, chance x Duration x uses), and Poison at its
-- stacks from the application rate, whenever the skill has a rate; but at Speed 0 with no cooldown it "assume[s] ... single
-- cast": the stacks stay the chance a hit (1 at 100%) and the ailment scores in full though it is never applied. Here,
-- after the calculation, a main skill with no use rate (HitSpeed / Speed 0), not triggered on death and no
-- configured stack count loses its Bleed / Ignite / Poison: their DPS fields, their share of TotalDotDPS, the With<ailment>
-- / CombinedAvg / CombinedDPS sums (at PoB's cull and reservation multipliers). GEM22's strongest_ailment_model reads no
-- uses as nothing to mix (it returns no line at 0 uses): no double cut. LedgerNoUseAilments: the DPS taken out.
bridge.NO_USE_AILMENTS = { "Bleed", "Ignite", "Poison" }

-- (BUILDTEST5 bt29; AUDIT78 A67-141) The main skill's share of its uses the search's own use cuts leave: the product of
-- its "DPS" MORE lines from these sources alone (assumptions.MANA_CAP_TAG, the cost cap; assumptions.PRESS_CAP_TAG,
-- main_cap's Combo / walking share), at the skill's own config. output.LedgerUseShare, in [0, 1]; nil with none.
-- (R10 MODEL23, AUDIT91 A67-242) + the Runic Ward cap's line (assumptions.WARD_CAP_TAG): it holds the main's uses too
bridge.USE_CUT_SOURCES = { ["Assumption:ManaCap"] = true, ["Assumption:PressCap"] = true, ["Assumption:WardCap"] = true }
-- (MECHR45) of those, the cost caps alone (the Mana cap, the Runic Ward cap): output.LedgerCostShare, in [0, 1]; nil with
-- none. packs.with_map_packs reads the map pack's fight at the main's full pace by it (packs.FULL_PACE_HITS)
bridge.COST_CUT_SOURCES = { ["Assumption:ManaCap"] = true, ["Assumption:WardCap"] = true }
function bridge.setUseShare(env)
	local skill = env and env.player and env.player.mainSkill
	local output = env and env.player and env.player.output
	if not skill or not output or not skill.skillModList then
		return
	end
	local share, found = 1, false
	local cost, costFound = 1, false  -- (MECHR45: the cost caps' own share, packs.FULL_PACE_HITS)
	for _, row in ipairs(skill.skillModList:Tabulate("MORE", skill.skillCfg, "DPS")) do
		local source = tostring(row.mod and row.mod.source or "")
		if bridge.USE_CUT_SOURCES[source] and type(row.value) == "number" then
			share, found = share * math.max(0, 1 + row.value / 100), true
			if bridge.COST_CUT_SOURCES[source] then
				cost, costFound = cost * math.max(0, 1 + row.value / 100), true
			end
		end
	end
	if found then
		output.LedgerUseShare = math.min(1, share)
	end
	if costFound then
		output.LedgerCostShare = math.min(1, cost)
	end
end
-- (MECHR67, D58, an OVERCOUNT: 2,152 DPS delivered from a Profane Ritual used 0 times a second) A Cooldown used to end this
-- rule, so a support that adds one (Hourglass) kept the whole damage over time of a skill nothing lets you use. A Cooldown
-- says how OFTEN a skill can be used, not that it is. The one case where PoB reads Speed 0 for a skill you do use on its
-- Cooldown is an INSTANT one (CalcOffence 2848: cast time 0, not triggered): kept, unless a use cut of ours holds it at 0.
function bridge.usedOnCooldown(skill, output)
	local effect, data = skill.activeEffect and skill.activeEffect.grantedEffect, skill.skillData or { }
	if not output.Cooldown or not effect or effect.castTime ~= 0 or data.castTimeOverride or data.triggered then
		return false
	end
	return not skill.skillModList or skill.skillModList:More(skill.skillCfg, "Speed") > 0
end
function bridge.setNoUseAilments(env)
	local skill = env and env.player and env.player.mainSkill
	local output = env and env.player and env.player.output
	if not skill or not output or (output.HitSpeed or output.Speed or 0) > 0 or bridge.usedOnCooldown(skill, output)
			or (skill.skillData and skill.skillData.triggeredOnDeath) then
		return
	end
	-- (BUILDTEST5; the manager's 9 Dec 07:30 / 12:41 order, SEARCHD12's POE2T17144) the same main is never used: its own
	-- skill DoT goes too (DERIVED.owndot reads this mark at no use rate)
	output.LedgerNoUse = 1
	local enemyDB = env.enemyDB or (env.enemy and env.enemy.modDB)
	local cut, damage = 0, 0
	for _, ailment in ipairs(bridge.NO_USE_AILMENTS) do
		local configured = enemyDB and enemyDB:Sum("BASE", nil, "Multiplier:" .. ailment .. "Stacks") or 0
		local dps = num(output["Total" .. ailment .. "DPS"] or output[ailment .. "DPS"])
		if configured <= 0 and dps > 0 then
			cut, damage = cut + dps, damage + num(output[ailment .. "Damage"])
			for _, name in ipairs({ ailment .. "DPS", "Total" .. ailment .. "DPS", ailment .. "Damage" }) do
				if type(output[name]) == "number" then
					output[name] = 0
				end
			end
			if type(output["With" .. ailment .. "DPS"]) == "number" then
				output["With" .. ailment .. "DPS"] = math.max(output["With" .. ailment .. "DPS"] - dps, 0)
			end
		end
	end
	if cut <= 0 then
		return
	end
	output.LedgerNoUseAilments = cut
	if type(output.TotalDotDPS) == "number" then
		output.TotalDotDPS = math.max(output.TotalDotDPS - cut, 0)
	end
	if type(output.CombinedAvg) == "number" then
		output.CombinedAvg = math.max(output.CombinedAvg - damage, 0)
	end
	if type(output.CombinedDPS) == "number" and not (skill.skillData and skill.skillData.showAverage) then
		local cull = type(output.CullMultiplier) == "number" and output.CullMultiplier or 1
		local reserve = type(output.ReservationDpsMultiplier) == "number" and output.ReservationDpsMultiplier or 1
		output.CombinedDPS = math.max(output.CombinedDPS - cut * cull * reserve, 0)
	end
end

-- The game's is_area_damage on a stat set (GEM2, 14 Nov 2026; an UNDERCOUNT): PoB maps no is_area_damage (checked: grep
-- of SkillStatMap.lua and Modules/*.lua finds none) and gives a set ModFlag.Area only from its baseFlags.area
-- (CalcActiveSkill 601; CalcOffence 581 sets skillFlags.area later from a radius, after the mod flags are built), so
-- "increased Area Damage" missed sets the game marks area damage: GEM1's probe POE2T2016 read x1.0 with 100% increased
-- Area Damage on Voltaic Barrier, Herald of Blood's Explosion, Bitter Dead's Explosion and Core, Catalysing Discharge's
-- Fire / Lightning / Cold, Midnight Zenith's Crystal, Falling Thunder's Projectile, Tempest Flurry's Third / Fourth Strike.
-- Every PoB stat set carrying the stat (in its stats or a non-zero constantStats entry) gets baseFlags.area: the game's own
-- marking, nothing else changed (scratch/gem2/area_scan.py lists the 91 sets without the flag, 64 of them spectres').
-- (MECHR67, D76) baseFlags.ledgerReviving on a skill's first stat set where any of its sets carries the game's
-- is_resummoning_minion: what the "Temporary Minion Skills" line above asks (ModStore's BaseFlag tag reads that set)
function bridge.markRevivingMinions()
	for _, effect in pairs(data.skills) do
		local sets = type(effect) == "table" and effect.statSets or { }
		local reviving = false
		for _, set in pairs(sets) do
			for _, stat in ipairs(set.stats or { }) do
				reviving = reviving or stat == "is_resummoning_minion"
			end
			for _, stat in ipairs(set.constantStats or { }) do
				reviving = reviving or (stat[1] == "is_resummoning_minion" and (stat[2] or 0) ~= 0)
			end
		end
		if reviving and sets[1] then
			sets[1].baseFlags = sets[1].baseFlags or { }
			sets[1].baseFlags.ledgerReviving = true
		end
	end
end
local function installAreaDamageFlag()
	if not (data and data.skills) or data.ledgerAreaDamageFlag then
		return
	end
	data.ledgerAreaDamageFlag = true
	bridge.markRevivingMinions()  -- (MECHR67)
	for _, effect in pairs(data.skills) do
		for _, set in pairs(type(effect) == "table" and effect.statSets or { }) do
			local area = false
			for _, stat in ipairs(set.stats or { }) do
				if stat == "is_area_damage" then
					area = true
				end
			end
			for _, stat in ipairs(set.constantStats or { }) do
				if stat[1] == "is_area_damage" then
					area = (stat[2] or 0) ~= 0
				end
			end
			if area then
				set.baseFlags = set.baseFlags or { }
				set.baseFlags.area = true
			end
			-- (GEM66; the coverage ranking's base_is_projectile) the same for the game's projectile marking: PoB's
			-- projectile ModFlag comes from baseFlags.projectile only (CalcActiveSkill 170-179), and four player sets
			-- carry base_is_projectile without it (Acidic Concoction's Acidic Burst, Coursing Current, Mirror of
			-- Refraction, Runeforged Blades; COVC1's flagcheck found every other carrier flagged): "increased Projectile
			-- Damage" and the other projectile lines missed them (an UNDERCOUNT)
			local projectile = false
			for _, stat in ipairs(set.stats or { }) do
				if stat == "base_is_projectile" then
					projectile = true
				end
			end
			if projectile and not (set.baseFlags and set.baseFlags.projectile) then
				set.baseFlags = set.baseFlags or { }
				set.baseFlags.projectile = true
			end
		end
	end
end

-- Corpse explosions PoB never calculates (MECH-B, MECHB26): Xibaqua's Rending's Fiery Reclamation (TriggeredXibaquasRendingPlayer)
-- "Deals Fire damage in an area around the exploding Corpse based on its maximum Life", but PoB's data gives it no
-- baseFlags and its skill types (the game's ActiveSkills triggered_detonate_dead_on_landing: SkillGrantedBySupport, Area,
-- Fire, Triggerable, Triggered, InbuiltTrigger, AttackInPlace, TargetsDestructibleCorpses) hold no Attack, Damage or
-- Projectile, so CalcActiveSkill 179 never sets skillFlags.hit and CalcOffence 4214 deals none of its damage. Its stat set
-- gets baseFlags.hit (the skill's types are left alone: adding Damage would change which supports apply). Its explosion
-- taken as a Hit, as PoB scores the other corpse explosions (Decompose: UNVERIFIED for this one). Its damage settings
-- (explodeCorpse, 6% of the corpse's Life as Fire) come from the model (models.corpse_explosion_mods), its rate from the
-- corpses the build makes (models.corpse_model).
local CORPSE_EXPLOSION_HITS = { "TriggeredXibaquasRendingPlayer" }
local function installCorpseExplosionHits()
	if not (data and data.skills) then
		return
	end
	for _, id in ipairs(CORPSE_EXPLOSION_HITS) do
		for _, set in pairs((data.skills[id] or { }).statSets or { }) do
			set.baseFlags = set.baseFlags or { }
			set.baseFlags.hit = true
		end
	end
end

-- Fist of Kalguur's Aftershock (MECH-B, MECHB53): TriggeredFistOfKalguurPlayer ("Fist of Kalguur", the rune that
-- "erupts in an Aftershock after a duration"; 490% of attack damage at level 20) is an Attack / Area / Melee / Slam skill
-- in PoB's skill types, but its one stat set has empty baseFlags, so PoB computes no damage for it (probe POE2T4803:
-- AverageDamage 0). Its set gets baseFlags attack / area / melee from its own skill types (nothing else changed); its
-- rate comes from the model (models.kalguur_rune_model: the boosted Slams' hits, its rune limit and duration).
-- (GEM43, RESEARCH59 R59-3, MEDIUM) Shockwave Totem's "Jagged Ground Eruption" set (ShockwaveTotemQuakePlayer set 2) as
-- Melee. The game's set (GrantedEffectStatSets ShockwaveTotemJaggedQuakePlayer, 26650308) has empty implicit and
-- constant stats and the flag R59-3 reads as "inherits the set before" (on 122 of 8,284 sets, almost all a skill's
-- secondary hits: Earthquake's Aftershock, Sunder's / Boneshatter's Shockwave); the set before, the Slam, holds
-- attack_is_melee_override, and the active skill's types hold Melee. PoB's copy of the set lists
-- attack_is_melee_override too but gives baseFlags totem / attack / area without melee, and PoB reads that stat nowhere
-- (SkillStatMap.lua, Modules/*.lua: no hit), so "Melee Damage" lines missed the set PoB scores for the skill (probe
-- scratch/gem43/probe_eruption.py: "100% increased Melee Damage" doubled the Slam set, 12.2 -> 24.5, and left the
-- Eruption at 44.2). The flag is added only where PoB lacks it and recorded on the set (bridgeAddedFlags); setRates gives
-- the set's DPS without it too (TotalDPSWithoutAdded), for models.set_flag_model's "not melee" row. (No new main-chunk
-- locals: bridge.lua's main function is at Lua's 200-local limit.)
-- A support's BUFF seconds kept off every skill's duration (MECH-B, MECHB76; AUDIT42 A42-39, a PoB OVERCOUNT). PoB maps
-- Ice Bite I / II's support_ice_bite_base_buff_duration (sup_int.lua) and Innervate's buff duration (sup_dex.lua) as
-- mod("Duration", "BASE", ..., GlobalEffect Buff) with no effectName: CalcActiveSkill (1053-1100) moves a GlobalEffect
-- mod into a buff named after the ACTIVE skill and CalcPerform merges it into the player's modDB, so while the condition
-- holds (Frozen recently, killed a Shocked enemy) EVERY skill's base duration gets the buff's +5 / +6 s (CalcOffence 454 /
-- 2008: b16's Tornado Shot, which no Ice Bite supports, 12.18 -> 17.03 s, POE2T9159). The game gives those seconds to the
-- buff only (gem_stat_descriptions, game 26650308: "Gain {0}% of Damage as Cold Damage for {1} seconds on Freezing an
-- enemy with Supported Skills"; Innervate's the same "for {1} seconds on killing a Shocked enemy"). Each such mod (a support's statMap mod Duration / PrimaryDuration
-- BASE carrying a GlobalEffect Buff tag: found by that meaning, not by id; checked: these three are all PoB 0.23 has,
-- grep over Data/Skills and SkillStatMap) becomes SupportBuffDuration BASE without the GlobalEffect tag: it stays on the
-- supported skill's own mod list, where useRates reads it (buffDuration), and no PoB calculation reads that name. The
-- mod tables are changed in place (the bridge's skill copies share them). Field, not a main-chunk local (the 200 limit).
function bridge.installSupportBuffDurations()
	if not (data and data.skills) then
		return
	end
	for _, skill in pairs(data.skills) do
		if skill.support then
			for _, set in pairs(skill.statSets or { }) do
				for _, entry in pairs(set.statMap or { }) do
					for _, m in ipairs(type(entry) == "table" and entry or { }) do
						if type(m) == "table" and m.type == "BASE" and (m.name == "Duration" or m.name == "PrimaryDuration") then
							for k = #m, 1, -1 do
								local tag = m[k]
								if type(tag) == "table" and tag.type == "GlobalEffect" and tag.effectType == "Buff" then
									table.remove(m, k)
									m.name = "SupportBuffDuration"
								end
							end
						end
					end
				end
			end
		end
	end
end

local ATTACK_SET_FLAGS = { TriggeredFistOfKalguurPlayer = { attack = true, area = true, melee = true } }
local function installAttackSetFlags()
	if not (data and data.skills) then
		return
	end
	for id, flags in pairs(ATTACK_SET_FLAGS) do
		for _, set in pairs((data.skills[id] or { }).statSets or { }) do
			set.baseFlags = set.baseFlags or { }
			for flag, on in pairs(flags) do
				set.baseFlags[flag] = on
			end
		end
	end
	-- (GEM43, R59-3) the per-set readings, above
	local readings = { ShockwaveTotemQuakePlayer = { ["Jagged Ground Eruption"] = { melee = true } } }
	for id, bySet in pairs(readings) do
		for _, set in pairs((data.skills[id] or { }).statSets or { }) do
			local flags = bySet[set.label or ""]
			if flags then
				set.baseFlags = set.baseFlags or { }
				for flag in pairs(flags) do
					if not set.baseFlags[flag] then
						set.baseFlags[flag] = true
						set.bridgeAddedFlags = set.bridgeAddedFlags or { }
						set.bridgeAddedFlags[flag] = true
					end
				end
			end
		end
	end
end

-- A `share:` line's parsed modifiers counted at the share (COV17; COV32 made it shared by installLedgerShare and
-- installLedgerBonded): each at value / 100 x Multiplier:LedgerShare<share>, the share in whole percent.
local function ledgerShareMods(list, share)
	local tagged = { }
	for _, parsed in ipairs(list) do
		local copy = copyTable(parsed)
		if type(copy.value) == "number" then
			copy.value = copy.value / 100
		elseif type(copy.value) == "table" and type(copy.value.mod) == "table"
				and type(copy.value.mod.value) == "number" then
			copy.value.mod.value = copy.value.mod.value / 100  -- (a LIST of one nested mod)
		end
		-- (COV31) the share first: PoB evaluates tags in order and a PercentStat tag rounds its product
		-- up (ModStore m_ceil), so a share after it would round 1/100 of the value up (The Lethal Draw: 100 for 92)
		table.insert(copy, 1, { type = "Multiplier", var = "LedgerShare" .. share })
		tagged[#tagged + 1] = copy
	end
	return tagged
end

-- The ledger's stand-ins for a socketed rune's / Idol's Bonded line PoB can't parse (COV13; builder/ledger/items.py):
-- the item text carries each as "LedgerBonded:<augment type> <line>", which PoB can't parse; before PoB builds the
-- item's modifiers, a copy of it goes in the item's rune lines as a Bonded line of that augment type, so PoB's own
-- Bonded switch (CanUseBonded from the tree, an Idol's SocketedIdolsUseBondedModifiers; Item.lua
-- GetActiveModListForSlotNum) decides whether it counts, and the socketed-rune effect scales it as the rune's own line.
-- UpdateRunes rebuilds the rune lines from the rune names, so the copies are made again on every build of the list.
local ledgerBondedInstalled = false
local function installLedgerBonded()
	local class = not ledgerBondedInstalled and common and common.classes and common.classes.Item
	if not class or not class.BuildModList then
		return
	end
	local buildModList = class.BuildModList
	class.BuildModList = function(self, ...)
		local runeLines, explicit = rawget(self, "runeModLines"), rawget(self, "explicitModLines")
		if runeLines and explicit then
			for i = #runeLines, 1, -1 do
				if runeLines[i].ledgerBonded then
					table.remove(runeLines, i)
				end
			end
			for _, modLine in ipairs(explicit) do
				local augment, rest = tostring(modLine.line or ""):match("^LedgerBonded:(%a+)%s+(.+)$")
				if augment then
					-- (COV32) a `share:` stand-in ("LedgerShare:<Name> <line>"): <line>'s modifiers at the share
					local share, inner = rest:match("^LedgerShare:(%w+)%s+(.+)$")
					local list, extra = modLib.parseMod(inner or rest)
					if list and not extra and share then
						list = ledgerShareMods(list, share)
					end
					if list and not extra then
						runeLines[#runeLines + 1] = { line = "Bonded: " .. rest, order = math.huge, modList = list,
							rune = true, enchant = true, bonded = true, augmentType = augment, ledgerBonded = true }
					end
				end
			end
		end
		return buildModList(self, ...)
	end
	ledgerBondedInstalled = true
end

-- The ledger's `share:` lines on items (COV17; builder/ledger item_lines): the item text carries each as
-- "LedgerShare:<Name> <line>", which PoB can't parse (its modLine keeps leftover text, so PoB applies nothing). Before PoB
-- builds the item's modifiers, such an explicit line gets <line>'s modifiers (at the item's roll, as getRangedModList
-- would give them), each at value / 100 x Multiplier:LedgerShare<Name>, the share (or count) in whole percent that the
-- assumptions set (assumptions.ledger_conditions), as applyLedger does for a passive's `share:` line. A line PoB still
-- can't parse stays as it was (applies nothing).
-- (COV75, R10; 1.0.0 line 1427) "Fox Idol no longer grants the benefits of its own Bonded Modifier when socketed into
-- Body Armour." PoB's Idol-only unlock (the item's SocketedIdolsUseBondedModifiers; Item.lua GetActiveModListForSlotNum)
-- adds every socketed Idol's Bonded lines, the Fox Idol's own "+5% to Quality of all Skills" too (an OVERCOUNT at 1.0).
-- Under the 1.0 rules (POE2_RULES not "0.5", builder/rules10.py) and the Idol-only state (no Wisdom of the Maji: that
-- unlock still takes every Bonded line, the Fox Idol's included, MEDIUM: the note names the Fox Idol's own unlock only),
-- the Fox Idol's own Bonded line is marked off before PoB picks the lines. Which line is its own: the item holds a Fox
-- Idol and the Idol line reads "to Quality of all Skills" (checked: runes.json, every augment's Bonded lines: only the
-- Fox Idol's Body Armour row has "Quality of all Skills"). A bridge.* field, not a local (the 200-locals rule).
-- (COV75; AUDIT67 A67-30 and the manager's 21:11 ruling: THE one Lua accessor is REL1's global rules10_on(), r10-rel
-- 443facbc8, which reads ITEMS1's BRIDGE_RULES10 flag first, else POE2_RULES.) A pass-through only: it calls rules10_on()
-- once the train merges r10-rel; until then the same two reads in the same order. TRAIN170 may drop it for rules10_on().
function bridge.cov75Rules10()
	return rules10_on()  -- (TRAIN171: the pass-through, the fallback dropped)
end

function bridge.installFoxIdolOwnBonded()
	local class = common and common.classes and common.classes.Item
	if not class or not class.GetActiveModListForSlotNum or class.cov75FoxIdol then
		return
	end
	class.cov75FoxIdol = true
	local getActive = class.GetActiveModListForSlotNum
	class.GetActiveModListForSlotNum = function(self, slotNum, canUseBonded)
		if bridge.cov75Rules10() and not canUseBonded and self.socketedIdolsUseBondedModifiers then
			local fox = false
			for _, name in ipairs(self.runes or { }) do
				if name == "Fox Idol" then
					fox = true
				end
			end
			for _, modLine in ipairs(fox and self.runeModLines or { }) do
				if modLine.bonded and modLine.augmentType == "Idol"
						and tostring(modLine.line or ""):lower():find("to quality of all skills", 1, true) then
					modLine.augmentType = "IdolFoxOwn"
					self.activeBondedState = nil
				end
			end
		end
		return getActive(self, slotNum, canUseBonded)
	end
end

-- (POBA3, probes POE2T18200-18202) an item's "N% chance to gain Onslaught for N seconds on Hit" is PoB's
-- Condition:Onslaught FLAG with the Hit ModFlag (ModCache 1482). A bridge.* field, not a local (the 200-locals rule).
function bridge.installOnslaughtHitFlagDrop()
	local class = common and common.classes and common.classes.Item
	if not class or not class.BuildModListForSlotNum or class.poba3OnslaughtHit then
		return
	end
	class.poba3OnslaughtHit = true
	local build = class.BuildModListForSlotNum
	class.BuildModListForSlotNum = function(self, baseList, slotNum)
		-- (POBA3, probe POE2T18200) an item's "N% chance to gain Onslaught for N seconds on Hit" is PoB's
		-- Condition:Onslaught FLAG with the Hit ModFlag (ModCache 1482): it leaves the Onslaught buff's speed off
		-- (CalcPerform 621 asks with no cfg) but a hit skill's "while you have Onslaught" lines read it as on 100% of the
		-- time (ModStore 413; the probe: "50% increased Damage while you have Onslaught" + the 10% line, Spark 88.4 ->
		-- 132.7 DPS, speed unchanged: an OVERCOUNT). Dropped here, so our onslaught_uptime (conditions.py 5305-5316),
		-- which reads the line's chance and duration at the build's hit rate and sets buffOnslaught at UPTIME, decides
		-- the buff and its lines together. Only this untagged Hit-flagged FLAG (other Onslaught lines carry tags).
		local out = build(self, baseList, slotNum)
		if type(out) == "table" then
			for i = #out, 1, -1 do
				local mod = out[i]
				if mod and mod.name == "Condition:Onslaught" and mod.type == "FLAG" and mod.flags == ModFlag.Hit
						and mod.keywordFlags == 0 and not mod[1] then
					table.remove(out, i)
				end
			end
		end
		return out
	end
end

-- (ITEMS24, 17 Dec 2026) a weapon base name the 1.0 game holds as several rows (builder/data/weapon_bases_10.json
-- "variants": Runemastered Torment Club's six, Mjolner's Lightning 85-403 among them) is ONE entry in PoB's data.itemBases
-- (the last row wins), so a unique's other anvil rows can't be named by base. An item line "LedgerWeaponBase:<Field>
-- <value>" (base_variants.weapon_row_copies: every field of the row, AttackRateBase / CritChanceBase / Range / <Type>Min /
-- <Type>Max) gives THIS item its own copy of the base with that weapon row (the base's damage types not named are 0), so
-- Item.lua's weaponData reads the row's base damage, crit, attack rate and range before the item's local modifiers, as it
-- does for any base. The line itself parses to a marker modifier ("LedgerWeaponBase<Field>") that nothing reads. Real
-- PoB POE2T31651: each row moves Speed / CritChance / DPS; PoB's kept row with its own lines reads as without them.
-- A bridge.* field (the main chunk's 200-locals rule).
function bridge.installLedgerWeaponBase()
	local class = common and common.classes and common.classes.Item
	if not class or not class.BuildModList or class.items24WeaponBase then
		return
	end
	class.items24WeaponBase = true
	local pattern = "^LedgerWeaponBase:(%u%a+)%s+(%-?[%d%.]+)$"  -- (its parse: the raw ledger modifiers' hook above)
	local buildModList = class.BuildModList
	class.BuildModList = function(self, ...)
		local row
		for _, kind in ipairs({ "implicitModLines", "explicitModLines" }) do
			for _, modLine in ipairs(rawget(self, kind) or { }) do
				local field, value = tostring(modLine.line or ""):match(pattern)
				if field and tonumber(value) then
					row = row or { }
					row[field] = tonumber(value)
				end
			end
		end
		local base = rawget(self, "base")
		local own = base and base.ledgerWeaponRowOf or base
		if row and own and own.weapon then
			local weapon = { }
			for key, value in pairs(own.weapon) do
				if not (type(value) == "number" and key:match("^%u%l+M[ia][nx]$")) then
					weapon[key] = value
				end
			end
			for key, value in pairs(row) do
				weapon[key] = value
			end
			local copy = { }
			for key, value in pairs(own) do
				copy[key] = value
			end
			copy.weapon = weapon
			copy.ledgerWeaponRowOf = own
			self.base = copy
		elseif own ~= base then
			self.base = own
		end
		return buildModList(self, ...)
	end
end

local ledgerShareInstalled = false
local function installLedgerShare()
	local class = not ledgerShareInstalled and common and common.classes and common.classes.Item
	if not class or not class.BuildModList then
		return
	end
	local buildModList = class.BuildModList
	class.BuildModList = function(self, ...)
		for _, kind in ipairs({ "explicitModLines", "implicitModLines" }) do
			for _, modLine in ipairs(rawget(self, kind) or { }) do
				local share, rest = tostring(modLine.line or ""):match("^LedgerShare:(%w+)%s+(.+)$")
				if share then
					if rest:find("%((%-?%d+%.?%d*)%-(%-?%d+%.?%d*)%)") then
						rest = itemLib.applyRange(rest, modLine.range or main.defaultItemAffixQuality or 0.5,
							modLine.valueScalar, modLine.corruptedRange)
					end
					local list, extra = modLib.parseMod(rest)
					if list and not extra then
						modLine.modList, modLine.extra, modLine.ledgerShare = ledgerShareMods(list, share), nil, share
					end
				end
			end
		end
		return buildModList(self, ...)
	end
	ledgerShareInstalled = true
end

-- A granted skill under the id the ledger names (COV30; ledger `pob_wrong` entries with `skill_id`, ledger.wrong): an
-- item line tagged "{tags:LedgerSkill_<id>}" keeps its own text ("Grants Skill: Level 20 Lightning Bolt", which PoB's
-- ModParser maps by lower-case name to one gem id, gemIdLookup), and the skill the item grants from it is <id>
-- instead, at the same level (item.grantedSkills, which CalcSetup reads; PoB's parsed mods stay as they are). The Voltaic Staff's castable Lightning Bolt is LightningBoltPlayer; PoB's
-- lookup ends on Choir of the Storm's triggered UniqueBreachLightningBoltPlayer for every carrier. PoB keeps the tag on the line (Item.lua 991-994) and writes it back on export.
local ledgerSkillInstalled = false
-- (ROLES12, installLedgerSkill's note) { line = a lower-case Lua pattern of the item's trigger line, skillId = the
-- grant PoB makes castable } for granted skills the game makes trigger-only
bridge.itemTriggerGrants = {
	{ line = "^trigger spark skill on killing a shocked", skillId = "SparkPlayer" },
	-- Dusk Vigil: UniqueTriggerEmberFusilladeOnSpellCast1 grants UniqueDuskVigilTriggeredBlazingClusterPlayer (Spell,
	-- Triggered, InbuiltTrigger; its one grant source, checked: ModGrantedSkills / ItemInherentSkills, scratch/roles12/
	-- dvmgs.py); PoB grants the castable EmberFusilladePlayer. Only its group's press / cost change: dusk_vigil_model rates it
	{ line = "^trigger ember fusillade skill on casting a spell", skillId = "EmberFusilladePlayer" },
	-- Decompose: Corpsewade (UniqueTriggerDecomposeOnStep1, "Trigger Decompose every 1.2 metres travelled") and the
	-- Bloodforged boots prefix (ConquerorsBootsDecompose1, "Grants Skill: Decompose") both grant CorpsewadeCorpseCloudPlayer
	-- (Triggered, InbuiltTrigger, its own travel trigger); no mod or base grants the castable CorpseCloudPlayer PoB gives
	-- (checked: every ModGrantedSkills / ItemInherentSkills row of either effect, scratch/roles12/cc.py; the ROLES12 sweep,
	-- scratch/roles12/sweep.py). So any item's Decompose grant is triggered
	{ line = "^grants skill: .*decompose$", skillId = "CorpseCloudPlayer" },
}
-- (ROLES13) { line = a lower-case Lua pattern of a Bloodforged trigger line, skillId = the game's own effect, which
-- engine/data10_patch.lua (BLOODFORGED_10) adds to PoB's data } for the three live prefixes PoB built nothing for: its
-- name lookup lands on the support gem of that name (ROLES12's sweep). The item gets the skill, triggered (no press, no
-- cost, no button: ROLES11 / ROLES12), at level 20: ModGrantedSkills gives no level (a labelled stand-in, as
-- builder/search/bloodforged.py's GRANT_LEVEL). r10_gemr1.bloodforged_triggers rates each from the build's own events
bridge.bloodforgedGrants = {
	{ line = "^trigger elemental discharge when you consume ignite", skillId = "TriggeredElementalDischargeOnConsumeIgnitePlayer" },
	{ line = "^trigger accelerated growth when you drench an? ", skillId = "TriggeredAcceleratedGrowthOnDrenchPlayer" },
	{ line = "^spend an endurance charge if able when you slam to trigger crater", skillId = "TriggeredCraterFromEnduranceChargePlayer" },
}
bridge.BLOODFORGED_GRANT_LEVEL = 20
local function installLedgerSkill()
	local class = not ledgerSkillInstalled and common and common.classes and common.classes.Item
	if not class or not class.BuildModList then
		return
	end
	local buildModList = class.BuildModList
	class.BuildModList = function(self, ...)
		local result = buildModList(self, ...)
		-- After PoB's build: a ranged line ("Level (1-20)") gets a fresh modList inside it (getRangedModList), so the
		-- tagged lines' ExtraSkill values are read now, and the item's grantedSkills (built from baseModList's
		-- ExtraSkill list in order, skipping "Unknown": Item.lua 2845-2858) take the ledger's id where they came from one
		local wanted = { }
		for _, kind in ipairs({ "explicitModLines", "implicitModLines", "enchantModLines" }) do
			for _, modLine in ipairs(rawget(self, kind) or { }) do
				local skillId
				for _, tag in ipairs(modLine.modTags or { }) do
					skillId = skillId or tag:match("^LedgerSkill_(%w+)$")
				end
				if skillId and data.skills[skillId] then
					for _, parsed in ipairs(modLine.modList or { }) do
						if parsed.name == "ExtraSkill" and type(parsed.value) == "table" then
							wanted[parsed.value] = skillId
						end
					end
				end
			end
		end
		-- (PBEXPORT9, ITEMS26) an item on a base whose game implicit grants a WEAPON Parry (the 1.0 data's added
		-- ParrySwordTwoHandPlayer / ParryDaggerPlayer: engine/data10_patch.lua, weaponParry10.bases) gets that skill where
		-- PoB's "Grants Skill: Parry" (ModParser's lookup by name) gave the buckler's ParryPlayer
		local parryOf = bridge.weaponParryOf and bridge.weaponParryOf(rawget(self, "baseName"))
		if parryOf and rawget(self, "grantedSkills") then
			for _, granted in ipairs(self.grantedSkills) do
				if granted.skillId == parryOf.from then
					granted.skillId = parryOf.id
				end
			end
		end
		-- (ROLES12) a granted skill the game makes TRIGGER-ONLY, which PoB grants as the castable gem: Earthbound's
		-- "Trigger Spark Skill on killing a Shocked Enemy" grants UniqueEarthboundTriggeredSparkPlayer (Spell, Triggered,
		-- InbuiltTrigger: game 27491293 ModGrantedSkills row 7, Mods UniqueTriggerSparkOnKillingShockedEnemy1; the one
		-- Spark-granting mod or base, checked: every ModGrantedSkills / ItemInherentSkills row whose GemEffects name a
		-- Spark effect, scratch/roles12/eb3.py), but PoB has no such entry and its "Grants Skill: Level (1-20) Spark"
		-- gives SparkPlayer, a castable spell with a Mana cost (COV79 GRANT_VARIANTS_CHECKED: equal stats). Its grant
		-- is marked triggered (Item.lua 2854 -> CalcSetup 1963 activeGemInstance.triggered), so useRates / activeSkills
		-- read it as item-triggered (ROLES11: no press, no cost, not a Spell you cast); models.item_trigger_model rates it
		if rawget(self, "grantedSkills") then
			for _, rule in ipairs(bridge.itemTriggerGrants) do
				local carried = false
				for _, kind in ipairs({ "explicitModLines", "implicitModLines", "enchantModLines" }) do
					for _, modLine in ipairs(rawget(self, kind) or { }) do
						carried = carried or (type(modLine.line) == "string" and modLine.line:lower():match(rule.line) ~= nil)
					end
				end
				if carried then
					for _, granted in ipairs(self.grantedSkills) do
						if granted.skillId == rule.skillId then
							granted.triggered = true
						end
					end
				end
			end
		end
		-- (ROLES13) the Bloodforged trigger lines PoB grants nothing for: the game's own skill (bloodforgedGrants)
		if rawget(self, "grantedSkills") and data and data.skills then
			for _, rule in ipairs(bridge.bloodforgedGrants) do
				local carried = false
				for _, kind in ipairs({ "explicitModLines", "implicitModLines", "enchantModLines" }) do
					for _, modLine in ipairs(rawget(self, kind) or { }) do
						carried = carried or (type(modLine.line) == "string" and modLine.line:lower():match(rule.line) ~= nil)
					end
				end
				local have = false
				for _, granted in ipairs(self.grantedSkills) do
					have = have or granted.skillId == rule.skillId
				end
				if carried and not have and data.skills[rule.skillId] then
					table.insert(self.grantedSkills, { skillId = rule.skillId, level = bridge.BLOODFORGED_GRANT_LEVEL,
						source = self.modSource, triggered = true })
				end
			end
		end
		if next(wanted) and rawget(self, "baseModList") and rawget(self, "grantedSkills") then
			local i = 0
			for _, skill in ipairs(self.baseModList:List(nil, "ExtraSkill")) do
				if skill.name ~= "Unknown" then
					i = i + 1
					local granted = self.grantedSkills[i]
					if wanted[skill] and granted and granted.skillId == skill.skillId then
						granted.skillId = wanted[skill]
					end
				end
			end
		end
		return result
	end
	ledgerSkillInstalled = true
end

-- Whether PoB applies this rune line now: a Bonded line only under the item's current Bonded state, which
-- GetActiveModListForSlotNum sets on each calculation ("all": CanUseBonded; "idol": an Idol's own lines only)
local function runeLineApplies(item, modLine)
	if not modLine.bonded then
		return true
	end
	local state = rawget(item, "activeBondedState")
	return state == "all" or (state == "idol" and modLine.augmentType == "Idol")
end

-- Cost warnings in a what-if (SEARCH9; a stats flag the search needs): PoB lists the skills whose cost a pool can't pay
-- only in its MAIN-mode output (Calcs.lua 533-560, buildOutput), so a what-if (CALCULATOR mode, getMiscCalculator) never
-- had them, and the search couldn't see a Runic Ward cost it couldn't pay until it committed (2b75b's Transmutation
-- Explosion, MECHB12). Here a CALCULATOR output gets the same lists by PoB's own test, each skill's cost read from the
-- committed build's MAIN pass (GlobalCache.cachedData.MAIN, wiped at each rebuild) against this what-if's pools. A cost
-- the what-if itself changes is read for the main skill only (objective.cost_short); for other skills the committed cost.
local COST_POOLS = { LifeUnreserved = "LifeCost", ManaUnreserved = "ManaCost", Rage = "RageCost", Ward = "WardCost",
	EnergyShield = "ESCost" }
local function setCostShort(env)
	local output = env and env.mode == "CALCULATOR" and env.player and env.player.output
	local main = GlobalCache and GlobalCache.cachedData and GlobalCache.cachedData.MAIN
	if not output or not main or not cacheSkillUUID then
		return
	end
	local protects = env.modDB and env.modDB:Flag(nil, "EnergyShieldProtectsMana")
	local found = { }
	for _, skill in ipairs(env.player.activeSkillList or { }) do
		local ok, uuid = pcall(cacheSkillUUID, skill, env)
		local cached = ok and main[uuid]
		if cached and cached.Env and (not skill.triggeredBy or skill.triggeredBy.grantedEffect.id ~= "SupportBlasphemyPlayer") then
			for pool, costResource in pairs(COST_POOLS) do
				local cost = cached.Env.player.output[costResource]
				if cost then
					local totalPool = (protects and costResource == "ManaCost" and output.EnergyShield or 0) + (output[pool] or 0)
					if totalPool < cost then
						local rawPool = pool:gsub("Unreserved$", "")
						local reservation = cached.Env.player.mainSkill and cached.Env.player.mainSkill.skillData[rawPool .. "ReservedPercent"]
						if not reservation or (totalPool + math.ceil((output[rawPool] or 0) * reservation / 100)) < cost then
							found[costResource] = found[costResource] or { }
							table.insert(found[costResource], skill.activeEffect.grantedEffect.name)
						end
					end
				end
			end
		end
	end
	for costResource, list in pairs(found) do
		output[costResource .. "WarningList"] = output[costResource .. "WarningList"] or list
	end
	-- (SEARCH69; COV78's bt01 F2) PoB's Eternal Life cost warning by its own test (Calcs.lua 561: the EternalLife flag, a
	-- skill with a Life cost, EnergyShieldRecoveryCap > 0), MAIN-mode only there: here for a what-if too, the main skill's
	-- Life cost read from the what-if itself (an item adding "Extra Life Cost", The Covenant), the others' from the commit
	if output.EternalLifeWarning == nil and env.modDB and env.modDB:Flag(nil, "EternalLife")
			and (output.EnergyShieldRecoveryCap or 0) > 0 then
		local paysLife = (output.LifeCost or 0) > 0
		for _, skill in ipairs(paysLife and { } or env.player.activeSkillList or { }) do
			local ok, uuid = pcall(cacheSkillUUID, skill, env)
			local cached = ok and main[uuid]
			if cached and cached.Env and (cached.Env.player.output.LifeCost or 0) > 0 then
				paysLife = true
				break
			end
		end
		output.EternalLifeWarning = paysLife or nil
	end
end

-- Skills a support gem grants, at the supported skill's level (MECHB16, an UNDERCOUNT). PoB makes a support's granted
-- active skill (gemData.additionalGrantedEffects) at the support gem instance's own level (CalcSetup 2288, level =
-- gemInstance.level), and a PoE2 support has one level, so Poison Spores' Pustule, Impending Doom's Doom Blast and the
-- rest are scored at level 1. The game: such a skill has its own 40 levels (GrantedEffectsPerLevel and
-- GrantedEffectStatSetsPerLevel, game 26476662: e.g. TriggeredPoisonSporesPustule 40 rows against SupportPoisonSpores'
-- 1), and poe2db's Toxic Pustule reads "This Skill will copy the Level of the Gem it is Socketed in" (supports are
-- socketed in the skill gem they support). So a granted skill with more than one level takes the level of the first
-- active gem of its group, as PoB calculated it (with its +level mods); one with a single level (28 of the 61 support-
-- granted effects, which scale otherwise) is left as it is. HIGH: the user's in-game check (13 Nov: "the support gems
-- that trigger skills like doom blast do retain their parent skill gem levels"), poe2db's text (on Toxic Pustule, Doom
-- Blast and Living Lightning) and the 40-level game data. NEEDED for PoB's own damage, not only the bridge's reads
-- (MECHB18's probe POE2T1056, scratch/mechb18/probe_*.json: the same build with and without this wrapper): without it
-- Doom Blast hits for 11 (level 1) against 349, the Pustule Explosion's TotalDPS is 16 against 51 and its stored-Poison
-- stat reads 2 against 969. PoB's CalcActiveSkill 439-460 inheritance doesn't reach those calculations (MECHB17 read
-- that it did; the probe says otherwise). Living Lightning (a minion skill) and Creeping Chill (no level-scaled stat)
-- read the same either way.
-- SETTLED moot (RESEARCH26 R26-81, HIGH, unmarked-granted-skill-level-r26.md): their level rows are identical but for
-- ActorLevel (their damage comes from fixed stats), so the copied level moves nothing; Soulbreaker's 11% crit is at level
-- 1 only (unmodelled anywhere). MECHB17's old note, kept for the record: 7 of these 34 forty-level effects look structurally different. GrantedEffects'
-- unnamed column after the two effectiveness floats is 40 on the other 27 and on no ordinary gem, and 0 on Soulbreaker,
-- Burning Inscription, Hoarfrost, Savage Snare, Creeping Chill, Empowered Sparks' TriggeredSparkEmpowerPlayer and
-- Fragment Self. poe2db has no "copy the Level" line on Creeping Chill, Soulbreaker or Fragment Self. They keep the
-- copied level here (and in PoB) until an in-game check says otherwise (UNVERIFIED either way).
local grantedLevelInstalled, groupActiveLevel = false, setmetatable({ }, { __mode = "k" })
local function installGrantedLevel()
	if grantedLevelInstalled then
		return
	end
	local calcs = require("Modules.CalcBase")
	local original = calcs.createActiveSkill
	if not original then
		return
	end
	grantedLevelInstalled = true
	-- (FIXUP4, GEMR5's find via the manager 16 Dec ~10:12; an UNDERCOUNT) A support's OWN levelled stats. Gems.lua gives
	-- every 1.0 support naturalMaxLevel 1 and one `levels` row, but 12 carry stat sets with 3-40 rows keyed by level
	-- (FIXUP4's sweep scratch/fixup4/multilevel2.py over every support, hidden or not, in the overlay's Skills/*.lua):
	-- Breaking Pin (1 at level 1 / 1,639 at 20), Shattering Parry (3 / 5,361), Rending Apex (2 / 2,459), Splintering
	-- Ice (10 / 3,302), Eroding Sands (1 / 820), Vanguard I and II (10 / 66), Combustion (2 / 27 added Fire), Defensive
	-- Stance (5 / 100), and three short tables on Tier 0 gems: Chance to Freeze (3 rows), Spreading Frost (3) and
	-- Enervation (10, "DNT-UNUSED"). PoB reads each at the support's level 1 (GEMR5's POE2T31022: Breaking Pin's
	-- supportStats 1). The first 9 (40 rows) are read here at the level of the skill it supports: the group's first
	-- enabled active gem, as PoB calculated it, clamped 1-40, the rule support-GRANTED skills follow above. HIGH for the
	-- rule (RESEARCH116 round 3: the game's copy-level tag on exactly those 9; poe2db "This Skill will copy the Level of
	-- the Gem it is Socketed in"); MEDIUM that the copied level is the EFFECTIVE one (+level modifiers: no text says). The
	-- three short tables stay at level 1 (no tag; AUDIT99 A67-386). Every other support and every active skill is
	-- untouched. POE2_SUPPORT_STAT_LEVEL=0: the old reading (level 1).
	if calcLib and calcLib.buildSkillInstanceStats and not bridge.supportStatLevelInstalled then
		bridge.supportStatLevelInstalled = true
		local originalStats = calcLib.buildSkillInstanceStats
		calcLib.buildSkillInstanceStats = function(skillInstance, grantedEffect, statSet, ...)
			local level = skillInstance and skillInstance.supportedLevel10
			if level and grantedEffect and grantedEffect.support and statSet and statSet.levels
					and #statSet.levels >= 40 then  -- (A67-386: the copy-level tables only, supportHasLevelledStats' note)
				level = math.max(1, math.min(level, #statSet.levels))
				if level ~= skillInstance.level then
					skillInstance = setmetatable({ level = level }, { __index = skillInstance })
				end
			end
			return originalStats(skillInstance, grantedEffect, statSet, ...)
		end
	end
	calcs.createActiveSkill = function(activeEffect, supportList, env, actor, socketGroup, ...)
		local src = activeEffect and activeEffect.srcInstance
		local gemData = src and src.gemData
		if socketGroup and gemData and gemData.grantedEffect and env then
			-- Weak keys on the inner table too (PERF8): a plain one holds its socket groups, a socket group reaches its
			-- env, and LuaJIT keeps a weak-keyed entry whose own value reaches its key, so every env (and its build)
			-- ever calculated stayed alive: about 6.5 MB per build load for the engine's life (PERF7's measure).
			local levels = groupActiveLevel[env] or setmetatable({ }, { __mode = "k" })
			groupActiveLevel[env] = levels
			if not gemData.grantedEffect.support then
				if activeEffect.grantedEffect == gemData.grantedEffect and not levels[socketGroup] then
					levels[socketGroup] = activeEffect.level
				end
			elseif activeEffect.grantedEffect and not activeEffect.grantedEffect.support
					and #activeEffect.grantedEffect.levels > 1 then
				local level = levels[socketGroup]
				if not level then
					for _, gem in ipairs(socketGroup.gemList or { }) do
						if gem.enabled and gem.gemData and gem.gemData.grantedEffect and not gem.gemData.grantedEffect.support then
							level = gem.level
							break
						end
					end
				end
				if level and activeEffect.grantedEffect.levels[level] then
					activeEffect.level = level
				elseif level then
					activeEffect.level = math.max(1, math.min(level, #activeEffect.grantedEffect.levels))
				end
			end
		end
		bridge.markSupportedLevel(activeEffect, supportList, socketGroup, env)
		return original(activeEffect, supportList, env, actor, socketGroup, ...)
	end
end

-- (FIXUP4) Does this support copy its parent's level for its own stats (installGrantedLevel's note)? The game tags such
-- effects GrantedEffects column 37 = 40 ("copies the level of the gem it is socketed in", max 40): on game 27404403
-- EXACTLY 9 supports carry it, Combustion, Vanguard I / II, Rending Apex, Shattering Parry, Eroding Sands, Defensive
-- Stance, Splintering Ice, Breaking Pin (checked: RESEARCH116 round 3, scratch/research116/copy_level_tags.txt over
-- every GrantedEffects row; poe2db's "This Skill will copy the Level of the Gem it is Socketed in" on Breaking Pin,
-- Combustion, Defensive Stance). PoB's data has no such column, so the key is its sign there: a one-level support with a
-- stat set of 40 rows (the 9, and no other support: FIXUP4's sweep scratch/fixup4/multilevel2.py). The short 3- / 10-row
-- tables (Chance to Freeze, Spreading Frost, SupportShockManaRegenerationPlayer; Tier 0) carry no tag and poe2db shows
-- them as one-level gems (AUDIT99 A67-386): they stay at level 1. Cached per granted effect.
bridge.levelledSupportCache = setmetatable({ }, { __mode = "k" })
function bridge.supportHasLevelledStats(granted)
	local known = bridge.levelledSupportCache[granted]
	if known == nil then
		known = false
		local own = #(granted.levels or { })
		for _, set in ipairs(granted.statSets or { }) do
			if own <= 1 and set.levels and #set.levels >= 40 then
				known = true
				break
			end
		end
		bridge.levelledSupportCache[granted] = known
	end
	return known
end

-- (FIXUP4) Mark each such support in `supportList` with the level of the skill it supports (supportedLevel10, read by
-- installGrantedLevel's buildSkillInstanceStats wrapper): the group's first enabled active gem as PoB calculated it
-- (groupActiveLevel, with its +level mods), else that gem's own level, else 1. POE2_SUPPORT_STAT_LEVEL=0 clears the mark.
function bridge.markSupportedLevel(activeEffect, supportList, socketGroup, env)
	if type(supportList) ~= "table" then
		return
	end
	local level, off
	for _, support in ipairs(supportList) do
		local granted = type(support) == "table" and support.grantedEffect
		if granted and granted.support and bridge.supportHasLevelledStats(granted) then
			if off == nil then
				off = bridge_env("POE2_SUPPORT_STAT_LEVEL") == "0"
			end
			if off then
				support.supportedLevel10 = nil
			else
				if not level then
					local levels = env and groupActiveLevel[env]
					level = socketGroup and levels and levels[socketGroup]
					if not level and socketGroup then
						for _, gem in ipairs(socketGroup.gemList or { }) do
							if gem.enabled and gem.gemData and gem.gemData.grantedEffect
									and not gem.gemData.grantedEffect.support then
								level = gem.level
								break
							end
						end
					end
					if not level and activeEffect and activeEffect.grantedEffect
							and not activeEffect.grantedEffect.support then
						level = activeEffect.level
					end
					level = tonumber(level) or 1
				end
				support.supportedLevel10 = level
			end
		end
	end
end

-- The skill amulets' granted skills reserve nothing on every path (MECHC52; THE USER, 21 Nov ~23:58: "make sure this
-- applies to absent/lament/portent amulets as well. those all grant spirit reservation skills, but don't cost spirit";
-- RESEARCH45 R45-6a, HIGH: the game flag on exactly these three bases, PoB's own Data/Bases/amulet.lua
-- grantedSkillsHaveNoReservation). PoB passes the flag to the granted gem instance (Classes/Item.lua 2852 ->
-- CalcSetup 1962 srcInstance.noReservation) and zeroes the reservation in calcs.buildActiveSkillModList's main path
-- (CalcActiveSkill 822-826), but 9 of the 51 granted skills (the five Lament Heralds, Wind Dancer, Shard Scavenger,
-- Portent's Mirage Archer and Feral Invocation; SEARCHB2's POE2T6253) still reserved 30 / 60 Spirit: MECHC52's probes
-- POE2T4989 / 4990 / 4993 read their activeEffect.srcInstance.noReservation TRUE but their grantedEffectLevel unzeroed
-- (spiritReservationFlat 30 / 60, manaReservationFlat absent), against Arctic Armour's zeroed one. THE PATH: on a build
-- whose weapon the skill can't use (the probe's wand: "Main Hand weapon is not usable with this skill"), PoB disables the
-- skill, and buildActiveSkillModList's disabled branch (CalcActiveSkill 731-742) copies the level table WITHOUT the
-- noReservation zero and returns; CalcDefence 205-225 still reserves for a disabled skill. So after PoB builds each
-- active skill, an effect whose source instance carries the
-- flag has every Mana / Life / Spirit reservation field zeroed in its level table and its skillData (the keys CalcDefence
-- reads first), whatever path built it. Supports the player sockets on the granted skill keep their own added
-- reservation (ExtraSpirit: UNVERIFIED whether the game waives it too; PoB's left).
-- (POBA2B, 10 Dec 2026; POBA1 ranks 568 / 571-573 / 576; an UNDERCOUNT of the build's free Spirit) Five unique grants
-- whose own game skill reserves nothing, which PoB parses by name to its namesake GEM (ModCache ExtraSkill) and so
-- reserves for: Sands of Silk's Blink (game BlinkSandPlayer, a 3-use cooldown Travel spell; PoB BlinkReservationPlayer,
-- 60 Spirit), The Coming Calamity's Herald of Ash / Ice / Thunder (UniqueHeraldOf*Player; PoB the gems, 30 each, 90 with
-- the three, reserved even while PoB disables them) and Cospri's Will's Withering Presence (UniqueWitheringPresencePlayer;
-- PoB 30). Game 26650308 GrantedEffectsPerLevel Reservation 0 for the five (the gems 30 / 60); poe2db's unique cards
-- print no Reservation (10 Dec; Herald of Ice / Thunder's unique cards not read: UNVERIFIED there); real PoB
-- POE2T18106: Spirit unreserved 300 -> 210 / 270 / 240. (checked: every ModGrantedSkills / ItemInherentSkills /
-- PassiveSkills grant PoB parses by name, its first GrantedEffect against PoB's namesake's spiritReservationFlat:
-- these five; scratch/poba2/work/grant_spirit.py.) Zeroed by the wrapper below as the noReservation flag's skills, keyed
-- by the source item's name and PoB's skill id (a table field, not a new local).
bridge.uniqueGrantNoReservation = {
	["Sands of Silk|BlinkReservationPlayer"] = true,
	["The Coming Calamity|HeraldOfAshPlayer"] = true,
	["The Coming Calamity|HeraldOfIcePlayer"] = true,
	["The Coming Calamity|HeraldOfThunderPlayer"] = true,
	["Cospri's Will|WitheringPresencePlayer"] = true,
}
-- (MISSING2 U15, 24 Dec 2026; an UNDERCOUNT of the build's free Spirit) the Infiltrator's "Target: Cadigan's Forge":
-- "Chosen Skill has 100% increased Runic Ward Cost Efficiency and no Reservation" (PassiveSkills
-- infilitrator_stolen_kalguuran_skill_no_reservation 1 on the four options, the same in game 27491293 and 27643583). PoB
-- reads neither half, so Leylines and Remnants of Kalguur chosen there reserved 30 Spirit. The option passive grants the
-- skill (group.sourceNode, CalcSetup 1942), so the wrapper below zeroes the skill granted by a passive of this name. 1.0.1
-- (its line 197): only the skill's BASE reservation; supports in its group keep theirs, as the wrapper leaves ExtraSpirit.
bridge.nodeGrantNoReservation = { ["Target: Cadigan's Forge"] = true }
local noReservationInstalled = false
local function installNoReservation()
	if noReservationInstalled then
		return
	end
	local calcs = require("Modules.CalcBase")
	local original = calcs.buildActiveSkillModList
	if not original then
		return
	end
	noReservationInstalled = true
	calcs.buildActiveSkillModList = function(env, activeSkill, ...)
		local results = { original(env, activeSkill, ...) }
		local effect = activeSkill and activeSkill.activeEffect
		local fromItem = activeSkill and activeSkill.socketGroup and activeSkill.socketGroup.sourceItem
		local fromNode = activeSkill and activeSkill.socketGroup and activeSkill.socketGroup.sourceNode
		if effect and effect.srcInstance and (effect.srcInstance.noReservation or (effect.srcInstance.fromTree and fromNode
				and bridge.nodeGrantNoReservation[tostring(fromNode.dn or fromNode.name)])
				or (effect.srcInstance.fromItem and fromItem
				and effect.grantedEffect and bridge.uniqueGrantNoReservation[tostring(fromItem.title) .. "|"
				.. tostring(effect.grantedEffect.id)])) then
			for _, resource in ipairs({ "mana", "life", "spirit" }) do
				for _, kind in ipairs({ "ReservationFlat", "ReservationPercent" }) do
					if effect.grantedEffectLevel then
						effect.grantedEffectLevel[resource .. kind] = 0
					end
					if activeSkill.skillData and activeSkill.skillData[resource .. kind] then
						activeSkill.skillData[resource .. kind] = 0
					end
				end
			end
		end
		return unpack(results)
	end
end

-- (R10 ITEMS1; 1.0.0 line 1752; THE USER 8 Dec: "Retire it with 1.0"; REL1 via the manager 8 Dec 20:09: this change, in
-- bridge.lua, under rules10) "Fixed a bug where support gems that applied additional spirit reservation to the skill they
-- supported would have that additional reservation ignored when socketed into a Purity skill". PoB 0.5 multiplies a
-- skill's whole Spirit base (its own + its supports' ExtraSpirit) by ReservationMultiplier (CalcDefence 205-260), 0 on
-- Purity of Fire / Ice / Lightning and Impurity (RESEARCH46 R46-1; Impurity covered by the fix: RESEARCH101 R101-8,
-- MEDIUM). Under the 1.0 rules (BRIDGE_RULES10, set by the engine from builder.rules10 before each call) such a skill
-- reserves its supports' ExtraSpirit at full: skillData.SpiritReservationFlatForced (read first by CalcDefence), its own
-- cost still 0. Reservation efficiency / increased / more aren't applied to it (LOW: the supports' Spirit read a little
-- high where the build has efficiency, a smaller spare-Spirit reading, never a larger one). Under 0.5: untouched.
-- (one global table, not new locals: the main chunk is at Lua's 200-local limit)
BRIDGE_R10 = BRIDGE_R10 or { }
-- (R10 ITEMS1; 1.0.0 lines 1436-1487; the manager 8 Dec 19:45, THE USER: "stop relying on PoB") 1.0's weapon-base speed /
-- crit / reload, from builder/search/items10.BASE_OVERRIDES_10 (the one table GameData.bases reads too): the engine calls
-- this when the rules change (PobEngine.call), so PoB's own base reads (data.itemBases[name].weapon) are 1.0's under 1.0
-- and put back to 0.5's otherwise. An item already parsed keeps its weapon numbers until PoB parses it again (the rules
-- are set at the engine's first call, before any build loads).
-- (RECHECK1B, AUDIT81 A80-24) an override carrying base damage (<Type>Min / <Type>Max) is the base's whole 1.0 weapon row
-- (items10.weapon_bases_10, from the 1.0 export): the base's other damage types are set to 0 (saved and put back like the
-- rest). The flat two-hand damage factor that was the third argument is gone: absolute values hold on the 1.0 overlay too.
function BRIDGE_R10.setBaseOverrides(on, overrides)
	for name, saved in pairs(BRIDGE_R10.baseSaved or { }) do
		local base = data.itemBases[name]
		if base and base.weapon then
			for key, value in pairs(saved) do
				if value == false then -- (a field the 0.5 base lacked: cleared again)
					base.weapon[key] = nil
				else
					base.weapon[key] = value
				end
			end
		end
	end
	BRIDGE_R10.baseSaved = { }
	-- (PBEXPORT2, BRIDGE_POB_DATA_10: PoB's data is the 1.0 overlay, engine/data10.lua) its bases already carry 1.0's
	-- speed / crit / reload and base damage from the game files (checked on game-27312575: 110 override fields equal;
	-- 3 differ, where the game files win: Gemini Crossbow reload 0.8 (table 1.1), Runeforged Bombard Crossbow rate 1.55 /
	-- reload 0.75 (table 1.6 / 0.65); Felled Greatclub 11-15 is 1.0's damage, x1.3/1.4 again would count the change
	-- twice), so neither the table nor the damage factor is applied. Bases the overlay lacks aren't in data.itemBases.
	if not on or BRIDGE_POB_DATA_10 then
		return
	end
	for name, over in pairs(overrides) do
		local base = data.itemBases[name]
		if base and base.weapon then
			local saved = { }
			local whole = false
			for key in pairs(over) do
				if key:match("^%u%l+M[ia][nx]$") then
					whole = true
				end
			end
			if whole then
				for key, value in pairs(base.weapon) do
					if type(value) == "number" and key:match("^%u%l+M[ia][nx]$") and over[key] == nil then
						saved[key] = value
						base.weapon[key] = 0
					end
				end
			end
			for key, value in pairs(over) do
				if saved[key] == nil then
					if base.weapon[key] == nil then
						saved[key] = false
					else
						saved[key] = base.weapon[key]
					end
				end
				base.weapon[key] = value
			end
			BRIDGE_R10.baseSaved[name] = saved
		end
	end
end

-- (POBA3F sweep; 1.0.0 lines 1399-1429) 1.0's augment text, from builder/search/items10.RUNE_TEXT_10 (the one table:
-- GameData.runes and the ledger read it too): overrides = { [name] = { [slot] = { lines = { "...", statOrder = { } },
-- bonded = { "...", statOrder = { } } } } }. Each named slot entry of PoB's data.itemMods.Runes is replaced by a copy
-- carrying the 1.0 lines (Item.lua UpdateRunes parses the entry's text whenever it rebuilds an item's rune lines), and the
-- original entry is put back when the rules change (the engine calls this with setBaseOverrides, PobEngine.sync_rules).
function BRIDGE_R10.setRuneOverrides(on, overrides)
	local runes = data.itemMods and data.itemMods.Runes
	if not runes then
		return
	end
	for name, slots in pairs(BRIDGE_R10.runeSaved or { }) do
		for slot, saved in pairs(slots) do
			if runes[name] then
				runes[name][slot] = saved
			end
		end
	end
	BRIDGE_R10.runeSaved = { }
	-- (PBEXPORT3, the manager 11 Dec 23:51) over the 1.0 overlay its ModRunes ARE the game's 1.0 text: one owner, the game
	-- data. Checked (scratch/pbexport3/rune_overrides_vs_overlay.json, game-27331740): 76 of the 83 override parts are
	-- the overlay's text already, 2 more the same lines in another order (Idol of Thruldana, Legacy of Bristleboar); the
	-- Stone Runes' joined "+N to Stun and Ailment Threshold" is read by the parse below; Rune of Acrobatics is 1.0's
	-- Rune of Liberation (weapon: "+1 Charm Slot" only, the game's reading kept).
	if not on or BRIDGE_POB_DATA_10 then
		return
	end
	for name, slots in pairs(overrides or { }) do
		local rune = runes[name]
		for slot, over in pairs(rune and slots or { }) do
			local entry = rune[slot]
			if type(entry) == "table" then
				local copy = { }
				for key, value in pairs(entry) do
					copy[key] = value
				end
				if over.lines then
					for i = #entry, 1, -1 do
						copy[i] = nil
					end
					for i, line in ipairs(over.lines) do
						copy[i] = line
					end
					copy.statOrder = over.lines.statOrder
				end
				if over.bonded then
					copy.bonded = over.bonded
				end
				BRIDGE_R10.runeSaved[name] = BRIDGE_R10.runeSaved[name] or { }
				BRIDGE_R10.runeSaved[name][slot] = entry
				rune[slot] = copy
			end
		end
	end
end

-- (the manager 21:11, A67-30) the ONE Lua read of the 1.0 switch is REL1's global rules10_on() (r10-rel 443facbc8; it
-- honours BRIDGE_RULES10): called when present; on a base without it, the per-call flag PobEngine.sync_rules sets
function BRIDGE_R10.on()
	return rules10_on()  -- (TRAIN171: the one accessor; the base-without-it fallback dropped)
end

function BRIDGE_R10.installPurityCharge()
	if BRIDGE_R10.purityChargeInstalled then
		return
	end
	local calcs = require("Modules.CalcBase")
	local original = calcs.buildActiveSkillModList
	if not original then
		return
	end
	BRIDGE_R10.purityChargeInstalled = true
	calcs.buildActiveSkillModList = function(env, activeSkill, ...)
		local results = { original(env, activeSkill, ...) }
		if BRIDGE_R10.on() and activeSkill and activeSkill.skillModList and activeSkill.skillCfg
				and activeSkill.skillData then
			local mult = activeSkill.skillModList:More(activeSkill.skillCfg, "ReservationMultiplier")
			local extra = activeSkill.skillModList:Sum("BASE", activeSkill.skillCfg, "ExtraSpirit")
			if mult < 1e-9 and extra > 0 then
				-- (RESEARCH101 R101-65, the manager 22:31; MEDIUM-LOW, RE-CHECK at 1.0) reservation efficiency acts on the
				-- supports' Spirit, as CalcDefence 260-270 applies it to any flat reservation: / (1 + INC / 100) / MORE.
				-- The full-Spirit reading (BRIDGE_R10.purityFull) is the other row (gems.free_notes)
				local cfg = activeSkill.skillCfg
				local eff = math.max(activeSkill.skillModList:Sum("INC", cfg, "SpiritReservationEfficiency", "ReservationEfficiency"), -100)
				local effMore = activeSkill.skillModList:More(cfg, "SpiritReservationEfficiency", "ReservationEfficiency")
				local charged = extra
				if not BRIDGE_R10.purityFull and eff > -100 and effMore > 0 then
					charged = math.max(round(extra / (1 + eff / 100) / effMore, 0), 0)
				end
				activeSkill.skillData.SpiritReservationFlatForced = charged
			end
		end
		return unpack(results)
	end
end

-- (PBEXPORT5; REWORK1's Brutality note via the manager 12 Dec 02:08; an UNDERCOUNT for mixed-damage skills) 1.0.0 Support
-- Gem Changes: Brutality I / II "Now grants Gain 25% (30%) of Damage as Extra Physical Damage, and Deal 50% less Elemental
-- Damage (previously Deal 25% More Physical Damage, Deal no Elemental Damage, and Deal no Chaos Damage)". Over PoB's 0.5
-- data PoB keeps the 0.5 lines, and its DealNoFire / Cold / Lightning / Chaos flags can't be lifted by a mod (ModDB:Flag
-- is true on any flag mod), so an Elemental or Chaos part of a supported skill read 0. Under the 1.0 rules over 0.5 data
-- only, each supported skill's own Brutality I / II mods (the support's modSource: its 25 / 30% Physical MORE and the
-- DealNo* flags of its deal_no_elemental_damage / base_deal_no_chaos_damage stats) are taken out after PoB builds the
-- skill's mod list, and 1.0's two lines put in, as the overlay's own entries (tools/pbexport/stat_maps_10.txt, REWORK1:
-- DamageGainAsPhysical BASE, ElementalDamage MORE). Over the overlay the 1.0 gem carries them: untouched. Pure Brutality
-- (III) is assumptions.brutality_10's. A DealNo* flag from any other source stays.
-- THE ORDER (MEDIUM; the manager's ruling 12 Dec 02:46): PoB gains the Physical from the Lightning AFTER the 50% less
-- (Spark x0.625 of plain, not x0.75), as the conversion rule says gained damage keeps its source type's modifiers;
-- the overlay's two entries do the same. RE-CHECK at 1.0 in game: Spark with Brutality I vs without, a bare character.
BRIDGE_R10.BRUTALITY_10 = { SupportBrutalityPlayer = 25, SupportBrutalityPlayerTwo = 30 }
BRIDGE_R10.BRUTALITY_05_FLAGS = { DealNoFire = true, DealNoCold = true, DealNoLightning = true, DealNoChaos = true }

function BRIDGE_R10.installBrutality10()
	if BRIDGE_R10.brutalityInstalled then
		return
	end
	local calcs = require("Modules.CalcBase")
	local original = calcs.buildActiveSkillModList
	if not original then
		return
	end
	BRIDGE_R10.brutalityInstalled = true
	calcs.buildActiveSkillModList = function(env, activeSkill, ...)
		local results = { original(env, activeSkill, ...) }
		local list = activeSkill and activeSkill.skillModList
		if list and not BRIDGE_POB_DATA_10 and BRIDGE_R10.on() then
			for _, support in ipairs(activeSkill.effectList or { }) do
				local granted = support.grantedEffect
				local gain = granted and granted.support and BRIDGE_R10.BRUTALITY_10[granted.id]
				if gain then
					local source = granted.modSource
					for i = #list, 1, -1 do
						local mod = list[i]
						if mod.source == source and (BRIDGE_R10.BRUTALITY_05_FLAGS[mod.name]
								or (mod.name == "PhysicalDamage" and mod.type == "MORE")) then
							table.remove(list, i)
						end
					end
					list:NewMod("DamageGainAsPhysical", "BASE", gain, source)
					list:NewMod("ElementalDamage", "MORE", -50, source)
				end
			end
		end
		return unpack(results)
	end
end

-- (GGG5, the manager 11 Dec 10:43; GGG4's research, r10/recheck/GGG4.md; UNDERCOUNT) The Kalguuran Expedition's endgame
-- Boons: three permanent rewards PoB has nowhere (Data/QuestRewards.lua lists the campaign only). The 1.0 game shows them
-- as quest-reward passives (snapshot-27312575 PassiveSkills: QuestFlagRewardPassiveLogbookQuestRune2Used_ 44745 Vorana's
-- Boon base_resist_all_elements_% 5; ...Rune3Used 7753 Uhtred's Boon base_spirit 10; ...Rune4Used__ 57906 Medved's Boon
-- maximum_life_+% 5 and maximum_mana_+% 5; each "Complete Expedition Remnant encounters", quest flags 1544-1546). The
-- same three were already in the 0.5 game as right-click items (snapshot-26744644 BaseItemTypes
-- Metadata/Items/QuestItems/Gallows/Endgame/LogbookQuestRune2-4, ClientStrings ItemFunctionLogbookQuestRune2-4: "Grants
-- +5% to all Elemental Resistances" / "+10 to Maximum Spirit" / "5% increased maximum Life and Mana", the same text in
-- both builds), so they are NOT new in 1.0 and 0.5 misses them too; applied under the 1.0 rules only (the manager's scope:
-- 0.5 unchanged; BRIDGE_R10.ENDGAME_BOONS_05 = true would give them to 0.5 as well). The fourth, Olroth's Boon
-- (LogbookQuestRune1: one Weapon Set Passive Skill Point), is a point, not a stat: not here. Added each time PoB builds
-- the player's env (wrappedInitEnv's tagRunes), as fixed rewards like PoB's own checkboxes (defaultState true): an
-- endgame character is assumed to have finished the three encounters (the tool scores endgame builds: Endgame
-- resistance penalty); a build's config input "questEndgameSkip<name>" = true drops one (tests / a campaign request).
BRIDGE_R10.ENDGAME_BOONS = {
	{ name = "Vorana's Boon", lines = { "+5% to all Elemental Resistances" } },
	{ name = "Uhtred's Boon", lines = { "+10 to Spirit" } },
	{ name = "Medved's Boon", lines = { "5% increased maximum Life", "5% increased maximum Mana" } },
}
BRIDGE_R10.ENDGAME_BOONS_05 = false

function BRIDGE_R10.endgameBoonsOn()
	return BRIDGE_R10.on() or BRIDGE_R10.ENDGAME_BOONS_05 == true
end

-- The boons this build takes now: { name, lines } in table order (none when the rules don't give them)
function BRIDGE_R10.endgameBoons(input)
	local taken = { }
	if not BRIDGE_R10.endgameBoonsOn() or not BRIDGE_QUEST.reached(BRIDGE_QUEST.ENDGAME_LEVEL) then
		return taken  -- (GGG6: none before the endgame's level)
	end
	for _, boon in ipairs(BRIDGE_R10.ENDGAME_BOONS) do
		if not (input and input["questEndgameSkip" .. boon.name] == true) then
			taken[#taken + 1] = boon
		end
	end
	return taken
end

-- PoB may hand initEnv its previous env back (Calcs.lua 121 / 432: specEnv.env, the accelerated rebuilds), keeping that
-- env's modDB: each boon's mods (parsed once, kept on the boon) go in once per modDB (the same mod table already in that
-- modDB's list: nothing added). A line PoB can't parse adds nothing (BRIDGE_R10.boonMods returns what parsed).
function BRIDGE_R10.boonMods(boon)
	if not boon.mods then
		local list = { }
		for _, line in ipairs(boon.lines) do
			local mods, extra = modLib.parseMod(line)
			if mods and not extra then
				for _, mod in ipairs(mods) do
					local own = copyTable(mod)
					list[#list + 1] = modLib.setSource(own, "Quest:Endgame: " .. boon.name)
				end
			end
		end
		boon.mods = list
	end
	return boon.mods
end

function BRIDGE_R10.addEndgameBoons(env, input)
	if not (env and env.modDB and env.modDB.mods) then
		return
	end
	for _, boon in ipairs(BRIDGE_R10.endgameBoons(input)) do
		for _, mod in ipairs(BRIDGE_R10.boonMods(boon)) do
			local present = false
			for _, held in ipairs(env.modDB.mods[mod.name] or { }) do
				present = present or held == mod
			end
			if not present then
				env.modDB:AddMod(mod)
			end
		end
	end
end

-- (R10 POBA2D, the manager's grant 10 Dec 05:04; 1.0.0 line 556: "Exposure now applies -30% to Elemental Resistances if
-- not otherwise specified (previously -20%)"; UNDER) An Exposure that names no value lowers resistances by 30 under the
-- 1.0 rules, 20 under 0.5 (builder/search/conditions.EXPOSURE_DEFAULT_10 / _05 hold the same numbers; a pure test keeps
-- them equal). PoB 0.5 writes 20 into those sources: its three Exposure boxes (ConfigOptions 1884-1891, source "Config":
-- the tool ticks them at each element's uptime, conditions._exposure_uptime) and the valueless "Enemies in your Presence
-- have (Fire) Exposure" (ModParser 3447-3450 / 4375, the inner mod tagged EnemyInPresence: the Druid ascendancy notable
-- and a talisman). A source that states its value keeps it (the skills' Exposure stats, "lowering ... by N%" lines).
-- Set each time calcs.defence runs for the player: CalcPerform applies the enemy modifiers first (1258) and calls
-- calcs.defence (3456) just before its Exposure loop (3478-3492), so the rules of THIS calculation decide (a mod table
-- shared with the item or the config list is set again on every pass, never compounded).
BRIDGE_R10.EXPOSURE_DEFAULT_10 = 30
BRIDGE_R10.EXPOSURE_DEFAULT_05 = 20
function BRIDGE_R10.exposureDefault()
	return BRIDGE_R10.on() and BRIDGE_R10.EXPOSURE_DEFAULT_10 or BRIDGE_R10.EXPOSURE_DEFAULT_05
end

function BRIDGE_R10.isDefaultExposure(mod)
	if mod.type ~= "BASE" or (mod.value ~= BRIDGE_R10.EXPOSURE_DEFAULT_05 and mod.value ~= BRIDGE_R10.EXPOSURE_DEFAULT_10) then
		return false
	end
	if mod.source == "Config" then
		return true
	end
	for _, tag in ipairs(mod) do
		if type(tag) == "table" and tag.var == "EnemyInPresence" then
			return true
		end
	end
	return false
end

function BRIDGE_R10.setExposureDefault(enemyDB)
	local value = BRIDGE_R10.exposureDefault()
	local db, seen = enemyDB, 0
	while db and seen < 8 do
		for _, element in ipairs({ "Fire", "Cold", "Lightning" }) do
			for _, mod in ipairs(db.mods and db.mods[element .. "Exposure"] or { }) do
				if BRIDGE_R10.isDefaultExposure(mod) then
					mod.value = value
				end
			end
		end
		db, seen = db.parent, seen + 1
	end
end

function BRIDGE_R10.installExposureDefault()
	if BRIDGE_R10.exposureDefaultInstalled then
		return
	end
	local calcs = require("Modules.CalcBase")
	local defence = calcs.defence
	if not defence then
		return
	end
	BRIDGE_R10.exposureDefaultInstalled = true
	calcs.defence = function(env, actor, ...)
		if env and actor and actor == env.player and actor.enemy and actor.enemy.modDB then
			BRIDGE_R10.setExposureDefault(actor.enemy.modDB)
		end
		return defence(env, actor, ...)
	end
end

-- (GGG4, 1.0.0 line 621: "The Inevitable Critical Hits granted by the Forced Outcome Notable now have 50% less Critical
-- Damage Bonus per missed Critical Hit (previously 30%)"; OVERCOUNT) The 1.0 game (build 27312575) agrees: KeywordPopups
-- InevitableCriticalHits says "50% less ... for each time Critical Hit chance was re-rolled" (0.5: 30%), Forced Outcome's
-- oracle_hits_eventually_crit_..._per_failed_roll is -50 (0.5: -30), and the only other 1.0 row with an
-- *_eventually_crit_* stat, Hinekora's Sight's InevitableAttackCriticalHitsUnique__1, is -50 too (checked: every Stats id
-- holding "eventually_crit" against Mods, PassiveSkills, GrantedEffectStatSets(PerLevel) of snapshot-27312575).
-- PoB 0.5 hardcodes the 30 step (CalcOffence 3909-3931: 1, 0.7, 0.4, 0.1 of the bonus after 0-3 re-rolls) and adds the
-- result as CritMultiplier MORE, source "Tree:55135", for EVERY InevitableCriticalHits flag (so also our Attack-only one
-- for Hinekora's Sight, r10_mechb3). Under the 1.0 rules that MORE is recomputed with the 50 step, read as PoB reads 30:
-- the stat's value times the re-rolls, floored at no bonus, so 1, 0.5, then 0: c x (1 + 0.5 q) instead of
-- c x (1 + 0.7 q + 0.4 q^2 + 0.1 q^3), q = 1 - c. PoB's own Bifurcate scaling (a factor on the whole sum) is kept: the
-- new value is PoB's critBonusMultiplier x the ratio of the two sums. c and critBonusMultiplier are the calling
-- function's locals (debug.getlocal), read at the NewMod call; if either is missing PoB's value stays (the 0.5 step).
BRIDGE_R10.INEVITABLE_STEP_10 = 0.5
function BRIDGE_R10.inevitableSum(q, step)
	local sum, k = 0, 0
	while 1 - step * k > 0 and k < 64 do
		sum = sum + (1 - step * k) * q ^ k
		k = k + 1
	end
	return sum
end

function BRIDGE_R10.inevitableMore(critChance, critBonusMultiplier, step)
	local q = 1 - critChance
	local old = 1 + 0.7 * q + 0.4 * q ^ 2 + 0.1 * q ^ 3  -- (PoB 0.5's series, CalcOffence 3916-3920)
	local multiplier = critBonusMultiplier * BRIDGE_R10.inevitableSum(q, step) / old
	return round((1 - multiplier) * -100.0, 0)
end

function BRIDGE_R10.installInevitableStep()
	if BRIDGE_R10.inevitableStepInstalled or not common or not common.classes then
		return
	end
	BRIDGE_R10.inevitableStepInstalled = true
	for _, className in ipairs({ "ModList", "ModDB" }) do
		local class = common.classes[className]
		if class and class.NewMod then
			local newMod = class.NewMod
			class.NewMod = function(self, name, modType, value, source, ...)
				if name == "CritMultiplier" and modType == "MORE" and source == "Tree:55135" and rules10_on() then
					local critChance, critBonusMultiplier
					for i = 1, 200 do
						local localName, localValue = debug.getlocal(2, i)
						if not localName then
							break
						elseif localName == "critChance" then
							critChance = localValue
						elseif localName == "critBonusMultiplier" then
							critBonusMultiplier = localValue
						end
					end
					if type(critChance) == "number" and type(critBonusMultiplier) == "number" and critChance > 0 then
						value = BRIDGE_R10.inevitableMore(critChance, critBonusMultiplier, BRIDGE_R10.INEVITABLE_STEP_10)
					end
				end
				return newMod(self, name, modType, value, source, ...)
			end
		end
	end
end

-- (R10 ITEMS1; 1.0.0 line 558: "You can now have up to a maximum of 6 Charm Slots (previously 3)"; MECHC103's FOR) Under
-- BRIDGE_RULES10 the charm cap is 6: PoB's calcs.perform caps the count at 3 (CalcPerform 1781: m_min(..., 3)) and its
-- ItemsTab has only Charm 1-3 (ItemsTab.lua 32, baseSlots). 0.5: 3, and no slots added.
BRIDGE_R10.CHARM_CAP_10 = 6
function BRIDGE_R10.charmCap()
	return BRIDGE_R10.on() and BRIDGE_R10.CHARM_CAP_10 or 3
end

-- The charm slots this build has (Charm 1-3, and 4-6 once addCharmSlots made them)
function BRIDGE_R10.charmSlotNames()
	local names = { }
	for i = 1, BRIDGE_R10.CHARM_CAP_10 do
		if build.itemsTab.slots["Charm " .. i] then
			names[#names + 1] = "Charm " .. i
		end
	end
	return names
end

-- (R10 UNIQ10) Pragmatism's 1.0 "Grants Wildwood Empowerment Bonuses based on your Charms" (game 27312575 Mods 18090;
-- KeywordPopups 827 WildwoodEmpowerment: "Bonuses based on each of your Charms. Bonuses are different if the Charm is
-- Unique ... You cannot benefit from multiple of the same Wildwood Empowerment Bonus"). Each charm in the build's charm
-- slots gives its bonus all the time, used or not (Pragmatism's "Charms cannot be Used" stops the charms' own effects:
-- PoB's CharmLimit OVERRIDE 0, CalcPerform's mergeCharms). The slots: Charm 1..N, N = the BASE charm slots the build has
-- (the belt's, Pragmatism's "+(1-3) Charm Slots", ...) up to the cap, the OVERRIDE left out (it removes the use, not the
-- slots). A unique charm gives its own name's bonus, any other charm its base's; a bonus twice counts once. The table
-- (key -> its lines, the game's text) comes from builder/search/wildwood10.py through PobEngine.sync_rules; under 0.5
-- it is empty. A line PoB parses whole is added to the calculation (every what-if, from its own charms); every line is
-- listed in sourceLines ("wildwood:<key>") for the models that read text (timed charges, Consecrated Ground).
BRIDGE_R10.wildwood = { line = "", bonuses = { }, parsed = { } }
function BRIDGE_R10.setWildwood(line, bonuses)
	BRIDGE_R10.wildwood = { line = (line or ""):lower(), bonuses = bonuses or { }, parsed = { } }
end
-- The bonuses the env's charms give: { { slot = i, key = k, lines = { ... } } ... } in slot order, each key once; nil
-- when no equipped item has the Wildwood line
function BRIDGE_R10.wildwoodFound(env)
	local ww = BRIDGE_R10.wildwood
	if ww.line == "" or not env or not env.player or not env.modDB or not next(ww.bonuses) then
		return nil
	end
	local has = false
	for _, item in pairs(env.player.itemList or { }) do
		if type(item) == "table" and item.type ~= "Charm" then
			for _, kind in ipairs({ "implicitModLines", "explicitModLines" }) do
				for _, modLine in ipairs(item[kind] or { }) do
					if type(modLine.line) == "string" and modLine.line:lower() == ww.line then
						has = true
					end
				end
			end
		end
	end
	if not has then
		return nil
	end
	local slots = math.min(env.modDB:Sum("BASE", nil, "CharmLimit"), BRIDGE_R10.charmCap())
	local charms = { }
	for item, index in pairs(env.itemSlotIndex or { }) do
		if type(item) == "table" and item.type == "Charm" and index >= 1 and index <= slots then
			charms[#charms + 1] = { item = item, slot = index }
		end
	end
	table.sort(charms, function(a, b) return a.slot < b.slot end)
	local out, seen = { }, { }
	for _, c in ipairs(charms) do
		local unique = c.item.rarity == "UNIQUE" or c.item.rarity == "RELIC"
		local key = unique and c.item.title or c.item.baseName
		if key and ww.bonuses[key] and not seen[key] then
			seen[key] = true
			out[#out + 1] = { slot = c.slot, key = key, lines = ww.bonuses[key] }
		end
	end
	return out, slots
end
-- Each calculation (wrappedPerform): the found bonuses' whole-parsed lines into the player's modifiers, once per env
function BRIDGE_R10.applyWildwood(env)
	if not env or env.uniq10Wildwood then
		return
	end
	env.uniq10Wildwood = true
	local ww = BRIDGE_R10.wildwood
	for _, found in ipairs(BRIDGE_R10.wildwoodFound(env) or { }) do
		for _, line in ipairs(found.lines) do
			local parsed = ww.parsed[line]
			if parsed == nil then
				local list, extra = modLib.parseMod(line)
				parsed = (list and #list > 0 and not extra) and list or false
				ww.parsed[line] = parsed
			end
			for _, mod in ipairs(parsed or { }) do
				local copy = copyTable(mod)
				copy.source = "Wildwood:" .. found.key
				env.modDB:AddMod(copy)
			end
		end
	end
end
-- For builder/search/wildwood10.py: the committed build's Wildwood state
function bridge.wildwoodSlots()
	local env = build.calcsTab and build.calcsTab.mainEnv
	local found, slots = BRIDGE_R10.wildwoodFound(env)
	local out = { }
	for _, f in ipairs(found or { }) do
		local applied = { }
		for _, line in ipairs(f.lines) do
			applied[#applied + 1] = BRIDGE_R10.wildwood.parsed[line] and true or false
		end
		out[#out + 1] = { slot = f.slot, key = f.key, lines = f.lines, applied = applied }
	end
	return { active = found ~= nil, slots = found and slots or 0, bonuses = out }
end

-- (MECHR60, FRESH_AUDIT C7; an OVERCOUNT) Umbral Well's Umbral Souls (Abyssal Lich): 1.0 changed what all eight Skeletal
-- gems give (1.0.0 lines 773-781; KeywordPopups LichSkeletalBuff, game 27491293; the two agree). PoB hard-codes 0.5's
-- KINDS (CalcPerform 1360-1393) and reads each SIZE from the gem's skeletal_graft_buff_effect_magnitude, which the 1.0
-- overlay already carries: so a Skeletal Reaver's 20 (Impale Magnitude now) was 20% attack / cast / warcry / reload /
-- totem speed, x its count. Under the 1.0 rules each soul gives its 1.0 buff instead, written as PoB's own parser writes
-- the same words (ModCache: "10% increased Block chance", "12% increased Immobilisation buildup", "10% increased Ignite
-- Magnitude", "Gain 10% of Damage as Extra Cold Damage", ...; Impale Magnitude: ImpaleEffect, read by setImpale; a
-- Surpassing chance to Pierce: PierceChance, as items14-surpassing-pierce). `size`: 1.0's size, used only when PoB's data
-- is still 0.5's (no overlay). 0.5's rules: PoB's own branch, unchanged.
BRIDGE_R10.UMBRAL_SOULS = {
	SkeletalWarrior = { stat = "BlockChance", kind = "INC", size = 10, words = "%g%% increased Block chance" },
	SkeletalSniper = { stat = "PierceChance", kind = "BASE", size = 25, words = "+%g%% Surpassing chance to Pierce a target" },
	SkeletalCleric = { stat = "EnergyShield", kind = "INC", size = 15, words = "%g%% increased maximum Energy Shield" },
	SkeletalArsonist = { stat = "AilmentMagnitude", kind = "INC", size = 20, keyword = "Ignite", words = "%g%% increased Ignite Magnitude" },
	SkeletalStormMage = { stat = "ManaRegen", kind = "INC", size = 20, words = "%g%% increased Mana Regeneration Rate" },
	SkeletalFrostMage = { stat = "DamageGainAsCold", kind = "BASE", size = 10, words = "%g%% of Damage Gained as Extra Cold Damage" },
	SkeletalBrute = { stat = "EnemyImmobilisationBuildup", kind = "INC", size = 25, words = "%g%% increased Immobilisation buildup" },
	SkeletalReaver = { stat = "ImpaleEffect", kind = "INC", size = 20, words = "%g%% increased Impale Magnitude" },
}
-- Called by the patched perform (installCharmCap) in front of PoB's own list: true when it gave the soul's 1.0 buff
function BRIDGE_R10.umbralSoul(modDB, variantId, buffValue, count, minionName)
	local soul = BRIDGE_R10.on() and BRIDGE_R10.UMBRAL_SOULS[variantId]
	if not soul then
		return false
	end
	local each = BRIDGE_POB_DATA_10 and buffValue or soul.size
	modDB:NewMod(soul.stat, soul.kind, each * count, "Umbral Well - " .. string.format(soul.words, each) .. " per " .. tostring(minionName),
		0, soul.keyword and KeywordFlag[soul.keyword] or 0, { type = "GlobalEffect", effectType = "Buff" })
	return true
end

-- calcs.perform from PoB's own CalcPerform.lua with only the cap line changed to read charmCap() (and, MECHR60, one
-- call to umbralSoul put in front of its Umbral Souls list); loaded once, at the
-- bridge's load (before the bridge wraps calcs.perform), into a table whose misses fall back to PoB's calcs, and only its
-- perform taken: the module's other functions (and the bridge's wrappers of them, e.g. actionSpeedMod) stay PoB's. A
-- source without the cap line exactly once keeps PoB's perform (cap 3; logged).
function BRIDGE_R10.installCharmCap()
	if BRIDGE_R10.charmCapPerform ~= nil then
		return
	end
	BRIDGE_R10.charmCapPerform = false
	local calcs = require("Modules.CalcBase")
	local path = GetScriptPath() .. "/Modules/CalcPerform.lua"
	local f = io.open(path, "rb")
	local src = f and f:read("*a")
	if f then
		f:close()
	end
	local cap = 'm_min(modDB:Override(nil, "CharmLimit") or modDB:Sum("BASE", nil, "CharmLimit"), 3)'
	local head = 'local calcs = require("Modules.CalcBase")'
	local at, done = (src or ""):find(cap, 1, true)
	if not at or src:find(cap, done + 1, true) or not src:find(head, 1, true) then
		engineLog[#engineLog + 1] = "R10 charm cap: PoB's cap line not found once; PoB's perform kept (cap 3)"
		return
	end
	src = src:sub(1, at - 1) .. cap:sub(1, -3) .. "BRIDGE_R10.charmCap())" .. src:sub(done + 1)
	-- (MECHR60) Umbral Well's 1.0 buffs, in front of PoB's 0.5 list (BRIDGE_R10.umbralSoul)
	local souls = 'if variantId == "SkeletalWarrior" then'
	local s1, s2 = src:find(souls, 1, true)
	if s1 and not src:find(souls, s2 + 1, true) then
		src = src:sub(1, s1 - 1) .. "if BRIDGE_R10.umbralSoul(modDB, variantId, buffValue, count, minionName) then else"
			.. src:sub(s1)
		BRIDGE_R10.umbralSoulsPatched = true
	else
		engineLog[#engineLog + 1] = "Umbral Well: PoB's list of Umbral Souls not found once; PoB's 0.5 buffs kept (an OVERCOUNT)"
	end
	local h1, h2 = src:find(head, 1, true)
	src = src:sub(1, h1 - 1) .. "local calcs = BRIDGE_R10.charmCapCalcs" .. src:sub(h2 + 1)
	BRIDGE_R10.charmCapCalcs = setmetatable({ }, { __index = calcs })
	local chunk, err = loadstring(src, "@" .. path)
	local ok = chunk and pcall(chunk)
	local perform = ok and rawget(BRIDGE_R10.charmCapCalcs, "perform")
	if not perform then
		engineLog[#engineLog + 1] = "R10 charm cap: " .. tostring(err or "the patched CalcPerform didn't load")
		return
	end
	for key in pairs(BRIDGE_R10.charmCapCalcs) do
		if key ~= "perform" then
			BRIDGE_R10.charmCapCalcs[key] = nil
		end
	end
	BRIDGE_R10.charmCapPerform = perform
	calcs.perform = perform
end
BRIDGE_R10.installCharmCap()

-- Charm 4-6 slots (and their entries in every item set) under BRIDGE_RULES10, made as PoB makes Charm 1-3 (ItemsTab.lua
-- 229: an ItemSlotControl each, in slots / orderedSlots / slotOrder / controls). Called by PoB's own SetActiveItemSet,
-- which its ItemsTab constructor runs (ItemsTab.lua 1213) before any build XML is read, so a saved Charm 4-6 loads.
function BRIDGE_R10.addCharmSlots(itemsTab)
	if not BRIDGE_R10.on() or not itemsTab.slots or itemsTab.slots["Charm 4"] or not itemsTab.slots["Charm 3"] then
		return
	end
	local prev = itemsTab.slots["Charm 3"]
	for i = 4, BRIDGE_R10.CHARM_CAP_10 do
		local name = "Charm " .. i
		local slot = new("ItemSlotControl"):ItemSlotControl({ "TOPLEFT", prev, "BOTTOMLEFT" }, 0, 2, itemsTab, name)
		itemsTab.slots[name] = slot
		table.insert(itemsTab.orderedSlots, slot)
		itemsTab.slotOrder[name] = #itemsTab.orderedSlots
		table.insert(itemsTab.controls, slot)
		for _, itemSet in pairs(itemsTab.itemSets or { }) do
			itemSet[name] = itemSet[name] or { selItemId = 0 }
		end
		prev = slot
	end
end
do
	local class = common.classes["ItemsTab"]
	local original = class and class.SetActiveItemSet
	if original and not BRIDGE_R10.charmSlotsInstalled then
		BRIDGE_R10.charmSlotsInstalled = true
		class.SetActiveItemSet = function(self, ...)
			BRIDGE_R10.addCharmSlots(self)
			return original(self, ...)
		end
	end
end

-- One stat set, two stats, one skillData slot (PERF21). PoB merges a stat set's stats in `pairs(stats)`
-- (CalcActiveSkill.lua mergeStatSet, line 87), a text-keyed table whose order LuaJIT picks anew in each Lua state, and
-- skillData keeps the LAST SkillData mod of a key (CalcActiveSkill.lua 919-920). So where two stats of one set map to
-- the same key with different values, the same build reads one value in one PoB process and the other in the next.
-- bridge.statSetSlots (below) finds every such set in PoB's data: two of 1,617 (POE2T2847, gem levels 1..40, quality
-- 0 and 20), both on "radius"; no OVERRIDE mod and no other keyed list is written twice by one set. Each entry here
-- leaves the slot one writer, the game's ("drop": the stat's own map goes and it falls back to PoB's global map,
-- Data/SkillStatMap.lua through data.skillStatMapMeta; "mute": the stat maps to nothing in this set):
-- - Earthquake's Aftershock (set 2): PoB's own map sends active_skill_base_tertiary_area_of_effect_radius (18) to
--   "radius", where the global map already sends active_skill_base_area_of_effect_radius (18 from the Impact set's
--   constants + 6..12 of the set's own at gem levels 1..20). Seen: AreaOfEffectRadius 18 in 6 PoB processes, 30 in 2
--   (PERF20, POE2T2830-2837). The game: the base stat is "Aftershock radius is {0} metres" and the tertiary one
--   "Jagged Ground radius is {0} metres" (statdescriptions/specific_skill_stat_descriptions/earthquake/statset_1.csd);
--   GrantedEffectStatSetsPerLevel adds 6..12 for EarthquakeAftershockPlayer to EarthquakePlayer's constant 18; patch
--   notes 0.3.0: Aftershock "has a radius of 2.4-3 metres at Gem levels 1-20", "Jagged Ground's radius is now 1.8
--   metres" (poe2db lists the set's own addition alone, "(0.6-1.2) metres"). Dropped: the tertiary stat is PoB's
--   radiusTertiary (the Jagged Ground, 18) and radius is 30 at gem level 20 in every process.
-- - Acidic Concoction's Acidic Burst (set 2), with quality on the gem: PoB adds the gem's quality stat
--   (active_skill_base_area_of_effect_radius, 0.2 per 1% quality) to every set (CalcTools.lua buildSkillInstanceStats
--   163-169), so the Burst's radius is its own 15 (active_skill_base_secondary_area_of_effect_radius, the set's map)
--   or the quality's 4 by the state's order. Not seen in a run; found by the scan. The game: the quality stat applies
--   to stat set 0, the Flask (GrantedEffectQualityStats ApplyToStatSets [0]), the Burst's set ignores the base radius
--   stat (GrantedEffectStatSets AcidicConcoctionPoisonBurstPlayer IgnoredStats), and "Burst radius is {0} metres" is
--   the secondary stat (acidic_concoction.csd); poe2db: "Burst radius is 1.5 metres", quality "Explosion radius is
--   (0-0.4) metres". Muted: the Burst's radius is 15 in every process.
-- tests/test_stat_set_slots.py fails on a set with this pattern that is not handled here (a PoB upgrade's).
-- (GEM45, RESEARCH63 R63-1, MEDIUM-HIGH; an OVERCOUNT on every Earthquake build) The same table also mutes one stat on
-- Earthquake's Aftershock that PoB's hand-written map turns into damage: jagged_ground_effect_+% ("{0}% increased
-- Magnitude of Jagged Ground you create", stat_descriptions.csd) is a constant of the Impact set only
-- (GrantedEffectStatSets EarthquakePlayer; EarthquakeAftershockPlayer has no constants, it inherits), Jagged Ground's
-- only magnitude is its 20% Slow (KeywordPopups JaggedGround), the Aftershock's own multiplier is already 0.5.0's
-- "184-666% of Attack damage" (BaseMultiplier 8400 / 56600; poe2db), and PoB itself parses the same stat on passives to
-- EnemyJaggedGroundMagnitude, not damage. PoB's act_str.lua (EarthquakePlayer set 2) maps it to Damage MORE (x2.92 on
-- GEM44's probe skeleton). Muted: the Aftershock takes no damage from it; models.earthquake_jagged_note gives PoB's
-- reading as a row. (checked: SkillStatMap.lua and every Data/Skills file for jagged_ground: only this map.)
local STAT_SET_SLOT_FIXES = {
	EarthquakePlayer = { [2] = { drop = { "active_skill_base_tertiary_area_of_effect_radius" },
		mute = { "jagged_ground_effect_+%" } } },
	AcidicConcoctionPlayer = { [2] = { mute = { "active_skill_base_area_of_effect_radius" } } },
}
local statSetSlotsInstalled = false
local function installStatSetSlots()
	if statSetSlotsInstalled or not (data and data.skills and data.skillStatMapMeta) then
		return
	end
	statSetSlotsInstalled = true
	for id, sets in pairs(STAT_SET_SLOT_FIXES) do  -- (each entry stands alone: this order changes nothing)
		local effect = data.skills[id]
		for index, fix in pairs(sets) do
			local set = effect and effect.statSets and effect.statSets[index]
			if set then
				for _, stat in ipairs(fix.drop or { }) do
					rawset(set.statMap, stat, nil)
				end
				for _, stat in ipairs(fix.mute or { }) do
					rawset(set.statMap, stat, { })
				end
			end
		end
	end
end

-- Every stat set in PoB's data (skills and supports) in which two stats write one last-one-wins slot with different
-- values through the set's stat map, at any gem level the set has, at quality 0 or 20: a skillData key, an OVERRIDE
-- mod's name, or a keyed list entry (alone or inside a MinionModifier-style wrapper). Sums and products are left out:
-- their order picks no winner. After installStatSetSlots, so a healthy PoB answers no slots.
-- (FIXUP15, TRAIN188A's FIX REQUEST 2 to mech-r1) A skillData key that every reader only tests for set / not set is
-- compared by that alone: PoB's mergeLevelMod writes the STAT's value into skill("key", true) (CalcActiveSkill 22-49),
-- so two writers leave different numbers, but any number reads true in Lua and the winner changes nothing.
-- doubleHitsWhenDualWielding: written by active_skill_damage_+%_final_while_dual_wielding (SkillStatMap 1055) and, since
-- MECHR47, by display_skill_hits_with_both_weapons_when_dual_wielding (engine/data10_patch.lua), both on 43 1.0 sets
-- by MECHR47's count (TRAIN188A's failure showed BladeOfNightPlayer sets 1 / 2; the message was cut). (checked: every reader, git grep doubleHitsWhenDualWielding over vendor PoB Modules/, engine/
-- and builder/ on mech-r1 81ca70b54: CalcOffence 1287 / 3208 / 4832 and bridge.lua's five reads are truth tests only;
-- builder/ reads the bridge's boolean DualWieldDoubleHits.) A new reader doing arithmetic on it must leave this list.
function bridge.statSetSlots()
	-- (MECHR64: inside the function; a top-level local would count towards Lua's limit of 200)
	local STAT_SET_FLAG_SLOTS = { ["SkillData:doubleHitsWhenDualWielding"] = true }
	installStatSetSlots()
	local function slotOf(mod)
		if mod.name == "SkillData" and type(mod.value) == "table" then
			return "SkillData:" .. tostring(mod.value.key)
		elseif mod.type == "OVERRIDE" then
			return "OVERRIDE:" .. tostring(mod.name)
		elseif mod.type == "LIST" and type(mod.value) == "table" then
			local inner = mod.value.mod
			if inner and (inner.type == "LIST" or inner.type == "OVERRIDE") then
				local key = type(inner.value) == "table" and inner.value.key
				return "LIST:" .. tostring(mod.name) .. ":" .. tostring(inner.name) .. ":" .. inner.type .. (key and (":" .. tostring(key)) or "")
			elseif not inner and mod.value.key then
				return "LIST:" .. tostring(mod.name) .. ":" .. tostring(mod.value.key)
			end
		end
	end
	local ids, found, sets = { }, { }, 0
	for id in pairs(data.skills) do
		ids[#ids + 1] = id
	end
	table.sort(ids)
	for _, id in ipairs(ids) do
		local effect = data.skills[id]
		for setIndex, set in ipairs(effect.statSets or { }) do
			sets = sets + 1
			local levels, slots = { }, { }  -- slots: slot -> stat -> "level/quality" -> value
			for level in pairs(set.levels or { }) do
				levels[#levels + 1] = level
			end
			levels[1] = levels[1] or 1
			for _, level in ipairs(levels) do
				for _, quality in ipairs({ 0, 20 }) do
					local stats = calcLib.buildSkillInstanceStats({ level = level, quality = quality, grantedEffect = effect, actorLevel = 100 }, effect, set, true)
					for stat, statValue in pairs(stats) do
						for _, modOrGroup in ipairs(set.statMap[stat] or { }) do
							local holder = modOrGroup.name and set.statMap[stat] or modOrGroup
							for _, mod in ipairs(modOrGroup.name and { modOrGroup } or modOrGroup) do
								local slot = slotOf(mod)
								if slot then
									slots[slot] = slots[slot] or { }
									slots[slot][stat] = slots[slot][stat] or { }
									slots[slot][stat][level .. "/" .. quality] = holder.value or statValue * (holder.mult or 1) / (holder.div or 1) + (holder.base or 0)
								end
							end
						end
					end
				end
			end
			for slot, byStat in pairs(slots) do
				local stats, differ = { }, false
				for stat in pairs(byStat) do
					stats[#stats + 1] = stat
				end
				table.sort(stats)
				local flagSlot = STAT_SET_FLAG_SLOTS[slot]
				for i = 2, #stats do
					for at, value in pairs(byStat[stats[i]]) do
						local first = byStat[stats[1]][at]
						if flagSlot then
							differ = differ or (first ~= nil and (not first) ~= (not value))
						else
							differ = differ or (first ~= nil and first ~= value)
						end
					end
				end
				if differ then
					found[#found + 1] = { skill = id, set = setIndex, slot = slot, stats = stats }
				end
			end
		end
	end
	table.sort(found, function(a, b)
		return a.skill .. a.set .. a.slot < b.skill .. b.set .. b.slot
	end)
	return { sets = sets, slots = found }
end

-- The Concoctions are not Unarmed Attacks (GEM30; plans/kw-unarmed.md, COVC3's open item; an OVERCOUNT). The game's
-- text on all five (ActiveSkills; PoB other.lua's descriptions): "This damage is not based on your unarmed damage, so
-- this is not considered an Unarmed Attack"; their stat sets carry replace_main_hand_unarmed_attack_stats_with_nothing_type
-- (a "nothing" weapon in place of the unarmed one) and main_hand_base_weapon_attack_duration_ms 714. PoB reads neither
-- (checked: grep of Modules/ and Data/SkillStatMap.lua: only the off-hand duration is mapped, 2198). Their weaponTypes
-- are { None }, so PoB attacks with weaponData1, the class's unarmed weapon (Data.lua 626-636: 2-5 to 2-8 Physical, 1.65
-- a second) with its ModFlag.Unarmed (Data.lua 606), and every "with Unarmed Attacks" line applied (probe POE2T5792:
-- "100% increased Damage with Unarmed Attacks" took Explosive Concoction's hit 313 -> 626, Acidic's 97 -> 292; "Adds 100
-- to 100 Physical Damage to Unarmed Attacks" +30 / +71). So, after PoB builds the skill's modifier list: ModFlag.Unarmed
-- comes off its weapon flags and configs (lines for any Attack still apply); the unarmed base damage is cancelled by a
-- BASE minus the class's unarmed Physical, which PoB sums with the skill's own main_hand_weapon damage before the
-- skill's multiplier (CalcOffence 4135; an "added damage" multiplier, rare, would leave a sliver: named). Its attack
-- rate is left as PoB has it: the unarmed 1.65 x the skill's attackSpeedMultiplier -15 = 1.4025 a second against
-- 1000 / 714 ms = 1.4006 (entry gem-active-pob-concoction-attack-time; whether the game also applies the -15 to the
-- 714 ms, 1.19 a second, is UNVERIFIED). The five by id; the stat's other carriers (Caltrops, Trail
-- of Caltrops, Blood Explosion, the Heralds, Fan the Flames ...) are left as they are (whether they use weapon damage is
-- UNVERIFIED, COVC3). With a weapon held PoB disables a Concoction (weaponTypes None): not changed here (UNVERIFIED
-- whether the game lets you throw one with a weapon in hand: a research question).
local CONCOCTIONS = { AcidicConcoctionPlayer = true, BleedingConcoctionPlayer = true, ExplosiveConcoctionPlayer = true,
	FulminatingConcoctionPlayer = true, ShatteringConcoctionPlayer = true }
local function installConcoctionsNotUnarmed()
	local calcs = require("Modules.CalcBase")
	if calcs.ledgerConcoctions or not calcs.buildActiveSkillModList then
		return
	end
	calcs.ledgerConcoctions = true
	local bit = require("bit")
	local buildModList = calcs.buildActiveSkillModList
	calcs.buildActiveSkillModList = function(env, activeSkill)
		buildModList(env, activeSkill)
		local effect = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
		if not (effect and CONCOCTIONS[effect.id]) or activeSkill.actor ~= env.player then
			return
		end
		local keep = bit.bnot(ModFlag.Unarmed)
		activeSkill.weapon1Flags = bit.band(activeSkill.weapon1Flags or 0, keep)
		activeSkill.weapon2Flags = bit.band(activeSkill.weapon2Flags or 0, keep)
		for _, key in ipairs({ "skillCfg", "weapon1Cfg", "weapon2Cfg" }) do
			local cfg = activeSkill[key]
			if cfg then
				cfg.flags = bit.band(cfg.flags or 0, keep)
			end
		end
		local weapon = activeSkill.actor.weaponData1
		if weapon and weapon.type == "None" and activeSkill.skillModList then
			local list, source = activeSkill.skillModList, "Concoction: not an Unarmed Attack (GEM30)"
			list:NewMod("PhysicalMin", "BASE", -(weapon.PhysicalMin or 0), source, 0, KeywordFlag.Attack)
			list:NewMod("PhysicalMax", "BASE", -(weapon.PhysicalMax or 0), source, 0, KeywordFlag.Attack)
		end
	end
end

-- (MECHR67, FRESHFIX1 D114; an OVERCOUNT) What a skill needs in the OFF hand, by its gem's own Requires line (Gems.lua
-- weaponRequirements). PoB only asks "is Weapon 2 a Shield" (CalcActiveSkill 500) and whether the main hand is on the
-- weapon list, so Shield Charge / Shield Wall / Resonating Shield / Fortifying Cry hit in full with a Buckler, and
-- Duplicity with a focus or an empty off hand. The game (KeywordPopups, game 27491293; poe2db's five pages the same):
-- Armoured Shield = "any type of Shield other than Bucklers"; Parrying Shield = "Bucklers or Targes". The other texts
-- that name a shield or a pair need nothing here (builder/search/offhand.py's list, its test reads the live file).
-- A refused skill is switched off through PoB's own DisableSkill flag, so it ends as one without its shield does. A
-- weapon that counts as all one-handed weapons passes for a dagger (PoB's own countsAsAll1H rule). If the OTHER weapon
-- set meets the line the skill stays as PoB has it: the game swaps to that set to use it (patch notes 0.4.0b / 0.5.5).
-- bridge fields (the main chunk is at LuaJIT's 200 locals).
bridge.OFF_HAND_KINDS = {
	["Armoured Shield"] = function(_, off)
		return off.type == "Shield" and not off.tags.buckler
	end,
	["Dagger & Parrying Shield, Dual Daggers"] = function(main, off)
		return (main.type == "Dagger" or main.all1H)
			and (off.type == "Dagger" or off.all1H or off.type == "Shield" and (off.tags.buckler or off.tags.targe))
	end,
}
function bridge.offHandRefused(env, activeSkill)
	local effect = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
	if not effect or activeSkill.actor ~= env.player then
		return nil
	end
	if not bridge.offHandNeeds then  -- (every granted effect of the gem: Fortifying Cry's Shield Wave goes with the cry)
		bridge.offHandNeeds = { }
		for _, gem in pairs(data.gems) do
			if bridge.OFF_HAND_KINDS[gem.weaponRequirements or ""] then
				bridge.offHandNeeds[gem.grantedEffectId or ""] = gem.weaponRequirements
				for _, extra in ipairs(gem.additionalGrantedEffects or { }) do
					bridge.offHandNeeds[extra.id or ""] = gem.weaponRequirements
				end
			end
		end
	end
	local need = bridge.offHandNeeds[effect.id or ""]
	if not need then
		return nil
	end
	local function hand(item, slot)
		local base = item and item.base
		local held = item and item.weaponData and item.weaponData[slot]
		return { type = base and base.type, tags = base and base.tags or { }, all1H = held and held.countsAsAll1H }
	end
	local kinds = bridge.OFF_HAND_KINDS[need]
	local worn = env.player.itemList or { }
	if kinds(hand(worn["Weapon 1"], 1), hand(worn["Weapon 2"], 2)) then
		return nil
	end
	local tab = env.build and env.build.itemsTab or build and build.itemsTab
	local swap = (env.weaponSet or 1) == 1 and " Swap" or ""
	local function other(slot)
		local place = tab and tab.slots and tab.slots[slot .. swap]
		return place and place.selItemId and place.selItemId ~= 0 and tab.items[place.selItemId] or nil
	end
	if kinds(hand(other("Weapon 1"), 1), hand(other("Weapon 2"), 2)) then
		return nil
	end
	return need
end
function bridge.installOffHandKinds()
	local calcs = require("Modules.CalcBase")
	if calcs.ledgerOffHandKinds or not calcs.buildActiveSkillModList then
		return
	end
	calcs.ledgerOffHandKinds = true
	local buildModList = calcs.buildActiveSkillModList
	calcs.buildActiveSkillModList = function(env, activeSkill, ...)
		local need = env and env.player and bridge.offHandRefused(env, activeSkill)
		activeSkill.ledgerOffHand = need or nil
		if need then
			env.ledgerOffHand = env.ledgerOffHand or { }
			local id = activeSkill.activeEffect.grantedEffect.id
			if not env.ledgerOffHand[id] then
				env.ledgerOffHand[id] = true
				activeSkill.actor.modDB:NewMod("DisableSkill", "FLAG", true, "LedgerOffHand: needs " .. need,
					{ type = "SkillId", skillId = id })
			end
		end
		local result = buildModList(env, activeSkill, ...)
		if need then
			activeSkill.disableReason = "This skill requires: " .. need
		end
		return result
	end
end

-- (R10 ITEMS6; an UNDERCOUNT) The Feral keystone (Dreadroar, Fellflight, Nighthowl; KeywordPopups Feral, game-27335028):
-- "Shapeshifting Skills may be used with any Martial Melee Weapon / Cannot Dual Wield". PoB parses nothing for it; the
-- ledger's items-feral-keystone gives the item the raw flag Feral. PoB's Shapeshift skills carry weaponTypes { Talisman },
-- so with a mace or sword held getWeaponFlags fails and the skill is disabled. While such a skill's modifier list is
-- built for the player with the flag, each held martial melee weapon counts as a Talisman through PoB's own
-- asThoughUsing route (CalcActiveSkill 300-335; Hollow Palm's, CalcSetup 2125-2135), then the weapon is restored; its
-- damage and flags stay the weapon's own. Martial melee (KeywordPopups MartialWeapon less Bows, Crossbows, Traps): the
-- types below, and "Staff" only for a Quarterstaff (its base's subType Warstaff; PoB gives caster staves the same type).
-- Two martial weapons held (dual wielding, which Feral forbids): nothing given. A bridge field (200-locals rule).
function bridge.installFeral()
	local calcs = require("Modules.CalcBase")
	if calcs.ledgerFeral or not calcs.buildActiveSkillModList then
		return
	end
	calcs.ledgerFeral = true
	local martial = { Claw = true, Dagger = true, Spear = true, Flail = true, ["One Hand Axe"] = true,
		["One Hand Mace"] = true, ["One Hand Sword"] = true, ["Thrusting One Hand Sword"] = true, ["Two Hand Axe"] = true,
		["Two Hand Mace"] = true, ["Two Hand Sword"] = true, Talisman = true }
	local function isMartial(env, slot, weapon)
		if not (weapon and weapon.type) then
			return false
		end
		if weapon.type == "Staff" then
			local item = env.player and env.player.itemList and env.player.itemList[slot]
			return item and item.base and item.base.subType == "Warstaff" or false
		end
		return martial[weapon.type] or false
	end
	local buildModList = calcs.buildActiveSkillModList
	calcs.buildActiveSkillModList = function(env, activeSkill, ...)
		local effect = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
		local actor = activeSkill.actor
		if not (effect and effect.weaponTypes and effect.weaponTypes.Talisman and effect.skillTypes
				and effect.skillTypes[SkillType.Shapeshift] and actor and actor == env.player and actor.modDB
				and actor.modDB:Flag(nil, "Feral")) then
			return buildModList(env, activeSkill, ...)
		end
		local w1, w2 = actor.weaponData1, actor.weaponData2
		local m1, m2 = isMartial(env, "Weapon 1", w1), isMartial(env, "Weapon 2", w2)
		if not m1 or m2 then  -- (no martial melee main hand, or dual wielding: as PoB has it)
			return buildModList(env, activeSkill, ...)
		end
		local before = w1.asThoughUsing
		local using = copyTable(before or { })
		using.Talisman = true
		w1.asThoughUsing = using
		local ok, result = pcall(buildModList, env, activeSkill, ...)
		w1.asThoughUsing = before
		-- (MECHR54 row 1) the disable PoB set while the list was built sits on the mode's stat set (CalcActiveSkill 431-437)
		local set = activeSkill.activeEffect and (env.mode == "CALCS" and activeSkill.activeEffect.statSetCalcs
			or activeSkill.activeEffect.statSet)
		local flags = activeSkill.skillFlags or (set and set.skillFlags) or { }
		activeSkill.ledgerFeral = ok and not flags.disable or nil
		if not ok then
			error(result, 0)
		end
		return result
	end
end

-- (BEAST13, R10; 1.0.0 lines 874-875, OVERCOUNT) "Calculations intended to set the base Physical Attack Damage of a
-- Spectre or Tamed Beast were instead applying to all of their damage ... approximately 25% less at gem level 10, 55%
-- less at gem level 20, and 70% less at gem level 30." PoB holds that calculation as "Hidden Level Scaling"
-- (CalcActiveSkill 984-986, CalcPerform 1093): a Spectre's / Companion's base hit uses the hostile monster damage table,
-- then ALL its damage takes a MORE of (ally table / monster table at its level) x data.misc.SpectreBeastDamageFixup
-- (1.25) - 1. The note's figures are that ratio without the 1.25 (checked: Data/Misc.lua tables at the minion level,
-- 2 x gem level: gem 10 -> 1.35 = 26% less, gem 20 -> 2.26 = 56% less, gem 30 -> 3.51 = 72% less; the note's 25 / 55
-- / 70). So under the 1.0 rules the ratio multiplies only the minion's own base Physical Attack Damage (its default
-- weapon: weaponData1's PhysicalMin / Max), not spells, not flat added damage; the 1.25 stays on all its damage (PoB's
-- "server side mod added in 0.3": best judgment, MEDIUM, RE-CHECK at 1.0). Line 876 (high-power minions' flat added
-- Attack damage, Quadrillas +100%, Silverfist +363% = its damage 4.63 - 1) is PoB's own AddedDamage MORE
-- (CalcActiveSkill 722-724) already (checked: Spectres.lua QuadrillaBossMinion1 damage = 4.63).
-- (BEAST13, R10; 1.0.0 lines 1593-1595, OVERCOUNT) Mighty Silverfist, Zekoa, the Headcrusher and Quadrilla Sergeant
-- "now ha[ve] 15% base Critical Hit chance when tamed as a beast (previously 25%), and no longer ha[ve] additional
-- Critical Hit Damage": as a Companion (not a Spectre) their critChance is 15 and TamedMonsterCritDamage's
-- CritMultiplier INC 150 leaves their modList (a copy of the data entry, so a Spectre and 0.5 keep PoB's).
-- A bridge field (the main chunk is at LuaJIT's 200 locals).
function bridge.installBeastDamage10()
	local calcs = require("Modules.CalcBase")
	if calcs.ledgerBeastDamage10 or not calcs.buildActiveSkillModList then
		return
	end
	calcs.ledgerBeastDamage10 = true
	-- (1.0.0 lines 733-737) the tamed Ashar / Akthi / Karash deal added Chaos damage instead of Impaling, the tamed
	-- Chetza / Scourge of the Skies more Physical damage instead of Corrupted Blood. No 1.0 numbers anywhere yet (checked:
	-- poe2db's pages for all five, 9 Dec 2026, still show the 0.x Impale mod, no TamedMonster chaos / physical mod;
	-- Monster_mods 404). Best judgment, LOW, RE-CHECK at 1.0 (scratch/manager/r10/recheck/BEAST13.md): the other tamed
	-- uniques' own templates, the lowest tier: added Chaos = 25% of its damage gained as extra Chaos
	-- (TamedMonsterDamageAsRandomElement1's non_skill_base_all_damage_%_to_gain_as_* = 25), more Physical = 20% MORE
	-- (TamedMonsterArmourBreak's active_skill_physical_damage_+%_final = 20). Impale's ImpaleChance leaves the modList;
	-- Corrupted Blood was never parsed by PoB (nothing to drop). The other row, 0 (the swap mod not counted): bridge.BEAST_SWAP_10_VALUE at 0 (the real-PoB test reads both).
	bridge.BEAST_SWAP_10 = {
		["Metadata/Monsters/MarakethSanctumTrial/Boss/Shakari/ShakariMinion1_"] = "chaos",  -- Ashar, the Sand Mother
		["Metadata/Monsters/MarakethSanctumTrial/Boss/Shakari/ShakariDuoMinion"] = "chaos",  -- Akthi, the Final Sting
		["Metadata/Monsters/MarakethSanctumTrial/Boss/Shakari/ShakariMinion2"] = "chaos",  -- Karash, The Dune Dweller
		["Metadata/Monsters/Bird2/MutantBird2Minion2"] = "physical",  -- Chetza, the Feathered Plague
		["Metadata/Monsters/Bird2/MutantBird2Minion1"] = "physical",  -- Scourge of the Skies
	}
	-- (RECHECK2, 11 Dec: the installed 1.0, 27312575) Mods TamedMonsterDamageAsChaos [non_skill_base_all_damage_%_to_gain_as_chaos
	-- 50] on Ashar / Akthi / Karash and TamedMonsterMorePhysicalDamage [active_skill_physical_damage_+%_final 30] on Chetza /
	-- Scourge of the Skies (MonsterVarieties' rows above carry them): 50 / 30, not the 25 / 20 best judgment above. HIGH.
	bridge.BEAST_SWAP_10_VALUE = { chaos = 50, physical = 30 }
	bridge.BEAST_CRIT_10 = {
		["Metadata/Monsters/Quadrilla/QuadrillaBossMinion1"] = 15,  -- Mighty Silverfist
		["Metadata/Monsters/Quadrilla/QuadrillaBossMinion2"] = 15,  -- Zekoa, the Headcrusher
		["Metadata/Monsters/LeagueIncursionNew/MiniBosses/SoulCoreQuadrillaBoss/SoulCoreQuadrillaMinion"] = 15,  -- Quadrilla Sergeant
	}
	local buildModList = calcs.buildActiveSkillModList
	calcs.buildActiveSkillModList = function(env, activeSkill, ...)
		local result = buildModList(env, activeSkill, ...)
		local minion = activeSkill.minion
		if not (minion and minion.minionData and not minion.beastDamage10 and bridge.rules10Live()) then
			return result
		end
		minion.beastDamage10 = true
		local effect = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
		local name = effect and effect.name or ""
		local tamed = name:match("^Companion") ~= nil
		if (tamed or name:match("^Spectre")) and (minion.hiddenDamageFixup or 0) ~= 0 then
			local ally = env.data.monsterAllyDamageTable[minion.level]
			local hostile = env.data.monsterDamageTable[minion.level]
			local weapon = minion.weaponData1
			if ally and hostile and hostile > 0 and weapon and weapon ~= env.player.weaponData1 and not minion.itemSet then
				local ratio = ally / hostile
				weapon.PhysicalMin = (weapon.PhysicalMin or 0) * ratio
				weapon.PhysicalMax = (weapon.PhysicalMax or 0) * ratio
				minion.hiddenDamageFixup = (data.misc.SpectreBeastDamageFixup or 1) - 1
				minion.baseDamage10 = ratio
			end
		end
		local crit = tamed and bridge.BEAST_CRIT_10[minion.type]
		local swap = tamed and bridge.BEAST_SWAP_10[minion.type]
		if crit or swap then
			local copy = { }
			for k, v in pairs(minion.minionData) do
				copy[k] = v
			end
			copy.critChance = crit or copy.critChance
			copy.modList = { }
			for _, mod in ipairs(minion.minionData.modList or { }) do
				local drop = (crit and mod.name == "CritMultiplier" and mod.type == "INC" and mod.value == 150)
					or (swap and mod.name == "ImpaleChance")
				if not drop then
					table.insert(copy.modList, mod)
				end
			end
			local value = swap and bridge.BEAST_SWAP_10_VALUE[swap]
			-- (RECHECK2B, AUDIT80 A80-9) PoB's 1.0 data (data/pob-data-1_0/game-27312575/Data/Spectres.lua) already carries
			-- TamedMonsterDamageAsChaos (DamageGainAsChaos BASE 50) / TamedMonsterMorePhysicalDamage (PhysicalDamage MORE 30) on
			-- these monsters: once that overlay is current the minion's own modList holds the mod, so it is NOT added again
			-- (100% as Chaos / x1.69 Physical otherwise). One source: the data's when it has it, this patch's when not.
			local function carries(name, kind)
				for _, mod in ipairs(copy.modList) do
					if mod.name == name and mod.type == kind then
						return true
					end
				end
				return false
			end
			if swap == "chaos" and carries("DamageGainAsChaos", "BASE") then
				value = nil
			elseif swap == "physical" and carries("PhysicalDamage", "MORE") then
				value = nil
			end
			if swap == "chaos" and value and value ~= 0 then
				table.insert(copy.modList, modLib.createMod("DamageGainAsChaos", "BASE", value, "Tamed: added Chaos (1.0, TamedMonsterDamageAsChaos)"))
			elseif swap == "physical" and value and value ~= 0 then
				table.insert(copy.modList, modLib.createMod("PhysicalDamage", "MORE", value, "Tamed: more Physical (1.0, TamedMonsterMorePhysicalDamage)"))
			end
			minion.minionData = copy
			if crit and minion.weaponData1 and minion.weaponData1 ~= env.player.weaponData1 then
				minion.weaponData1.CritChance = crit
			end
		end
		return result
	end
end

-- The 1.0 rules switch in Lua (builder/rules10.py on()): true unless POE2_RULES is "0.5". Reads REL1's / MECHB118's
-- shared accessor (rules10_on; TRAIN 172: the train brings it, so the old read of the variable itself is gone, A65-12 (b)).
function bridge.rules10Live()
	if bridge.rules10Override ~= nil then
		return bridge.rules10Override
	end
	return rules10_on()
end

-- (BEAST13) Tests and rows: args.rules "0.5" / "1.0" holds this engine's reading of bridge.rules10Live (nil: the
-- environment again); args.chaos / args.physical set bridge.BEAST_SWAP_10_VALUE (0: the swap mod's 0 row).
function bridge.setBeastDamage10(args)
	args = args or { }
	if args.rules == nil then
		bridge.rules10Override = nil
	else
		bridge.rules10Override = tostring(args.rules) ~= "0.5"
	end
	bridge.BEAST_SWAP_10_VALUE = bridge.BEAST_SWAP_10_VALUE or { chaos = 50, physical = 30 }
	if args.chaos ~= nil then
		bridge.BEAST_SWAP_10_VALUE.chaos = tonumber(args.chaos)
	end
	if args.physical ~= nil then
		bridge.BEAST_SWAP_10_VALUE.physical = tonumber(args.physical)
	end
	return { live = bridge.rules10Live(), swap = bridge.BEAST_SWAP_10_VALUE }
end

-- (RECHECK7; GGG's 1.0.0 Hotfix 4, 12 Dec 2026, post 2895; an OVERCOUNT before, TEMPORARY) "Shroud is temporarily not
-- able to kill enemies with Hits, and cannot inflict damaging ailments." A Shroud group marked for Full DPS counts its
-- ailments in PoB (Calcs.lua 314: every active skill whose group has includeInFullDPS), so each Shroud stat set (the
-- 1.0 overlay's ShroudPlayer, the 0.5 path's preview PreviewShroudPlayer) carries CannotBleed / CannotPoison /
-- CannotIgnite, the flags CalcOffence's canDoAilment reads ("Cannot"..ailment, line 5006). Damaging ailments are
-- exactly these three (checked: KeywordPopups DamagingAilments, game 27335028: "Ailments that deal damage are Bleeding,
-- Ignite, and Poison"). Its hits keep their damage (the main skill lands the kill). Take this out, with
-- tests/test_recheck7.py's test, when GGG restores Shroud (r10/recheck/RECHECK7.md).
bridge.SHROUD_SKILLS = { "ShroudPlayer", "PreviewShroudPlayer" }
bridge.SHROUD_NO_AILMENTS = { "Bleed", "Poison", "Ignite" }
function bridge.installShroudNoAilments()  -- (a bridge field: the main chunk is at LuaJIT's 200 locals)
	if not (data and data.skills and modLib) then
		return
	end
	for _, id in ipairs(bridge.SHROUD_SKILLS) do
		local skill = data.skills[id]
		for _, set in ipairs(skill and skill.statSets or { }) do
			if not set.recheck7NoAilments then
				set.recheck7NoAilments = true
				set.baseMods = set.baseMods or { }
				for _, ailment in ipairs(bridge.SHROUD_NO_AILMENTS) do
					set.baseMods[#set.baseMods + 1] = modLib.createMod("Cannot" .. ailment, "FLAG", true,
						"Shroud: GGG Hotfix 4 (temporary)")
				end
			end
		end
	end
end

-- (PBEXPORT3, RECHECK6 20:29 item 2, GAP6's shared table; BRIDGE_POB_DATA_10 only) 1.0 puts a crossbow ammo skill's cost
-- on EACH SHOT: the firing effect's own level cost (overlay act_str.lua IceShardsPlayer [20] cost Mana 9; GAP6's
-- builder/data/crossbow_shot_cost_1_0.json "perShot10" is read from the same rows), and the Ammo effect's cost is empty.
-- PoB 0.5 pays once per reload: CalcOffence 1276 overwrites the bolt skill's cost with the Ammo effect's (empty on the
-- overlay: the skill cost 0, an OVERCOUNT for Mana-bound builds; "after spending N Mana" lines read 0), and 6208 uses
-- 1 / (TotalFiringTime + EffectiveReloadTime) as the use rate. Over the overlay: for that pass the Ammo effect carries
-- the firing effect's own per-shot cost (so PoB's cost mods apply to it as to any cost), and afterwards each upfront
-- cost's per-second figure uses the shot rate, output.Speed (CalcOffence 3037: bolts / (firing + reload)), in place of
-- the reload rate. Over PoB's 0.5 data nothing changes here (GAP6's recovery.crossbow_shot_cost_10 corrects that side
-- and returns nothing while the overlay is active, so the shot cost is counted once either way). PoB's breakdown text
-- for the per-second cost stays its own (reload rate); output.LedgerCrossbowShotCost = 1 marks the per-shot reading.
do  -- (one block: the bridge's main chunk is at Lua's 200-locals limit)
	local shotCost = setmetatable({ }, { __mode = "k" })  -- a firing effect's level row -> its own cost as the data gave it
	local function hasCost(cost)
		for _, v in pairs(type(cost) == "table" and cost or { }) do
			if type(v) == "number" and v > 0 then
				return true
			end
		end
		return false
	end
	local function crossbowBoltSkill(skill)
		local t = skill and skill.skillTypes
		return t and t[SkillType.CrossbowSkill] and not (t[SkillType.Grenade] or t[SkillType.CrossbowAmmoSkill])
	end
	local wrappedOffence
	function bridge.installCrossbowShotCost(calcs)
		if not BRIDGE_POB_DATA_10 or not calcs.offence or calcs.offence == wrappedOffence or bridge.crossbowShotInstalled then
			return
		end
		local offence = calcs.offence
		wrappedOffence = function(env, actor, activeSkill, ...)
			local lvl = crossbowBoltSkill(activeSkill) and activeSkill.activeEffect and activeSkill.activeEffect.grantedEffectLevel
			if not lvl then
				return offence(env, actor, activeSkill, ...)
			end
			if shotCost[lvl] == nil then
				shotCost[lvl] = lvl.cost or false  -- (the first pass sees the data's own row; PoB overwrites it at 1276)
			end
			local shot = shotCost[lvl]
			local ammoLvl, ammoCost
			local set = activeSkill.activeEffect.statSet
			local flags = activeSkill.skillFlags or (set and set.skillFlags) or { }
			-- (a totem, trap or mine use takes PoB's own placement / throw rate at 6199-6205, not the reload one: left alone)
			if shot and hasCost(shot) and not (flags.totem or flags.trap or flags.mine) then
				for _, skill in ipairs(actor and actor.activeSkillList or { }) do
					if skill.skillTypes[SkillType.CrossbowAmmoSkill] and skill.skillCfg.skillGem == activeSkill.skillCfg.skillGem then
						local l = skill.activeEffect and skill.activeEffect.grantedEffectLevel
						if l and not hasCost(l.cost) then
							ammoLvl, ammoCost, l.cost = l, l.cost, shot
						end
						break
					end
				end
				if not ammoLvl then
					lvl.cost = shot  -- (no Ammo effect: PoB's dummy path keeps the skill's own cost; make it the shot's)
				end
			else
				shot = nil
			end
			local function finish(...)
				if ammoLvl then
					ammoLvl.cost = ammoCost
				end
				local out = actor and actor.output
				if shot and out and type(out.EffectiveReloadTime) == "number" and type(out.Speed) == "number" then
					local cycle = (out.TotalFiringTime or 0) + out.EffectiveReloadTime
					local perReload = (out.EffectiveBoltCount and cycle > 0) and 1 / cycle or 0
					local es = env.modDB:Flag(nil, "EnergyShieldProtectsMana")
					for _, res in ipairs({ "Mana", "Life", "ES", "Ward", "Soul", "Rage", "ManaPercent", "LifePercent", "WardPercent" }) do
						local cost = out[res .. "Cost"]
						local key = (res == "Mana" and es) and "ES" or res
						if type(cost) == "number" and cost > 0 and out[key .. "PerSecondHasCost"]
								and type(out[key .. "PerSecondCost"]) == "number" then
							out[key .. "PerSecondCost"] = out[key .. "PerSecondCost"] - cost * perReload + cost * out.Speed
							out.LedgerCrossbowShotCost = 1
						end
					end
				end
				return ...
			end
			return finish(offence(env, actor, activeSkill, ...))
		end
		calcs.offence = wrappedOffence
		-- (TRAIN185, an OVERCOUNT: installDerived runs on every load and SEEDFIX1's skill-gain wrapper sits on top, so the
		-- identity check above never matched again and each load added one more shot-cost layer: a crossbow's per-second
		-- costs grew with every load (POE2T30789: ManaPerSecondCost 261.25 where ManaCost x Speed is 55). Once per engine.)
		bridge.crossbowShotInstalled = true
	end
end

-- (FIXUP4, GEMR6's find via the manager 16 Dec 10:57; an OVERCOUNT for every reader of a projectile count) Ricochet III
-- (1.0 sup_dex.lua SupportRicochetPlayerThree): "Modifiers to number of Projectiles instead apply to terrain-only chains"
-- (modifiers_to_number_of_projectiles_instead_apply_to_terrain_only_chains, beside always_pierce). PoB maps only
-- always_pierce, so the skill's ProjectileCount kept every added projectile (real PoB POE2T31039: Spark with "+2
-- Projectiles" read 11 under Ricochet III, 9 its own). A terrain-only chain redirects off walls and brings no boss hit
-- (catalog.yaml's terrain-chain reading), so after PoB's offence the count of a skill this support supports is its OWN
-- base number of projectiles (PoB's ProjectileCount BASE from its own granted effect, else 1), x PoB's ProjectileCount MORE
-- (a "more projectiles" isn't a "number of projectiles" modifier: UNVERIFIED, kept). Every reader of ProjectileCount
-- (stats, setRates, useRates rows) reads the output, so one place. PoB's own DPS uses the projectile count only for
-- Barrage-style repeats (CalcOffence 1115-1127), which this doesn't change (LOW, said).
-- POE2_RICOCHET_TERRAIN=0: PoB's count.
bridge.RICOCHET_TERRAIN_STAT = "modifiers_to_number_of_projectiles_instead_apply_to_terrain_only_chains"
function bridge.ricochetTerrainCount(activeSkill)
	local carries
	for _, effect in ipairs(activeSkill and activeSkill.effectList or { }) do
		local granted = effect.grantedEffect
		if granted and granted.support then
			for _, set in ipairs(granted.statSets or { }) do
				for _, name in ipairs(set.stats or { }) do
					if name == bridge.RICOCHET_TERRAIN_STAT then
						carries = true
					end
				end
			end
		end
	end
	if not carries then
		return nil
	end
	-- the skill's own: the ProjectileCount BASE mods PoB merged from its granted effect (source "Skill:<id>", CalcActiveSkill
	-- mergeStatSet; Spark's per-level base_number_of_projectiles), plus PoB's one "Base" projectile (CalcSetup 997:
	-- SkillStatMap maps base_number_of_projectiles with base = -1, so Spark's 9 at level 20 is 8 from the skill + that 1;
	-- FIXUP5: without it Spark read 8 + 3 chains, POE2T30338, an UNDERCOUNT of 1 projectile), else 1
	local base = 0
	local effect = activeSkill.activeEffect
	local own = effect and effect.grantedEffect and ("Skill:" .. tostring(effect.grantedEffect.id))
	local list = activeSkill.skillModList
	for _, row in ipairs(list and own and list:Tabulate("BASE", activeSkill.skillCfg, "ProjectileCount") or { }) do
		if row.mod and (row.mod.source == own or row.mod.source == "Base") and type(row.value) == "number" then
			base = base + row.value
		end
	end
	if base <= 0 then
		base = 1
	end
	local more = list and list:More(activeSkill.skillCfg, "ProjectileCount") or 1
	return base * more
end

-- (ROLES18, ROLES17's percentage costs, an OVERCOUNT) an UPFRONT cost in % of Life (Exsanguinate's base_life_cost_% 5, "5%
-- Life", at every level) is on PoB's LifePercentPerSecondCost alone, which no Life reader here read (checked: git grep of
-- LifePercent over builder and this file, 22 Dec 2026: one-use warnings and a cost report), so it was cast for free. It joins
-- LifePerSecondCost, the field the cost cap, the sustain floor and the "Life spent" readers take, and LedgerPercentLifeCost
-- holds one use's Life. Read as % of MAXIMUM Life (MEDIUM: the text says "% Life"; at full Life the two agree). Not the
-- per-minute percentages: the Covenants' drain is builder/preview/covenant.py's. POE2_PERCENT_COSTS=0: as before.
function bridge.percentLifeCost(out)
	if bridge_env("POE2_PERCENT_COSTS") == "0" or out.LedgerPercentLifeCost then
		return
	end
	local pct, perSecond, life = out.LifePercentCost, out.LifePercentPerSecondCost, out.Life
	if type(pct) == "number" and pct > 0 and type(life) == "number" and life > 0 then
		out.LedgerPercentLifeCost = pct / 100 * life
		if type(perSecond) == "number" and perSecond > 0 then
			out.LifePerSecondCost = (out.LifePerSecondCost or 0) + perSecond / 100 * life
			out.LifePerSecondHasCost = true
		end
	end
end

-- (MECHR67, D102, an OVERCOUNT) A use that Repeats (Lioneye's Glare) or Echoes (Spell Echo, Zarokh's Refrain) pays its cost
-- ONCE: "perform the part of the skill where it fires off projectiles ... multiple times in quick succession from a single
-- use" (KeywordPopups Repeat). PoB's cost a second is Cost x Speed / Repeats (CalcOffence 6213), as if Speed counted every
-- Repeat. It counts USES here: PoB lets Repeats into Speed only through a Cooldown's cap (3008: Repeats / Cooldown), and our
-- models add the Repeats' hits on top of it (models.lioneye_model, spell_echo_model). So a Repeating skill paid 1/2 to 1/4
-- of its Mana (real PoB: Comet with Spell Echo 63.7 a second where 0.49 casts x 259 Mana is 127.3). Now: Cost x uses, uses =
-- Speed, and under a Cooldown that limits it min(its own rate, 1 / Cooldown). A trap, a mine and a crossbow's reload aren't
-- divided by PoB (6197-6212): left alone; a totem's placements are (6204) and are put back. POE2_REPEAT_COSTS=0: as before.
function bridge.repeatCost(activeSkill, out)
	local repeats, speed, cooldown = out.Repeats, out.Speed, out.Cooldown
	if type(repeats) ~= "number" or repeats <= 1 or type(speed) ~= "number" or out.EffectiveReloadTime
			or bridge_env("POE2_REPEAT_COSTS") == "0" then
		return
	end
	local set = activeSkill and activeSkill.activeEffect and activeSkill.activeEffect.statSet
	local flags = activeSkill and activeSkill.skillFlags or (set and set.skillFlags) or { }
	if flags.trap or flags.mine then
		return
	end
	cooldown = type(cooldown) == "number" and cooldown > 0 and cooldown or nil
	local list, was, uses = activeSkill and activeSkill.skillModList, nil, nil
	if flags.totem then
		local placing = type(out.TotemPlacementSpeed) == "number" and out.TotemPlacementSpeed or 0
		uses = cooldown and placing <= 0 and 1 / cooldown or placing
		was = uses / repeats
	else
		was = (cooldown and speed <= 0 and 1 / cooldown or speed) / repeats
		uses = was * repeats
		if cooldown and speed > 0 and not (list and list:Flag(activeSkill.skillCfg, "CooldownDoesNotLimitSkillSpeed")) then
			local own = type(out.CastRate) == "number" and out.CastRate > 0 and out.CastRate or speed
			uses = math.min(own, 1 / cooldown)
		end
	end
	local es = list and list:Flag(nil, "EnergyShieldProtectsMana")
	for _, res in ipairs({ "Mana", "Life", "ES", "Ward", "Soul", "Rage", "ManaPercent", "LifePercent", "WardPercent" }) do
		local cost, key = out[res .. "Cost"], (res == "Mana" and es) and "ES" or res
		if type(cost) == "number" and cost > 0 and out[key .. "PerSecondHasCost"] and type(out[key .. "PerSecondCost"]) == "number" then
			out[key .. "PerSecondCost"] = out[key .. "PerSecondCost"] + cost * (uses - was)
			out.LedgerRepeatCostUses = uses
		end
	end
end

function bridge.installRicochetTerrain()
	local calcs = require("Modules.CalcBase")
	if bridge.ricochetTerrainInstalled or not calcs or not calcs.offence then
		return
	end
	bridge.ricochetTerrainInstalled = true
	local offence = calcs.offence
	calcs.offence = function(env, actor, activeSkill, ...)
		local function finish(...)
			local out = actor and actor.output
			if out and type(out.ProjectileCount) == "number" and bridge_env("POE2_RICOCHET_TERRAIN") ~= "0" then
				local own = bridge.ricochetTerrainCount(activeSkill)
				if own and own < out.ProjectileCount then
					out.LedgerRicochetTerrainChains = out.ProjectileCount - own
					out.ProjectileCount = own
				end
			end
			if out then
				bridge.repeatCost(activeSkill, out)  -- (MECHR67: before the percentage Life cost, which reads its figure)
				bridge.percentLifeCost(out)
			end
			return ...
		end
		return finish(offence(env, actor, activeSkill, ...))
	end
end

do  -- (SEEDFIX1, RESEARCH114 Q1; an UNDERCOUNT. One block: the main chunk is at Lua's 200-locals limit)
	-- The game converts and gains damage in TWO steps (KeywordPopups 273 Conversion: "Conversion inherent to Skills
	-- occurs first, then Conversion from all other sources"; 274 Gain: "Damage Gain occurs in the same two step process";
	-- patch 0.2.0: Detonating Arrow's skill gain now applies "before" non-skill conversion / gain). So what a SKILL'S OWN
	-- stats gain as extra damage is then converted by the other sources' conversion. PoB adds every gain after all
	-- conversion and never converts it (CalcOffence calcGainedDamage / gainTable), so Tear Through Reality's "Gains 100%
	-- of damage as Fire" stayed Fire under Benevolence's Chaos Incarnate (THE USER's Dash: ~19k Fire of a ~197k hit).
	-- Here, before PoB's offence runs, each of the active skill's own gain mods (source = its granted effect's modSource,
	-- or a Skill...GainAs name) into a type X is split by the non-skill conversion chain of X: the share converted onward
	-- goes to the gain into the destination types instead. Supports' gains are left as PoB counts them (whether the game
	-- calls a support's gain "inherent to the skill" is UNVERIFIED). PoB still gains on the damage after ALL conversion,
	-- where the game gains on the damage after the skill's own step: the same total for an all-damage gain (TTR's), not
	-- for a gain from one type (left as PoB has it, UNVERIFIED size). Switch: POE2_SKILL_GAIN_CONVERSION=0 (PoB's way).
	local done = setmetatable({ }, { __mode = "k" })  -- skillModList -> true once its gains are split
	local wrappedGain
	function bridge.skillGainShift(activeSkill)
		local list, cfg = activeSkill and activeSkill.skillModList, activeSkill and activeSkill.skillCfg
		local effect = activeSkill and activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
		if not (list and effect and effect.modSource) or done[list] then
			return 0
		end
		done[list] = true
		local types = { "Physical", "Lightning", "Cold", "Fire", "Chaos" }
		local elemental = { Lightning = true, Cold = true, Fire = true }
		local own = effect.modSource
		local function convOf(from)  -- the non-skill conversion of `from` (PoB's names), the skill's own mods left out
			local out, total = { }, 0
			for _, to in ipairs(types) do
				local sum = 0
				for _, row in ipairs(list:Tabulate("BASE", cfg, "DamageConvertTo" .. to, from .. "DamageConvertTo" .. to,
						elemental[from] and ("ElementalDamageConvertTo" .. to) or nil,
						from ~= "Chaos" and ("NonChaosDamageConvertTo" .. to) or nil)) do
					if row.mod.source ~= own then
						sum = sum + row.value
					end
				end
				out[to] = math.max(sum, 0) / 100
				total = total + out[to]
			end
			if total > 1 then
				for to, v in pairs(out) do
					out[to] = v / total
				end
			end
			return out
		end
		local conv = { }
		for _, t in ipairs(types) do
			conv[t] = convOf(t)
		end
		local added = 0
		for i, x in ipairs(types) do
			-- where one unit of gained X ends after the non-skill conversion: ONE conversion, as PoB's second step converts
			-- X's own base (CalcOffence processDamageConversion / "Second step": each type's unconverted part converted once,
			-- to any type, normalised past 100%, never chained). (FIXUP2, AUDIT97 NIT A67-321: SEEDFIX1's walk chained
			-- the conversions (Physical -> Fire -> Chaos) and could follow one to an earlier type, where PoB moves the base
			-- once; whether the game chains inside its second step is UNVERIFIED (KeywordPopups 273 says only "a two step
			-- process"; poe2wiki refused an automated read, 16 Dec): the gained part now moves exactly as PoB moves the base)
			local dist = { [x] = 1 }
			for _, u in ipairs(types) do
				local share = u ~= x and conv[x][u] or 0
				if share > 0 then
					dist[u] = (dist[u] or 0) + share
					dist[x] = dist[x] - share
				end
			end
			if (dist[x] or 0) < 1 - 1e-9 then
				local names = { "DamageGainAs" .. x, "SkillDamageGainAs" .. x, "ElementalDamageGainAs" .. x,
					"NonChaosDamageGainAs" .. x, "SkillElementalDamageGainAs" .. x, "SkillNonChaosDamageGainAs" .. x }
				for _, d in ipairs(types) do
					names[#names + 1] = d .. "DamageGainAs" .. x
					names[#names + 1] = "Skill" .. d .. "DamageGainAs" .. x
				end
				local rows = { }
				for _, name in ipairs(names) do  -- (one name a call: ModStore:Tabulate reads at most 8)
					for _, row in ipairs(list:Tabulate("BASE", cfg, name)) do
						rows[#rows + 1] = row
					end
				end
				for _, row in ipairs(rows) do
					local mod = row.mod
					if (mod.source == own or mod.name:match("^Skill")) and mod.source ~= "LedgerSkillGainConversion"
							and row.value ~= 0 then
						local base = mod.name:sub(1, #mod.name - #x)
						list:NewMod(mod.name, "BASE", -row.value * (1 - (dist[x] or 0)), "LedgerSkillGainConversion",
							mod.flags, mod.keywordFlags, unpack(mod))
						for _, y in ipairs(types) do
							if y ~= x and (dist[y] or 0) > 0 then
								list:NewMod(base .. y, "BASE", row.value * dist[y], "LedgerSkillGainConversion",
									mod.flags, mod.keywordFlags, unpack(mod))
							end
						end
						added = added + 1
					end
				end
			end
		end
		return added
	end
	function bridge.installSkillGainConversion(calcs)
		if os.getenv("POE2_SKILL_GAIN_CONVERSION") == "0" or not calcs.offence or calcs.offence == wrappedGain or bridge.skillGainInstalled then
			return
		end
		local offence = calcs.offence
		wrappedGain = function(env, actor, activeSkill, ...)
			bridge.skillGainShift(activeSkill)
			return offence(env, actor, activeSkill, ...)
		end
		calcs.offence = wrappedGain
		bridge.skillGainInstalled = true  -- (TRAIN185: once per engine, installCrossbowShotCost's note)
	end
end

local function installDerived()
	-- (GEM51, the manager 27 Nov 10:42; an UNDERCOUNT) Catalysing Discharge, the skill Catalysing Elements grants
	-- (TriggeredCatalysingDischargePlayer), has in PoB one stat set and NO damage, so it scored 0. The game gives it three
	-- damage sets (GrantedEffectStatSets 1285-1287 TriggeredCatalysingDischarge{Fire,Lightning,Cold}Player, game
	-- 26650308): spell_minimum / maximum_base_{fire,lightning,cold}_damage, the resolved values per gem level below
	-- (GrantedEffectStatSetsPerLevel BaseResolvedValues; gem 20: Fire 209-313, Lightning 26-496, Cold 186-279), spell
	-- crit 6 / 9 / 11%. All three go on PoB's one set here; models.catalysing_discharge_model weights each element by its
	-- share of the Discharges (a MORE on that element's damage for this skill: one hit of the mix = the expected hit), sets
	-- the crit chance to the same weighted mean (SkillData CritChance), and always gives the rate (0 with no own ground),
	-- so PoB never counts it at its own speed. Kept inside this function (LuaJIT's 200-locals rule for the main chunk).
	do
		local table05 = {
		{ 7, 10, 1, 16, 6, 9 }, { 9, 13, 1, 21, 8, 12 }, { 12, 18, 2, 29, 11, 16 }, { 16, 23, 2, 37, 14, 21 },
		{ 20, 30, 2, 47, 18, 26 }, { 24, 37, 3, 58, 22, 33 }, { 30, 45, 4, 71, 27, 40 }, { 36, 53, 4, 85, 32, 48 },
		{ 42, 63, 5, 101, 38, 57 }, { 50, 75, 6, 118, 45, 67 }, { 58, 88, 7, 139, 52, 78 }, { 68, 102, 9, 162, 61, 91 },
		{ 79, 118, 10, 188, 70, 106 }, { 91, 137, 11, 217, 82, 122 }, { 105, 158, 13, 250, 94, 141 }, { 121, 182, 15, 288, 108, 162 },
		{ 139, 208, 17, 330, 124, 186 }, { 159, 239, 20, 378, 142, 213 }, { 182, 274, 23, 433, 163, 244 }, { 209, 313, 26, 496, 186, 279 },
		{ 239, 358, 30, 567, 213, 319 }, { 273, 409, 34, 647, 243, 365 }, { 311, 467, 39, 739, 278, 417 }, { 356, 533, 44, 844, 317, 476 },
		{ 406, 609, 51, 964, 363, 544 }, { 464, 696, 58, 1102, 414, 621 }, { 530, 795, 66, 1259, 473, 710 }, { 606, 909, 76, 1439, 541, 811 },
		{ 693, 1039, 87, 1645, 619, 928 }, { 793, 1189, 99, 1883, 708, 1062 }, { 908, 1361, 113, 2155, 810, 1215 }, { 1040, 1560, 130, 2470, 928, 1393 },
		{ 1192, 1789, 149, 2832, 1065, 1597 }, { 1368, 2053, 171, 3250, 1222, 1833 }, { 1572, 2358, 196, 3733, 1403, 2105 }, { 1807, 2711, 226, 4292, 1614, 2420 },
		{ 2080, 3120, 260, 4940, 1857, 2786 }, { 2397, 3595, 300, 5692, 2140, 3210 }, { 2764, 4146, 346, 6565, 2468, 3702 }, { 3192, 4788, 399, 7581, 2850, 4275 },
		}
		-- (PBEXPORT8; PBEXPORT7's find, AUDIT96; an UNDERCOUNT x1.3 at level 1, x1.43 at 20 over the overlay) 1.0's data
		-- (the overlay, game 27404403) holds the Discharge's damage in its own sets "Fire" / "Lightning" / "Cold" (statSets
		-- 2-4, the element's minimum / maximum stat first in each; gem 20: Fire 298-446, Lightning 37-707, Cold 250-375;
		-- 1.0.0 line 1203: "25% more damage at level 1 and greater damage growth"), set 1 none. table05 is 0.5's
		-- (26650308): where all three sets are there, their per-level values replace it, so set 1 carries 1.0's numbers.
		-- 1.0 also grants an Attack Discharge (TriggeredCatalysingDischargeAttackPlayer: the same values as
		-- main_hand_weapon_<element> damage, attack flags; set 1 none, so PoB read the "nothing" weapon, 0.67-1.91 a hit,
		-- POE2T29502): its set 1 gets its own sets' values the same way (no 0.5 fallback: 0.5 has no such skill).
		-- models.CATALYSING_KIND_10 picks which of the two fires.
		for _, spec in ipairs({
				{ id = "TriggeredCatalysingDischargePlayer", flag = "spell", fallback = table05,
					min = "spell_minimum_base_%s_damage", max = "spell_maximum_base_%s_damage" },
				{ id = "TriggeredCatalysingDischargeAttackPlayer", flag = "attack",
					min = "main_hand_weapon_minimum_%s_damage", max = "main_hand_weapon_maximum_%s_damage" } }) do
			local effect = data and data.skills and data.skills[spec.id]
			local set = effect and effect.statSets and effect.statSets[1]
			if set and not set.ledgerCatalysingDamage then
				local values = spec.fallback
				local own = { }
				for k, element in ipairs({ "fire", "lightning", "cold" }) do
					for _, other in ipairs(effect.statSets) do
						if other ~= set and other.levels and other.stats and other.stats[1] == spec.min:format(element) then
							own[k] = other
						end
					end
				end
				if own[1] and own[2] and own[3] then
					values = { }
					for level in pairs(set.levels or { }) do
						local row = { }
						for k = 1, 3 do
							local from = own[k].levels[level] or own[k].levels[#own[k].levels] or { }
							row[#row + 1] = tonumber(from[1]) or 0
							row[#row + 1] = tonumber(from[2]) or 0
						end
						values[level] = row
					end
					set.ledgerCatalysingFrom = "statSets"
				end
				if values then
					set.ledgerCatalysingDamage = true
					local first = #set.stats
					for _, element in ipairs({ "fire", "lightning", "cold" }) do
						set.stats[#set.stats + 1] = spec.min:format(element)
						set.stats[#set.stats + 1] = spec.max:format(element)
					end
					set.baseFlags = set.baseFlags or { }
					set.baseFlags[spec.flag] = true
					set.baseFlags.area = true
					for level, row in pairs(set.levels or { }) do
						local from = values[level] or values[#values]
						row.statInterpolation = row.statInterpolation or { }
						for i = 1, 6 do
							row[first + i] = from[i]
							row.statInterpolation[first + i] = 1
						end
					end
				end
			end
		end
	end
	installStatSetSlots()
	installLedgerBonded()
	bridge.installFoxIdolOwnBonded()  -- (COV75, R10: 1.0.0 line 1427)
	bridge.installOnslaughtHitFlagDrop()  -- (POBA3: chance-on-hit Onslaught left to onslaught_uptime)
	installLedgerShare()
	bridge.installLedgerWeaponBase()  -- (ITEMS24: a unique's anvil weapon row, base_variants.weapon_row_copies)
	installLedgerSkill()
	bridge.installWeaponParryOffHand()  -- (PBEXPORT9: the off-hand dagger's own Parry past PoB's shield check)
	bridge.installFixedAttackTime()  -- (MECHR65, A67-553: Perfect Draw, Supercharged Slam: their own attack time)
	bridge.installWeaponRows05()  -- (PBEXPORT9: PoB 0.5's own Runeforged Sturdy Crossbow row, overlay off)
	installSpiritVessel()
	bridge.installSocketCompanions()  -- (META1, R10: Demon Magus / Keeper of the Flame use their socketed skills)
	bridge.installWeaverTrapCost()  -- (META1, R10: Weaver's Trap's 70% of the socketed costs)
	bridge.installNotCompanions()  -- (MECHB118, 1.0.0 line 754: the Infernal Hound is no Companion)
	installSkyfallMinion()
	bridge.installWerewolfPack()  -- (MISSING2 U5: Alpha's Howl)
	bridge.installSkitteringStone()  -- (MISSING2 U13)
	installCannotChill()
	bridge.installShroudNoAilments()  -- (RECHECK7: Hotfix 4, TEMPORARY)
	installArcticArmourBurst()
	bridge.installLightningDotPerMinute()
	bridge.installOverwhelmingFinal()  -- (RECHECK3E: 1.0's _final ids, MECHBB3 line 77)
	installAreaDamageFlag()
	bridge.installSupportBuffDurations()  -- (MECHB76, A42-39: a support's buff seconds kept off every skill's duration)
	installCorpseExplosionHits()
	installAttackSetFlags()
	installBossSlow()
	bridge.installBitingGaleDeflect()  -- (MECHC103, R10: The Biting Gale's Deflect all Hits)
	bridge.installMinionTriggerNames()  -- (MECHR55 row 1: a minion skill named like a PoE1 trigger config)
	BRIDGE_R10.installExposureDefault()  -- (R10 POBA2D: 1.0.0 line 556, Exposure's default -30%)
	installNoCritReroll()
	BRIDGE_R10.installInevitableStep()  -- (GGG4, R10: 1.0.0 line 621, Inevitable Critical Hits' 50% step)
	installBaseChanceSwap()
	installExactDpsMore()  -- (GEM40: our DPS MORE lines exact, PoB's own rounded)
	installGrantedLevel()
	bridge.installRicochetTerrain()  -- (FIXUP4: Ricochet III's added projectiles are terrain-only chains)
	installNoReservation()  -- (MECHC52: the skill amulets' granted skills reserve nothing)
	BRIDGE_R10.installPurityCharge()  -- (R10 ITEMS1: 1.0's Purity / Impurity supports pay their Spirit)
	BRIDGE_R10.installBrutality10()  -- (PBEXPORT5: Brutality I / II's 1.0 lines over PoB's 0.5 data)
	installConcoctionsNotUnarmed()
	bridge.installFeral()  -- (R10 ITEMS6: the Feral keystone's martial melee weapons for Shapeshift skills)
	bridge.installOffHandKinds()  -- (MECHR67: shield skills on a Buckler, Duplicity without its off hand)
	bridge.installBeastDamage10()  -- (BEAST13, R10: 1.0.0 lines 875 / 1593-1595)
	-- (MECHC96; the manager's ruling 2, 5 Dec) Waistgate's "Life and Mana Flasks can be equipped in either slot" (stat
	-- life_and_mana_flasks_can_be_equipped_in_either_slot; PoB's ModCache leaves it unparsed): PoB's
	-- ItemsTab:IsItemValidForSlot (2677-2682) lets only a Life flask into Flask 1 and a Mana flask into Flask 2, so a build
	-- holding two Life (or two Mana) flasks loses one on load (ItemSlotControl:Populate empties an invalid slot) and
	-- validForSlot refuses it, while CalcPerform's mergeFlasks scores either base in either slot. While any equipped item
	-- carries the line, a Life or Mana flask is valid in either flask slot; without it PoB's own rule stands. Kept inside
	-- this function (200-locals rule).
	do
		local class = common and common.classes and common.classes["ItemsTab"]
		local valid = class and class.IsItemValidForSlot
		if valid and not class.ledgerEitherFlaskSlot then
			class.ledgerEitherFlaskSlot = true
			class.IsItemValidForSlot = function(self, item, slotName, itemSet, ...)
				if item and item.type == "Flask" and item.base and (item.base.subType == "Life" or item.base.subType == "Mana")
						and (slotName == "Flask 1" or slotName == "Flask 2") then
					for name, slot in pairs(itemSet or self.activeItemSet or { }) do
						local other = type(slot) == "table" and slot.selItemId and slot.selItemId > 0
							and not tostring(name):match("^Flask") and self.items[slot.selItemId]
						if other then
							for _, kind in ipairs({ "explicitModLines", "implicitModLines", "enchantModLines", "runeModLines" }) do
								for _, modLine in ipairs(other[kind] or { }) do
									if tostring(modLine.line or ""):lower():find("flasks can be equipped in either slot", 1, true) then
										return true
									end
								end
							end
						end
					end
				end
				return valid(self, item, slotName, itemSet, ...)
			end
		end
	end
	bridge.installArcaneArchery()  -- (FIXUP8: a Wand beside a Bow under the 1.0 keystone; the function's note)
	-- (R10 MECHBB4, 1.0.0 line 925) What a skill can do again under 1.0 that PoB's 0.5 data still forbids: Galvanic Rounds
	-- (PoB 0.5's Shockburst Rounds, ShockburstRoundsPlayer) "No longer has Cannot Shock": both its stat sets carry
	-- never_shock (SkillStatMap: flag CannotShock), so under 1.0 the skill's OWN CannotShock flags (source "Skill:<id>")
	-- are dropped from its mod list after PoB builds it; the build's other Cannot Shock lines (items, the tree) stay.
	-- Its 400% more chance to Shock: models.galvanic_rounds_1_0. Reads the 1.0 switch as setImpale does (REL1's
	-- rules10_on(); TRAIN 172: the fallback read of POE2_RULES itself dropped, A65-12 (b)).
	do  -- (inside installDerived: the bridge's main chunk is at Lua's 200-local limit)
		local REGAINED_10 = { ShockburstRoundsPlayer = { CannotShock = true } }
		local calcs = require("Modules.CalcBase")
		if not calcs.regainedAbilities10 and calcs.buildActiveSkillModList then
			calcs.regainedAbilities10 = true
			local buildModList = calcs.buildActiveSkillModList
			calcs.buildActiveSkillModList = function(env, activeSkill)
				buildModList(env, activeSkill)
				local effect = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
				local drop = effect and REGAINED_10[effect.id]
				if not drop or not activeSkill.skillModList then
					return
				end
				if not rules10_on() then
					return
				end
				local list, own = activeSkill.skillModList, "Skill:" .. effect.id
				for i = #list, 1, -1 do
					local mod = list[i]
					if drop[mod.name] and mod.type == "FLAG" and mod.source == own then
						table.remove(list, i)
					end
				end
			end
		end
	end
	-- (COV65, an UNDERCOUNT; NINJA1's Megalomaniac list) An item's "Allocates X" (an anoint, Megalomaniac) never granted a
	-- notable whose tree name has a stray space: PassiveSpec:ResolveGrantedPassiveNodes trims the line's name
	-- (normalisePassiveName) but looks it up in tree.notableMap, keyed on the untrimmed name (PassiveTree.lua 260). In
	-- PoB's 0_5 tree only Inherited Strength (node 46683, "Inherited Strength ") is such a notable (checked: every 0_5
	-- node name against its trim; the other seven are small passives no item allocates). Probe POE2T1581: "Allocates
	-- Paragon" granted Paragon, "Allocates Inherited Strength" (with or without the space) granted nothing. On a complete
	-- miss the name is matched again against each notableMap key trimmed. Kept inside this function (200-locals rule).
	do
		local class = common and common.classes and common.classes["PassiveSpec"]
		local resolve = class and class.ResolveGrantedPassiveNodes
		if resolve and not class.ledgerTrimmedNames then
			class.ledgerTrimmedNames = true
			class.ResolveGrantedPassiveNodes = function(self, passive)
				local out = resolve(self, passive)
				if #out == 0 and type(passive) == "string" then
					local want = passive:lower():gsub("^%s+", ""):gsub("%s+$", "")
					for key, node in pairs(self.tree.notableMap or { }) do
						if key ~= want and key:gsub("^%s+", ""):gsub("%s+$", "") == want then
							out[#out + 1] = self.nodes[node.id] or node
							break
						end
					end
				end
				return out
			end
		end
	end
	local calcs = require("Modules.CalcBase")
	bridge.installCrossbowShotCost(calcs)  -- (PBEXPORT3: over the 1.0 overlay only)
	bridge.installSkillGainConversion(calcs)  -- (SEEDFIX1: a skill's own gain, then the other sources' conversion)
	if calcs.perform == wrappedPerform or not calcs.perform then
		return
	end
	local perform = calcs.perform
	wrappedPerform = function(env, ...)
		setDerived(env)
		BRIDGE_R10.applyWildwood(env)  -- (R10 UNIQ10: Pragmatism's Wildwood Empowerment bonuses from this env's charms)
		setAugmentCounts(env)
		setNoCritReroll(env)
		setBaseChanceSwap(env)
		local function finish(...)
			setLowLifeCap(env, env and env.player and env.player.output)
			setEsBypassBelowHalf(env, env and env.player and env.player.output)
			setEverlastingSacrifice(env, env and env.player and env.player.output)
			bridge.setDamageShift(env)  -- (MECHD33: "taken as" read by its source type)
			setLifeRecharge(env)
			setManaRegenOnly(env)
			bridge.setNoHitDamage(env)  -- (R10 MECH148: as-though damage isn't a hit)
			bridge.setSpreadHits(env)  -- (MECHR65: the hits a use of a main Sandblast's disk)
			bridge.setLeechWindow(env)  -- (R10 ITEMS15: Feasting Blade, Leech restores Life only in Blood Harvest)
			bridge.setNoUseAilments(env)  -- (R10 MECH148: a main used 0 times a second inflicts no ailment)
			bridge.setUseShare(env)  -- (BUILDTEST5 bt29 / A67-141: the search's use cuts, for DERIVED.owndot)
			bridge.setItemRarity(env)  -- (REQ1: the item rarity floor's ItemRarityIncrease)
			-- (ITEMS14, A67-251: assumptions.reins_petrified) PoB's global Armour multiplier, what a Global Armour BASE is
			-- multiplied by (CalcDefence 1343 / 1357: its mods Armour, ArmourAndEvasion, Defences)
			if env and env.player and env.player.modDB and env.player.output then
				env.player.output.LedgerArmourMult = calcLib.mod(env.player.modDB, nil, "Armour", "ArmourAndEvasion", "Defences")
			end
			markShowAverage(env)
			setChillDamage(env)
			setImpale(env)
			-- (MECH76: the monster level PoB scored the enemy at, CalcSetup 875's env.enemyLevel: the config's Enemy Level,
			-- else the boss type's placeholder (82 for the Guardian / Pinnacle default), else min(85, character level);
			-- assumptions.enemy_level reads it instead of guessing)
			if env and env.player and env.player.output then
				env.player.output.LedgerEnemyLevel = env.enemyLevel
				-- (MECH76: whether the main skill hits with Unarmed Melee damage, for Crackling Palm's bolts,
				-- conditions.crackling_palm_rate: a Melee Attack with the Unarmed flag or no main-hand weapon)
				local main = env.player.mainSkill
				-- (MECH77: current PoB keeps the flags on the stat set, as activeSkills' "disabled" reads them; the
				-- top-level skillFlags alone read 0 for every skill, Killing Palm with Hollow Palm Technique included,
				-- probe POE2T3109)
				local flags = main and (main.skillFlags or (main.activeEffect and main.activeEffect.statSet or { }).skillFlags) or { }
				local unarmed = flags.unarmed or not (env.player.itemList and env.player.itemList["Weapon 1"])
				env.player.output.LedgerUnarmedMelee = (flags.attack and flags.melee and unarmed) and 1 or 0
				-- (PREVIEW5: the main skill's damage effectiveness at its gem level, the same expression CalcOffence's base
				-- hit damage uses (activeEffect.grantedEffectLevel.baseMultiplier, else skillData.baseMultiplier, else 1);
				-- the 1.0 giant sword's yardstick for a current-game Strike, builder/preview/supports.py; read only there)
				local level = main and main.activeEffect and main.activeEffect.grantedEffectLevel
				env.player.output.LedgerBaseMultiplier = main and ((level and level.baseMultiplier)
					or (main.skillData and main.skillData.baseMultiplier) or 1) or nil
			end
			setPointsOver(env)
			setCostShort(env)
			return ...
		end
		return finish(perform(env, ...))
	end
	calcs.perform = wrappedPerform
end

-- The output-derived inputs a what-if's own output gives (nil when there are none)
local function deriveFrom(output)
	local found
	for _, input in ipairs(derivedInputs) do
		local fn = DERIVED[input.fn]
		if fn then
			found = found or { }
			found[input.name] = fn(output, input.args or { })
		end
	end
	return found
end

-- A what-if's calculation with its own model inputs: `run` calculates with the build's values;
-- if the output moves an output-derived input (beyond rounding), once more with its own. Adds
-- LedgerAddedDPS (the sum of the ADDED_DPS sources: Melting Maelstrom's pulses, models.added_input's) to the picked
-- stats when a model reports one.
local function derivedCalc(run, fields)
	local output = run()
	local found = deriveFrom(output)
	if found then
		local moved = false
		for _, input in ipairs(derivedInputs) do
			local value = found[input.name]
			if value ~= nil and not ADDED_DPS[input.fn] then
				local was = derivedValues[input.name] or 0
				if math.abs(value - was) > math.max(0.5, 0.005 * math.abs(was)) then
					moved = true
				end
			end
		end
		if moved then
			local saved = derivedValues
			derivedValues = setmetatable(found, { __index = saved })
			local ok, second = pcall(run)
			derivedValues = saved
			if not ok then
				error(second, 0)
			end
			output = second
		end
	end
	local picked = pickStats(output, fields)
	picked.LedgerAddedDPS = nil  -- (SEARCH29: pickStats' own sum is the first output's; the what-if's is summed here, as before)
	for _, input in ipairs(derivedInputs) do
		if ADDED_DPS[input.fn] then  -- (MECHB20: every added source summed, not only Melting Maelstrom's pulses)
			picked.LedgerAddedDPS = (picked.LedgerAddedDPS or 0)
				+ (found and found[input.name] or derivedValues[input.name] or 0) / 100
		end
	end
	return picked
end

-- `fast`: the caller passes PoB's fast options (gemDeltas), which reuse the base pass's stored results (PERF192:
-- BRIDGE_MISC_PASS's note; the others' function needs no base pass).
local function calculator(fast)
	installRadiusModel()
	installDerived()
	local calcFunc, calcBase = build.calcsTab:GetMiscCalculator(fast and true or "plain")
	return calcFunc, calcBase
end

-- Full recalculation through PoB's normal path, as after any edit in the GUI
-- (PARSE2) An error in PoB's rebuild is caught by Launch.lua 113 (launch:OnFrame's PCall) into promptMsg, and
-- calcsTab.mainOutput keeps the last good build's numbers: every call read them as if this change had been made.
-- Now it is raised, and promptMsg cleared, so the engine isn't left holding it (ShowErrMsg sets it only while it is
-- nil, so one kept error also hid every later one, and loadXml refused every later build on it). Every PoB
-- ShowPrompt / ShowErrMsg is an error (checked: grep of vendor src, Launch.lua 75-95 / 113, the CalcsTab /
-- ConfigTab / PartyTab / PassiveSpec parse errors; Export/ isn't loaded).
-- (PARSE2, AUDIT93 A67-300) BRIDGE_STALE: the reason of a failed recalculation no recalculation has succeeded since.
-- A failed change other than an equip stays in PoB, and every call that doesn't recalculate (stats, outputAll, ...)
-- would read the last good build's numbers for the changed one. While it is set, bridge_dispatch first tries one
-- recalculation (a passing failure clears it) and refuses the answer of any call that ends with it still set (a
-- data-only method excepted: BRIDGE_STALE_FREE), with the same "PoB's recalculation failed" error, which the search
-- scores as that candidate failing (state.Build._recalc_failed). A successful recalculation, load or new build clears it.
BRIDGE_STALE = nil
local function recalc()
	installRadiusModel()
	installDerived()
	__mainObject__.promptMsg = nil
	build.buildFlag = true
	runCallback("OnFrame")
	local prompt = __mainObject__.promptMsg
	if prompt then
		__mainObject__.promptMsg = nil
		BRIDGE_STALE = tostring(prompt)
		error("PoB's recalculation failed (its numbers stayed the last good ones): " .. tostring(prompt))
	end
	BRIDGE_STALE = nil
end

-- rules10_on() as the engine sees it (tests: the Lua switch agrees with builder/rules10.py on()).
function bridge.rules10(args)
	return { on = rules10_on(args and args.value) }
end

-- (FIXUP2 row 3, BUILDTEST11 F41) a name to SHOW for a skill whose game data has none: the 1.0 files leave some hidden
-- helper skills unnamed (name = "": Gloomform's ShadowIllusionSpawnPlayer, LingeringIllusionSpawnPlayer,
-- TriggeredOverchannelPlayer, TriggeredChargedMarkPlayer, ExplodeShadowIllusionPlayer, ExplodeVoidIllusionPlayer and
-- three spectre skills; the game's ActiveSkills table has no row for them either), so the result showed a main skill ''
-- and a Full DPS row ''. PoB's own fallback (SkillsTab.lua: the first stat set's label), else the effect id spelled out
-- ("Shadow Illusion Spawn"). Only for SHOWING: PoB's names stay as they are, since readers find these parts by their
-- empty name (assumptions.voltaic_beams) and key entries by PoB's names.
function bridge.skillLabel(activeSkill)
	local effect = activeSkill and activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
	if not effect then
		return nil
	end
	local name = effect.name
	if name and name ~= "" then
		return name
	end
	local label = effect.statSets and effect.statSets[1] and effect.statSets[1].label
	if label and label ~= "" then
		return label
	end
	local id = tostring(effect.id or ""):gsub("Player$", "")
	return (id:gsub("(%l)(%u)", "%1 %2"))
end

function bridge.summary()
	local used, ascUsed = countAllocated()
	local env = build.calcsTab.mainEnv
	return {
		className = build.spec.curClassName,
		ascendClassName = build.spec.curAscendClassName,
		level = build.characterLevel,
		treeVersion = build.spec.treeVersion,
		mainSkill = mainSkillName(),
		mainSkillLabel = bridge.skillLabel(env and env.player and env.player.mainSkill),  -- (FIXUP2: F41)
		allocated = used,
		ascendancyAllocated = ascUsed,
		outputRevision = build.outputRevision,
	}
end

-- PoB's skill cache (GlobalCache) is keyed by skill name and slot and isn't wiped when a build
-- is loaded, so the next build's first calculation could read another build's cached skill (a
-- weapon-set-2 Ice Shot's Mana cost, seen in gate 5). Every new or loaded build starts clean.
function bridge.newBuild()
	wipeGlobalCache()
	bridge.offhandStash = { }  -- (FIXUP4, AUDIT99 A67-384: a set-aside off hand is the old build's item)
	bridge.squireGear, bridge.squireGearSlots = nil, nil  -- (ITEMS22: no Squire gear carried into another build)
	newBuild()
	BRIDGE_STALE = nil  -- (PARSE2, A67-300: a new build isn't the failed one)
	return bridge.summary()
end

-- Traveller's Wisdom choices aren't in PoB's format (it saves Strength, Dexterity or
-- Intelligence per attribute node), so the export adds them as an element PoB ignores
local function applyTravellerChoices(choices)
	local spec = build.spec
	for id, attribute in pairs(choices) do
		local node = spec.nodes[id]
		if node and node.alloc and node.isAttribute then
			spec.hashOverrides[id] = attributeNode(spec, id, attribute)
		end
	end
	spec:BuildAllDependsAndPaths()
end

function bridge.loadXml(args)
	wipeGlobalCache()
	bridge.offhandStash = { }  -- (FIXUP4, AUDIT99 A67-384: PoB's item ids restart, so the old item's id is another item)
	bridge.squireGear, bridge.squireGearSlots = nil, nil  -- (ITEMS22: PoB's XML holds no Squire gear; Build re-applies it)
	installDerived()  -- (the load calculates: a fresh engine's first load gets the derived outputs too, PassivePointsOver among them)
	__mainObject__.promptMsg = nil  -- (PARSE2: an earlier call's kept error isn't this build's: recalc's note)
	-- (SEEDFIX1 GAP 2, an UNDERCOUNT on paste) current PoB saves a choose-one ascendancy pick as
	-- <Overrides><VariantOverride effectId="<option>" nodeId="<parent>"/>, with only the parent in the Spec's nodes; the
	-- pinned PoB reads only AttributeOverride (PassiveSpec.lua Load, "Unexpected element found in Overrides"), so the pick
	-- was dropped (THE USER's Threads of Chaos -> Weaving Cold). Here the option goes into that Spec's nodes beside its
	-- allocated parent, as the search's own picks are saved (tree.py ascendancy_choices), so the pinned PoB allocates it.
	local xmlText = args.xml:gsub("(<Spec%s[^>]*>)(.-)(</Spec>)", function(head, body, tail)
		local list = head:match('%snodes="([^"]*)"')
		if not list then
			return nil
		end
		local have, added = { }, { }
		for id in list:gmatch("%d+") do
			have[id] = true
		end
		for attrs in body:gmatch("<VariantOverride%s([^>]*)>") do
			local effect, parent = attrs:match('effectId="(%d+)"'), attrs:match('nodeId="(%d+)"')
			if effect and parent and have[parent] and not have[effect] then
				have[effect] = true
				added[#added + 1] = effect
			end
		end
		if #added == 0 then
			return nil
		end
		local joined = list .. (list ~= "" and "," or "") .. table.concat(added, ",")
		return head:gsub('(%snodes=")[^"]*"', function(open) return open .. joined .. '"' end, 1) .. body .. tail
	end)
	loadBuildFromXML(xmlText, args.name or "build")
	-- (PARSE2) An imported build's item whose base PoB's loaded data doesn't hold (a 1.0 base on the 0.5 data, a
	-- misspelt base): PoB's load keeps an item only if it has a base (ItemsTab.lua 1276 'if item.base then'), so the
	-- item was dropped SILENTLY and its slot points at an item id PoB doesn't hold (probe POE2T24325: no freeze here,
	-- an unsaid undercount). skippedItems names each such slot, with the dropped item's base line from the XML. The
	-- slots are read from the XML's own <Slot name itemId> elements (PoB's loaded slots no longer point at it: POE2T24326)
	local skipped, seen = { }, { }
	for attrs in args.xml:gmatch("<Slot%s([^>]*)>") do
		local slotName, id = attrs:match('name="([^"]*)"'), tonumber(attrs:match('itemId="(%d+)"')) or 0
		if slotName and id > 0 and not build.itemsTab.items[id] and not seen[slotName .. "#" .. id] then
			seen[slotName .. "#" .. id] = true
			local text = args.xml:match('<Item[^>]-id="' .. id .. '"[^>]*>(.-)</Item>')
			local why = "PoB dropped item " .. id
			if text then
				local raw = (text:gsub("&lt;", "<"):gsub("&gt;", ">"):gsub("&quot;", '"'):gsub("&amp;", "&"))
				local ok, err = pcall(makeItem, raw, "loadXml " .. slotName)
				why = ok and why or tostring(err)
			end
			skipped[#skipped + 1] = { slot = slotName, why = why }
		end
	end
	table.sort(skipped, function(a, b) return a.slot < b.slot end)
	if __mainObject__.promptMsg then
		error("PoB rejected the build: " .. tostring(__mainObject__.promptMsg))
	end
	BRIDGE_STALE = nil  -- (PARSE2, A67-300: the loaded build calculated)
	local saved = args.xml:match('<BuilderTraveller choices="([^"]*)"')
	if saved and saved ~= "" then
		local choices = { }
		for id, attribute in saved:gmatch("(%d+):(%d+)") do
			choices[tonumber(id)] = tonumber(attribute)
		end
		applyTravellerChoices(choices)
		recalc()
	elseif radiusIncrease(nil) > 0 then
		recalc()  -- the load calculated before the radius model was back in place
	end
	local summary = bridge.summary()
	if #skipped > 0 then
		summary.skippedItems = skipped
	end
	return summary
end

function bridge.exportXml()
	local xml = build:SaveDB("code")
	local choices = { }
	for id, override in pairs(build.spec.hashOverrides) do
		if override.travellerChoice and build.spec.allocNodes[id] then
			choices[#choices + 1] = id .. ":" .. override.travellerChoice
		end
	end
	if #choices > 0 then
		table.sort(choices)
		xml = xml:gsub("</PathOfBuilding2>%s*$", '<BuilderTraveller choices="' .. table.concat(choices, ",")
			.. '"/>\n</PathOfBuilding2>')
	end
	-- (SEEDFIX1 GAP 2) each Spec's choose-one picks also as current PoB saves them, <VariantOverride effectId="<option>"
	-- nodeId="<parent>"/> in its <Overrides>, so THE USER's PoB reads them; the option stays in nodes too (the pinned PoB's
	-- form, which loadXml reads; current PoB's ImportFromNodeList puts an id its tree doesn't hold aside, unallocated)
	local specs = build.treeTab and build.treeTab.specList or { build.spec }
	local index = 0
	xml = xml:gsub("(<Spec%s[^>]*>)(.-)(</Spec>)", function(head, body, tail)
		index = index + 1
		local spec = specs[index]
		local picks = { }
		for id, node in pairs(spec and spec.allocNodes or { }) do
			if node.isMultipleChoiceOption then
				for _, parent in ipairs(node.linked or { }) do
					if parent.isMultipleChoice and parent.alloc and parent ~= node then
						picks[#picks + 1] = { effect = id, parent = parent.id }
						break
					end
				end
			end
		end
		if #picks == 0 then
			return nil
		end
		table.sort(picks, function(a, b) return a.parent < b.parent end)
		local elems = { }
		for _, pick in ipairs(picks) do
			if not body:find('<VariantOverride[^>]-nodeId="' .. pick.parent .. '"') then
				elems[#elems + 1] = '<VariantOverride effectId="' .. pick.effect .. '" nodeId="' .. pick.parent .. '"/>'
			end
		end
		if #elems == 0 then
			return nil
		end
		local text = table.concat(elems, "\n")
		local newBody, n = body:gsub("<Overrides>", function() return "<Overrides>\n" .. text end, 1)
		if n == 0 then
			newBody, n = body:gsub("<Overrides%s*/>", function() return "<Overrides>\n" .. text .. "\n</Overrides>" end, 1)
		end
		if n == 0 then
			newBody = body .. "<Overrides>\n" .. text .. "\n</Overrides>\n"
		end
		return head .. newBody .. tail
	end)
	return { xml = xml }
end

-- Stats from the GUI's main output (what the sidebar and saved PlayerStats show)
function bridge.stats(args)
	return pickStats(build.calcsTab.mainOutput, args.fields)
end

-- (MECHC92; RESEARCH90 R90-2) Rage as PoB scores it, for models.rage_fraction: PoB floors Rage where it reads it
-- (CalcPerform 789: RageEffect = floor(Rage x Rage effect), the inherent "1% more Attack damage per Rage"; ModStore 530:
-- a Multiplier tag's floor(base / div + 0.0001)), so a build holding 39.97 Rage on average gets 39 tiers. Returned:
-- the Rage PoB holds (output.Rage, unfloored: the config's average, capped), its Rage effect multiplier and floored
-- RageEffect, whether a line of the build OVERRIDES RageEffect ("No Rage effect"), and each of the player's own
-- modifiers (sources other than "Assumption") with a number value and exactly one Rage tag (Multiplier or
-- MultiplierThreshold on Rage / RageEffect / RageStack; no limit, no actor): its name, type, value, flags, keyword
-- flags, the tag's kind / var / div / threshold, its other tags (to copy) and source. found = false without a calc.
function bridge.rageFloor()
	local env = build.calcsTab and build.calcsTab.mainEnv
	if not (env and env.player and env.player.output and env.player.modDB) then
		return { found = false }
	end
	local modDB, output = env.player.modDB, env.player.output
	local out = { found = true, rage = jsonNumber(output.Rage or 0), effect = jsonNumber(output.RageEffect or 0),
		maximum = jsonNumber(output.MaximumRage or 0), mult = jsonNumber(calcLib.mod(modDB, nil, "RageEffect")),
		override = false, spell = modDB:Flag(nil, "Condition:RageSpellDamage") and true or false, lines = { } }
	for name, list in pairs(modDB.mods or { }) do
		for _, mod in ipairs(list) do
			local source = tostring(mod.source or "")
			if source:sub(1, 10) ~= "Assumption" then
				if name == "RageEffect" and mod.type == "OVERRIDE" then
					out.override = true
				end
				if type(mod.value) == "number" then
					local rageTag, others, ok = nil, { }, true
					for _, tag in ipairs(mod) do
						if type(tag) == "table" and (tag.type == "Multiplier" or tag.type == "MultiplierThreshold")
							and (tag.var == "Rage" or tag.var == "RageEffect" or tag.var == "RageStack") and not tag.varList then
							if rageTag or tag.limit or tag.limitVar or tag.actor or tag.divVar then
								ok = false
							end
							rageTag = tag
						elseif type(tag) == "table" then
							others[#others + 1] = copyTable(tag)
						else
							ok = false
						end
					end
					if rageTag and ok then
						out.lines[#out.lines + 1] = { name = name, type = mod.type, value = jsonNumber(mod.value),
							flags = mod.flags or 0, keywordFlags = mod.keywordFlags or 0, kind = rageTag.type,
							var = rageTag.var, div = rageTag.div and jsonNumber(rageTag.div) or nil,
							threshold = rageTag.threshold and jsonNumber(rageTag.threshold) or nil,
							tags = others, source = source }
					end
				end
			end
		end
	end
	return out
end

-- (PARSE4: builder/search/floored_counts.model_fractions) For each Multiplier variable in args.vars: the count PoB's
-- tags read (unfloored: GetMultiplier on the actor the tag names) and every numeric line read per that count, from the
-- player's modDB, each player skill's own skillModList (lines that reach the player as buffs, GlobalEffect-tagged, are
-- read from the modDB), and the minion's modDB / skills (minion = true). PoB floors the count (ModStore.lua 530), so a
-- line's fraction is dropped; the Python side adds it back as a "Twin" (that kind's own lines, tag FlooredFraction,
-- are left out here). A line whose tag has a div / divVar / varList is listed with step = true (not linear).
function bridge.multiplierLines(args)
	local env = build.calcsTab and build.calcsTab.mainEnv
	if not (env and env.player and env.player.modDB) then
		return { found = false }
	end
	local want = { }
	for _, var in ipairs(args.vars or { }) do
		want[var] = true
	end
	local out = { found = true, lines = { }, counts = { } }
	local function scan(db, owner, skillName, minion, group)
		for name, list in pairs(db.mods or { }) do
			for _, mod in ipairs(list) do
				local source = tostring(mod.source or "")
				if type(mod.value) == "number" and source ~= "Assumption:FlooredFraction" then
					local hit, others, global = nil, { }, false
					for _, tag in ipairs(mod) do
						if type(tag) == "table" and tag.type == "Multiplier" and tag.var and want[tag.var] then
							hit = tag
						elseif type(tag) == "table" and tag.type == "GlobalEffect" then
							global = true
						elseif type(tag) == "table" then
							others[#others + 1] = copyTable(tag)
						end
					end
					if hit and not (skillName and global) then
						local target = (hit.actor == "parent" and env.player.modDB) or owner
						local count = target:GetMultiplier(hit.var, nil)
						local limit = hit.limit or (hit.limitVar and target:GetMultiplier(hit.limitVar, nil)) or nil
						out.counts[hit.var] = jsonNumber(count)
						out.lines[#out.lines + 1] = { name = name, type = mod.type, value = jsonNumber(mod.value),
							flags = mod.flags or 0, keywordFlags = mod.keywordFlags or 0, var = hit.var,
							count = jsonNumber(count), limit = limit and jsonNumber(limit) or nil,
							step = (hit.div or hit.divVar or hit.varList or hit.limitTotal or hit.limitNegTotal
								or hit.base) and true or false, skill = skillName, minion = minion or nil, group = group,
							tags = others, source = source }
					end
				end
			end
		end
	end
	scan(env.player.modDB, env.player.modDB, nil, false)
	-- (PARSE5, AUDIT97 A67-330) a skill copy's line goes back to that copy alone: its socket group's index (the
	-- BridgeGroup<index> condition installGroupAssumptions sets on each copy), and how many copies share the name
	out.named = { }
	for _, activeSkill in ipairs(env.player.activeSkillList or { }) do
		local effect = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
		if effect and effect.name then
			out.named[effect.name] = (out.named[effect.name] or 0) + 1
		end
		if activeSkill.skillModList then
			local index
			for i, candidate in ipairs((build.skillsTab and build.skillsTab.socketGroupList) or { }) do
				if candidate == activeSkill.socketGroup then
					index = i
					break
				end
			end
			scan(activeSkill.skillModList, env.player.modDB, effect and effect.name, false, index)
		end
	end
	if env.minion and env.minion.modDB then
		scan(env.minion.modDB, env.minion.modDB, nil, true)
		for _, activeSkill in ipairs(env.minion.activeSkillList or { }) do
			if activeSkill.skillModList then
				scan(activeSkill.skillModList, env.minion.modDB, activeSkill.activeEffect
					and activeSkill.activeEffect.grantedEffect and activeSkill.activeEffect.grantedEffect.name, true)
			end
		end
	end
	return out
end

-- (MECH104; COV54's probe POE2T8010) Whether PoB's own Aggravated / Moving bonus is on in the scored build (its
-- AilmentMagnitude MORE 100, CalcSetup 1000: the enemy Moving or BleedAggravated, from the config boxes or a
-- "Bleeding you inflict ... is Aggravated" line whose condition holds), and whether the build's Bleed can take no such
-- extra at all (NoExtraBleedDamageToMovingEnemy). A model's "more Magnitude of Bleeding" line would multiply that bonus.
function bridge.bleedExtra()
	local env = build.calcsTab and build.calcsTab.mainEnv
	if not (env and env.enemy and env.player) then
		return { aggravated = false, blocked = false }
	end
	local enemy = env.enemy.modDB
	return { aggravated = (enemy:GetCondition("Moving") or enemy:GetCondition("BleedAggravated")) and true or false,
		blocked = env.player.modDB:GetCondition("NoExtraBleedDamageToMovingEnemy") and true or false }
end

-- (MECH105, R55-1) Heart of Ice's Chill, which PoB doesn't score: its stat set has no hit flag, so the group's Cold hit is 0
-- (probe POE2T6527). Its text: "Chills enemies in your Presence as though dealing {0} to {1} Cold damage", on the ordinary
-- spell base-damage stats. Returned: its base at the level PoB gave it, the build's increased / more Spell and Cold damage
-- (a Spell config, without the Hit flag: "as though dealing" isn't a hit, so "with Hits" lines aren't taken, the lower
-- reading), its Chill Magnitude (CalcOffence 5687-5689's sum, with the gem's quality) and the boss's Cold resistance
-- (calcResistForType's sum, 695-698; no penetration), for conditions.heart_of_ice. found = false without the skill.
function bridge.heartOfIce()
	local env = build.calcsTab and build.calcsTab.mainEnv
	if not (env and env.player) then
		return { found = false }
	end
	for _, skill in ipairs(env.player.activeSkillList or { }) do
		local effect = skill.activeEffect
		if effect and effect.grantedEffect and effect.grantedEffect.id == "HeartOfIcePlayer" then
			local cfg = copyTable(skill.skillCfg or { }, true)
			cfg.flags = bit.bor(cfg.flags or 0, ModFlag.Spell)
			local mods, enemy = skill.skillModList, env.enemyDB
			local base = skill.skillData or { }
			local resist = enemy:Override(nil, "ColdResist") or (enemy:Sum("BASE", nil, "ColdResist", "ElementalResist")
				* math.max(calcLib.mod(enemy, nil, "ColdResist", "ElementalResist"), 0))
			return { found = true, level = effect.level, min = jsonNumber(base.ColdMin or 0), max = jsonNumber(base.ColdMax or 0),
				inc = jsonNumber(mods:Sum("INC", cfg, "Damage", "ColdDamage", "ElementalDamage")),
				more = jsonNumber(mods:More(cfg, "Damage", "ColdDamage", "ElementalDamage")),
				chillInc = jsonNumber(mods:Sum("INC", cfg, "EnemyChillMagnitude", "AilmentMagnitude")),
				chillMore = jsonNumber(mods:More(cfg, "EnemyChillMagnitude")),
				-- (MECH137, RESEARCH92 R92-6) its skill_chill_magnitude_is_aura_magnitude flag: "increased Aura
				-- Magnitudes" (PoB AuraEffect) scale the Chill too; PoB maps the flag to nothing
				auraInc = jsonNumber(mods:Sum("INC", cfg, "AuraEffect")),
				auraMore = jsonNumber(mods:More(cfg, "AuraEffect")),
				resist = jsonNumber(math.max(math.min(resist, data.misc.EnemyMaxResist), data.misc.ResistFloor)) }
		end
	end
	return { found = false }
end

-- (COVU6) The main skill's summed "increased Damage" as PoB applies it to its hit, split by damage type (Damage +
-- <Type>Damage + ElementalDamage for the elements), for models.cone_hazard_scale: a Hazard Damage line PoB never gives a
-- skill without the Hazard type (Permafrost Bolts, whose Cone set is_hazard) joins that sum on the cone part only.
function bridge.mainDamageInc()
	local env = build.calcsTab and build.calcsTab.mainEnv
	local skill = env and env.player and env.player.mainSkill
	if not (skill and skill.skillModList) then
		return { found = false }
	end
	local list, cfg = skill.skillModList, skill.skillCfg
	return { found = true,
		physical = jsonNumber(list:Sum("INC", cfg, "Damage", "PhysicalDamage")),
		cold = jsonNumber(list:Sum("INC", cfg, "Damage", "ColdDamage", "ElementalDamage")),
		fire = jsonNumber(list:Sum("INC", cfg, "Damage", "FireDamage", "ElementalDamage")),
		lightning = jsonNumber(list:Sum("INC", cfg, "Damage", "LightningDamage", "ElementalDamage")),
		-- (MECHR38) Chaos: Veil Beyond Death's Echo, converted to Chaos, takes Chaos + generic increases (RESEARCH127 E7)
		chaos = jsonNumber(list:Sum("INC", cfg, "Damage", "ChaosDamage")) }
end

-- (POBA1, pobaudit1.attack_speed_cost_model) The main skill's modifiers to attack speed (its skillModList's "Speed" INC
-- sum and MORE product; the gem's own attackSpeedMultiplier is applied apart, to AttackRate, CalcOffence 2874) and
-- whether it carries attack_speed_modifiers_apply_to_over_time_cost (SkillStatMap 438: flag AttackSpeedScalesCost,
-- which no PoB calculation reads). Sources starting "Assumption" (our hand mods: time lost walking, stunned and so on,
-- carried as Speed MORE) are left out: they are not modifiers to attack speed (probe POE2T18006: bare Snipe read x0.72
-- from them).
function bridge.poba1AttackSpeedMods()
	local env = build.calcsTab and build.calcsTab.mainEnv
	local skill = env and env.player and env.player.mainSkill
	if not (skill and skill.skillModList) then
		return { found = false }
	end
	local list, cfg = skill.skillModList, skill.skillCfg
	local inc, more = 0, 1
	for _, kind in ipairs({ "INC", "MORE" }) do
		for _, row in ipairs(list:Tabulate(kind, cfg, "Speed")) do
			local source = row.mod and row.mod.source
			if type(row.value) == "number" and not (type(source) == "string" and source:sub(1, 10) == "Assumption") then
				if kind == "INC" then
					inc = inc + row.value
				else
					more = more * (1 + row.value / 100)
				end
			end
		end
	end
	return { found = true, scales = list:Flag(cfg, "AttackSpeedScalesCost") and true or false,
		inc = jsonNumber(inc), more = jsonNumber(more) }
end

-- (POBA1 #223) The boss's Exposure as PoB's perform left it (bridge-side read for pobaudit1's Exposure checks): per element,
-- every <Element>Exposure BASE entry on the enemy (value, source), its <Element>Resist BASE entries and their total.
function bridge.poba1EnemyExposure()
	local env = build.calcsTab and build.calcsTab.mainEnv
	if not (env and env.enemyDB) then
		return { found = false }
	end
	local out = { found = true }
	for _, element in ipairs({ "Fire", "Cold", "Lightning" }) do
		local list = { }
		for _, entry in ipairs(env.enemyDB:Tabulate("BASE", nil, element .. "Exposure")) do
			list[#list + 1] = { value = jsonNumber(entry.value), source = tostring(entry.mod.source) }
		end
		local resists = { }  -- (each <Element>Resist BASE entry: PoB's applied Exposure is one, with its source's name)
		for _, entry in ipairs(env.enemyDB:Tabulate("BASE", nil, element .. "Resist")) do
			resists[#resists + 1] = { value = jsonNumber(entry.value), source = tostring(entry.mod.source) }
		end
		out[element] = { exposure = list, resists = resists,
			resist = jsonNumber(env.enemyDB:Sum("BASE", nil, element .. "Resist")),
			has = env.enemyDB:Flag(nil, "Condition:Has" .. element .. "Exposure") and true or false }
	end
	return out
end

-- (MECH116, POBR1) The boss's Fire / Cold / Lightning resistances as PoB's calcResistForType reads them for a damage over
-- time (CalcOffence 686-699: enemyDB's sums, the curses' and exposures' changes in, the config's max; no penetration),
-- for models.presence_lowest_ignite: "Enemies in your Presence Resist Elemental Damage based on their Lowest Resistance",
-- which PoB applies to hits only (probe POE2T6763). With an "EnemyXResistEqualToYours" line: found = false.
function bridge.enemyResists()
	local env = build.calcsTab and build.calcsTab.mainEnv
	if not (env and env.enemyDB and env.modDB) then
		return { found = false }
	end
	local enemy, out = env.enemyDB, { found = true }
	for _, element in ipairs({ "Fire", "Cold", "Lightning" }) do
		if env.modDB:Flag(nil, "Enemy" .. element .. "ResistEqualToYours") then
			return { found = false }
		end
		local maxResist = enemy:Flag(nil, "DoNotChangeMaxResFromConfig") and data.misc.EnemyMaxResist
			or math.min(math.max(env.configInput["enemy" .. element .. "Resist"] or data.misc.EnemyMaxResist,
				data.misc.EnemyMaxResist), data.misc.MaxResistCap)
		local resist = enemy:Override(nil, element .. "Resist") or (enemy:Sum("BASE", nil, element .. "Resist", "ElementalResist")
			* math.max(calcLib.mod(enemy, nil, element .. "Resist", "ElementalResist"), 0))
		out[element] = jsonNumber(math.max(math.min(resist, maxResist), data.misc.ResistFloor))
	end
	return out
end

-- (POBAFIX3; POBA4C ranks 788-791, RESEARCH105 R105-4) PoB's ArmourDefense is ONE MAX over every "Defend with N% of
-- Armour" line and Mutable Star's "Defend against Hits as though you had N% more Armour per N% current Energy Shield"
-- (ModParser 3337: ArmourDefense MAX under the CurrentEnergyShield multiplier; CalcDefence 1467 modDB:Max). For
-- models.mutable_star_armour, read apart as PoB evaluates them now (conditions and the multiplier in): { others = the
-- largest of the rest, star = the Mutable Star part }. Our own correction (source "Assumption:MutableStarArmour") is
-- left out.
function bridge.armourDefenseParts()
	local env = build.calcsTab and build.calcsTab.mainEnv
	if not (env and env.modDB) then
		return { found = false }
	end
	local out = { found = true, others = 0, star = 0 }
	for _, row in ipairs(env.modDB:Tabulate("MAX", nil, "ArmourDefense")) do
		local mod = row.mod or { }
		if not tostring(mod.source or ""):find("MutableStarArmour", 1, true) then
			local isStar = false
			for _, tag in ipairs(mod) do
				if type(tag) == "table" and tag.type == "Multiplier" and tag.var == "CurrentEnergyShield" then
					isStar = true
				end
			end
			if isStar then
				out.star = math.max(out.star, row.value or 0)
			else
				out.others = math.max(out.others, row.value or 0)
			end
		end
	end
	return out
end

-- (POBAFIX3; POBA4C rank 804, RESEARCH105 R105-6) Doryani's Prototype's "Enemies in your Presence have Lightning
-- Resistance equal to yours" (PoB: Enemy<X>ResistEqualToYours under Condition EnemyInPresence): PoB's calcResistForType
-- (CalcOffence 686-697) takes your resistance as an OVERRIDE, so the boss's curses and Exposure don't lower it (R105-6's
-- best judgment too). For models.equal_resist_rows' other reading: per element under the flag, { yours = your
-- resistance, debuff = the sum of the enemy's negative BASE <X>Resist / ElementalResist mods (curses, Exposure) }.
function bridge.equalResistParts()
	local env = build.calcsTab and build.calcsTab.mainEnv
	if not (env and env.modDB and env.enemyDB and env.player) then
		return { found = false }
	end
	local out = { found = true, elements = setmetatable({ }, { __jsontype = "object" }) }
	for _, element in ipairs({ "Fire", "Cold", "Lightning" }) do
		if env.modDB:Flag(nil, "Enemy" .. element .. "ResistEqualToYours") then
			local debuff = 0
			for _, row in ipairs(env.enemyDB:Tabulate("BASE", nil, element .. "Resist", "ElementalResist")) do
				if (row.value or 0) < 0 then
					debuff = debuff + row.value
				end
			end
			out.elements[element] = { yours = jsonNumber(env.player.output[element .. "Resist"] or 0),
				debuff = jsonNumber(debuff), floor = jsonNumber(data.misc.ResistFloor) }
		end
	end
	return out
end

-- (MECHB118, RESEARCH101 R101-56, 1.0.0 line 1063) The boss's damage-taken multipliers for an UNSCALABLE source
-- (Plague Bearer's nova and its Poison): "unscalable" blocks the attacker's modifiers only, so the boss's own
-- damage-taken mods still apply. args.kinds = { key = { names = { mod names }, flags = { ModFlag names },
-- keywords = { KeywordFlag names } } }: each key's (1 + INC / 100) x MORE over the enemy's mods of those names, with a
-- cfg carrying only those flags (no skill of yours: none of your modifiers reach it).
function bridge.enemyTaken(args)
	local env = build.calcsTab and build.calcsTab.mainEnv
	if not (env and env.enemyDB) then
		return { found = false }
	end
	local enemy, out = env.enemyDB, { found = true }
	for key, kind in pairs(args.kinds or { }) do
		local flags, keywords = 0, 0
		for _, name in ipairs(kind.flags or { }) do
			flags = bit.bor(flags, ModFlag[name] or 0)
		end
		for _, name in ipairs(kind.keywords or { }) do
			keywords = bit.bor(keywords, KeywordFlag[name] or 0)
		end
		local cfg = { flags = flags, keywordFlags = keywords }
		local names = kind.names or { }
		out[key] = jsonNumber((1 + enemy:Sum("INC", cfg, unpack(names)) / 100) * enemy:More(cfg, unpack(names)))
	end
	return out
end

function bridge.recalc(args)
	local start = os.clock()
	recalc()
	return { seconds = os.clock() - start, stats = pickStats(build.calcsTab.mainOutput, args.fields) }
end

-- Unallocated nodes reachable from the current tree, with their paths. With `ascendancy`, lists
-- the selected ascendancy's nodes instead of the main tree's; `sockets = "only"` lists jewel
-- sockets (which have no stats of their own) instead. `maxDistanceByType` overrides the
-- distance limit per node type (e.g. reach further for notables than for small nodes).
function bridge.frontier(args)
	local maxDistance = args.maxDistance or 3
	local byType = args.maxDistanceByType or { }
	local ascendancy = args.ascendancy and build.spec.curAscendClassName or nil
	local nodes = { }
	for id, node in pairs(build.spec.nodes) do
		local limit = byType[node.type] or maxDistance
		local wanted = (node.modKey and node.modKey ~= "") or (args.sockets and node.type == "Socket")
		if args.sockets == "only" then
			wanted = node.type == "Socket"
		end
		-- A node a jewel lets the tree take without a connection costs one point, however far it is
		local unconnected = not node.alloc and node.path and unconnectedOk(node)
		local distance = unconnected and 1 or node.pathDist
		if not node.alloc and node.path and distance and distance <= limit
			and wanted and node.ascendancyName == ascendancy
			and not node.isMultipleChoiceOption then
			local path = { }
			for _, pathNode in ipairs(unconnected and { node } or node.path) do
				path[#path + 1] = pathNode.id
			end
			nodes[#nodes + 1] = {
				id = id, name = node.dn, type = node.type, distance = distance,
				path = path, modKey = node.modKey, unconnected = unconnected or nil,
				-- (FINALIZE5, A67-179) the node's lines when asked (the quick fill's drawback check)
				lines = args.lines and node.sd or nil,
			}
		end
	end
	table.sort(nodes, function(a, b) return a.id < b.id end)
	return { nodes = nodes }
end

-- Allocated nodes that can be removed, with the nodes that would go with them. A passive an item
-- grants (an anoint's "Allocates X") is left out: it costs no point and the tree can't remove it
function bridge.allocatedNodes()
	local nodes = { }
	for id, node in pairs(build.spec.allocNodes) do
		if node.type ~= "ClassStart" and node.type ~= "AscendClassStart" and not node.ascendancyName
			and not (node.isGrantedPassive and node.isFreeAllocate) then
			local depends = { }
			for _, dep in ipairs(node.depends or { }) do
				depends[#depends + 1] = dep.id
			end
			nodes[#nodes + 1] = { id = id, name = node.dn, type = node.type, depends = depends }
		end
	end
	table.sort(nodes, function(a, b) return a.id < b.id end)
	return { nodes = nodes }
end

-- (SEARCH34) Every allocated node that holds a jewel slot, with what it accepts: a tree socket (type "Socket"), an
-- ascendancy notable with a jewel socket (containJewelSocket: Lich's Crystalline Phylactery, basic non-unique jewels only,
-- ItemsTab.lua 2654-2659), a Sinister Jewel Socket (sinister: non-unique only, ItemsTab 2651; Zarokh's Gift's anoint and
-- the sockets an item allocates are granted passives). allocatedNodes leaves ascendancy and granted nodes out (it is the
-- tree search's list), so these slots were never filled: PLANS6 kw-basic-jewel, the manager's 03:05 / 03:25 notes
function bridge.jewelSockets()
	local sockets = { }
	for id, node in pairs(build.spec.allocNodes) do
		if node.type == "Socket" or node.containJewelSocket then
			sockets[#sockets + 1] = { id = id, name = node.dn, basicOnly = node.containJewelSocket and true or false,
				nonUnique = (node.containJewelSocket or node.sinister) and true or false, noRadius = node.noRadius and true or false,
				granted = node.isGrantedPassive and true or false, ascendancy = node.ascendancyName ~= nil }
		end
	end
	table.sort(sockets, function(a, b) return a.id < b.id end)
	return { sockets = sockets }
end

-- The lines of the nodes a socketed Timeless jewel conquered (PassiveSpec replaces a conquered keystone by its
-- legion keystone; the search's tree reads the raw tree's lines, SEARCH6). (MECHB20: the old example here, Dance with
-- Death's "Can't use Helmets", is PoE1 Maraketh data left in PoB's files, not a PoE2 keystone: the user's note
-- poe1-leftovers and SEARCH13's relabel of its own files)
function bridge.conqueredNodes()
	local nodes = { }
	for id, node in pairs(build.spec.nodes) do
		if node.conqueredBy and node.type ~= "Socket" then
			nodes[#nodes + 1] = { id = id, name = node.dn, lines = node.sd or { } }
		end
	end
	table.sort(nodes, function(a, b) return a.id < b.id end)
	return { nodes = nodes }
end

-- (TIMELESS1, research timeless-jewels-t1.md; the manager's ruling 27 Nov 11:25) A conquered NOTABLE is always replaced
-- in the game (AlternateTreeVersions 6 / 7: NotableReplacementSpawnWeight 100), but PoB-PoE2 has no seed data and keeps
-- its ORIGINAL stats (PassiveSpec.lua's notable code commented out: probe POE2T9204, those originals carried 6.1% of
-- 2b75e's damage, 4.3% of 2b75c's, 3.5% of 2b75d's). Which notable a seed gives a node is unproven for PoE2
-- (TIMELESS1-2), so each conquered notable becomes: the real outcome where the game has shown it (timeless.json's
-- "observed"), else the EXPECTED notable: every candidate's PoB mods (Data/TimelessJewelData/LegionPassives, values
-- checked against the game's tables by tools/build_timeless.py) scaled by its chance (spawn weight / total), labelled
-- LOW. Its text lines name the candidates but carry no stat line (a decimal stat line could be misread by a reader
-- taking digits only). PoB's own handling stays: keystones, Undying Hate's Tribute smalls / attributes, Historic
-- "also grant" lines (ModParser l.7188). Inside a do-block: no new top-level local (LuaJIT's 200).
do
	local state = { on = os.getenv("POE2_TIMELESS_ORIGINAL") ~= "1" }
	bridge.timelessState = state
	local source = debug.getinfo(1, "S").source:gsub("^[@=]", "")
	local root = source:match("^(.*)[/\\]engine[/\\][^/\\]+$")

	-- (MECHR24, FIXUP9 row 2) under the 1.0 rules the 1.0 tables' file (builder/data/timeless10.json: Calloused Marrow and
	-- Diabolical Opportunity changed), else 0.5's timeless.json; one cached table a file (builder.search.timeless.data_file)
	state.cache = { }
	local function load()
		local name = rules10_on() and "timeless10.json" or "timeless.json"
		if state.cache[name] == nil and name == "timeless10.json" then
			local probe = root and io.open(root .. "/builder/data/" .. name, "r")
			if probe then
				probe:close()
			else
				name = "timeless.json"
			end
		end
		if state.cache[name] ~= nil then
			state.data = state.cache[name]
			return state.data
		end
		state.data = false
		state.cache[name] = false
		local file = root and io.open(root .. "/builder/data/" .. name, "r")
		if not file then
			return false
		end
		local decoded = dkjson.decode(file:read("*a"))
		file:close()
		local out = { odds = { }, known = { } }
		for _, jewelData in pairs(decoded and decoded.jewels or { }) do
			local total, rows = 0, { }
			for _, row in ipairs(jewelData.notables or { }) do
				if row.weight > 0 then
					total = total + row.weight
					rows[#rows + 1] = row
				end
			end
			local odds = { }
			for _, row in ipairs(rows) do
				odds[#odds + 1] = { id = row.id, name = row.name, chance = row.weight / total }
			end
			out.odds[jewelData.conqueror] = odds
		end
		for _, seen in ipairs(decoded and decoded.observed or { }) do
			out.known[seen.version .. ":" .. seen.seed .. ":" .. seen.node] = seen.id
		end
		-- (TIMELESS2, A42-3) The Historic override notables ("One Conquered Notable Passive Skill becomes <X>"): the game's
		-- lines by name (lower case), for PoB's own parser; PoB has no data for them
		out.overrides = { }
		for _, row in ipairs(decoded and decoded.historic_overrides or { }) do
			out.overrides[row.name:lower()] = row
		end
		state.data = out
		state.cache[name] = out
		return out
	end

	local function legionNode(spec, id)
		for _, node in ipairs(spec.tree.legion and spec.tree.legion.nodes or { }) do
			if node.id == id then
				return node
			end
		end
	end

	local function scaled(mod, chance)
		if type(mod.value) == "number" then
			local copy = copyTable(mod)
			copy.value = mod.value * chance
			return copy
		elseif type(mod.value) == "table" and type(mod.value.mod) == "table" and type(mod.value.mod.value) == "number" then
			local copy = copyTable(mod)
			copy.value.mod.value = mod.value.mod.value * chance
			return copy
		end
	end

	-- The expected notable for one conqueror type, made once per tree
	local function expected(spec, kind)
		state.expected = state.expected or { }
		local cached = state.expected[kind]
		if cached and cached.tree == spec.tree then
			return cached.node
		end
		local data = load()
		local odds = data and data.odds[kind]
		if not odds or #odds == 0 then
			return nil
		end
		local modList = new("ModList")
		local names, skipped, chanceLines, flagged = { }, { }, { }, false
		for _, entry in ipairs(odds) do
			local legion = legionNode(spec, entry.id)
			if legion then
				names[#names + 1] = string.format("%s %.1f%%", legion.dn, entry.chance * 100)
				for _, mod in ipairs(legion.modList or { }) do
					local copy = scaled(mod, entry.chance)
					if copy then
						modList:AddMod(copy)
					else
						skipped[#skipped + 1] = legion.dn .. ": " .. tostring(mod.name)
						flagged = true
					end
				end
				-- A mod that can't be scaled (a flag: Vorana's Fury's Condition:CanGainRage, PoB's whole reading of
				-- "Gain 1 Rage on Melee Hit") keeps its Rage gain as an OUTCOME line: "Timeless outcome 2.353%: Vorana's
				-- Fury [1 Rage on Melee Hit]". (TIMELESS2, AUDIT42 A42-4) Before, it was "2.353% chance to Gain 1 Rage
				-- on Melee Hit", which the Rage reader counts as a gain on 2.353% of hits: over a fight's many hits that
				-- still fills Rage, an OVERCOUNT of the average. conditions.rage_held now averages the Rage HELD with the
				-- gain and without it, by the chance. The line has no word "gain", so no other Rage reader counts it.
				if flagged then
					for _, line in ipairs(legion.sd or { }) do
						local rest = line:match("^Gain (%d+ Rage.*)$")
						if rest then
							chanceLines[#chanceLines + 1] = string.format("Timeless outcome %.4g%%: %s [%s]",
								entry.chance * 100, legion.dn, rest)
							skipped[#skipped] = skipped[#skipped] .. " (its Rage gain given as an outcome line)"
						end
					end
				end
				flagged = false
			else
				skipped[#skipped + 1] = entry.id .. " (no PoB legion node)"
			end
		end
		local node = {
			dn = "Expected conquered notable",
			sd = { "Timeless: " .. #odds .. " possible notables; seed effects unproven: the average over the "
				.. "possible replacement notables (TIMELESS1-2, LOW)", "Possible: " .. table.concat(names, ", "),
				unpack(chanceLines) },
			mods = { }, modKey = "timeless_expected_" .. kind, modList = modList, reminderText = { },
			skipped = skipped,
		}
		state.expected[kind] = { tree = spec.tree, node = node }
		return node
	end

	-- (TIMELESS2, A42-3) An override notable as a node: the game's lines (timeless.json, from stat_descriptions.csd) read
	-- by PoB's own ProcessStats; a line PoB can't read fully is listed in node.skipped, never guessed
	local function overrideNode(spec, name)
		state.overrideNodes = state.overrideNodes or { }
		local cached = state.overrideNodes[name]
		if cached and cached.tree == spec.tree then
			return cached.node
		end
		local data = load()
		local row = data and data.overrides[name:lower()]
		if not row then
			return nil
		end
		-- (COV77) an id for ProcessStats' "Tree:" .. node.id source (PassiveTree 535): without it any override notable
		-- with a line PoB parses (13 of the 25: probe POE2T16311) failed the whole recalc (POE2T16314: Toll of Agony);
		-- ReplaceNode copies no id, so the conquered node keeps its own
		local node = { id = "Historic:" .. row.name, dn = row.name, sd = { }, reminderText = { }, skipped = { } }
		for _, line in ipairs(row.lines or { }) do
			node.sd[#node.sd + 1] = line
		end
		spec.tree:ProcessStats(node)
		for i, line in ipairs(node.sd) do
			local parsed = node.mods[i]
			-- (COV77, 9 Dec 2026; probe POE2T16311) PoB's parser reads "if you have at least N Tribute" on 12 of these
			-- lines (ModParser's StatThreshold Tribute tag) but not after 7 forms it reads bare ("Warcries Empower an
			-- additional Attack", "+1 Charm Slot", "Minions Revive 20% faster", ...): those take the bare line's mods
			-- with the same tag ModParser gives (stat Tribute, the threshold), so the build's own Tribute (PoB's
			-- output.Tribute: the conquered small passives' +3 / +5) decides them, as it does the 12
			local bare, need = line:match("^(.-),? if you have at least (%d+) Tribute$")
			if bare and (not parsed or not parsed.list or parsed.extra) then
				local list, extra = modLib.parseMod(bare)
				-- (COV77) two bare lines PoB's parser reads neither way (POE2T16311), given as the mods PoB uses for
				-- the same words elsewhere (ledger cov77-tribute-override-mods): "Cooldown Use" is its
				-- AdditionalCooldownUses (ModParser 676, CalcOffence 1840), a Non-Instant skill its SkillType Instant
				-- negated; "against Parried enemies" is its Condition:ParryActive (ConfigOptions parryActive, set at
				-- the parry plan's share, as models.parry_line_mods' Ulaman's Gaze)
				-- (PATCH101: any case, 1.0.1 writes "+1 Cooldown use")
				if (not list or extra) and bare:lower() == "non-instant skills with cooldowns have +1 cooldown use" then
					list, extra = { modLib.createMod("AdditionalCooldownUses", "BASE", 1, "Tree", 0, 0,
						{ type = "SkillType", skillType = SkillType.Instant, neg = true }) }, nil
				elseif (not list or extra) and bare:match("^Attacks have %+[%d%.]+%% to Critical Hit Chance against Parried enemies$") then
					list, extra = { modLib.createMod("CritChance", "BASE", tonumber(bare:match("%+([%d%.]+)%%")), "Tree",
						ModFlag.Attack, 0, { type = "Condition", var = "ParryActive" }) }, nil
				end
				if list and not extra and #list > 0 then
					local tagged = { }  -- (AUDIT67, the manager 01:46: only the conditioned copies are kept anywhere)
					for _, mod in ipairs(list) do
						local copy = copyTable(mod)
						copy[#copy + 1] = { type = "StatThreshold", stat = "Tribute", threshold = tonumber(need) }
						copy = modLib.setSource(copy, "Tree:" .. node.id)
						tagged[#tagged + 1] = copy
						node.modList:AddMod(copy)
					end
					node.mods[i] = { list = tagged, tribute = tonumber(need) }
					parsed = node.mods[i]
				end
			end
			if not parsed or not parsed.list or parsed.extra then
				node.skipped[#node.skipped + 1] = row.name .. ": " .. line .. " (PoB can't read it: not counted)"
			end
		end
		state.overrideNodes[name] = { tree = spec.tree, node = node }
		return node
	end

	-- The override lines of the jewel that conquered a node (PoB gives every node in a jewel's radius that item's
	-- jewelData.conqueredBy table, PassiveSpec l.1543), in the item's order
	local function overridesOf(spec, by)
		for _, itemId in pairs(spec.jewels or { }) do
			local item = build.itemsTab and build.itemsTab.items[itemId]
			if item and item.jewelData and item.jewelData.conqueredBy == by then
				local names = { }
				for _, modLine in ipairs(item.explicitModLines or { }) do
					local name = type(modLine.line) == "string"
						and modLine.line:match("^One Conquered Notable Passive Skill becomes (.-)%s*$")
					if name then
						names[#names + 1] = name
					end
				end
				return names
			end
		end
		return { }
	end

	-- (TIMELESS2, A42-3) The expected notable of a jewel with k override lines and N conquered notables in its radius.
	-- The listed notable always lands on a conquered notable INSIDE the radius (THE USER, in game, 28 Nov ~13:00: "the
	-- LISTED notable on the jewel itself is guaranteed to be inside the circle, I know that for a fact. the other notables
	-- are randomized"; research/undying-hate-override-target-r71.md R71-5). WHICH one is random and not on the item (the
	-- item stores only the target, Mods 14388 / 14389), so each
	-- conquered notable in the radius, allocated or not, is taken to be equally likely to be the one: 1/N for each
	-- override, distinct notables for distinct lines, and (1 - k/N) for the usual draw (LOW). Before this, every
	-- conquered notable was scored at the draw (an OVERCOUNT where the override adds less: Grand Tribute, Twice Bled).
	local function mixed(spec, kind, names, count)
		local draw = expected(spec, kind)
		if not draw or #names == 0 or count == 0 then
			return draw
		end
		local key = kind .. "|" .. count .. "|" .. table.concat(names, "|")
		state.mixed = state.mixed or { }
		local cached = state.mixed[key]
		if cached and cached.tree == spec.tree then
			return cached.node
		end
		local k = math.min(#names, count)
		local each = 1 / count
		local modList = new("ModList")
		for _, mod in ipairs(draw.modList) do
			local copy = scaled(mod, 1 - k * each)
			if copy then
				modList:AddMod(copy)
			end
		end
		local skipped, shown, given = { }, { }, { }
		for _, line in ipairs(draw.skipped or { }) do
			skipped[#skipped + 1] = line
		end
		for i = 1, k do
			local node = overrideNode(spec, names[i])
			if node then
				shown[#shown + 1] = node.dn
				-- (COV77) its lines and share for bridge.sourceLines' `overrides` (the models that read its text)
				given[#given + 1] = { name = node.dn, share = each, lines = copyTable(node.sd) }
				for _, mod in ipairs(node.modList) do
					local copy = scaled(mod, each)
					if copy then
						modList:AddMod(copy)
					else
						skipped[#skipped + 1] = node.dn .. ": " .. tostring(mod.name) .. " (a flag: not averaged)"
					end
				end
				for _, line in ipairs(node.skipped) do
					skipped[#skipped + 1] = line
				end
			else
				skipped[#skipped + 1] = names[i] .. " (no override row in timeless.json)"
			end
		end
		local sd = { }
		for _, line in ipairs(draw.sd) do
			-- an outcome line's chance is the draw's share now
			local chance, rest = line:match("^Timeless outcome ([%d%.]+)%%: (.*)$")
			sd[#sd + 1] = chance and string.format("Timeless outcome %.4g%%: %s", tonumber(chance) * (1 - k * each), rest)
				or line
		end
		table.insert(sd, 2, string.format("Historic: %d of the %d conquered notables in this jewel's radius become %s "
			.. "(always inside the radius, THE USER in game; which ones is random: each counted at %.1f%% here, the draw at %.1f%%; TIMELESS2, LOW)", k, count,
			table.concat(shown, " / "), each * 100, (1 - k * each) * 100))
		local node = { dn = draw.dn, sd = sd, mods = { }, modKey = draw.modKey .. "_" .. key, modList = modList,
			reminderText = { }, skipped = skipped, overrideLines = given }
		state.mixed[key] = { tree = spec.tree, node = node }
		return node
	end

	-- After PassiveSpec:BuildAllDependsAndPaths (which puts every node back to the raw tree, then applies PoB's
	-- conquest): each conquered notable takes the known outcome or the expected one
	local function apply(spec)
		if not state.on then
			return
		end
		local data = load()
		if not data then
			return
		end
		-- Each conquering jewel's conquered notables (all in its radius, allocated or not) and its override lines
		local counts, names = { }, { }
		for _, node in pairs(spec.nodes) do
			local by = node.conqueredBy
			if by and node.type == "Notable" and by.conqueror then
				counts[by] = (counts[by] or 0) + 1
				names[by] = names[by] or overridesOf(spec, by)
			end
		end
		for id, node in pairs(spec.nodes) do
			local by = node.conqueredBy
			node.timeless = nil
			node.timelessExpected = nil
			node.timelessOverrides = nil
			if by and node.type == "Notable" and by.conqueror then
				local version = by.conqueror.type == "kalguur" and 6 or by.conqueror.type == "abyss" and 7 or nil
				local seen = version and data.known[version .. ":" .. tostring(by.id) .. ":" .. id]
				local replacement = seen and legionNode(spec, seen)
					or (version and mixed(spec, by.conqueror.type, names[by], counts[by]))
				if replacement then
					local icon, overlay = node.icon, node.overlay
					spec:ReplaceNode(node, replacement)
					node.icon, node.overlay = icon, overlay
					node.timeless = seen and "known" or "expected"
					if not seen then
						node.timelessExpected = replacement
						node.timelessOverrides = names[by]
					end
				end
			end
		end
	end

	function bridge.installTimeless()
		local class = common and common.classes and common.classes.PassiveSpec
		if not class or state.wrapped == class.BuildAllDependsAndPaths then
			return
		end
		local original = class.BuildAllDependsAndPaths
		state.wrapped = function(self, ...)
			local result = original(self, ...)
			apply(self)
			return result
		end
		class.BuildAllDependsAndPaths = state.wrapped
	end

	-- The rows beside the expected reading: each allocated expected-notable tried as every candidate in turn (the others
	-- kept expected): its best and worst candidate for args.field, and the build with every such node at its own best,
	-- then at its own worst. The node is swapped in place for each what-if (CalcSetup reads node.modList) and put back.
	function bridge.timelessRange(args)
		local field = args.field or "FullDPS"
		local fields = { field }
		local calcFunc = calculator()
		local useFullDPS = args.fullDPS ~= false
		local function value()
			local found = derivedCalc(function() return calcFunc({ }, useFullDPS) end, fields)
			return found and found[field] or 0
		end
		local spec = build.spec
		local data = load()
		local base = value()
		local rows, best, worst = { }, { }, { }
		for id, node in pairs(spec.nodes) do
			if node.alloc and node.timeless == "expected" and node.conqueredBy then
				local kind = node.conqueredBy.conqueror.type
				local saved = node.timelessExpected or expected(spec, kind)
				local row = { id = id }
				-- The draw's candidates, then (TIMELESS2, A42-3) the jewel's override notables: a node may be one of them
				local candidates = { }
				for _, entry in ipairs(data and data.odds[kind] or { }) do
					candidates[#candidates + 1] = { id = entry.id, node = legionNode(spec, entry.id) }
				end
				for _, name in ipairs(node.timelessOverrides or { }) do
					candidates[#candidates + 1] = { id = name, node = overrideNode(spec, name), override = true }
				end
				for _, entry in ipairs(candidates) do
					local legion = entry.node
					if legion then
						spec:ReplaceNode(node, legion)
						local v = value()
						if not row.best or v > row.best.value then
							row.best = { name = legion.dn, id = entry.id, value = v, node = legion, override = entry.override }
						end
						if not row.worst or v < row.worst.value then
							row.worst = { name = legion.dn, id = entry.id, value = v, node = legion, override = entry.override }
						end
					end
				end
				spec:ReplaceNode(node, saved)
				if row.best then
					best[node] = row.best.node
					worst[node] = row.worst.node
					row.best.node, row.worst.node = nil, nil
					rows[#rows + 1] = row
				end
			end
		end
		table.sort(rows, function(a, b) return a.id < b.id end)
		local function all(choice)
			for node, legion in pairs(choice) do
				spec:ReplaceNode(node, legion)
			end
			local v = value()
			for node in pairs(choice) do
				spec:ReplaceNode(node, node.timelessExpected or expected(spec, node.conqueredBy.conqueror.type))
			end
			return v
		end
		return { field = field, expected = base, nodes = rows, allBest = #rows > 0 and all(best) or base,
			allWorst = #rows > 0 and all(worst) or base }
	end

	-- On / off (a with / without probe or test; POE2_TIMELESS_ORIGINAL=1 starts it off), and what it did to the build
	function bridge.setTimeless(args)
		if args.on ~= nil then
			state.on = args.on ~= false
			build.spec:BuildAllDependsAndPaths()
			recalc()
		end
		local nodes = { }
		for id, node in pairs(build.spec.nodes) do
			if node.timeless and node.conqueredBy then
				nodes[#nodes + 1] = { id = id, mode = node.timeless, name = node.dn, allocated = node.alloc or false }
			end
		end
		table.sort(nodes, function(a, b) return a.id < b.id end)
		local skipped = { }
		for kind, entry in pairs(state.expected or { }) do
			for _, line in ipairs(entry.node.skipped or { }) do
				skipped[#skipped + 1] = kind .. ": " .. line
			end
		end
		-- (TIMELESS2) the override notables' lines PoB can't read, and the jewels' override readings
		local overrides = { }
		for name, entry in pairs(state.overrideNodes or { }) do
			for _, line in ipairs(entry.node.skipped or { }) do
				skipped[#skipped + 1] = "override: " .. line
			end
		end
		local seenMixed = { }
		for _, node in pairs(build.spec.nodes) do
			local mixedNode = node.timelessOverrides and #node.timelessOverrides > 0 and node.timelessExpected
			if mixedNode and not seenMixed[mixedNode] then
				seenMixed[mixedNode] = true
				overrides[#overrides + 1] = { key = mixedNode.modKey, label = mixedNode.sd[2] }
			end
		end
		table.sort(skipped)
		table.sort(overrides, function(a, b) return a.key < b.key end)
		return { on = state.on, loaded = load() and true or false, nodes = nodes, skipped = skipped, overrides = overrides }
	end
end

-- What-if passive changes. Each case: { add = {ids}, remove = {ids}, addPaths = bool,
-- attribute = 1|2|3, switch = {id, attribute} }. With addPaths, each added id brings its whole
-- path from the allocated tree; attribute nodes on it take the given option (default 1, as
-- allocation does). `switch` asks what an allocated attribute node would give with another
-- attribute chosen.
function bridge.nodeDeltas(args)
	local calcFunc = calculator()
	local useFullDPS = args.fullDPS ~= false
	local results = { }
	local start = os.clock()
	for i, case in ipairs(args.cases) do
		local override = { }
		if case.add and #case.add > 0 then
			override.addNodes = nodeSet(case.add, case.addPaths, case.attribute or 1)
		end
		if case.remove and #case.remove > 0 then
			override.removeNodes = nodeSet(case.remove, false)
		end
		if case.switch then
			local node = nodeById(case.switch[1])
			override.removeNodes = override.removeNodes or { }
			override.removeNodes[node] = true
			override.addNodes = override.addNodes or { }
			override.addNodes[withAttribute(node, case.switch[2], true)] = true
		end
		results[i] = derivedCalc(function() return calcFunc(override, useFullDPS) end, args.fields)
	end
	return { results = results, seconds = os.clock() - start }
end

-- What-if item swaps. Each case: { slot = "Body Armour", raw = "<item text>" }
function bridge.itemDeltas(args)
	local calcFunc = calculator()
	local useFullDPS = args.fullDPS ~= false
	local results = { }
	local start = os.clock()
	for i, case in ipairs(args.cases) do
		local item = makeItem(case.raw, "itemDeltas " .. tostring(case.slot))  -- (PARSE2: makeItem's note)
		-- A flask or charm counts only in an active slot; `active` sets that for this what-if alone
		local slot = case.active ~= nil and build.itemsTab.slots[case.slot]
		local wasActive = slot and slot.active
		if slot then
			slot.active = case.active
		end
		results[i] = derivedCalc(function() return calcFunc({ repSlotName = case.slot, repItem = item }, useFullDPS) end, args.fields)
		if slot then
			slot.active = wasActive
		end
	end
	return { results = results, seconds = os.clock() - start }
end

-- Character rune sockets (SEARCH22; PATCH_CHECK H5-4): Martial Artist's Runic Meridians ("Can tattoo Runes onto your
-- body, gaining additional Rune-only sockets: 1 Helmet socket, 2 Body Armour sockets, 1 Gloves socket, 1 Boots socket";
-- PoB's flag SocketRunesOnCharacter, ModParser 6353). PoB adds the rune chosen in each ItemsTab rune slot's list
-- (characterRuneSlotList: runes with canSocketInChakraSlots, not socket-bound, of the slot's type or "armour") to its
-- item mods (CalcSetup 1195-1207); a what-if replaces one slot's rune (override repSlotName / repRune).
local function runeSlotEntry(slot, name)
	for _, rune in ipairs(slot.list or { }) do
		if rune.name == name then
			return rune
		end
	end
end

function bridge.characterRunes()
	local env = build.calcsTab.mainEnv
	local active = env and env.modDB:Flag(nil, "SocketRunesOnCharacter") or false
	local slots = { }
	for _, slotName in ipairs(build.itemsTab.runeSlotOrder or { }) do
		local slot = build.itemsTab.runeSlots[slotName]
		local names = { }
		for _, rune in ipairs(slot.list or { }) do
			if rune.name ~= "None" then
				names[#names + 1] = { name = rune.name, limit = rune.limit, level = rune.req }
			end
		end
		-- (MECH88: the slot's list comes in an order that changes between processes, which went stale in recordings,
		-- POE2T4124: sorted by name, then level, for a steady answer; nothing reads a position in it)
		table.sort(names, function(a, b)
			if a.name ~= b.name then return tostring(a.name) < tostring(b.name) end
			return (tonumber(a.level) or 0) < (tonumber(b.level) or 0)
		end)
		slots[#slots + 1] = { slot = slotName, rune = (slot:GetSelValue() or { }).name or "None", runes = names }
	end
	return { active = active, slots = slots }
end

-- What-if runes in character rune slots. Each case: { slot = "Boots Rune #1", rune = "<name>" or "None" }
function bridge.characterRuneDeltas(args)
	local calcFunc = calculator()
	local useFullDPS = args.fullDPS ~= false
	local results = { }
	local start = os.clock()
	for i, case in ipairs(args.cases) do
		local slot = build.itemsTab.runeSlots[case.slot]
		local rune = slot and runeSlotEntry(slot, case.rune or "None")
		if rune then
			results[i] = derivedCalc(function() return calcFunc({ repSlotName = case.slot, repRune = rune }, useFullDPS) end, args.fields)
		else
			results[i] = { error = "no such rune slot or rune: " .. tostring(case.slot) .. " / " .. tostring(case.rune) }
		end
	end
	return { results = results, seconds = os.clock() - start }
end

-- (ITEMS22; RESEARCH119 V2: Summon Squire's panel has six gear slots) The Squire's OWN items, which PoB doesn't model:
-- bridge.squireGear[slot] = { raw, mods }, each item's mods (Item.modList: its global lines; its local defences stay on
-- the item) added to the Squire's skills' mod lists in createMinionSkills (installSocketCompanions), where the skill
-- reads them through the minion's modDB. A Squire's damage and speed lines count; its own defences and Life don't (they
-- would need the minion actor's modDB, which PoB builds in a local function: the low side). Gloves only for now.
function bridge.setSquireGearItem(slotName, raw)
	bridge.squireGear = bridge.squireGear or { }
	if raw then
		local item = makeItem(raw, "squire " .. tostring(slotName))
		bridge.squireGear[slotName] = { raw = raw, mods = item.modList or (item.slotModList and item.slotModList[1]) or { } }
	else
		bridge.squireGear[slotName] = nil
	end
	local names = { }
	for name in pairs(bridge.squireGear) do
		names[#names + 1] = name
	end
	table.sort(names)
	bridge.squireGearSlots = names
end

-- What-if Squire items: cases { slot = "Gloves", raw = "<item>" }, each scored, then the gear put back
function bridge.squireGearDeltas(args)
	local calcFunc = calculator()
	local useFullDPS = args.fullDPS ~= false
	local results = { }
	local start = os.clock()
	for i, case in ipairs(args.cases) do
		local held = bridge.squireGear and bridge.squireGear[case.slot]
		local ok, err = pcall(bridge.setSquireGearItem, case.slot, case.raw)
		if ok then
			wipeGlobalCache()  -- (the Squire's skills are cached per build: a what-if must rebuild them)
			results[i] = derivedCalc(function() return calcFunc({ }, useFullDPS) end, args.fields)
		else
			results[i] = { error = tostring(err) }
		end
		bridge.setSquireGearItem(case.slot, held and held.raw or nil)
	end
	wipeGlobalCache()
	return { results = results, seconds = os.clock() - start }
end

-- Commit the Squire's item in a slot (raw nil takes it off), then recalculate
function bridge.setSquireGear(args)
	bridge.setSquireGearItem(args.slot, args.raw)
	wipeGlobalCache()
	local start = os.clock()
	recalc()
	return { seconds = os.clock() - start, summary = bridge.summary(), stats = pickStats(build.calcsTab.mainOutput, args.fields) }
end

-- Commit a rune into a character rune slot (saved in the item set: ItemsTab's RuneSlot elements), then recalculate
function bridge.setCharacterRune(args)
	local slot = build.itemsTab.runeSlots[args.slot]
	local rune = slot and runeSlotEntry(slot, args.rune or "None")
	if not rune then
		error("no such rune slot or rune: " .. tostring(args.slot) .. " / " .. tostring(args.rune))
	end
	slot:SelByValue(rune.name, "name")
	build.itemsTab.activeItemSet[args.slot] = { runeName = rune.name }
	local start = os.clock()
	recalc()
	return { seconds = os.clock() - start, summary = bridge.summary(), stats = pickStats(build.calcsTab.mainOutput, args.fields) }
end

-- Commit passive changes: allocate each id with its path, deallocate each removal with its
-- dependents, then recalculate fully. Attribute nodes on new paths take `attribute` (default 1).
function bridge.allocate(args)
	local spec = build.spec
	spec.attributeIndex = args.attribute or 1
	for _, id in ipairs(args.remove or { }) do
		local node = nodeById(id)
		if node.alloc then
			spec:DeallocNode(node)
		end
	end
	for _, id in ipairs(args.add or { }) do
		local node = nodeById(id)
		if not node.alloc then
			spec:AllocNode(node)
		end
	end
	local start = os.clock()
	recalc()
	return {
		seconds = os.clock() - start,
		summary = bridge.summary(),
		stats = pickStats(build.calcsTab.mainOutput, args.fields),
	}
end

-- Radius jewels and the tree's allocation rules ---------------------------------------------------

-- Jewels in allocated sockets: { socket = node, item = item }
local function socketedJewels()
	local list = { }
	for socketId, itemId in pairs(build.spec.jewels) do
		local socket = build.spec.nodes[socketId]
		local item = itemId and itemId ~= 0 and build.itemsTab.items[itemId]
		if socket and socket.alloc and item then
			list[#list + 1] = { socket = socket, item = item }
		end
	end
	table.sort(list, function(a, b) return a.socket.id < b.socket.id end)
	return list
end

local function radiusInfo(index)
	local info = index and data.jewelRadius[index]
	return info and {
		index = index, label = info.label,
		inner = math.sqrt(info.innerSquared or 0), outer = math.sqrt(info.outerSquared or 0),
		-- (R10 TREE1; R101-29) a ring under the 1.0 rules: the other reading, the ring untouched (both edges at 0.5's)
		ringRow = info.ringRowInnerSquared and {
			inner = math.sqrt(info.ringRowInnerSquared), outer = math.sqrt(info.ringRowOuterSquared),
			label = "ROW (1.0.0 line 1514; RESEARCH101 R101-29, MEDIUM-LOW): rings untouched by the -30% (the headline cuts both edges)",
		} or nil,
	} or nil
end

-- What a jewel does to the tree, read from PoB's parse of it (no names listed here): its radius,
-- which nodes it lets the tree take without a connection, the class start it adds, what it conquers
local function jewelTraits(item)
	local jewelData = item.jewelData or { }
	local keystones = { }
	for name in pairs(jewelData.fromNothingKeystones or { }) do
		local key = build.spec.tree.keystoneMap[name]
		if key then
			keystones[#keystones + 1] = key.id
		end
	end
	table.sort(keystones)
	local funcs, grants = 0, 0
	for _ in ipairs(jewelData.funcList or { }) do
		funcs = funcs + 1
	end
	for _, mod in ipairs(item.modList or { }) do
		if mod.name == "GrantedPassive" then  -- "Allocates <passive>" (Megalomaniac)
			grants = grants + 1
		end
	end
	return {
		radius = radiusInfo(item.jewelRadiusIndex),
		unconnected = jewelData.intuitiveLeapLike and true or nil,
		keystones = #keystones > 0 and keystones or nil,
		classStart = jewelData.alternateClassStart,
		-- Timeless jewels: PoB-PoE2 has no seed tables, so conquered notables keep their stats
		conquers = jewelData.conqueredBy and true or nil,
		seedData = data.readLUT ~= nil,
		radiusFuncs = funcs,
		grants = grants > 0 and grants or nil,
	}
end

-- PoB's rule for nodes a jewel may free from the connection rule (PassiveSpec
-- BuildAllDependsAndPaths): not class starts, sockets or ascendancy nodes
local function freeable(node)
	return node.type ~= "ClassStart" and node.type ~= "Socket" and not node.ascendancyName
end

-- Node id -> where the permission comes from (socket or keystone id): every node the socketed
-- jewels (and allocated passives with "AllocateFromNodeRadius") let the tree allocate without a
-- connection. Derived from the jewels themselves, not from the flags PassiveSpec sets, so the
-- check below is independent of the pathing it checks.
local function unconnectedAllowed()
	local spec, allowed = build.spec, { }
	local function allow(nodes, source, types)
		for id in pairs(nodes or { }) do
			local node = spec.nodes[id]
			if node and freeable(node) and (not types or types[node.type]) then
				allowed[id] = allowed[id] or source
			end
		end
	end
	for _, entry in ipairs(socketedJewels()) do
		local item, socket = entry.item, entry.socket
		local index = item.jewelRadiusIndex
		if index and item.jewelData and not item.jewelData.limitDisabled then
			if item.jewelData.intuitiveLeapLike and socket.nodesInRadius then
				allow(socket.nodesInRadius[index], socket.id)
			end
			for name in pairs(item.jewelData.fromNothingKeystones or { }) do
				local key = spec.tree.keystoneMap[name]
				if key and key.nodesInRadius then
					allow(key.nodesInRadius[index], key.id)
				end
			end
		end
	end
	for _, node in pairs(spec.allocNodes) do
		if node.modList then
			for _, radius in ipairs(node.modList:List(nil, "AllocateFromNodeRadius")) do
				local types = { }
				for _, kind in ipairs(radius.to or { }) do
					types[kind] = true
				end
				for _, key in pairs(spec.tree.keystoneMap) do
					if radius.from == "Keystone" and spec.allocNodes[key.id] and key.nodesInRadius then
						allow(key.nodesInRadius[radius.radiusIndex], key.id, types)
					end
				end
			end
		end
	end
	return allowed
end

-- Whether an allocated ascendancy node's own text lets the tree step from it onto main-tree node `other`: "Can Allocate
-- Passive Skills from the <class>'s starting point" (Pathfinder's Path of the Sorceress / Warrior; the wordings are
-- ModParser's AlternateClassStart, 2786-2787), and `other` must be next to that class's start. Never into a class start.
local function startGrantedTo(node, other)
	if not node.ascendancyName or other.ascendancyName or other.type == "ClassStart" then
		return false
	end
	local map = build.spec.tree.classStartNodeNameMap or { }
	for _, line in ipairs(node.sd or { }) do
		local text = line:lower()
		local className = text:match("can allocate passive skills from the (%a+)'s starting point")
			or text:match("can allocate passives from the (%a+)'s starting point")
		local startId = className and map[className:sub(1, 1):upper() .. className:sub(2)]
		if startId then
			for _, linked in ipairs(other.linked or { }) do
				if linked.id == startId then
					return true
				end
			end
		end
	end
	return false
end

-- Every allocated node must be reachable under the game's rules: through allocated nodes from the
-- class start (or the ascendancy start, or a class start a jewel adds, or an allocated ascendancy node
-- that grants another class's start: startGrantedTo), or be a node a socketed
-- jewel lets the tree take without a connection. Nodes reached only that way don't carry a path
-- on. Returns the nodes that break the rule; with `prune`, deallocates them and recalculates.
function bridge.treeCheck(args)
	args = args or { }
	local spec = build.spec
	local allowed = unconnectedAllowed()
	local starts = { }
	if spec.curClass and spec.curClass.startNodeId then
		starts[#starts + 1] = spec.curClass.startNodeId
	end
	if spec.curAscendClass and spec.curAscendClass.startNodeId then
		starts[#starts + 1] = spec.curAscendClass.startNodeId
	end
	for _, entry in ipairs(socketedJewels()) do
		local className = entry.item.jewelData and entry.item.jewelData.alternateClassStart
		local startId = className and spec.tree.classStartNodeNameMap and spec.tree.classStartNodeNameMap[className]
		if startId then
			starts[#starts + 1] = startId
		end
	end
	local connected, queue = { }, { }
	for _, id in ipairs(starts) do
		local node = spec.nodes[id]
		if node and not connected[id] then
			connected[id] = true
			queue[#queue + 1] = node
		end
	end
	for _, node in pairs(spec.allocNodes) do
		if node.isFreeAllocate and not connected[node.id] then  -- granted by an item, not pathed
			connected[node.id] = true
			queue[#queue + 1] = node
		end
	end
	local head = 1
	while head <= #queue do
		local node = queue[head]
		head = head + 1
		for _, other in ipairs(node.linked or { }) do
			if other.alloc and not connected[other.id]
				and (other.ascendancyName == node.ascendancyName or startGrantedTo(node, other)) then
				connected[other.id] = true
				queue[#queue + 1] = other
			end
		end
	end
	local broken, unconnected = { }, { }
	for id, node in pairs(spec.allocNodes) do
		if not connected[id] then
			if allowed[id] then
				unconnected[#unconnected + 1] = id
			elseif node.type ~= "ClassStart" and node.type ~= "AscendClassStart" then
				broken[#broken + 1] = { id = id, name = node.dn, type = node.type }
			end
		end
		local constraint = node.unlockConstraint
		for _, needed in ipairs(constraint and constraint.nodes or { }) do
			if not (spec.nodes[needed] and spec.nodes[needed].alloc) then
				broken[#broken + 1] = { id = id, name = node.dn, type = node.type, needs = needed }
				break
			end
		end
	end
	table.sort(broken, function(a, b) return a.id < b.id end)
	table.sort(unconnected)
	-- Points as PoB's EstimatePlayerProgress counts them: a passive on each weapon set costs one
	-- point between them, and each set holds at most its weapon-set allowance
	local over, overAscendancy = pointsOver(spec.allocNodes, build.calcsTab.mainOutput)
	if args.prune and #broken > 0 then
		for _, entry in ipairs(broken) do
			local node = spec.nodes[entry.id]
			if node.alloc then
				spec:DeallocSingleNode(node)
			end
		end
		spec:BuildAllDependsAndPaths()
		recalc()
	end
	-- `ok` is reachability alone: the user's own builds hold a point more than level and quests
	-- give in PoB (2b75a: 117 at level 93), so points are reported, not failed here
	return {
		ok = #broken == 0, broken = broken, unconnected = unconnected,
		overBudget = over, overAscendancy = overAscendancy, pruned = args.prune and #broken > 0 or nil,
	}
end

-- Larger Time-Lost radii (custom model, ledger entry baryanic-leylines) --------------------------

-- PoB ignores "Non-Unique Time-Lost Jewels have N% increased radius" (Disciple of Varashta's
-- Baryanic Leylines). While a passive with that line is allocated, committed or in a what-if, a
-- socketed non-unique Time-Lost jewel works on the passives within its radius N% larger, by the
-- distance rule PoB uses for every jewel radius (PassiveTree.lua). calcs.initEnv is wrapped to give
-- the jewel's socket that larger node set for the one calculation, so PoB itself applies the
-- jewel's "in Radius" lines to the extra passives and they stack with everything else.
local RADIUS_LINE = "^non%-unique time%-lost jewels have (%d+)%% increased radius$"
local radiusModel = { enabled = true }
local radiusPassiveCache = setmetatable({ }, { __mode = "k" })  -- tree -> { [node id] = percent }
local enlargedCache = setmetatable({ }, { __mode = "k" })  -- spec -> { [key] = node set }

local function radiusPassives()
	local tree = build.spec.tree
	if not radiusPassiveCache[tree] then
		local found = { }
		for id, node in pairs(tree.nodes) do
			for _, line in ipairs(node.sd or { }) do
				local percent = line:lower():match(RADIUS_LINE)
				if percent then
					found[id] = (found[id] or 0) + tonumber(percent)
				end
			end
		end
		radiusPassiveCache[tree] = found
	end
	return radiusPassiveCache[tree]
end

-- The radius increase in effect for a calculation with this override (0 when none)
radiusIncrease = function(override)
	if not radiusModel.enabled then
		return 0
	end
	local total = 0
	for id, percent in pairs(radiusPassives()) do
		local node = build.spec.nodes[id]
		local on = node ~= nil and node.alloc
		for added in pairs(override and override.addNodes or { }) do
			on = on or added.id == id
		end
		for removed in pairs(override and override.removeNodes or { }) do
			on = on and removed.id ~= id
		end
		total = total + (on and percent or 0)
	end
	return total
end

local function enlargedRadiusEligible(item)
	return item and item.rarity ~= "UNIQUE" and item.rarity ~= "RELIC" and item.jewelRadiusIndex ~= nil
		and (item.baseName or ""):find("Time%-Lost") ~= nil
end

-- The nodes within a socket's radius `index` grown by `percent`, by PassiveTree.lua's rule: the
-- squared distance between the inner and outer bounds, no masteries, proxies, blighted or
-- group-less nodes, not the socket itself. At 0% it is PoB's own set.
local function enlargedNodes(socket, index, percent)
	local spec = build.spec
	enlargedCache[spec] = enlargedCache[spec] or { }
	local key = socket.id .. ":" .. index .. ":" .. percent
	if not enlargedCache[spec][key] then
		local info = data.jewelRadius[index]
		local scale = (1 + percent / 100) ^ 2
		local inner2, outer2 = info.innerSquared * scale, info.outerSquared * scale
		local set = { }
		for id, node in pairs(spec.tree.nodes) do
			if node.x and node.y and id ~= socket.id and not node.isBlighted and node.group and not node.isProxy
				and not node.group.isProxy and not node.isMastery then
				local dx, dy = node.x - socket.x, node.y - socket.y
				local d2 = dx * dx + dy * dy
				if d2 <= outer2 and inner2 <= d2 then
					set[id] = spec.nodes[id] or node
				end
			end
		end
		enlargedCache[spec][key] = set
	end
	return enlargedCache[spec][key]
end

-- Tolerant Equipment (MECH90; the coverage audit's never-on rows, MECH89's Handover step 2). PoB parses "Immune to
-- Bleeding if Equipped Helmet has higher Armour than Evasion Rating" and "Immune to Poison if Equipped Helmet has higher
-- Evasion Rating than Armour" (ModParser 5293-5294) to BleedImmune / PoisonImmune under Condition:
-- HelmetArmourHigherThanEvasion / HelmetEvasionHigherThanArmour, which nothing in PoB sets (checked: grep of both names
-- in vendor/PathOfBuilding-PoE2/src: ModParser's two lines and ModCache's parse only). Set here from the equipped helmet's
-- own Armour and Evasion (item.armourData: its base, local modifiers and quality; a what-if's helmet is already in
-- env.player.itemList), strictly higher, neither when equal or with no helmet. The immunity then reaches PoB's
-- Bleed / PoisonAvoidChance (CalcDefence 2001: 100 when immune), which the boss's Bleeds on you read. The game's stats
-- (26650308 Stats: immune_to_bleed_if_helmet_armour_higher_than_helmet_evasion, immune_to_bleeding_if_helmet_grants_
-- higher_armour_than_evasion and the two Poison / Evasion ones) carry the same two wordings; any source of them counts.
local function helmetConditions(env)
	local helmet = env.player and env.player.itemList and env.player.itemList["Helmet"]
	if not helmet or not helmet.armourData or not env.modDB then
		return
	end
	-- (as PoB's own ArmourOnHelmet / EvasionOnHelmet, CalcDefence 803-853: the item's value at the character's level)
	local armour = helmet:GetArmourDataValue("Armour", env.player.level)
	local evasion = helmet:GetArmourDataValue("Evasion", env.player.level)
	if armour > evasion then
		env.modDB:NewMod("Condition:HelmetArmourHigherThanEvasion", "FLAG", true, "Helmet")
	elseif evasion > armour then
		env.modDB:NewMod("Condition:HelmetEvasionHigherThanArmour", "FLAG", true, "Helmet")
	end
end

-- Radius damage transforms (COV49; the manager's ruling 20 Nov: COV-A's item, jewels.py lent): "Increases and
-- Reductions to <A> and <B> Damage in Radius are transformed to apply to <C> Damage" (game 26650308 Mods
-- JewelRadiusIncColdFreToLightning / IncLightningColdToFire / IncLightningFireToCold, stats
-- local_jewel_transform_damage_increases_from_*; spawn weight 0: a crafted line that Ancient Concentrated Liquid
-- Isolation (BaseItemTypes DistilledEmotionTimeLost10, a Delirium Liquid Emotion) adds to a Rare Time-Lost jewel,
-- Emerald -> Lightning, Ruby -> Fire, Sapphire -> Cold (poe2db's Jewels / Liquid Emotions pages, current). PoB parses
-- none of it (ModCache 8322-8324: nil), and for a Time-Lost jewel PoB never runs a per-node radius function anyway
-- (CalcSetup 220-238 copies its cached "also grant" lists and stops), so the line counted 0: an UNDERCOUNT for a build
-- with Lightning skills and Cold / Fire passives in the radius (and an overcount of the Cold / Fire it moves away).
-- Here, every passive in the jewel's radius (allocated ones are the ones PoB adds to the build) has its <A> and <B>
-- Damage increases and reductions (PoB's ColdDamage / FireDamage / LightningDamage INC, with their flags and tags:
-- "with Spells", "over time", conditions) moved to <C>: the same move PoB's own getSimpleConv makes for its other
-- "transformed" radius lines (ModParser.lua 29-49, 7093). Read this way, UNVERIFIED (no in-game test found; RESEARCH37
-- R37-15 kept all three, research/radius-transform-jewels-and-fissure-layouts.md): (a) lines naming another type or
-- "Elemental Damage" aren't moved (the line names two types), MEDIUM-LOW: the same result for a build dealing only <C>
-- (an Elemental increase already applies to it), so only a mixed-element build would need a "moved" row; (b) the
-- passives' Time-Lost "also grant" lines in the radius are moved too (they are increases on those passives),
-- MEDIUM-LOW, with a row for the lower reading, the passives' own stats only (radiusTransformBaseOnly,
-- bridge.radiusTransformBaseOnly); (c) two transforms on one passive move each increase once (the first jewel's),
-- MEDIUM: a move, not a copy, so no reading counts an increase twice (where it goes when two overlap is the open part).
-- The game's wording sets nothing else (checked: stat_descriptions text
-- via PoB's ModJewel.lua 360-362 and QueryMods.lua; patch notes: no hit for "transformed to apply", which is not
-- evidence of absence).
-- (META2, 13 Dec: LuaJIT's 200-local limit; tests/test_bridge_locals_limit.py) this section's own locals live in a
-- do-block; only its entry points used later are top-level locals.
local radiusTransforms
do
local RADIUS_TRANSFORM_LINE = "(%a+) and (%a+) damage in radius are transformed to apply to (%a+) damage"
local RADIUS_TRANSFORM_TYPES = { cold = "ColdDamage", fire = "FireDamage", lightning = "LightningDamage",
	physical = "PhysicalDamage", chaos = "ChaosDamage" }
local radiusTransformCache = setmetatable({ }, { __mode = "k" })
function radiusTransforms(item)
	local cached = radiusTransformCache[item]
	if cached ~= nil then
		return cached or nil
	end
	local found = { }
	for _, kind in ipairs({ "enchantModLines", "runeModLines", "implicitModLines", "explicitModLines" }) do
		for _, modLine in ipairs(item[kind] or { }) do
			local a, b, to = tostring(modLine.line or ""):lower():match(RADIUS_TRANSFORM_LINE)
			local from = a and { [RADIUS_TRANSFORM_TYPES[a] or ""] = true, [RADIUS_TRANSFORM_TYPES[b] or ""] = true }
			if from and RADIUS_TRANSFORM_TYPES[to] and (not item.CheckModLineVariant or item:CheckModLineVariant(modLine)) then
				from[""] = nil
				found[#found + 1] = { from = from, to = RADIUS_TRANSFORM_TYPES[to], line = modLine.line }
			end
		end
	end
	radiusTransformCache[item] = #found > 0 and found or false
	return #found > 0 and found or nil
end
end  -- (radiusTransforms' do-block)
local radiusTransformBaseOnly = false  -- (COV50) set only inside bridge.radiusTransformBaseOnly
local function applyRadiusTransforms(env, node, modList)
	if not env or not env.radiusJewelList or #env.radiusJewelList == 0 or not node or node.type == "Mastery" then
		return
	end
	local seen, moves
	for _, rad in ipairs(env.radiusJewelList) do
		if rad.item and rad.nodes and rad.nodes[node.id] and not (seen and seen[rad.item]) then
			seen = seen or { }
			seen[rad.item] = true
			for _, move in ipairs(radiusTransforms(rad.item) or { }) do
				moves = moves or { }
				moves[#moves + 1] = move
			end
		end
	end
	if not moves then
		return
	end
	local last = #modList
	if radiusTransformBaseOnly then
		-- (COV50, R37-15 (b)'s row) the passive's own stats only: CalcSetup's buildModListForNode adds node.modList first,
		-- then the Time-Lost jewels' cached "also grant" lists (CalcSetup 212 / 228-233)
		last = math.min(last, node.type ~= "Keystone" and #(node.modList or { }) or 0)
	end
	for i = 1, last do
		local mod = modList[i]
		if mod.type == "INC" and mod.value ~= 0 then
			for _, move in ipairs(moves) do
				if move.from[mod.name] then
					modList:NewMod(mod.name, "INC", -mod.value, mod.source, mod.flags, mod.keywordFlags, unpack(mod))
					modList:NewMod(move.to, "INC", mod.value, mod.source, mod.flags, mod.keywordFlags, unpack(mod))
					break
				end
			end
		end
	end
end
-- The item's radius damage transform lines, for bridge.radiusJewels (nil when none)
local function transformLines(item)
	local lines = { }
	for _, move in ipairs(radiusTransforms(item) or { }) do
		lines[#lines + 1] = move.line
	end
	return #lines > 0 and lines or nil
end
local wrappedNodeModList
local function installRadiusTransforms()
	local calcs = require("Modules.CalcBase")
	if calcs.buildModListForNode == wrappedNodeModList or not calcs.buildModListForNode then
		return
	end
	local original = calcs.buildModListForNode
	-- (MECHR20) CalcSetup 368-378 / 397 keep only the LAST JewelSmallPassiveSkillEffect on a node and scale only when
	-- Hulking Form's inc + that value is above 0: written for "increased" lines only. With a negative one present (the
	-- 1.0 "N% reduced Effect of Small Passive Skills in Radius", parsed above) the node is rebuilt at the SUM of every
	-- applicable value (the game adds increases and reductions): above 0 through PoB's own scaling, at or below 0 from
	-- the unscaled list. Nodes without a negative value: PoB's result untouched.
	local function smallPassiveEffectNet(env, node, modList, reuse, inc, ...)
		if node.type ~= "Normal" or node.isAttribute or node.ascendancyName then
			return modList
		end
		local last, sum, negative = 0, 0, false
		for _, mod in ipairs(modList) do
			if mod.name == "JewelSmallPassiveSkillEffect" then
				local applies, conditioned = true, false
				for _, tag in ipairs(mod) do
					if tag.type == "Condition" and tag.var and tag.var:match("^WeaponSet") then
						conditioned = true
						applies = tonumber(tag.var:match("(%d)")) == env.weaponSet
					end
				end
				if applies or not conditioned then
					last = mod.value
					sum = sum + mod.value
					negative = negative or mod.value < 0
				end
			end
		end
		if not negative then
			return modList
		end
		local net = (inc or 0) + sum
		if net > 0 then
			return original(env, node, reuse, net - last, ...)
		end
		local unscaled = original(env, node, reuse, -last, ...)
		local scaled = new("ModList")
		scaled:ScaleAddList(unscaled, math.max(0, 1 + net / 100))
		return scaled
	end
	wrappedNodeModList = function(env, node, reuse, inc, ...)
		local modList = original(env, node, reuse, inc, ...)
		if modList then
			modList = smallPassiveEffectNet(env, node, modList, reuse, inc, ...)
			applyRadiusTransforms(env, node, modList)
			-- (LOWLIFE1, 1.0.0 line 761: "The Beidat's Gaze, Beidat's Hand, and Beidat's Will Ascendancy Passive Skills
			-- each now reserve 33% of Maximum Life (previously 25%)") PoB's 0.5 tree reads 25 (ExtraLifeReserved,
			-- ModParser 5746 / CalcDefence 184): +8 on the node itself under the 1.0 rules, so every what-if (node_deltas,
			-- the ascendancy round) and PoB's own reserved-pool Low Life rule see it; a node already reading 33 gets nothing
			local name = node.dn
			if rules10_on() and (name == "Beidat's Gaze" or name == "Beidat's Hand" or name == "Beidat's Will") then
				for _, line in ipairs(node.sd or { }) do
					if line == "Reserves 25% of Life" then
						modList:NewMod("ExtraLifeReserved", "BASE", 8, "Tree:" .. name .. " (1.0)")
					end
				end
			end
		end
		return modList
	end
	calcs.buildModListForNode = wrappedNodeModList
end
-- (COV50, RESEARCH37 R37-15 (b)) The stats with the radius damage transforms moving only the passives' own stats, not
-- the Time-Lost jewels' "also grant" lines on them: the row for the lower reading. Two recalculations (on, then back).
function bridge.radiusTransformBaseOnly(args)
	radiusTransformBaseOnly = true
	local ok, err = pcall(recalc)
	local stats = ok and pickStats(build.calcsTab.mainOutput, args.fields) or nil
	radiusTransformBaseOnly = false
	recalc()
	if not ok then
		error(err)
	end
	return { stats = stats }
end

-- (SEARCH35; MECHB53's POE2T4809 / 4810, RESEARCH45 R45-8 HIGH / R45-9 MEDIUM-HIGH) A stat set whose own stats carry
-- base_deal_no_damage deals no damage in the game, but PoB maps no such stat and scores it ("Load Hailstorm Rounds" with
-- the crossbow's damage, and in Full DPS beside the firing skill). Per SET, never per skill: the flag sits on the first
-- set of a multi-set skill whose later sets carry the hits (Rolling Slam, Tempest Bell). A minion skill keeps its
-- damage: PoB reports its minion's (Raising / Summoning sets carry the flag; the minion deals the hits). Checked: the
-- Ballistas' "Ballista" sets carry it, their bolts are the separate Artillery / Siege BallistaProjectilePlayer effects
-- (no flag), so they keep their damage
local noDamageSetsOn = true  -- (bridge.setNoDamageSets: off only for a with / without probe or test)
local function noDamageSet(activeSkill, statSet)
	if not noDamageSetsOn or not statSet or (activeSkill and activeSkill.minion) then
		return false
	end
	return effectCarries({ statSets = { statSet } }, "base_deal_no_damage")
end
-- Full DPS (calcs.calcFullDPS skips a skill getActiveSkillCount calls not enabled): such a set adds nothing; its count
-- is kept (the other two callers, reservation in CalcDefence and Umbral Well in CalcPerform, read the count only)
local wrappedActiveSkillCount
local function installNoDamageSets()
	local calcs = require("Modules.CalcBase")
	if calcs.getActiveSkillCount == wrappedActiveSkillCount or not calcs.getActiveSkillCount then
		return
	end
	local original = calcs.getActiveSkillCount
	wrappedActiveSkillCount = function(activeSkill, ...)
		local count, enabled = original(activeSkill, ...)
		local effect = activeSkill and activeSkill.activeEffect
		local current = effect and effect.statSet and (effect.statSet.statSet
			or (effect.grantedEffect and effect.grantedEffect.statSets or { })[effect.statSet.index or 1])
		if enabled and current and noDamageSet(activeSkill, current) then
			return count, false
		end
		return count, enabled
	end
	calcs.getActiveSkillCount = wrappedActiveSkillCount
end

function bridge.setNoDamageSets(args)
	noDamageSetsOn = args.on ~= false
	recalc()
	return { on = noDamageSetsOn }
end

-- Installed before every bridge call: PoB defines calcs.initEnv again whenever it loads its
-- calculation modules (a new build's CalcsTab)
local wrappedInitEnv
installRadiusModel = function()
	bridge.installTimeless()  -- (TIMELESS1: conquered notables take the known or expected outcome)
	installRadiusTransforms()  -- (COV49: the radius damage transforms, above; PoB redefines it with CalcSetup too)
	installNoDamageSets()  -- (SEARCH35: no-damage stat sets out of Full DPS)
	local calcs = require("Modules.CalcBase")
	if calcs.initEnv == wrappedInitEnv or not calcs.initEnv then
		return
	end
	local initEnv = calcs.initEnv
	wrappedInitEnv = function(buildArg, mode, override, specEnv)
		local percent = build and buildArg == build and radiusIncrease(override) or 0
		local swapped = { }
		if percent > 0 then
			local entries = socketedJewels()
			-- (R10 MODEL23, TRAINFIX_12DEC (4)) a what-if into an EMPTY allocated socket: socketedJewels lists filled
			-- sockets only, so the jewel a what-if puts there read its base radius (an UNDERCOUNT of every Time-Lost
			-- jewel offered to an empty socket while the radius is enlarged; equipping it saw the larger one)
			local repId = override and type(override.repSlotName) == "string"
				and tonumber(override.repSlotName:match("^Jewel (%d+)$"))
			local repSocket = repId and build.spec.nodes[repId]
			if repSocket and repSocket.alloc and override.repItem then
				local listed = false
				for _, entry in ipairs(entries) do
					listed = listed or entry.socket == repSocket
				end
				if not listed then
					entries[#entries + 1] = { socket = repSocket, item = override.repItem }
				end
			end
			for _, entry in ipairs(entries) do
				local socket, item = entry.socket, entry.item
				if override and override.repSlotName == "Jewel " .. socket.id then
					item = override.repItem  -- the jewel a what-if puts there
				end
				if enlargedRadiusEligible(item) and socket.nodesInRadius then
					local index = item.jewelRadiusIndex
					swapped[#swapped + 1] = { socket.nodesInRadius, index, socket.nodesInRadius[index] }
					socket.nodesInRadius[index] = enlargedNodes(socket, index, percent)
				end
			end
		end
		-- (COV44) an item's Necromantic Talisman: node 39935 in spec.allocNodes for this call (grantedTalismanNode)
		local talisman = build and buildArg == build and grantedTalismanNode(override)
		if talisman then
			build.spec.allocNodes[39935] = talisman
		end
		-- (FIXUP8) a Wand beside a Bow under Arcane Archery: its mods at x0.5 for this call (bridge.arcaneArcheryWand)
		local wandUndo = build and buildArg == build and bridge.arcaneArcheryWand(override) or nil
		-- Put PoB's own node sets back whatever happens, and pass every result through
		local function restore(ok, ...)
			for i = #swapped, 1, -1 do
				swapped[i][1][swapped[i][2]] = swapped[i][3]
			end
			if talisman then
				build.spec.allocNodes[39935] = nil
			end
			if wandUndo then
				wandUndo()
			end
			if not ok then
				error((...), 0)
			end
			return ...
		end
		-- (COV43) the character rune slots' Runes, for setAugmentCounts' RunesInEquipment
		local function tagRunes(env, ...)
			if type(env) == "table" and build and buildArg == build then
				env.bridgeCharacterRunes = characterRuneCount(override)
				-- (GGG5) the Expedition's endgame Boons under the 1.0 rules (BRIDGE_R10.addEndgameBoons, above)
				BRIDGE_R10.addEndgameBoons(env, build.configTab and build.configTab.input)
				helmetConditions(env)  -- (MECH90: Tolerant Equipment)
				-- (MECHC72; COV64 via the manager 27 Nov 19:55) Gem Studded (Gemling Legionnaire, node 30996): "For each
				-- colour of Socketed Support Gem that is most numerous, gain: Red ... Blue ... Green ...". On a tie PoB's
				-- elseif chain (CalcSetup 2155-2162) sets one colour only (Red before Green before Blue); the line's "for
				-- each colour" gives every tied colour. Every colour whose count (PoB's Red / Green / BlueSupportGems
				-- multipliers, the same counts) equals the highest, above 0, gets its MostNumerous condition; no support
				-- socketed: PoB's own choice kept. Inline here: no new main-chunk local (the 200-local limit).
				local counted = env.modDB and env.modDB.multipliers
				if counted then
					local tally = { Red = counted.RedSupportGems or 0, Green = counted.GreenSupportGems or 0,
						Blue = counted.BlueSupportGems or 0 }
					local top = math.max(tally.Red, tally.Green, tally.Blue)
					if top > 0 then
						for colour, n in pairs(tally) do
							if n == top then
								env.modDB.conditions["MostNumerous" .. colour .. "SocketedSupports"] = true
							end
						end
					end
				end
				-- (POBA3D, conditions.chill_magnitude's note) the Chill's magnitude on the boss: with the tool's
				-- mechChillMagnitude input, PoB's "Base" ChillBase 30 (CalcSetup 86, scaled by the main skill's Chill
				-- magnitude modifiers in CalcPerform's ailment loop) becomes a ChillOverride of the build's own magnitude
				-- (not scaled again: the modifiers are in it), same tags; CurrentChill still takes the larger of every
				-- source and PoB's MaximumChill caps it. No input: PoB's own reading.
				local chillInput = build.configTab and build.configTab.input
					and tonumber(build.configTab.input["mechChillMagnitude"])
				local chillList = chillInput and chillInput > 0 and env.modDB and env.modDB.mods and env.modDB.mods.ChillBase
				if chillList then
					for i = #chillList, 1, -1 do
						local mod = chillList[i]
						if mod.source == "Base" and mod.type == "BASE" then
							table.remove(chillList, i)
							env.modDB:NewMod("ChillOverride", "BASE", chillInput, "Chill (the build's hits)", mod.flags,
								mod.keywordFlags, unpack(mod))
						end
					end
				end
				-- (POBAFIX2; the manager's item (6) from POBA1's probe POE2T18031, an OVERCOUNT) a Warcry socketed in a
				-- Ferocious Roar group is used only through the Roar (a Meta skill: R33-4, one count a press), and the Roar
				-- needs a Talisman (its weaponTypes). With no Talisman in either weapon set the Roar is never used, yet
				-- PoB's warcry loop (CalcOffence 3459-3640) walks every active skill by name, so its Infernal Cry still
				-- gave 35% Empowered uptime (ExertedAttackUptimeRatio 34.9 with the Roar disabled; 0 without the group),
				-- which our layer never took back (Assumptions.empowered_uses reads that group at 0 uses). Now the
				-- group's other skills leave env.player.activeSkillList when neither set (Weapon 1 / 2, their Swap slots)
				-- holds a weapon the Roar takes; the Roar itself stays (PoB's own disabled row), and the main skill is
				-- never removed. A Talisman on either set keeps everything as before (PoB moves the group to that set).
				-- Inline here: no new main-chunk local.
				if env.player and env.player.activeSkillList then
					local heldTypes, deadGroups = { }, { }
					local slots = build.itemsTab and build.itemsTab.slots or { }
					local items = build.itemsTab and build.itemsTab.items or { }
					for _, slotName in ipairs({ "Weapon 1", "Weapon 2", "Weapon 1 Swap", "Weapon 2 Swap" }) do
						local slot = slots[slotName]
						local item = slot and slot.selItemId and slot.selItemId ~= 0 and items[slot.selItemId] or nil
						if item and item.base and item.base.weapon and item.base.type then
							heldTypes[item.base.type] = true
						end
					end
					for _, activeSkill in ipairs(env.player.activeSkillList) do
						local effect = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
						if effect and effect.name == "Ferocious Roar" and effect.weaponTypes and activeSkill.socketGroup then
							local usable = false
							for weaponType in pairs(effect.weaponTypes) do
								usable = usable or heldTypes[weaponType] == true
							end
							if not usable then
								deadGroups[activeSkill.socketGroup] = activeSkill
							end
						end
					end
					if next(deadGroups) then
						for i = #env.player.activeSkillList, 1, -1 do
							local activeSkill = env.player.activeSkillList[i]
							local roar = activeSkill.socketGroup and deadGroups[activeSkill.socketGroup]
							if roar and activeSkill ~= roar and activeSkill ~= env.player.mainSkill then
								table.remove(env.player.activeSkillList, i)
							end
						end
					end
				end
				-- (R10 GEMR15, r10_gemr1.FROZEN_VORTEX's note; an OVERCOUNT, POE2T31288 / 31290) Frozen Vortex's granted
				-- vortex (TriggeredFrozenVortexPlayer) is typed ChillingArea, and CalcPerform's chill loop marks the enemy
				-- Chilled for any such active skill: Ice Nova's "more vs Chilled" fired from the support alone (its hit
				-- 183.12 -> 219.52). The vortex exists only where a Shatter makes one (our model scores it), never as a
				-- skill PoB runs: it leaves the list. Inline here: no new main-chunk local.
				if env.player and env.player.activeSkillList then
					for i = #env.player.activeSkillList, 1, -1 do
						local vortex = env.player.activeSkillList[i]
						local granted = vortex.activeEffect and vortex.activeEffect.grantedEffect
						if granted and granted.id == "TriggeredFrozenVortexPlayer" and vortex ~= env.player.mainSkill then
							table.remove(env.player.activeSkillList, i)
						end
					end
				end
				-- (COV44's own setter of the same two Helmet conditions was here; removed when MECH90's helmetConditions
				-- landed in train 91: one setter)
				-- (MECHB85) a group's SkillData again on every skill copy: Full DPS's accelerated re-build wiped it
				local calcsModule = require("Modules.CalcBase")
				if calcsModule.bridgeGroupSkillData and env.player then
					for _, activeSkill in ipairs(env.player.activeSkillList or { }) do
						calcsModule.bridgeGroupSkillData(activeSkill)
					end
				end
			end
			return env, ...
		end
		return restore(pcall(function() return tagRunes(initEnv(buildArg, mode, override, specEnv)) end))
	end
	calcs.initEnv = wrappedInitEnv
end

-- The passives with a radius increase, the one in effect, and the model's switch (`enabled`)
function bridge.radiusModel(args)
	if args and args.enabled ~= nil and radiusModel.enabled ~= (args.enabled and true or false) then
		radiusModel.enabled = args.enabled and true or false
		recalc()  -- the committed numbers follow the switch
	end
	local passives = { }
	for id, percent in pairs(radiusPassives()) do
		local node = build.spec.tree.nodes[id]
		passives[#passives + 1] = { id = id, name = node.dn, ascendancy = node.ascendancyName, percent = percent }
	end
	table.sort(passives, function(a, b) return a.id < b.id end)
	return { enabled = radiusModel.enabled, increase = radiusIncrease(nil), passives = passives }
end

-- Test support: a socket's node set for radius `index` grown by `percent`, as the model computes it
function bridge.enlargedRadius(args)
	local socket = nodeById(args.socket)
	local ids = { }
	for id in pairs(enlargedNodes(socket, args.index, args.percent or 0)) do
		ids[#ids + 1] = id
	end
	table.sort(ids)
	local base = { }
	for id in pairs(socket.nodesInRadius and socket.nodesInRadius[args.index] or { }) do
		base[#base + 1] = id
	end
	table.sort(base)
	return { ids = ids, base = base }
end

-- Socketed radius jewels: the radius, the nodes in it, the allocated nodes it changes, the nodes the
-- tree holds only through it, and where the radius sits (the socket, or a keystone for From Nothing).
-- A radius the custom model enlarges also gives `enlarged` (percent, radius and the extra passives).
function bridge.radiusJewels()
	local spec = build.spec
	local allowed = unconnectedAllowed()
	local connectedOnlyThrough = { }
	local check = bridge.treeCheck()
	for _, id in ipairs(check.unconnected) do
		connectedOnlyThrough[id] = allowed[id]
	end
	local list = { }
	for _, entry in ipairs(socketedJewels()) do
		local item, socket = entry.item, entry.socket
		local traits = jewelTraits(item)
		if traits.radius then
			local centres = traits.keystones or { socket.id }
			local inRadius, affected = { }, { }
			for _, centreId in ipairs(centres) do
				local centre = centreId == socket.id and socket or spec.tree.nodes[centreId]
				for id in pairs(centre.nodesInRadius and centre.nodesInRadius[item.jewelRadiusIndex] or { }) do
					local node = spec.nodes[id]
					if node then
						inRadius[#inRadius + 1] = id
						if node.alloc then
							affected[#affected + 1] = id
						end
					end
				end
			end
			table.sort(inRadius)
			table.sort(affected)
			local through = { }
			for id, source in pairs(connectedOnlyThrough) do
				if source == socket.id or (traits.keystones and isValueInArray(traits.keystones, source)) then
					through[#through + 1] = id
				end
			end
			table.sort(through)
			local enlarged
			local percent = radiusIncrease(nil)
			if percent > 0 and enlargedRadiusEligible(item) and socket.nodesInRadius then
				local base = socket.nodesInRadius[item.jewelRadiusIndex] or { }
				local extra = { }
				for id, node in pairs(enlargedNodes(socket, item.jewelRadiusIndex, percent)) do
					if not base[id] then
						extra[#extra + 1] = id
						inRadius[#inRadius + 1] = id
						if node.alloc then
							affected[#affected + 1] = id
						end
					end
				end
				table.sort(extra)
				table.sort(inRadius)
				table.sort(affected)
				local scale = 1 + percent / 100
				enlarged = {
					percent = percent, outer = traits.radius.outer * scale, inner = traits.radius.inner * scale,
					extra = extra,
				}
			end
			-- (TIMELESS1) its allocated conquered notables and how each is scored: "known" (the game showed it) or
			-- "expected" (LOW: the average over the possible notables; bridge.timelessRange gives the best / worst rows)
			local timeless
			if traits.conquers then
				local scored = { }
				for _, id in ipairs(affected) do
					local node = spec.nodes[id]
					if node and node.timeless then
						scored[#scored + 1] = { id = id, mode = node.timeless, name = node.dn }
					end
				end
				timeless = { on = bridge.timelessState.on, notables = scored,
					label = "seed effects unproven: the average over the possible replacement notables (TIMELESS1-2, LOW)" }
			end
			list[#list + 1] = {
				timeless = timeless,
				socket = socket.id, name = item.title or item.name, base = item.baseName,
				radius = traits.radius, centres = centres, inRadius = inRadius, affected = affected,
				unconnected = through, allowsUnconnected = traits.unconnected or (traits.keystones and true) or nil,
				conquers = traits.conquers, enlarged = enlarged,
				transforms = transformLines(item),  -- (COV49: its radius damage transforms, applyRadiusTransforms)
			}
		end
	end
	return { jewels = list }
end

-- What each jewel (item text) does to the tree, for the search to classify candidates without a
-- hand-made list: { traits = [{ radius, unconnected, keystones, classStart, conqueredBy, ... }] }
function bridge.jewelTraits(args)
	local traits = { }
	for i, raw in ipairs(args.raws or { }) do
		local item = makeItem(raw)
		local entry = jewelTraits(item)
		entry.variants = item.variantList and #item.variantList or 0
		traits[i] = entry
	end
	return { traits = traits }
end

-- Classes and their ascendancies, as named in the passive tree
function bridge.classes()
	local classes = { }
	for _, class in pairs(build.spec.tree.classes) do
		local ascendancies = { }
		for _, ascend in pairs(class.classes) do
			if ascend.name ~= "None" then
				ascendancies[#ascendancies + 1] = ascend.name
			end
		end
		table.sort(ascendancies)
		classes[class.name] = ascendancies
	end
	return classes
end

function bridge.setClass(args)
	local spec = build.spec
	local classId = spec.tree.classNameMap[args.className]
	if not classId then
		error("unknown class " .. tostring(args.className))
	end
	spec:SelectClass(classId)
	if args.ascendancy then
		local found
		for ascendId, ascend in pairs(spec.curClass.classes) do
			if ascend.name == args.ascendancy then
				found = ascendId
			end
		end
		if not found then
			error("unknown ascendancy " .. tostring(args.ascendancy) .. " for " .. args.className)
		end
		spec:SelectAscendClass(found)
	end
	recalc()
	return bridge.summary()
end

function bridge.setLevel(args)
	build.characterLevel = math.min(math.max(args.level, 1), 100)
	build.characterLevelAutoMode = false
	recalc()
	return bridge.summary()
end

-- Add a socket group from PoB's skill text format ("Fireball 20/0 1" per line), optionally
-- making it the main skill and/or counting it toward Full DPS
-- (FIXUP6, MECHR8's find) PoB's paste parser (SkillsTab:FindSkillGem) calls a name two gems share "Ambiguous" and leaves
-- the gem without data, so 'Rending Dash 20/0 1' (SkillGemRendingDash and the unique's SkillGemUniqueRendingDash) gave
-- an EMPTY group. A line naming a shared gem gets PoB's own 'skillId:<id> ' prefix (SkillsTab:PasteSocketGroup reads
-- it) with the gem setGroup's gemByName picks (the socketable one first). Set once gemByName exists (below)
-- (FIXUP7, AUDIT100 A67-396: bridge.* fields, not top-level locals: test_bridge_locals_limit's 195)
function bridge.disambiguatePaste(text)
	if type(text) ~= "string" or not bridge.pasteGemByName or not (build.data and build.data.gems) then
		return text
	end
	local lines = { }
	for line in (text .. "\n"):gmatch("([^\r\n]*)\r?\n") do
		local nameSpec = not line:match("^skillId:") and line:match("^([ %a':]+) %d+/%d+")
		if nameSpec then
			local shared = 0
			for _, gemData in pairs(build.data.gems) do
				if gemData.name == nameSpec then
					shared = shared + 1
				end
			end
			local picked = shared > 1 and bridge.pasteGemByName(nameSpec)
			if picked and picked.grantedEffectId and data.skills[picked.grantedEffectId]
					and data.skills[picked.grantedEffectId].baseTypeName == nameSpec then
				line = "skillId:" .. picked.grantedEffectId .. " " .. line
			end
		end
		lines[#lines + 1] = line
	end
	return table.concat(lines, "\n")
end

function bridge.addSkillGroup(args)
	local skillsTab = build.skillsTab
	local before = #skillsTab.socketGroupList
	skillsTab:PasteSocketGroup(bridge.disambiguatePaste(args.text))
	if #skillsTab.socketGroupList == before then
		error("PoB parsed no gems from: " .. args.text)
	end
	local group = skillsTab.socketGroupList[#skillsTab.socketGroupList]
	group.includeInFullDPS = args.fullDPS and true or nil
	if args.main then
		build.mainSocketGroup = #skillsTab.socketGroupList
	end
	recalc()
	return bridge.summary()
end

-- Check gem names against PoB's gem data
function bridge.findGems(args)
	local found = { }
	for _, name in ipairs(args.names) do
		-- PoB also matches abbreviations, so callers should check the returned name
		local err, gemData = build.skillsTab:FindSkillGem(name)
		found[name] = gemData and gemData.name or err
	end
	return found
end

-- Add an item from its text and let PoB equip it in the matching slot
function bridge.addItem(args)
	local raw = args.raw
	if args.unique then
		local item = main.uniqueDB.list[args.unique]
		if not item then
			error("unknown unique " .. args.unique)
		end
		raw = item.raw
	end
	build.itemsTab:CreateDisplayItemFromRaw(raw)
	if not build.itemsTab.displayItem then
		error("PoB could not parse item: " .. tostring(raw))
	end
	build.itemsTab:AddDisplayItem()
	recalc()
	return bridge.equipped()
end

-- The item in a slot, if any
local function slotItem(slotName)
	local slot = build.itemsTab.slots[slotName]
	if not slot then
		error("unknown item slot " .. tostring(slotName))
	end
	return slot, slot.selItemId and slot.selItemId ~= 0 and build.itemsTab.items[slot.selItemId] or nil
end

-- Drop an item from the build's item list unless another slot still uses it, so long searches
-- don't pile up thousands of replaced items
local function forgetItem(item)
	if not item then
		return
	end
	for _, slot in pairs(build.itemsTab.slots) do
		if slot.selItemId == item.id then
			return
		end
	end
	build.itemsTab.items[item.id] = nil
	for index, id in ipairs(build.itemsTab.itemOrderList) do
		if id == item.id then
			table.remove(build.itemsTab.itemOrderList, index)
			break
		end
	end
end

-- Flask and charm slots count only while active (the GUI's checkbox); the item set keeps the flag
-- for the export
local function setSlotActive(slotName, active)
	local slot = build.itemsTab.slots[slotName]
	slot.active = active
	build.itemsTab.activeItemSet[slotName].active = active
	if slot.controls and slot.controls.activate then
		slot.controls.activate.state = active
	end
end

-- (PARSE10, 16 Dec 2026; real PoB POE2T31105) A re-equipped slot's ITEM-GRANTED skill groups keep their settings.
-- Every equip gives the item a new PoB id (ItemsTab:AddItem: the lowest unused), and a granted skill's group is keyed by
-- its source "Item:<id>:<name>" (Item.lua 2759, set in AddItem's BuildModList) + slot + skill: CalcSetup (MAIN mode,
-- 1880-1935) restores a removed group's saved state (Full DPS ticked, supports, label, count) only under the SAME key
-- (removedSocketGroupList; saved at 2083-2090). So with a fresh id the group came back with PoB's defaults: Full DPS off
-- and its supports gone. POE2T31105 (Fangs of Agnar main, 5 equips alternating ids 1 / 2): FullDPS 200.70 / 0 / 532.55 /
-- 0 / 200.70, its group "Item:2" fullDPS false; the zero followed the id, not the item's lines. In Full DPS scoring
-- (every real search) a granted main then dropped out of FullDPS (its damage lost while another group stays in, an
-- UNDERCOUNT; else objective.main_dps's fallback), and a granted group's supports were lost. Fix: the old item's granted
-- groups' state is seeded under the new item's key before the recalculation (PoB's own restore path), and the main
-- group follows its skill. A no-recalc equip (a trial's chain) keeps its carry for the slot's next equip.
bridge.granted = { }  -- (PARSE10; TRAIN185: a bridge field, not a top-level local: the bridge is near LuaJIT's 200-local limit, test_poba3 pins the count)
bridge.granted.fields = { "label", "enabled", "includeInFullDPS", "groupCount", "set1", "set2", "mainActiveSkill",
	"mainActiveSkillCalcs" }
bridge.granted.pending = { }  -- (slot name -> the carried states of an equip whose recalculation hasn't run yet)

function bridge.granted.carry(slotName, old)
	local carried = { }
	if old then
		for index, group in ipairs(build.skillsTab.socketGroupList) do
			local first = group.gemList and group.gemList[1]
			if group.sourceItem == old and group.slot == slotName and first and first.skillId then
				local state = { gemList = { } }
				for _, field in ipairs(bridge.granted.fields) do
					state[field] = group[field]
				end
				for i = 2, #group.gemList do  -- (the supports, as CalcSetup's cacheGrantedSkillGroupState copies them)
					local support = copyTable(group.gemList[i], true)
					support.displayEffect, support.supportEffect = nil, nil
					table.insert(state.gemList, support)
				end
				carried[#carried + 1] = { skillId = first.skillId, state = state, main = build.mainSocketGroup == index }
			end
		end
	end
	if #carried == 0 and bridge.granted.pending[slotName] then
		carried = bridge.granted.pending[slotName]  -- (the old item came in by a no-recalc equip: its groups aren't built)
	end
	return carried
end

function bridge.granted.seed(slotName, item, carried)
	local skillSet = build.skillsTab.skillSets and build.skillsTab.skillSets[build.skillsTab.activeSkillSetId]
	if not skillSet or not item or #carried == 0 then
		return
	end
	skillSet.removedSocketGroupList = skillSet.removedSocketGroupList or { }
	for _, c in ipairs(carried) do
		local key = item.modSource .. "\0" .. slotName .. "\0" .. c.skillId  -- (CalcSetup's getGrantedSkillGroupKey)
		-- (AUDIT100 A67-388, an OVERCOUNT risk) OVERWRITTEN, never kept: PoB leaves older saves under "Item:<id>:<name>"
		-- keys, and with ids alternating a kept one restored an OLDER state over the search's later change (Full DPS
		-- or enabled switched off on purpose came back on: POE2T30502). The carried state is the current one.
		-- (PARSE19, TRAIN185's test_the_reverse_meta_trial_...: 'Common.lua:497: stack overflow') the fields only, never
		-- a deep copy of c.state (copyTable without noRecurse): that recursed into the carried supports, whose gemData / grantedEffect tables
		-- point back into PoB's data. As CalcSetup's cacheGrantedSkillGroupState: the field values as they are, each
		-- support a shallow copy
		local state = copyTable(c.state, true)
		state.gemList = { }
		for i, support in ipairs(c.state.gemList) do
			state.gemList[i] = copyTable(support, true)
		end
		skillSet.removedSocketGroupList[key] = state
	end
end

-- After the recalculation: the main group follows its granted skill to the new item's group; true if it moved
function bridge.granted.followMain(slotName, item, carried)
	for _, c in ipairs(carried) do
		if c.main then
			for index, group in ipairs(build.skillsTab.socketGroupList) do
				local first = group.gemList and group.gemList[1]
				if group.sourceItem == item and group.slot == slotName and first and first.skillId == c.skillId then
					if build.mainSocketGroup ~= index then
						build.mainSocketGroup = index
						return true
					end
					return false
				end
			end
		end
	end
	return false
end

-- Commit an item into a specific slot (or empty it when `raw` is absent), then recalculate fully.
-- `active` switches a flask or charm slot on or off. `recalc = false` leaves the recalculation to the next equip.
-- (FIXUP3; ITEMS20's find via the manager 16 Dec 08:58: an OVERCOUNT in delivered builds) PoB's calculation counts every
-- slot's item (CalcSetup's item loop); only its what-if override drops the off hand under a two-hander (CalcSetup
-- 1228-1239), and only its UI keeps an off hand PoB's own slot rule refuses (ItemsTab:IsItemValidForSlot 2698-2722: a
-- Shield / Focus / Sceptre / one-hander beside a one-hander or Unarmed, a Quiver with a Bow, the Giant's Blood /
-- Instruments of Power / Lord of the Wilds pairs). A plain SetSelItemId kept both: real PoB POE2T30327, Oak Greathammer
-- equipped over a Slim Mace with a Braced Tower Shield held: Armour 550 and Block 50 kept (the what-if read 0 / 0). So an
-- equip into Weapon 1 (or 1 Swap) sets aside the paired off hand that rule refuses (cleared), and an off hand the rule
-- refuses under the held weapon is set aside instead of equipped. A set-aside off hand comes back when Weapon 1 holds a
-- weapon it may go with again and the off hand is still empty (restored), so an item trial's put-back restores it; an
-- explicit equip into the off hand drops it. Both are in the reply (state.Build.equip keeps its own list in step).
-- (bridge.offhandStash and bridge.offhandRule: fields, not top-level locals: the main chunk is at the 200-local limit)
-- (FIXUP8; MECHR18's find via the manager 17 Dec 05:51, an UNDERCOUNT: the keystone could never be used) Arcane Archery,
-- the 1.0 keystone (tree node 55208; 1.0 KeywordPopups ArcaneArchery: "You can equip a Wand while wielding a Bow" /
-- "50% less bonuses gained from Equipped Wand"; the 1.0.0 patch note, line 833, says "50% reduced": the same x0.5 while
-- nothing else changes the wand's bonuses: wand_mod_effect_+% ("#% increased / reduced bonuses gained from Equipped
-- Wand") and its virtual twin have no carrier, nor has can_equip_wand_with_bow (checked: 1.0 game-27434897 Stats.json
-- ids holding "wand"; Mods / PassiveSkills / GrantedEffectStatSets(PerLevel) / BuffDefinitions / SoulCoreStats; poe2db
-- not consulted: UNVERIFIED there). PoB parses neither line, and its slot rule
-- (ItemsTab:IsItemValidForSlot 2712-2713) takes only a Quiver beside a Bow, so offhandRule set the Wand aside.
-- (1) While the build holds the keystone, a Wand is valid in the off hand of a Bow (each weapon set).
-- (2) The Wand's modifiers count at x0.5 (bridge.arcaneArcheryWand, from wrappedInitEnv), each through PoB's own
--     ScaleAddMod (+levels floored, other values truncated: PoB's rounding for scaled item mods; the game's rounding
--     UNVERIFIED). The Wand's granted skill (its implicit "Grants Skill") keeps its level (UNVERIFIED whether the game
--     counts a granted skill among the "bonuses"; MEDIUM: a skill is no numeric bonus).
-- PoB gives a Wand no attack data (Bases/wand.lua: no `weapon` table; Item.lua 2501), so beside a Bow it is neither
-- dual wielding (CalcPerform 355) nor an off hand that disables a bow skill (CalcActiveSkill 559): nothing else to undo.
function bridge.arcaneArcheryOn(override)
	local spec = build and build.spec
	local function named(node)
		return type(node) == "table" and node.dn == "Arcane Archery"
	end
	if override and override.removeNodes then
		for node in pairs(override.removeNodes) do
			if named(node) or (spec and spec.nodes and named(spec.nodes[node])) then
				return false
			end
		end
	end
	if override and override.addNodes then
		for node in pairs(override.addNodes) do
			if named(node) then
				return true
			end
		end
	end
	for _, node in pairs(spec and spec.allocNodes or { }) do
		if named(node) then
			return true
		end
	end
	return false
end

function bridge.installArcaneArchery()
	local class = common and common.classes and common.classes["ItemsTab"]
	local valid = class and class.IsItemValidForSlot
	if not valid or class.ledgerArcaneArchery then
		return
	end
	class.ledgerArcaneArchery = true
	class.IsItemValidForSlot = function(self, item, slotName, itemSet, ...)
		local main = ({ ["Weapon 2"] = "Weapon 1", ["Weapon 2 Swap"] = "Weapon 1 Swap" })[slotName]
		if main and item and item.type == "Wand" then
			local set = itemSet or self.activeItemSet or { }
			local slot = set[main] or self.slots[main]
			local id = slot and slot.selItemId
			local held = id and id ~= 0 and self.items[id] or nil
			if held and held.base and held.base.type == "Bow" and bridge.arcaneArcheryOn() then
				return true
			end
		end
		return valid(self, item, slotName, itemSet, ...)
	end
end

-- Called by wrappedInitEnv before PoB's initEnv: each weapon set whose main hand is a Bow and off hand a Wand, under
-- the keystone, has the Wand's mod list read at x0.5 for this one call. Returns the undo (or nil).
function bridge.arcaneArcheryWand(override)
	local tab = build and build.itemsTab
	if not tab or not bridge.arcaneArcheryOn(override) then
		return nil
	end
	local function held(name)
		if override and override.repSlotName == name then
			return override.repItem
		end
		local slot = tab.slots[name]
		local id = slot and slot.selItemId
		return id and id ~= 0 and tab.items[id] or nil
	end
	local undo = { }
	for _, pair in ipairs({ { "Weapon 1", "Weapon 2" }, { "Weapon 1 Swap", "Weapon 2 Swap" } }) do
		local bow, wand = held(pair[1]), held(pair[2])
		if bow and bow.base and bow.base.type == "Bow" and wand and wand.type == "Wand"
				and rawget(wand, "GetActiveModListForSlotNum") == nil and wand.GetActiveModListForSlotNum then
			local read = wand.GetActiveModListForSlotNum
			wand.GetActiveModListForSlotNum = function(self, ...)
				local scaled = new("ModList")
				for _, mod in ipairs(read(self, ...) or { }) do
					if tostring(mod.name):match("^Multiplier:QualityOn") then
						scaled:AddMod(mod)  -- (the slot's quality count, not a bonus)
					else
						scaled:ScaleAddMod(mod, 0.5)
					end
				end
				return scaled
			end
			undo[#undo + 1] = wand
		end
	end
	if #undo == 0 then
		return nil
	end
	return function()
		for _, wand in ipairs(undo) do
			wand.GetActiveModListForSlotNum = nil
		end
	end
end

function bridge.offhandRule(args)
	local stash = bridge.offhandStash or { }
	bridge.offhandStash = stash
	local tab = build.itemsTab
	local function valid(item, name)
		return tab:IsItemValidForSlot(item, name, tab.activeItemSet) and true or false
	end
	local changes = { cleared = { }, restored = { }, undo = { } }
	local offName = ({ ["Weapon 1"] = "Weapon 2", ["Weapon 1 Swap"] = "Weapon 2 Swap" })[args.slot]
	local isOff = args.slot == "Weapon 2" or args.slot == "Weapon 2 Swap"
	local name = offName or (isOff and args.slot) or nil
	if not name then
		return changes
	end
	local off = tab.slots[name]
	local held = off and off.selItemId and off.selItemId ~= 0 and tab.items[off.selItemId] or nil
	if isOff then
		if stash[name] and stash[name] ~= held then
			forgetItem(stash[name])
		end
		stash[name] = nil
	end
	if held and not valid(held, name) then
		off:SetSelItemId(0)
		stash[name] = held
		changes.cleared[name] = held.raw or true
		changes.undo[#changes.undo + 1] = function() off:SetSelItemId(held.id); stash[name] = nil end
	elseif not held and offName and stash[name] and tab.items[stash[name].id] == stash[name]
			and valid(stash[name], name) then  -- (FIXUP4, A67-384: only the very item, still in this build's list)
		local back = stash[name]
		off:SetSelItemId(back.id)
		stash[name] = nil
		changes.restored[name] = back.raw or true
		changes.undo[#changes.undo + 1] = function() off:SetSelItemId(0); stash[name] = back end
	end
	return changes
end

-- (FIXUP4, AUDIT99 A67-385) every set-aside off hand whose slot is empty and that PoB's slot rule now allows comes back
-- (offhandRule's restore, after a recalculation: bridge.equip)
function bridge.offhandRestore()
	local stash = bridge.offhandStash or { }
	local tab = build.itemsTab
	local changes = { restored = { }, undo = { } }
	for name, back in pairs(stash) do
		local off = tab.slots[name]
		local empty = off and not (off.selItemId and off.selItemId ~= 0)
		if empty and tab.items[back.id] == back and tab:IsItemValidForSlot(back, name, tab.activeItemSet) then
			off:SetSelItemId(back.id)
			stash[name] = nil
			changes.restored[name] = back.raw or true
			changes.undo[#changes.undo + 1] = function() off:SetSelItemId(0); stash[name] = back end
		end
	end
	return changes
end

function bridge.equip(args)
	local slot, old = slotItem(args.slot)
	local carried = { }
	if args.raw then
		-- (PARSE2) an unknown base raises here, before the slot changes: the old item stays (makeItem's note)
		local item = makeItem(args.raw, "equip " .. tostring(args.slot))
		carried = bridge.granted.carry(args.slot, old)  -- (PARSE10: the note above)
		build.itemsTab:AddItem(item, true)
		slot:SetSelItemId(item.id)
		bridge.granted.seed(args.slot, item, carried)
	else
		slot:SetSelItemId(0)
	end
	local paired = bridge.offhandRule(args)  -- (FIXUP3: the off hand a two-hander can't hold, offhandRule's note)
	local function pairedReply(reply)
		if next(paired.cleared) then
			reply.cleared = setmetatable(paired.cleared, { __jsontype = "object" })
		end
		if next(paired.restored) then
			reply.restored = setmetatable(paired.restored, { __jsontype = "object" })
		end
		return reply
	end
	-- (JEWEL2) The item's jewel sockets open or close with it, as ItemSlotControl:Populate sets them (only a load runs it).
	-- Before, facts and sourceLines missed a jewel socketed during a search and kept reading one whose item was swapped
	-- away, while PoB's calculation (CalcSetup's jewelSocketCount check) had it right: probe POE2T7937
	local function openSockets(item)
		local jewelSockets = item and item.jewelSocketCount or 0
		for i, jewelSocket in ipairs(slot.jewelSocketList or { }) do
			jewelSocket.inactive = i > jewelSockets
		end
	end
	local equipped = slot.selItemId > 0 and build.itemsTab.items[slot.selItemId]
	openSockets(equipped)
	local wasActive = slot.active
	if args.active ~= nil then
		setSlotActive(args.slot, args.active and args.raw ~= nil)
	end
	if args.recalc == false then
		forgetItem(old)
		bridge.granted.pending[args.slot] = #carried > 0 and carried or nil  -- (PARSE10: for the slot's next equip)
		-- (PERF23) The caller's next call is another equip, whose recalculation covers this change too: Build's
		-- real trials of item candidates put the old item back between two trials (builder/search/state.py)
		return pairedReply({ seconds = 0, stats = setmetatable({ }, { __jsontype = "object" }) })
	end
	bridge.granted.pending[args.slot] = nil
	local start = os.clock()
	-- (PARSE2, the manager 13 Dec 16:37: a failed recalculation is THAT CANDIDATE failing) the old item goes back
	-- before the error is raised, so PoB is left as it was, with its good numbers (state.Build.call counts the error
	-- and scores the candidate as invalid)
	local ok, err = pcall(recalc)
	if ok and next(bridge.offhandStash or { }) then
		-- (FIXUP4, AUDIT99 A67-385, an UNDERCOUNT edge) the slot rule reads the flags of the last calculation, so an equip
		-- that brings the flag (Giant's Blood on a unique glove, a node) couldn't restore before it: look again now, and
		-- recalculate once more when an off hand came back
		local again = bridge.offhandRestore()
		if next(again.restored) then
			for name, raw in pairs(again.restored) do
				paired.restored[name] = raw
			end
			for _, undo in ipairs(again.undo) do
				paired.undo[#paired.undo + 1] = undo
			end
			ok, err = pcall(recalc)
		end
	end
	if not ok then
		for i = #paired.undo, 1, -1 do
			paired.undo[i]()  -- (FIXUP3: the off hand as it was)
		end
		slot:SetSelItemId(old and old.id or 0)
		openSockets(old)
		if args.active ~= nil then
			setSlotActive(args.slot, wasActive and true or false)
		end
		forgetItem(equipped or nil)
		recalc()
		error(err, 0)
	end
	if equipped and bridge.granted.followMain(args.slot, equipped, carried) then  -- (PARSE10: the main group followed its skill)
		recalc()
	end
	forgetItem(old)
	return pairedReply({ seconds = os.clock() - start, stats = pickStats(build.calcsTab.mainOutput, args.fields) })
end

-- Skill gems -----------------------------------------------------------------------------------

-- (PERF24) A NAME SEVERAL PoB GEMS SHARE means the same gem in every PoB process. PoB ships different skills
-- under one display name, and pairs(build.data.gems) lists them in an order that changes from one process to
-- the next, so "the first gem of that name" was another skill in another process: PERF23's two coverage dumps
-- gave "Lightning Bolt" the types Cooldown, InbuiltTrigger and Triggered in one and not in the other. PoB's own
-- calculation finds a skill by its id, so only our by-name reads moved.
-- (checked, PoB bb52d6b: every key of Data/Gems.lua grouped by name, tests/test_shared_gem_names.py redoes it
-- at each run. Five names are shared: the three below; "Unleash", the support gem and the skill an item
-- grants, which gemByName's socketable-first rule already settled; "Skeletal Sniper", one key written twice.
-- Second source, the game's ActiveSkills: rows 659 lightning_bolt and 660 unique_breach_lightning_bolt are both
-- displayed "Lightning Bolt", and only 660 holds Cooldown, InbuiltTrigger and Triggered, as PoB's two skills do.)
-- The bare name can't say which the build has (that depends on the item or weapon), so each entry is the one
-- every lane's data dump already put first (data/pob-bb52d6b368/gems.json, the same in all 11 folders on
-- 14 Nov 2026), which Context.all_gems reads: no number moves. "Lightning Bolt" is also the skill PoB's parser
-- grants for "Grants Skill: Level N Lightning Bolt" (ModParser's gemIdLookup, ModCache). ASSUMPTION, LOW: a
-- build with a one-handed or two maces, or a Spear Stab from the off hand, reads the listed skill's types
-- and text by name; the fix that removes the guess is to carry the skill id with a group's gem.
local SHARED_GEM_NAMES = {
	["Lightning Bolt"] = "UniqueBreachLightningBoltPlayer",
	["Mace Strike"] = "Melee2HMacePlayer",
	["Spear Stab"] = "MeleeSpearPlayer",
}

-- PoB's gems in one order for every process: by name, a shared name's listed skill first, then by gem id
-- (R10 NEWD1, TRAIN171's blocker POE2T16454) the index is rebuilt when a code that adds gems to PoB's data after
-- it was first built bumps GEM_DATA_VERSION (builder/preview/lua.py's installer: the 1.0 preview gems), so a call
-- made before the install (usageRules on a shared engine) can't leave the search's gems "unknown"
-- (one table, not three locals: the main chunk is at Lua's 200-local limit)
local gemIndex = { }
function gemIndex.fresh()
	if gemIndex.version ~= (GEM_DATA_VERSION or 0) then
		gemIndex.ordered, gemIndex.byName, gemIndex.version = nil, nil, (GEM_DATA_VERSION or 0)
	end
end
local function gemsInOrder()
	gemIndex.fresh()
	if not gemIndex.ordered then
		gemIndex.ordered = { }
		for id, gemData in pairs(build.data.gems) do
			gemIndex.ordered[#gemIndex.ordered + 1] = { id = id, gem = gemData,
				rank = SHARED_GEM_NAMES[gemData.name] == gemData.grantedEffectId and 0 or 1 }
		end
		table.sort(gemIndex.ordered, function(a, b)
			if a.gem.name ~= b.gem.name then
				return a.gem.name < b.gem.name
			elseif a.rank ~= b.rank then
				return a.rank < b.rank
			end
			return a.id < b.id
		end)
	end
	return gemIndex.ordered
end

local function gemByName(name)
	gemIndex.fresh()
	if not gemIndex.byName then
		gemIndex.byName = { }
		for _, entry in ipairs(gemsInOrder()) do
			local gemData = entry.gem
			local effect = gemData.grantedEffect
			local known = gemIndex.byName[gemData.name]
			-- Prefer the socketable gem when an item- or tree-granted skill shares the name
			if not known or (known.grantedEffect.fromItem or known.grantedEffect.fromTree) and not (effect.fromItem or effect.fromTree) then
				gemIndex.byName[gemData.name] = gemData
			end
		end
	end
	local gemData = gemIndex.byName[name]
	if not gemData and build.data.gems and next(build.data.gems) then
		-- (a gem added by a code that didn't bump GEM_DATA_VERSION: one rebuild before calling it unknown)
		for _, candidate in pairs(build.data.gems) do
			if candidate.name == name then
				GEM_DATA_VERSION = (GEM_DATA_VERSION or 0) + 1
				return gemByName(name)
			end
		end
	end
	if not gemData then
		error("unknown gem " .. tostring(name))
	end
	return gemData
end
bridge.pasteGemByName = gemByName  -- (FIXUP6: bridge.disambiguatePaste, above)

-- (COV30) The gem whose granted effect is `skillId`, in gemsInOrder's order; nil when PoB has none
local function gemBySkillId(skillId)
	for _, entry in ipairs(gemsInOrder()) do
		if entry.gem.grantedEffectId == skillId then
			return entry.gem
		end
	end
	return nil
end

local function socketGroup(index)
	local group = build.skillsTab.socketGroupList[index]
	if not group then
		error("no socket group " .. tostring(index))
	end
	return group
end

-- Attribute requirements of a gem instance, as SkillsTab:ProcessSocketGroup sets them
local function setGemRequirements(instance)
	local effect = instance.gemData.grantedEffect
	local levelData = effect.levels[instance.level] or effect.levels[#effect.levels]
	instance.reqLevel = levelData and levelData.levelRequirement or 1
	instance.reqStr = calcLib.getGemStatRequirement(instance.reqLevel, instance.gemData.reqStr, effect.support)
	instance.reqDex = calcLib.getGemStatRequirement(instance.reqLevel, instance.gemData.reqDex, effect.support)
	instance.reqInt = calcLib.getGemStatRequirement(instance.reqLevel, instance.gemData.reqInt, effect.support)
end

-- Character level and attributes each level of each gem needs, as PoB computes them: lets the
-- search use a gem at the highest level the build can actually equip
function bridge.gemRequirements(args)
	-- (SEARCH62; MECHB101 via the manager, 4 Dec 17:18) A granted effect's stat value at a gem level, from its stat sets'
	-- per-level rows (the value's place in `stats`) or constantStats; nil when no set carries the stat. gemRequirements hands
	-- curse gems' level cap (skill_curses_cannot_apply_to_targets_above_level: 0 = none) on per level, so the search knows the
	-- lowest level whose curse reaches the boss (gems.curse_reach_level).
	local function gemLevelStat(grantedEffect, level, statName)
		for _, statSet in ipairs(grantedEffect and grantedEffect.statSets or { }) do
			for index, name in ipairs(statSet.stats or { }) do
				if name == statName then
					local row = statSet.levels and statSet.levels[level]
					if row and row[index] ~= nil then
						return row[index]
					end
				end
			end
			for _, pair in ipairs(statSet.constantStats or { }) do
				if pair[1] == statName then
					return pair[2]
				end
			end
		end
		return nil
	end
	local results = setmetatable({ }, { __jsontype = "object" })
	for _, name in ipairs(args.names) do
		local gemData = gemByName(name)
		local levels = { }
		for level = 1, args.maxLevel or 20 do
			local instance = { gemData = gemData, level = level }
			if not gemData.grantedEffect.levels[level] then
				break
			end
			setGemRequirements(instance)
			levels[#levels + 1] = { level = level, levelRequirement = instance.reqLevel,
				str = instance.reqStr, dex = instance.reqDex, int = instance.reqInt,
				curseCap = gemLevelStat(gemData.grantedEffect, level, "skill_curses_cannot_apply_to_targets_above_level") }
		end
		results[name] = levels
	end
	return { gems = results }
end

-- (SEARCHB46 row 6, an OVERCOUNT under level 90) The level a gem the player sockets goes in at: `level`, no higher than the
-- character's own level allows (each gem level's levelRequirement: a level 20 skill gem needs level 90). The search puts
-- its skills in at 20 and PoB calculates them so at any character level: a level 30 request got a level 20 Spark.
-- `granted`: an item's or passive's own skill, at the level its source gives. Supports have no such levels here.
function bridge.heldGemLevel(gemData, level, granted)
	local effect = gemData and gemData.grantedEffect
	level = level or (gemData and gemData.naturalMaxLevel)
	if granted or not effect or effect.support or not effect.levels or not level or not (build and build.characterLevel)
			or bridge_env("POE2_GEM_CHARACTER_LEVEL") == "0" then
		return level
	end
	for lower = level, 1, -1 do
		local row = effect.levels[lower]
		if row and (row.levelRequirement or 0) <= build.characterLevel then
			return lower
		end
	end
	return level
end

local function gemInstance(gemData, level, quality)
	local instance = {
		level = level or gemData.naturalMaxLevel, quality = quality or 0, count = 1, enabled = true,
		enableGlobal1 = true, enableGlobal2 = true, gemId = gemData.id, nameSpec = gemData.name,
		skillId = gemData.grantedEffectId, gemData = gemData,
	}
	setGemRequirements(instance)
	return instance
end

local function describeGroup(index, group)
	local gems = { }
	for _, gem in ipairs(group.gemList or { }) do
		local effect = gem.gemData and gem.gemData.grantedEffect or gem.grantedEffect
		gems[#gems + 1] = {
			name = gem.gemData and gem.gemData.name or (gem.nameSpec ~= "" and gem.nameSpec) or (gem.grantedEffect and gem.grantedEffect.name) or "", level = gem.level, quality = gem.quality,
			support = effect and effect.support and true or false, enabled = gem.enabled ~= false,
			-- the granted effect's id (COV30): which of two gems sharing a name ("Lightning Bolt") this is
			skillId = effect and effect.id or nil,
		}
	end
	local skills = { }
	for _, activeSkill in ipairs(group.displaySkillList or { }) do
		local effect = activeSkill.activeEffect
		local parts = { }
		for _, part in ipairs(effect.grantedEffect.parts or { }) do
			parts[#parts + 1] = part.name
		end
		local statSets, noDamageSets = { }, { }
		local currentSet = effect.statSet and effect.statSet.index or nil  -- (SEARCH35: the set PoB calculates it on)
		for setIndex, statSet in ipairs(effect.grantedEffect.statSets or { }) do
			statSets[#statSets + 1] = statSet.label or ""
			-- (SEARCH35; MECHB53's POE2T4809 / 4810, RESEARCH45 R45-8 / R45-9) the sets whose own stats carry
			-- base_deal_no_damage: the game deals no damage from that set (PoB maps no such stat and scores it, e.g.
			-- "Load Hailstorm Rounds" with the crossbow's damage). Per SET: the flag sits on the first set of a
			-- multi-set skill (Rolling Slam, Tempest Bell) whose later sets carry the hits
			if noDamageSet(activeSkill, statSet) then
				noDamageSets[#noDamageSets + 1] = setIndex
			end
		end
		-- (SEARCH36) the skill's Cost & Reservation multiplier as PoB applies it (CalcDefence: More "ReservationMultiplier";
		-- 0 on Purity of Fire / Ice / Lightning and Impurity, RESEARCH46 R46-1) and the Spirit its supports add
		-- (Sum BASE "ExtraSpirit"), before that multiplier: gems.free_groups and the result's at-full-cost row
		local reservationMultiplier, extraSpirit
		if activeSkill.skillModList and activeSkill.skillCfg then
			reservationMultiplier = activeSkill.skillModList:More(activeSkill.skillCfg, "ReservationMultiplier")
			extraSpirit = activeSkill.skillModList:Sum("BASE", activeSkill.skillCfg, "ExtraSpirit")
		end
		skills[#skills + 1] = { name = effect.grantedEffect.name, parts = parts, statSets = statSets,
			noDamageSets = noDamageSets, statSet = currentSet,
			reservationMultiplier = reservationMultiplier, extraSpirit = extraSpirit,
			-- (SEARCH36, R45-6b) the Spirit PoB reserves for it (CalcDefence's skillData.SpiritReservedBase)
			spiritReserved = activeSkill.skillData and activeSkill.skillData.SpiritReservedBase or 0,
			part = effect.srcInstance and effect.srcInstance.skillPart,
			-- (MECHB51, Spectre step 3: Assumptions.choose_monsters) the granted effect's id and a Spectre / Tamed
			-- Companion gem's chosen monster
			id = effect.grantedEffect.id, minion = effect.srcInstance and effect.srcInstance.skillMinion or nil,
			-- (MECHR67, D114) the off hand it needs and doesn't have ("Armoured Shield"): it can't be used at all
			offHandRefused = activeSkill.ledgerOffHand,
			-- (MECH139: models.spectre_groups) the monster's chosen skill, an index into its skillList (nil: the first)
			minionSkill = effect.srcInstance and effect.srcInstance.skillMinionSkill or nil }
	end
	return {
		-- (SEARCH49; MECHB78's POE2T0608, NINJA1 438a23fe01) a group saved without a label has none in PoB (nil): every
		-- reader indexes 'label', so it is always a string here
		index = index, label = group.label or "", enabled = group.enabled ~= false, main = index == build.mainSocketGroup,
		fullDPS = group.includeInFullDPS and true or false, fromItem = group.source ~= nil,
		mainActiveSkill = group.mainActiveSkill or 1, gems = gems, skills = skills,
		set1 = group.set1 ~= false, set2 = group.set2 ~= false,
		-- (SEARCH36, R45-6b) an item group's slot ("Amulet", "Weapon 1") and source: which item grants it
		slot = group.slot, source = group.source,
	}
end

function bridge.groups()
	local groups = { }
	for index, group in ipairs(build.skillsTab.socketGroupList) do
		groups[#groups + 1] = describeGroup(index, group)
	end
	return { groups = groups, mainSocketGroup = build.mainSocketGroup }
end

-- (PERF14, setGroup's check) A copy of a table's plain values (numbers, strings, booleans, tables of them), and
-- where two such copies first differ (nil when they are equal)
local function plainCopy(value, seen)
	if type(value) ~= "table" then
		return (type(value) == "number" or type(value) == "string" or type(value) == "boolean") and value or nil
	end
	seen = seen or { }
	if seen[value] then
		return seen[value]
	end
	local copy = { }
	seen[value] = copy
	for key, item in pairs(value) do
		if type(key) == "string" or type(key) == "number" then
			copy[key] = plainCopy(item, seen)
		end
	end
	return copy
end

local function firstDifference(a, b, path, seen)
	if type(a) == "table" and type(b) == "table" then
		seen = seen or { }
		if seen[a] then
			return nil
		end
		seen[a] = true
		for key, item in pairs(a) do
			local where = firstDifference(item, b[key], path .. "." .. tostring(key), seen)
			if where then
				return where
			end
		end
		for key, item in pairs(b) do
			if a[key] == nil then
				return path .. "." .. tostring(key) .. ": only in the second"
			end
		end
		return nil
	end
	if a ~= b and not (a ~= a and b ~= b) then
		return path .. ": " .. tostring(a) .. " ~= " .. tostring(b)
	end
	return nil
end

-- Create (no `index`) or rewrite a socket group from gem names, then recalculate fully.
-- gems: { {name=, level=, quality=, enabled=} }; main/fullDPS/enabled as flags.
function bridge.setGroup(args)
	local list = build.skillsTab.socketGroupList
	local group
	if args.index then
		group = socketGroup(args.index)
	else
		group = { label = args.label or "", enabled = true, gemList = { } }
		list[#list + 1] = group
		args.index = #list
	end
	if args.gems then
		-- The skill part and stat set PoB calculates (e.g. Glacial Lance's Explosion) live on the
		-- gem instance; carry them over, or every support change would quietly reset them
		local kept = { }
		for _, old in ipairs(group.gemList or { }) do
			local name = old.gemData and old.gemData.name
			if name and not kept[name] then
				kept[name] = { skillPart = old.skillPart, skillPartCalcs = old.skillPartCalcs,
					statSet = old.statSet, statSetCalcs = old.statSetCalcs }
				-- (SEARCH45, SPEED8's no-change re-commit: x0.89 on example 14 with the same names, levels and quality)
				-- every other per-gem setting PoB loads from a build (SkillsTab.lua's gem load): the second global
				-- effect (loaded false when absent; a fresh instance has it true), the gem count, stages, mines,
				-- minion choices, corruption; and whether the gem was switched off (when the caller doesn't say)
				for _, key in ipairs({ "enableGlobal1", "enableGlobal2", "count", "skillStageCount", "skillStageCountCalcs",
						"skillMineCount", "skillMineCountCalcs", "skillMinion", "skillMinionCalcs", "skillMinionItemSet",
						"skillMinionItemSetCalcs", "skillMinionSkill", "skillMinionSkillCalcs",
						"skillMinionSkillStatSetIndexLookup", "skillMinionSkillStatSetIndexLookupCalcs", "corrupted",
						"corruptLevel" }) do
					kept[name][key] = old[key]
				end
				kept[name].wasEnabled = old.enabled
				-- (FINALIZE12, POE2T28105) the gem data the group held under this name: a weapon's Default Attack (Sword
				-- Slash has four granted effects of that name) rebuilt by name could take another one, so PoB's
				-- CalcSetup found no group for the weapon's own, made a bare one, and the supports set here were lost
				kept[name].heldGemData = old.gemData
			end
		end
		group.gemList = { }
		for _, spec in ipairs(args.gems) do
			-- (COV30) `skillId` picks the gem of that granted effect where several share the name (the audit sweep's
			-- Unleash: gemByName's socketable-first rule gives the support)
			local was = kept[spec.name]
			local held = was and was.heldGemData
			local gemData = spec.skillId and gemBySkillId(spec.skillId)
				or (held and held.grantedEffect and not held.grantedEffect.support and held) or gemByName(spec.name)
			local instance = gemInstance(gemData,
				bridge.heldGemLevel(gemData, spec.level, group.source and #group.gemList == 0), spec.quality)
			instance.enabled = spec.enabled ~= false
			if spec.enabled == nil and was and was.wasEnabled == false then
				instance.enabled = false
			end
			for key, value in pairs(was or { }) do
				if key ~= "wasEnabled" and key ~= "heldGemData" then
					instance[key] = value
				end
			end
			group.gemList[#group.gemList + 1] = instance
		end
		build.skillsTab:ProcessSocketGroup(group)
	end
	if args.enabled ~= nil then
		group.enabled = args.enabled
	end
	if args.fullDPS ~= nil then
		group.includeInFullDPS = args.fullDPS or nil
	end
	-- Weapon sets the group is used with (both by default); PoB calculates a group that only
	-- weapon set 2 uses with that set's weapons and carries its buffs over to the main skill
	if args.set1 ~= nil or args.set2 ~= nil then
		if args.set1 ~= nil then
			group.set1 = args.set1
		end
		if args.set2 ~= nil then
			group.set2 = args.set2
		end
		if not group.set1 and not group.set2 then
			group.set1, group.set2 = true, true
		end
	end
	if args.main then
		build.mainSocketGroup = args.index
	end
	if args.mainActiveSkill then
		group.mainActiveSkill = args.mainActiveSkill
		group.mainActiveSkillCalcs = args.mainActiveSkill
	end
	-- The skill part and stat set live on the gem instance of the group's chosen active skill, which the group's
	-- displaySkillList (from a calculation) names.
	local function target()
		local activeSkill = group.displaySkillList and group.displaySkillList[group.mainActiveSkill or 1]
		local instance = activeSkill and activeSkill.activeEffect.srcInstance
		return instance, instance and activeSkill.activeEffect.grantedEffect.id
	end
	-- Writes them; gives back what was there
	local function write(instance, id)
		local was = { skillPart = instance.skillPart, skillPartCalcs = instance.skillPartCalcs,
			hadSet = instance.statSet ~= nil, hadSetCalcs = instance.statSetCalcs ~= nil,
			set = instance.statSet and instance.statSet[id], setCalcs = instance.statSetCalcs and instance.statSetCalcs[id] }
		if args.skillPart then
			instance.skillPart = args.skillPart
			instance.skillPartCalcs = args.skillPart
		end
		if args.statSet then
			-- Which of the skill's stat sets PoB calculates (e.g. the Fire, Cold or Lightning storm)
			instance.statSet = instance.statSet or { }
			instance.statSetCalcs = instance.statSetCalcs or { }
			instance.statSet[id] = args.statSet
			instance.statSetCalcs[id] = args.statSet
		end
		return was
	end
	local function unwrite(instance, id, was)
		instance.skillPart, instance.skillPartCalcs = was.skillPart, was.skillPartCalcs
		if was.hadSet then instance.statSet[id] = was.set else instance.statSet = nil end
		if was.hadSetCalcs then instance.statSetCalcs[id] = was.setCalcs else instance.statSetCalcs = nil end
	end
	local wanted = args.skillPart or args.statSet
	-- (PERF14) One recalculation instead of two: with no new gems the list from the last calculation already names
	-- the instance, so the part / stat set is written before the calculation. After it the list is read again: if
	-- it names another instance or skill (or none), the old values go back and the two-step path below runs, so
	-- what is written is the same either way. BRIDGE_SETGROUP = "two" always takes the two-step path; "check" takes
	-- both and raises when PoB's output differs (POE2_SETGROUP, builder/pob/engine.py).
	local early, earlyId, was
	if wanted and not args.gems and BRIDGE_SETGROUP ~= "two" then
		early, earlyId = target()
		if early then
			was = write(early, earlyId)
		end
	end
	recalc()
	if wanted then
		local instance, id = target()
		if early and (instance ~= early or id ~= earlyId) then
			unwrite(early, earlyId, was)
			early = nil
			if not instance then
				recalc()
			end
		end
		if instance and not early then
			write(instance, id)
			recalc()
		elseif instance and BRIDGE_SETGROUP == "check" then
			local one = plainCopy(build.calcsTab.mainOutput)
			unwrite(instance, id, was)
			recalc()
			write(instance, id)
			recalc()
			local where = firstDifference(one, plainCopy(build.calcsTab.mainOutput), "output")
			if where then
				error("setGroup: one recalculation and two give different outputs (BRIDGE_SETGROUP=check): " .. where, 0)
			end
		end
	end
	return { group = describeGroup(args.index, group), stats = pickStats(build.calcsTab.mainOutput, args.fields) }
end

function bridge.removeGroup(args)
	local list = build.skillsTab.socketGroupList
	socketGroup(args.index)
	table.remove(list, args.index)
	if build.mainSocketGroup == args.index then
		build.mainSocketGroup = 1
	elseif build.mainSocketGroup > args.index then
		build.mainSocketGroup = build.mainSocketGroup - 1
	end
	recalc()
	return { stats = pickStats(build.calcsTab.mainOutput, args.fields) }
end

-- Support gems a player can socket (not item- or tree-granted) that PoB says can support an active
-- skill of the group. PoB's legacy gems are returned too (COV23): the caller keeps only the gems
-- Context.allowed_gem offers (context.LIVE_LEGACY names the legacy ones the game still has, e.g.
-- Murderous Intent; the rest stay out there), so the search can offer a live gem PoB marks legacy.
function bridge.supportCandidates(args)
	local group = socketGroup(args.group)
	local names = { }
	for _, gemData in pairs(build.data.gems) do
		local effect = gemData.grantedEffect
		if effect.support and not effect.fromItem and not effect.fromTree then
			for _, activeSkill in ipairs(group.displaySkillList or { }) do
				if calcLib.canGrantedEffectSupportActiveSkill(effect, activeSkill) then
					names[#names + 1] = gemData.name
					break
				end
			end
		end
	end
	table.sort(names)
	return { names = names }
end

-- What-if gem changes through PoB's accelerated path, the one the GUI uses to sort gems by DPS
-- (GemSelectControl:CalcOutputWithThisGem): tree and items are carried over, only the gems
-- change. Each case is one of
--   { group = i, slot = j, gem = name }   put a gem in slot j (j = #gems + 1 appends)
--   { group = i, slot = j, remove = true } disable the gem in slot j
--   { newGroup = {names} }                add a temporary group with these gems
-- Gem requirements are recomputed (not accelerated), so attribute shortfalls show up.
function bridge.gemDeltas(args)
	local calcFunc = calculator(true)
	local useFullDPS = args.fullDPS == true
	-- (SEARCHB4, 22 Nov) no requirementsItems: with it PoB's misc calculator skips CalcSetup's item block on a reused
	-- environment, and an item's Spirit (CalcSetup 1692: a Sceptre's) and Charm limit (1689) are written into env.modDB,
	-- which wipeEnv clears every call: every gem what-if after the first read a Sceptre build 100 Spirit short
	-- (POE2T6297), a false hard deficit on the supports and Spirit skills. No measurable time cost (POE2T6298)
	local fast = { nodeAlloc = true, skipEHP = args.skipEHP ~= false }
	local list = build.skillsTab.socketGroupList
	local results = { }
	local start = os.clock()
	local function run()
		return calcFunc(nil, useFullDPS, fast)
	end
	for i, case in ipairs(args.cases) do
		local ok, output
		if case.newGroup then
			local group = { label = "", enabled = true, gemList = { }, includeInFullDPS = case.fullDPS or nil }
			for index, name in ipairs(case.newGroup) do
				-- (SEARCH62) case.levels: each gem's own level (a Blasphemy screen with each curse at its usable level)
				local level = case.levels and case.levels[index] or case.level
				local gemData = gemByName(name)
				group.gemList[#group.gemList + 1] = gemInstance(gemData, bridge.heldGemLevel(gemData, level), case.quality)
			end
			list[#list + 1] = group
			ok, output = pcall(derivedCalc, run, args.fields)
			table.remove(list)
		else
			local gemList = socketGroup(case.group).gemList
			local current = gemList[case.slot]
			if case.remove then
				local enabled = current.enabled
				current.enabled = false
				ok, output = pcall(derivedCalc, run, args.fields)
				current.enabled = enabled
			elseif current then
				local saved = { }
				for _, key in ipairs({ "gemData", "level", "gemId", "nameSpec", "skillId", "displayEffect",
						"reqLevel", "reqStr", "reqDex", "reqInt" }) do
					saved[key] = current[key]
				end
				local gemData = gemByName(case.gem)
				current.gemData, current.gemId, current.nameSpec, current.skillId = gemData, gemData.id, gemData.name, gemData.grantedEffectId
				current.level = bridge.heldGemLevel(gemData, case.level, socketGroup(case.group).source and case.slot == 1)
				current.displayEffect = nil
				setGemRequirements(current)
				ok, output = pcall(derivedCalc, run, args.fields)
				for key, value in pairs(saved) do
					current[key] = value
				end
			elseif case.slot == #gemList + 1 then
				local gemData = gemByName(case.gem)
				gemList[case.slot] = gemInstance(gemData, bridge.heldGemLevel(gemData, case.level))
				ok, output = pcall(derivedCalc, run, args.fields)
				gemList[case.slot] = nil
			else
				error("slot " .. tostring(case.slot) .. " is past the end of group " .. tostring(case.group))
			end
		end
		if not ok then
			error(output)
		end
		results[i] = output
	end
	return { results = results, seconds = os.clock() - start }
end

-- Configuration ---------------------------------------------------------------------------------

-- (MECH78, MA-7) A config input "bridgeCondition<Name>" sets PoB's Condition:<Name> alone (in combat, as PoB's own boxes
-- do), for a PoB box that also sets something the tool works out itself: Whirlwind's element box (whirlwindBuffCold etc.)
-- also makes the boss Chilled / Ignited / Shocked outright, while the ailment rows give those their real shares.
local function installBridgeConditions()
	local configTab = build.configTab
	if rawget(configTab, "bridgeConditionsWrapped") then
		return
	end
	local original = configTab.BuildModList
	configTab.BuildModList = function(self, ...)
		local results = { original(self, ...) }
		for var, value in pairs(self.input or { }) do
			local name = type(var) == "string" and var:match("^bridgeCondition(%w+)$")
			-- (FIXUP7, an OVERCOUNT: Lua's 0 is true, so a condition found "never" (0.0) turned its flag ON all fight:
			-- THE USER's run1 counted as on Low Life, 228,185 here vs 141,789 after the export's reload; conditions.is_flag_var)
			if name and value and value ~= 0 then
				self.modList:NewMod("Condition:" .. name, "FLAG", true, "Config", { type = "Condition", var = "Combat" })
			end
		end
		return unpack(results)
	end
	configTab.bridgeConditionsWrapped = true
end

-- Set config options (PoB's Configuration tab), e.g. { usePowerCharges = true }. A value of
-- false or "nil" switches the option off: unset, or an explicit false for a check PoB defaults ON.
-- (SEARCH50, b15's POE2T0573 / probes POE2T0100 and POE2T0108: PoB's config Save (ConfigTab.lua 1009-1020) writes an
-- input only when it differs from its default (GetDefaultState: configTab.defaultState, filled in this engine too: 563
-- options, probe POE2T0109) and skips nil; Load / CreateConfigSet (1317-1331) puts each default back. A check PoB
-- defaults ON (inDemonForm, ConfigOptions.lua 356, and the other checks with defaultState = true) set to nil here read
-- OFF in this engine and came back ON in the exported code the user pastes: b15 with Demon Form, Full DPS 328,194 here,
-- 429,275 after the reload. Stored as false it is written and reloads off. For a check, false and nil are both off here
-- (BuildModList applies it only `if input[var]`), so no number in this engine moves (checked: the 14 checks with
-- defaultState = true are read nowhere in PoB's src outside ConfigOptions.lua's own apply; our only reader,
-- assumptions.py's Demon Form offset, uses inputs.get(); grep of builder/ and engine/ for all 14 names).)
function bridge.setConfig(args)
	local configTab = build.configTab
	installBridgeConditions()
	for var, value in pairs(args.vars or { }) do
		if value == false or value == "nil" then
			if configTab.defaultState and configTab.defaultState[var] == true then
				configTab.input[var] = false  -- (an if, not `x and false or nil`: that is always nil)
			else
				configTab.input[var] = nil
			end
		else
			configTab.input[var] = value
		end
	end
	configTab:BuildModList()
	if args.later then  -- (PERF192: as bridge.setAssumptions)
		return { }
	end
	recalc()
	return { stats = pickStats(build.calcsTab.mainOutput, args.fields) }
end

function bridge.getConfig()
	local input = { }
	for var, value in pairs(build.configTab.input) do
		local kind = type(value)
		if kind == "string" or kind == "boolean" or kind == "number" then
			input[var] = value
		end
	end
	return { input = input }
end

-- (FINALIZE12 round 3 (2)) What each named support adds to a reserving skill's reservation, from PoB's gem data at
-- its natural max level: the Cost & Reservation multiplier (manaMultiplier, %) and a flat Spirit reservation
-- (spiritReservationFlat; Mysticism I 15). Unknown names are left out.
function bridge.supportReservation(args)
	-- (POE2T28108 / POE2T28109) A support gem's own attribute requirement is 0 in PoB (calcLib.getGemStatRequirement
	-- for a support); the wall is CalcSetup's "Support Gems" requirement: 5 of Str / Dex / Int per socketed support of
	-- that colour (red / green / blue), counted over every enabled group, as CalcSetup counts them (gem.supportEffect,
	-- not hidden). reqX here: that total with this support added, for its colour (0 for the others)
	local count = { 0, 0, 0 }
	for _, group in pairs(build.skillsTab.socketGroupList or { }) do
		if group.enabled and group.gemList then
			for _, gem in pairs(group.gemList) do
				local effect = gem.supportEffect and gem.supportEffect.grantedEffect
				if effect and not effect.hidden and count[effect.color or 0] then
					count[effect.color] = count[effect.color] + 1
				end
			end
		end
	end
	local out = { }
	for _, name in ipairs(args.names or { }) do
		local gemData = gemByName(name)
		local effect = gemData and gemData.grantedEffect
		if effect and effect.support and effect.levels then
			local level = effect.levels[gemData.naturalMaxLevel or 1] or effect.levels[1] or { }
			local req = { 0, 0, 0 }
			if count[effect.color or 0] and not effect.hidden then
				req[effect.color] = (count[effect.color] + 1) * 5
			end
			-- (SEARCHB41 row 3: reservation = the support's own Reservation Multiplier, CalcActiveSkill's
			-- "ReservationMultiplier"; the Cost Multiplier above (manaMultiplier) is NOT applied to reservation,
			-- CalcDefence 201 reads only ReservationMultiplier)
			out[name] = { multiplier = level.manaMultiplier or 0, spiritFlat = level.spiritReservationFlat or 0,
				reservation = level.reservationMultiplier or 0,
				color = effect.color or 0, reqStr = req[1], reqDex = req[2], reqInt = req[3] }
		end
	end
	return { supports = out }
end

-- (FINALIZE12; AUDIT96's NIT A67-314) The config inputs the loaded code carried as Placeholders (PoB writes an input at
-- its own default that way, and it loads as unset: SEARCH33): their names, so the reload check restores those and names
-- any other input the code lost as a real difference.
function bridge.configPlaceholders()
	local names = { }
	local set = build.configTab.configSets and build.configTab.configSets[build.configTab.activeConfigSetId]
	local placeholder = (set and set.placeholder) or build.configTab.placeholder or { }
	local values = { }
	for var, value in pairs(placeholder) do
		names[#names + 1] = var
		local kind = type(value)
		if kind == "string" or kind == "boolean" or kind == "number" then
			values[var] = value
		end
	end
	table.sort(names)
	-- (POE2T28107: PoB keeps a placeholder for many inputs whatever the code carried, so a name alone says nothing; the
	-- reload check compares the lost input's value with PoB's placeholder value, its default)
	return { names = names, values = values }
end

-- The boss's own resistances (MECH50; builder/search/bosses.py PRESETS), not PoB's Pinnacle placeholder 50/50/50/0;
-- by default the invented worst-case pinnacle (MECHD5, the user's decision 12 Nov 2026: each stat the worst of the 12
-- real presets), its hits per type included. Must equal bosses.config_vars(bosses.DEFAULT) (tests/test_models.py).
-- (MECHR60: the 1.0 rules' values, Physical 1477 with Kulemak's new slam; under POE2_RULES=0.5 it is 1467, which the
-- search and baseline.py send themselves: this copy is for a resetConfig that names no boss)
local BOSS_DEFAULT = { enemyFireResist = 45, enemyColdResist = 45, enemyLightningResist = 45, enemyChaosResist = 25,
	enemySpeed = 510, cullingStrikeUniqueThreshold = 4.6086, enemyPhysicalDamage = 1477, enemyFireDamage = 8993,
	enemyColdDamage = 4059, enemyLightningDamage = 3490, enemyChaosDamage = 1471,
	-- (MECHC34, R28-11 CD-1..3: the worst case's Armour +80% / Evasion +40% of the level-82 table, no penetration; PoB's
	-- Pinnacle preset gave 150% / 124.9% (PoE1 bosses' means) and 3% penetration of your elemental resistances)
	enemyArmour = 9675, enemyEvasion = 1317, enemyLightningPen = 0, enemyColdPen = 0, enemyFirePen = 0 }
-- Broken boss faces (Facebreaker's "+3 to +4 per Boss's Face Broken"; COV32, PATCH_CHECK MB-5 / R5): a count the
-- character builds over its campaign and keeps (KeywordPopups 868: each World Screen "Boss Encounter" icon beaten), not
-- a per-fight rate. PoB's box has no default, so it counted 0. 56 for a finished campaign + Interludes: the lower of the
-- sources' two counts (56: Mobalytics / aoeah / u4gm's "176-236"; 60: poe2db's wiki note's "188-252"; the game files
-- have no world-area table to count them). MEDIUM that the count is 56-60, LOW for 56 exactly. A loaded code's own
-- count (the character's tracker) is kept, as its quest choices are. builder/search/assumptions.py facebreaker_notes.
local BOSS_FACES_BROKEN = 56
-- PoB's own Unique Culling Strike threshold (Data/Misc.lua: 5%). The boss's `cullingStrikeUniqueThreshold` (MECHD4,
-- bosses.cull_threshold: 5% x Life / (Life + Energy Shield), so CullMultiplier is the gain over the whole pool) replaces
-- it in data.gameConstants, which CalcOffence reads (4071 / 4075); every resetConfig puts PoB's back first.
-- (R10 MAP2) Every rarity's threshold the same way: a `cullingStrike<Rarity>Threshold` key in args.boss is written into
-- data.gameConstants["CullingStrike<Rarity>Threshold"] (a mapping request's map enemy, builder/search/packs.py
-- map_enemy_config: PoB's one Normal enemy at the map's Life-weighted threshold); PoB's own are put back first.
-- (TRAIN180: ONE table for all four rarities, read at the first resetConfig once PoB's data is loaded; MAP2's second
-- top-level local put the main chunk past LuaJIT's 200 locals and PoB did not boot)
local POB_CULL = { }
-- The Arbiter of Ash's hits (MECHC6): must equal boss_hits.config_vars(boss_hits.DEFAULT_BOSS) (tests/test_models.py)
local BOSS_HITS_DEFAULT = { enemyPhysicalDamage = 1074, enemyFireDamage = 1282, enemyColdDamage = 0,
	enemyLightningDamage = 0, enemyChaosDamage = 0 }

-- A loaded code's configuration isn't evidence (PLAN.md §5.4): the active config set goes back
-- to what a new build has (PoB's own new-set defaults, the boss preset included), with no custom
-- modifiers, and the boss's resistances (args.boss, else BOSS_DEFAULT). Only the campaign quest
-- choices stay; they're free picks, not conditions. So does the broken-face count (campaign progress, BOSS_FACES_BROKEN).
-- (MECHR67, FRESHFIX1 D23, an OVERCOUNT) The map enemy's Magic / Rare share takes less from Curses, Exposure and Slows
-- (builder/search/packs.py map_debuff_less, the config input ledgerMapDebuffLess: % less), as PoB's boss preset puts its own.
-- Installed with the settings, not with the first setAssumptions: a build reset before any was sent kept them in full.
function bridge.installMapDebuffs()
	local configTab = build.configTab
	if rawget(configTab, "mapDebuffsWrapped") then
		return
	end
	local original = configTab.BuildModList
	configTab.BuildModList = function(self, ...)
		local results = { original(self, ...) }
		local less = tonumber(self.input and self.input.ledgerMapDebuffLess) or 0
		if less > 0 and self.enemyModList then
			for _, name in ipairs({ "CurseEffectOnSelf", "ExposureEffectOnSelf", "SlowEffectOnSelf" }) do
				self.enemyModList:NewMod(name, "MORE", -less, "Map monsters", { type = "Condition", var = "Effective" })
			end
		end
		return unpack(results)
	end
	configTab.mapDebuffsWrapped = true
end
function bridge.resetConfig(args)
	local configTab = build.configTab
	bridge.installMapDebuffs()
	local id = configTab.activeConfigSetId
	local old = configTab.configSets[id]
	local fresh = configTab:CreateConfigSet(id, old.title)
	for var, value in pairs(old.input) do
		if var:match("^quest") or var == "configBossFaceBroken" then
			fresh.input[var] = value
		end
	end
	fresh.input.configBossFaceBroken = fresh.input.configBossFaceBroken or BOSS_FACES_BROKEN
	for _, rarity in ipairs({ "Unique", "Normal", "Magic", "Rare" }) do
		local key = "CullingStrike" .. rarity .. "Threshold"
		POB_CULL[key] = POB_CULL[key] or data.gameConstants[key]
		data.gameConstants[key] = POB_CULL[key]
	end
	-- The boss's hits per damage type (MECHC6, builder/search/boss_hits.py config_vars: the game's monster tables, not
	-- PoB's Pinnacle 965 per type): each type the boss deals at its full size, the others 0 (args.bossHits, else the
	-- Arbiter's). Written first: the boss's own config (bosses.config_vars, MECHD5: it carries the boss's hits) wins.
	for var, value in pairs((args and args.bossHits) or BOSS_HITS_DEFAULT) do
		fresh.input[var] = value
	end
	for var, value in pairs((args and args.boss) or BOSS_DEFAULT) do
		fresh.input[var] = value
		local rarity = type(var) == "string" and var:match("^cullingStrike(%a+)Threshold$")
		if rarity then
			data.gameConstants["CullingStrike" .. rarity .. "Threshold"] = value
		end
	end
	configTab:SetActiveConfigSet(id, false, true)
	recalc()
	return bridge.getConfig()
end

-- Assumptions: modifiers for what PoB doesn't model (e.g. how often a skill is triggered when its
-- trigger source isn't in PoB), kept in the config modifier list so they reach every calculation,
-- what-ifs included. They live only in this engine: exported codes don't carry them.
local assumedMods = { }

-- A custom model's modifier line (kind "Line"): PoB parses `line`, and each parsed modifier is
-- scaled by `scale` and gets the model's tags:
--   when = { {var = "ArchonMana"}, {any = {"A", "B"}, neg = true} }  ledger conditions (all must hold);
--                                      {pob = "Unbound"}: a PoB condition itself, not a ledger one
--   per = "ArchonDuration", base = b   value = scale * Multiplier:LedgerArchonDuration + b, the
--                                      linear part of a model around the current build, so
--                                      what-ifs that add or remove its passives see the change
--   stat = "Armour", base = b          value = scale * the build's Armour (a PoB output stat) + b,
--                                      so what-ifs that change that stat see the change
--   skill = name                       only for that skill
--   tag = t                            its source becomes "Assumption:<t>", which a bridge read can leave out
--                                      (MECH123: models.CURSE_UPTIME_TAG, for bridge.curseEffect)
local function lineMods(mod)
	local list, extra = modLib.parseMod(mod.line)
	if not list or extra then
		error("an assumption line PoB can't parse: " .. tostring(mod.line))
	end
	local mods = { }
	for _, parsed in ipairs(list) do
		local copy = copyTable(parsed)
		if mod.scale and type(copy.value) == "number" then
			copy.value = copy.value * mod.scale
		elseif mod.scale and type(copy.value) == "table" and type(copy.value.mod) == "table"
				and type(copy.value.mod.value) == "number" then
			-- a LIST of one nested mod (EnemyModifier: "Enemies you Mark take 1% increased damage"): scale the inner value
			copy.value.mod.value = copy.value.mod.value * mod.scale
		end
		for _, condition in ipairs(mod.when or { }) do
			if condition.pob then
				-- a PoB condition itself (MECHC10: Condition:Unbound, set by the conditions' box)
				copy[#copy + 1] = { type = "Condition", var = condition.pob, neg = condition.neg or nil }
			elseif condition.any then
				local vars = { }
				for i, var in ipairs(condition.any) do
					vars[i] = "Ledger" .. var
				end
				copy[#copy + 1] = { type = "Condition", varList = vars, neg = condition.neg or nil }
			else
				copy[#copy + 1] = { type = "Condition", var = "Ledger" .. condition.var, neg = condition.neg or nil }
			end
		end
		if mod.per then
			copy[#copy + 1] = { type = "Multiplier", var = "Ledger" .. mod.per, base = mod.base or 0 }
		elseif mod.stat then
			copy[#copy + 1] = { type = "PerStat", stat = mod.stat, base = mod.base or 0 }
		end
		if mod.skill then
			copy[#copy + 1] = { type = "SkillName", skillName = mod.skill }
		end
		if mod.group then  -- (MECHB62, U1) only that socket group's copy of the skill: installGroupAssumptions
			copy[#copy + 1] = { type = "Condition", var = "BridgeGroup" .. mod.group }
		end
		if mod.statSets then  -- (GEM46) only those stat sets of the skill (labels): installGroupAssumptions
			local vars = { }
			for i, label in ipairs(mod.statSets) do
				vars[i] = "BridgeStatSet" .. label
			end
			copy[#copy + 1] = { type = "Condition", varList = vars }
		end
		if mod.skillId then  -- (MECHR40) only the skill with that granted effect id: ModStore's SkillId tag
			copy[#copy + 1] = { type = "SkillId", skillId = mod.skillId }
		end
		modLib.setSource(copy, "Assumption" .. (mod.tag and (":" .. mod.tag) or ""))
		mods[#mods + 1] = copy
	end
	return mods
end

-- (MECHB62, U1 from COV56's calibration, probe POE2T8044) An assumption for ONE socket group's copy of a skill
-- (models.in_group: a mod with `group`, the group's index in socketGroupList). PoB has no tag for a socket group, and
-- its SkillName tag reaches every copy of a spell (Comet cast by hand and in two meta gems), keeping the LAST SkillData
-- of a key (CalcActiveSkill 919-920). So each player skill built in a group gets skillCond["BridgeGroup<index>"]
-- (ModStore's Condition tag reads cfg.skillCond; weapon1Cfg / weapon2Cfg inherit it through their __index), which a
-- group's Line / Raw mods are tagged with, and a group's SkillData is set on that copy after PoB's own extraction
-- (CalcActiveSkill 915-920: so it wins over a name-wide one).
local function installGroupAssumptions()
	local calcs = require("Modules.CalcBase")
	if calcs.ledgerGroupAssumptions or not calcs.buildActiveSkillModList then
		return
	end
	calcs.ledgerGroupAssumptions = true
	-- (MECHB85) One skill copy's group SkillData, set on its skillData (and its skillCond's BridgeGroup<index>). Also
	-- called after every calcs.initEnv (wrappedInitEnv): PoB's Full DPS re-builds its env between skills with
	-- accelerate.skills (Calcs.lua 419-427), and that path WIPES each skill's skillData and reads it back from SkillData
	-- mods only (CalcSetup 2072-2081), with no buildActiveSkillModList call, so a group's SkillData, set directly here,
	-- was lost for the skills Full DPS scored after a re-build. Found on 4f4fed5f2c (probes POE2T0696 / 0697): Cast on
	-- Block's Lightning Conduit scored in Full DPS at PoB's own cooldown rate (0.125/s), not the Energy model's 0.016/s.
	calcs.bridgeGroupSkillData = function(activeSkill)
		local group = activeSkill and activeSkill.socketGroup
		local cfg = activeSkill and activeSkill.skillCfg
		if not (group and cfg and cfg.skillCond and activeSkill.skillData and build and build.skillsTab) then
			return
		end
		local index
		for i, candidate in ipairs(build.skillsTab.socketGroupList) do
			if candidate == group then
				index = i
				break
			end
		end
		if index then
			cfg.skillCond["BridgeGroup" .. index] = true
			local name = (cfg.skillName or ""):lower()
			for _, mod in ipairs(assumedMods) do
				local effect = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
				if mod.kind == "SkillData" and mod.group == index and (not mod.skill or mod.skill:lower() == name)
						and (not mod.skillId or (effect and effect.id == mod.skillId)) then  -- (MECHR40: mod.skillId)
					activeSkill.skillData[mod.key] = mod.value
				end
			end
		end
	end
	local buildModList = calcs.buildActiveSkillModList
	calcs.buildActiveSkillModList = function(env, activeSkill, ...)
		local results = { buildModList(env, activeSkill, ...) }
		local cfg = activeSkill and activeSkill.skillCfg
		-- (GEM46, MECHB67's POE2T9071) skillCond["BridgeStatSet<label>"] for the stat set this copy is calculated on
		-- (CalcActiveSkill 168-177: statSetCalcs in CALCS mode, statSet otherwise), so a line for some of a skill's
		-- stat sets (models.line's sets: a ledger `stat_sets` entry) reaches those sets only, also when setRates
		-- scores the skill's other sets (build 20's Tempest Bell sets read 0 from its base set's 100% less)
		local effect = activeSkill and activeSkill.activeEffect
		local holder = effect and ((env and env.mode == "CALCS") and effect.statSetCalcs or effect.statSet)
		if cfg and cfg.skillCond and holder and holder.statSet and holder.statSet.label then
			cfg.skillCond["BridgeStatSet" .. holder.statSet.label] = true
		end
		calcs.bridgeGroupSkillData(activeSkill)
		-- (COV82; a flavour close re-read by meaning, an UNDERCOUNT) base_skill_is_totemified is the game's own "this
		-- skill is used by a totem" mark (the same flag Ballista's bolts, Shockwave Totem's slams and Siege Ballista's
		-- Artillery carry, each of which PoB flags totem). PoB gives Tawhoa's Vengeance (TriggeredSplinterExplosion
		-- HardyTotems, sup_str.lua) the stat but no totem flag, so "Totem" / "Skills used by Totems" damage lines skipped
		-- it (checked: every carrier in both vendor PoB copies' Data/Skills: 9 of 10 have totem = true in baseFlags or
		-- addFlags; poe2db Tawhoa's Tending shows "base skill is totemified [1]" on the skill, current). Only the Totem
		-- keyword is added (the modifiers' match), not the totem flag's placement / count side effects
		-- (FIXUP10) 1.0 renamed the stat skill_used_by_totem (game-27464856: base_skill_is_totemified is in no skill; the new
		-- id sits on the same carriers: Tawhoa's Vengeance, Shockwave Totem's quake, the Ballistas' projectiles, the Effigy
		-- projectiles, Mortar Cannon, Ancestral Warrior / Spell Totem supports, Izaro's prototype pulse): both ids are read
		local statList = holder and holder.statSet and holder.statSet.stats
		if cfg and statList and not (holder.skillFlags and holder.skillFlags.totem) then
			for _, stat in ipairs(statList) do
				if stat == "base_skill_is_totemified" or stat == "skill_used_by_totem" then
					cfg.keywordFlags = require("bit").bor(cfg.keywordFlags or 0, KeywordFlag.Totem)
					break
				end
			end
		end
		-- (COV76, the manager 9 Dec 02:09; probe POE2T16208) PoB builds a skill's own damage-over-time cfg with no
		-- skillCond (CalcOffence 6040-6048 dotCfg, 6080 the per-type one, 5969 decayCfg), so a line tagged with the
		-- BridgeStatSet<label> / BridgeGroup<index> conditions never reached that DoT (Bitter Dead's Rune set kept its
		-- whole 121.75). ModStore's Condition tag also reads GetCondition on the store being summed (ModList.SumInternal
		-- evaluates the parent's mods in the skill's context), so mirror those flags onto this copy's own skillModList:
		-- every cfg of this skill copy (hit, ailment, DoT) now sees them, and no other skill does
		local own = activeSkill and activeSkill.skillModList
		if own and own.conditions and cfg and cfg.skillCond then
			for var, on in pairs(cfg.skillCond) do
				if on and type(var) == "string" and (var:sub(1, 13) == "BridgeStatSet" or var:sub(1, 11) == "BridgeGroup") then
					own.conditions[var] = true
				end
			end
		end
		return unpack(results)
	end
end

local function installAssumptions()
	installGroupAssumptions()
	bridge.installMapDebuffs()  -- (MECHR67: a loaded build's own settings may carry it)
	local configTab = build.configTab
	if not rawget(configTab, "bridgeWrapped") then
		local original = configTab.BuildModList
		configTab.BuildModList = function(self, ...)
			local results = { original(self, ...) }
			for _, mod in ipairs(assumedMods) do
				local tags = mod.skill and { { type = "SkillName", skillName = mod.skill } } or { }
				if mod.condition then  -- (MECH75: models.raw_mod's condition, e.g. "Shocked": only while you are)
					tags[#tags + 1] = { type = "Condition", var = mod.condition }
				end
				-- (MECHR2, AUDIT98 A67-331 (a): models.raw_mod's any_condition, ONE mod while ANY of the conditions holds,
				-- PoB's own varList, as the ledger's {any = ...} above: Sharpened Blades on "UsingSword / UsingAxe /
				-- UsingDagger" counted once for an Axe + Dagger pair, not once per hand's weapon)
				if mod.anyCondition then
					tags[#tags + 1] = { type = "Condition", varList = mod.anyCondition }
				end
				-- (MECHC32: models.raw_mod's not_condition, only while the condition is off, as PoB's "if you have not been
				-- Hit Recently" lines; slots, only on those items' own defences, as PoB's SlotName lines, CalcDefence 1212-1301)
				if mod.notCondition then
					tags[#tags + 1] = { type = "Condition", var = mod.notCondition, neg = true }
				end
				-- (R10 MECH147: a player mod under a condition of the enemy's, as PoB's own ActorCondition enemy tags, e.g.
				-- Ambush's FullLife; models.raw_mod's enemy_condition without enemy)
				if mod.enemyCondition and not mod.enemy then
					tags[#tags + 1] = { type = "ActorCondition", actor = "enemy", var = mod.enemyCondition }
				end
				if mod.slots then
					tags[#tags + 1] = { type = "SlotName", slotNameList = mod.slots }
				end
				if mod.group then  -- (MECHB62, U1) only that socket group's copy of the skill: installGroupAssumptions
					tags[#tags + 1] = { type = "Condition", var = "BridgeGroup" .. mod.group }
				end
				if mod.statSets then  -- (GEM46) only those stat sets of the skill (labels): installGroupAssumptions
					local vars = { }
					for i, label in ipairs(mod.statSets) do
						vars[i] = "BridgeStatSet" .. label
					end
					tags[#tags + 1] = { type = "Condition", varList = vars }
				end
				-- (MECHR40, the SAME-NAME class) mod.skillId: only the skill with that granted effect id (ModStore's
				-- SkillId tag reads cfg.skillGrantedEffect, CalcActiveSkill's skillCfg): 1.0 names several skills alike
				-- ("Combust": Temper Weapon's, Infernal Cry's, Infernal Empowerment's), and a SkillName tag reaches all
				if mod.skillId then
					tags[#tags + 1] = { type = "SkillId", skillId = mod.skillId }
				end
				if mod.kind == "SkillData" and mod.group then
					-- (set on that group's copy by installGroupAssumptions, after PoB's own SkillData)
				elseif mod.kind == "SkillData" then
					self.modList:NewMod("SkillData", "LIST", { key = mod.key, value = mod.value }, "Assumption", unpack(tags))
				elseif mod.kind == "Condition" then  -- a ledger condition the build's skills switch on
					self.modList:NewMod("Condition:Ledger" .. mod.name, "FLAG", true, "Ledger")
				elseif mod.kind == "Raw" then  -- a PoB modifier by name (models.raw_mod), e.g. a skill's DebuffEffect MORE
					-- (mod.tag: a sub-source, "Assumption:<tag>", that a bridge read can leave out: models.TOTEM_ONE_TAG)
					local source = "Assumption" .. (mod.tag and (":" .. mod.tag) or "")
					if mod.enemy then  -- (MECH107: models.raw_mod's enemy, a mod ON THE ENEMY, as PoB's config boxes put
						-- theirs in enemyModList: carried as the player's EnemyModifier, which CalcPerform's applyEnemyModifiers
						-- adds to env.enemy's modDB; the player's and the minions' hits both read that enemy (CalcActiveSkill
						-- 964-967: a non-hostile minion's enemy is env.enemy), e.g. Critical Weakness's SelfCritChance BASE,
						-- CalcOffence 3881)
						-- (MECH134: mod.enemyCondition, only under that condition of the enemy's own (e.g. the Armour Broken
						-- box's ArmourFullyBroken); mod.hitOnly, ModFlag.Hit, only Hits, as PoB's own Fully Broken mod)
						local inner = mod.enemyCondition and { type = "Condition", var = mod.enemyCondition } or nil
						self.modList:NewMod("EnemyModifier", "LIST",
							{ mod = modLib.createMod(mod.name, mod.type, mod.value, source, mod.hitOnly and ModFlag.Hit or 0, 0, inner) },
							source, unpack(tags))
					elseif mod.minion then  -- (BEAST2: models.raw_mod's minion, a mod ON THE MINIONS, as PoB's own "Minions ..."
						-- lines (ModParser's MinionModifier LIST); with a group tag, on that group's minion alone)
						self.modList:NewMod("MinionModifier", "LIST",
							{ mod = modLib.createMod(mod.name, mod.type, mod.value, source) }, source, unpack(tags))
					elseif mod.keywordFlags or mod.modFlags then  -- (GEM22: models.raw_mod's keywords, e.g. {"Ignite"}: only that
						-- ailment's calculation, whose cfg carries KeywordFlag[ailment], CalcOffence 5206-5213; R10 MECH147: its
						-- mod_flags, e.g. {"Dot"}: ModFlag bits, every damage over time incl. ailments)
						local bits, flags = 0, 0
						for _, name in ipairs(mod.keywordFlags or { }) do
							bits = bit.bor(bits, KeywordFlag[name] or 0)
						end
						for _, name in ipairs(mod.modFlags or { }) do
							flags = bit.bor(flags, ModFlag[name] or 0)
						end
						self.modList:NewMod(mod.name, mod.type, mod.value, source, flags, bits, unpack(tags))
					else
						self.modList:NewMod(mod.name, mod.type, mod.value, source, unpack(tags))
					end
				elseif mod.kind == "Line" then
					for _, parsed in ipairs(mod.parsed) do
						self.modList:AddMod(parsed)
					end
				elseif mod.kind == "Twin" then  -- (MECHC92, R90-2: models.twin_mod) a copy of one of the build's own
					-- modifiers (bridge.rageFloor's lines) at another value, with its own flags, keyword flags and tags
					-- (the Rage tag it stood for left out), e.g. the fraction of a "per Rage" line PoB's floor drops
					if mod.minion then  -- (PARSE4: a minion's line, floored_counts.model_fractions: as a MinionModifier)
						self.modList:NewMod("MinionModifier", "LIST", { mod = modLib.createMod(mod.name, mod.type, mod.value,
							"Assumption" .. (mod.tag and (":" .. mod.tag) or ""), mod.flags or 0, mod.keywordFlags or 0,
							unpack(mod.tags or { })) }, "Assumption" .. (mod.tag and (":" .. mod.tag) or ""))
					else
					self.modList:NewMod(mod.name, mod.type, mod.value, "Assumption" .. (mod.tag and (":" .. mod.tag) or ""),
						mod.flags or 0, mod.keywordFlags or 0, unpack(mod.tags or { }))
					end
				end
			end
			return unpack(results)
		end
		configTab.bridgeWrapped = true
	end
	configTab:BuildModList()
end

-- Replace the assumptions: { mods = { {kind = "SkillData", skill = name, key = k, value = v},
-- {kind = "Condition", name = n}, {kind = "Line", line = "...", ...} } }
function bridge.setAssumptions(args)
	local mods = args.mods or { }
	for _, mod in ipairs(mods) do
		if mod.kind == "Line" then
			mod.parsed = lineMods(mod)  -- parsed once, not on every rebuild of the config list
		end
	end
	assumedMods = mods
	derivedInputs, derivedValues = { }, { }
	for _, mod in ipairs(mods) do
		if mod.kind == "Derived" then
			derivedInputs[#derivedInputs + 1] = mod
			derivedValues[mod.name] = mod.value or 0
		end
	end
	installDerived()
	installAssumptions()
	if args.later then  -- (PERF192, POE2_STATE_MEMO: engine.py sends another write that recalculates right after it)
		return { }
	end
	recalc()
	return { stats = pickStats(build.calcsTab.mainOutput, args.fields) }
end

-- How fast each of these groups' active skill is used if it were the main skill (models.press_model: a pressed
-- non-main skill counts in Full DPS at its real use, not nonstop). Each group is calculated in its own environment,
-- as calcFullDPS does; the build's main group and outputs are left as they were.
-- (MECH58) The main skill's raw Culling Strike thresholds as PoB's CalcOffence 4070-4077 reads them, before it scales the
-- crit-only one by 1 - (1 - crit)^hitRate: critical (CriticalCullPercent override or CritCanCull's threshold for the
-- enemy's rarity), regular (CullPercent override or CanCull's), inc (1 + INC CullPercent / 100), critChance (%)
-- (MECH64) cullSplitOf(env, skill) gives the same for any skill calculated as the main one (bridge.useRates' cullSplit,
-- for a Cull on another skill than the main one)
local function cullSplitOf(env, skill)
	if not skill or not skill.skillModList then
		return { critical = 0, regular = 0, inc = 1, critChance = 0 }
	end
	local mods, cfg = skill.skillModList, skill.skillCfg
	local enemyDB = env.player.enemy and env.player.enemy.modDB
	local rarity = enemyDB and (enemyDB:Flag(nil, "Condition:Unique") and "Unique"
		or (enemyDB:Flag(nil, "Condition:RareOrUnique") and "Rare")) or "Normal"
	local threshold = data.gameConstants["CullingStrike" .. rarity .. "Threshold"] or 0
	local critical = mods:Override(cfg, "CriticalCullPercent") or (mods:Flag(cfg, "CritCanCull") and threshold or 0)
	local regular = mods:Override(cfg, "CullPercent") or (mods:Flag(cfg, "CanCull") and threshold or 0)
	local output = env.player.output or { }
	-- (MECH59) heavyOnly: every CanCull that holds is Heavy Contact's (ModParser 5470: CanCull under the condition
	-- AlwaysHeavyStunning), so the regular Cull lands only on a Heavy Stun
	local heavyOnly = false
	if regular > 0 and not mods:Override(cfg, "CullPercent") then
		heavyOnly = true
		for _, row in ipairs(mods:Tabulate("FLAG", cfg, "CanCull")) do
			local tagged = false
			for _, tag in ipairs(row.mod) do
				if type(tag) == "table" and tag.type == "Condition" and tag.var == "AlwaysHeavyStunning" then
					tagged = true
				end
			end
			if not tagged then
				heavyOnly = false
			end
		end
	end
	-- (MECH63) where each CanCull that holds comes from, and its tags' kinds, for the Empowered Cull's check
	local rows = { }
	for _, row in ipairs(mods:Tabulate("FLAG", cfg, "CanCull")) do
		local tags = { }
		for _, tag in ipairs(row.mod) do
			if type(tag) == "table" and tag.type then
				tags[#tags + 1] = tag.type .. (tag.var and (":" .. tostring(tag.var)) or "")
					.. (tag.effectType and (":" .. tostring(tag.effectType)) or "")
			end
		end
		rows[#rows + 1] = { source = tostring(row.mod.source or ""), tags = table.concat(tags, ",") }
	end
	-- (MECH63) empowerOnly: every CanCull that holds is Murderous Intent's, which PoB copies onto the Empowering skill's
	-- buff (CalcActiveSkill applyExtraEmpowerMods, without the Empowered mod's Spell flag), so every hit Culls (POE2T588:
	-- Mana Tempest + Murderous Intent gave 2b75c's Explosive Spear, an attack, a 5% Cull); the game's Cull is on the
	-- Empowered uses only (Assumptions.empowered_uses)
	local empowerOnly = regular > 0 and not mods:Override(cfg, "CullPercent") and #rows > 0
	for _, row in ipairs(rows) do
		if row.source ~= "Skill:SupportEmpoweredCullPlayer" then
			empowerOnly = false
		end
	end
	return { critical = jsonNumber(critical), regular = jsonNumber(regular), heavyOnly = heavyOnly, empowerOnly = empowerOnly, rows = rows,
		inc = jsonNumber(1 + mods:Sum("INC", cfg, "CullPercent") / 100), critChance = jsonNumber(output.CritChance or 0) }
end

function bridge.cullSplit()
	local env = build.calcsTab.mainEnv
	return cullSplitOf(env, env and env.player and env.player.mainSkill)
end

-- (ROLES14, A67-472: useRates' item-triggered note) a skill's per-use cost of `resource` ("Mana" / "Life") by PoB's own
-- formula (CalcOffence's costs block) with its level cost at 0: what an item-triggered skill still pays.
-- (ROLES17; THE USER, 22 Dec: "don't assume all item-granted skills are free") only a skill an item line TRIGGERS comes here,
-- never one an item grants for you to press (Tear Through Reality, Spark: their own cost stays). Of the triggered ones, those
-- 1.0.0.md line 874 names have no cost at all, so added costs don't reach them: bridge.NO_COST_NAMED, that line's list.
bridge.NO_COST_NAMED = (function()  -- (a function: its locals stay out of the chunk's 200)
	local named = {}
	for name in ("Accelerated Growth, Armour Explosion, Battershout, Blood Explosion, Bone Shrapnel Explosion, Brambleslam, "
	.."Burning Inscription, Bursting Fen Toads, Caltrops, Catalysing Discharge, Charged Mark, Corrupted Cry, Coursing Current, "
	.."Crash Lightning, Crater, Creeping Chill, Dark Consequences, Deadly Resolve, Decompose, Electromagnetism, Elemental Discharge, "
	.."Elemental Surge, Embrace The Fall, Empowered Sparks, Fan the Flames, Fiery Death, Fiery Reclamation, Flame Pillar, "
	.."Fortifying Cry, Fragment Self, Gale Force, Grim Resurrection, Grisly Pyre, Haemocrystals, Hailstorm, Ice Fragments, "
	.."Iron Ward, Living Lightning, Mana Flare, Meteor, Molten Shower, Plague Bearer, Plague Burst, Poison Spores, Profane Decay, "
	.."Quill Burst, Righteous Descent, Shattering Spite, Skittering Stone, Soaring Midnight, Starborn Onslaught, Starfall, "
	.."Static Shocks, Summon Wolf, Tawhoa's Vengeance, Twisted Pact, Valako's Charge, Volcanic Eruption, Volcanic Steps, "
	):gmatch("%s*(.-),") do
		named[name:lower()] = true
	end
	return named
end)()

function bridge.itemAddedCost(skill, resource)  -- (a field: the chunk is near Lua's 200-local limit)
	local ml, cfg = skill.skillModList, skill.skillCfg
	if not ml or ml:Flag(cfg, "HasNoCost") then
		return 0
	end
	local effect = skill.activeEffect and skill.activeEffect.grantedEffect
	if effect and bridge.NO_COST_NAMED[tostring(effect.name or ""):lower()] then
		return 0
	end
	local base = (ml:Sum("BASE", cfg, resource.."CostNoMult") or 0) + (ml:Sum("BASE", cfg, resource.."CostBase") or 0)
	local total = ml:Sum("BASE", cfg, resource.."Cost", "Cost") or 0
	local inc = ml:Sum("INC", cfg, resource.."Cost", "Cost") or 0
	local more = ml:More(cfg, resource.."Cost") * ml:More(cfg, "Cost")
	local eff = calcLib.mod(ml, cfg, resource.."CostEfficiency", "CostEfficiency")
	if not eff or eff <= 0 then
		eff = 1
	end
	return math.max(0, math.max(0, (1 + inc / 100) * base * more / eff) + total)
end

function bridge.useRates(args)
	local calcs = require("Modules.CalcBase")
	local saved = build.mainSocketGroup
	local rates = { }
	-- (MECHB75) rows whose calculated stat set has no duration while another set of the skill has one: { entry, index,
	-- active, set index, label }, read again on that set after the loop (below)
	local durationFrom = { }
	-- (GEM5: Elemental Discharge, models.discharge_element_hits) args.config: config inputs set for this call only, as
	-- setConfig sets them ({ var = value }, false for off), put back before it returns, e.g. the three Consumed boxes
	-- PoB's triggered Elemental Discharge deals its damage under (ConfigOptions conditionIgniteConsumed etc.)
	local configTab = build.configTab
	local savedInput = { }
	if args and args.config then
		for var, value in pairs(args.config) do
			savedInput[var] = { configTab.input[var] }
			configTab.input[var] = (value ~= false and value ~= "nil") and value or nil
		end
		configTab:BuildModList()
	end
	for n, index in ipairs(args and args.indices or { }) do
		build.mainSocketGroup = index
		-- (MECHB10: args.actives[n], if given, is the active skill of that group to rate, for a skill Full DPS counts
		-- beside the group's calculated one, e.g. Poison Spores' Pustule Explosion; put back after)
		local group = build.skillsTab.socketGroupList[index]
		local active = args.actives and tonumber(args.actives[n])
		-- (initEnv's "CALCULATOR" mode reads mainActiveSkill; only "CALCS" reads mainActiveSkillCalcs: CalcSetup 2393-2397)
		local savedActive = group and group.mainActiveSkill
		if group and active and active > 0 then
			group.mainActiveSkill = active
		end
		-- (MECH82: Oil Ground's Ignite, conditions.oil_ground) args.statSets[n], if given, is the stat set of that group's
		-- active gems to rate (CALCULATOR mode reads gemInstance.statSet[grantedEffect.id]: CalcSetup 2300-2304), e.g. Oil
		-- Grenade's "Oil Ground" set, whose Fire damage the lit ground's Ignite adds; put back after
		local statSetIndex = args.statSets and tonumber(args.statSets[n])
		local savedSets = { }
		if group and statSetIndex and statSetIndex > 0 then
			for _, gemInstance in ipairs(group.gemList or { }) do
				local effect = gemInstance.gemData and gemInstance.gemData.grantedEffect
				if effect and not effect.support then
					savedSets[#savedSets + 1] = { gemInstance, gemInstance.statSet, effect.id,
						gemInstance.statSet and gemInstance.statSet[effect.id] }
					gemInstance.statSet = gemInstance.statSet or { }
					gemInstance.statSet[effect.id] = statSetIndex
				end
			end
		end
		local ok, env = pcall(calcs.initEnv, build, "CALCULATOR")
		if group and active and active > 0 then
			group.mainActiveSkill = savedActive
		end
		-- (initEnv copied the index into each activeEffect.statSet, a new table: the gems' own choice can go back now)
		for _, saved in ipairs(savedSets) do
			local gemInstance, table0, id, index0 = saved[1], saved[2], saved[3], saved[4]
			if table0 == nil then
				gemInstance.statSet = nil
			else
				gemInstance.statSet = table0
				table0[id] = index0
			end
		end
		local skill = ok and env and env.player.mainSkill
		-- (MECHB67, RESEARCH63 R63-3: models.bell_ailment_bonus) args.ailmentThreshold, if given: the enemy's ailment
		-- threshold for this call (Tempest Bell's own bell_ailment_threshold), a MORE on PoB's EnemyAilmentThreshold
		-- (CalcOffence 4810: the monster table at the enemy's level x its modifiers), so the chances below are against it
		if skill and args and args.ailmentThreshold and env.enemyDB and env.enemyLevel then
			local own = (data.monsterAilmentThresholdTable[env.enemyLevel] or 0) * calcLib.mod(env.enemyDB, nil, "EnemyAilmentThreshold")
			if own > 0 then
				env.enemyDB:NewMod("EnemyAilmentThreshold", "MORE", (tonumber(args.ailmentThreshold) / own - 1) * 100, "Bridge threshold")
			end
		end
		if skill and pcall(calcs.perform, env, true) then
			local output = env.player.output
			-- (MECHB75, probe POE2T9158 on b16: "BASE Duration 6 from Skill:SupportIceBitePlayerTwo"; MECHB76, A42-39) a
			-- support's BUFF seconds (Ice Bite I / II's, Innervate's) are SupportBuffDuration on the supported skill's own
			-- mod list since bridge.installSupportBuffDurations (PoB had put them on every skill's Duration: Bow Shot, with
			-- no duration of its own, read as kept up once per 6 s). The row's duration is the skill's own (PoB's
			-- Duration); the buff's is buffDuration: its base x the skill's DurationMod (the support adds the Duration
			-- type and PoB scaled it so, R43-9, MEDIUM), from buffDurationFrom
			local buffDuration, buffFrom = nil, nil
			if skill.skillModList then
				local buff = 0
				for _, row in ipairs(skill.skillModList:Tabulate("BASE", skill.skillCfg, "SupportBuffDuration")) do
					local id = type(row.mod.source) == "string" and row.mod.source:match("^Skill:(.+)$")
					local granted = id and data.skills[id]
					buff = buff + (tonumber(row.value) or 0)
					buffFrom = granted and granted.name or buffFrom
				end
				if buff > 0 then
					buffDuration = buff * math.max(tonumber(output.DurationMod) or 1, 0)
				end
			end
			-- (MECHR37, RESEARCH127 E3: every 1.0 player totem has a Totem Duration, 8-12 s) a totem's own skill granted
			-- beside its summoner (Shockwave Totem's Shockwave Slam, Siege / Artillery Ballista's projectiles, Dark /
			-- Flame Effigy's, Izaro's Prototype's pulse) carries no base_totem_duration: the summoning skill does
			-- (ShockwaveTotemPlayer's constant 12000), so PoB's TotemDuration for the row read 0 and the totem was taken
			-- as never re-placed. The row's totemDuration is then its summoner's: the same socket group's active skill
			-- with a BASE TotemDuration, at that skill's own TotemDuration modifiers, rounded to the server tick as
			-- CalcOffence 2128-2131 does; totemDurationFrom names it
			local totemDuration, totemDurationFrom = type(output.TotemDuration) == "number" and output.TotemDuration or nil, nil
			if (totemDuration or 0) <= 0 and ((skill.skillFlags or ((skill.activeEffect or { }).statSet or { }).skillFlags or { }).totem
					or (type(output.TotemLife) == "number" and output.TotemLife > 0)) then  -- (the Slam: TotemLife, no totem flag)
				for _, other in ipairs(env.player.activeSkillList or { }) do
					if other ~= skill and other.socketGroup == skill.socketGroup and other.skillModList then
						local base = other.skillModList:Sum("BASE", other.skillCfg, "TotemDuration")
						if base > 0 then
							local tick = data.misc.ServerTickRate or 30
							local mod = math.max(calcLib.mod(other.skillModList, other.skillCfg, "TotemDuration"), 0)
							totemDuration = math.ceil(base * mod * tick) / tick
							totemDurationFrom = other.activeEffect and other.activeEffect.grantedEffect
								and other.activeEffect.grantedEffect.name or "its summoner"
							break
						end
					end
				end
			end
			rates[#rates + 1] = {
				index = index, name = calcs.getActiveSkillDisplayName(skill), active = active,
				-- (MECHR25; GEMR25 b52758093) PoB's own weapon "Default Attack" group (CalcSetup 1853: dual daggers' Dagger
				-- Stab) out of Full DPS: models.press_choice gives it no name-keyed press (its uses are never paid)
				defaultCopy = (group and group.source == "Default Attack" and not group.includeInFullDPS) or nil,
				-- (MECHR26, POE2T32000: a staff's own Spark beside a pressed Spark gem took the press, its uses never paid)
				-- a group out of Full DPS sharing its skill's name with another enabled group that is IN Full DPS, or an
				-- item / tree-granted group (a source) beside a player's own group of that name, or the later of two such
				-- groups both out of Full DPS (press_sync charges one press a name): models.press_choice gives it no
				-- name-keyed press (the time is charged for the other group only)
				nameCopy = (function()
					if not group or group.includeInFullDPS then return nil end
					local own = skill.activeEffect and skill.activeEffect.grantedEffect and skill.activeEffect.grantedEffect.name
					if not own then return nil end
					for other, g in ipairs(build.skillsTab.socketGroupList) do
						if other ~= index and g.enabled ~= false and (g.includeInFullDPS or (group.source and not g.source)
							or ((not g.source) == (not group.source) and other < index)) then
							for _, gem in ipairs(g.gemList or { }) do
								local effect = gem.grantedEffect or (gem.gemData and gem.gemData.grantedEffect)
								if gem.enabled ~= false and effect and not effect.support and effect.name == own then
									return true
								end
							end
						end
					end
					return nil
				end)(),
				-- (MECHD33, A67-95) the row's granted effect id: Assumptions.press_mana leaves a Command row out of the
				-- side groups' Mana only where item_presses charges that same Command (models.COMMAND_SKILL_IDS)
				skillId = skill.activeEffect and skill.activeEffect.grantedEffect and skill.activeEffect.grantedEffect.id or nil,
				-- (MECHR52) its cooldown doesn't recover while its buff lasts (the game's display_this_skill_cooldown_does_
				-- not_recover_during_buff, PoB's flag NoCooldownRecoveryInDuration, read by PoB for its uptime output only,
				-- CalcOffence 2153): models.buff_wait, a use each cooldown + duration
				cooldownWaitsBuff = skill.skillModList and skill.skillModList:Flag(skill.skillCfg,
					"NoCooldownRecoveryInDuration") or nil,
				-- (MECHB10) a DetonatesAfterTime skill's fuse, PoB's DetonationTime (base x inc x more)
				detonationTime = output.DetonationTime and jsonNumber(output.DetonationTime) or nil,
				-- (R10 MECHBB3, R101-48: Earthquake's 1.0 fuse is a detonation time, but 0.5's data gives it no
				-- DetonatesAfterTime type, so no DetonationTime) the build's Detonation Time inc x more for the skill
				detonationTimeMod = skill.skillModList and (function()
					local inc, more = calcLib.mods(skill.skillModList, skill.skillCfg, "DetonationTime")
					return jsonNumber(inc * more)
				end)() or nil,
				speed = jsonNumber(output.Speed or 0), cooldown = output.Cooldown and jsonNumber(output.Cooldown) or nil,
				-- (MECHBB4, models.mana_flare_standing) its crit chance and hit chance (a spell's Critical Hits a second)
				critChance = type(output.CritChance) == "number" and jsonNumber(output.CritChance) or nil,
				hitChanceUse = type(output.HitChance) == "number" and jsonNumber(output.HitChance) or nil,
				-- (MECHB87, models.press_model) the skill's TotalDPS with the group as main: its Full DPS entry's dps, the
				-- weight when two pressed groups hold a skill of one name (they share one Full DPS scale key)
				totalDPS = type(output.TotalDPS) == "number" and jsonNumber(output.TotalDPS) or nil,
				-- (RAMP5, R77-2: a cooldown skill's stored uses, the real fight's OPENING STOCK; PoB's StoredUses =
				-- storedUses + AdditionalCooldownUses, CalcOffence 1838-1841)
				storedUses = type(output.StoredUses) == "number" and jsonNumber(output.StoredUses) or nil,
				-- (ITEMS11: assumptions.belmund_bandolier on the build's other Ammunition skills) PoB's bolts a clip and
				-- firing rate (CalcOffence 3020-3037), only for a skill that loads bolts
				boltCount = type(output.BoltCount) == "number" and jsonNumber(output.BoltCount) or nil,
				firingRate = type(output.FiringRate) == "number" and jsonNumber(output.FiringRate) or nil,
				-- (ITEMS14, AUDIT92 A67-249: Belmund's proc on top of the skill's other chance not to expend Ammunition)
				chanceNotConsumeAmmo = type(output.ChanceToNotConsumeAmmo) == "number"
					and jsonNumber(output.ChanceToNotConsumeAmmo) or nil,
				-- (TIME2; MECHB92's review: the player-time ledger orders by the FULL damage a use earns) PoB's CombinedDPS
				-- with the group as main: hits + damage over time + Ignite / Bleed / Poison
				combinedDPS = type(output.CombinedDPS) == "number" and jsonNumber(output.CombinedDPS) or nil,
				-- (MECHR11, models.SIDE_DOT) the skill's PLAIN damage over time, PoB's TotalDot: what its group puts in
				-- Full DPS's pooled "Full DoT DPS" entry (Calcs.lua 197-198), for a pressed group's share of it
				totalDot = type(output.TotalDot) == "number" and output.TotalDot > 0 and jsonNumber(output.TotalDot) or nil,
				-- (MECH79, conditions' Incinerate fuel) one use's Mana cost, PoB's ManaCost
				manaCost = type(output.ManaCost) == "number" and jsonNumber(output.ManaCost) or nil,
				-- (META2, A67-293) a Weaver-socketed throw's own share of the socketed traps' summed base Mana cost
				-- (bridge.weaverSumCosts): the other reading's cost is manaCost x this
				weaverOwnShare = skill.weaverOwnShare and jsonNumber(skill.weaverOwnShare) or nil,
				-- (ITEMS14, Cradle of Blood's charges per 1% of maximum Life in a skill's Upfront Cost) PoB's LifeCost
				-- (ROLES18) with a % of maximum Life cost's Life (bridge.percentLifeCost)
				lifeCost = (type(output.LifeCost) == "number" or output.LedgerPercentLifeCost)
					and jsonNumber((type(output.LifeCost) == "number" and output.LifeCost or 0) + (output.LedgerPercentLifeCost or 0)) or nil,
				-- (MECH140, R93-16: Animus Splinters' press costs its % of the socketed skills' BASE costs, then the meta's
				-- own cost modifiers) the level table's Mana cost x the supports' SupportManaMultiplier (CalcOffence 2217-2245's
				-- finalBaseCost before INC / MORE / efficiency), and this skill's Mana cost modifiers as CalcOffence 2310-2316
				-- reads them: costInc (INC ManaCost, Cost), costMore (MORE ManaCost x Cost), effInc / effMore (ManaCostEfficiency,
				-- CostEfficiency)
				baseManaCost = (function()
					local level = skill.activeEffect and skill.activeEffect.grantedEffectLevel
					local mana = level and level.cost and level.cost.Mana
					if not mana or not skill.skillModList then
						return nil
					end
					local mult = math.floor(skill.skillModList:More(skill.skillCfg, "SupportManaMultiplier") * 10000) / 10000
					return jsonNumber(mana / ((data.costs and data.costs.Mana and data.costs.Mana.Divisor) or 1) * mult)
				end)(),
				costMods = skill.skillModList and {
					costInc = jsonNumber(skill.skillModList:Sum("INC", skill.skillCfg, "ManaCost", "Cost")),
					costMore = jsonNumber(skill.skillModList:More(skill.skillCfg, "ManaCost") * skill.skillModList:More(skill.skillCfg, "Cost")),
					effInc = jsonNumber(skill.skillModList:Sum("INC", skill.skillCfg, "ManaCostEfficiency", "CostEfficiency")),
					effMore = jsonNumber(skill.skillModList:More(skill.skillCfg, "ManaCostEfficiency", "CostEfficiency")),
				} or nil,
				-- (MECHB64, models.mana_cap_row) its Mana a second used nonstop, PoB's ManaPerSecondCost (a channel's
				-- per-second cost, GEM15's cast-speed override in it; else ManaCost x Speed)
				manaPerSecond = type(output.ManaPerSecondCost) == "number" and jsonNumber(output.ManaPerSecondCost) or nil,
				lifePerSecond = type(output.LifePerSecondCost) == "number" and jsonNumber(output.LifePerSecondCost) or nil,
				-- (ROLES18, an OVERCOUNT: assumptions.side_mana_spend) the level's cost is by the MINUTE while channelled
				-- (Cyclone, Flameblast, Snipe ...): PoB's per-second fields above are that channel's own rate, and its upfront
				-- cost, if any (Volcano, Oil Barrage), is manaCost alone
				channelCost = (function()
					local level = skill.activeEffect and skill.activeEffect.grantedEffectLevel
					local cost = level and level.cost
					return cost and ((cost.ManaPerMinute or 0) > 0 or (cost.LifePerMinute or 0) > 0) and true or nil
				end)(),
				-- (MECHC63, conditions.RAGE_COST_LINE) one use's upfront Rage cost, PoB's RageCost
				rageCost = type(output.RageCost) == "number" and jsonNumber(output.RageCost) or nil,
				esPerSecond = type(output.ESPerSecondCost) == "number" and jsonNumber(output.ESPerSecondCost) or nil,  -- (MECHB66)
				repeats = jsonNumber(output.Repeats or 1),
				-- (GEM67, models.mortar_landed: a mortar skill's projectiles that land on the boss) PoB's ProjectileCount
				-- and AreaOfEffectRadius (units) for the skill as calculated
				projectileCount = type(output.ProjectileCount) == "number" and jsonNumber(output.ProjectileCount) or nil,
				areaRadius = type(output.AreaOfEffectRadius) == "number" and jsonNumber(output.AreaOfEffectRadius) or nil,
				-- (MECHB86, models.granted_main_model: "Hits with this Weapon" per weapon; RESEARCH78 R78-3) which weapon an
				-- Attack hits with: "both" when dual wielding and each use hits with both (PoB's doubleHitsWhenDualWielding /
				-- combinesHitsWhenDualWielding, CalcOffence 3200-3215), "alternate" when dual wielding otherwise (PoB's default
				-- for a bothWeaponAttack: the uses alternate hands), "main" / "off" with one weapon only; nil for a non-Attack
				-- (MECHR53 row 2, real PoB POE2T36031: every attack's row read nil) current PoB keeps the flags on the stat
				-- set (CalcActiveSkill 170-177: activeEffect.statSet.skillFlags, CALCULATOR mode); activeSkill.skillFlags is
				-- v0.23's, as activeSkills' "disabled" and the stats' 2559 read them
				weapons = (function()
					local flags = skill.skillFlags or ((skill.activeEffect or { }).statSet or { }).skillFlags or { }
					return flags.attack and ((flags.bothWeaponAttack
						and ((skill.skillData.doubleHitsWhenDualWielding or skill.skillData.combinesHitsWhenDualWielding)
							and "both" or "alternate"))
					or (flags.weapon1Attack and "main") or (flags.weapon2Attack and "off")) or nil
				end)(),
				-- (MECH57) its minion's counted skill's uses per second, PoB's minion Speed (cooldown-capped, CalcOffence 3008)
				minionSpeed = env.minion and env.minion.output and type(env.minion.output.Speed) == "number"
					and jsonNumber(env.minion.output.Speed) or nil,
				-- (MECHB83, A44-24: Sniper's Mark used up by minions' crits, Assumptions.side_crits) its minion's counted
				-- skill's crit chance and hit chance (PoB's minion CritChance / HitChance, %)
				minionCritChance = env.minion and env.minion.output and type(env.minion.output.CritChance) == "number"
					and jsonNumber(env.minion.output.CritChance) or nil,
				minionHitChance = env.minion and env.minion.output and type(env.minion.output.HitChance) == "number"
					and jsonNumber(env.minion.output.HitChance) or nil,
				-- (BEAST3: a tamed beast's Armour Break, conditions.beast_breaks) its minion's counted skill's average
				-- Physical hit, not a critical one (PoB's minion PhysicalHitAverage, before the boss's mitigation)
				minionPhysicalHit = env.minion and env.minion.output and type(env.minion.output.PhysicalHitAverage) == "number"
					and jsonNumber(env.minion.output.PhysicalHitAverage) or nil,
				-- (BEAST4: a tamed beast's trail catching the boss, conditions.beast_ground_share) its minion's movement
				-- speed multiplier with its action speed (CalcDefence 1926-1930 on the minion actor, CalcPerform 3521:
				-- "Companions / Minions have N% increased Movement Speed", Bond of the Cat's companion_movement_speed_+%)
				minionMoveSpeed = env.minion and env.minion.output
					and type(env.minion.output.EffectiveMovementSpeedMod) == "number"
					and jsonNumber(env.minion.output.EffectiveMovementSpeedMod) or nil,
				duration =output.Duration and jsonNumber(output.Duration) or nil,
				buffDuration = buffDuration and jsonNumber(buffDuration) or nil,  -- (MECHB75 / MECHB76, above)
				buffDurationFrom = buffDuration and buffFrom or nil,
				-- (MECHC51, R44-5) the skill's Skill Effect Duration multiplier (CalcOffence's DurationMod), for a
				-- duration the skill's own data doesn't carry (Charged Staff's 6 s a Power Charge)
				durationMod = type(output.DurationMod) == "number" and jsonNumber(output.DurationMod) or nil,
				-- (MECHB39: models.totem_deaths) a totem skill's own totem duration with the build's modifiers
				totemDuration = totemDuration and jsonNumber(totemDuration) or nil,
				totemDurationFrom = totemDurationFrom,  -- (MECHR37, above: the summoner's when the row's own read 0)
				-- (MECHB40: models.tawhoa_model) a totem skill's totem's Life with the build's modifiers (PoB's TotemLife,
				-- CalcOffence 1944-1945: the ally life table x the totem's multiplier x TotemLife inc / more)
				totemLife = type(output.TotemLife) == "number" and jsonNumber(output.TotemLife) or nil,
				-- (SEARCH42, AUDIT40 A40-52: inner.upkeep_candidates) the player's time to place one totem: PoB's
				-- TotemPlacementTime (CalcOffence 1918-1925: 1 / (the base Totem / Ballista placement time's speed x
				-- TotemPlacementSpeed inc / more x ActionSpeedMod))
				totemPlacementTime = type(output.TotemPlacementTime) == "number" and jsonNumber(output.TotemPlacementTime) or nil,
				-- (MECHB39: models.duration_press_rate) a Projectile skill's Duration is its projectiles' life, not a
				-- thing kept up: pressing again adds projectiles
				projectile = (skill.skillTypes and skill.skillTypes[SkillType.Projectile]) and true or nil,
				castTime = jsonNumber(skill.activeEffect.grantedEffect.castTime or 0),
				-- (MECHB51: models.bear_stance_model) the divisor PoB puts on an attack's base time (CalcOffence 2839:
				-- baseTime / round((1 + inc / 100) x more, 2)) with the main hand's cfg, and the BASE "Speed" seconds in that base
				-- time (2741-2743): so a model can turn base seconds into final ones
				speedMod = (function()
					local cfg = skill.weapon1Cfg or skill.skillCfg
					local list = skill.skillModList
					local inc = list:Sum("INC", cfg, "Speed")
					return jsonNumber(round((1 + inc / 100) * list:More(cfg, "Speed"), 2))
				end)(),
				baseSpeedAdd = jsonNumber(skill.skillModList:Sum("BASE", skill.weapon1Cfg or skill.skillCfg, "Speed")),
				-- PoB's HitTime or Time; NOTE Time is 1 / Speed AFTER the cooldown cap (CalcOffence 3008 then 3052), so for a
				-- cooldown-capped skill it is the capped interval, not one use (models.press_action, MECH94)
				time = (output.HitTime or output.Time) and jsonNumber(output.HitTime or output.Time) or nil,
				-- (MECH94: conditions.Conditions._creeping_chill_magnitude) an Ice Crystal skill's crystal Life with the
				-- build's modifiers (CalcOffence 1724-1726) and its Chill magnitude multiplier (5689)
				iceCrystalLife = (type(output.IceCrystalLife) == "number" and output.IceCrystalLife > 0)
					and jsonNumber(output.IceCrystalLife) or nil,
				chillEffectMod = type(output.ChillEffectMod) == "number" and jsonNumber(output.ChillEffectMod) or nil,
				-- (MECHB47: models.press_action) one use's rate BEFORE the cooldown cap: PoB's CastRate (CalcOffence 2983-3003:
				-- 1 / (cast or attack time) with the build's speed, action speed and totem speed), set before Speed is capped at
				-- 3008; an attack's own pass output where the combined one lacks it. A Warcry's is 1 / its WarcryCastTime
				-- (calcWarcryCastTime, 435: warcry speed and action speed in it): PoB's CastRate multiplies that by the action
				-- speed a second time (2978 then 2985, probe POE2T4700: 0.8 s base, action speed 0.517, WarcryCastTime 1.547 s,
				-- CastRate 1 / 2.99 s); an instant Warcry (WarcryCastTime 0) one server tick
				castRate = (type(output.WarcryCastTime) == "number" and (output.WarcryCastTime > 0
						and jsonNumber(1 / output.WarcryCastTime) or jsonNumber(data.misc.ServerTickRate)))
					or (type(output.CastRate) == "number" and output.CastRate > 0 and jsonNumber(output.CastRate))
					or (output.MainHand and type(output.MainHand.CastRate) == "number" and output.MainHand.CastRate > 0
						and jsonNumber(output.MainHand.CastRate)) or nil,
				-- each ailment's stacks at that speed over the most that count (PoB: chance x duration x rate / max)
				stackPotential = setmetatable({ Ignite = output.IgniteStackPotential and jsonNumber(output.IgniteStackPotential),
					Bleed = output.BleedStackPotential and jsonNumber(output.BleedStackPotential),
					Poison = output.PoisonStackPotential and jsonNumber(output.PoisonStackPotential) }, { __jsontype = "object" }),
			}
			-- (MECHB7, for COVE8: a side skill's own Heavy Stun buildup, hit / crit chance and per-type averages under
			-- PoB's own output names, models.HEAVY_STUN_GROUP_FIELDS: Practical Magic on a stunning side skill)
			local entry = rates[#rates]
			-- (MECHR48, row (n)'s hit readers) whether this skill hits with BOTH weapons each use, as the main skill's
			-- DualWieldDoubleHits (PoB's bothWeaponAttack with doubleHitsWhenDualWielding, CalcOffence 1287): the side
			-- readers (conditions.both_hands_hits) count each hand's hit; nil otherwise
			do
				local flags = skill.skillFlags or ((skill.activeEffect or { }).statSet or { }).skillFlags or { }
				if flags.bothWeaponAttack and skill.skillData and skill.skillData.doubleHitsWhenDualWielding then
					entry.doubleHits = true
				end
			end
			-- (R10 MECHBB3; AUDIT66 A66-9, 1.0.0 line 854: a cooldown now starts when the skill's EFFECT begins, so one
			-- use's cycle is the use time to the effect + the cooldown; models.cooldown_at_effect_1_0) a cooldown skill's
			-- Cooldown Recovery multiplier (INC / MORE only: calcSkillCooldown divides the base + added seconds by it,
			-- CalcOffence 334), the added seconds the tool's own CooldownAtEffect10 lines put in (left out by the model),
			-- whether it's triggered or channelled (any skill type, not only Spells) and PoB's
			-- CooldownDoesNotLimitSkillSpeed flag
			-- (R10 MECHBB3, 1.0.0 line 908: crossbow ammo reloads in the background; models.background_reload_1_0) a
			-- Crossbow bolt skill's effective reload seconds (PoB's EffectiveReloadTime, CalcOffence 3036), so a side
			-- group's row says it is an ammo skill whose firing hides the main skill's reload
			if type(output.EffectiveReloadTime) == "number" and output.EffectiveReloadTime > 0 then
				entry.reloadTime = jsonNumber(output.EffectiveReloadTime)
			end
			if output.Cooldown and skill.skillModList then
				entry.cooldownRecoveryMod = jsonNumber(calcLib.mod(skill.skillModList, skill.skillCfg, "CooldownRecovery"))
				entry.cooldownAdded10 = (function()
					local total = 0
					for _, row in ipairs(skill.skillModList:Tabulate("BASE", skill.skillCfg, "CooldownRecovery")) do
						if tostring(row.mod.source or "") == "Assumption:CooldownAtEffect10" then
							total = total + (tonumber(row.value) or 0)
						end
					end
					return total ~= 0 and jsonNumber(total) or nil
				end)()
				entry.cooldownTriggered = ((skill.skillTypes and skill.skillTypes[SkillType.Triggered])
					or (skill.skillFlags or ((skill.activeEffect or { }).statSet or { }).skillFlags or { }).triggered
					or (skill.skillData and skill.skillData.triggered))
					and true or nil
				entry.cooldownChannel = (skill.skillTypes and skill.skillTypes[SkillType.Channel]) and true or nil
				entry.cooldownNoLimit = skill.skillModList:Flag(skill.skillCfg, "CooldownDoesNotLimitSkillSpeed") and true or nil
			end
			-- (MECHB75; SEARCH45's POE2T9362 / 9367, b16 +8% duration x0.98) a skill's duration can live in another stat
			-- set than the calculated one: Tornado Shot's Tornado (its 2nd set, base_skill_effect_duration) beside its
			-- Impact (none), so with Impact calculated the row read no duration and nothing kept the tornadoes up. Where
			-- the calculated set has none and the caller named no set, the first other set with PoB's duration flag gives
			-- the duration (durationSet: its label), read after the loop
			if not entry.duration and not statSetIndex then
				local effect = skill.activeEffect
				local sets = effect and effect.grantedEffect and effect.grantedEffect.statSets or { }
				local cur = effect and effect.statSet
				local curLabel = cur and ((cur.statSet and cur.statSet.label) or cur.label)
				for k, set in ipairs(sets) do
					if set.label ~= curLabel and set.baseFlags and set.baseFlags.duration then
						durationFrom[#durationFrom + 1] = { entry, index, active, k, set.label }
						break
					end
				end
			end
			-- (MECHB67) with args.ailmentThreshold: the chance a hit inflicts Shock / Ignite / Chill (on hit x (1 - crit) +
			-- on crit x crit, as shockChancePerHit) and each one's duration, against that threshold
			if args and args.ailmentThreshold then
				local crit = (output.CritChance or 0) / 100
				local src = (type(output.ShockChanceOnHit) == "number" or not output.MainHand) and output or output.MainHand
				local chances = { }
				for _, ailment in ipairs({ "Shock", "Ignite", "Chill" }) do
					local onHit, onCrit = src[ailment .. "ChanceOnHit"], src[ailment .. "ChanceOnCrit"]
					if type(onHit) == "number" then
						chances[ailment] = jsonNumber(onHit * (1 - crit) + (onCrit or onHit) * crit)
					end
					local lasts = output[ailment .. "Duration"] or src[ailment .. "Duration"]
					if type(lasts) == "number" then
						chances[ailment .. "Duration"] = jsonNumber(lasts)
					end
				end
				-- (MECHB69, RESEARCH64 R64-8: Freeze and Electrocute on the Bell count as Cold / Lightning) each one's
				-- average buildup a hit, % of the given threshold: PoB's BuildupAvg is against its poise threshold
				-- (CalcOffence 5570: the poise table x its modifiers, the MORE above among them), so x that / the threshold
				local given = tonumber(args.ailmentThreshold) or 0
				for _, ailment in ipairs({ "Freeze", "Electrocute" }) do
					local built = output[ailment .. "BuildupAvg"]
					if type(built) == "number" and built > 0 and given > 0 and env.enemyLevel then
						local poise = (data.monsterPoiseThresholdTable[env.enemyLevel] or 0) * calcLib.mod(env.enemyDB, nil,
							"PoiseThreshold", ailment .. "Threshold", "EnemyAilmentThreshold")
						chances[ailment .. "Buildup"] = jsonNumber(built * math.floor(poise) / given)
					end
				end
				entry.ailmentChances = setmetatable(chances, { __jsontype = "object" })
			end
			-- (MECH64, conditions.cull_window_scale's other skill) where this skill Culls, its Culling multiplier, hit
			-- chance, hit DPS and raw thresholds, so a Cull on another skill than the main one is priced at its own hits
			if type(output.CullMultiplier) == "number" and output.CullMultiplier > 1 then
				entry.cullMultiplier = jsonNumber(output.CullMultiplier)
				entry.hitChance = jsonNumber(output.HitChance or 100)
				entry.hitDPS = jsonNumber(output.TotalDPS or 0)
				entry.cullSplit = cullSplitOf(env, skill)
			end
			-- (MECH63, Assumptions.empowered_uses) a Warcry's Empowered attacks per use, PoB's Num<Warcry>Empowers
			-- (CalcPerform 2196-2215: its Power over the boss's, its extra Empowers), named as CalcPerform names it
			if skill.skillTypes and skill.skillTypes[SkillType.Warcry] then
				-- (MECH96: conditions.use_ceiling, for every reader of the row: a Warcry's PoB Speed counts the action
				-- speed twice, its castRate doesn't; MECHB47 flagged rows only inside Assumptions.rate_presses)
				entry.warcry = true
				local warcryName = entry.name:gsub(" Cry", ""):gsub("'s", ""):gsub(" ", "")
				local count = env.player.modDB:Sum("BASE", nil, "Num" .. warcryName .. "Empowers")
				entry.warcryEmpowers = count > 0 and jsonNumber(count) or nil
				-- (MECHB40: models.echoing_power_model) the Power PoB counts (CalcPerform 2201's formula, global) and this
				-- Warcry's Empowers per Power and cap (its WarcryPowerPer / WarcryPowerCap stats)
				local modDB = env.player.modDB
				entry.warcryPower = jsonNumber(modDB:Override(nil, "WarcryPower") or math.max((modDB:Sum("BASE", nil, "WarcryPower") or 0)
					* (1 + (modDB:Sum("INC", nil, "WarcryPower") or 0) / 100), (modDB:Sum("BASE", nil, "MinimumWarcryPower") or 0)))
				entry.warcryPowerPer = jsonNumber(skill.skillModList:Sum("BASE", nil, "WarcryPowerPer") or 0)
				entry.warcryPowerCap = jsonNumber(skill.skillModList:Sum("BASE", nil, "WarcryPowerCap") or 0)
			end
			-- (MECHB12, AUDIT25 A25-2: Minion Pact) the group's minion's maximum Life, which PoB calculates only for the
			-- main skill's minion (env.minion)
			if env.minion and type(env.minion.output.Life) == "number" then
				entry.minionLife = jsonNumber(env.minion.output.Life)
				entry.minionLevel = jsonNumber(env.minion.level)  -- (MECHB90: the Skeletal Clerics' Heal, models.cleric_heal)
				-- (MECHB92, R83-5) the minion's cast speed multiplier (its own and your minion modifiers): how often a
				-- Skeletal Cleric recasts its Heal (models.cleric_heal_share)
				entry.minionCastSpeed = jsonNumber(calcLib.mod(env.minion.modDB, { flags = ModFlag.Cast }, "Speed"))
				-- (GEMR37, MECHR44's UNDER: new_nodes.hound_explosion) the minion's damage multiplier on a Fire Spell Area hit
				-- of its own (the Infernal Hound's Command explosion, GSPlayerHellHoundSuicideExplode: not a PoB skill, so
				-- PoB never applies the minion's modifiers to it): (1 + INC / 100) x MORE over Damage, FireDamage and
				-- ElementalDamage on the minion actor's modDB (your MinionModifier lines and its own), the tool's own
				-- model mods (source "Assumption...") left out
				do
					local cfg = { flags = bit.bor(ModFlag.Spell, ModFlag.Hit, ModFlag.Area),
						keywordFlags = bit.bor(KeywordFlag.Spell, KeywordFlag.Fire, KeywordFlag.Hit) }
					local inc, more = 0, 1
					for _, kind in ipairs({ "INC", "MORE" }) do
						for _, row in ipairs(env.minion.modDB:Tabulate(kind, cfg, "Damage", "FireDamage", "ElementalDamage")) do
							if not tostring(row.mod.source or ""):find("^Assumption") and type(row.value) == "number" then
								if kind == "INC" then inc = inc + row.value else more = more * (1 + row.value / 100) end
							end
						end
					end
					entry.minionFireSpellHit = jsonNumber(math.max((1 + inc / 100) * more, 0))
					-- (GEMR37 round 3, the manager 17:52: the UNDER the note named) the same hit's conversion, gains,
					-- penetration and crit pieces, as CalcOffence applies them to a Fire Spell Area hit: global conversion of
					-- Fire (processDamageConversion: DamageConvertToX, FireDamageConvertToX, ElementalDamageConvertToX,
					-- NonChaosDamageConvertToX, scaled to 100%; the explosion has no skill conversion, so one step), gains from
					-- the unconverted base (buildGainTable's names), each type's share x its OWN type's modifiers (calcDamage's
					-- damageStatsForTypes), each type's penetration / minimum (the resist step: XPenetration +
					-- ElementalPenetration, ChaosPenetration), crit pieces (base / INC / MORE CritChance, CritChanceCap,
					-- CritMultiplier BASE x INC x MORE, the enemy's SelfCritChance / SelfCritMultiplier); the skill's own base
					-- crit is the export's (Python). The tool's model mods (source "Assumption...") left out throughout.
					do
						local mdb = env.minion.modDB
						local edb = env.enemyDB or (env.enemy and env.enemy.modDB)
						local function own(kind, cfgx, ...)
							local total = kind == "MORE" and 1 or 0
							for _, row in ipairs(mdb:Tabulate(kind, cfgx, ...)) do
								if not tostring(row.mod.source or ""):find("^Assumption") and type(row.value) == "number" then
									if kind == "MORE" then total = total * (1 + row.value / 100) else total = total + row.value end
								end
							end
							return total
						end
						local elemental = { Fire = true, Cold = true, Lightning = true }
						local base = { flags = bit.bor(ModFlag.Spell, ModFlag.Hit, ModFlag.Area),
							keywordFlags = bit.bor(KeywordFlag.Spell, KeywordFlag.Fire, KeywordFlag.Hit) }
						local conv, total = { }, 0
						for _, to in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
							conv[to] = math.max(own("BASE", base, "DamageConvertTo" .. to, "FireDamageConvertTo" .. to,
								"ElementalDamageConvertTo" .. to, "NonChaosDamageConvertTo" .. to), 0)
							total = total + conv[to]
						end
						local scale = total > 100 and 100 / total or 1
						local types = { }
						for _, to in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
							local gain = math.max(own("BASE", base, "DamageAs" .. to, "DamageGainAs" .. to, "FireDamageAs" .. to,
								"FireDamageGainAs" .. to, "ElementalDamageAs" .. to, "ElementalDamageGainAs" .. to,
								"NonChaosDamageAs" .. to, "NonChaosDamageGainAs" .. to), 0)
							local share = conv[to] * scale / 100 + gain / 100
							if to == "Fire" then share = share + 1 - math.min(total, 100) / 100 end
							if share > 0 then
								local kw = KeywordFlag[to] or 0
								local tcfg = { flags = base.flags, keywordFlags = bit.bor(KeywordFlag.Spell, KeywordFlag.Hit, kw) }
								local names = elemental[to] and { "Damage", to .. "Damage", "ElementalDamage" } or { "Damage", to .. "Damage" }
								local mult = (1 + own("INC", tcfg, unpack(names)) / 100) * own("MORE", tcfg, unpack(names))
								local pen, minPen = 0, 0
								if elemental[to] then
									pen = own("BASE", tcfg, to .. "Penetration", "ElementalPenetration")
									minPen = own("BASE", tcfg, to .. "PenetrationMinimum", "ElementalPenetrationMinimum")
								elseif to == "Chaos" then
									pen = own("BASE", tcfg, "ChaosPenetration")
								end
								types[to] = { share = jsonNumber(share), mult = jsonNumber(math.max(mult, 0)), pen = jsonNumber(pen),
									minPen = jsonNumber(minPen),
									-- (GEMR37 round 4, the manager 18:07) PoB's Min / Max damage MOREs of the type (calcDamage)
									minMore = jsonNumber(own("MORE", tcfg, "Min" .. to .. "Damage")),
									maxMore = jsonNumber(own("MORE", tcfg, "Max" .. to .. "Damage")) }
								-- (GEMR37 round 4) the boss's side as the hit step reads it: its damage taken, (1 + INC / 100) x MORE
								-- over DamageTaken / XDamageTaken (+ INC ElementalDamageTaken for an element: CalcOffence 4099-4190),
								-- and its resistance from the enemy's mods (calcResistForType: Override, else BASE XResist (+
								-- ElementalResist) x its INC / MORE, clamped by the config's maximum and the floor: curses and
								-- exposure land here). Physical stays the config's reduction (Python; armour per hit not read).
								if edb then
									local tinc = edb:Sum("INC", tcfg, "DamageTaken", to .. "DamageTaken")
										+ (elemental[to] and edb:Sum("INC", tcfg, "ElementalDamageTaken") or 0)
									types[to].taken = jsonNumber(math.max((1 + tinc / 100) * edb:More(tcfg, "DamageTaken", to .. "DamageTaken"), 0))
									if to ~= "Physical" then
										local res = edb:Override(tcfg, to .. "Resist")
										if not res then
											local en = elemental[to] and "ElementalResist" or nil
											res = edb:Sum("BASE", tcfg, to .. "Resist", en) * math.max(calcLib.mod(edb, tcfg, to .. "Resist", en), 0)
										end
										local maxRes = edb:Flag(nil, "DoNotChangeMaxResFromConfig") and data.misc.EnemyMaxResist
											or math.min(math.max(env.configInput["enemy" .. to .. "Resist"] or data.misc.EnemyMaxResist,
												data.misc.EnemyMaxResist), data.misc.MaxResistCap)
										types[to].resist = jsonNumber(math.max(math.min(res, maxRes), data.misc.ResistFloor))
									end
								end
							end
						end
						local cap = mdb:Override(nil, "CritChanceCap") or mdb:Sum("BASE", base, "CritChanceCap")
						entry.minionHoundHit = { types = types,
							critBase = jsonNumber(own("BASE", base, "CritChance") + (edb and edb:Sum("BASE", nil, "SelfCritChance") or 0)),
							critInc = jsonNumber(own("INC", base, "CritChance") + (edb and edb:Sum("INC", nil, "SelfCritChance") or 0)),
							critMore = jsonNumber(own("MORE", base, "CritChance")),
							critCap = jsonNumber(type(cap) == "number" and cap > 0 and cap or 100),
							noCritMulti = mdb:Flag(base, "NoCritMultiplier") and true or false,
							critMulti = jsonNumber(1 + math.max(0, (own("BASE", base, "CritMultiplier") / 100
								* (1 + own("INC", base, "CritMultiplier") / 100) * own("MORE", base, "CritMultiplier")
								+ (edb and edb:Sum("BASE", nil, "SelfCritMultiplier") or 0) / 100)
								* (1 + (edb and edb:Sum("INC", nil, "SelfCritMultiplier") or 0) / 100))) }
					end
				end
				-- (MECHB82) and its Life regenerated a second (CalcDefence's LifeRegenRecovery on the minion actor), for
				-- Minion Pact's uses per Kill (models.minion_regen / pact_uses_per_kill)
				if type(env.minion.output.LifeRegenRecovery) == "number" then
					entry.minionLifeRegen = jsonNumber(env.minion.output.LifeRegenRecovery)
				end
				-- (MECHB87, MECH124's (1): models.minion_boss_kills) the minion's defences against the boss's hits, from
				-- calcs.defence on the minion actor (CalcPerform 3440; useRates skips the EHP estimations, so the
				-- per-type damage-taken multipliers are summed here as CalcDefence 2276-2289 does): its Energy Shield,
				-- Armour, resistances, base Physical reduction and cap, evade chance against the enemy's accuracy, block
				-- chances, and each type's "damage taken when hit" multiplier
				local mo, mdb = env.minion.output, env.minion.modDB
				local d = setmetatable({ }, { __jsontype = "object" })
				for _, field in ipairs({ "EnergyShield", "Armour", "FireResist", "ColdResist", "LightningResist", "ChaosResist",
						"BasePhysicalDamageReductionWhenHit", "PhysicalDamageReductionMax", "EvadeChance", "BlockChance",
						"SpellBlockChance" }) do
					if type(mo[field]) == "number" then
						d[field] = jsonNumber(mo[field])
					end
				end
				if mdb then
					for _, kind in ipairs({ "Physical", "Fire", "Cold", "Lightning", "Chaos" }) do
						local elem = kind == "Fire" or kind == "Cold" or kind == "Lightning"
						local inc = mdb:Sum("INC", nil, "DamageTaken", kind .. "DamageTaken", "DamageTakenWhenHit",
							kind .. "DamageTakenWhenHit") + (elem and mdb:Sum("INC", nil, "ElementalDamageTaken",
							"ElementalDamageTakenWhenHit") or 0)
						local more = mdb:More(nil, "DamageTaken", kind .. "DamageTaken", "DamageTakenWhenHit",
							kind .. "DamageTakenWhenHit") * (elem and mdb:More(nil, "ElementalDamageTaken",
							"ElementalDamageTakenWhenHit") or 1)
						d[kind .. "Taken"] = jsonNumber(math.max((1 + inc / 100) * more, 0))
					end
				end
				entry.minionDefence = d
			end
			-- (MECHB67 / MECHB68, the manager's item 4; probe POE2T9065) the group's minion's Cooldown Recovery for its
			-- Command skills: every MinionModifier PoB gave it (initMinionModDB, built for the main skill's minion only):
			-- items' "Minions have N% increased Cooldown Recovery Rate", the tree's "... for Command Skills" lines (tagged
			-- Condition CommandableSkill: SkillStatMap 2678-2686, ModCache 6283), as PoB's calculation of the Command's
			-- own minion skill reads them (example build 6's Gas Arrow: 6 s / 2.79 = 2.15 s, PoB's 2.178 s after its
			-- server-tick rounding)
			if env.minion and env.minion.modDB then
				entry.commandRecovery = jsonNumber(calcLib.mod(env.minion.modDB, { skillCond = { CommandableSkill = true } },
					"CooldownRecovery"))
			end
			-- (MECHB65, COV58: models.infernal_legion_model) where the minion stands: its counted skill's Melee flag as
			-- PoB resolves it by the minion's weapon (CalcActiveSkill 537-540: a Bow drops it, so the Skeletal Sniper's
			-- MinionMeleeBow is not melee), and its monster's attackRange (Data/Minions.lua / Spectres.lua, 10 a metre)
			if env.minion and env.minion.minionData then
				-- (PoB keeps a skill's flags on its statSet, CalcActiveSkill 168-177 / 430-437, not on the skill)
				local mskill = env.minion.mainSkill
				local effect = mskill and mskill.activeEffect
				local mflags = mskill and (mskill.skillFlags or (effect and effect.statSet and effect.statSet.skillFlags))
				entry.minionMelee = mflags and (mflags.melee and true or false) or nil
				entry.minionRange = type(env.minion.minionData.attackRange) == "number"
					and jsonNumber(env.minion.minionData.attackRange) or nil
				entry.minionName = env.minion.minionData.name
			end
			-- (MECHB14: Toxic Growth's Pustule Limit, models.pustule_cap) the scored set's
			-- number_of_poisonbloom_arrow_bloom_allowed with quality, plus "+N to Limit" lines, which PoB maps to
			-- AdditionalCooldownUses (SkillStatMap base_limit_+; ModCache "Skills have +1 to Limit")
			local set = skill.activeEffect.statSet
			set = set and (set.statSet or set)
			if set and set.constantStats then
				local okStats, stats = pcall(calcLib.buildSkillInstanceStats, skill.activeEffect, skill.activeEffect.grantedEffect, set,
					altGemQuality())
				local base = okStats and stats and stats["number_of_poisonbloom_arrow_bloom_allowed"]
				if base and base > 0 then
					entry.pustuleLimit = jsonNumber(base + bridge.limitAdds(skill.skillModList, skill.skillCfg))  -- (POBA2: the Limit, not uses)
					entry.pustuleLimitBase = jsonNumber(base)  -- (R10 MECHBB1: models.toxic_growth_limit swaps it for 1.0's 12)
				end
				-- (MECHB39, SEARCH28 item 4a: a chosen press rate for a duration skill, models.press_use_rate) how many of
				-- its instances can be up at once: its own "number_of_X_allowed" / "base_number_of_X_allowed" stat
				-- (Lightning Rod's number_of_lightning_rods_allowed 10), plus "+N to Limit" lines (AdditionalCooldownUses, as
				-- the Pustules above). Totems and minions have their own limits (totemLimit, summon.limit): left out here.
				-- (RAMP13, coverage: an UNDERCOUNT of "+N to Limit" lines before) Limit stats named otherwise, each the
				-- skill's own instance cap: Thunderstorm's "[Limit] {0} Thunderstorm", Solar Orb's, Profane Ritual's
				-- "[Limit] {0} active rituals"; Flame Wall's number_of_allowed_firewalls 3 is a cap with no text and no Limit
				-- type, so no "+N to Limit" line reaches it (Overabundance: "Only applies to restrictions that use the word
				-- Limit"): taken as is ("hidden")
				local namedLimits = { lightning_storm_max_number_of_storms = true, solar_orb_base_maximum_number_of_orbs = true,
					ritual_of_power_maximum_number_of_rituals = true, number_of_allowed_firewalls = "hidden" }
				local most, hidden
				for id, value in pairs(okStats and stats or {}) do
					if type(value) == "number" and value > 0 and (id:match("^number_of_.+_allowed$")
						or id:match("^base_number_of_.+_allowed$") or namedLimits[id]) then
						if not id:match("totem") and not id:match("minion") and not id:match("skeleton")
							and not id:match("zombie") and not id:match("spectre") and not id:match("golem") then
							if namedLimits[id] == "hidden" then
								hidden = math.max(hidden or 0, value)
							else
								most = math.max(most or 0, value)
							end
						end
					end
				end
				if most then
					entry.instanceLimit = jsonNumber(most + bridge.limitAdds(skill.skillModList, skill.skillCfg))  -- (POBA2: the Limit, not uses)
				elseif hidden then
					entry.instanceLimit = jsonNumber(hidden)
				end
				-- (COV76-V2: an OVERCOUNT before, models.instances_per_press) the instances one press makes toward that
				-- Limit when its own stat says so: Grim Pillars' grim_pillars_number_of_pillars_to_create (8, +0.1 a
				-- quality). Skills that leave one object per projectile are read from projectileCount in Python
				local made = okStats and stats and stats["grim_pillars_number_of_pillars_to_create"]
				if made and made > 0 then
					entry.instancesPerPress = jsonNumber(math.floor(made))
				end
				-- (MECHB15, AUDIT25 A25-8: the Pustules' stored Poison, models.pustule_stored) the set's own 1% more per X
				-- stored Poison damage (by gem level) and its maximum (300); PoB reads neither
				local per = okStats and stats and stats["toxic_pustule_burst_1%_more_damage_per_x_stored_poison"]
				if per and per > 0 then
					entry.storedPoisonPerPercent = jsonNumber(per)
					entry.storedPoisonMaxMore = jsonNumber(stats["toxic_pustule_max_burst_damage_+%_final_from_stored_poison"] or 0)
				end
				-- (RAMP14, coverage: models.pustule_growth_model) the set's other stored-Poison stats, by gem level: Overgrown
				-- growth "as though dealt X Poison damage per minute", "expires 1% faster per X stored ... multiplied by
				-- sixty", "+1 (0.1 m) base explosion radius per X stored" and its maximum (15 = 1.5 m); PoB reads none
				if per and per > 0 then
					entry.pustuleGrowPerMinute = jsonNumber(stats["pustules_grow_as_though_dealing_X_poison_damage_per_minute_when_wet"] or 0)
					entry.pustuleExpirePer = jsonNumber(stats["toxic_pustule_duration_expires_1%_faster_per_x_stored_poison_damage_multiplied_by_sixty"] or 0)
					entry.pustuleRadiusPer = jsonNumber(stats["toxic_pustule_burst_base_radius_+1_per_x_stored_poison"] or 0)
					entry.pustuleRadiusMax = jsonNumber(stats["toxic_pustule_max_additional_burst_base_radius_+"] or 0)
				end
			end
			-- (MECHB13: Runic Ward pays for Ward-cost skills, models.ward_plan) one use's Runic Ward cost, PoB's WardCost
			if type(output.WardCost) == "number" and output.WardCost > 0 then
				entry.wardCost = jsonNumber(output.WardCost)
			end
			-- (MECHB28: Orb of Storms as a side skill, models.orb_cycle) whether the rated skill is a Spell the player
			-- casts (not triggered, not channelled): the casts that make a side Orb fire; and for Orb of Storms itself its
			-- set's maximum hits (with quality, and the second quality stat when PoB's GemlingQuality flag is on:
			-- CalcSetup 1142) and bolt frequency
			local types = skill.skillTypes or { }
			-- (MECHR28, models.duration_press_rate) a damaging skill whose Duration is no effect kept up (none of the kinds
			-- below, no damage over time PoB counts as always up): a chosen press rate below once per its duration counts
			if (types[SkillType.Attack] or types[SkillType.Damage]) and not (type(output.TotalDot) == "number" and output.TotalDot > 0) then
				local kept = false
				for _, name in ipairs({ "Buff", "Minion", "CreatesMinion", "SummonsTotem", "SummonsAttackTotem", "Aura", "Herald",
						"Warcry", "Banner", "Mark", "AppliesCurse", "Hex", "Persistent", "Orb", "Wall", "CreatesGroundEffect",
						"CreatesGroundRune", "Limit", "Trapped", "RemoteMined", "Stance", "Guard", "Offering", "Invocation",
						"Companion", "Shapeshift", "Blessing", "Link", "ModifiesNextSkill", "EmpowersOtherSkill", "OngoingSkill",
						"Sustained", "Brand", "DamageOverTime", "CausesBurning", "IceCrystal", "CreatesFissure" }) do
					if SkillType[name] and types[SkillType[name]] then
						kept = true
						break
					end
				end
				entry.hitOnly = (not kept) and true or nil
			end
			if types[SkillType.Spell] then
				entry.spell = true
				entry.triggered = (types[SkillType.Triggered] or (skill.skillFlags or ((skill.activeEffect or { }).statSet or { }).skillFlags or { }).triggered)
					and true or nil
				entry.channel = types[SkillType.Channel] and true or nil
			end
			-- (ROLES11; MECHR42's side finding, real PoB POE2T34246: a ring's "Curse ... with Enfeeble on Hit" Enfeeble was
			-- charged 41 Mana every 8 s as a press and counted as a Spell you cast: Boneshatter 24.93 -> 18.36) a skill an
			-- ITEM LINE triggers (PoB's ExtraSkill with triggered = true: ModParser triggerExtraSkill, which CalcSetup 1963
			-- copies to the gem instance; PoB reads it in CalcTriggers 43 only, so neither flag nor cost reached this row)
			-- is triggered: "Triggering a Skill does not count as using it" (KeywordPopups 196, Trigger), and it has NO COST
			-- (0.5.0 lines 451 / 989: "item-inherent Skills, and any Triggered Skills from Support Gems and other sources"
			-- had no cost; 1.0.0 line 874: inherently Triggered Skills with 0 Mana Cost "now have no Cost", so added costs
			-- don't reach them either; MEDIUM: no line names an item's curse trigger by name). PoB's own costs for the row
			-- are kept as itemTriggerCost (traces).
			-- (ROLES14, AUDIT106 A67-472, a small OVER: 0.5.0.md 451 / 989 say item-inherent and Triggered skills "now cost 0
			-- Mana, meaning that they can now gain additional costs", and 1.0.0.md 874's "no Cost" covers only its listed
			-- inherently Triggered skills, no item curse trigger among them) only the BASE cost is zeroed: the row keeps the
			-- cost PoB's own formula gives with the skill's level cost at 0 (itemAddedCost: flat added costs, "+N to Cost",
			-- CostNoMult / CostBase, through its INC / MORE / efficiency; a support's multiplier or a "% of Mana Cost as
			-- Life Cost" of a 0 base stays 0). Its per-second fields stay 0 unless a model rated it (itemTriggerRate): an
			-- unrated item trigger has no uses to pay for. LOW: a flat Mana cost converted to Life (Tangletongue on a 0
			-- base) is left in Mana.
			local src = skill.activeEffect and skill.activeEffect.srcInstance
			if src and src.triggered then
				entry.itemTriggered = true
				entry.itemTriggerCost = setmetatable({ mana = entry.manaCost, life = entry.lifeCost }, { __jsontype = "object" })
				local mana, life = bridge.itemAddedCost(skill, "Mana"), bridge.itemAddedCost(skill, "Life")
				entry.manaCost, entry.lifeCost, entry.manaPerSecond, entry.lifePerSecond = mana, life, 0, 0
				entry.esPerSecond, entry.rageCost, entry.baseManaCost, entry.wardCost = nil, nil, nil, nil
				-- (ROLES13; ROLES12's press audit, row 3) the rate a MODEL gave it (models.trigger_rate's SkillData
				-- triggerRate, the item trigger models' own: PoB sets none for an item line), so the readers that take a
				-- skill's uses from conditions.skill_use_rate read that rate, not 0; no model rate: nil (0 uses, as before)
				local rate = skill.skillData and skill.skillData.triggerRate
				entry.itemTriggerRate = type(rate) == "number" and rate > 0 and jsonNumber(rate) or nil
				if entry.itemTriggerRate then  -- (ROLES14, A67-472: the added cost at the model's rate)
					entry.manaPerSecond, entry.lifePerSecond = jsonNumber(mana * rate), jsonNumber(life * rate)
				end
			elseif not ((entry.baseManaCost or 0) > 0) and skill.activeEffect and skill.activeEffect.grantedEffect
				and bridge.NO_COST_NAMED[tostring(skill.activeEffect.grantedEffect.name or ""):lower()] then
				-- (ROLES17, 1.0.0.md 874; real PoB POE2T37098: Valako's Charge took "+10 to Total Mana Cost of Skills") the same
				-- where a gem, a passive or the item itself makes the named skill: its cost was 0, now it has none to add to
				entry.manaCost, entry.lifeCost, entry.manaPerSecond, entry.lifePerSecond = 0, 0, 0, 0
			end
			if set and set.constantStats then
				local okOrb, orbStats = pcall(calcLib.buildSkillInstanceStats, skill.activeEffect,
					skill.activeEffect.grantedEffect, set, env.useAltGemQualityStats)
				local hits = okOrb and orbStats and orbStats["orb_of_storms_maximum_number_of_hits"]
				if hits and hits > 0 then
					entry.orbMaxHits = jsonNumber(hits)
					entry.orbBoltFrequency = jsonNumber(orbStats["orb_of_storms_base_bolt_frequency_ms"] or 0)
				end
				-- (MECHR28: Lightning Arrow's beams a use reach this many targets an arrow, mechr1.beam_reach)
				-- (the stat sits on its Projectile set; POE2T32025: the active set can be another, so every set is read)
				local beamTargets = 0
				for _, other in ipairs(skill.activeEffect.grantedEffect.statSets or { }) do
					local lists = false
					for _, id in ipairs(other.stats or { }) do
						if id == "lightning_arrow_maximum_number_of_extra_targets" then
							lists = true
							break
						end
					end
					if lists then
						local okBeam, beamStats = pcall(calcLib.buildSkillInstanceStats, skill.activeEffect,
							skill.activeEffect.grantedEffect, other, env.useAltGemQualityStats)
						local n = okBeam and beamStats and beamStats["lightning_arrow_maximum_number_of_extra_targets"]
						if n and n > beamTargets then
							beamTargets = n
						end
					end
				end
				if beamTargets > 0 then
					entry.beamTargets = jsonNumber(beamTargets)
				end
			end
			-- (MECHB14: IgniteDuration, how long an Ignite of the group lasts: Frostflame Nova's ice per cast, models.frostflame_plan)
			-- (MECH69: PhysicalStoredCombinedAvg / PhysicalStoredHitAvg, the group's pre-mitigation Physical hit, crit-weighted /
			-- not: High Velocity Rounds' Riven Armour magnitude, GEM3's models.riven_armour_model)
			-- (MECH74: IgniteDPS / IgniteChancePerHit, the group's own Ignite: His Winnowing Flame's Grisly Pyres Consume
			-- another group's Ignite, assumptions.grisly_pyre)
			-- (MECH75: ShockChancePerHit, the group's Shocks: Overcharge reflects them back to you, conditions._self_shocked)
			-- (MECH76: the Ledger Impale fields, setImpale's, with AverageHit / TotalDPS: another group's Impales, models.impale_model)
			-- (MECH84: Freeze / Electrocute / Pin BuildupAvg, the Thorns group's buildup, models.thorns_fills)
			-- (R10 MECH148: LedgerNoHit, a group whose damage is all "as though dealing": its uses aren't hits, models.hit_fraction)
			-- (MECHR24: ChainMax, a beam maker's Chains: the Buried Blades its beams reach, mechr1.blade_beam_rate)
			for _, field in ipairs({ "ChainMax", "ElectrocuteLightningMax", "HeavyStunBuildupAvg", "FreezeBuildupAvg", "ElectrocuteBuildupAvg", "PinBuildupAvg",
					"HitChance", "CritChance", "IgniteDuration", "LedgerNoHit",
					"PhysicalStoredCombinedAvg", "PhysicalStoredHitAvg", "IgniteDPS", "IgniteChancePerHit",
					"ShockChancePerHit", "LedgerImpaleChance", "LedgerImpaleChanceCrit", "LedgerImpaleEffect",
					"LedgerImpaleCount", "LedgerImpaleCountNotes", "LedgerImpaleExtract", "LedgerImpaleExtractEach", "AverageHit", "TotalDPS",
					-- (MECH88: each group's own ailment DPS, for the "Best <ailment> DPS" row when its source is used 0 times a
					-- second: Assumptions.zero_use_ailments takes the next-best group's)
					"PoisonDPS", "BleedDPS", "CorruptingBloodDPS", "BurningGroundDPS", "CausticGroundDPS",
					-- (MECH115, R68-7 at a raised limit: each group's own Poison count, PoisonStackPotential x PoisonStacksMax,
					-- for the groups PoB's Full DPS drops (its "max" keeps one): Assumptions.poison_other_groups)
					"PoisonStackPotential", "PoisonStacksMax",
					-- (MECH95: each group's hit and crit by damage type, for its Heavy Stun buildup's Cold share,
					-- models.stun_uncold: Cold hits build none; conditions.buildup_others, models.heavy_stun_rate)
					"PhysicalHitAverage", "PhysicalCritAverage", "FireHitAverage", "FireCritAverage", "ColdHitAverage",
					"ColdCritAverage", "LightningHitAverage", "LightningCritAverage", "ChaosHitAverage",
					"ChaosCritAverage",
					-- (MECHB107: each group's hit and crit BEFORE the boss's mitigation, PoB's <Type>StoredHitAvg /
					-- StoredCritAvg (CalcOffence 4271-4282: after the crit multiplier, before resistances / armour / damage
					-- taken), the damage meta-gem Energy reads: models.premit_averages)
					"FireStoredHitAvg", "ColdStoredHitAvg", "LightningStoredHitAvg", "ChaosStoredHitAvg",
					"PhysicalStoredCritAvg", "FireStoredCritAvg", "ColdStoredCritAvg", "LightningStoredCritAvg",
					"ChaosStoredCritAvg",
					-- (MECH102: each group's own Shock magnitude multiplier and duration, PoB's ShockEffectMod / ShockDuration
					-- (CalcOffence 5729-5731: Enemy/SelfShockMagnitude, the group's own supports included), for its Shocks
					-- on the boss beside the main skill's: conditions.shock_others, the strongest live Shock applying)
					"ShockEffectMod", "ShockDuration",
					-- (MECHC56: each group's own Chill, for the Glory of a skill fed by Chills, conditions.side_hit_rows:
					-- PoB's ChillChanceOnHit and ChillEffectMod, and setChillDamage's ChillHitDamage / ChillCritDamage for
					-- the game's 30% floor, conditions._chill_per_hit)
					"ChillChanceOnHit", "ChillEffectMod", "ChillHitDamage", "ChillCritDamage",
					-- (MECHR27 item 2: each group's own Bleed chance a hit and duration, conditions.bleed_others and
					-- side_hit_rows' "bleed": PoB writes <ailment>ChancePerHit / Duration to the top level, CalcOffence 5226)
					"BleedChancePerHit", "BleedDuration",
					-- (MECHC56, RESEARCH51 R51-3: a Poison is a Chaos damage over time Debuff, which builds Archon of
					-- Chayula's Glory: each group's chance to Poison)
					"PoisonChanceOnHit", "PoisonChanceOnCrit", "PoisonDuration",  -- (MECHR27: conditions.poison_others)
					-- (MECH124, AUDIT48 A48-17: conditions.side_hits_a_use) the group's area radius (Spell Cascade's side
					-- areas on the boss, models.spell_cascade_model) and an Unleash-supported skill's Seals (CalcOffence
					-- 1290-1296: one Seal gained every SealCooldown s, at most SealMax; each broken Seal a Repeat)
					-- (MECH127, AUDIT50 A50-22: conditions.area_radius) the group's Area of Effect multiplier, for the radius of
					-- the ground it makes (a ground's own stat set isn't the scored one, so its radius isn't read here)
					"AreaOfEffectMod", "AreaOfEffectRadius", "SealCooldown", "SealMax",
					-- (FIXUP4, GEMR5's bridge note; an UNDERCOUNT: assumptions' Life Remnant / Bleeding-kill rows and
					-- conditions.side_hit_rows' "bleed" read each row's BleedChancePerHit, which no row carried: 0 always)
					"BleedChancePerHit", "PoisonChancePerHit" }) do
				local v = output[field]
				if type(v) ~= "number" and field:match("ChanceOn%u%l+$") then
					-- (FIXUP3, an UNDERCOUNT: an Attack group's Chill / Poison chances live per hand, pickStats' note)
					v = pickStats(output, { field })[field]
				end
				if type(v) ~= "number" and field:match("ChancePerHit$") then
					-- (FIXUP4) PoB writes it with the ailment's own outputs (CalcOffence 5226); without them, PoB's own formula
					-- over the hands' OnHit / OnCrit chances (pickStats: their mean when both hands hit)
					local ail = field:gsub("ChancePerHit$", "")
					local got = pickStats(output, { ail .. "ChanceOnHit", ail .. "ChanceOnCrit" })
					local onHit, onCrit = got[ail .. "ChanceOnHit"], got[ail .. "ChanceOnCrit"]
					if type(onHit) == "number" then
						local crit = (type(output.CritChance) == "number" and output.CritChance or 0) / 100
						v = onHit * (1 - crit) + (type(onCrit) == "number" and onCrit or onHit) * crit
					end
				end
				if type(v) == "number" then
					entry[field] = jsonNumber(v)
				end
			end
			-- (MECH122) the Cold share of the group's Heavy Stun buildup as PoB counted it (pickStats' note: 0)
			local coldShare = pickStats(output, { "HeavyStunColdShare" }).HeavyStunColdShare
			if type(coldShare) == "number" then
				entry.HeavyStunColdShare = jsonNumber(coldShare)
			end
			-- (GEMR29, MECHR26 row 27) the scored set carries cannot_heavy_stun, which PoB maps nowhere (1.0 overlay
			-- SkillStatMap: no key; Boneshatter's / Wing Blast's / Hollow Focus's Shockwave sets): its HeavyStunBuildupAvg
			-- is a buildup the game never makes: zeroed here for every row reader (conditions.buildup_others also checks)
			if set and type(set.stats) == "table" then
				for _, statId in ipairs(set.stats) do
					if statId == "cannot_heavy_stun" then
						entry.cannotHeavyStun = true
						entry.HeavyStunBuildupAvg = 0
					end
				end
			end
			-- (MECHR24, Coursing Energy on side skills: mechr1.coursing_energy_others) ElectrocuteFromLightning: the
			-- Electrocute buildup a hit's Lightning WOULD add (% of the boss's bar) if Lightning could Electrocute, as
			-- CalcOffence 5068-5099 / 5568-5585 build it for this group: (Lightning hit x (1 - crit) + crit x crit chance)
			-- x LightningElectrocuteBuildup MORE x ElectrocuteDamageScale / the boss's poise threshold x the group's
			-- Enemy(Electrocute / Immobilisation)Buildup INC and MORE x the boss's own ElectrocuteBuildup. An Attack's hit per
			-- hand is read from MainHand where the top level is empty. 0 for a group that can't hit or Electrocute
			do
				local smods = skill and skill.skillModList
				local base = smods and env and env.enemyDB and env.enemyLevel and data.monsterPoiseThresholdTable[env.enemyLevel]
				local scaleConst = data.gameConstants and data.gameConstants.ElectrocuteDamageScale
				-- (current PoB keeps the flags on the stat set; activeSkill.skillFlags is v0.23's, as the bridge's 2471)
				local flags = skill and (skill.skillFlags or ((skill.activeEffect or { }).statSet or { }).skillFlags) or { }
				if base and scaleConst and flags.hit then
					local cfg = skill.skillCfg
					local src = output
					if type(output.LightningHitAverage) ~= "number" and type(output.MainHand) == "table" then
						src = output.MainHand
					end
					local hitAvg = tonumber(src.LightningHitAverage) or 0
					local critAvg = tonumber(src.LightningCritAverage) or 0
					local crit = (tonumber(src.CritChance) or tonumber(output.CritChance) or 0) / 100
					if smods:Flag(cfg, "AilmentsAreNeverFromCrit") then
						critAvg, crit = 0, 0
					end
					local poise = math.floor(base * calcLib.mod(env.enemyDB, nil, "PoiseThreshold", "ElectrocuteThreshold",
						"EnemyAilmentThreshold"))
					if poise > 0 and hitAvg + critAvg > 0 and not smods:Flag(cfg, "CannotElectrocute") then
						local inc = smods:Sum("INC", cfg, "EnemyElectrocuteBuildup", "EnemyImmobilisationBuildup")
						local more = smods:More(cfg, "EnemyElectrocuteBuildup", "EnemyImmobilisationBuildup")
							* calcLib.mod(env.enemyDB, nil, "ElectrocuteBuildup", "ImmobilisationBuildup")
						local avg = (hitAvg * (1 - crit) + critAvg * crit) * smods:More(cfg, "LightningElectrocuteBuildup")
						entry.ElectrocuteFromLightning = jsonNumber(avg * scaleConst / poise * (1 + inc / 100) * more * 100)
					end
				end
			end
			-- (MECHC56: the damage types an Attack's hit carries, for Glory fed by Elemental or Chaos hits, conditions.
			-- side_hit_rows' "types": PoB keeps an Attack's <Type>HitAverage per hand and leaves the top level empty, as
			-- MECHB44's AverageHit below; given under their own keys, so the top-level readers are unchanged)
			for _, hand in ipairs({ "MainHand", "OffHand" }) do
				if type(output[hand]) == "table" then
					for _, t in ipairs(CHILL_TYPES) do
						local v = output[hand][t .. "HitAverage"]
						if type(v) == "number" and v > 0 then
							entry[hand .. "." .. t .. "HitAverage"] = jsonNumber(v)
						end
						-- (MECHB107: the hand's hit and crit before the boss's mitigation, models.premit_averages)
						for _, k in ipairs({ "StoredHitAvg", "StoredCritAvg" }) do
							local w = output[hand][t .. k]
							if type(w) == "number" and w > 0 then
								entry[hand .. "." .. t .. k] = jsonNumber(w)
							end
						end
					end
				end
			end
			-- (MECHR27, probe POE2T32011: a side Rain of Arrows + Poison II read PoisonDPS 59 but no PoisonChanceOnHit) an
			-- Attack keeps its Poison chances per hand, the top level empty: the mean over the hands that carry one, for
			-- conditions.poison_others and side_hit_rows' "poison". (MECHR27 item 2, the class) its Chill chance too
			-- (CalcOffence 5550-5559 run in each hand's pass, not in combineStat: pickStats' MECH114 reads the main
			-- skill's so; side rows read 0: conditions.side_hit_rows' "chill", side_chill_share)
			for _, field in ipairs({ "PoisonChanceOnHit", "PoisonChanceOnCrit", "ChillChanceOnHit", "ChillChanceOnCrit" }) do
				if type(output[field]) ~= "number" then
					local sum, n = 0, 0
					for _, hand in ipairs({ "MainHand", "OffHand" }) do
						if type(output[hand]) == "table" and type(output[hand][field]) == "number" then
							sum, n = sum + output[hand][field], n + 1
						end
					end
					if n > 0 then
						entry[field] = jsonNumber(sum / n)
					end
				end
			end
			-- (MECHR27 item 2) <ailment>BuildupAvg of a dual-wield Attack: the off hand's pass overwrites the main hand's
			-- (pickStats' MECH120 note); the same correction for the side rows (bridge.handBuildup)
			for _, field in ipairs({ "HeavyStunBuildupAvg", "FreezeBuildupAvg", "ElectrocuteBuildupAvg", "PinBuildupAvg" }) do
				if type(entry[field]) == "number" and entry[field] > 0 then
					entry[field] = jsonNumber(bridge.handBuildup(output, skill, field, output[field]))
				end
			end
			-- (MECHB44: models.ll_hits_a_use) an Attack keeps its average hit per hand (output.MainHand / OffHand.AverageHit),
			-- not at the top level, so Living Lightning read one hit a use on every Attack (an UNDERCOUNT, probe POE2T4643)
			if type(output.AverageHit) ~= "number" then
				local handSum, handN = 0, 0
				for _, hand in ipairs({ "MainHand", "OffHand" }) do
					if output[hand] and type(output[hand].AverageHit) == "number" then
						entry[hand .. ".AverageHit"] = jsonNumber(output[hand].AverageHit)
						handSum, handN = handSum + output[hand].AverageHit, handN + 1
					end
				end
				-- (MECHR31, the per-hand class: a row reader taking AverageHit alone (parry_retaliation's Parry row,
				-- voltaic_fulmination, repulsion_wave, fiery_death) read 0 for an Attack row: the hands' mean)
				if handN > 0 and entry.AverageHit == nil and bridge_env("POE2_HAND_FIELDS") ~= "0" then
					entry.AverageHit = jsonNumber(handSum / handN)
				end
			end
			local shock = ailmentChancePerHit(output, skill, env and env.enemy and env.enemy.modDB)  -- (MECH86: PoB never writes
			-- ShockChancePerHit; shockChancePerHit; MECH110: Esh's Prowess)
			if shock then
				entry.ShockChancePerHit = jsonNumber(shock)
			end
			if type(output.IgniteChancePerHit) == "number" and output.IgniteChancePerHit > 0 then
				-- (MECH112: the group's Ignite chance over its roll, as pickStats')
				local ignite = ailmentChancePerHit(output, skill, env and env.enemy and env.enemy.modDB, "Ignite")
				if ignite then
					entry.IgniteChancePerHit = jsonNumber(ignite)
				end
			end
			for _, kind in ipairs({ "Physical", "Fire", "Cold", "Lightning", "Chaos" }) do
				for _, part in ipairs({ "Hit", "Crit" }) do
					local field = kind .. part .. "Average"
					if type(output[field]) == "number" then
						entry[field] = jsonNumber(output[field])
					end
					-- (MECH82: an attack's per-hand figures, PoB's output.MainHand: Oil Ground's Ignite adds a share of
					-- "main hand total attack fire damage", conditions.oil_ground)
					if output.MainHand and type(output.MainHand[field]) == "number" then
						entry["MainHand." .. field] = jsonNumber(output.MainHand[field])
					end
				end
			end
			-- (MECH124, AUDIT48 A48-11: conditions.side_minion_rows) the group's minion's own hits as PoB scores them with the
			-- group as main (env.minion, its counted skill): its buildup on the boss's bars (% of PoB's threshold a hit),
			-- hit / crit chance, Shock / Ignite / Chill and the per-type hit / crit averages, under the player row's own
			-- names. Each from the minion's top level, else its main hand's, else its off hand's (a minion's attack keeps
			-- some per hand, as the player's). nil without a minion
			local mo = env.minion and type(env.minion.output) == "table" and env.minion.output or nil
			if mo then
				local m = setmetatable({ }, { __jsontype = "object" })
				local function from(field)
					local v = mo[field]
					for _, hand in ipairs({ "MainHand", "OffHand" }) do
						if type(v) ~= "number" and type(mo[hand]) == "table" then
							v = mo[hand][field]
						end
					end
					return type(v) == "number" and v or nil
				end
				for _, field in ipairs({ "HeavyStunBuildupAvg", "FreezeBuildupAvg", "ElectrocuteBuildupAvg", "PinBuildupAvg",
						"HitChance", "CritChance", "Speed", "IgniteDPS", "IgniteDuration", "IgniteChancePerHit", "ShockEffectMod",
						"ShockDuration", "ChillChanceOnHit", "ChillEffectMod", "ChillHitDamage", "ChillCritDamage",
						"PoisonChanceOnHit", "PoisonChanceOnCrit", "AverageHit" }) do
					local v = from(field)
					if v then
						m[field] = jsonNumber(v)
					end
				end
				for _, kind in ipairs(CHILL_TYPES) do
					for _, part in ipairs({ "Hit", "Crit" }) do
						local v = from(kind .. part .. "Average")
						if v then
							m[kind .. part .. "Average"] = jsonNumber(v)
						end
					end
				end
				local mskill = env.minion.mainSkill
				local enemyDB = env.enemy and env.enemy.modDB
				local shock = ailmentChancePerHit(mo, mskill, enemyDB)
				if shock then
					m.ShockChancePerHit = jsonNumber(shock)
				end
				if (m.IgniteChancePerHit or 0) > 0 then
					local ignite = ailmentChancePerHit(mo, mskill, enemyDB, "Ignite")
					if ignite then
						m.IgniteChancePerHit = jsonNumber(ignite)
					end
				end
				entry.minion = m
			end
		end
	end
	build.mainSocketGroup = saved
	-- (MECHB75, above) each such row's duration from its duration set (the same config inputs still set)
	for _, want in ipairs(durationFrom) do
		local entry, index, active, k, label = want[1], want[2], want[3], want[4], want[5]
		local other = bridge.useRates({ indices = { index }, actives = { active or 0 }, statSets = { k } }).rates[1]
		if other and other.duration then
			entry.duration, entry.durationSet = other.duration, label
			entry.durationMod = other.durationMod or entry.durationMod
		end
	end
	build.mainSocketGroup = saved
	if next(savedInput) then
		for var, old in pairs(savedInput) do
			configTab.input[var] = old[1]
		end
		configTab:BuildModList()
	end
	return { rates = rates }
end

-- (MECHB20) One of a minion's other skills as PoB would score it if the minion used it: its hit and speed. PoB counts
-- only the minion's chosen skill (CalcActiveSkill 1195-1203: srcInstance.skillMinionSkill, an index into the minion's
-- skill list, which the tool never sets, so its first skill), so a Command's damage (the Azmerian Wolf's Eternal Hunt,
-- models.eternal_hunt_model) is never scored. args.index: the group; args.active: the summon skill's position in it;
-- args.skill: the minion skill's id (GreatHuntPackleaderMinion). Gives the minion's AverageHit, AverageDamage (with its
-- hit chance), Speed and Cooldown with that skill chosen, and baseDPS, the minion's TotalDPS on its own counted skill;
-- the main group, chosen skill and outputs are put back.
function bridge.minionSkillHit(args)
	local calcs = require("Modules.CalcBase")
	local group = build.skillsTab.socketGroupList[args.index]
	local position = tonumber(args.active) or (group and group.mainActiveSkill) or 1
	local activeSkill = group and group.displaySkillList and group.displaySkillList[position]
	local instance = activeSkill and activeSkill.activeEffect.srcInstance
	local granted = activeSkill and activeSkill.activeEffect.grantedEffect
	-- (the display list's skill may carry no minion: its own minion data, else the skill's first listed minion's)
	local minionData = activeSkill and activeSkill.minion and activeSkill.minion.minionData
		or (granted and granted.minionList and data.minions[granted.minionList[1]])
	if not instance or not minionData then
		return { reason = not instance and "no such skill in the group" or "the skill summons no minion" }
	end
	local found
	local n = 0
	for _, id in ipairs(minionData.skillList or { }) do
		if data.skills[id] then  -- (as CalcActiveSkill 1143-1146 lists them)
			n = n + 1
			if id == args.skill then
				found = n
			end
		end
	end
	if not found then
		return { reason = "the minion has no such skill" }
	end
	local saved, oldSkill, oldActive = build.mainSocketGroup, instance.skillMinionSkill, group.mainActiveSkill
	-- (MECH83) args.statSet: that stat set of the minion skill (CalcActiveSkill 1133-1145 reads
	-- srcInstance.skillMinionSkillStatSetIndexLookup[the summon's id][the skill's position]), put back after
	local oldLookup = instance.skillMinionSkillStatSetIndexLookup
	if tonumber(args.statSet) then
		local lookup, per = { }, { }
		for key, value in pairs(oldLookup or { }) do
			lookup[key] = value
		end
		for key, value in pairs((oldLookup or { })[granted.id] or { }) do
			per[key] = value
		end
		per[found] = tonumber(args.statSet)
		lookup[granted.id] = per
		instance.skillMinionSkillStatSetIndexLookup = lookup
	end
	build.mainSocketGroup, group.mainActiveSkill, instance.skillMinionSkill = args.index, position, found
	-- (MECHB69, RESEARCH64 R64-6) args.attack: score the minion skill's spell-flagged stat sets as an Attack. PoB's data
	-- still flags Explosive Demise's set spell = true (Data/Skills/minion.lua DestructiveLinkSkeletonBombadierMinion),
	-- though 0.3.0 made it "an Attack instead of Spell, dealing 300% Attack Damage" (its skillTypes say Attack, its
	-- baseMultiplier is 3), so PoB gives its hit no base damage. The flags are put back after the calculation.
	local flagged = { }
	if args.attack and data.skills[args.skill] then
		for _, set in ipairs(data.skills[args.skill].statSets or { }) do
			if set.baseFlags and set.baseFlags.spell then
				flagged[#flagged + 1] = set
				set.baseFlags.spell, set.baseFlags.attack = nil, true
			end
		end
	end
	local result = { reason = "PoB calculated no minion" }  -- (never an empty table: it would reach Python as a list)
	local ok, env = pcall(calcs.initEnv, build, "CALCULATOR")
	-- (env.minion exists only once perform has run: useRates reads it the same way)
	if ok and env and pcall(calcs.perform, env, true) and env.minion then
		result.reason = nil
		local output = env.minion.output or { }
		-- (MECH104: CastRate is the use rate BEFORE the cooldown cap, CalcOffence 2983-3010; Speed is after it)
		for _, field in ipairs({ "AverageHit", "AverageDamage", "Speed", "CastRate", "Cooldown", "TotalDPS", "HitChance",
				"CritChance",  -- (MECH107: CritChance, read by a probe of the Commands' Critical Weakness)
				-- (MECHB66: a cloud set's Poison and its duration, models.sniper_gas_arrow_model)
				"PoisonDPS", "PoisonDuration", "PoisonStacksMax", "PoisonStackPotential", "Duration",
				"IgniteChancePerHit" }) do
			if type(output[field]) == "number" then
				result[field] = jsonNumber(output[field])
			end
		end
		result.level = type(env.minion.level) == "number" and env.minion.level or nil  -- (MECHB42: the minion's level)
		-- (an attack's AverageHit is per hand: CalcOffence 4721-4728 combines only AverageDamage into the output)
		local hand = output.MainHand or output.OffHand
		if result.AverageHit == nil and hand and type(hand.AverageHit) == "number" then
			result.AverageHit = jsonNumber(hand.AverageHit)
		end
		if result.CastRate == nil and hand and type(hand.CastRate) == "number" then
			result.CastRate = jsonNumber(hand.CastRate)
		end
		-- (COV80: models.minion_impale_sources) the minion's Physical hit / crit average and crit chance (its hand's for an
		-- attack), and the Impale Magnitude modifiers on it (ImpaleEffect INC / MORE in its own modDB): what an innate
		-- ImpaleChance stores on the boss (PoB scores no Impale)
		for _, field in ipairs({ "PhysicalHitAverage", "PhysicalCritAverage", "CritChance" }) do
			local v = output[field]
			if type(v) ~= "number" and hand then
				v = hand[field]
			end
			if result[field] == nil and type(v) == "number" then
				result[field] = jsonNumber(v)
			end
		end
		local mskill = env.minion.mainSkill
		if env.minion.modDB and mskill then
			result.ImpaleEffectInc = jsonNumber(env.minion.modDB:Sum("INC", mskill.skillCfg, "ImpaleEffect"))
			result.ImpaleEffectMore = jsonNumber(env.minion.modDB:More(mskill.skillCfg, "ImpaleEffect"))
		end
		result.name = env.minion.mainSkill and env.minion.mainSkill.activeEffect.grantedEffect.name or nil
		local set = env.minion.mainSkill and env.minion.mainSkill.activeEffect.statSet
		result.statSet = set and set.index or nil  -- (MECH83: the stat set PoB used)
		-- (R10 MECHBB3) the skill's own base damage PoB used (skillData's <Type>Min / Max, summed over types): a Command's
		-- hit read against the game's level table (models.shattering_roar_hit_model)
		local skillData = env.minion.mainSkill and env.minion.mainSkill.skillData or { }
		local baseMin, baseMax = 0, 0
		for _, kind in ipairs({ "Physical", "Fire", "Cold", "Lightning", "Chaos" }) do
			baseMin = baseMin + (tonumber(skillData[kind .. "Min"]) or 0)
			baseMax = baseMax + (tonumber(skillData[kind .. "Max"]) or 0)
		end
		result.skillBaseMin, result.skillBaseMax = jsonNumber(baseMin), jsonNumber(baseMax)
		-- the same stats from the stat set's level table at the minion's level (its rows' actorLevel, linear between):
		-- PoB reads a Command's row 1 (Shattering Roar 5-7) whatever the minion's level (POE2T14313)
		local setData = set and data.skills[args.skill] and data.skills[args.skill].statSets
			and data.skills[args.skill].statSets[set.index]
		local level = tonumber(env.minion.level)
		if setData and setData.levels and setData.stats and level then
			local lo, hi
			for _, row in ipairs(setData.levels) do
				if tonumber(row.actorLevel) then
					if row.actorLevel <= level then
						lo = row
					elseif not hi then
						hi = row
					end
				end
			end
			lo = lo or hi
			hi = hi or lo
			if lo then
				local t = (hi.actorLevel > lo.actorLevel) and (level - lo.actorLevel) / (hi.actorLevel - lo.actorLevel) or 0
				local atMin, atMax = 0, 0
				for i, stat in ipairs(setData.stats) do
					local a, b = tonumber(lo[i]), tonumber(hi[i])
					if a and b and stat:find("damage") and stat:find("minimum_base_") then
						atMin = atMin + a + (b - a) * t
					elseif a and b and stat:find("damage") and stat:find("maximum_base_") then
						atMax = atMax + a + (b - a) * t
					end
				end
				result.levelBaseMin, result.levelBaseMax = jsonNumber(atMin), jsonNumber(atMax)
			end
		end
		-- (MECHB69) the minion's weapon base (its Physical min / max before any modifier), for a hit's scale
		local weapon = env.minion.weaponData1
		if weapon and type(weapon.PhysicalMin) == "number" and type(weapon.PhysicalMax) == "number" then
			result.weaponMin, result.weaponMax = jsonNumber(weapon.PhysicalMin), jsonNumber(weapon.PhysicalMax)
		end
	end
	for _, set in ipairs(flagged) do
		set.baseFlags.spell, set.baseFlags.attack = true, nil
	end
	-- the minion's own counted skill's TotalDPS (what it loses while it performs the other skill)
	instance.skillMinionSkill, instance.skillMinionSkillStatSetIndexLookup = oldSkill, oldLookup
	ok, env = pcall(calcs.initEnv, build, "CALCULATOR")
	if ok and env and pcall(calcs.perform, env, true) and env.minion then
		local output = env.minion.output or { }
		result.baseDPS = type(output.TotalDPS) == "number" and jsonNumber(output.TotalDPS) or nil
	end
	build.mainSocketGroup, group.mainActiveSkill, instance.skillMinionSkill = saved, oldActive, oldSkill
	return result
end

-- (MECHB29, models.ancestral_spirits_model) Each minion type a summon skill can make, as PoB would score it with that
-- type chosen (srcInstance.skillMinion, CalcActiveSkill 951-953; the tool never sets it, so PoB rates the first listed
-- type only): Warbringer's Ancestral Spirits lists four (Turtle, Hulk, Caster, Warhorn). args.index: the group;
-- args.active: the skill's position in it. Gives { types = { { id, name, CombinedDPS, TotalDPS, Speed }, ... } }; the
-- main group, active skill and chosen minion are put back.
function bridge.minionTypes(args)
	local calcs = require("Modules.CalcBase")
	local group = build.skillsTab.socketGroupList[args.index]
	local position = tonumber(args.active) or (group and group.mainActiveSkill) or 1
	local activeSkill = group and group.displaySkillList and group.displaySkillList[position]
	local instance = activeSkill and activeSkill.activeEffect.srcInstance
	local granted = activeSkill and activeSkill.activeEffect.grantedEffect
	if not instance or not granted or not granted.minionList then
		return { reason = not instance and "no such skill in the group" or "the skill lists no minion types" }
	end
	local saved, oldMinion, oldActive = build.mainSocketGroup, instance.skillMinion, group.mainActiveSkill
	local types = { }
	for _, id in ipairs(granted.minionList) do
		build.mainSocketGroup, group.mainActiveSkill, instance.skillMinion = args.index, position, id
		local entry = { id = id, name = data.minions[id] and data.minions[id].name or id }
		local ok, env = pcall(calcs.initEnv, build, "CALCULATOR")
		if ok and env and pcall(calcs.perform, env, true) and env.minion then
			local output = env.minion.output or { }
			for _, field in ipairs({ "CombinedDPS", "TotalDPS", "Speed" }) do
				if type(output[field]) == "number" then
					entry[field] = jsonNumber(output[field])
				end
			end
		end
		types[#types + 1] = entry
	end
	build.mainSocketGroup, group.mainActiveSkill, instance.skillMinion = saved, oldActive, oldMinion
	return { types = types }
end

-- (MECHB49, Spectre / Tamed Companion step 1; MECHB48's plan) PoB fills a Spectre's / Tamed Companion's minion list from
-- build.spectreList / build.beastList (CalcActiveSkill 924-930, for a granted effect named "Spectre..." / "Companion...")
-- and picks srcInstance.skillMinion from it (951-953); only a build load, an import (ImportTab 1177-1214) or PoB's library
-- sets them (checked: every spectreList / beastList use in PoB's Modules and Classes: Build.lua 49-50, 1146-1155,
-- 1684-1858, ImportTab, CompareEntry), so the tool's Summon Spectre / Tamed Companion gems scored 0 (probe POE2T4728). Every listed Spectre's modList buffs apply whichever is
-- chosen (CalcPerform 2064), so a list holds only the monsters gems really have (monsterList below).
local MONSTER_GEMS = { SummonSpectrePlayer = "spectreList", SummonBeastPlayer = "beastList" }

-- The ids every group's Spectre (kind "spectreList") or Tamed Companion ("beastList") gem has chosen, in group order.
local function monsterList(key)
	local list, seen = { }, { }
	for _, group in ipairs(build.skillsTab.socketGroupList) do
		for _, activeSkill in ipairs(group.displaySkillList or { }) do
			local granted = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffect
			local instance = activeSkill.activeEffect and activeSkill.activeEffect.srcInstance
			local id = instance and instance.skillMinion
			if granted and MONSTER_GEMS[granted.id] == key and id and data.minions[id] and not seen[id] then
				seen[id] = true
				list[#list + 1] = id
			end
		end
	end
	return list
end

-- The env's copy of a group's active skill (CalcDefence writes the Spirit reservation there, not on the display list's).
local function envSkill(env, instance)
	for _, activeSkill in ipairs(env.player.activeSkillList or { }) do
		if activeSkill.activeEffect and activeSkill.activeEffect.srcInstance == instance then
			return activeSkill
		end
	end
end

-- args.index: the group; args.active: the gem's position in it; args.ids: monster ids (data.minions keys, PoB
-- Data/Spectres.lua); args.skills: also score each of the monster's skills chosen in turn (srcInstance.skillMinionSkill,
-- as minionSkillHit). Gives { kind, rates = { { id, name, CombinedDPS, TotalDPS, Speed, spiritFlat, spiritPercent,
-- skills = { { index, name, TotalDPS, Speed, Cooldown } } } } }: each scored with only that monster listed beside the
-- other gems' own choices, and chosen; the list, the choice, the main group and outputs are put back.
function bridge.monsterRates(args)
	local calcs = require("Modules.CalcBase")
	local group = build.skillsTab.socketGroupList[args.index]
	local position = tonumber(args.active) or (group and group.mainActiveSkill) or 1
	local activeSkill = group and group.displaySkillList and group.displaySkillList[position]
	local instance = activeSkill and activeSkill.activeEffect.srcInstance
	local key = activeSkill and MONSTER_GEMS[activeSkill.activeEffect.grantedEffect.id]
	if not instance or not key then
		return { reason = not instance and "no such skill in the group" or "not a Spectre / Tamed Companion gem" }
	end
	local savedList, savedMinion, savedCalcs = build[key], instance.skillMinion, instance.skillMinionCalcs
	local savedSkill, saved, oldActive = instance.skillMinionSkill, build.mainSocketGroup, group.mainActiveSkill
	instance.skillMinion = nil
	local others = monsterList(key)  -- (the other gems' monsters stay listed: their buffs apply in the game too)
	local rates = { }
	local function score(id, skill)
		local list = { id }
		for _, other in ipairs(others) do
			if other ~= id then
				list[#list + 1] = other
			end
		end
		build[key] = list
		build.mainSocketGroup, group.mainActiveSkill = args.index, position
		instance.skillMinion, instance.skillMinionCalcs, instance.skillMinionSkill = id, id, skill
		local ok, env = pcall(calcs.initEnv, build, "CALCULATOR")
		if ok and env and pcall(calcs.perform, env, true) and env.minion then
			return env
		end
	end
	for _, id in ipairs(args.ids or { }) do
		local entry = { id = id, name = data.minions[id] and data.minions[id].name or id }
		if data.minions[id] then
			local env = score(id, savedSkill)
			if env then
				local output = env.minion.output or { }
				for _, field in ipairs({ "CombinedDPS", "TotalDPS", "Speed" }) do
					if type(output[field]) == "number" then
						entry[field] = jsonNumber(output[field])
					end
				end
				local own = envSkill(env, instance)
				local skillData = own and own.skillData or { }  -- (CalcDefence 205-213)
				entry.spiritFlat = type(skillData.spiritReservationFlat) == "number" and skillData.spiritReservationFlat or nil
				entry.spiritPercent = type(skillData.spiritReservationPercent) == "number"
					and skillData.spiritReservationPercent or nil
				local count = #(env.minion.activeSkillList or { })
				if args.skills and count > 0 then
					entry.skills = { }
					for k = 1, count do
						local env2 = score(id, k)
						local row = { index = k }
						if env2 then
							local out2 = env2.minion.output or { }
							row.name = env2.minion.mainSkill and env2.minion.mainSkill.activeEffect.grantedEffect.name or nil
							for _, field in ipairs({ "TotalDPS", "Speed", "Cooldown" }) do
								if type(out2[field]) == "number" then
									row[field] = jsonNumber(out2[field])
								end
							end
						end
						entry.skills[#entry.skills + 1] = row
					end
				end
			else
				entry.reason = "PoB calculated no minion"
			end
		else
			entry.reason = "no such monster"
		end
		rates[#rates + 1] = entry
	end
	build[key], instance.skillMinion, instance.skillMinionCalcs = savedList, savedMinion, savedCalcs
	instance.skillMinionSkill, build.mainSocketGroup, group.mainActiveSkill = savedSkill, saved, oldActive
	return { kind = key, rates = rates }
end

-- Keeps one: args.id becomes the gem's monster (args.skill: its skill index, else PoB's first), the list is rebuilt from
-- every gem's choice (monsterList: no stale monster's buffs), then a recalc. exportXml / loadXml carry both (Build.lua
-- 1146-1155 / 1190-1193 the list, SkillsTab 357-362 the gem's skillMinion); set_group keeps the gem's choice
-- (GEM_CHOICES). Gives { ok, list }.
function bridge.setMonster(args)
	local group = build.skillsTab.socketGroupList[args.index]
	local position = tonumber(args.active) or (group and group.mainActiveSkill) or 1
	local activeSkill = group and group.displaySkillList and group.displaySkillList[position]
	local instance = activeSkill and activeSkill.activeEffect.srcInstance
	local key = activeSkill and MONSTER_GEMS[activeSkill.activeEffect.grantedEffect.id]
	if not instance or not key or (args.id and not data.minions[args.id]) then
		return { reason = not instance and "no such skill in the group" or not key and "not a Spectre / Tamed Companion gem"
			or "no such monster" }
	end
	instance.skillMinion, instance.skillMinionCalcs = args.id, args.id
	instance.skillMinionSkill, instance.skillMinionSkillCalcs = tonumber(args.skill), tonumber(args.skill)
	build[key] = monsterList(key)
	recalc()
	return { ok = true, list = build[key] }
end

-- (MECHB51, Spectre step 3, MECHB50's draft) Rebuilds build.spectreList / beastList from the monsters the gems now hold
-- (monsterList): a group removed or a gem swapped leaves its monster listed, and every listed Spectre's buffs apply while
-- any Spectre gem is active (CalcPerform 2052-2064). Recalculates only when a list changed. Gives { changed }.
function bridge.syncMonsters()
	local changed = false
	for _, key in ipairs({ "spectreList", "beastList" }) do
		local now, old = monsterList(key), build[key] or { }
		local same = #now == #old
		for k = 1, #now do
			same = same and now[k] == old[k]
		end
		if not same then
			build[key], changed = now, true
		end
	end
	if changed then
		recalc()
	end
	return { changed = changed }
end

-- (MECH72, models.battershout_model) Battershout's explosion (TriggeredBattershoutExplosionPlayer, the support gem's
-- additional granted effect) has no base damage in PoB: "Physical Area Damage based off of the Broken Armour of the
-- target" (support_battershout_physical_damage_equal_to_%_of_broken_armour 40, which PoB maps to nothing). Each
-- enabled group holding it is calculated with the explosion as its main skill, its base Physical damage args.base
-- (both min and max, as CalcOffence's monster explosions set skillData), and the Warcry keyword (patch 0.2.0g: "now
-- counts as a Warcry skill"; game files' is_warcry, which PoB maps to nothing), so the Warcry damage lines apply.
-- args.unbroken: with the Armour Broken box off (the explosion lands after it Consumes the Full Break). Gives, per
-- group: index, warcry (the group's other active skill), AverageDamage, AverageHit, CritChance. Nothing is kept.
function bridge.battershoutHit(args)
	local calcs = require("Modules.CalcBase")
	local configTab = build.configTab
	local savedBroken = configTab.input.conditionEnemyArmourBroken
	if args.unbroken and savedBroken ~= nil then
		configTab.input.conditionEnemyArmourBroken = nil
		configTab:BuildModList()
	end
	local results = { }
	local saved = build.mainSocketGroup
	for index, group in ipairs(build.skillsTab.socketGroupList) do
		local position, warcry
		for at, activeSkill in ipairs(group.enabled and group.displaySkillList or { }) do
			local effect = activeSkill.activeEffect.grantedEffect
			if effect.id == "TriggeredBattershoutExplosionPlayer" then
				position = at
			elseif not warcry then
				warcry = effect.name
			end
		end
		if position then
			local oldActive = group.mainActiveSkill
			build.mainSocketGroup, group.mainActiveSkill = index, position
			local row = { index = index, warcry = warcry }
			local ok, env = pcall(calcs.initEnv, build, "CALCULATOR")
			local skill = ok and env and env.player.mainSkill
			if skill and skill.activeEffect.grantedEffect.id == "TriggeredBattershoutExplosionPlayer" then
				skill.skillData.PhysicalMin, skill.skillData.PhysicalMax = args.base or 0, args.base or 0
				-- (FIXUP10, an UNDERCOUNT over the 1.0 overlay) 1.0 gives the explosion its own flat base
				-- (secondary_minimum / maximum_base_physical_damage -> SkillData PhysicalMin / Max), and CalcOffence re-applies the
				-- SkillData mods in order (vendor CalcOffence 738), so the flat part overwrote args.base and the 40% of the Broken
				-- Armour never reached PoB (test_battershout: 79.58 at base 1000 and at 2000). args.base already holds both parts
				-- (assumptions.battershout: the Armour share + mecha2.battershout_flat), so ours goes in last and is the one applied
				for _, key in ipairs({ "PhysicalMin", "PhysicalMax" }) do
					skill.skillModList:NewMod("SkillData", "LIST", { key = key, value = args.base or 0 }, "Bridge")
				end
				skill.skillTypes[SkillType.Warcry] = true
				skill.skillCfg.keywordFlags = require("bit").bor(skill.skillCfg.keywordFlags or 0, KeywordFlag.Warcry)
				if pcall(calcs.perform, env, true) then
					local output = env.player.output or { }
					for _, field in ipairs({ "AverageDamage", "AverageHit", "CritChance" }) do
						if type(output[field]) == "number" then
							row[field] = jsonNumber(output[field])
						end
					end
				end
			else
				row.reason = "PoB calculated no explosion"
			end
			group.mainActiveSkill = oldActive
			results[#results + 1] = row
		end
	end
	build.mainSocketGroup = saved
	if args.unbroken and savedBroken ~= nil then
		configTab.input.conditionEnemyArmourBroken = savedBroken
		configTab:BuildModList()
	end
	return { groups = results, found = #results }
end

-- (R10 MECHAB1, 1.0.0 line 346; mecha2.thunderous_impact_hit) a weapon-independent attack PoB has no skill for (Thunderous
-- Impact, which Thunderstep Triggers on each leap's landing): args.id names it, args.name its label, args.mult its Attack
-- Damage (the level's baseMultiplier), args.crit its base Critical Hit Chance, args.damage { Physical = { min, max }, ... }
-- its base damages (main_hand_weapon_<type>_damage, as PoB's nonWeaponAttack skills such as Blood Explosion carry them),
-- args.types extra SkillType names (Attack, Area, Triggered, Triggerable and NonWeaponAttack always). It is set up as
-- Data.lua sets up a skill, put in a temporary group of its own as the main skill (so the build's attack, area,
-- damage-type and crit modifiers apply as they would to it), calculated, and the group taken out again; the build's main
-- group is put back. Gives AverageDamage, AverageHit, CritChance (or reason).
-- (MODEL15, GAP3: 1.0's Living Bolt) args.weapon: a WEAPON Attack instead (no NonWeaponAttack type or flag: PoB uses the
-- build's weapons, args.mult its Attack Damage); args.spell: a Spell Hit (Spell and Hit types, the spell flag; args.damage
-- as spell_minimum / maximum_base_<type>_damage, args.crit its base Critical Hit Chance; args.melee: a Melee weapon Attack);
-- args.constants {{ stat, value }}
-- constant stats (e.g. a conversion). The row also gives mainHand, the main-hand weapon's type ("None" without one).
function bridge.grantedAttackHit(args)
	local calcs = require("Modules.CalcBase")
	local id = "Bridge" .. tostring(args.id or "GrantedAttack")
	local skillTypes = { [SkillType.Attack] = true, [SkillType.Area] = true, [SkillType.Triggered] = true,
		[SkillType.Triggerable] = true, [SkillType.NonWeaponAttack] = true, [SkillType.UseGlobalStats] = true,
		[SkillType.NoAttackOrCastTime] = true }
	local baseFlags = { nonWeaponAttack = true, area = true }
	if args.weapon then
		skillTypes[SkillType.NonWeaponAttack], skillTypes[SkillType.Area] = nil, nil
		baseFlags = { attack = true, melee = args.melee and true or nil }
	elseif args.spell then
		-- (PoB PoE2 0.5's hit type is SkillType.Damage, "Skill hits"; a later PoB's may be SkillType.Hit)
		skillTypes = { [SkillType.Spell] = true, [SkillType.Hit or SkillType.Damage] = true, [SkillType.Triggered] = true,
			[SkillType.Triggerable] = true, [SkillType.NoAttackOrCastTime] = true }
		baseFlags = { spell = true, hit = true }
	end
	for _, name in ipairs(args.types or { }) do
		if SkillType[name] then
			skillTypes[SkillType[name]] = true
		end
	end
	local stats, values, interpolation = { }, { }, { }
	for _, kind in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
		local range = args.damage and args.damage[kind]
		if range then
			local low = kind:lower()
			local prefix, base = args.spell and "spell_" or "main_hand_weapon_", args.spell and "base_" or ""
			-- (MECHR65, an UNDERCOUNT) PoB's SkillStatMap has no main_hand_weapon_minimum / maximum_chaos_damage (checked: 0.23.1
			-- and this vendor's), so a weapon's own Chaos damage scored nothing; the added-damage stat makes the same mod
			-- (ChaosMin / ChaosMax BASE, Attack) as the other types' weapon stats do
			if kind == "Chaos" and not args.spell then
				prefix, base = "attack_", "added_"
			end
			stats[#stats + 1] = prefix .. "minimum_" .. base .. low .. "_damage"
			stats[#stats + 1] = prefix .. "maximum_" .. base .. low .. "_damage"
			values[#values + 1], values[#values + 2] = tonumber(range[1]) or 0, tonumber(range[2]) or 0
			interpolation[#interpolation + 1], interpolation[#interpolation + 2] = 1, 1
		end
	end
	stats[#stats + 1] = "base_skill_show_average_damage_instead_of_dps"
	local level = { statInterpolation = interpolation, actorLevel = 90 }
	for at, value in ipairs(values) do
		level[at] = value
	end
	local skill = {
		name = args.name or "Granted Attack", hidden = true, skillTypes = skillTypes, castTime = 1,
		levels = { [1] = { baseMultiplier = tonumber(args.mult) or 1, critChance = tonumber(args.crit) or 5,
			levelRequirement = 0, cost = { Mana = 0 } } },
		statSets = { [1] = { label = args.name or "Granted Attack", baseEffectiveness = 1, incrementalEffectiveness = 0,
			baseFlags = baseFlags, constantStats = args.constants or { }, stats = stats,
			notMinionStat = { }, levels = { [1] = level } } },
	}
	skill.id, skill.modSource = id, "Skill:" .. id
	for _, statSet in pairs(tableConcat({ skill }, skill.statSets)) do
		statSet.statMap = statSet.statMap or { }
		setmetatable(statSet.statMap, data.skillStatMapMeta)
		statSet.statMap._grantedEffect = skill
	end
	local savedSkill = data.skills[id]
	data.skills[id] = skill
	local list = build.skillsTab.socketGroupList
	local saved = build.mainSocketGroup
	local group = { label = args.name or "Granted Attack", enabled = true, includeInFullDPS = nil, mainActiveSkill = 1,
		gemList = { { skillId = id, level = 1, quality = 0, enabled = true, enableGlobal1 = true, enableGlobal2 = true,
			count = 1, nameSpec = "", statSet = { }, statSetCalcs = { } } } }
	list[#list + 1] = group
	local index = #list
	local row = { }
	local ok, problem = pcall(function()
		build.skillsTab:ProcessSocketGroup(group)
		build.mainSocketGroup = index
		local env = calcs.initEnv(build, "CALCULATOR", { mainSocketGroup = index })
		local main = env and env.player.mainSkill
		if not (main and main.activeEffect.grantedEffect.id == id) then
			row.reason = "PoB calculated no " .. (args.name or "granted attack")
			return
		end
		calcs.perform(env, true)
		local output = env.player.output or { }
		for _, field in ipairs({ "AverageDamage", "AverageHit", "CritChance", "HitChance" }) do
			if type(output[field]) == "number" then
				row[field] = jsonNumber(output[field])
			end
		end
		local weapon = env.player.weaponData1
		row.mainHand = weapon and weapon.type or "None"
	end)
	for at = #list, 1, -1 do
		if list[at] == group then
			table.remove(list, at)
		end
	end
	build.mainSocketGroup = saved
	data.skills[id] = savedSkill
	if not ok then
		row.reason = tostring(problem)
	end
	return row
end

-- (R10 MECHAB1, 1.0.0 line 1713; mecha2.parried_seconds) the Parried debuff's duration from each enabled group's
-- args.names skill (Parry, Refutation) calculated as the main skill: PoB's ParryDebuffDuration (CalcOffence 6316-6330:
-- base_parry_duration_ms x its own "Parried Debuff Duration" modifiers x the expiration multiplier) and the skill's
-- multiplicative Duration modifiers (skillModList:More "Duration" / "PrimaryDuration"), which 1.0 applies to it ("Fixed a
-- bug where multiplicative skill effect duration modifiers did not apply to the duration of the Parried debuff"). Gives
-- { name = { ParryDebuffDuration, DurationMore } }; the main group and each group's chosen skill are put back.
function bridge.parriedDuration(args)
	local calcs = require("Modules.CalcBase")
	local want = { }
	for _, name in ipairs(args.names or { }) do
		want[name] = true
	end
	local out = { }
	local saved = build.mainSocketGroup
	for index, group in ipairs(build.skillsTab.socketGroupList) do
		for at, activeSkill in ipairs(group.enabled and group.displaySkillList or { }) do
			local name = activeSkill.activeEffect.grantedEffect.name
			if want[name] and not out[name] then
				local oldActive = group.mainActiveSkill
				build.mainSocketGroup, group.mainActiveSkill = index, at
				local ok, env = pcall(calcs.initEnv, build, "CALCULATOR")
				local skill = ok and env and env.player.mainSkill
				if skill and skill.activeEffect.grantedEffect.name == name and pcall(calcs.perform, env, true) then
					local output = env.player.output or { }
					out[name] = {
						ParryDebuffDuration = type(output.ParryDebuffDuration) == "number"
							and jsonNumber(output.ParryDebuffDuration) or nil,
						DurationMore = jsonNumber(skill.skillModList:More(skill.skillCfg, "Duration", "PrimaryDuration")),
						-- (MECHR29, FIXUP10 item 1; an UNDERCOUNT over the 1.0 data) PoB's own multiplier on the Parried
						-- debuff's duration (CalcOffence 6316-6319: calcLib.mod "ParryDebuffDuration", ModParser 517's
						-- "Parried Debuff Duration" lines, x the enemy's buff expiration, calcBuffExpirationMult 447), for
						-- a skill with no parryDebuffDuration base (1.0's ParryPlayer: no base_parry_duration_ms), where
						-- PoB gives no ParryDebuffDuration and mecha2.parried_seconds takes the game's 2 s base
						ParryDebuffMod = jsonNumber(calcLib.mod(skill.skillModList, skill.skillCfg, "ParryDebuffDuration")
							/ math.max(data.misc.BuffExpirationSlowCap or 0,
								calcLib.mod(env.enemyDB, skill.skillCfg, "BuffExpireFaster"))),
					}
				end
				group.mainActiveSkill = oldActive
			end
		end
	end
	build.mainSocketGroup = saved
	return { skills = out }
end

-- (MECHB15, models.multi_set_model) Each stat set of a group's active skill calculated in its own environment, as
-- useRates does: one use of Rolling Slam performs its First Slam and its Second Slam, and PoB scores one set. Gives each
-- set's label, TotalDPS, AverageDamage and Speed; the group's chosen set, main group and outputs are put back.
function bridge.setRates(args)
	local calcs = require("Modules.CalcBase")
	local saved = build.mainSocketGroup
	local group = build.skillsTab.socketGroupList[args.index]
	local position = tonumber(args.active) or (group and group.mainActiveSkill) or 1
	local activeSkill = group and group.displaySkillList and group.displaySkillList[position]
	local instance = activeSkill and activeSkill.activeEffect.srcInstance
	local sets = { }
	if not instance then
		return { sets = sets }
	end
	local granted = activeSkill.activeEffect.grantedEffect
	local id = granted.id
	instance.statSet = instance.statSet or { }
	instance.statSetCalcs = instance.statSetCalcs or { }
	local oldSet, oldCalcs, oldActive = instance.statSet[id], instance.statSetCalcs[id], group.mainActiveSkill
	build.mainSocketGroup = args.index
	group.mainActiveSkill = position
	-- (GEM61) args.without = { tag, ... }: the rows are read with the assumptions tagged so (models.raw_mod's tag, source
	-- "Assumption:<tag>") left out, and each row says so (entry.without). A set model's own Damage MORE line from the
	-- previous pass is not linear in PoB: the boss's Armour takes a larger share of a smaller hit (probes POE2T10812 /
	-- 10822: Boneshatter's Shockwave read x0.52 of its line with the boss's Armour, linear at Armour 0), so dividing it
	-- back out (models.unscale_own) read the Shockwave set at half its damage. Put back before returning.
	local without, savedAssumed = args and args.without, nil
	if type(without) == "table" and #without > 0 then
		local drop, kept = { }, { }
		for _, tag in ipairs(without) do
			drop[tag] = true
		end
		for _, mod in ipairs(assumedMods) do
			if not (mod.tag and drop[mod.tag]) then
				kept[#kept + 1] = mod
			end
		end
		savedAssumed, assumedMods = assumedMods, kept
		build.configTab:BuildModList()
	end
	for k, statSet in ipairs(granted.statSets or { }) do
		instance.statSet[id], instance.statSetCalcs[id] = k, k
		local ok, env = pcall(calcs.initEnv, build, "CALCULATOR")
		local entry = { index = k, label = statSet.label or "" }
		if ok and env and env.player.mainSkill and pcall(calcs.perform, env, true) then
			local output = env.player.output
			-- (MECHB38: ProjectileCount, Dusk Vigil's Embers a trigger, models.dusk_vigil_model; GEM21: PoisonDPS, Gas
			-- Arrow's cloud Poison beside the Arrow set it scores, models.gas_arrow_model, SEARCH28's item 5)
			-- (GEM22: each set's Ignite / Bleed, their stack potential and cap, and the DPS multiplier, for
			-- models.strongest_ailment_model: one Ignite / Bleed counts, the strongest, at its own set's uptime)
			-- (GEM25: a support-triggered skill's own damage over time and its Duration, for models.profane_decay_model
			-- (TotalDot) and models.twisted_pact_model (CorruptingBloodDPS): PoB counts them only in Full DPS)
			-- (MECHC48: HitSpeed and CritChance, a side Galvanic Field's Orb bolts and their crits a second,
			-- conditions.Conditions._side_galvanic)
			-- (GEM28: PierceCount, ChainMax, ForkCountMax, SplitCount, whether a projectile ends its flight on the boss
			-- it hits, for the Caltrops support, models.caltrops_support_model; AreaOfEffectRadius / Secondary, the
			-- Caltrops' own and landing radii with the build's area lines, RESEARCH38 R38-3)
			for _, field in ipairs({ "TotalDPS", "AverageDamage", "Speed", "ProjectileCount", "PoisonDPS", "IgniteDPS",
					"BleedDPS", "IgniteStackPotential", "BleedStackPotential", "IgniteStacksMax", "BleedStacksMax",
					"DpsMultiplier", "TotalDot", "CorruptingBloodDPS", "Duration", "HitSpeed", "CritChance", "PierceCount",
					"ChainMax", "ForkCountMax", "SplitCount", "AreaOfEffectRadius", "AreaOfEffectRadiusSecondary",
					-- (MECH109, R60-12: a set's Poison stacks and the Poison limit, models.cloud_poison_scale)
					"PoisonStackPotential", "PoisonStacksMax",
					-- (GEM49, AUDIT41 A41-14: a cloud set's Poison duration, models.cloud_poison_step)
					"PoisonDuration",
					-- (MECHB56, RESEARCH48 R48-1: an Ice Crystal set's Life with the build's modifiers, CalcOffence 1724-1726:
					-- Midnight Zenith's Crystal set, models.midnight_zenith_model)
					"IceCrystalLife",
					-- (GEMR12: an Ice Crystal explosion's Cold and Physical parts, the two that can Impale, for
					-- models.crystal_impale_hit; PoB writes <Type>EffMult only in its CALCS mode, CalcOffence 4210, so
					-- this CALCULATOR pass has no Cold multiplier to lift them to before mitigation: POE2T31098)
					"ColdHitAverage", "ColdCritAverage", "PhysicalHitAverage", "PhysicalCritAverage",
					-- (MECHR23: a charged Buried Blade's charge length, mechr1.blade_zap_model)
					"DurationSecondary",
					-- (MECHR23: whether the set's Lightning already builds Electrocute, mechr1.coursing_energy_model;
					-- CalcOffence 5085-5087 sets it only for a type that can Electrocute)
					"ElectrocuteBuildupAvg", "ElectrocuteLightningMax" }) do  -- (MECHR34's Sand Disk Physical hit: the Physical fields above)
				if type(output[field]) == "number" then
					entry[field] = jsonNumber(output[field])
				end
			end
			-- (MECHR28: an Attack's Electrocute fields are set in its hands' passes only, CalcOffence 5085-5087: the most of
			-- the hands where the top level has none, mechr1.coursing_energy_model's "already")
			if entry.ElectrocuteLightningMax == nil then
				local most = nil
				for _, hand in ipairs({ "MainHand", "OffHand" }) do
					local v = type(output[hand]) == "table" and output[hand].ElectrocuteLightningMax
					if type(v) == "number" and (most == nil or v > most) then
						most = v
					end
				end
				entry.ElectrocuteLightningMax = most and jsonNumber(most) or nil
			end
			-- (MECHR34: an Attack's Physical hit sits in its hands' tables only: the main hand's, else the off hand's)
			for _, field in ipairs({ "PhysicalHitAverage", "PhysicalCritAverage" }) do
				if entry[field] == nil then
					for _, hand in ipairs({ "MainHand", "OffHand" }) do
						local v = type(output[hand]) == "table" and output[hand][field]
						if entry[field] == nil and type(v) == "number" then
							entry[field] = jsonNumber(v)
						end
					end
				end
			end
			-- (R10 MECHAB1, 1.0.0 line 890: the set's base damage multiplier at its gem level, as CalcOffence 4131 reads
			-- it, and that level; mecha2.gas_arrow_10_ratio lifts Gas Arrow's to its 1.0 values from PoB's own)
			local effect = env.player.mainSkill.activeEffect
			local level = effect and effect.grantedEffectLevel
			local skillData = env.player.mainSkill.skillData or { }
			entry.BaseMultiplier = jsonNumber((level and level.baseMultiplier) or skillData.baseMultiplier or 1)
			entry.GemLevel = effect and effect.level and jsonNumber(effect.level) or nil
			-- (MECHR28, A67-433: a stacking DoT is scaled by the DPS multiplier, mechr1.side_stance_more)
			-- (MECHR54 row 1: CalcOffence 6129-6130 sets it on the stat set's flags; mainSkill.skillFlags is v0.23's)
			entry.DotCanStack = (env.player.mainSkill.skillFlags
				or ((env.player.mainSkill.activeEffect or { }).statSet or { }).skillFlags or { }).DotCanStack and true or nil
			-- (MECHR30, AUDIT105 A67-438) the set's hit base before modifiers: every type's (skill + added flat) x added
			-- and base multipliers, CalcOffence 4135-4138's <Type>MinBase / MaxBase, summed as a mean (top level only:
			-- a spell's; models.pact_press_model scales the Pact's Life part by AverageDamage over it)
			local baseSum = 0
			for _, kind in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
				baseSum = baseSum + ((tonumber(output[kind.."MinBase"]) or 0) + (tonumber(output[kind.."MaxBase"]) or 0)) / 2
			end
			entry.BaseHitAvg = baseSum > 0 and jsonNumber(baseSum) or nil
		end
		-- (MECHB67, RESEARCH63 R63-3: models.bell_ailment_bonus) args.gainAs = { label, percent, types }: the named set's
		-- AverageDamage once more per type with "percent% of Physical as extra <type>" (PoB's SkillPhysicalDamageGainAs,
		-- CalcOffence 2305), for a skill stat PoB maps to nothing (tempest_bell_physical_damage_%_as_elemental_per_ailment)
		local gain = args and args.gainAs
		if gain and entry.AverageDamage and statSet.label == gain.label then
			entry.gainAs = setmetatable({ }, { __jsontype = "object" })
			for _, kind in ipairs(gain.types or { }) do
				local okGain, envGain = pcall(calcs.initEnv, build, "CALCULATOR")
				if okGain and envGain and envGain.player.mainSkill then
					envGain.modDB:NewMod("SkillPhysicalDamageGainAs" .. kind, "BASE", tonumber(gain.percent) or 0, "Bridge gain")
					if pcall(calcs.perform, envGain, true) and type(envGain.player.output.AverageDamage) == "number" then
						entry.gainAs[kind] = jsonNumber(envGain.player.output.AverageDamage)
					end
				end
			end
		end
		-- (MECHC72: models.finality_model) args.critInc = { label, percent }: the named set's TotalDPS once more with
		-- percent% increased Critical Hit Chance (Finality's 100% with Final Strikes, KeywordPopups Finality; PoB parses
		-- no Finality line)
		local critInc = args and args.critInc
		if critInc and entry.TotalDPS and statSet.label == critInc.label then
			local okCrit, envCrit = pcall(calcs.initEnv, build, "CALCULATOR")
			if okCrit and envCrit and envCrit.player.mainSkill then
				envCrit.modDB:NewMod("CritChance", "INC", tonumber(critInc.percent) or 0, "Bridge Finality")
				if pcall(calcs.perform, envCrit, true) and type(envCrit.player.output.TotalDPS) == "number" then
					entry.critIncDPS = jsonNumber(envCrit.player.output.TotalDPS)
				end
			end
		end
		-- (FIXUP6, GEMR12 / RESEARCH117 A2: an Impale stores the hit BEFORE the boss's mitigation) args.resistMult =
		-- { types = { "Cold", ... }, label = <a set's label, or nil for every set> }: entry.resistMult[type] = the set's
		-- <type>HitAverage as PoB scores it / the same with the boss's <type> Resistance ignored (PoB's own
		-- "Ignore<type>Resistance" flag, CalcOffence 3431 useThisResist: resistance and penetration out, damage taken
		-- modifiers kept). PoB writes <type>EffMult only in its CALCS mode (CalcOffence 4392), and its EffMult also holds
		-- the damage taken modifiers, so this is the resistance part alone. Opt-in: one more calculation per type and set
		local resistAsk = args and args.resistMult
		if type(resistAsk) == "table" and entry.TotalDPS and (resistAsk.label == nil or statSet.label == resistAsk.label) then
			local withRes = ok and env and env.player.output or { }
			for _, kind in ipairs(resistAsk.types or { }) do
				local hit = tonumber(withRes[kind .. "HitAverage"]) or 0
				if hit > 0 then
					local okNo, envNo = pcall(calcs.initEnv, build, "CALCULATOR")
					if okNo and envNo and envNo.player.mainSkill then
						envNo.modDB:NewMod("Ignore" .. kind .. "Resistance", "FLAG", true, "Bridge pre-resistance")
						if pcall(calcs.perform, envNo, true) then
							local bare = tonumber(envNo.player.output[kind .. "HitAverage"]) or 0
							if bare > 0 then
								entry.resistMult = entry.resistMult or setmetatable({ }, { __jsontype = "object" })
								entry.resistMult[kind] = jsonNumber(hit / bare)
							end
						end
					end
				end
			end
		end
		-- (GEM43) a set given a flag PoB's data lacks (installAttackSetFlags' readings): its DPS once more without it, the row
		local added = statSet.bridgeAddedFlags
		if added and entry.TotalDPS then
			local names = { }
			for flag in pairs(added) do
				statSet.baseFlags[flag] = nil
				names[#names + 1] = flag
			end
			table.sort(names)
			local okWithout, envWithout = pcall(calcs.initEnv, build, "CALCULATOR")
			if okWithout and envWithout and envWithout.player.mainSkill and pcall(calcs.perform, envWithout, true)
					and type(envWithout.player.output.TotalDPS) == "number" then
				entry.TotalDPSWithoutAdded = jsonNumber(envWithout.player.output.TotalDPS)
			end
			for flag in pairs(added) do
				statSet.baseFlags[flag] = true
			end
			entry.addedFlags = table.concat(names, ",")
		end
		if savedAssumed then
			entry.without = without
		end
		sets[#sets + 1] = entry
	end
	if savedAssumed then
		assumedMods = savedAssumed
		build.configTab:BuildModList()
	end
	instance.statSet[id], instance.statSetCalcs[id], group.mainActiveSkill = oldSet, oldCalcs, oldActive
	build.mainSocketGroup = saved
	-- (MECHB16) the label of the set the group scores (a Full DPS group's own choice), for models.multi_set_model
	local chosen = (granted.statSets or { })[oldSet or 1]
	return { sets = sets, chosen = chosen and chosen.label or "" }
end

-- (the manager, 22 Dec 17:43) what bridge.flatHitOf's hit is made of, for the play guide and for checking each modifier by its source: the
-- increases and the "more" multipliers PoB sums for a hit of `kind` (CalcOffence calcDamage's own names), the critical strike,
-- the boss's side (damage taken, resistance, penetration), and the damage gained as other types.
function bridge.flatHitParts(env, main, kind)
	local cfg, list, enemy, out = main.skillCfg, main.skillModList, main.actor.enemy.modDB, env.player.output
	local function named(source)
		local node = tostring(source or ""):match("^Tree:(%d+)")
		local found = node and build.spec and build.spec.nodes and build.spec.nodes[tonumber(node)]
		return found and ("Tree:" .. node .. ":" .. tostring(found.dn)) or tostring(source or "")
	end
	local function tab(from, modType, ...)
		local got = { }
		for _, entry in ipairs(from:Tabulate(modType, cfg, ...)) do
			got[#got + 1] = { value = jsonNumber(entry.value), name = entry.mod.name, source = named(entry.mod.source),
				flags = entry.mod.flags or 0, keywords = entry.mod.keywordFlags or 0 }
		end
		return got
	end
	local parts = { flags = cfg.flags, keywords = cfg.keywordFlags,
		increased = tab(list, "INC", "Damage", kind .. "Damage"), more = tab(list, "MORE", "Damage", kind .. "Damage"),
		moreMin = tab(list, "MORE", "Min" .. kind .. "Damage"), moreMax = tab(list, "MORE", "Max" .. kind .. "Damage"),
		critBonus = tab(list, "INC", "CritMultiplier"), critBonusBase = tab(list, "BASE", "CritMultiplier"),
		critChance = tab(list, "INC", "CritChance"), penetration = tab(list, "BASE", kind .. "Penetration"),
		critOwn = jsonNumber(main.skillData.CritChance), critBase = tab(list, "BASE", "CritChance"),
		critMore = tab(list, "MORE", "CritChance"), critEnemyBase = tab(enemy, "BASE", "SelfCritChance"),
		critEnemy = tab(enemy, "INC", "SelfCritChance"),
		taken = tab(enemy, "INC", "DamageTaken", kind .. "DamageTaken"),
		takenMore = tab(enemy, "MORE", "DamageTaken", kind .. "DamageTaken"),
		resist = tab(enemy, "BASE", kind .. "Resist"),
		incTotal = jsonNumber(list:Sum("INC", cfg, "Damage", kind .. "Damage")),
		moreTotal = jsonNumber(list:More(cfg, "Damage", kind .. "Damage")), gained = { }, output = { } }
	for _, other in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
		for _, entry in ipairs(tab(list, "BASE", "DamageGainAs" .. other, kind .. "DamageGainAs" .. other,
				"NonPhysicalDamageGainAs" .. other)) do
			parts.gained[#parts.gained + 1] = entry
		end
		if type(out[other .. "HitAverage"]) == "number" then
			parts.output[other .. "HitAverage"] = jsonNumber(out[other .. "HitAverage"])
		end
	end
	for _, field in ipairs({ "CritMultiplier", "CritEffect", "PreEffectiveCritChance", "AverageHit", "ActionSpeedMod",
			"DoubleDamageEffect", "ScaledDamageEffect" }) do
		if type(out[field]) == "number" then
			parts.output[field] = jsonNumber(out[field])
		end
	end
	return parts
end

-- (MECHR65 row 3; assumptions.herald_explosion_per_decay) one stat set of a skill hit on a base damage of its OWN instead of
-- the weapon's: Herald of Chayula's Explosion ("Deals 1 Chaos damage per Decay Consumed", "not based on Weapon Damage"),
-- which PoB scores as a hit of the weapon because its set carries the attack flag. args.id the skill, args.label the set,
-- args.kind the damage type, args.amount the base; args.index its socket group (its own supports and level), or none: a group
-- of its own at args.level, taken out again. The set is given PoB's nonWeaponAttack flag for the calculation (Attack and
-- Area modifiers apply, no weapon damage) and the base after initEnv. Gives AverageDamage, CritChance (or reason). Every
-- change is put back, as setRates' are.
-- (MECHR66 row 1) and `ignite`, the Ignite ONE such hit leaves: its DPS on the boss (PoB's IgniteDPS with one Ignite standing,
-- so neither the set's attack rate nor over-stacked crits are in it), its seconds, its chance at this amount, the Magnitude
-- multiplier, what the boss takes of it, and how many Ignites count at once. No weapon condition is set on this hit, so an
-- "Attacks with this Weapon" / "with this weapon" line isn't in it; `weapon` is what the Magnitude would be multiplied by if
-- the hit counted as that weapon's own (the better hand; 1 without such a line): persist_press.explosion_ignite's second reading.
function bridge.flatHitOf(args)
	local calcs = require("Modules.CalcBase")
	local list, saved = build.skillsTab.socketGroupList, build.mainSocketGroup
	local id, row, index = args.id, { }, tonumber(args.index)
	local granted = data.skills[id]
	local spot, set
	for k, statSet in ipairs(granted and granted.statSets or { }) do
		if statSet.label == args.label then
			spot, set = k, statSet
		end
	end
	if not set then
		return { reason = "PoB has no such stat set" }
	end
	local own
	if not index then
		own = { label = args.id, enabled = true, mainActiveSkill = 1, gemList = { { skillId = id, quality = 0,
			level = tonumber(args.level) or 20, enabled = true, enableGlobal1 = true, enableGlobal2 = true, count = 1,
			nameSpec = "", statSet = { }, statSetCalcs = { } } } }
		list[#list + 1] = own
		index = #list
	end
	local group, instance, position = list[index], nil, 1
	if own then
		instance = own.gemList[1]
	else
		for at, activeSkill in ipairs(group and group.displaySkillList or { }) do
			if activeSkill.activeEffect.grantedEffect.id == id then
				instance, position = activeSkill.activeEffect.srcInstance, at
				break
			end
		end
	end
	if not instance then
		return { reason = "the group holds no such skill" }
	end
	instance.statSet, instance.statSetCalcs = instance.statSet or { }, instance.statSetCalcs or { }
	local oldSet, oldCalcs, oldActive = instance.statSet[id], instance.statSetCalcs[id], group.mainActiveSkill
	local oldFlags, flags = set.baseFlags, { }
	for flag, on in pairs(oldFlags or { }) do
		flags[flag] = on
	end
	flags.attack, flags.nonWeaponAttack = nil, true
	local ok, problem = pcall(function()
		if own then
			build.skillsTab:ProcessSocketGroup(own)
		end
		instance.statSet[id], instance.statSetCalcs[id], group.mainActiveSkill = spot, spot, position
		build.mainSocketGroup, set.baseFlags = index, flags
		local env = calcs.initEnv(build, "CALCULATOR", { mainSocketGroup = index })
		local main = env and env.player.mainSkill
		if not (main and main.activeEffect.grantedEffect.id == id) then
			row.reason = "PoB calculated no such skill"
			return
		end
		for _, bound in ipairs({ "Min", "Max" }) do
			main.skillModList:NewMod(args.kind .. bound, "BASE", tonumber(args.amount) or 0, "Bridge flat hit", 0,
				KeywordFlag.Attack)
		end
		env.enemyDB:NewMod("Multiplier:IgniteStacks", "BASE",
			1 - (env.enemyDB:Sum("BASE", nil, "Multiplier:IgniteStacks") or 0), "Bridge flat hit")
		calcs.perform(env, true)
		for _, field in ipairs({ "AverageDamage", "CritChance", "HitChance" }) do
			if type(env.player.output[field]) == "number" then
				row[field] = jsonNumber(env.player.output[field])
			end
		end
		row.parts = bridge.flatHitParts(env, main, args.kind)
		row.ignite = { }
		for name, field in pairs({ dps = "IgniteDPS", duration = "IgniteDuration", chance = "IgniteChancePerHit",
				magnitude = "IgniteMagnitudeEffect", taken = "IgniteEffMult", stacks = "IgniteStacksMax" }) do
			if type(env.player.output[field]) == "number" then
				row.ignite[name] = jsonNumber(env.player.output[field])
			end
		end
		local cfg = copyTable(main.skillCfg, true)
		cfg.flags = bit.bor(ModFlag.Dot, cfg.flags or 0)
		cfg.keywordFlags = bit.bor(bit.band(cfg.keywordFlags or 0, bit.bnot(KeywordFlag.Hit)), KeywordFlag.Ailment, KeywordFlag.Ignite)
		local plain, best = calcLib.mod(main.skillModList, cfg, "AilmentMagnitude"), 1
		for _, hand in ipairs({ "MainHandAttack", "OffHandAttack" }) do
			cfg.skillCond = setmetatable({ [hand] = true }, { __index = main.skillCfg.skillCond })
			best = math.max(best, calcLib.mod(main.skillModList, cfg, "AilmentMagnitude") / math.max(plain, 0.01))
		end
		row.ignite.weapon = jsonNumber(best)
	end)
	set.baseFlags = oldFlags
	instance.statSet[id], instance.statSetCalcs[id], group.mainActiveSkill = oldSet, oldCalcs, oldActive
	build.mainSocketGroup = saved
	for at = #list, 1, -1 do
		if own and list[at] == own then
			table.remove(list, at)
		end
	end
	if not ok then
		row.reason = tostring(problem)
	end
	return row
end

-- MECH-B (models.hazard_early_model): "N% less damage if destroyed within 0.5 seconds by something other than you", a
-- stat PoB maps to nothing, read from the skill's scored stat set with what keeps the boss from setting it off that
-- early: the set's arming time, and supports that delay triggering (Controlled Hazard's "can't trigger for N seconds
-- after creation", Delayed Reaction's "trigger at the end of their duration instead").
local EARLY_HAZARD = {
	["hazard_damage_+%_final_for_first_500_ms_when_not_killed_by_self"] = "hazard",
	["ice_crystals_damage_+%_final_for_first_500_ms_when_not_killed_by_self"] = "ice_crystals",
	["shield_wall_damage_+%_final_for_first_500_ms_when_not_killed_by_self"] = "shield_wall",
}
local HAZARD_ARMING = { ["permafrost_shard_arming_time_ms"] = true, ["briarpatches_arming_time_ms"] = true }
local function earlyHazard(activeSkill)
	-- (current PoB wraps the scored set: activeEffect.statSet = { statSet = <the set>, index, skillFlags })
	local set = activeSkill.activeEffect.statSet
	set = set and (set.statSet or set)
	local early
	for _, pair in ipairs(set and set.constantStats or { }) do
		if EARLY_HAZARD[pair[1]] then
			early = { kind = EARLY_HAZARD[pair[1]], more = pair[2] }
		end
	end
	if not early then
		return nil
	end
	-- Ice Crystals by the game's own type, whatever the stat's name (Grim Pillars' "Ice-Crystal spears" carry the
	-- hazard_ id but explode as is_ice_crystal_explosion, like Frost Wall's and Glacial Bolt's)
	for _, other in ipairs(activeSkill.activeEffect.grantedEffect.statSets or { }) do
		for _, stat in ipairs(other.stats or { }) do
			if stat == "is_ice_crystal_explosion" then
				early.kind = "ice_crystals"
			end
		end
	end
	for _, pair in ipairs(set.constantStats) do
		if HAZARD_ARMING[pair[1]] then
			early.arming = pair[2]
		end
	end
	for _, support in ipairs(activeSkill.effectList or { }) do
		local granted = support.grantedEffect
		local first = granted and granted.support and granted.statSets and granted.statSets[1]
		for _, pair in ipairs(first and first.constantStats or { }) do
			if pair[1] == "hazards_cant_trigger_x_seconds_after_creation" then
				early.delay = (early.delay or 0) + pair[2]
				early.delayBy = granted.name
			end
		end
		for _, stat in ipairs(first and first.stats or { }) do
			if stat == "hazards_trigger_at_end_of_duration_instead" then
				early.atEnd = granted.name
			end
		end
	end
	return early
end

-- (MECH-B, models.energy_gain) the skill's own "active_skill_energy_generated_+%_final" (Incinerate and Wyvern Flame
-- Breath -98, Flame Wall and Solar Orb -50; game files GrantedEffectStatSets): neither PoB nor its stat map reads it.
-- The scored set's value, else any set's.
local function energyFinal(activeSkill)
	local set = activeSkill.activeEffect.statSet
	set = set and (set.statSet or set)
	for _, pair in ipairs(set and set.constantStats or { }) do
		if pair[1] == "active_skill_energy_generated_+%_final" then
			return pair[2]
		end
	end
	for _, other in ipairs(activeSkill.activeEffect.grantedEffect.statSets or { }) do
		for _, pair in ipairs(other.constantStats or { }) do
			if pair[1] == "active_skill_energy_generated_+%_final" then
				return pair[2]
			end
		end
	end
	return nil
end

-- (MECH73, AUDIT35 A35-2) Whether using this active effect hits enemies: PoB's own hit rule (CalcActiveSkill 179:
-- baseFlags.hit, or the Attack, Damage or Projectile type), minus effects whose use doesn't hit: a Persistent buff (a Herald,
-- Iron Ward's store: its nova is a separate effect), a minion maker (the hits
-- are its minions'), a Wall, a damage-over-time-only spell, and any stat set the game marks display_statset_no_hit_damage
-- (Fortifying Cry: its Shield Wave is the hit). conditions.daze_hitter reads it.
local function hitsOnUse(effect, types)
	if types[SkillType.Persistent] or types[SkillType.CreatesMinion] or types[SkillType.Wall]
		or types[SkillType.DegenOnlySpellDamage] then
		return false
	end
	local hit = types[SkillType.Attack] or types[SkillType.Damage] or types[SkillType.Projectile]
	for _, set in ipairs(effect.statSets or { }) do
		for _, stat in ipairs(set.stats or { }) do
			if stat == "display_statset_no_hit_damage" then
				return false
			end
		end
		hit = hit or (set.baseFlags or { }).hit
	end
	return hit and true or false
end

-- Active skills of the current build with what an assumption needs about them: base cooldown,
-- cooldown recovery, and whether they generate Remnants. `levelStats = {names}` adds those skills'
-- stats at their current level and quality (e.g. Iron Ward's store, which PoB doesn't read).
-- (PBEXPORT5, AUDIT87 A80-45; the manager's ruling 12 Dec 01:34: one central lookup) over the 1.0 overlay a 0.5 stat id
-- our readers ask for (pobaudit1.ARAKAALI_MAX, models.MUSTER_STAT, flasks.GORGE_STATS ...) reads its 1.0 rename's value
-- on the same skill, so every model keeps its own ids. The pairs are the overlay's own (Data/BridgeStatRenames10.lua,
-- loaded by engine/data10.lua: the regen keeps only pairs whose new id is in that build). { new, fixed }: the old id
-- reads `fixed` where the new id is above 0 (Crystalline Shards: a 100% Impale chance became "Impale on Hit"). Over
-- PoB's 0.5 data (BRIDGE_POB_DATA_10 unset) nothing is renamed. A skill that carries the old id itself keeps its value.
function bridge.statRenamed10(stats, old)
	local rename = BRIDGE_POB_DATA_10 and BRIDGE_STAT_RENAMES_10 and BRIDGE_STAT_RENAMES_10[old]
	local value = rename and stats and stats[rename[1]]
	if type(value) ~= "number" then
		return nil
	end
	if rename[2] then
		return value > 0 and rename[2] or nil
	end
	return value
end

-- every renamed 0.5 id a built stats table lacks, added (levelStats rows)
function bridge.addRenamed10(stats)
	if BRIDGE_POB_DATA_10 and BRIDGE_STAT_RENAMES_10 and stats then
		for old in pairs(BRIDGE_STAT_RENAMES_10) do
			if stats[old] == nil then
				stats[old] = bridge.statRenamed10(stats, old)
			end
		end
	end
	return stats
end

-- the 0.5 ids whose 1.0 rename is `new` ({ [old] = fixed or false }), or nil
function bridge.renamedFrom10(new)
	local olds
	if BRIDGE_POB_DATA_10 and BRIDGE_STAT_RENAMES_10 then
		for old, rename in pairs(BRIDGE_STAT_RENAMES_10) do
			if rename[1] == new then
				olds = olds or { }
				olds[old] = rename[2] or false
			end
		end
	end
	return olds
end

-- (see bridge.activeSkills: support stats the models always get)
local modelSupportStats = {
	["number_of_totems_allowed_is_1"] = true,
	-- (MECHR22, A67-415) Sevira's Malice: its hits can't remove Corrupted Blood (mechr1.CB_NO_CONSUME_STAT, Blood Fever)
	["hits_cannot_consume_corrupted_blood"] = true,
	-- (RAMP13) Dauntless: its stillness wait, more Damage per 250 ms stationary and cap (models.dauntless_model)
	["skill_cannot_be_used_unless_stationary_for_X_ms"] = true,
	["support_unmoving_damage_+%_final_per_250_ms_stationary"] = true,
	["support_unmoving_damage_multiplier_cap"] = true,
	-- (MECHB90) Deathmarch (models.DEATHMARCH_STAT)
	["minion_on_death_heal_nearby_minions_for_%_of_life_and_remove_ailments"] = true,
	["support_splinter_totem_X_times"] = true,
	-- (MECHB34) Splinter Totem's actions per stage and its per-splinter less damage / skill speed (models.splinter_factor)
	["support_splinter_totem_splinter_after_X_actions"] = true,
	["support_splinter_totem_damage_+%_final_each_splinter"] = true,
	["support_splinter_totem_skill_speed_+%_final_each_splinter"] = true,
	["support_minion_pact_user_life_%_removed_from_nearby_minion"] = true,
	["support_minion_pact_damage_+%_final"] = true,
	-- (MECH63) Eternal Mark's "Marks are not Consumed the first time they Activate" (models.mark_model)
	["marks_avoid_consumption_when_first_activated"] = true,
	-- (MECHB31) Infernal Legion I / II: which minion skills it supports (models.infernal_legion_ignited, MECH-A's Ignited box)
	["support_minions_ignite_for_%_max_life"] = true,
	-- (MECHB65) and its burning radius (Infernal Legion I 15, II 20, Catha's Brilliance 20)
	["infernal_legion_minion_burning_effect_radius"] = true,
	-- (GEM67) Crescendo's Final Strike twice (models.CRESCENDO_STAT); Corpse Conservation (models.CORPSE_KEEP_SUPPORT)
	["repeat_last_step_of_combo_attack"] = true,
	["base_chance_to_not_consume_corpse_%"] = true,
	-- (GEM67) Cirel's Cultivation / Greatwood II per allied Totem (models.greatwood_model)
	["damage_+%_final_per_totem_in_radius_from_support_greatwood"] = true,
	["area_of_effect_+%_per_totem_in_radius_from_support_greatwood"] = true,
	["support_greatwood_maximum_number_of_active_totems_in_radius_for_effects"] = true,
	-- (GEM67) Durability's extra Hits an object (models.DURABILITY_STAT: Tempest Bell, Tornado Shot)
	["support_number_of_additional_uses_before_expiry"] = true,
}

-- (MECHB30, M1-2) PoB's computed cooldown of a skill with a base cooldown (calcSkillCooldown, global in CalcOffence),
-- or nil (no base cooldown, or PoB's function unavailable)
local function skillCooldown(activeSkill)
	local base = activeSkill.skillData and activeSkill.skillData.cooldown
	if not base or base <= 0 or type(calcSkillCooldown) ~= "function" then
		return nil
	end
	local ok, cooldown = pcall(calcSkillCooldown, activeSkill.skillModList, activeSkill.skillCfg, activeSkill.skillData)
	return (ok and type(cooldown) == "number" and cooldown > 0) and cooldown or nil
end

-- (MECH57) the ailments a summoning skill's counted minion skill consumes by its skill types, and its name
local function minionConsumes(activeSkill)
	local minionSkill = activeSkill.minion and activeSkill.minion.mainSkill
	local types = minionSkill and minionSkill.skillTypes
	if not types or not (types[SkillType.SkillConsumesFreeze] or types[SkillType.SkillConsumesShock]
		or types[SkillType.SkillConsumesIgnite]) then
		return nil
	end
	return {
		skill = minionSkill.activeEffect.grantedEffect.name,
		Freeze = types[SkillType.SkillConsumesFreeze] and true or nil,
		Shock = types[SkillType.SkillConsumesShock] and true or nil,
		Ignite = types[SkillType.SkillConsumesIgnite] and true or nil,
	}
end

-- (FIXUP6, GEMR14's ask: a data rule in place of gem-10's TRIGGERED_BY_NAME) whether the player never uses this skill
-- itself, from the game's data: the Triggered type; UsedByDemonShade (Nightmare's demons' Shade Whip); or a
-- '...triggered_by_...' stat on the set PoB scores (Charged Bolts' charged_bolts_projectile_triggered_by_empowered_
-- skill_on_hit; Charged Shockwave / Wind Wave's triggered_by_charged_staff; Toxic / Poison Pustule, Manifest Rune,
-- Soulbreaker, Staggering Palm's projectile, the lingering Mirage / Illusion spawns). The scored set only: Herald of
-- Chayula carries the stat on its explosion set, not on the Herald (checked: every 27434897 overlay skill without
-- Triggered whose stats hold 'triggered_by_' or whose types hold UsedByDemonShade: these 13; scratch/fixup6/scan_trig.py).
-- Returns the reason (the type or the stat) or nil
function bridge.dataTriggered(activeSkill)  -- (FIXUP6; TRAIN185: a bridge field, not a top-level local, test_poba3's pin)
	local types = activeSkill.skillTypes or { }
	if types[SkillType.Triggered] then
		return "Triggered"
	end
	if SkillType.UsedByDemonShade and types[SkillType.UsedByDemonShade] then
		return "UsedByDemonShade"
	end
	local set = activeSkill.activeEffect and activeSkill.activeEffect.statSet
	set = set and (set.statSet or set)
	for _, stat in ipairs(set and set.stats or { }) do
		if type(stat) == "string" and stat:find("triggered_by_", 1, true) then
			return stat
		end
	end
	for _, pair in ipairs(set and set.constantStats or { }) do
		if type(pair[1]) == "string" and pair[1]:find("triggered_by_", 1, true) then
			return pair[1]
		end
	end
	return nil
end

function bridge.activeSkills(args)
	local wantStats = { }
	for _, name in ipairs(args and args.levelStats or { }) do
		wantStats[name] = true
	end
	local skills = { }
	local env = build.calcsTab.mainEnv
	local groupIndex = { }
	for index, group in ipairs(build.skillsTab.socketGroupList) do
		groupIndex[group] = index
	end
	-- (MECHB98, MECHC89's find) the weapons each weapon set holds. The game binds a skill to weapon set I, II or both and
	-- swaps to its set when it's used (patch notes 0.4.0b "using a skill ... from another weapon set would weapon swap",
	-- 0.5.5 "Skills from an alternate Weapon Set ... without the corresponding Weapon swap" fixed; RESEARCH88 R88-3: the
	-- game swaps by itself, instantly, and a "both" skill whose weapon only set 2 holds stays usable), so a skill whose
	-- weapon only the other set holds is used from it, not unusable. PoB itself moves a group invalid in the main set to
	-- the set it's valid in (CalcsTab 506, SkillsTab ReconcileSocketGroupWeaponSets; probe POE2T11408: ea626b4bac's
	-- Ferocious Roar group and 02a57e1e34's Pounce group came out on set 2 alone) and works it out in that set's env, but
	-- this check read env.player (the main set's hands), so it reads both sets' items and the skill's own actor here. An
	-- empty main hand holds "None" (unarmed), as PoB's own.
	local setWeapons = { }
	do
		local slots = build.itemsTab and build.itemsTab.slots or { }
		local items = build.itemsTab and build.itemsTab.items or { }
		for set, names in ipairs({ { "Weapon 1", "Weapon 2" }, { "Weapon 1 Swap", "Weapon 2 Swap" } }) do
			local held = { }
			for hand, name in ipairs(names) do
				local slot = slots[name]
				local item = slot and slot.selItemId and slot.selItemId ~= 0 and items[slot.selItemId] or nil
				if item and item.base and item.base.weapon then
					held[#held + 1] = item.weaponData and item.weaponData[hand] or { type = item.base.type }
				elseif hand == 1 then
					held[#held + 1] = { type = "None" }
				end
			end
			setWeapons[set] = held
		end
	end
	-- whether any of `held` (weaponData tables) meets a skill's weaponTypes (PoB's getWeaponFlags: the type, or a weapon
	-- that counts as all one-handed weapons for a one-handed list)
	local function meetsWeapon(weaponTypes, held)
		for _, data in ipairs(held) do
			if data and data.type and (weaponTypes[data.type] or data.countsAsAll1H and (weaponTypes["Claw"]
				or weaponTypes["Dagger"] or weaponTypes["One Hand Axe"] or weaponTypes["One Hand Mace"]
				or weaponTypes["One Hand Sword"] or weaponTypes["Spear"])) then
				return true
			end
		end
		return false
	end
	local mainSet = env and env.weaponSet or 1
	for _, activeSkill in ipairs(env and env.player.activeSkillList or { }) do
		local effect = activeSkill.activeEffect.grantedEffect
		local types = activeSkill.skillTypes
		local computed = skillCooldown(activeSkill)
		skills[#skills + 1] = {
			name = effect.name,
			-- (R10 MECH146, 1.0.0 line 559; models.crit_weakness_rules) only when asked: the skill's own crit scale,
			-- (1 + its INC CritChance + the enemy's INC SelfCritChance / 100) x its MORE CritChance, as CalcOffence
			-- 3881-3886 multiplies the base by (skillCfg: a weapon pass's own flags aren't read, MEDIUM); 1.0's
			-- Critical Weakness adds after it
			critScale = args and args.critScale and env and jsonNumber((1 + (activeSkill.skillModList:Sum("INC",
				activeSkill.skillCfg, "CritChance") + env.enemyDB:Sum("INC", nil, "SelfCritChance")) / 100)
				* activeSkill.skillModList:More(activeSkill.skillCfg, "CritChance")) or nil,
			-- (MECH147, AUDIT65 A65-16) a summoning skill's minions hit with their OWN main skill, whose crit scale holds
			-- the "Minions have N% increased Critical Hit Chance" lines (the minion's modDB under its skillModList): the
			-- same formula on activeSkill.minion.mainSkill, so a minion main's 1.0 Critical Weakness is exact for its hits
			minionCritScale = args and args.critScale and env and activeSkill.minion and activeSkill.minion.mainSkill
				and activeSkill.minion.mainSkill.skillModList and jsonNumber((1 + (activeSkill.minion.mainSkill.skillModList:Sum(
				"INC", activeSkill.minion.mainSkill.skillCfg, "CritChance") + env.enemyDB:Sum("INC", nil, "SelfCritChance"))
				/ 100) * activeSkill.minion.mainSkill.skillModList:More(activeSkill.minion.mainSkill.skillCfg, "CritChance"))
				or nil,
			skillId = effect.id,  -- (COV31) the granted effect: four names are shared by two gems
			cooldown = activeSkill.skillData.cooldown,
			-- (MECHB30, PATCH_CHECK M1-2) PoB's own cooldown (CalcOffence calcSkillCooldown: the base plus added
			-- cooldown and Temporalis's cut, over Cooldown Recovery, floored at 0.1 s with Temporalis, rounded to server
			-- ticks), and the recovery that gives it from the base: the models divide the base by cooldownRecovery, so
			-- they read PoB's cooldown (before: base / recovery alone, missing Temporalis and added cooldown)
			computedCooldown = computed,
			cooldownRecovery = computed and activeSkill.skillData.cooldown / computed
				or calcLib.mod(activeSkill.skillModList, activeSkill.skillCfg, "CooldownRecovery"),
			-- (MECHR52) its cooldown doesn't recover while its buff lasts (PoB's NoCooldownRecoveryInDuration; useRates'
			-- cooldownWaitsBuff), and that buff's duration (PoB's base duration x its Duration mods, as CalcOffence's
			-- output.Duration without the server-tick rounding; nil where it has none: Mana Tempest's storm, Demon Form):
			-- models.different_skills_counts' use cycle
			cooldownWaitsBuff = activeSkill.skillModList:Flag(activeSkill.skillCfg, "NoCooldownRecoveryInDuration") or nil,
			buffWait = activeSkill.skillModList:Flag(activeSkill.skillCfg, "NoCooldownRecoveryInDuration")
				and (activeSkill.skillData.duration or 0) > 0 and jsonNumber(activeSkill.skillData.duration
				* calcLib.mod(activeSkill.skillModList, activeSkill.skillCfg, "Duration")) or nil,
			generatesRemnants = types[SkillType.GeneratesRemnants] and true or false,
			-- it consumes or targets corpses (the game's skill types; models.corpse_model)
			corpses = (types[SkillType.TargetsDestructibleCorpses] or types[SkillType.TargetsDestructibleRareCorpses]
				or types[SkillType.CanTargetUnusableCorpse]) and true or nil,
			triggered = bridge.dataTriggered(activeSkill) and true or false,
			triggeredBy = bridge.dataTriggered(activeSkill),  -- (FIXUP6) why: the type or the stat
			-- (MECHB81, RESEARCH73 R73-5) granted by a support (Concussive Runes' Runic Shockwave, Armour Explosion ...):
			-- six supports exclude such skills (Fiery Death, Mana Flare, Bone Shrapnel, Caltrops, Quillburst, Static
			-- Shocks: ExcludedActiveSkillTypes SkillGrantedBySupport), so our models of them skip these as a source
			grantedBySupport = types[SkillType.SkillGrantedBySupport] and true or nil,
			-- (MECHBB4) triggered by its own source (InbuiltTrigger): no meta gem triggers it (models.energy_model)
			inbuiltTrigger = types[SkillType.InbuiltTrigger] and true or nil,
			-- (ROLES11: useRates' itemTriggered) triggered by an ITEM LINE (PoB's ExtraSkill triggered = true, ModParser
			-- triggerExtraSkill: "Curse Enemies with Enfeeble on Block", "Trigger Level N X on Hit" ...), which its skill
			-- types don't say: not a use of yours (KeywordPopups 196, Trigger): models.different_skills_counts
			itemTriggered = (activeSkill.activeEffect and activeSkill.activeEffect.srcInstance
				and activeSkill.activeEffect.srcInstance.triggered) and true or nil,
			-- (MECHB37, models.cannons_ready_model) used by a totem (PoB's totem flag or UsedByTotem), and an Attack the
			-- player fires projectiles with (Projectile, CrossbowSkill or GroundTargetedProjectile: "Totems only use
			-- Skills when you fire an Attack Projectile"; patch 0.2.1 / 0.5.0: skills firing upwards count). (MECHB54;
			-- RESEARCH46 R46-6, an OVERCOUNT) Not CrossbowAmmoSkill: that type marks only the LOAD parts ("Load X", Basic
			-- Bolt), which fire nothing ("The Ammunition Skill itself does not fire the Ammunition, only load it"); every
			-- crossbow firing effect carries CrossbowSkill, the three without Projectile (Hailstorm Rounds, Siege Cascade,
			-- Stormblast Bolts) firing upwards (checked: every PoB Skills/*.lua effect's skillTypes)
			-- (MECHR54 row 1) PoB's totem flag read from the stat set (activeSkill.skillFlags is v0.23's, nil), less the
			-- skills that PLACE the totem: Shockwave Totem, the Ballistas, Dark Effigy, Mortar Cannon and Ancestral Warrior
			-- Totem carry the flag in baseFlags, but the player casts them (byTotem's readers mean "a totem uses it":
			-- Cannons, Ready!'s totem speeds, the energy feeders, main_free; a placer's own rows read totemLimit). Every
			-- other flag carrier has UsedByTotem too (checked: PoB Data/Skills baseFlags / addFlags totem, POE2T36080), so
			-- this reads as before for every skill today: a guard for a flag without the type
			byTotem = (((activeSkill.skillFlags or (activeSkill.activeEffect.statSet or { }).skillFlags or { }).totem
				and not (types[SkillType.SummonsTotem] or types[SkillType.SummonsAttackTotem]))
				or types[SkillType.UsedByTotem]) and true or false,
			projectileAttack = (types[SkillType.Attack] and (types[SkillType.Projectile] or types[SkillType.CrossbowSkill]
				or types[SkillType.GroundTargetedProjectile])) and true or false,
			hitsOnUse = hitsOnUse(effect, types),
			-- (MECHB12, AUDIT25 A25-41) a curse's own duration with the build's modifiers ("curse duration" is Duration
			-- with the Curse keyword, ModParser 483): base x Duration / PrimaryDuration, as PoB builds a skill's duration
			curseDuration = types[SkillType.AppliesCurse] and activeSkill.skillData.duration and jsonNumber(
				((activeSkill.skillData.duration or 0) + activeSkill.skillModList:Sum("BASE", activeSkill.skillCfg, "Duration", "PrimaryDuration"))
				* calcLib.mod(activeSkill.skillModList, activeSkill.skillCfg, "Duration", "PrimaryDuration")) or nil,
			-- (R10 MECHBB1, 1.0.0 lines 934 / 946 / 978 / 987) its base duration alone: models.curse_duration_1_0 tells 0.5's
			-- data from 1.0's by it
			curseBase = types[SkillType.AppliesCurse] and activeSkill.skillData.duration and jsonNumber(activeSkill.skillData.duration) or nil,
			-- (MECH86) a curse's activation delay with the build's modifiers, as CalcOffence 1576-1580 builds
			-- output.CurseDelay: (curse_delay_duration_ms + CurseDelayBase) / CurseActivation ("N% faster Curse
			-- Activation": passives, jewels, runes, uniques) x CurseDelay (Focused / Ritualistic Curse, "no Activation
			-- Delay", "Double Activation Delay"), rounded up to a server tick; models.curse_uses
			curseDelay = types[SkillType.AppliesCurse] and jsonNumber(math.ceil(
				((activeSkill.skillData.curseDelay or 0) + activeSkill.skillModList:Sum("BASE", activeSkill.skillCfg, "CurseDelayBase"))
				/ calcLib.mod(activeSkill.skillModList, activeSkill.skillCfg, "CurseActivation")
				* calcLib.mod(activeSkill.skillModList, activeSkill.skillCfg, "CurseDelay") * data.misc.ServerTickRate)
				/ data.misc.ServerTickRate) or nil,
			-- (MECH96, RESEARCH38 R38-2) a curse's own area radius in units, as CalcOffence's calcAreaOfEffect builds
			-- output.AreaOfEffectRadius (567-584: skillData.radius + radiusExtra (Blasphemy's +1 m, its
			-- active_skill_base_area_of_effect_radius as radiusExtra on the held curse) + BASE AreaOfEffect, x the square root
			-- of the AreaOfEffect / AreaOfEffectPrimary mod (calcAreaMod's rounding), x AreaOfEffectRadius); models.curse_uses
			-- tests a Blasphemy aura's reach with it
			curseRadius = types[SkillType.AppliesCurse] and activeSkill.skillData.radius and (function()
				local mods, cfg = activeSkill.skillModList, activeSkill.skillCfg
				local inc, more = calcLib.mods(mods, cfg, "AreaOfEffect", "AreaOfEffectPrimary")
				local pct = roundSymmetric(inc * 100) * roundSymmetric(math.max(0, more) * 100) / 100
				pct = pct >= 0 and math.floor(pct) or math.ceil(pct)
				local areaMod = math.max(0, pct) / 100
				local base = activeSkill.skillData.radius + (activeSkill.skillData.radiusExtra or 0)
					+ mods:Sum("BASE", cfg, "AreaOfEffect")
				local radiusPercent = math.floor(math.floor(100 * math.sqrt(areaMod)) * calcLib.mod(mods, cfg, "AreaOfEffectRadius"))
				return jsonNumber(math.floor(base * radiusPercent / 100))
			end)() or nil,
			-- (MECH62, AUDIT27 A27-2) a Mark's own duration with the build's modifiers ("Mark Skills have N% increased
			-- Skill Effect Duration": Duration on SkillType Mark, ModCache; mark_skill_duration_+% on jewels, passives and
			-- Marksman influence), built as curseDuration; models.mark_duration
			markDuration = types[SkillType.Mark] and activeSkill.skillData.duration and jsonNumber(
				((activeSkill.skillData.duration or 0) + activeSkill.skillModList:Sum("BASE", activeSkill.skillCfg, "Duration", "PrimaryDuration"))
				* calcLib.mod(activeSkill.skillModList, activeSkill.skillCfg, "Duration", "PrimaryDuration")) or nil,
			-- the ailments it consumes by its skill types alone (Snap, Elemental Sundering, Snipe, Shockchain Arrow,
			-- Icestorm carry no consume stat; conditions.main_consumes / side_consumes, MECH55)
			-- (MECH75: and Bleeding, SkillConsumesBleeding: Blood Hunt; the Heralds of Blood / the Royal Queen carry it
			-- too, but explode only on a kill and name no Consume, so the Python side never takes them as consumers)
			consumes = (types[SkillType.SkillConsumesFreeze] or types[SkillType.SkillConsumesShock]
				or types[SkillType.SkillConsumesIgnite] or types[SkillType.SkillConsumesBleeding]) and {
					Freeze = types[SkillType.SkillConsumesFreeze] and true or nil,
					Shock = types[SkillType.SkillConsumesShock] and true or nil,
					Ignite = types[SkillType.SkillConsumesIgnite] and true or nil,
					Bleed = types[SkillType.SkillConsumesBleeding] and true or nil,
				} or nil,
			-- the ailments its minion's counted skill (PoB's minion.mainSkill, the one Full DPS counts) consumes by its
			-- skill types: the Skeletal Brute's Shattering Roar consumes Freeze (MECH57, AUDIT25's small overcount;
			-- conditions.main_consumes / side_consumes read it at PoB's minion Speed, useRates' minionSpeed)
			minionConsumes = minionConsumes(activeSkill),
			-- (MECHR11; GEMR16's note) the charges it spends on use by PoB's RUN-TIME types: the supports' addSkillTypes
			-- are merged in only where PoB finds them compatible (CalcActiveSkill 184-209), so Potential (Power, any Hit),
			-- Creeping Chill / Abiding Hex (Power), Ferocity / Tumult (Frenzy), Jagged Ground / Rally (Endurance) show
			-- here as the 1.0 rules give them (checked: every addSkillTypes in the overlay's Skills/sup_*.lua and
			-- other.lua). allEndurance: Rally's "Consume all Endurance Charges on use" (SupportedByRally; the one support
			-- whose description says "Consume all", same check)
			chargeConsumes = (function()
				local t = { }
				for _, kind in ipairs({ "Power", "Frenzy", "Endurance" }) do
					local id = SkillType["SkillConsumes" .. kind .. "ChargesOnUse"]
					if id and types[id] then
						t[kind] = true
					end
				end
				if SkillType.SupportedByRally and types[SkillType.SupportedByRally] then
					t.allEndurance = true
				end
				return next(t) and t or nil
			end)(),
			-- it summons minions (assumptions.NEEDS_MINIONS: Grim Feast's Remnants come from their deaths)
			minions = types[SkillType.CreatesMinion] and true or nil,
			-- (MECHB33) a Companion skill (the game's Companion / CreatesCompanion types): models.companion_plan's limit
			-- (MECHB118, R10: 1.0.0 line 754) "The Summoned Infernal Hound granted by the Loyal Hellhound Ascendancy
			-- Passive Skill is no longer considered a Companion": bridge.installNotCompanions takes its Companion types off
			-- under the 1.0 rules, so this flag, the Companion limit and the 15 s Companion revival leave it out
			companion = (types[SkillType.Companion] or types[SkillType.CreatesCompanion]) and true or nil,
			-- current PoB keeps the flags on the stat set (activeSkill.skillFlags is v0.23's)
			disabled = (activeSkill.skillFlags or (activeSkill.activeEffect.statSet or { }).skillFlags or { }).disable or false,
			-- for the custom models: what kind of skill, its base cast time, its group, and
			-- whether it's a meta skill that gains Energy
			spell = types[SkillType.Spell] and true or false,
			attack = types[SkillType.Attack] and true or false,
			melee = types[SkillType.Melee] and true or false,
			-- (MECH64) it can Empower other skills (Murderous Intent's requireSkillTypes; Assumptions.empowered_uses)
			empowers = types[SkillType.EmpowersOtherSkill] and true or nil,
			-- (MECH65, AUDIT29 A29-3/4) what a skill must be for another to Empower it (Assumptions.empowered_uses):
			-- Repeatable (Multicastable; KeywordPopups Repeat: Triggered, Instant and Channelling skills can't Repeat),
			-- a Slam (Seismic Cry), a Shield attack (Fortifying Cry)
			repeatable = (types[SkillType.Multicastable] and not types[SkillType.Instant] and not types[SkillType.Channel]
				and not types[SkillType.Triggered]) and true or nil,
			-- (PARSE2) an Attack that can Repeat, for "Repeatable Attacks have N% chance to Repeat" (models.lioneye_model):
			-- Barrage's own text "your next Repeatable Bow or Projectile Spear Attack" is required Barrageable; the game's
			-- Spark-type Multicastable too; never NonRepeatable (the game's type 90), Instant, Channelling or Triggered.
			-- Which melee attacks count as Repeatable (no Barrageable type) is UNVERIFIED: they read 0 (an undercount)
			repeatableAttack = (types[SkillType.Attack] and (types[SkillType.Barrageable] or types[SkillType.Multicastable])
				and not types[SkillType.NonRepeatable] and not types[SkillType.Instant] and not types[SkillType.Channel]
				and not types[SkillType.Triggered]) and true or nil,
			-- (MECHR67, D95) a CHANNELLED Attack that carries the tag all the same (Snipe, Detonating Arrow, Perfect Squall:
			-- live 1.0 gem tags, game 27491293): models.attack_repeats says what is counted and why
			repeatableChannel = (types[SkillType.Attack] and (types[SkillType.Barrageable] or types[SkillType.Multicastable])
				and types[SkillType.Channel] and not types[SkillType.NonRepeatable] and not types[SkillType.Instant]
				and not types[SkillType.Triggered]) and true or nil,
			slam = types[SkillType.Slam] and true or nil,
			shield = types[SkillType.RequiresShield] and true or nil,
			instant = (effect.castTime or 0) == 0 or nil,
			castTime = effect.castTime,
			energy = types[SkillType.GeneratesEnergy] and true or false,
			-- an Energy meta's gem level: its own increased Energy comes from it (models.gem_energy)
			level = types[SkillType.GeneratesEnergy] and activeSkill.activeEffect.level or nil,
			gemLevel = activeSkill.activeEffect.level,  -- (R10 MECHBB1: models.volcano_limit, 1.0.0 line 1004)
			-- (MECH63) a Mark's level with the build's +level lines (CalcSetup applyGemMods adds GemProperty "level" to
			-- the effect): Charged Mark's triggered skill copies it (conditions.charged_mark's radius)
			markLevel = types[SkillType.Mark] and activeSkill.activeEffect.level or nil,
			group = activeSkill.socketGroup and groupIndex[activeSkill.socketGroup] or nil,
			-- a weapon type it needs that NEITHER weapon set holds (PoB disables only Attacks for that; Ferocious Roar needs a
			-- Talisman). (MECHB98) Before, the main set's hands alone: a skill used from the weapon swap read as unusable
			-- (MECHC89: ea626b4bac's roar with its Talisman on set 2)
			-- (R10 ITEMS6; models.bond_totem_spirit) the Spirit PoB reserves for it (CalcDefence's skillData.SpiritReservedBase:
			-- after Reservation Efficiency and the supports' Spirit; under Ancestral Bond a totem skill's once, x its count)
			spiritReserved = activeSkill.skillData and activeSkill.skillData.SpiritReservedBase or nil,
			-- (R10 ITEMS6) not where the Feral keystone lets the held martial melee weapon stand for its Talisman
			offHandRefused = activeSkill.ledgerOffHand,  -- (MECHR67, D114: "Armoured Shield": the off hand it lacks)
			wrongWeapon = effect.weaponTypes and not activeSkill.ledgerFeral and not (meetsWeapon(effect.weaponTypes, setWeapons[1])
				or meetsWeapon(effect.weaponTypes, setWeapons[2])
				or meetsWeapon(effect.weaponTypes, { activeSkill.actor and activeSkill.actor.weaponData1,
					activeSkill.actor and activeSkill.actor.weaponData2 })) or nil,
			-- (MECHB98) it's used from the OTHER weapon set (the game swaps to it on use): its group is bound to the set the
			-- main skill isn't on, or the weapon it needs only the other set holds
			swapSet = (activeSkill.socketGroup and activeSkill.socketGroup.usingSkillSet
				and activeSkill.socketGroup.usingSkillSet ~= mainSet
				or effect.weaponTypes and not meetsWeapon(effect.weaponTypes, setWeapons[mainSet] or { })
				and meetsWeapon(effect.weaponTypes, setWeapons[mainSet == 1 and 2 or 1] or { })) and true or nil,
		}
		-- (MECHB13, models.ward_plan) it costs Runic Ward: a Ward cost at its level, or a modifier that adds one (PoB's
		-- WardCostBase / WardCost / WardCostNoMult / WardCostAsPercentOf{Life,Mana}Cost, CalcOffence's costs); the cost
		-- itself, after multipliers, comes from useRates
		do
			local ok, ward = pcall(function()
				local level = activeSkill.activeEffect.grantedEffectLevel
				if level and level.cost and (level.cost.Ward or 0) > 0 then
					return true
				end
				local list, cfg = activeSkill.skillModList, activeSkill.skillCfg
				return list:Sum("BASE", cfg, "WardCostBase", "WardCost", "WardCostNoMult", "WardCostAsPercentOfLifeCost",
					"WardCostAsPercentOfManaCost") > 0
			end)
			skills[#skills].wardCost = ok and ward or nil
		end
		-- (MECHC12, recovery.remnant_income) a Remnant skill's Life / Mana per Remnant collected, as PoB's CalcOffence
		-- 1660-1685 builds LifeGainPerRemnant / ManaGainPerRemnant (only for the main skill there): base x RemnantEffect
		if types[SkillType.GeneratesRemnants] then
			local ok, gain = pcall(function()
				local list, cfg = activeSkill.skillModList, activeSkill.skillCfg
				local effectMod = calcLib.mod(list, cfg, "RemnantEffect")
				local life = list:Sum("BASE", cfg, "LifeGainPerRemnant")
				local mana = list:Sum("BASE", cfg, "ManaGainPerRemnant")
				-- (MECHC26, H1-9) Into the Breach's Red / Blue Flames of Chayula: % of maximum Life / Mana Leeched on
				-- collection, as CalcOffence 1700-1718 builds BreachFlameLifeLeech / ManaLeech (floor(base x effect))
				local flameLife = list:Sum("BASE", cfg, "BreachFlameLifeLeech")
				local flameMana = list:Sum("BASE", cfg, "BreachFlameManaLeech")
				if life <= 0 and mana <= 0 and flameLife <= 0 and flameMana <= 0 then
					return nil
				end
				return { Life = life > 0 and jsonNumber(math.floor(life * effectMod)) or nil,
					Mana = mana > 0 and jsonNumber(math.floor(mana * effectMod)) or nil,
					FlameLife = flameLife > 0 and jsonNumber(math.floor(flameLife * effectMod)) or nil,
					FlameMana = flameMana > 0 and jsonNumber(math.floor(flameMana * effectMod)) or nil }
			end)
			skills[#skills].remnantGain = ok and gain or nil
		end
		do
			local ok, early = pcall(earlyHazard, activeSkill)
			skills[#skills].earlyHazard = ok and early or nil
		end
		do
			-- the label of the stat set PoB calculates for it (MECHB7, for COVE8: models.Skill.stat_set; Long Fuse's
			-- detonating sets, Poison Spores). Current PoB wraps it: activeEffect.statSet = { statSet, index, ... }
			local ok, label = pcall(function()
				local set = activeSkill.activeEffect.statSet
				local inner = set and (set.statSet or set)
				if inner and inner.label then
					return inner.label
				end
				local sets = effect.statSets or { }
				return set and set.index and sets[set.index] and sets[set.index].label or nil
			end)
			skills[#skills].statSet = ok and label or nil
		end
		do
			local ok, final = pcall(energyFinal, activeSkill)
			skills[#skills].energyFinal = ok and final or nil
		end
		-- "+N seconds to Total Cast / Attack Time" (total_cast_time_+_ms, PoB's TotalCastTime: Comet, Lightning Conduit,
		-- Crushing Earth, Skyfall ...): the game's Energy definition counts it double in Energy costs (models.energy_cost)
		do
			local ok, added = pcall(function()
				local list, cfg = activeSkill.skillModList, activeSkill.skillCfg
				return list:Sum("BASE", cfg, "TotalCastTime") + list:Sum("BASE", cfg, "TotalAttackTime")
			end)
			skills[#skills].totalTimeAdded = ok and added ~= 0 and added or nil
			-- (R10 MECHBB1; 1.0.0 line 852: Total Attack Time becomes Added Attack Time, which scales with attack speed)
			-- the attack part alone, without the tool's own assumption lines (models.added_attack_time_1_0 corrects it),
			-- and the speed multiplier PoB divides the base time by (CalcOffence 2980: round((1 + inc / 100) x more, 2))
			local okA, attackAdded, speedMult = pcall(function()
				local list, cfg = activeSkill.skillModList, activeSkill.skillCfg
				local total = 0
				for _, entry in ipairs(list:Tabulate("BASE", cfg, "TotalAttackTime")) do
					if not tostring(entry.mod.source or ""):match("^Assumption:") then
						total = total + entry.value
					end
				end
				return total, calcLib.mod(list, cfg, "Speed")
			end)
			skills[#skills].attackTimeAdded = okA and attackAdded ~= 0 and jsonNumber(attackAdded) or nil
			-- (R10 MECHBB2, 1.0.0 lines 852 / 949 ff. and A67-25) the speed multiplier for every skill: the Mace skills'
			-- new Added Attack Time (no Total Attack Time in 0.5's data) and an item's Added Cast Time divide by it too
			skills[#skills].speedMult = okA and jsonNumber(math.floor(speedMult * 100 + 0.5) / 100) or nil
			-- (R10 MECHBB2, 1.0.0 lines 951 / 956 / 965 / 967 / 1030: "an Attack Speed of 100% of Base (previously N%)")
			-- the data's own attack speed multiplier (CalcOffence 2874: the weapon's rate x (1 + it / 100)) and own base
			-- attack time in ms (CalcOffence 2579; Embrace the Fall, line 466): models.added_attack_time_1_0's 0.5 tells
			-- (MECHBB4; TRAIN171's A65-92, probe POE2T16447: Sunder's DPS flipped on alternate settles) from the granted
			-- effect's LEVEL data (CalcActiveSkill 830-843 copies it into skillData), never skillData itself: the tool's
			-- own SkillData attackSpeedMultiplier 0 lands there, so the next settle read 0, dropped the tool's mods,
			-- and the one after read the data's -60 again
			local levelData = activeSkill.activeEffect and activeSkill.activeEffect.grantedEffectLevel
			skills[#skills].attackSpeedMultiplier = levelData and levelData.attackSpeedMultiplier
				or (not levelData and activeSkill.skillData and activeSkill.skillData.attackSpeedMultiplier) or nil
			skills[#skills].baseAttackTime = levelData and levelData.attackTime
				or (not levelData and activeSkill.skillData and activeSkill.skillData.attackTime) or nil
			-- (MECHBB4; TRAIN171's Eye of Winter item, the manager 06:15) the skill's ProjectileCount MORE product
			-- (CalcOffence 1299-1301: ProjectileCount = its BASE sum x this; PoB has no "increased" for it):
			-- models.eye_shard_rate takes 1.0's 10 fewer base shards x it
			local okP, projMore = pcall(function()
				return activeSkill.skillModList:More(activeSkill.skillCfg, "ProjectileCount")
			end)
			skills[#skills].projectileMore = okP and projMore and projMore ~= 1 and jsonNumber(projMore) or nil
		end
		-- (GEM15) "Modifiers to cast speed also affect this skill's cost" (cast_speed_modifiers_apply_to_over_time_cost,
		-- PoB "Display Only": Bonestorm, Flameblast, Volcano): the skill's raw per-minute costs from its level data (never
		-- the override models.over_time_cost_model sets, so every pass reads the same) and its cast speed multiplier as
		-- CalcOffence 1293 builds it (calcLib.mod Speed); PoB keeps the per-minute cost fixed
		do
			local ok, info = pcall(function()
				local cost = activeSkill.activeEffect.grantedEffectLevel.cost or { }
				local perMinute
				for resource, value in pairs(cost) do
					if resource:match("PerMinute$") then
						perMinute = perMinute or setmetatable({ }, { __jsontype = "object" })
						perMinute[resource] = value
					end
				end
				if not perMinute then
					return nil
				end
				for _, set in ipairs(effect.statSets or { }) do
					for _, stat in ipairs(set.stats or { }) do
						if stat == "cast_speed_modifiers_apply_to_over_time_cost" then
							return { perMinute = perMinute, castSpeed = jsonNumber(
								calcLib.mod(activeSkill.skillModList, activeSkill.skillCfg, "Speed")) }
						end
					end
				end
			end)
			skills[#skills].overTimeCost = ok and info or nil
		end
		-- A totem-summoning skill's Totem Limit (models.totem_count_model, MECHB8): PoB reports ActiveTotemLimit only for the
		-- skill it calculates, and the damaging part beside it (Shockwave Slam, Ballista Bolt, Vile Effusion) has none.
		-- Both reads leave out the one-totem correction (source "Assumption:OneTotem", models.TOTEM_ONE_TAG), so the model
		-- reads the same limit on every pass, its own line or not (MECHB11, AUDIT24 A24-3)
		local function totemLimitBase(list, cfg)
			local total = 0
			for _, entry in ipairs(list:Tabulate("BASE", cfg, "ActiveTotemLimit", "ActiveBallistaLimit")) do
				if entry.mod.source ~= "Assumption:OneTotem" then
					total = total + entry.value
				end
			end
			return total
		end
		if types[SkillType.SummonsTotem] then
			-- (MECHB34) the skill's own base Totem Limit read from its data: base_number_of_totems_allowed in ANY of its
			-- stat sets (constant or at its level) plus its quality line. PoB's skillModList holds only the calculated
			-- set's stats, so Shockwave Totem calculated on its slam set read 0 bare and 1 with a "+1 Totems" line (probe
			-- POE2T3242); the game's limit is its Totem set's 1 plus the line. The build's lines (every BASE entry not
			-- from the skill itself, the one-totem correction left out) are added to it
			local function ownLimit()
				local effect = activeSkill.activeEffect.grantedEffect
				local level = activeSkill.activeEffect.level or 1
				local best = 0
				for _, set in ipairs(effect.statSets or { }) do
					for _, constant in ipairs(set.constantStats or { }) do
						if constant[1] == "base_number_of_totems_allowed" then
							best = math.max(best, constant[2] or 0)
						end
					end
					local row = set.levels and set.levels[level]
					for i, stat in ipairs(set.stats or { }) do
						if stat == "base_number_of_totems_allowed" and row and row[i] then
							best = math.max(best, row[i])
						end
					end
				end
				local quality = activeSkill.activeEffect.quality or 0
				for _, line in ipairs(effect.qualityStats or { }) do
					if line[1] == "base_number_of_totems_allowed" then
						best = best + math.floor(quality * (line[2] or 0) + 1e-9)
					end
				end
				return best
			end
			local okOwn, own = pcall(ownLimit)
			own = okOwn and own or nil
			-- (GEM41, COV57 row 41) The game flags Shockwave Totem is_melee_attack_totem (GrantedEffectStatSets
			-- ShockwaveTotemPlayer, 26650308; poe2db's hidden stats and its Melee tag), while its own skill types (the
			-- game's and PoB's) hold neither Attack nor Melee, so PoB's "Melee Attack Skills have +N to maximum number of
			-- Summoned Totems" (Ancestral Artifice; the Ulaman mace prefix: SkillType Melee + Attack tags) never reached
			-- its limit. Read as the flag's purpose (MEDIUM-HIGH since RESEARCH59 R59-3: the hidden tag is only on its
			-- summon set): the limit lines are tabulated as for a Melee Attack skill. (GEM42, R59-3, MEDIUM) "Attack
			-- Skills have +N to maximum number of Summoned Totems" (KeywordFlag Attack, not a skill type) probably counts
			-- too: tabulated with the Attack keyword on top, its share reported apart (attackTotemAdded).
			-- models.totem_count_model gives the "without it" rows (meleeAttackTotemAdded, attackTotemAdded)
			local function meleeAttackTotemCfg(cfg)
				for _, set in ipairs(activeSkill.activeEffect.grantedEffect.statSets or { }) do
					for _, stat in ipairs(set.stats or { }) do
						if stat == "is_melee_attack_totem" then
							local wider = copyTable(cfg or { }, true)
							wider.skillTypes = copyTable((cfg and cfg.skillTypes) or { }, true)
							wider.skillTypes[SkillType.Attack] = true
							wider.skillTypes[SkillType.Melee] = true
							local widest = copyTable(wider, true)
							widest.skillTypes = copyTable(wider.skillTypes, true)
							widest.keywordFlags = require("bit").bor(wider.keywordFlags or 0, KeywordFlag.Attack)
							return wider, widest
						end
					end
				end
			end
			local ok, limit = pcall(function()
				local list, cfg = activeSkill.skillModList, activeSkill.skillCfg
				local melee, attack = meleeAttackTotemCfg(cfg)
				if melee then
					local function sum(c)
						local total = 0
						for _, entry in ipairs(list:Tabulate("BASE", c, "ActiveTotemLimit", "ActiveBallistaLimit")) do
							total = total + entry.value
						end
						return total
					end
					local plain, wide, widest = sum(cfg), sum(melee), sum(attack)
					skills[#skills].meleeAttackTotemAdded = wide - plain
					skills[#skills].attackTotemAdded = widest - wide
					cfg = attack
				end
				local override = list:Override(cfg, "ActiveTotemLimit", "ActiveBallistaLimit")
				if override then
					return override
				end
				if not own or own <= 0 then
					return totemLimitBase(list, cfg)
				end
				local id = "Skill:" .. activeSkill.activeEffect.grantedEffect.id
				local added = 0
				for _, entry in ipairs(list:Tabulate("BASE", cfg, "ActiveTotemLimit", "ActiveBallistaLimit")) do
					if entry.mod.source ~= "Assumption:OneTotem" and entry.mod.source ~= id then
						added = added + entry.value
					end
				end
				return own + added
			end)
			skills[#skills].totemLimit = ok and limit or nil
			skills[#skills].totemLimitOwn = own
		end
		-- The count PoB multiplies a totem skill's Ignite / Poison / Bleed stacks by (CalcOffence 5264-5267, skills flagged
		-- totem): the TotemsSummoned override, else the skill's own ActiveTotemLimit (one-totem correction left out)
		do
			local flags = activeSkill.skillFlags or (activeSkill.activeEffect.statSet or { }).skillFlags or { }
			if flags.totem then
				local ok, count = pcall(function()
					local override = env.modDB:Override(nil, "TotemsSummoned")
					return { override = override,
						limit = totemLimitBase(activeSkill.skillModList, activeSkill.skillCfg) }
				end)
				skills[#skills].ailmentTotems = ok and count or nil
			end
		end
		-- (MECHR1) PoB's UNCAPPED HazardRearmChance sum for a skill that creates Hazards: CalcOffence 1648 caps it at 100
		-- (DPS MORE x2 at most), but every 1.0 rearm stat is a Surpassing chance (215% = two rearms + 15%), so
		-- mechr1.surpassing_rearm adds the part past 100 (nil: not a Hazard skill, or 100 or less)
		do
			local list, cfg = activeSkill.skillModList, activeSkill.skillCfg
			local ok, raw = pcall(function()
				return list and list:Flag(cfg, "CanCreateHazards") and list:Sum("BASE", cfg, "HazardRearmChance") or 0
			end)
			skills[#skills].hazardRearmRaw = (ok and raw and raw > 100) and raw or nil
			-- (MECHR31: the same sum at any size, for mechr1.stealth_trap_notables' base rearm; nil: not a Hazard skill)
			skills[#skills].hazardRearmSum = (ok and raw and raw > 0) and raw or nil
		end
		-- Every minion skill's minions (models.minion_deaths): how many, how long they last (0: until killed), Persistent
		if activeSkill.minion and activeSkill.minion.minionData then
			local ok, summon = pcall(function()
				local list, cfg = activeSkill.skillModList, activeSkill.skillCfg
				local minionData = activeSkill.minion.minionData
				local base = (activeSkill.skillData.duration or 0) + list:Sum("BASE", cfg, "Duration", "PrimaryDuration")
				local sets = effect.statSets
				local ok2, built = pcall(calcLib.buildSkillInstanceStats, activeSkill.activeEffect, effect,
					sets and sets[1], altGemQuality())
				built = ok2 and built or { }
				return {
					-- (MECHB20, MECHC15's silent 0) as PoB's ActiveMinionLimit, CalcOffence 1420: the override, else the
					-- minion's own limit stat plus ActiveMinionLimit (Skeletal Warriors' count comes from the latter;
					-- read alone, the former gave them 0, and every Sacrifice / minion-death model 0)
					limit = minionData.limit and math.floor(env.modDB:Override(nil, minionData.limit)
						or (calcLib.val(list, minionData.limit, cfg) + calcLib.val(list, "ActiveMinionLimit", cfg))) or nil,
					-- PoE2's persistent minion gems carry no limit stat (Skeletal Warrior: probe POE2T1072 gave 0); their
					-- own count is skill_desired_initial_amount (2 on Skeletal Warrior), which PoB doesn't map
					-- (SkillStatMap has only first_X_minions_have_0_base_spirit_reservation -> MinionFreeSpiritCount)
					desired = built["skill_desired_initial_amount"] or built["skill_desired_amount_override"] or nil,
					-- (MECHR61) the skills whose number the game fixes (Infernal Hound, the djinns, Mist Raven ...: R76-8)
					fixed = built["skill_desired_amount_override"] or nil,
					duration = base * calcLib.mod(list, cfg, "Duration", "PrimaryDuration"),
					persistent = types[SkillType.Persistent] and true or false,
					undead = types[SkillType.CreatesUndeadMinion] and true or false,
					-- (models.fallen_skeletons, MECH-B, MECHB20: Death Storm strikes fallen Skeletons)
					skeleton = types[SkillType.CreatesSkeletonMinion] and true or false,
					-- (models.minion_deaths, MECH-B) revival: PoB's MinionRevivalSpeed modifier (Sacrifice's 40% slower,
					-- "Minions Revive N% faster") and the skill's own base resummon time (minion_base_resummon_time_ms)
					reviveSpeed = list:Flag(cfg, "RevivingMinion") and calcLib.mod(list, cfg, "MinionRevivalSpeed") or nil,
					reviveBase = list:Flag(cfg, "RevivingMinion") and list:Override(cfg, "BaseReviveTime") or nil,
					-- (MECHB65, models.infernal_legion_ignited) where the minion stands: its monster's attackRange (10 a
					-- metre) and its counted skill's Melee flag as PoB resolved it by the minion's weapon (nil: not built)
					range = type(minionData.attackRange) == "number" and minionData.attackRange or nil,
					-- (MECHB68, models.command_every) the Commands' chosen presses a second, the tool's own OVERRIDE
					-- (models.COMMAND_PRESS, set by Assumptions.choose_demise: Explosive Demise's rate by the build's DPS),
					-- so every reader of this list (the conditions, the gem ranking) presses them as the score does
					pressRate = list:Override(cfg, "LedgerCommandPress"),
					melee = (function()
						local m = activeSkill.minion.mainSkill
						local e = m and m.activeEffect
						local f = m and (m.skillFlags or (e and e.statSet and e.statSet.skillFlags))
						if f then return f.melee and true or false end
						return nil
					end)(),
					-- (MECHB74, models.lord_squall_model; R70-4: Elemental Archon is lost at a non-instant Attack and
					-- forbids Non-Elemental Damage with Spells) the minion's counted skill's types: a Spell, and Elemental
					spellTypes = (function()
						local m = activeSkill.minion.mainSkill
						local t = m and m.skillTypes
						if not t then return nil end
						return { spell = t[SkillType.Spell] and true or false,
							elemental = (t[SkillType.Fire] or t[SkillType.Cold] or t[SkillType.Lightning]) and true or false }
					end)(),
				}
			end)
			if ok then
				if (summon.limit or 0) <= 0 and (summon.desired or 0) > 0 then
					summon.limit, summon.limitFrom = summon.desired, "desired"
				elseif (summon.limit or 0) <= 0 and summon.persistent then
					-- (AUDIT29 A29-2) the Reavers, Brutes, Snipers, Clerics, Arsonists, Frost and Storm Mages carry no
					-- count stat in the game files or PoB: one each, the least a summon can mean (UNVERIFIED: poe2db
					-- gives no count either; an undercount if a gem summons more)
					summon.limit, summon.limitFrom = 1, "default"
				end
				-- (MECHR61 row 4, A67-529) the gem's own count (bridge.gemCounts reads it so): a Persistent minion has no
				-- Limit, the player sets the count with Spirit (RESEARCH77 R76-8), so a pasted gem at 8 is 8 minions, not the
				-- 2 a fresh gem summons (POE2T36858: PoB multiplies the entry by 8, minion_counts by 2 again, and the
				-- deaths were read over 2). A skill the game fixes the number of keeps it, whatever was pasted
				local src = activeSkill.activeEffect and activeSkill.activeEffect.srcInstance
				local group = activeSkill.socketGroup
				summon.gemCount = tonumber(group and (group.groupCount or (src and src.count)) or 1) or 1
				if summon.persistent and not summon.fixed and summon.gemCount > (summon.limit or 0) then
					summon.limit, summon.limitFrom = summon.gemCount, "count"
				end
				skills[#skills].summon = summon
			end
		end
		if wantStats[effect.name] then
			-- (R10 MODEL21) your minion modifiers on a Physical area spell hit the skill's own minion casts (Bone
			-- Offering's spike: its explosion, models.bone_offering_explosion_model's row): the skill's MinionModifier
			-- lines (yours and its supports', as the Wardbound block below) in a fresh list, calcLib.mod of Damage and
			-- PhysicalDamage (INC and MORE). PoB has no minion for the spike, so nothing else reads them.
			local ok, more = pcall(function()
				local list, cfg = activeSkill.skillModList, activeSkill.skillCfg
				local minionMods = new("ModList")
				for _, value in ipairs(list:List(cfg, "MinionModifier")) do
					minionMods:AddMod(value.mod)
				end
				return calcLib.mod(minionMods, { flags = bit.bor(ModFlag.Spell, ModFlag.Hit, ModFlag.Area),
					keywordFlags = bit.bor(KeywordFlag.Spell, KeywordFlag.Hit, KeywordFlag.Physical) },
					"Damage", "PhysicalDamage")
			end)
			skills[#skills].minionHitMore = ok and type(more) == "number" and more or nil
		end
		if wantStats[effect.name] and effect.statSets and effect.statSets[1] then
			-- every stat set's stats (the first set's value wins where two share a stat); ledger
			-- gem_stat entries read stats of any set
			local stats = setmetatable({ }, { __jsontype = "object" })
			for _, set in ipairs(effect.statSets) do
				local ok, built = pcall(calcLib.buildSkillInstanceStats, activeSkill.activeEffect, effect, set, altGemQuality())
				for stat, value in pairs(ok and built or { }) do
					if type(value) == "number" and stats[stat] == nil then
						stats[stat] = value
					end
				end
			end
			skills[#skills].levelStats = bridge.addRenamed10(stats)  -- (PBEXPORT5, A80-45: 0.5 ids read their 1.0 rename)
		end
		if wantStats[effect.name] and args and type(args.setStats) == "table" and effect.statSets and effect.statSets[1] then
			-- (PBEXPORT7, the manager 14 Dec 03:39) each stat set's value of the asked stats (args.setStats = { ids }),
			-- and which set the skill uses now (its instance's statSet, else the first): a reader that must know a
			-- stat PER SET (cannot_break_armour on Leap Slam / Sunder / High Velocity Rounds) rather than levelStats' merge
			local instance = activeSkill.activeEffect.srcInstance
			local chosen = instance and instance.statSet and instance.statSet[effect.id] or 1
			local rows = { }
			for k, set in ipairs(effect.statSets) do
				local ok, built = pcall(calcLib.buildSkillInstanceStats, activeSkill.activeEffect, effect, set, altGemQuality())
				local got = setmetatable({ }, { __jsontype = "object" })
				for _, stat in ipairs(args.setStats) do
					local value = ok and built and built[stat]
					if type(value) == "number" then
						got[stat] = value
					end
				end
				rows[#rows + 1] = { index = k, label = set.label or "", chosen = (k == chosen), stats = got }
			end
			skills[#skills].setStats = rows
		end
		if args and args.supportStats then
			-- the named stats of the supports on this skill, summed (conditions.armour_broken_uptime: Armour Break supports)
			local stats = setmetatable({ }, { __jsontype = "object" })
			for _, support in ipairs(activeSkill.effectList or { }) do
				local granted = support.grantedEffect
				if granted and granted.support and granted.statSets and granted.statSets[1] then
					local ok, built = pcall(calcLib.buildSkillInstanceStats, support, granted, granted.statSets[1],
						altGemQuality())
					for _, stat in ipairs(args.supportStats) do
						local value = ok and built and built[stat]
						if value == nil and ok and built then
							value = bridge.statRenamed10(built, stat)  -- (PBEXPORT5, A80-45: its 1.0 rename over the overlay)
						end
						if type(value) == "number" then
							stats[stat] = (stats[stat] or 0) + value
						end
					end
				end
			end
			skills[#skills].supportStats = stats
		end
		-- Support stats MECH-B's models read on every call (MECHB11: models.TOTEM_ONE_STAT, TOTEM_SPLINTER_STAT,
		-- MINION_PACT_STAT; minion_deaths has callers that ask for none): read from the support's own constant stats and
		-- flag stats (a flag reads 1, as CalcTools 183), without building it. Merged into supportStats.
		do
			local found
			for _, support in ipairs(activeSkill.effectList or { }) do
				local granted = support.grantedEffect
				local set = granted and granted.support and granted.statSets and granted.statSets[1]
				if set then
					for _, pair in ipairs(set.constantStats or { }) do
						if modelSupportStats[pair[1]] then
							found = found or { }
							found[pair[1]] = (found[pair[1]] or 0) + (pair[2] or 0)
						end
						-- (PBEXPORT5, A80-45) a 1.0 rename of a stat listed here counts under the listed 0.5 id
						for old, fixed in pairs(bridge.renamedFrom10(pair[1]) or { }) do
							if modelSupportStats[old] then
								local v = pair[2] or 0
								found = found or { }
								found[old] = (found[old] or 0) + (fixed and (v > 0 and fixed or 0) or v)
							end
						end
					end
					for _, name in ipairs(set.stats or { }) do
						if modelSupportStats[name] then
							found = found or { }
							found[name] = (found[name] or 0) + 1
						end
						for old, fixed in pairs(bridge.renamedFrom10(name) or { }) do
							if modelSupportStats[old] then
								found = found or { }
								found[old] = (found[old] or 0) + (fixed or 1)
							end
						end
					end
				end
			end
			if found then
				local stats = skills[#skills].supportStats or setmetatable({ }, { __jsontype = "object" })
				for name, value in pairs(found) do
					if stats[name] == nil then
						stats[name] = value
					end
				end
				skills[#skills].supportStats = stats
			end
		end
		if activeSkill.minion and types[SkillType.Triggered] then
			-- a triggered skill that summons Temporary minions (Wardbound Minions in a meta group): PoB counts one minion
			-- casting nonstop, so what each one lives (models.minion_count) is reported. Only the main skill's minion
			-- gets a full calculation, so its cast speed is the minion modifiers' (the skill's and yours) over its
			-- skill's base cast time.
			local ok, life = pcall(function()
				local list, cfg = activeSkill.skillModList, activeSkill.skillCfg
				local minionMods = new("ModList")
				for _, value in ipairs(list:List(cfg, "MinionModifier")) do
					minionMods:AddMod(value.mod)
				end
				local minionSkill = activeSkill.minion.mainSkill
				local casts
				for _, set in ipairs(effect.statSets or { }) do
					local built = calcLib.buildSkillInstanceStats(activeSkill.activeEffect, effect, set, altGemQuality())
					for stat, value in pairs(built or { }) do
						if stat:match("maximum_number_of_casts$") and type(value) == "number" then
							casts = value
						end
					end
				end
				local base = (activeSkill.skillData.duration or 0) + list:Sum("BASE", cfg, "Duration", "PrimaryDuration")
				return {
					duration = base * calcLib.mod(list, cfg, "Duration", "PrimaryDuration"),
					maxCasts = casts,
					limit = math.floor(calcLib.val(list, activeSkill.minion.minionData.limit, cfg)),
					castTime = minionSkill and minionSkill.activeEffect.grantedEffect.castTime or nil,
					speed = calcLib.mod(minionMods, { flags = ModFlag.Cast }, "Speed"),
				}
			end)
			skills[#skills].minion = ok and life or { failed = true }
		end
	end
	-- the boss's base Armour (PoB's enemy preset), for Armour Break models (Ferocious Roar)
	local enemyArmour = env and env.enemyDB and env.enemyDB:Sum("BASE", nil, "Armour") or 0
	return { skills = skills, enemyArmour = enemyArmour }
end

-- What PoB can't calculate: every passive-tree line and unique-item line its modifier parser
-- doesn't understand (those lines do nothing in PoB's numbers), for the gap ledger
function bridge.auditUnsupported()
	local passives, uniques = { }, { }
	for id, node in pairs(build.spec.tree.nodes) do
		for i, mod in ipairs(node.mods or { }) do
			local line = node.sd and node.sd[i]
			if line and not mod.combined and (mod.extra or not mod.list or #mod.list == 0) then
				passives[#passives + 1] = { id = id, node = node.dn, type = node.type, ascendancy = node.ascendancyName,
					line = line }
			end
		end
	end
	for name, unique in pairs(main.uniqueDB.list) do
		local ok, item = pcall(makeItem, unique.raw)
		if ok and item then
			for _, kind in ipairs({ "implicitModLines", "explicitModLines" }) do
				for _, modLine in ipairs(item[kind] or { }) do
					if modLine.extra or #(modLine.modList or { }) == 0 then
						uniques[#uniques + 1] = { unique = item.title or name, base = item.baseName, line = modLine.line }
					end
				end
			end
		end
	end
	return { passives = passives, uniques = uniques }
end

-- Coverage audit (builder/ledger/coverage.py): what PoB's numbers can see beyond its own gap list.
-- names(list): the modifier names a parsed modifier list produces, with those wrapped inside list
-- modifiers (an enemy's or a minion's modifier) as "Outer>Inner"
local function modNames(list, out)
	out = out or { }
	for _, mod in ipairs(list or { }) do
		if mod.name then
			local name = mod.name
			local inner = type(mod.value) == "table" and mod.value.mod
			if inner and inner.name then
				name = name .. ">" .. inner.name
			end
			out[#out + 1] = name
		end
	end
	return out
end

-- One parsed modifier in full, for the audit's checks of what a parse kept (name, type, value,
-- flags, keyword flags, tags as "Type=var", "!Type=var" when negated; an inner modifier as `i`)
local function modDesc(mod)
	local tags = { }
	-- (COV82, POBA3's finding 6) every numbered key up to table.maxn, not ipairs: a tag list with a gap at the start
	-- (bridge.closeTagGaps) was written as untagged
	for i = 1, table.maxn(mod) do
		local tag = mod[i]
		if type(tag) == "table" then
			local value = tag.var or (tag.varList and table.concat(tag.varList, "|")) or tag.skillType or tag.skillName
				or tag.stat or (tag.statList and table.concat(tag.statList, "|")) or tag.keyword or tag.skillId
			-- (COV35) the actor on a varList too: "while a Rare or Unique Enemy is in your Presence" is an enemy ActorCondition
			-- with varList {NearbyRareOrUniqueEnemy, RareOrUnique}; without the actor the audit read it as the player's own
			-- conditions and called it never set (the boss Configuration sets the enemy's RareOrUnique, ConfigOptions 1980-2099)
			if tag.actor and (tag.var or tag.varList) then
				value = tag.actor .. ":" .. value
			end
			tags[#tags + 1] = (tag.neg and "!" or "") .. tostring(tag.type) .. (value ~= nil and ("=" .. tostring(value)) or "")
		end
	end
	local value, inner = mod.value, nil
	if type(value) == "table" then
		if value.mod then
			inner = modDesc(value.mod)
			value = "mod"
		elseif value.key then
			value = "key:" .. tostring(value.key) .. (type(value.value) == "number" and ("=" .. value.value) or "")
		else
			value = "table"
		end
	end
	return { n = mod.name, t = mod.type, v = value, f = mod.flags, k = mod.keywordFlags, g = tags, i = inner }
end

local function modDescs(list)
	local out = { }
	for _, mod in ipairs(list or { }) do
		if mod.name then
			out[#out + 1] = modDesc(mod)
		end
	end
	return out
end

-- Every item affix, rune / Soul Core / Idol line and jewel mod, through the parser as the item
-- does (ranges at their maximum); every gem's stats against its stat set's stat map (PoB's skills
-- tab marks the same unmapped stats as unsupported); and the modifier names that passives,
-- uniques, affixes and mapped gem stats produce, for the check against what calculations read.
function bridge.auditCoverage()
	local function parse(line)
		local resolved = itemLib.applyRange(line, 1.0)
		local list, extra = modLib.parseMod(resolved)
		local supported = list ~= nil and #list > 0 and not extra
		return supported, modNames(list), extra, modDescs(list)
	end
	local affixes = { }
	-- A mod's lines as PoB reads them on an item: a line it can't parse is joined with the next one when the two parse
	-- together (Item.lua's "Try to combine it with the next line"), so a two-line stat description ("Increases and
	-- Reductions to Mana Regeneration Rate also" / "apply to Energy Shield Recharge Rate") is one line PoB counts, not
	-- two it ignores (COV11; FIX_QUEUE, PLANS1's catalog finding). Not for runes: PoB rebuilds an item's rune lines
	-- from the rune's name (ItemClass:UpdateRunes), and reads neither half of Jiquani's Thesis's boots pair (COV9,
	-- items-two-line.yaml, whose whole-sentence stand-in needs the halves listed as unparsed). Yields line, supported,
	-- names, mods.
	local function modLines(part, join)
		local found, i = { }, 1
		while part[i] do
			local line = part[i]
			local supported, names, _, mods = parse(line)
			if join and not supported and part[i + 1] then
				local joined = line .. " " .. part[i + 1]:gsub("%b{}", ""):gsub(" ?%(%l+%)", "")
				local ok, joinedNames, _, joinedMods = parse(joined)
				if ok then
					line, supported, names, mods = joined, ok, joinedNames, joinedMods
					i = i + 1
				end
			end
			found[#found + 1] = { line = line, supported = supported, names = names, mods = mods }
			i = i + 1
		end
		return found
	end
	for pool, mods in pairs(build.data.itemMods) do
		if pool == "Runes" then
			for name, rune in pairs(mods) do
				for slot, mod in pairs(rune) do
					if type(mod) == "table" then
						for _, part in ipairs({ mod, mod.bonded }) do
							for _, l in ipairs(modLines(part, false)) do
								affixes[#affixes + 1] = { pool = "Runes", id = name, slot = slot, bonded = part == mod.bonded or nil,
									line = l.line, supported = l.supported, names = l.names, rune = mod.type, mods = l.mods }
							end
						end
					end
				end
			end
		else
			for id, mod in pairs(mods) do
				for _, l in ipairs(modLines(mod, true)) do
					affixes[#affixes + 1] = { pool = pool, id = id, type = mod.type, line = l.line, supported = l.supported,
						names = l.names, level = mod.level, tags = mod.modTags, mods = l.mods }
				end
			end
		end
	end
	local gemsOf = { }
	for _, gem in pairs(build.data.gems) do
		for _, effect in ipairs(gem.grantedEffectList or { gem.grantedEffect }) do
			if effect and effect.id then
				gemsOf[effect.id] = gemsOf[effect.id] or { }
				table.insert(gemsOf[effect.id], gem.name)
			end
		end
	end
	local skills = { }
	for id, effect in pairs(build.data.skills) do
		local sets = { }
		for setIndex, set in ipairs(effect.statSets or { }) do
			local stats = { }
			local function check(stat, source)
				if type(stat) ~= "string" or stats[stat] then
					return
				end
				local map = set.statMap[stat]
				local names = { }
				if map then
					for _, modOrGroup in ipairs(map) do
						if modOrGroup.name then
							modNames({ modOrGroup }, names)
						else
							modNames(modOrGroup, names)
						end
					end
				end
				stats[stat] = { source = source, mapped = map ~= nil, names = names }
			end
			for _, stat in ipairs(set.stats or { }) do
				check(stat, "level")
			end
			for _, constant in ipairs(set.constantStats or { }) do
				check(constant[1], "constant")
			end
			for _, quality in ipairs(effect.qualityStats or { }) do
				check(quality[1], "quality")
			end
			local list = { }
			for stat, info in pairs(stats) do
				info.stat = stat
				list[#list + 1] = info
			end
			local flags = { }
			for flag in pairs(set.baseFlags or { }) do
				flags[#flags + 1] = flag
			end
			sets[#sets + 1] = { label = set.label, stats = list, baseFlags = flags }
		end
		skills[#skills + 1] = { id = id, name = effect.name, hidden = effect.hidden or nil, support = effect.support or nil,
			gems = gemsOf[id], sets = sets }
	end
	local passiveNames, uniqueNames = { }, { }
	for id, node in pairs(build.spec.tree.nodes) do
		for i, mod in ipairs(node.mods or { }) do
			local line = node.sd and node.sd[i]
			if line and mod.list and #mod.list > 0 and not mod.extra then
				passiveNames[#passiveNames + 1] = { id = id, node = node.dn, type = node.type, ascendancy = node.ascendancyName,
					line = line, names = modNames(mod.list), mods = modDescs(mod.list) }
			end
		end
	end
	for name, unique in pairs(main.uniqueDB.list) do
		local ok, item = pcall(makeItem, unique.raw)
		if ok and item then
			for _, kind in ipairs({ "implicitModLines", "explicitModLines" }) do
				for _, modLine in ipairs(item[kind] or { }) do
					if not modLine.extra and #(modLine.modList or { }) > 0 then
						uniqueNames[#uniqueNames + 1] = { unique = item.title or name, line = modLine.line,
							names = modNames(modLine.modList), mods = modDescs(modLine.modList) }
					end
				end
			end
		end
	end
	-- Timeless jewels' passives (the tree's legion data: the notables a conquered passive becomes and the lines it gains)
	local legion = { }
	local data = build.spec.tree.legion or { }
	for _, kind in ipairs({ "nodes", "additions" }) do
		for _, node in ipairs(data[kind] or { }) do
			for _, line in ipairs(node.sd or { }) do
				local supported, names, _, mods = parse(line)
				legion[#legion + 1] = { kind = kind, id = node.id, node = node.dn, line = line, supported = supported, names = names,
					mods = mods, keystone = node.ks or nil, notable = node["not"] or nil }
			end
		end
	end
	-- Modifiers every skill carries in its data regardless of stats (baseMods): conditions and flags they set
	for _, skill in ipairs(skills) do
		local effect = build.data.skills[skill.id]
		local base = { }
		for _, part in ipairs(tableConcat({ effect }, effect.statSets or { })) do
			for _, mod in ipairs(part.baseMods or { }) do
				if mod.name then
					base[#base + 1] = modDesc(mod)
				else
					for _, inner in ipairs(mod) do
						base[#base + 1] = modDesc(inner)
					end
				end
			end
		end
		skill.baseMods = base
	end
	return { affixes = affixes, skills = skills, passives = passiveNames, uniques = uniqueNames, legion = legion }
end

-- Audit item (e): every active skill gem alone on a plain level-90 character (no gear, no passives), its
-- damage as PoB calculates it; the skills that calculate 0 there are listed by the coverage audit
function bridge.auditSkills(args)
	bridge.newBuild()
	bridge.setLevel({ level = 90 })
	local fields = args.fields or { "CombinedDPS", "TotalDPS", "TotalDotDPS", "FullDPS", "AverageDamage" }
	local out, index = { }, nil
	-- (COV32; COV31's finding) every active skill id once, not one gem per name: since PERF24 a by-name "Lightning Bolt"
	-- is Choir of the Storm's triggered bolt, so the castable one, the one-handed Mace Strike and the off-hand Spear Stab
	-- were never swept on their own. Each row carries its skillId (the gem's grantedEffectId). args.only (names) limits
	-- the sweep (tests)
	local only
	for _, name in ipairs(args.only or { }) do
		only = only or { }
		only[name] = true
	end
	local sweep = { }
	for _, entry in ipairs(gemsInOrder()) do
		local effect = entry.gem.grantedEffect
		local id = entry.gem.grantedEffectId
		if effect and not effect.support and id and not sweep[id] and (not only or only[entry.gem.name]) then
			sweep[id] = true
			sweep[#sweep + 1] = { name = entry.gem.name, skillId = id, effect = effect }
		end
	end
	table.sort(sweep, function(a, b)
		if a.name ~= b.name then
			return a.name < b.name
		end
		return a.skillId < b.skillId
	end)
	-- an attack gets a plain weapon of the first kind it allows (Normal rarity, the highest base of that kind)
	local weaponFor = { }
	for baseName, base in pairs(build.data.itemBases) do
		if base.type and base.weapon and not base.hidden then
			local best = weaponFor[base.type]
			if not best or (base.req and base.req.level or 0) > (best.req and best.req.level or 0) then
				weaponFor[base.type] = { name = baseName, req = base.req }
			end
		end
	end
	for _, row in ipairs(sweep) do
		local name, skillId = row.name, row.skillId
		local effect = row.effect
		local kinds = { }
		for kind in pairs(effect.weaponTypes or { }) do
			kinds[#kinds + 1] = kind
		end
		table.sort(kinds)
		local weapon = kinds[1] and weaponFor[kinds[1]]
		pcall(bridge.equip, { slot = "Weapon 1", raw = weapon and ("Rarity: NORMAL\n" .. weapon.name .. "\n" .. weapon.name) or nil })
		if #build.skillsTab.socketGroupList == 0 then
			index = nil  -- (a skill's setup can drop the group: start a new one)
		end
		local ok, result = pcall(bridge.setGroup, { index = index, gems = { { name = name, skillId = skillId, level = 20, quality = 0 } },
			main = true, fields = fields })
		if ok then
			local minion = build.calcsTab.mainOutput and build.calcsTab.mainOutput.Minion
			result.stats.MinionDPS = minion and (minion.CombinedDPS or minion.TotalDPS) or nil
			result.stats.weapon = weapon and weapon.name or nil
			index = 1
			local types = { }
			for skillType in pairs(effect.skillTypes or { }) do
				for typeName, value in pairs(SkillType) do
					if value == skillType then
						types[#types + 1] = typeName
					end
				end
			end
			out[#out + 1] = { name = name, skillId = skillId, stats = result.stats, types = types }
		else
			out[#out + 1] = { name = name, skillId = skillId, error = tostring(result) }
		end
	end
	return { skills = out }
end

-- The coverage audit's parse of any lines (ranges at their maximum), as auditCoverage parses affixes: for the
-- unique lines of variants an item's own parse doesn't select
function bridge.auditLines(args)
	local results = { }
	for i, line in ipairs(args.lines or { }) do
		local list, extra = modLib.parseMod(itemLib.applyRange(line, 1.0))
		results[i] = { line = line, supported = list ~= nil and #list > 0 and not extra, names = modNames(list), mods = modDescs(list) }
	end
	return { results = results }
end

-- Does PoB's modifier parser understand these lines? For checking ledger translations.
function bridge.parseLines(args)
	local results = { }
	for i, line in ipairs(args.lines or { }) do
		local list, extra = modLib.parseMod(line)
		local parsed = { }
		for _, mod in ipairs(list or { }) do
			local tags, varLists = { }, { }
			for _, tag in ipairs(mod) do
				tags[#tags + 1] = tostring(tag.type) .. (tag.var and (":" .. tostring(tag.var)) or "")
					.. (tag.skillType and (":" .. tostring(tag.skillType)) or "")
				if tag.varList then  -- (MECH80: a tag's list of conditions, e.g. the enemy's ailments, L4-3)
					varLists[#varLists + 1] = tostring(tag.type) .. ":" .. table.concat(tag.varList, ",")
				end
			end
			parsed[#parsed + 1] = { name = mod.name, type = mod.type,
				value = type(mod.value) == "table" and (mod.value.mod and mod.value.mod.name or "table") or mod.value,
				flags = mod.flags, keywordFlags = mod.keywordFlags, tags = tags,
				varLists = #varLists > 0 and varLists or nil }  -- (only when a tag has one: exact-match tests compare the rest)
		end
		results[i] = { line = line, supported = list ~= nil and #list > 0 and not extra, mods = list and #list or 0,
			extra = extra, parsed = parsed }
	end
	return { results = results }
end

-- Ledger corrections for passive lines PoB ignores: each node gets the parsed modifiers of its
-- replacement lines added to its own modifier list, so allocations and what-ifs both see them.
-- Applied once per tree per engine (the tree is shared by every build this engine loads).
-- PoB re-parses an allocated ascendancy node's text whenever paths are rebuilt
-- (PassiveTree:ProcessStats gives it a fresh modifier list), so the tree's ProcessStats is wrapped
-- to add the node's ledger modifiers back each time.
-- A correction with `drop` (a tree line PoB parses but counts wrongly: a `pob_wrong` entry, builder/search/
-- passive_models.py wrong_tree_lines) also removes the modifiers PoB parsed from that line, here and after each re-parse.
local correctedTrees = setmetatable({ }, { __mode = "k" })
local function dropLedgerLines(node, modList)
	if not (node.ledgerDrop and node.sd and node.mods and modList) then
		return
	end
	local gone = { }
	for i, text in ipairs(node.sd) do
		if node.ledgerDrop[text] and node.mods[i] and node.mods[i].list then
			for _, mod in ipairs(node.mods[i].list) do
				gone[mod] = true
			end
		end
	end
	for k = #modList, 1, -1 do
		if gone[modList[k]] then
			table.remove(modList, k)
		end
	end
end
function bridge.applyPassiveCorrections(args)
	local tree = build.spec.tree
	local done = correctedTrees[tree]
	if not done then
		done = { }
		correctedTrees[tree] = done
		local processStats = tree.ProcessStats
		rawset(tree, "ProcessStats", function(self, node, startIndex)
			local result = processStats(self, node, startIndex)
			dropLedgerLines(node, node.modList)
			if node.ledgerMods and (startIndex or 1) == 1 then
				for _, mod in ipairs(node.ledgerMods) do
					node.modList:AddMod(mod)
				end
			end
			return result
		end)
	end
	local applied, failed = 0, { }
	for _, correction in ipairs(args.nodes or { }) do
		local key = tostring(correction.id) .. "|" .. correction.entry
		local node = tree.nodes[tonumber(correction.id)]
		if node and not done[key] then
			done[key] = true
			-- The current build may hold its own copy of the node's modifiers (made before this
			-- correction); later builds read or copy the corrected tree node
			local specNode = build.spec.nodes[tonumber(correction.id)]
			local specList = specNode and rawget(specNode, "modList")
			if specList == node.modList then
				specList = nil
			end
			if correction.drop then
				node.ledgerDrop = node.ledgerDrop or { }
				node.ledgerDrop[correction.drop] = true
				dropLedgerLines(node, node.modList)
				dropLedgerLines(node, specList)
			end
			for _, line in ipairs(correction.lines or { }) do
				-- "flag:Name" switches ledger condition Name on; "if:Name <line>" counts only while it's on;
				-- "mult:Name N" adds N to a custom model's input Name (PoB multiplier LedgerName);
				-- "share:Name <line>" counts the line at the share of the fight condition Name holds: its value / 100 x
				-- Multiplier:LedgerShareName, which the assumptions set to the share in whole percent (COV11; e.g. the
				-- boss's share of the fight in the build's Jagged Ground, conditions.jagged_ground). PoB floors a
				-- Multiplier tag's count (ModStore), so the share is carried in percent, not as a fraction.
				local flag = line:match("^flag:(%w+)$")
				local multName, multValue = line:match("^mult:(%w+)%s+(-?[%d%.]+)$")
				local condition, rest = line:match("^if:(%w+)%s+(.+)$")
				local share, shareRest = line:match("^share:(%w+)%s+(.+)$")
				if share then
					rest = shareRest
				end
				local list, extra
				if flag then
					list = { modLib.createMod("Condition:Ledger" .. flag, "FLAG", true) }
				elseif multName then
					list = { modLib.createMod("Multiplier:Ledger" .. multName, "BASE", tonumber(multValue)) }
				else
					list, extra = modLib.parseMod(rest or line)
				end
				if list and not extra then
					for _, parsed in ipairs(list) do
						local copy = copyTable(parsed)
						if condition then
							copy[#copy + 1] = { type = "Condition", var = "Ledger" .. condition }
						elseif share then
							if type(copy.value) == "number" then
								copy.value = copy.value / 100
							elseif type(copy.value) == "table" and type(copy.value.mod) == "table"
									and type(copy.value.mod.value) == "number" then
								copy.value.mod.value = copy.value.mod.value / 100  -- (a LIST of one nested mod: EnemyModifier)
							end
							table.insert(copy, 1, { type = "Multiplier", var = "LedgerShare" .. share })  -- (COV31: first, as installLedgerShare)
						end
						modLib.setSource(copy, "Ledger:" .. correction.entry)
						node.modList:AddMod(copy)
						node.ledgerMods = node.ledgerMods or { }
						node.ledgerMods[#node.ledgerMods + 1] = copy
						if specList then
							specList:AddMod(copy)
						end
					end
					applied = applied + 1
				else
					failed[#failed + 1] = line
				end
			end
			node.ledger = node.ledger or { }
			node.ledger[#node.ledger + 1] = correction.entry
		end
	end
	return { applied = applied, failed = failed }
end

-- (JEWEL2) A hidden Ring 3, or a jewel in its sockets: PoB's calculation ignores both without a "+1 Ring Slot" (CalcSetup's
-- AdditionalRingSlot checks), but no slot flag says so, and the search keeps a free ring there until the passive is taken
-- (Gear.add_ring_slot). The readers below skip them, as PoB does (probe POE2T7947)
local function inHiddenRing(slot)
	if (slot.parentSlot and slot.parentSlot.slotName or slot.slotName) ~= "Ring 3" then
		return false
	end
	local env = build.calcsTab.mainEnv
	return env ~= nil and not env.modDB:Flag(nil, "AdditionalRingSlot")
end

-- The current build's blind spots: lines on its allocated passives and equipped items that PoB
-- doesn't calculate
function bridge.unsupportedInBuild()
	local found = { }
	for id, node in pairs(build.spec.allocNodes) do
		for i, mod in ipairs(node.mods or { }) do
			local line = node.sd and node.sd[i]
			if line and not mod.combined and not node.isAttribute and (mod.extra or not mod.list or #mod.list == 0) then
				found[#found + 1] = { source = "passive: " .. tostring(node.dn), line = line }
			end
		end
	end
	for slotName, slot in pairs(build.itemsTab.slots) do
		local item = slot.selItemId and build.itemsTab.items[slot.selItemId]
		if item and not slot.inactive and not inHiddenRing(slot) then
			for _, kind in ipairs({ "enchantModLines", "runeModLines", "implicitModLines", "explicitModLines" }) do
				for _, modLine in ipairs(item[kind] or { }) do
					local text = tostring(modLine.line or "")
					local standin = modLine.ledgerBonded or text:match("^LedgerBonded:") or text:match("^LedgerShare:")
					if (modLine.extra or #(modLine.modList or { }) == 0) and not standin then
						found[#found + 1] = { source = slotName .. ": " .. tostring(item.title or item.name), line = modLine.line }
					end
				end
			end
		end
	end
	return { lines = found }
end

-- Campaign quest rewards that are a choice (Configuration tab lists), as PoB names them. (GGG6) Each with its area level
-- and whether this character's level has reached it (BRIDGE_QUEST.reached); `fixed`: the rewards that are a checkbox
-- (PoB's defaultState true), the same way, for conditions.choose_quests to untick the unreached ones.
function bridge.questOptions()
	local quests, fixed = { }, { }
	for _, quest in ipairs(data.questRewards) do
		local var = "quest" .. quest.Description .. quest.Area .. quest.Info
		if quest.useConfig ~= false and quest.Options then
			quests[#quests + 1] = {
				var = var,
				label = string.format("%s: %s (%s)", quest.Description, quest.Area, quest.Info),
				info = quest.Info,
				options = quest.Options,
				current = build.configTab.input[var],
				areaLevel = BRIDGE_QUEST.areaLevel(quest),
				reached = BRIDGE_QUEST.reached(BRIDGE_QUEST.areaLevel(quest)),
			}
		elseif quest.useConfig ~= false and quest.Stat then
			local current = build.configTab.input[var]
			fixed[#fixed + 1] = {
				var = var,
				label = string.format("%s: %s (%s)", quest.Description, quest.Area, quest.Info),
				stat = quest.Stat,
				areaLevel = BRIDGE_QUEST.areaLevel(quest),
				reached = BRIDGE_QUEST.reached(BRIDGE_QUEST.areaLevel(quest)),
				ticked = current == true or (current == nil and (build.configTab.defaultState or { })[var] == true),
			}
		end
	end
	-- (GGG5) the fixed endgame Boons this build takes (none under the 0.5 rules): { name, text }
	local boons = { }
	for _, boon in ipairs(BRIDGE_R10.endgameBoons(build.configTab.input)) do
		boons[#boons + 1] = { name = boon.name, text = table.concat(boon.lines, "\n\t") }
	end
	-- (GGG6, the manager 12 Dec 09:56 / 10:44) the rewards listed but not counted under 1.0: PoB's Interlude rewards
	-- (GONE_10) and any NEW_10 book marked `counted = false`: { label, points, why }
	local uncounted = { }
	if rules10_on() then
		for _, quest in ipairs(data.questRewards) do
			local why = quest.questPoints and BRIDGE_QUEST.GONE_10[quest.Info or ""]
			if why then
				uncounted[#uncounted + 1] = { label = string.format("%s: %s (%s)", quest.Description, quest.Area, quest.Info),
					points = quest.questPoints, why = why }
			end
		end
		for _, quest in ipairs(BRIDGE_QUEST.NEW_10) do
			if quest.counted == false then
				uncounted[#uncounted + 1] = { label = string.format("%s: %s (%s)", quest.Description, quest.Area, quest.Info),
					points = quest.questPoints, why = quest.why }
			end
		end
	end
	return { quests = quests, boons = boons, fixed = fixed, uncounted = uncounted, level = build.characterLevel, byLevel = BRIDGE_QUEST.on(),
		endgameLevel = BRIDGE_QUEST.ENDGAME_LEVEL, questPoints = BRIDGE_QUEST.points(),
		ascendancyPoints = BRIDGE_QUEST.ascendancyPoints(), ascendancySets = BRIDGE_QUEST.ASCENDANCY_SETS }
end

-- Text of everything the build draws modifiers from, for evidence checks (does the build have a
-- source of Onslaught, Frenzy Charges, Shock, ...): allocated passives, equipped item lines and
-- the descriptions of enabled gems
function bridge.sourceLines()
	local lines, shares = { }, { }
	local function add(source, text)
		if type(text) == "string" and text ~= "" then
			lines[#lines + 1] = { source = source, text = text }
		end
	end
	local keystones = { }
	for _, node in pairs(build.spec.allocNodes) do
		for _, line in ipairs(node.sd or { }) do
			add("passive:" .. (node.dn or node.id), line)
		end
		if node.type == "Keystone" and node.dn then
			keystones[node.dn] = true
		end
	end
	-- (COV30, AUDIT35 A35-1) a keystone the build has without allocating it: an item's line names it (Flesh Crucible's
	-- variants, "Grants keystone" lines) and PoB adds a Keystone LIST mod, which mergeKeystones (CalcPerform 147-157)
	-- turns into the tree node's own modList, ledger corrections included (applyPassiveCorrections adds them to every
	-- node, allocated or not; keystoneMap holds the same node tables, PassiveTree.lua 252). Its text came from no
	-- allocated node, so the models (models.read_inputs) and the condition resolver never read it: Ritual Cadence from a
	-- Flesh Crucible counted none of its model lines. Given as the keystone's passive lines, as if allocated.
	local env = build.calcsTab and build.calcsTab.mainEnv
	local keystoneMap = build.spec.tree.keystoneMap or { }
	for _, name in ipairs(env and env.modDB and env.modDB:List(nil, "Keystone") or { }) do
		local node = type(name) == "string" and keystoneMap[name]
		if node and node.dn and not keystones[node.dn] then
			keystones[node.dn] = true
			for _, line in ipairs(node.sd or { }) do
				add("passive:" .. node.dn, line)
			end
		end
	end
	-- (COV61; the manager 26 Nov 12:33, SPEED5's Phase 0, an OVERCOUNT) a passive an item or mod GRANTS ("Allocates X":
	-- an Amulet anoint, a unique's or jewel's "Allocates" line, the Essence granted passive, Forbidden Flame / Flesh's
	-- ascendancy node): PoB adds it to env.allocNodes and env.grantedPassives only (CalcSetup's addGrantedPassiveNode,
	-- 1761-1781: the modDB's GrantedPassive list), never to spec.allocNodes, so its lines reached no model and PoB read the
	-- notable raw: Marked for Sickness x1.10 anointed, x1.000 on the tree (mark_model knows the Mark is never applied).
	-- Given as the node's passive lines, as if allocated, from the node data PoB itself merged (a conquered node's too).
	-- Item-granted SOCKETS are already in spec.allocNodes (PassiveSpec:SetGrantedPassiveNodes) and listed above.
	for id in pairs(env and env.grantedPassives or { }) do
		local node = not build.spec.allocNodes[id] and ((env.allocNodes and env.allocNodes[id]) or build.spec.nodes[id])
		if node and not (node.type == "Keystone" and node.dn and keystones[node.dn]) then
			if node.type == "Keystone" and node.dn then
				keystones[node.dn] = true
			end
			for _, line in ipairs(node.sd or { }) do
				add("passive:" .. (node.dn or node.id), line)
			end
		end
	end
	-- (COV44) Necromantic Talisman, "All bonuses from Equipped Amulet apply to your Minions instead of you": PoB moves the
	-- Amulet's mods to the minions when node 39935 is allocated (CalcSetup 1549: env.talismanModList, not the player's
	-- itemModDB; CalcPerform 1101 / 1233), so the Amulet's lines aren't the player's either: before, the models read them
	-- as the player's (probe POE2T3907: Life 1323 with or without a "+50 to maximum Life" Amulet under the Talisman, and
	-- both its lines still listed here). PoB's own test, so the two can't disagree; the minions' side of a line only a
	-- model reads isn't counted (an undercount, said in COV44's report). An item's Talisman (Flesh Crucible) too: the
	-- initEnv wrapper makes PoB move the Amulet then as well (grantedTalismanNode), and `keystones` holds it.
	local talismanNode = build.spec.allocNodes[39935]
	local talisman = (talismanNode and talismanNode.dn == "Necromantic Talisman") or keystones["Necromantic Talisman"]
	for slotName, slot in pairs(build.itemsTab.slots) do
		local item = slot.selItemId and build.itemsTab.items[slot.selItemId]
		-- a flask or charm slot the search switched off (flasks.ACTIVE_UPTIME) gives no lines either (MECHC4; COVD5: before,
		-- The Fall of the Axe's "Grants Onslaught during effect" reached the Onslaught model from a switched-off charm and
		-- counted full-time): PoB applies such an item's mods only while its slot is active
		local flaskOff = (slotName:match("^Flask") or slotName:match("^Charm")) and not slot.active
		local toMinions = talisman and slotName == "Amulet" and item and item.type == "Amulet"
		-- (SEARCH40, from MECHC59's question on POE2T7139) the weapon set the main skill isn't using gives no lines either:
		-- PoB's own calculation skips its items and the jewels in them (CalcSetup 1255: slot.weaponSet ~= env.weaponSet,
		-- env.weaponSet the main group's set; POE2T7513: a "+100 to Strength" swap wand left the Oracle's Str at 258), so
		-- before, a model reading such a line counted it on the build (probe POE2T7507: the Oracle's swap wand's lines listed
		-- on set 1). A group on the other set is calculated in PoB's own weaponSetEnvs; its lines aren't the main skill's
		local offSet = slot.weaponSet and env and env.weaponSet and slot.weaponSet ~= env.weaponSet
		-- (MECHR48, the manager 19 Dec 23:38; THE USER: "I walk into the boss fight with full charges almost every time")
		-- a switched-off slot's effect stays out (its share of the fight is under the 7% switch-on), but its PER-USE lines
		-- still happen on each use: "... on use" (Valako's Roar's "Grants a Frenzy Charge on use") and Beira's "Creates
		-- Ignited Ground ... when used". The readers rate them at the item's own uses (Conditions._item_uses /
		-- _ignited_charms: flasks.uses_per_second, the starting stock and the trigger), never at full time. Before, the
		-- whole slot gave no line, so a charm used ~2 times a fight lost its per-use gain (an UNDERCOUNT).
		-- POE2_OFF_SLOT_USE_LINES=0: the old reading.
		local perUseOnly = flaskOff and os.getenv("POE2_OFF_SLOT_USE_LINES") ~= "0"
		if item and not slot.inactive and not inHiddenRing(slot) and (not flaskOff or perUseOnly) and not toMinions and not offSet then
			for _, kind in ipairs({ "enchantModLines", "runeModLines", "implicitModLines", "explicitModLines" }) do
				for _, modLine in ipairs(item[kind] or { }) do
				-- (COV42; MECHB37 item 2) only the equipped variant's lines: a unique's text holds every variant's lines
				-- ("{variant:1}Repeat +1 time", "{variant:2}... +2 times": Lioneye's Glare) and PoB applies a line only
				-- when Item:CheckModLineVariant passes (Item.lua 1336: the selected variant, alt variants, variant groups
				-- and versions); before, an old variant's line reached the models (probe POE2T3867: both Lioneye lines)
				if not item.CheckModLineVariant or item:CheckModLineVariant(modLine) then
					-- A unique's line can hold its range, "(10-16)% increased ...": the models' and conditions' regexes
					-- read numbers, so give them the rolled line, as PoB's own getRangedModList does (Item.lua 2726-2735;
					-- COVD1: nearly every custom model missed ranged unique lines)
					local text = modLine.line
					-- (COV32) an item `share:` stand-in that replaced its line in place (a unique's or rare's pob_wrong line:
					-- The Lethal Draw, Indigon, the Alloy lines) is listed by name in `shares`, not in `lines`, so a
					-- condition's shown_for still finds it (Assumptions.has_line; before, the line was gone from here and
					-- its share condition never switched on) and no model reads the bare line or a marker as a line
					local shareName = type(text) == "string" and not modLine.ledgerBonded and text:match("^LedgerShare:(%w+)")
					if shareName and not perUseOnly then
						shares[#shares + 1] = "LedgerShare:" .. shareName
					end
					-- a Bonded rune line only while PoB applies it, without its "Bonded: " prefix, so the models and the
					-- condition resolver read it as the line it is (COV13: before, an inactive one reached the resolver's
					-- unanchored patterns, and an active one no anchored model input); a ledger stand-in's text never
					-- (a `share:` line's stand-in, COV17's installLedgerShare, never either: the models read the line it stands for)
					if modLine.ledgerBonded or (type(text) == "string" and (text:match("^LedgerBonded:") or text:match("^LedgerShare:")))
							or (kind == "runeModLines" and not runeLineApplies(item, modLine)) then
						text = nil
					elseif modLine.bonded and type(text) == "string" then
						text = text:gsub("^Bonded:%s*", "")
					end
					if type(text) == "string" and text:find("%((%-?%d+%.?%d*)%-(%-?%d+%.?%d*)%)") then
						text = itemLib.applyRange(text, modLine.range or main.defaultItemAffixQuality or 0.5,
							modLine.valueScalar, modLine.corruptedRange)
					end
					-- (POBA3B, POE2T18215) a radius jewel's "... Passive Skills (in Radius) also grant X" is given below as X
					-- once per allocated node of that type; its own wrapped text was read by unanchored model regexes once
					-- whatever the nodes (the Rage model: "Gain 3 Rage on M..." with no Notable allocated), so it goes
					if type(text) == "string" and (text:match("^%a+ Passive Skills in Radius also grant ")
							or text:match("^[Cc]onquered %a+ Passive Skills also grant ")) then
						text = nil
					end
					if not perUseOnly or (type(text) == "string" and (text:lower():match("on use%s*$")
							or text:lower():match("^creates ignited ground for %d+ seconds when used"))) then
						add("item:" .. slotName, text)
					end
				end
				end
			end
		end
	end
	-- (POBA3B, the manager's grant 10 Dec 02:05; probe POE2T18215; an UNDERCOUNT) a radius jewel's "(Notable|Small)
	-- Passive Skills in Radius also grant X" / "Conquered X Passive Skills also grant Y": PoB gives each ALLOCATED node of
	-- that type in the jewel's radius the inner line (ModParser 7170-7203; CalcSetup 205-222 over rad.nodes), but only the
	-- jewel's own wrapped line reached the models, which no model reads: Rage on Melee Hit, Incision, Daze, Volatility on
	-- Kill, Glory generation, Freeze / Parry Stun Threshold inside a Time-Lost jewel counted 0. Given here as the passive
	-- lines they become, once per allocated node of that type (PoB's own type rule and node list, env.radiusJewelList),
	-- the number scaled as PoB scales the mods (rad.effectScale, CalcSetup 1353).
	do
		local seen = { }
		for _, rad in ipairs(env and env.radiusJewelList or { }) do
			local item = rad.item
			if item and rad.nodeId and not seen[rad.nodeId] then
				seen[rad.nodeId] = true
				for _, kind in ipairs({ "implicitModLines", "explicitModLines" }) do
					for _, modLine in ipairs(item[kind] or { }) do
						local text = type(modLine.line) == "string" and modLine.line or ""
						if text:find("%((%-?%d+%.?%d*)%-(%-?%d+%.?%d*)%)") then
							text = itemLib.applyRange(text, modLine.range or main.defaultItemAffixQuality or 0.5,
								modLine.valueScalar, modLine.corruptedRange)
						end
						local passiveType, inner = text:match("^(%a+) Passive Skills in Radius also grant (.+)$")
						if not passiveType then
							passiveType, inner = text:match("^[Cc]onquered (%a+) Passive Skills also grant (.+)$")
						end
						if passiveType and (not item.CheckModLineVariant or item:CheckModLineVariant(modLine)) then
							local wanted = passiveType:sub(1, 1):upper() .. passiveType:sub(2):lower()
							local scale = type(rad.effectScale) == "number" and rad.effectScale or 1
							if scale ~= 1 then
								inner = inner:gsub("%d*%.?%d+", function(n) return string.format("%.4g", tonumber(n) * scale) end, 1)
							end
							local ids = { }
							for id in pairs(rad.nodes or { }) do
								ids[#ids + 1] = id
							end
							table.sort(ids)
							for _, id in ipairs(ids) do
								local node = env.allocNodes and env.allocNodes[id]
								if node and (node.type == wanted
										or (node.type == "Normal" and not node.isAttribute and wanted == "Small")
										or (node.type == "Normal" and node.isAttribute and wanted == "Attribute" and text:match("^[Cc]onquered"))) then
									add("passive:" .. tostring(node.dn or id) .. " (radius of " .. tostring(item.title or item.name) .. ")", inner)
								end
							end
						end
					end
				end
			end
		end
	end
	-- (MECHD25; MECHBB4's 07:38 finding, POE2T14359 / 14360, an UNDERCOUNT) the Configuration tab's custom modifier lines
	-- (a request's or a pasted build's "Gain 1 Power Charge every second"): PoB applies the lines it parses whole
	-- (ConfigTab:BuildModList 1200-1240: each enabled group's text, else the headless input.customMods), but before, no
	-- model or condition reader saw any of them, so a custom line was never a charge source (a Spell Totem raised no
	-- totem). Given as the build's lines like an item's, parsed or not, as items' lines are (the readers decide what PoB
	-- already handles); a switched-off group gives none, as PoB applies none of it.
	local configTab = build.configTab
	local configSet = configTab and configTab.configSets and configTab.configSets[configTab.activeConfigSetId]
	local customText = { }
	for _, block in ipairs(configSet and configSet.customModsList or { }) do
		if block.enabled ~= false and type(block.text) == "string" and #block.text > 0 then
			customText[#customText + 1] = block.text
		end
	end
	if #customText == 0 and configTab and type(configTab.input and configTab.input.customMods) == "string" then
		customText[1] = configTab.input.customMods
	end
	for _, text in ipairs(customText) do
		for line in text:gmatch("([^\n]*)\n?") do
			add("config:custom", (StripEscapes(line):match("^%s*(.-)%s*$")))
		end
	end
	for index, group in ipairs(build.skillsTab.socketGroupList) do
		if group.enabled ~= false then
			for _, gem in ipairs(group.gemList or { }) do
				local effect = gem.gemData and gem.gemData.grantedEffect or gem.grantedEffect
				if gem.enabled ~= false and effect then
					add("gem:" .. (gem.gemData and gem.gemData.name or effect.name), effect.description)
				end
			end
		end
	end
	-- (COV77, 9 Dec 2026) An expected-mode conquered notable (TIMELESS2's mixed node) carries the draw's lines in its sd,
	-- not its jewel's Historic override notables' (each 1/N of the conquered notables in the radius), so the models
	-- reading those lines' text (Toll of Agony's Thorns, Calloused Marrow, Twice Bled) never saw them. They are listed
	-- apart, each with its share summed over the allocated conquered notables (A/N: the chance the jewel's override
	-- landed on one you took), never in `lines`, so a reader that doesn't apply the share can't count one whole.
	local overrideShares, overrideOrder = { }, { }
	for _, node in pairs(build.spec.allocNodes) do
		local mixedNode = node.timeless == "expected" and node.timelessExpected
		for _, entry in ipairs(mixedNode and mixedNode.overrideLines or { }) do
			for _, text in ipairs(entry.lines or { }) do
				local key = entry.name .. "|" .. text
				if not overrideShares[key] then
					overrideOrder[#overrideOrder + 1] = { source = "historic:" .. entry.name, text = text }
					overrideShares[key] = overrideOrder[#overrideOrder]
				end
				overrideShares[key].share = (overrideShares[key].share or 0) + entry.share
			end
		end
	end
	for _, entry in ipairs(overrideOrder) do
		entry.share = math.min(entry.share, 1)
	end
	-- (R10 UNIQ10) Pragmatism's Wildwood Empowerment: each charm's bonus lines, as the build's own (BRIDGE_R10.wildwood)
	for _, found in ipairs(BRIDGE_R10.wildwoodFound(env) or { }) do
		for _, text in ipairs(found.lines) do
			add("wildwood:" .. found.key, text)
		end
	end
	return { lines = lines, shares = shares, overrides = overrideOrder }
end

-- (POBA2, AUDIT68 A67-59) A skill's "+N to Limit" as PoB holds it (AdditionalCooldownUses: supports' base_limit_+ /
-- support_storm_skill_limit_+, SkillStatMap 2930-2935; the build's "to Limit" lines, ModParser 3411-3413 / 6157-6168)
-- WITHOUT POBA2's correction (source "Assumption:POBA2LimitNotUses", pob_audit2.limit_not_cooldown_uses), which takes
-- those N back off PoB's stored cooldown uses only: a Limit caps active instances, never cooldown uses (RESEARCH103
-- R103-5, HIGH). The Limit readers (instanceLimit, pustuleLimit, gemCounts' limitLines) read this, so the correction
-- reaches StoredUses (CalcOffence 1840) and the tick rounding (425) and leaves the Limit whole.
function bridge.limitAdds(list, cfg)
	if not list then
		return 0
	end
	local total = list:Sum("BASE", cfg, "AdditionalCooldownUses")
	for _, entry in ipairs(list:Tabulate("BASE", cfg, "AdditionalCooldownUses")) do
		if tostring(entry.mod.source or "") == "Assumption:POBA2LimitNotUses" then
			total = total - entry.value
		end
	end
	return total
end

-- Passive points available at the build's level, as PoB counts them (level - 1 plus every
-- campaign quest point; weapon-set points are separate)
-- (SEARCHD5) The skills each pool can't pay, by name, from the committed build's MAIN output (PoB's own lists:
-- Calcs.lua 533-556); stats reports only their count. inner.fit_seed_limits switches a pasted skill the character
-- can't pay for off.
-- (SEARCHD6; MECHB80's 43e23bcc35, POE2T0626: a saved gem count of 10 on Fragments of the Past scored its volcano ten
-- times) A pasted build's gem counts above 1 (PoB multiplies a skill's Full DPS row, and a MultipleReservation skill's
-- reservation, by its gem's count: Calcs.lua calcFullDPS, CalcDefence getActiveSkillCount), each with the build's own
-- limit sources for inner.gem_count_cap: the skill's own instance-limit stats at its gem level ("number_of_..._allowed",
-- "..._base_maximum_number_of_<x>s": Fragments of the Past's base_number_of_ice_volcanos_allowed 1, Spell Totem's
-- base_number_of_totems_allowed 3); PoB's AdditionalCooldownUses for the skill (its supports' base_limit_+, SkillStatMap
-- 2930, and the build's "to Limit" lines, ModParser 3411 / 6157-6158; real cooldown-use stats map there too,
-- base_added_cooldown_count); its totem limit (ActiveTotemLimit / ActiveBallistaLimit, the gem's own stat and the build's)
-- and ActiveMinionLimit ("Temporary Minion Skills have +N to Limit"); whether it summons minions; its group's supports
function bridge.gemCounts()
	local rows = { }
	local env = build.calcsTab.mainEnv
	local indexOf = { }
	for index, group in ipairs(build.skillsTab.socketGroupList) do
		indexOf[group] = index
	end
	local function limitStat(id)
		return type(id) == "string" and (id:match("number_of_[%w_]+_allowed$")
			or (id:match("base_maximum_number_of_[%w_]+s$") and not id:match("hits$") and not id:match("casts$")))
	end
	for _, activeSkill in ipairs(env and env.player and env.player.activeSkillList or { }) do
		local group = activeSkill.socketGroup
		local src = activeSkill.activeEffect and activeSkill.activeEffect.srcInstance
		local count = group and (group.groupCount or (src and src.count)) or 1
		if group and src and (tonumber(count) or 1) > 1 then
			local gemIndex
			for index, gem in ipairs(group.gemList or { }) do
				if gem == src then
					gemIndex = index
				end
			end
			local skillModList, skillCfg = activeSkill.skillModList, activeSkill.skillCfg
			local effect = activeSkill.activeEffect.grantedEffect
			local level = activeSkill.activeEffect.level or src.level or 1
			local own = { }
			for _, statSet in ipairs(effect.statSets or { }) do
				for _, stat in ipairs(statSet.constantStats or { }) do
					if limitStat(stat[1]) then
						own[#own + 1] = { id = stat[1], value = stat[2] }
					end
				end
				local row = statSet.levels and (statSet.levels[level] or statSet.levels[#statSet.levels]) or { }
				for index, id in ipairs(statSet.stats or { }) do
					if limitStat(id) and tonumber(row[index]) then
						own[#own + 1] = { id = id, value = tonumber(row[index]) }
					end
				end
			end
			local supports = { }
			for _, supportEffect in ipairs(activeSkill.effectList or { }) do
				local granted = supportEffect.grantedEffect
				if granted and granted.support then
					supports[#supports + 1] = granted.id
				end
			end
			local sum = function(...)
				return skillModList and skillModList:Sum("BASE", skillCfg, ...) or 0
			end
			rows[#rows + 1] = {
				group = indexOf[group], gem = gemIndex, name = effect.name, skillId = effect.id, level = level,
				count = tonumber(count) or 1, enabled = group.enabled ~= false and src.enabled ~= false,
				limitType = activeSkill.skillTypes and activeSkill.skillTypes[SkillType.Limit] and true or false,
				own = own, supports = supports, limitLines = bridge.limitAdds(skillModList, skillCfg),  -- (POBA2: the Limit, not uses)
				cooldown = activeSkill.skillData and activeSkill.skillData.cooldown or nil,
				totemLimit = skillModList and (skillModList:Override(skillCfg, "ActiveTotemLimit", "ActiveBallistaLimit")
					or sum("ActiveTotemLimit", "ActiveBallistaLimit")) or 0,
				minionLimitLines = sum("ActiveMinionLimit"),
				minion = (activeSkill.minion ~= nil or (activeSkill.skillFlags or ((activeSkill.activeEffect or { }).statSet
					or { }).skillFlags or { }).minion) and true or false,  -- (MECHR54 row 1: the stat set's flags)
			}
		end
	end
	return { rows = rows }
end

-- (SEARCHD6) Set a gem's count (or its group's groupCount, where the group carries one): inner.fit_gem_counts
function bridge.setGemCount(args)
	local group = socketGroup(args.group)
	if group.groupCount ~= nil or group.source then  -- (SEARCHB46: an item's own group: PoB rebuilds its gem each time)
		group.groupCount = args.count
	end
	local gem = group.gemList[args.gem]
	if gem then
		gem.count = args.count
	end
	recalc()
	return { stats = pickStats(build.calcsTab.mainOutput, args.fields) }
end

function bridge.costWarnings()
	local output = build.calcsTab.mainOutput or { }
	local lists = setmetatable({ }, { __jsontype = "object" })
	for key, value in pairs(output) do
		if type(key) == "string" and type(value) == "table" and key:match("WarningList$") then
			lists[key] = value
		end
	end
	return { lists = lists }
end

-- (GGG3) The loaded tree's nodes PoB allocates for no point (isFreeAllocate: pointsOver / CountAllocNodes skip them).
-- 0_5: Smith's Masterwork, Sanguimancy, Sacred Unity; 1_0 (GGG's isFree): those and Master at Arms' 7 Weapon Masteries.
-- Item-granted nodes (isGrantedPassive) are left out: the spec marks them free only while an item grants them.
function bridge.freeNodes()
	local ids = { }
	for id, node in pairs(build.spec.tree.nodes) do
		if node.isFreeAllocate and not node.isGrantedPassive then
			ids[#ids + 1] = id
		end
	end
	table.sort(ids)
	return { ids = ids }
end

function bridge.pointBudget()
	local questPoints = BRIDGE_QUEST.points()  -- (GGG6: by the character's level)
	local used, ascUsed = countAllocated()
	-- (SEARCHD5) plus the points the build's own lines grant ("Grants 1 Passive Skill Point": the tree's Passive Point
	-- nodes; PoB's output.ExtraPoints, which pointsOver already credits): example build 19 holds one and read 2 over here
	-- against pointsOver's 1, so setup_seed trimmed 3 passives (POE2T6131)
	local output = build.calcsTab and build.calcsTab.mainOutput
	local granted = output and output.ExtraPoints or 0
	return {
		passives = math.max(build.characterLevel - 1, 0) + questPoints + extraPassivePoints + granted, ascendancy = BRIDGE_QUEST.ascendancyPoints(),
		used = used, ascendancyUsed = ascUsed, questPoints = questPoints,
	}
end

-- (SEARCH38) The passive points beyond level and quests for the build being searched
function bridge.setExtraPoints(args)
	local points = args.points or 0
	local weaponSet = args.weaponSetPoints or 0
	if points ~= extraPassivePoints or weaponSet ~= extraWeaponSetPoints then
		extraPassivePoints, extraWeaponSetPoints = points, weaponSet
		recalc()
	end
	return { points = extraPassivePoints, weaponSetPoints = extraWeaponSetPoints }
end

-- Commit an attribute choice (1 Strength, 2 Dexterity, 3 Intelligence, 4-6 Traveller's Wisdom's
-- Damage, defences or Cost Efficiency) on allocated nodes
function bridge.setAttributes(args)
	local spec = build.spec
	local traveller = { }
	for id, attribute in pairs(args.choices or { }) do
		local node = nodeById(id)
		if node.alloc and node.isAttribute then
			if TRAVELLER[attribute] then
				traveller[node.id] = attribute
			else
				spec:SwitchAttributeNode(node.id, attribute)
			end
		end
	end
	applyTravellerChoices(traveller)
	recalc()
	return { stats = pickStats(build.calcsTab.mainOutput, args.fields) }
end

-- Allocated attribute nodes and the attribute each one has chosen (1 Str, 2 Dex, 3 Int, 4-6
-- Traveller's Wisdom choices)
function bridge.attributeNodes()
	local nodes = { }
	for id, node in pairs(build.spec.allocNodes) do
		if node.isAttribute then
			local chosen = 0
			local override = build.spec.hashOverrides[id]
			local stats = table.concat((override or node).sd or { }, " ")
			if override and override.travellerChoice then
				chosen = override.travellerChoice
			elseif stats:find("Strength") then
				chosen = 1
			elseif stats:find("Dexterity") then
				chosen = 2
			elseif stats:find("Intelligence") then
				chosen = 3
			end
			nodes[#nodes + 1] = { id = id, attribute = chosen }
		end
	end
	table.sort(nodes, function(a, b) return a.id < b.id end)
	return { nodes = nodes }
end

-- Every numeric stat in the main output, flattened one level (e.g. "MainHand.Accuracy"), for
-- comparing PoB versions or explaining a change
function bridge.outputAll()
	local flat = { }
	local function add(prefix, tbl, depth)
		for key, value in pairs(tbl) do
			if type(key) == "string" then
				if type(value) == "number" then
					flat[prefix .. key] = jsonNumber(value)
				elseif type(value) == "table" and depth < 1 and (key == "MainHand" or key == "OffHand" or key == "Minion") then
					add(prefix .. key .. ".", value, depth + 1)
				end
			end
		end
	end
	add("", build.calcsTab.mainOutput, 0)
	return flat
end

-- How PoB read each modifier line on the equipped items: lines it can't calculate are the
-- first place to look when numbers look wrong
function bridge.itemMods()
	local slots = { }
	for name, slot in pairs(build.itemsTab.slots) do
		local item = slot.selItemId and build.itemsTab.items[slot.selItemId]
		if item then
			local lines = { }
			for _, kind in ipairs({ "enchantModLines", "runeModLines", "implicitModLines", "explicitModLines" }) do
				for _, modLine in ipairs(item[kind] or { }) do
					lines[#lines + 1] = {
						kind = kind:gsub("ModLines", ""),
						line = modLine.line,
						supported = not modLine.extra and #(modLine.modList or { }) > 0,
						mods = #(modLine.modList or { }),
					}
				end
			end
			slots[name] = { name = item.name, base = item.baseName, lines = lines }
		end
	end
	return slots
end

-- Game data export ---------------------------------------------------------------------------

-- Convert a PoB data table to plain JSON-able values: consecutive integer keys become arrays,
-- anything else an object with string keys. Functions, userdata and cycles are dropped.
local function plain(value, depth, seen)
	local kind = type(value)
	if kind == "number" then
		return jsonNumber(value)
	elseif kind == "string" or kind == "boolean" then
		return value
	elseif kind ~= "table" or depth <= 0 then
		return nil
	end
	seen = seen or { }
	if seen[value] then
		return nil
	end
	seen[value] = true
	local count, maxIndex = 0, 0
	for key in pairs(value) do
		count = count + 1
		if type(key) == "number" and key >= 1 and key % 1 == 0 then
			maxIndex = math.max(maxIndex, key)
		end
	end
	local result = { }
	if count > 0 and maxIndex == count then
		for i = 1, count do
			result[i] = plain(value[i], depth - 1, seen)
		end
	else
		for key, item in pairs(value) do
			if type(key) == "string" or type(key) == "number" then
				result[tostring(key)] = plain(item, depth - 1, seen)
			end
		end
	end
	seen[value] = nil
	return result
end

local skillTypeNames
local function skillTypeList(types)
	if not skillTypeNames then
		skillTypeNames = { }
		-- (PBEXPORT2, BRIDGE_POB_DATA_10) the 1.0 overlay's Global.lua gives a renamed type its new name at PoB's value
		-- (Hit = Damage's, ShieldSkill = RequiresShield's) and lists it in SkillTypeAlias: one value, two names. Our
		-- readers use PoB's names, so the alias never takes the value's name (pairs' order would pick either).
		local alias = BRIDGE_POB_DATA_10 and rawget(_G, "SkillTypeAlias") or { }
		for name, id in pairs(SkillType) do
			if not alias[name] then
				skillTypeNames[id] = name
			end
		end
	end
	local list = { }
	for id, enabled in pairs(types or { }) do
		if enabled and skillTypeNames[id] then
			list[#list + 1] = skillTypeNames[id]
		end
	end
	table.sort(list)
	return list
end

local function keyList(set)
	local list = { }
	for key, enabled in pairs(set or { }) do
		if enabled then
			list[#list + 1] = tostring(key)
		end
	end
	table.sort(list)
	return list
end

local dumpers = { }

function dumpers.gems()
	local gems = { }
	for _, entry in ipairs(gemsInOrder()) do  -- (PERF24) the same order from every PoB process
		local id, gem = entry.id, entry.gem
		local effect = gem.grantedEffect or { }
		-- (PBEXPORT11) the dual-sword Parry gem (engine/data10_patch.lua 4b) stays out: a weapon pair's default skill,
		-- never offered, and a second "Parry" would shadow the buckler's in the tool's by-name tables
		if not gem.weaponParry10Gem then
		gems[#gems + 1] = {
			id = id, name = gem.name, baseTypeName = gem.baseTypeName, tier = gem.Tier,
			gemType = gem.gemType, tags = keyList(gem.tags), tagString = gem.tagString,
			support = effect.support and true or false, skillTypes = skillTypeList(effect.skillTypes),
			reqStr = gem.reqStr, reqDex = gem.reqDex, reqInt = gem.reqInt,
			naturalMaxLevel = gem.naturalMaxLevel, grantedEffectId = gem.grantedEffectId,
			description = effect.description,
			-- Socketable by the player unless granted by an item or the tree; legacy gems are gone
			fromItem = effect.fromItem and true or nil, fromTree = effect.fromTree and true or nil,
			legacy = effect.legacy and true or nil, lineage = effect.isLineage and true or nil,
			families = effect.gemFamily and plain(effect.gemFamily, 2) or nil,
			weaponTypes = effect.weaponTypes and keyList(effect.weaponTypes) or nil,
			levelRequirement = effect.levels and effect.levels[1] and effect.levels[1].levelRequirement or nil,
		}
		end
	end
	return { gems = gems }
end

function dumpers.tree()
	local tree = build.spec.tree
	local nodes = { }
	for id, node in pairs(tree.nodes) do
		local linked = { }
		for _, otherId in ipairs(node.linkedId or { }) do
			linked[#linked + 1] = otherId
		end
		table.sort(linked)
		-- Nodes near a class's start that become another passive for some classes (PoB swaps them
		-- in PassiveSpec when that class is the build's): the version each such class gets
		local variants
		if node.isSwitchable and node.options then
			for className, option in pairs(node.options) do
				-- (MECH141, JEWEL17's find) an ascendancy's own options too (Abyssal Lich's 13): PoB's PassiveSpec
				-- (1518-1522) takes the class's option first, then the ascendancy's
				if tree.classNameMap[className] or (tree.ascendNameMap and tree.ascendNameMap[className]) then
					variants = variants or { }
					variants[className] = { id = option.id, name = option.name, stats = plain(option.stats, 2), icon = option.icon }
				end
			end
		end
		-- How the page draws the node: its icon, its frame (by state) and their sizes
		local frame = node.overlay and node.overlay.alloc and
			{ alloc = node.overlay.alloc, path = node.overlay.path, unalloc = node.overlay.unalloc } or nil
		nodes[#nodes + 1] = {
			id = id, name = node.dn, type = node.type, ascendancy = node.ascendancyName,
			stats = plain(node.sd, 2), linked = linked, x = node.x, y = node.y,
			isAttribute = node.isAttribute or nil, isMultipleChoice = node.isMultipleChoice or nil,
			isMultipleChoiceOption = node.isMultipleChoiceOption or nil,
			classStart = node.classStartIndex,
			icon = node.icon, frame = frame, variants = variants,
			iconSize = node.targetSize and node.targetSize.width or nil,
			frameSize = node.targetSize and node.targetSize.overlay and node.targetSize.overlay.width or nil,
		}
	end
	table.sort(nodes, function(a, b) return a.id < b.id end)
	local classes = { }
	for classId, class in pairs(tree.classes) do
		local ascendancies = { }
		for ascendId, ascend in pairs(class.classes) do
			if ascend.name ~= "None" then
				ascendancies[#ascendancies + 1] = { id = ascendId, name = ascend.name, startNode = ascend.startNodeId }
			end
		end
		table.sort(ascendancies, function(a, b) return a.name < b.name end)
		classes[#classes + 1] = { id = classId, name = class.name, startNode = class.startNodeId, ascendancies = ascendancies }
	end
	table.sort(classes, function(a, b) return a.name < b.name end)
	-- Where each sprite sits in PoB's texture sheets (file -> name -> {x, y, w, h, layer}), for the
	-- icons and frames the page draws
	local sprites = { }
	for file, entries in pairs(tree.ddsCoords or { }) do
		if file:find("^skills") or file:find("^group%-background") or file:find("^jewel%-sockets") then
			sprites[file] = plain(entries, 3)
		end
	end
	return { treeVersion = build.spec.treeVersion, classes = classes, nodes = nodes, sprites = sprites }
end

function dumpers.bases()
	local bases = { }
	for name, base in pairs(build.data.itemBases) do
		bases[#bases + 1] = {
			name = name, type = base.type, subType = base.subType, hidden = base.hidden or nil,
			req = plain(base.req, 2), tags = keyList(base.tags), implicit = base.implicit,
			socketLimit = base.socketLimit, weapon = plain(base.weapon, 2), armour = plain(base.armour, 2),
			flask = plain(base.flask, 2), charm = plain(base.charm, 2),
		}
	end
	table.sort(bases, function(a, b) return a.name < b.name end)
	return { bases = bases }
end

function dumpers.uniques()
	local uniques = { }
	for name, item in pairs(main.uniqueDB.list) do
		uniques[#uniques + 1] = { name = item.title or name, key = name, base = item.baseName, type = item.type, raw = item.raw }
	end
	table.sort(uniques, function(a, b) return a.key < b.key end)
	return { uniques = uniques }
end

function dumpers.mods()
	local pools = { }
	for pool, mods in pairs(build.data.itemMods) do
		if pool ~= "Runes" then
			local list = { }
			for id, mod in pairs(mods) do
				local entry = plain(mod, 4)
				entry.id = id
				list[#list + 1] = entry
			end
			table.sort(list, function(a, b) return a.id < b.id end)
			pools[pool] = list
		end
	end
	return { pools = pools }
end

function dumpers.runes()
	local runes = { }
	for name, rune in pairs(build.data.itemMods.Runes) do
		runes[#runes + 1] = { name = name, slots = plain(rune, 5) }
	end
	table.sort(runes, function(a, b) return a.name < b.name end)
	return { runes = runes }
end

function bridge.dumpData(args)
	local dumper = dumpers[args.part]
	if not dumper then
		error("unknown data part " .. tostring(args.part))
	end
	return dumper()
end

-- Facts about the loaded build that requirement checks need
function bridge.facts(args)
	local skillGroups = { }
	for index, group in ipairs(build.skillsTab.socketGroupList) do
		local gems = { }
		for _, gem in ipairs(group.gemList or { }) do
			local effect = gem.gemData and gem.gemData.grantedEffect or gem.grantedEffect
			gems[#gems + 1] = {
				name = gem.gemData and gem.gemData.name or (gem.nameSpec ~= "" and gem.nameSpec) or (gem.grantedEffect and gem.grantedEffect.name) or "",
				support = effect and effect.support and true or false,
				enabled = gem.enabled ~= false,
				skillTypes = skillTypeList(effect and effect.skillTypes),
				tags = gem.gemData and keyList(gem.gemData.tags) or { },
				-- (ROLES12) an item line triggers it (CalcSetup's activeGemInstance.triggered: ModParser triggerExtraSkill or
				-- itemTriggerGrants): no button (constraints.presses)
				itemTriggered = gem.triggered and true or nil,
			}
		end
		-- (SEARCH61; RAMP11 / the manager 4 Dec 12:33: a group holding a meta gem names the meta first, but the skill PoB
		-- computes the group on is the author's pick, mainActiveSkill in its displaySkillList, e.g. Skyfall in Cast on
		-- Critical's group) that pick's own skill name and the gem it comes from
		local picked = group.displaySkillList and group.displaySkillList[group.mainActiveSkill or 1]
		local pickedGem = picked and picked.activeEffect and picked.activeEffect.srcInstance
		skillGroups[#skillGroups + 1] = {
			index = index, label = group.label or "", enabled = group.enabled ~= false, slot = group.slot,  -- (SEARCH49: never nil)
			fromItem = group.source ~= nil or group.sourceItem ~= nil, main = index == build.mainSocketGroup,
			fullDPS = group.includeInFullDPS and true or false, gems = gems,
			set1 = group.set1 ~= false, set2 = group.set2 ~= false,
			mainActiveSkill = group.mainActiveSkill or 1,
			mainActiveName = picked and picked.activeEffect and picked.activeEffect.grantedEffect.name or nil,
			mainActiveGem = pickedGem and ((pickedGem.gemData and pickedGem.gemData.name)
				or (pickedGem.nameSpec ~= "" and pickedGem.nameSpec) or nil) or nil,
		}
	end
	local passives = { }
	for id, node in pairs(build.spec.allocNodes) do
		passives[#passives + 1] = { id = id, name = node.dn, type = node.type, ascendancy = node.ascendancyName }
	end
	table.sort(passives, function(a, b) return a.id < b.id end)
	local items = { }
	for slotName, slot in pairs(build.itemsTab.slots) do
		local item = slot.selItemId and build.itemsTab.items[slot.selItemId]
		if item and not slot.inactive and not inHiddenRing(slot) then
			items[#items + 1] = {
				slot = slotName, name = item.title or item.name, base = item.baseName, type = item.type,
				rarity = item.rarity, runes = plain(item.runes, 2) or { },
			}
		end
	end
	table.sort(items, function(a, b) return a.slot < b.slot end)
	local warnings = { }
	-- (SEARCH38) PoB's own limit doesn't know the extra points: its warning stands only if they don't cover the tree
	local covered = (extraPassivePoints > 0 or extraWeaponSetPoints > 0)
		and pointsOver(build.spec.allocNodes, build.calcsTab.mainOutput) == 0
	for _, line in ipairs(build.controls.warnings and build.controls.warnings.lines or { }) do
		local text = tostring(line)
		if not (covered and (text:find("too many passive points", 1, true)
			or (extraWeaponSetPoints > 0 and text:find("too many weapon set", 1, true))))
			and not text:find("too many gem groups", 1, true) then
			warnings[#warnings + 1] = tostring(line)
		end
	end
	-- (SEARCHD6; SEARCHD5's b07, POE2T6147: delivered "infeasible" on this line, 10 of 9) PoB's "too many gem groups" line
	-- reads GlobalGemAssignments, which PoB refreshes only when its Skills tab redraws: b07's result freshly loaded read
	-- 10 there while PoB's own count after the calculation read 9 (POE2T6151 / 6154; its tree-granted Temporal Rift group
	-- holds a support). So the line is made here from the count the search holds a seeded line to (LedgerGemGroupsPoB,
	-- as SkillsTab:UpdateGlobalGemCountAssignments counts) and the build's skill slots (LedgerSkillSlots: Kalandra's
	-- Touch's copied slot left out, R56-14), in PoB's words
	local mainOutput = build.calcsTab.mainOutput or { }
	local groupCount, slotCount = mainOutput.LedgerGemGroupsPoB, mainOutput.LedgerSkillSlots
	if groupCount and slotCount and groupCount > slotCount then
		warnings[#warnings + 1] = "You have too many gem groups allocated. Max allowed is " .. slotCount .. ". You have "
			.. groupCount .. " non-item/non-granted gem groups allocated."
	end
	local summary = bridge.summary()
	summary.skillGroups = skillGroups
	summary.passives = passives
	summary.items = items
	summary.warnings = warnings
	summary.radiusJewels = bridge.radiusJewels().jewels
	summary.treeCheck = bridge.treeCheck()
	summary.stats = pickStats(build.calcsTab.mainOutput, args.fields)
	return summary
end

-- Items currently equipped, by slot
-- Whether PoB accepts an item in a slot with the gear already equipped (dual wielding rules)
function bridge.validForSlot(args)
	local item = makeItem(args.raw)
	return { valid = build.itemsTab:IsItemValidForSlot(item, args.slot) and true or false }
end

-- Flask and charm numbers PoB parsed from each item, local modifiers included (duration, charges
-- per use, local charge gain, recovery per use), for the search's uptime model
function bridge.flaskData(args)
	local keys = { "duration", "chargesMax", "chargesUsed", "gainBase", "gainInc", "gainMod", "lifeTotal", "manaTotal" }
	local results = { }
	for i, raw in ipairs(args.raws) do
		local item = makeItem(raw)
		local data = item.base.flask and item.flaskData or item.base.charm and item.charmData
		local entry = setmetatable({ }, { __jsontype = "object" })
		if data then
			entry.kind = item.base.flask and "Flask" or "Charm"
			entry.unique = item.rarity == "UNIQUE"
			entry.corrupted = item.corrupted and true or false -- (MECHC95: flasks.CORRUPTED_CHARM_DURATION, Zerphi's Genesis)
			entry.pool = item.base.flask and item.base.subType or nil -- (MECHC96: flasks.flask_pool, Waistgate's either slot)
			for _, key in ipairs(keys) do
				entry[key] = data[key]
			end
			-- (POBAFIX1; POBA4 rank 689, an OVERCOUNT) the flask's own "N% more / less Life Recovered" (game stat
			-- local_flask_life_to_recover_+%_final; its one carrier Blood of the Warrior, Mods UniqueFlaskMoreLife__1, -90:
			-- checked Mods / PassiveSkills / SoulCoreStats, game 26650308; PoB's Uniques and ModCache: that line alone; no
			-- Mana twin stat exists in stat_descriptions; a MORE from any future carrier is read the same way): PoB parses it
			-- to a local FlaskRecovery MORE that Item.lua's flask block never reads (calcLocal takes the INC only, so the MORE
			-- stays in item.modList unread), so lifeTotal / manaTotal were 10x the flask's amount for every reader of ours
			-- (flasks.recovery_per_second / use_amount, the Ward and minion readers). Scaled here, at the source
			if data.lifeTotal or data.manaTotal then
				local more = 1
				for _, mod in ipairs(item.modList or { }) do
					if mod.name == "FlaskRecovery" and mod.type == "MORE" and mod.flags == 0 and mod.keywordFlags == 0 and not mod[1] then
						more = more * (100 + mod.value) / 100
					end
				end
				entry.recoveryMore = more
				entry.lifeTotal = data.lifeTotal and data.lifeTotal * more or nil
				entry.manaTotal = data.manaTotal and data.manaTotal * more or nil
			end
			-- a flask that "cannot be Used but applies its Effect constantly" (Lavianga's Spirits): PoB has no rule for it
			for _, modLine in ipairs(item.explicitModLines or { }) do
				local text = modLine.line and modLine.line:lower() or ""
				if text:find("cannot be used but applies its effect constantly", 1, true) then
					entry.constant = true
				end
				-- (ITEMS14: Cradle of Blood, 1.0) "No Mana Recovery" / "No Life Recovery": PoB parses neither (no ModParser
				-- form), so its flask data kept the base's 333 Mana; the flask recovers nothing
				if text == "no mana recovery" then
					entry.manaTotal, entry.noRecovery = 0, true
				elseif text == "no life recovery" then
					entry.lifeTotal, entry.noRecovery = 0, true
				end
				-- (ITEMS14) "Requires no charge to use" (PoB: no form): usable at any charge count
				if text == "requires no charge to use" then
					entry.noChargeNeeded = true
				end
			end
		end
		results[i] = entry
	end
	return { results = results }
end

-- Gems that can't be used at will, for the search's usage rules (builder/search/usage.py): PoB's
-- HasUsageCondition skill type (a skill's own, or one a support adds to the skills it supports)
-- and the constant stats that name what a use needs or costs (Glory or Combo required, charges
-- required, flask charges consumed, Glory built from Life spent). PoB calculates these skills as if
-- they were used at will. Stat names are matched loosely; usage.py decides what each one means.
-- "flask_throw": the Concoctions' flask_throw_base_charges_used (5 Mana Flask charges a throw; COVC2, the manager's
-- ruling of 12 Nov 2026). usage.py reads it but doesn't act on it yet (an open overcount: see FLASK_THROW there).
-- unusable_until_moved: Echoing Cry and Hit and Run's "travel a distance before each use" (usage.py MOVED)
-- "rapidshot_requiem": Compose Requiem's anguish fill rate and Requiem duration beside its 100-anguish requirement
-- (usage.py ANGUISH_PER_MINUTE, REQUIEM_MS; COVC12: without them the rate read 0 and no build got the 12 / 42 cap)
local USAGE_STAT_WORDS = { "require", "cannot_be_used_unless", "unusable_until", "flask_charges_on_skill_use", "as_glory", "flask_throw", "rapidshot_requiem" }
function bridge.usageRules()
	local rules = setmetatable({ }, { __jsontype = "object" })
	for _, entry in ipairs(gemsInOrder()) do  -- (PERF24) a shared name's rule is the same gem's in every process
		local gem = entry.gem
		if gem.grantedEffect and gem.name and not rules[gem.name] then
			local stats = setmetatable({ }, { __jsontype = "object" })
			local rule = { stats = stats }
			local found = false
			-- A banner's Glory gate is on its second effect (the placed banner), not the reservation. The stats and
			-- usage condition of a Banner-type effect after the gem's first one are also listed in rule.placed
			-- (usage.py "placed banner"; COVC8): they gate placing the banner, not the reserved one. stats keeps
			-- them too (the GlorySkill ledger condition reads it). PoB counts the placed banner's buff only with
			-- the config condition BannerPlanted, which the tool never sets
			local effects = { gem.grantedEffect }
			for _, additional in ipairs(gem.additionalGrantedEffects or { }) do
				effects[#effects + 1] = additional
			end
			for index, effect in ipairs(effects) do
				local placed = index > 1 and effect.skillTypes and effect.skillTypes[SkillType.Banner]
				if placed then
					rule.placed = rule.placed or { }
				end
				for _, statSet in ipairs(effect.statSets or { }) do
					for _, stat in ipairs(statSet.constantStats or { }) do
						for _, word in ipairs(USAGE_STAT_WORDS) do
							if type(stat[1]) == "string" and stat[1]:find(word, 1, true) then
								stats[stat[1]] = stat[2]
								if placed then
									rule.placed[#rule.placed + 1] = stat[1]
								end
								found = true
							end
						end
					end
					-- Talisman stats (usage.py talisman; AUDIT7 A7-3), flags in the stat set's stats list:
					-- usable_with_talisman is an exemption (the skill can be used under a Talisman);
					-- ignore_talisman_inherent_form_restriction / ignore_shapeshift_talisman_requirement (Feral
					-- Invocation, Spirit Vessel, Deadly Resolve's trigger) free the Shapeshift skills socketed in
					-- it from the Talisman's form, never another skill (socketedFormFree)
					local function talismanStat(name)
						if name == "usable_with_talisman" then
							rule.talismanExempt = true
							found = true
						elseif name == "ignore_talisman_inherent_form_restriction" or name == "ignore_shapeshift_talisman_requirement" then
							rule.socketedFormFree = true
							found = true
						elseif name == "combo_only_stacks_from_hits_with_weapon_restriction" then
							-- (RAMP13: Tempest Bell / Mantra of Destruction: Combo only from hits with the weapon its own
							-- restriction allows, so Martial Master's any-weapon-set reading doesn't reach it; usage.py)
							rule.comboWeaponOnly = true
							found = true
						end
					end
					for _, name in ipairs(statSet.stats or { }) do
						if type(name) == "string" then
							talismanStat(name)
						end
					end
					for _, stat in ipairs(statSet.constantStats or { }) do
						if type(stat[1]) == "string" then
							talismanStat(stat[1])
						end
					end
					-- "N% chance to build an additional Combo on Hit" (Practiced Combo; usage.py combo_rate, COVC8)
					for _, stat in ipairs(statSet.constantStats or { }) do
						if stat[1] == "additional_combo_gain_chance_%" then
							rule.comboChance = stat[2]
							found = true
						end
					end
					-- Skyfall's Glory gate is a per-level stat, not a constant one: its value at level 20
					for i, name in ipairs(statSet.stats or { }) do
						if name == "active_skill_requires_X_glory" and stats[name] == nil then
							local level = statSet.levels and (statSet.levels[20] or statSet.levels[1])
							stats[name] = level and level[i] or 0
							found = true
						end
					end
				end
				if effect.skillTypes and effect.skillTypes[SkillType.HasUsageCondition] then
					if placed then
						rule.placedUsageCondition = true
					else
						rule.usageCondition = true
					end
					found = true
				end
				for _, skillType in ipairs(effect.addSkillTypes or { }) do
					if skillType == SkillType.HasUsageCondition then
						rule.addsUsageCondition = true
						found = true
					end
				end
			end
			if found then
				rules[gem.name] = rule
			end
		end
	end
	return { gems = rules }
end

-- What a Concoction's throw costs, besides its base 5 Mana Flask charges (usage.py throw_cost; COVC8, RESEARCH16 #82):
-- the player's "increased / reduced Flask Charges used" (FlaskChargesUsed and ManaFlaskChargesUsed, INC and MORE: belts,
-- the passive flasks5, Husk of Dreams' "less") and "chance for Flasks to not consume Charges" (FlaskChanceNotConsumeCharges:
-- Abyss belt prefixes, passives flasks18 / flasks21). PoB applies them to a flask's own use only (ItemsTab 4307-4344)
function bridge.flaskThrowCost()
	local modDB = build.calcsTab.mainEnv.modDB
	return {
		usedInc = modDB:Sum("INC", nil, "FlaskChargesUsed", "ManaFlaskChargesUsed"),
		usedMore = modDB:More(nil, "FlaskChargesUsed", "ManaFlaskChargesUsed"),
		notConsume = modDB:Sum("BASE", nil, "FlaskChanceNotConsumeCharges"),
	}
end

-- Charge generation and flask/charm scaling from the committed build (passives, gear): what keeps
-- flasks and charms going in a boss fight, where no kills refill them
-- (MECHC86; SEARCH55's 67daeb5342 note: a Stone Charm read higher OFF than ON) PoB's StunAvoidChance (CalcDefence
-- 2773-2777) without the mods an equipped charm grants (each charm item's modSource): a Stone Charm's buff "Cannot be
-- Stunned" made StunAvoidChance 100 whenever its slot was on, so its own trigger "Used when you become Stunned" read no
-- Stun and its uptime 0, then the next sync (slot off) read the Stuns again: a flip. A charm is used when you are Stunned
-- WITHOUT the immunity it then grants, so its trigger reads this.
function bridge.stunAvoidWithoutCharms()
	local modDB, output = build.calcsTab.mainEnv.modDB, build.calcsTab.mainOutput or { }
	local charmSource = { }
	for _, name in ipairs(BRIDGE_R10.charmSlotNames()) do  -- (R10 ITEMS1: Charm 4-6 under 1.0)
		local slot = build.itemsTab.slots[name]
		local item = slot and slot.selItemId and build.itemsTab.items[slot.selItemId]
		if item and item.modSource then
			charmSource[item.modSource] = true
		end
	end
	local immune, avoid, store = false, 0, modDB
	while store do
		for _, mod in ipairs(store.mods and store.mods["StunImmune"] or { }) do
			if not (mod.source and charmSource[mod.source]) and modDB:EvalMod(mod) then
				immune = true
			end
		end
		for _, mod in ipairs(store.mods and store.mods["AvoidStun"] or { }) do
			if mod.type == "BASE" and not (mod.source and charmSource[mod.source]) then
				-- (REFBUILD1: EvalMod returns NO value for a mod whose condition is off, and tonumber() with no value raises:
				-- THE USER's 19 Dec build failed every chargeGain here; the extra parentheses make it one nil)
				avoid = avoid + (tonumber((modDB:EvalMod(mod))) or 0)
			end
		end
		store = store.parent
	end
	local notAvoid = immune and 0 or 100 - math.min(avoid, 100)
	if (output.EnergyShield or 0) > (output.totalTakenHit or 0) and not modDB:Flag(nil, "EnergyShieldProtectsMana") then
		notAvoid = notAvoid * 0.5
	end
	return 100 - notAvoid
end

function bridge.chargeGain()
	local modDB = build.calcsTab.mainEnv.modDB
	local function base(name)
		return modDB:Sum("BASE", nil, name)
	end
	local function inc(name)
		return modDB:Sum("INC", nil, name)
	end
	local active = setmetatable({ }, { __jsontype = "object" })
	for _, name in ipairs({ "Flask 1", "Flask 2", unpack(BRIDGE_R10.charmSlotNames()) }) do  -- (R10 ITEMS1: Charm 4-6)
		active[name] = build.itemsTab.slots[name].active and true or false
	end
	-- "Flasks do not recover Life" (Sanguine Tides; the unique mod UniqueLifeFlaskNoRecovery1): PoB doesn't parse it
	local lifeFlaskBlocked = false
	-- Reverie (MECHC3): "Cannot use Life Flasks", "Non-Unique Life Flasks apply their Effects constantly", "(40-60)% less
	-- Life Flask Recovery"; PoB leaves all three unparsed (ModCache: leftover text, so never applied)
	local lifeFlaskUnusable, lifeFlaskConstant, lifeFlaskLess, lifeEffectKept = false, false, 0, false
	local lifeLossPerUse = 0
	local manaRegenOnly = false
	-- (MECHC23; AUDIT33 A33-1, an UNDERCOUNT) "Life Recovery from Flasks also applies to Energy Shield" (Shavronne's
	-- Satchel, UniqueFlaskLifeRecoveryEnergyShield1), its "during Effect" form and "... applies to Energy Shield instead":
	-- PoB reads its flag LifeFlaskAppliesToEnergyShield only for the flask tooltip (ItemsTab 4265), so flasks.py counts
	-- the Life flask's recovery on Energy Shield at its own use rate; "instead" (PoB's LifeFlaskDoesNotApply) takes it
	-- off Life. esRecoveryMod: PoB's EnergyShieldRecoveryRateMod, the tooltip's multiplier on that recovery
	local lifeFlaskToEs, lifeFlaskEsInstead = false, false
	for _, line in ipairs(bridge.sourceLines().lines) do
		local text = line.text:lower()
		if text:match("life recovery from flasks a?l?s?o? ?applies to energy shield") then
			lifeFlaskToEs = true
			if text:match("applies to energy shield instead") then
				lifeFlaskEsInstead = true
			end
		end
		if text:match("^%s*flasks do not recover life%s*$") then
			lifeFlaskBlocked = true
		end
		if text:match("^%s*mana recovery other than regeneration cannot recover mana%s*$") then
			manaRegenOnly = true
		end
		if text:match("^%s*cannot use life flasks%s*$") then
			lifeFlaskUnusable = true
		end
		if text:match("^%s*non%-unique life flasks apply their effects constantly%s*$") then
			lifeFlaskConstant = true
		end
		-- Enduring Elixirs (MECHC4, flasks.full_pool_cap): Life flask effects outlast full Life
		if text:match("^%s*life flask effects are not removed when unreserved life is filled%s*$") then
			lifeEffectKept = true
		end
		-- Crown of Thorns (MECHC5, COVD7): "Lose 5 Life when you use a Skill", a Life loss (not a cost) per skill use
		local lose = text:match("^%s*lose (%d+) life when you use a skill%s*$")
		if lose then
			lifeLossPerUse = lifeLossPerUse + tonumber(lose)
		end
		local less = text:match("^%s*(%d+)%% less life flask recovery%s*$")
		if less then
			lifeFlaskLess = lifeFlaskLess + tonumber(less)
		end
	end
	-- What a charm's "Used when ..." trigger needs from the fight (MECHC2, flasks.trigger_rate): the boss preset's hit
	-- cadence and the damage types it deals, your evade and block, and the build's Perfect Timing skills (the main skill's
	-- uses per second when it is one)
	local output = build.calcsTab.mainOutput or { }
	local boss = setmetatable({ }, { __jsontype = "object" })
	-- each type's damage taken per hit (MECHC6: the boss's types come at their full size, boss_hits.config_vars; flasks.py
	-- weights them by each type's share of the boss's hits)
	local takenByType = setmetatable({ }, { __jsontype = "object" })
	-- (R10 MODEL21, A67-186) Mind over Matter over the boss's hits: each type's hit at its own share (PoB's shared +
	-- {Type}MindOverMatter, CalcDefence 595 / 2992), weighted by the type's taken hit; the shared share with no hit
	local momTaken, momWeight, momShared = 0, 0, output.sharedMindOverMatter or 0
	for _, kind in ipairs({ "Physical", "Fire", "Cold", "Lightning", "Chaos" }) do
		local hit = output[kind .. "TakenHit"] or 0
		momTaken = momTaken + hit * math.min(momShared + (output[kind .. "MindOverMatter"] or 0), 100)
		momWeight = momWeight + hit
	end
	momTaken = momWeight > 0 and momTaken / momWeight or momShared
	for _, kind in ipairs({ "Physical", "Fire", "Cold", "Lightning", "Chaos" }) do
		boss[kind] = output[kind .. "EnemyDamage"] or 0
		takenByType[kind] = output[kind .. "TakenHit"] or 0
	end
	local perfect, perfectMain = 0, false
	local main = build.calcsTab.mainEnv.player.mainSkill
	-- (MECHC12) the socket groups of the Perfect Timing skills other than the main one, for flasks.Charges.of to rate
	-- their presses (their cooldown, duration or the search's chosen rate; before, one press per 5 s, a flat guess)
	local perfectGroups, groupIndex = { }, { }
	for index, group in ipairs(build.skillsTab.socketGroupList) do
		groupIndex[group] = index
	end
	for _, skill in ipairs(build.calcsTab.mainEnv.player.activeSkillList) do
		if skill.skillTypes and skill.skillTypes[SkillType.PerfectTiming] then
			perfect = perfect + 1
			perfectMain = perfectMain or skill == main
			local index = skill ~= main and skill.socketGroup and groupIndex[skill.socketGroup]
			if index then
				perfectGroups[#perfectGroups + 1] = index
			end
		end
	end
	-- Wildwood's Gifts (MECHC7; RESEARCH19 #105, KeywordPopups AncientBlooms: "Vivid Blooms grant 5 Charges to all of your
	-- Charms; Primal Blooms grant 5 Charges to all of your Mana Flasks; Wild Blooms grant 5 Charges to all of your Life
	-- Flasks"): Blooms per second from the skill's breach_flame_spawn_rate_ms at its level, each kind's charges, and the
	-- "increased effect" of Ancient Blooms (remnant_effect_+%) for the upper reading (flasks.bloom_charges)
	local blooms = { rate = 0, life = 0, mana = 0, charm = 0, effect = 0 }
	for _, skill in ipairs(build.calcsTab.mainEnv.player.activeSkillList) do
		local effect = skill.activeEffect and skill.activeEffect.grantedEffect
		if effect and effect.name == "Wildwood's Gifts" and effect.statSets then
			local stats = { }
			for _, set in ipairs(effect.statSets) do
				local ok, built = pcall(calcLib.buildSkillInstanceStats, skill.activeEffect, effect, set, altGemQuality())
				for stat, value in pairs(ok and built or { }) do
					if type(value) == "number" and stats[stat] == nil then
						stats[stat] = value
					end
				end
			end
			local ms = stats["breach_flame_spawn_rate_ms"] or 0
			-- (MECHC62; RESEARCH60 R60-2, research/wildwood-gifts-two-copies-r60.md: at most ONE Wildwood's Gifts exists, HIGH:
			-- ModGrantedSkills has one mod for it, The Hollow Mask's; no other carrier; no Uncut gem; a Buff, and same-type
			-- Buffs don't stack) one copy is read, the fastest (the highest level), never a sum over copies
			if ms > 0 and 1000 / ms > blooms.rate then
				blooms.rate = 1000 / ms
				blooms.life = stats["ancient_gifts_life_flask_charges_restored"] or 0
				blooms.mana = stats["ancient_gifts_mana_flask_charges_restored"] or 0
				blooms.charm = stats["ancient_gifts_charm_charges_restored"] or 0
				blooms.effect = stats["remnant_effect_+%"] or 0
			end
		end
	end
	-- (MECHC66; R63-5, probe POE2T9617) Dread Banner's "Flask charges" aura: PoB's FlaskChargesGenerated behind Condition
	-- BannerPlanted (act_str.lua 3988), all of it while the box is on, none while it's off: its own sum (the mods in the
	-- list, as merged with the aura's effect) and the box's state, so flasks.Charges.of counts it at the banner's share
	local flaskBanner = 0
	for _, mod in ipairs(modDB.mods and modDB.mods["FlaskChargesGenerated"] or { }) do
		for _, tag in ipairs(mod) do
			if tag.type == "Condition" and tag.var == "BannerPlanted" then
				flaskBanner = flaskBanner + (tonumber(mod.value) or 0)
				break
			end
		end
	end
	return {
		flaskBanner = flaskBanner, bannerOn = modDB:Flag(nil, "Condition:BannerPlanted") and true or false,
		active = active, lifeFlaskBlocked = lifeFlaskBlocked, lifeFlaskUnusable = lifeFlaskUnusable,
		lifeFlaskToEs = lifeFlaskToEs, lifeFlaskEsInstead = lifeFlaskEsInstead,
		esRecoveryMod = output.EnergyShieldRecoveryRateMod or 1,
		lifeFlaskConstant = lifeFlaskConstant, lifeFlaskLess = lifeFlaskLess, lifeEffectKept = lifeEffectKept,
		-- what fills and drains Life and Mana in the fight (MECHC4, flasks.full_pool_cap: a Life / Mana flask's effect ends
		-- when the pool is full)
		takenHit = output.totalTakenHit or 0, takenByType = takenByType, takenShift = bridge.shiftFields(output), mom = momTaken,
		energyShield = output.EnergyShield or 0, esRegen = output.EnergyShieldRegenRecovery or 0,
		lifeRegen = output.LifeRegenRecovery or 0, manaRegen = output.ManaRegenRecovery or 0,
		lifeCost = output.LifePerSecondCost or 0, manaCost = output.ManaPerSecondCost or 0,
		-- the build's own damage over time on Life (MECHC9: PoB's degen share on Life, after Mind over Matter and Energy
		-- Shield; Heartbound Loop's damage on Minion Death through the model's degen line), flasks.full_pool_cap
		lifeDegen = output.TotalBuildDegen and math.max(0, (output.LifeRegenRecovery or 0) - (output.NetLifeRegen or 0)) or 0,
		bossDamage = boss, enemySkillTime = output.enemySkillTime or 0, evade = output.EvadeChance or 0,
		block = output.EffectiveBlockChance or 0, perfectSkills = perfect, perfectGroups = perfectGroups,
		-- (MECHC16) the boss's Light Stuns on you, for charms "Used when you become Stunned" (recovery.boss_stuns)
		stunThreshold = output.StunThreshold or 0, stunAvoid = output.StunAvoidChance or 0,
		stunAvoidNoCharm = bridge.stunAvoidWithoutCharms(),  -- (MECHC86) a charm's own Stun trigger reads this
		deflect = output.DeflectChance or 0, deflectEffect = output.DeflectEffect or 0,
		-- (MECHC17) the boss's ailments on you, for charms "Used when you become Ignited / Shocked / Frozen / Poisoned",
		-- "start Bleeding" (boss_hits.ailment_rate): your Ailment Threshold and avoidance (100 when immune)
		ailmentThreshold = output.AilmentThreshold or 0, life = output.Life or 0,
		ailmentAvoid = { Ignite = output.IgniteAvoidChance or 0, Shock = output.ShockAvoidChance or 0,
			Freeze = output.FreezeAvoidChance or 0, Bleed = output.BleedAvoidChance or 0,
			Poison = output.PoisonAvoidChance or 0,
			Chill = output.ChillAvoidChance or 0 },  -- (MECHC18) the Slow charms' Chill part (boss_hits.slow_rate)
		blooms = blooms,
		perfectMainRate = perfectMain and (output.Speed or 0) or 0,
		-- the main skill's name (MECHC3: a Concoction main skill spends the Mana Flask's charges, flasks.THROW_CHARGES)
		mainSkill = main and main.activeEffect and main.activeEffect.grantedEffect and main.activeEffect.grantedEffect.name or "",
		flask = base("FlaskChargesGenerated"), lifeFlask = base("LifeFlaskChargesGenerated"),
		manaFlask = base("ManaFlaskChargesGenerated"), flaskGainInc = inc("FlaskChargesGained"),
		charm = base("CharmChargesGenerated"), charmGainInc = inc("CharmChargesGained"),
		flaskDurationInc = inc("FlaskDuration"), charmDurationInc = inc("CharmDuration"),
		lifeRecoveryInc = inc("FlaskRecovery") + inc("FlaskLifeRecovery"),
		manaRecoveryInc = inc("FlaskRecovery") + inc("FlaskManaRecovery"),
		-- (POBAFIX1; POBA4 ranks 49 / 64 / 437 / 466 / 505 / 523) the build's global recovery rates of Life / Mana flasks,
		-- as PoB's calcFlaskRecovery (CalcPerform 1587, 1618-1622) and CalcDefence's LifeRecoveryRateMod /
		-- ManaRecoveryRateMod (1669-1673, on PoB's flask LifeRecovery / ManaRecovery too) read them: flasks.recovery_length
		flaskRateInc = inc("FlaskRecoveryRate"), lifeFlaskRateInc = inc("FlaskLifeRecoveryRate"),
		manaFlaskRateInc = inc("FlaskManaRecoveryRate"),
		lifeRateMod = output.LifeRecoveryRateMod or 1, manaRateMod = output.ManaRecoveryRateMod or 1,
		charmLimit = math.min(modDB:Override(nil, "CharmLimit") or modDB:Sum("BASE", nil, "CharmLimit"), BRIDGE_R10.charmCap()),
		-- (MECHC5, AUDIT14 A14-2) "Gain a Flask Charge when you deal a Critical Hit" (PoB's FlaskChargeOnCritChance, its
		-- "while at maximum Frenzy Charges" threshold tag evaluated here), the main skill's crits; "reduced / increased Flask
		-- Charges used" (and "from Mana Flasks"), which change a Concoction throw's cost; Crown of Thorns' Life loss
		flaskOnCrit = base("FlaskChargeOnCritChance"),
		critRate = output.LedgerNoHit == 1 and 0 or (output.Speed or 0) * (output.HitChance or 100) / 100 * (output.CritChance or 0) / 100
			* math.max(output.LedgerSpreadHits or 1, 1),  -- (MECHR65: a use's hits over time)
		manaChargesUsedInc = inc("FlaskChargesUsed") + inc("ManaFlaskChargesUsed"),
		manaChargesUsedMore = modDB:More(nil, "FlaskChargesUsed", "ManaFlaskChargesUsed"),
		-- (POBAFIX3; POBA2D ranks 103 / 385 / 421, POBA3E's #966) the same for a Life flask's own uses, and "increased Life /
		-- Mana Flask Charges gained": PoB shows them in its item tooltip only (ItemsTab 4307-4327; Item.lua 2634 puts only the
		-- flask's local line in chargesUsed). flasks.charges_per_use / charges_per_second read them by the flask's pool
		lifeChargesUsedInc = inc("FlaskChargesUsed") + inc("LifeFlaskChargesUsed"),
		lifeChargesUsedMore = modDB:More(nil, "FlaskChargesUsed", "LifeFlaskChargesUsed"),
		lifeFlaskGainInc = inc("LifeFlaskChargesGained"), manaFlaskGainInc = inc("ManaFlaskChargesGained"),
		-- (MECHC19, COV22) "N% increased / reduced Charm Charges used" (belts, passives, Zerphi's Genesis, Ryslatha's
		-- Coil): PoB parses it (CharmChargesUsed) but only shows it in its calcs tab; flasks.charges_per_use applies it
		charmChargesUsedInc = inc("CharmChargesUsed"),
		manaRegenOnly = manaRegenOnly,
		lifeLossPerUse = lifeLossPerUse, mainRate = output.Speed or 0,
		flaskNotConsume = base("FlaskChanceNotConsumeCharges"),
	}
end

-- (MECHC88: flasks.OWN_OFF's note) chargeGain read with one charm slot's effect switched off: a charm is used when its
-- event happens while its effect is DOWN, so its own trigger (the boss's Stuns, ailments and hits on you) is read without
-- its own effect (For Utopia's "Defend with 200% of Armour" and its Stone Charm "Cannot be Stunned"; a Thawing Charm's
-- "Immune to Freeze"). The item stays equipped; only the slot's "active" flag is off for this one reading, then put back
-- and the build recalculated as it was. A slot already off reads as chargeGain does.
function bridge.chargeGainSlotOff(args)
	local slot = build.itemsTab.slots[args.slot]
	if not (slot and slot.active) then
		return bridge.chargeGain()
	end
	setSlotActive(args.slot, false)
	local ok, out = pcall(function()
		recalc()
		return bridge.chargeGain()
	end)
	setSlotActive(args.slot, true)
	recalc()
	if not ok then
		error(out, 0)
	end
	return out
end

-- (PERF188 row 3) chargeGainSlotOff for several slots in ONE call: each reading has ONLY its own slot off (the others as
-- they are), as one chargeGainSlotOff call each gives, but the slot read before is put back in the same recalculation that
-- takes the next one off, and the build is recalculated as it was once at the end: n + 1 recalculations, not 2n (THE
-- USER's reference build: ~0.4 s each, 3 such charms read at every assumptions pass). args.slots: the slot names;
-- returns { readings = { [i] = chargeGain with slots[i] off } } (a slot not active reads as chargeGain does).
function bridge.chargeGainSlotsOff(args)
	local names = args.slots or { }
	local readings = { }
	local live
	for i, name in ipairs(names) do
		local slot = build.itemsTab.slots[name]
		if not (slot and slot.active) then
			live = live or bridge.chargeGain()
			readings[i] = live
		end
	end
	local off = nil  -- the slot switched off now
	local ok, err = pcall(function()
		for i, name in ipairs(names) do
			if readings[i] == nil then
				if off then
					setSlotActive(off, true)
				end
				setSlotActive(name, false)
				off = name
				recalc()
				readings[i] = bridge.chargeGain()
			end
		end
	end)
	if off then
		setSlotActive(off, true)
		recalc()
	end
	if not ok then
		error(err, 0)
	end
	return { readings = readings }
end

-- (MECHC66; RESEARCH63 R63-5) The build's DPS with every flask and charm slot's effect off, for the length of a boss fight
-- the flasks' and charms' starting stock of uses is spread over (flasks.Charges.of: the boss's Life / this DPS, the longer
-- fight and the lower reading, since the flasks feed the DPS). The items stay equipped (a Concoction keeps its flask);
-- only the slots' "active" flags are off for this one calculation, then put back.
function bridge.noFlaskDps(args)
	local calcFunc = calculator()
	local saved = { }
	for _, name in ipairs({ "Flask 1", "Flask 2", unpack(BRIDGE_R10.charmSlotNames()) }) do  -- (R10 ITEMS1: Charm 4-6)
		local slot = build.itemsTab.slots[name]
		if slot then
			saved[name] = slot.active
			slot.active = false
		end
	end
	local ok, out = pcall(derivedCalc, function() return calcFunc({ }, true) end,
		(args and args.fields) or { "FullDPS", "CombinedDPS" })
	for name, was in pairs(saved) do
		build.itemsTab.slots[name].active = was
	end
	if not ok then
		error(out, 0)
	end
	return out
end

-- (ROLES14; MECHR44's find via the manager 19 Dec 12:36, an UNDERCOUNT: Nightscale's "Cannot Regenerate Mana if you
-- haven't dealt a Critical Hit Recently" zeroed a low-crit main through the cost cap) Each pool's regeneration with one
-- PoB condition flipped, for the cost cap (Assumptions.mana_cap) to count a part-time box's regeneration at its uptime
-- in both of the box's states (the pool smooths it), instead of all of it in one state and none in the other. PoB's own
-- regeneration formula (CalcDefence's Regeneration block: the No<pool>Regen / CannotGain / UnaffectedBy flags, BASE
-- Regen + the pool x RegenPercent, INC and MORE of Regen and RecoveryRate, rounded to 0.1) read through
-- cfg.overrideCond (ModStore:GetCondition), so no recalculation. Left out (LOW): the "legacy chain breaker" INC moves
-- and the regeneration a flipped condition adds through mods CalcDefence itself creates mid-pass (Arcane Surge's MORE is
-- already in the modDB by then). args.vars: PoB condition names. Returns { state = {var: on now}, flips = {pool: {var:
-- regeneration with it flipped - now}} } (only nonzero deltas).
function bridge.regenFlips(args)
	local out = { state = { }, flips = { } }
	local env = build.calcsTab and build.calcsTab.mainEnv
	if not env or not env.player then
		return out
	end
	local modDB, output = env.player.modDB, env.player.output or { }
	local function regenAt(resource, over)
		local cfg = over and { overrideCond = over } or nil
		if modDB:Flag(cfg, "No"..resource.."Regen") or modDB:Flag(cfg, "CannotGain"..resource)
				or modDB:Flag(cfg, "UnaffectedBy"..resource.."Regen") then
			return 0
		end
		local pool = output[resource] or 0
		local inc = modDB:Sum("INC", cfg, resource.."Regen", resource.."RecoveryRate")
		local more = modDB:More(cfg, resource.."Regen", resource.."RecoveryRate")
		local base = modDB:Sum("BASE", cfg, resource.."Regen") + pool * modDB:Sum("BASE", cfg, resource.."RegenPercent") / 100
		return round(base * (1 + inc / 100) * more, 1)
	end
	for _, var in ipairs((args and args.vars) or { }) do
		local now = modDB:GetCondition(var) and true or false
		out.state[var] = now
		for _, resource in ipairs({ "Mana", "Life", "EnergyShield" }) do
			local delta = regenAt(resource, { [var] = not now }) - regenAt(resource, nil)
			if math.abs(delta) > 1e-6 then
				out.flips[resource] = out.flips[resource] or { }
				out.flips[resource][var] = delta
			end
		end
	end
	return out
end

-- The Shock magnitude of your Shocked Ground (MECH45, FIX_QUEUE; the user's expectation, 11 Nov 2026): PoB takes its
-- "Effect of Shock" box raw (ShockVal, capped at MaximumShock), so the conditions scale the ground's base Shock by the main
-- skill's Shock-magnitude modifiers (global ones plus the skill's own: KeywordPopups BuffMagnitude, "come from whoever
-- applies it"), as PoB itself does for its own ground skills (CalcPerform's "Shock Ground"). Left out: Overcharge (it
-- makes the skill's Shocks from hits stronger) and crit-only lines (their CriticalStrike condition isn't met here).
function bridge.shockMagnitude()
	local env = build.calcsTab.mainEnv
	local skill = env.player.mainSkill
	local inc, more, left = 0, 1, { }
	if skill then
		-- not a Critical Hit: PoB's calcs can leave the skill's CriticalStrike condition met (a crit-only line counted, a
		-- test caught it), so it's forced off in a copy of the skill's config
		local cfg = copyTable(skill.skillCfg or { }, true)
		cfg.skillCond = setmetatable({ CriticalStrike = false }, { __index = (skill.skillCfg or { }).skillCond })
		cfg.overrideCond = setmetatable({ CriticalStrike = false }, { __index = (skill.skillCfg or { }).overrideCond })
		for _, kind in ipairs({ "INC", "MORE" }) do
			for _, row in ipairs(skill.skillModList:Tabulate(kind, cfg, "EnemyShockMagnitude", "AilmentMagnitude")) do
				local source = tostring(row.mod.source or "")
				if source:match("Overcharge") or source:match("Overamplification") then  -- (R10 MECH146, 1.0.0 line 1293: renamed)
					table.insert(left, source)
				elseif kind == "INC" then
					inc = inc + row.value
				else
					more = more * (1 + row.value / 100)
				end
			end
		end
	end
	local max = env.modDB:Override(nil, "ShockMax")
	if not max then  -- as CalcPerform: the highest over the active skills
		max = 0
		for _, active in ipairs(env.player.activeSkillList) do
			max = math.max(max, data.nonDamagingAilment.Shock.max + active.baseSkillModList:Sum("BASE", nil, "ShockMax"))
		end
	end
	return {
		inc = inc, more = more, enemy = calcLib.mod(env.enemyDB, nil, "SelfShockMagnitude", "AilmentMagnitude"),
		max = max, left = left,
	}
end

-- The build's Flammability Magnitude modifiers for an Ignite that doesn't Hit (MECH80: Radiant Grief's aura, your
-- Ignited Ground; conditions.as_though_flammability). PoB parses "Flammability Magnitude" as EnemyIgniteChance
-- (ModParser 789) and scales a hit's Flammability by INC / MORE of EnemyIgniteChance and AilmentChance and the enemy's
-- SelfIgniteChance (CalcOffence 5619-5621). The aura or ground isn't the main skill, so only the player's global mods
-- are read (env.player.modDB, no skill cfg): a skill's own lines (Incendiary Shot's "more Flammability") are left out.
function bridge.flammabilityMagnitude()
	local env = build.calcsTab.mainEnv
	local db = env.player.modDB
	local inc = db:Sum("INC", nil, "EnemyIgniteChance", "AilmentChance") + env.enemyDB:Sum("INC", nil, "SelfIgniteChance")
	local more = db:More(nil, "EnemyIgniteChance", "AilmentChance") * env.enemyDB:More(nil, "SelfIgniteChance")
	return { inc = inc, more = more }
end

-- The curses you put on the boss (MECH84; conditions.reflected_curse_mods: "Curses you inflict are reflected back to
-- you", Shackles of the Wretched / a hand-wraps line, and the Atziri's Allure support): each player curse (not a Mark)
-- in PoB's curse slots (env.curseSlots, CalcPerform 3073: the ones the curse limit lets onto the boss), with its skill's
-- grantedEffect id and level (for PoB's ExtraCurse applyToPlayer path, CalcPerform 2957-2987) and its own curse-effect
-- modifiers as CalcPerform 2503-2507 reads them for the boss, without the boss's CurseEffectOnSelf: inc (INC CurseEffect,
-- plus AuraEffect for an aura curse) and more (MORE CurseEffect x the skill's Magnitude); atziri: Atziri's Allure
-- supports it.
function bridge.cursesInflicted()
	local env = build.calcsTab.mainEnv
	local out = { }
	local seen = { }
	for _, slot in ipairs(env.curseSlots or { }) do
		if slot.fromPlayer and not slot.isMark and slot.name and not seen[slot.name] then
			for _, skill in ipairs(env.player.activeSkillList) do
				local found = false
				for _, buff in ipairs(skill.buffList or { }) do
					if buff.type == "Curse" and buff.name == slot.name then
						found = true
					end
				end
				if found and not seen[slot.name] then
					seen[slot.name] = true
					local mods, cfg = skill.skillModList, skill.skillCfg
					local inc = mods:Sum("INC", cfg, "CurseEffect")
					if skill.skillTypes[SkillType.Aura] then
						inc = inc + mods:Sum("INC", cfg, "AuraEffect")
					end
					local more = mods:More(cfg, "CurseEffect") * calcLib.mod(mods, cfg, "Magnitude")
					local atziri = false
					for _, support in ipairs(skill.supportList or { }) do
						if support.grantedEffect and support.grantedEffect.id == "SupportAtzirisAllurePlayer" then
							atziri = true
						end
					end
					local effect = skill.activeEffect
					out[#out + 1] = {
						name = effect.grantedEffect.name or slot.name, skillId = effect.grantedEffect.id, level = effect.level or 1,
						inc = jsonNumber(inc), more = jsonNumber(more), atziri = atziri,
					}
				end
			end
		end
	end
	-- (MECH140) every curse (not a Mark) in the slots, player or not, and the curse limit: a spectre's curse PoB gives no
	-- Curse buff (its Temporal Chains: spectre.lua maps none of its stats) acts only if no curse of its name holds a slot
	-- and a slot is still free (CalcPerform 3031-3070: a minion curse's priority is its base + 100, under any player
	-- curse's, so a full set keeps it out).
	local names, used = { }, 0
	for _, slot in ipairs(env.curseSlots or { }) do
		if not slot.isMark and slot.name then
			used = used + 1
			names[#names + 1] = slot.name
		end
	end
	local limit = env.player.output and env.player.output.EnemyCurseLimit
	return { curses = out, slotNames = names, slotsUsed = used, curseLimit = limit and jsonNumber(limit) or nil }
end

-- (GEMR26) The main skill's Poison chance a Hit with one Assumption source left out (args.leaveOut, e.g.
-- "Assumption:PoisonedBlades", builder/preview/vortex.py): PoB's flat-ailment formula (CalcOffence 5530-5547: BASE
-- PoisonChance + AilmentChance + the enemy's SelfPoisonChance, x INC, x MORE, at most 100, on Hit and on Crit, the Crit
-- share by the skill's CritChance), over the skill's cfgs (each weapon's for an Attack: the higher). The seed gate of
-- Blade Vortex's poisoned blades reads it, so their own 100% (on while the boss is Poisoned) can't seed itself.
function bridge.poisonChanceLeftOut(args)
	local env = build.calcsTab.mainEnv
	local skill = env.player.mainSkill
	local leaveOut = args and args.leaveOut or ""
	if not skill or not skill.skillModList then
		return { chance = 0, found = false }
	end
	local mods = skill.skillModList
	local crit = math.min(math.max((env.player.output and env.player.output.CritChance) or 0, 0), 100) / 100
	local function sum(kind, cfg)
		local total = kind == "MORE" and 1 or 0
		for _, row in ipairs(mods:Tabulate(kind, cfg, "PoisonChance", "AilmentChance")) do
			if tostring(row.mod and row.mod.source or "") ~= leaveOut then
				if kind == "MORE" then
					total = total * (1 + (row.value or 0) / 100)
				else
					total = total + (row.value or 0)
				end
			end
		end
		return total
	end
	local best, scale = 0, 1  -- (MECHR67) scale: what the formula multiplies a BASE chance by (r10_patch101.toxic_residue)
	for _, base in ipairs({ skill.weapon1Cfg or skill.skillCfg, skill.weapon2Cfg }) do
		if base then
			local per = { }
			for _, onCrit in ipairs({ false, true }) do
				local cfg = copyTable(base, true)
				cfg.skillCond = setmetatable({ CriticalStrike = onCrit }, { __index = base.skillCond })
				if mods:Flag(cfg, "CannotPoison") then
					per[onCrit] = 0
				else
					local times = (1 + sum("INC", cfg) / 100) * sum("MORE", cfg)
					scale = math.max(scale, times)
					local chance = (sum("BASE", cfg) + env.enemyDB:Sum("BASE", nil, "SelfPoisonChance")) * times
					per[onCrit] = math.min(100, math.max(chance, 0))
				end
			end
			best = math.max(best, per[false] * (1 - crit) + per[true] * crit)
		end
	end
	return { chance = jsonNumber(best), scale = jsonNumber(scale), found = true }
end

-- (MECH123; RESEARCH73 R73-7) A curse skill's effect on the boss, for a curse PoB gives no Curse buff (Repulsion: other.lua
-- maps none of its stats, so it sits in no curse slot and cursesInflicted can't see it): the skill's own INC CurseEffect
-- (+ AuraEffect for an aura curse) and MORE CurseEffect x Magnitude, and the boss's INC / MORE CurseEffectOnSelf (PoB's
-- "Boss" preset: MORE -50, MonsterUnique13, ConfigOptions 2001), as CalcPerform 2422-2430 combines them for a curse.
-- args.skill: the curse gem's name. found = false without the skill (the boss's terms still given). The curse's MORE
-- leaves out our own uptime scale (source "Assumption:CurseUptime", models.curse_model's "1% more Effect of your Curses"
-- x (share on the boss - 1), as PoB counts every curse always up): the count the curse applies WHILE it is on the boss
-- (its uptime is in the wave rate).
function bridge.curseEffect(args)
	local env = build.calcsTab.mainEnv
	local enemyDB = env.enemyDB
	local out = {
		found = false, inc = 0, more = 1,
		bossInc = jsonNumber(enemyDB:Sum("INC", nil, "CurseEffectOnSelf")),
		bossMore = jsonNumber(enemyDB:More(nil, "CurseEffectOnSelf")),
	}
	for _, skill in ipairs(env.player.activeSkillList) do
		local effect = skill.activeEffect and skill.activeEffect.grantedEffect
		if effect and effect.name == args.skill and skill.skillModList then
			local mods, cfg = skill.skillModList, skill.skillCfg
			local inc = mods:Sum("INC", cfg, "CurseEffect")
			if skill.skillTypes[SkillType.Aura] then
				inc = inc + mods:Sum("INC", cfg, "AuraEffect")
			end
			out.found = true
			out.inc = jsonNumber(inc)
			local more = 1
			for _, row in ipairs(mods:Tabulate("MORE", cfg, "CurseEffect")) do
				if not (row.mod and row.mod.source == "Assumption:CurseUptime") then
					more = more * (1 + (row.value or 0) / 100)
				end
			end
			out.more = jsonNumber(more * calcLib.mod(mods, cfg, "Magnitude"))
			return out
		end
	end
	return out
end

-- (MECH88; SEARCH27's ReplayMismatch flake, the manager 11:35) PoB's Item:BuildRaw writes an item's base-variant lines by
-- iterating pairs(self.baseLines) (Classes/Item.lua 2034 / 2064), so their order changes between processes and recorded
-- answers go stale. The bridge's copy sorts each run of consecutive base-variant lines (a line naming one of the item's
-- baseLines after its "{...}" prefixes); item.raw itself, what PoB parses, is left as it is.
local function steadyRaw(item)
	local raw = item.raw
	if type(raw) ~= "string" or not next(item.baseLines or { }) then
		return raw
	end
	local lines, run, out = { }, { }, { }
	for text in (raw .. "\n"):gmatch("(.-)\r?\n") do
		lines[#lines + 1] = text
	end
	local function flush()
		table.sort(run)
		for _, text in ipairs(run) do
			out[#out + 1] = text
		end
		run = { }
	end
	for _, text in ipairs(lines) do
		local bare = text:gsub("^%b{}", ""):gsub("^%b{}", ""):gsub("^%b{}", "")
		if item.baseLines[bare] and bare ~= text then
			run[#run + 1] = text
		else
			flush()
			out[#out + 1] = text
		end
	end
	flush()
	if out[#out] == "" and raw:sub(-1) ~= "\n" then
		out[#out] = nil
	end
	return table.concat(out, "\n")
end

function bridge.equipped()
	local slots = { }
	for name, slot in pairs(build.itemsTab.slots) do
		local item = slot.selItemId and build.itemsTab.items[slot.selItemId]
		if item then
			slots[name] = steadyRaw(item)
		end
	end
	return { slots = slots }
end

-- (SEARCHB20, coverage) Warding Rune of Armature, "Gain maximum Runic Ward equal to N% of this Weapon's maximum damage"
-- (local_socketable_%_maximum_weapon_damage_to_gain_as_maximum_ward), which PoB doesn't parse (no ModCache / ModParser
-- form). For each ACTIVE weapon (CalcSetup's itemList: the swap set's items under the plain names) holding the line: the
-- percent summed, the weapon's own local maximum damage per type (Item.lua's weaponData: base + local added, increased
-- and quality, as on the tooltip) and PoB's scaling of a Ward BASE (increased / more maximum Runic Ward), for
-- models.weapon_ward_mods.
function bridge.weaponWard()
	local env = build.calcsTab and build.calcsTab.mainEnv
	local out = { weapons = { }, scale = 1 }
	if not (env and env.player and env.player.itemList) then
		return out
	end
	if env.modDB then
		out.scale = jsonNumber(calcLib.mod(env.modDB, nil, "Ward", "Defences"))
	end
	for n, slotName in ipairs({ "Weapon 1", "Weapon 2" }) do
		local item = env.player.itemList[slotName]
		local wd = item and item.weaponData and (item.weaponData[n] or item.weaponData[1])
		if wd then
			local pct = 0
			for _, kind in ipairs({ "runeModLines", "enchantModLines", "implicitModLines", "explicitModLines" }) do
				for _, modLine in ipairs(item[kind] or { }) do
					local v = tostring(modLine.line or ""):match("^Gain maximum Runic Ward equal to ([%d%.]+)%% of this Weapon's maximum damage$")
					if v then
						pct = pct + tonumber(v)
					end
				end
			end
			if pct > 0 then
				local max = { }
				for _, t in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
					max[t] = jsonNumber(wd[t .. "Max"] or 0)
				end
				out.weapons[#out.weapons + 1] = { slot = slotName, name = item.name, pct = jsonNumber(pct), max = max }
			end
		end
	end
	return out
end

-- (R10 NEWD2, AUDIT69 A67-61; builder/preview/knight.chariot_hit) Weapon 1's own damage as Item.lua's weaponData holds it
-- (base + local added, increased and quality: the tooltip's), per damage type { min, max }, and its Critical Hit Chance,
-- for a granted weapon attack PoB has no skill for (Liberator's Chariot): grantedAttackHit then scores it with the build's
-- global modifiers only, none of the main skill's supports. { found = false } without a weapon there.
function bridge.weaponDamage(args)
	local env = build.calcsTab and build.calcsTab.mainEnv
	local item = env and env.player and env.player.itemList and env.player.itemList[(args and args.slot) or "Weapon 1"]
	local wd = item and item.weaponData and item.weaponData[1]
	if not wd then
		return { found = false }
	end
	local out = { found = true, damage = { }, crit = jsonNumber(wd.CritChance or 5), type = item.type }
	for _, t in ipairs({ "Physical", "Lightning", "Cold", "Fire", "Chaos" }) do
		if (wd[t .. "Max"] or 0) > 0 then
			out.damage[t] = { jsonNumber(wd[t .. "Min"] or 0), jsonNumber(wd[t .. "Max"]) }
		end
	end
	return out
end

-- (SEARCHB22, RESEARCH93 R93-18) Bloodbarrier's Corrupted Blood scales by your Physical / damage-over-time modifiers, not
-- Bleeding ones (its stat is a BASE damage; KeywordPopups CorruptedBlood: "not affected by any stats related to Bleeding").
-- PoB grants it as the extra skill BloodbarrierPlayer (Physical + DamageOverTime) but works out its damage only when the
-- skill is in Full DPS, which the search never ticks. So: the same sums CalcOffence's generic DoT section takes for its
-- Physical part (dotCfg from the skill's own skillCfg, Hit / Attack / Spell / Area / Projectile flags off as there; inc,
-- more, DotMultiplier + PhysicalDotMultiplier) and the boss's Physical DoT taken multiplier (PhysicalDamageReduction and
-- the damage-taken sums), for models.bloodbarrier_model. found = false without the skill.
function bridge.bloodbarrierScale()
	local bit = require("bit")
	local env = build.calcsTab and build.calcsTab.mainEnv
	if not (env and env.player) then
		return { found = false }
	end
	for _, skill in ipairs(env.player.activeSkillList or { }) do
		local effect = skill.activeEffect and skill.activeEffect.grantedEffect
		if effect and effect.id == "BloodbarrierPlayer" and skill.skillModList and skill.skillCfg then
			local cfg, mods, data_ = skill.skillCfg, skill.skillModList, skill.skillData or { }
			local flags = bit.bor(ModFlag.Dot, cfg.flags or 0)
			for _, pair in ipairs({ { ModFlag.Hit, data_.dotIsHit }, { ModFlag.Area, data_.dotIsArea },
				{ ModFlag.Projectile, data_.dotIsProjectile }, { ModFlag.Spell, data_.dotIsSpell },
				{ ModFlag.Attack, data_.dotIsAttack } }) do
				if not pair[2] then
					flags = bit.band(flags, bit.bnot(pair[1]))
				end
			end
			local dotCfg = { skillName = cfg.skillName, skillPart = cfg.skillPart, skillTypes = cfg.skillTypes,
				slotName = cfg.slotName, flags = flags,
				keywordFlags = bit.bor(bit.band(cfg.keywordFlags or 0, bit.bnot(KeywordFlag.Hit)), KeywordFlag.PhysicalDot) }
			local enemy = env.enemyDB
			local eff = 1
			if enemy then
				local resist = math.max(0, math.min(enemy:Sum("BASE", nil, "PhysicalDamageReduction"),
					data.misc.EnemyPhysicalDamageReductionCap))
				local takenInc = enemy:Sum("INC", dotCfg, "DamageTaken", "DamageTakenOverTime", "PhysicalDamageTaken",
					"PhysicalDamageTakenOverTime")
				local takenMore = enemy:More(dotCfg, "DamageTaken", "DamageTakenOverTime", "PhysicalDamageTaken",
					"PhysicalDamageTakenOverTime")
				eff = (1 - resist / 100) * (1 + takenInc / 100) * takenMore
			end
			local mult = mods:Override(dotCfg, "DotMultiplier") or (mods:Sum("BASE", dotCfg, "DotMultiplier")
				+ mods:Sum("BASE", dotCfg, "PhysicalDotMultiplier"))
			return { found = true, inc = jsonNumber(mods:Sum("INC", dotCfg, "Damage", "PhysicalDamage")),
				more = jsonNumber(mods:More(dotCfg, "Damage", "PhysicalDamage")), mult = jsonNumber(mult),
				eff = jsonNumber(eff) }
		end
	end
	return { found = false }
end

-- (PARSE2, A67-300) methods that read no build numbers: answered while BRIDGE_STALE is set
BRIDGE_STALE_FREE = { rules10 = true, rules10On = true, rules10Live = true, classes = true, findGems = true,
	parseLines = true, statMapTypes = true, dumpData = true, treeVersion10 = true, newBuild = true, loadXml = true }

function bridge_dispatch(method, jsonArgs)
	local fn = bridge[method]
	if not fn then
		return false, "unknown bridge method " .. tostring(method)
	end
	local args = dkjson.decode(jsonArgs) or { }
	installRadiusModel()
	if BRIDGE_STALE and not BRIDGE_STALE_FREE[method] then
		pcall(recalc)  -- (A67-300: a passing failure clears; a lasting one stays set)
	end
	local ok, result = xpcall(fn, debug.traceback, args)
	if not ok then
		return false, tostring(result)
	end
	if BRIDGE_STALE and not BRIDGE_STALE_FREE[method] then
		return false, "PoB's recalculation failed (an earlier change's rebuild failed and none has worked since, so "
			.. "this answer would be the last good build's numbers): " .. BRIDGE_STALE
	end
	return true, dkjson.encode(result or { })
end

-- (PERF18) PoB's second calculation pass, put off until an export needs it.
-- CalcsTab:BuildOutput (Classes/CalcsTab.lua 484-487) calculates the build twice on every recalculation: "MAIN",
-- then "CALCS" (the Calcs tab's own skill choices). Headless, the second pass's result is read by Build:Save alone
-- (Modules/Build.lua 1221-1223: the saved code's BuffList / CombatList / CurseList), but on its way the pass also
-- writes state that lasts: its setup (calcs.initEnv "CALCS") clamps the Calcs tab's selection fields, which the
-- code saves, and the rest writes a reserving Spectre's / Companion's names from the Calcs tab's minion
-- (Modules/CalcDefence.lua 205-216), which this bridge and the next pass read.
-- BRIDGE_CALCS_PASS = "late" (POE2_CALCS_PASS, builder/pob/engine.py): the setup still runs at once; the rest runs
-- when Build:Save is next called, before it reads the result. The guard: whenever a gem's or group's Calcs-tab
-- choice differs from its main one after the setup, the whole pass runs at once, as before. "now": PoB untouched.
BRIDGE_CALCS_PASS = BRIDGE_CALCS_PASS or "now"
BRIDGE_CALCS_GUARD = true -- (false only in the probe that shows the check catches an unguarded Spectre)
BRIDGE_CALCS_COUNT = { late = 0, guarded = 0, settled = 0, why = { } } -- (why: which choice made the guard run the pass)
do
	local owed = setmetatable({ }, { __mode = "k" })
	-- (PERF192: a third `true`: the pass reads it for the Calcs tab's own main skill alone, so it is compared in that skill's
	-- group alone: CalcActiveSkill.lua 946-949 and 991-995, `env.mode == "CALCS" and activeSkill == env.player.mainSkill`; checked:
	-- every skillMinionCalcs / skillMinionItemSetCalcs in vendor src Modules/Calc*.lua: those, and 1003 / 1045-1048, which clear both
	-- twins in every mode. THE USER's build holds a minion skill beside its main one: its Calcs twin is never set, and the
	-- guard ran the whole pass on 33 of 35 recalculations, POE2T37062)
	local GEM_CHOICES = { { "skillPart", "skillPartCalcs" }, { "skillMinion", "skillMinionCalcs", true },
		{ "skillMinionItemSet", "skillMinionItemSetCalcs", true }, { "skillMinionSkill", "skillMinionSkillCalcs" },
		{ "statSet", "statSetCalcs" }, { "skillMineCount", "skillMineCountCalcs" },
		{ "skillStageCount", "skillStageCountCalcs" },
		{ "skillMinionSkillStatSetIndexLookup", "skillMinionSkillStatSetIndexLookupCalcs" } }
	local function same(a, b) -- equal values, or tables equal key by key (a gem's per-skill lookups)
		if a == b then
			return true
		end
		if a == nil and type(b) == "table" then -- (an unset lookup reads as an empty one)
			a = { }
		elseif b == nil and type(a) == "table" then
			b = { }
		end
		if type(a) ~= "table" or type(b) ~= "table" then
			return false
		end
		for key, value in pairs(a) do
			if not same(value, b[key]) then
				return false
			end
		end
		for key in pairs(b) do
			if a[key] == nil then
				return false
			end
		end
		return true
	end
	-- Which Calcs-tab choice differs from its main twin (nil: none). The pass reads a group's mainActiveSkillCalcs
	-- for one group alone, the Calcs tab's own (index == env.mainSocketGroup, CalcSetup.lua 2390-2396; checked:
	-- every "mainActiveSkillCalcs" in Modules/Calc*.lua: those lines and 803 / 809, the granted groups' kept state,
	-- read in every mode's setup alike), and reads an unset index as 1 (2394 / 2397); a gem's fields it reads for
	-- every skill (statSetCalcs: CalcPerform.lua 3396; mine and stage counts: CalcActiveSkill.lua 869 / 892).
	local function choicesDiffer(b)
		local list = b.skillsTab.socketGroupList
		local own = list[b.calcsTab.input.skill_number]
		if own and (own.mainActiveSkill or 1) ~= (own.mainActiveSkillCalcs or 1) then
			return "mainActiveSkill"
		end
		for _, group in ipairs(list) do
			for _, gem in ipairs(group.gemList) do
				for _, pair in ipairs(GEM_CHOICES) do
					if (group == own or not pair[3]) and not same(gem[pair[1]], gem[pair[2]]) then
						return pair[1] .. (gem[pair[2]] == nil and " (Calcs unset)" or gem[pair[1]] == nil and " (main unset)" or "")
					end
				end
			end
		end
		return nil
	end
	local function settle(tab)
		if tab and owed[tab] then
			owed[tab] = nil
			tab.calcsEnv = tab.calcs.buildOutput(tab.build, "CALCS")
			tab.calcsOutput = tab.calcsEnv.player.output
			BRIDGE_CALCS_COUNT.settled = BRIDGE_CALCS_COUNT.settled + 1
		end
	end
	local class = common.classes.CalcsTab
	local realBuildOutput = class.BuildOutput
	class.BuildOutput = function(self, ...)
		if BRIDGE_CALCS_PASS ~= "late" then
			owed[self] = nil
			return realBuildOutput(self, ...)
		end
		local owner = self.build
		if not rawget(owner, "calcsPassSave") then
			local realSave = owner.Save
			owner.calcsPassSave = true
			owner.Save = function(saved, xml)
				settle(saved.calcsTab)
				return realSave(saved, xml)
			end
		end
		local calcs = self.calcs
		local real = calcs.buildOutput
		local main
		calcs.buildOutput = function(b, mode)
			if mode ~= "CALCS" or not main then
				local env = real(b, mode)
				if mode == "MAIN" then
					main = env
				end
				return env
			end
			calcs.initEnv(b, "CALCS")
			local why = BRIDGE_CALCS_GUARD and choicesDiffer(b)
			if why then
				owed[self] = nil
				BRIDGE_CALCS_COUNT.guarded = BRIDGE_CALCS_COUNT.guarded + 1
				BRIDGE_CALCS_COUNT.why[why] = (BRIDGE_CALCS_COUNT.why[why] or 0) + 1
				return real(b, mode)
			end
			owed[self] = true
			BRIDGE_CALCS_COUNT.late = BRIDGE_CALCS_COUNT.late + 1
			return main
		end
		local ok, err = xpcall(function(...) return realBuildOutput(self, ...) end, debug.traceback, ...)
		calcs.buildOutput = real
		if not ok then
			error(err, 0)
		end
	end
end

-- (PERF192) PoB's what-if calculator, made when a what-if first asks for it.
-- CalcsTab:BuildOutput ends every recalculation with calcs.getMiscCalculator (Modules/Calcs.lua 92-105): a THIRD whole
-- calculation (setup, the main skill's pass, Full DPS over every Full DPS skill) that only fills the what-if function's
-- store and base output. Headless, its readers are this bridge's calculator() and ConfigTab's calcFunc / calcBase
-- (Modules/Build.lua 1400), which only a drawn tooltip calls (checked: every GetMiscCalculator / miscCalculator /
-- calcFunc in vendor src: CalcsTab's power coroutine, CompareTab, ConfigTab 65 / 797, GemSelectControl, ItemDBControl,
-- ItemsTab, TreeTab and the tooltips, all drawing or clicks; and engine/*.lua: calculator() alone).
-- BRIDGE_MISC_PASS = "late" (POE2_MISC_PASS, builder/pob/engine.py): BuildOutput leaves it owed; calculator(true) makes it,
-- before the what-if changes anything, from the build as it stands. A what-if without PoB's fast options takes from that
-- pass one thing: whether any skill is in Full DPS (Calcs.lua 100-131, `usedFullDPS`; its store is read under fastCalcOptions
-- alone), which the MAIN pass's SkillDPS says: "plain" is PoB's own function made with that and no calculation.
-- "now": PoB untouched. The equality check is POE2_CALCS_PASS=check, which puts both passes off in one of its two PoBs.
BRIDGE_MISC_PASS = BRIDGE_MISC_PASS or "now"
BRIDGE_MISC_COUNT = { late = 0, made = 0, plain = 0 }
;(function()
	local owed = setmetatable({ }, { __mode = "k" })
	local class = common.classes.CalcsTab
	local realBuildOutput, realGet = class.BuildOutput, class.GetMiscCalculator
	local function make(tab)
		owed[tab] = nil
		local func, base = tab.calcs.getMiscCalculator(tab.build)
		tab.miscCalculator = { func, base }
		BRIDGE_MISC_COUNT.made = BRIDGE_MISC_COUNT.made + 1
	end
	class.BuildOutput = function(self, ...)
		owed[self] = nil
		if BRIDGE_MISC_PASS ~= "late" then
			return realBuildOutput(self, ...)
		end
		local calcs = self.calcs
		local real = calcs.getMiscCalculator
		calcs.getMiscCalculator = function() end
		local ok, err = xpcall(function(...) return realBuildOutput(self, ...) end, debug.traceback, ...)
		calcs.getMiscCalculator = real
		if not ok then
			error(err, 0)
		end
		owed[self] = true
		BRIDGE_MISC_COUNT.late = BRIDGE_MISC_COUNT.late + 1
	end
	local function plain(tab)
		local calcs, skills = tab.calcs, tab.mainOutput and tab.mainOutput.SkillDPS or { }
		local initEnv, perform, full = calcs.initEnv, calcs.perform, calcs.calcFullDPS
		calcs.initEnv = function() return { player = { output = { } } } end
		calcs.perform = function() end
		calcs.calcFullDPS = function() return { skills = skills } end
		local ok, func = pcall(calcs.getMiscCalculator, tab.build)
		calcs.initEnv, calcs.perform, calcs.calcFullDPS = initEnv, perform, full
		if not ok then
			error(func, 0)
		end
		BRIDGE_MISC_COUNT.plain = BRIDGE_MISC_COUNT.plain + 1
		return func
	end
	class.GetMiscCalculator = function(self, wanted)
		if owed[self] then
			if wanted == "plain" then
				return plain(self), nil
			end
			if wanted ~= true then  -- (Build.lua 1400, after each recalculation: a function that makes it when called)
				return function(...)
					return (self:GetMiscCalculator(true))(...)
				end, nil
			end
			make(self)
		end
		return realGet(self)
	end
end)()

-- (PERF192) PoB's cost-warning loop on one shared environment.
-- After the main pass and Full DPS, calcs.buildOutput "MAIN" (Modules/Calcs.lua 533-576) calculates EVERY active skill once more,
-- each in an environment of its own set up from nothing (calcs.buildActiveSkill), for its "not enough Mana / Life / Rage to use"
-- lists, which the search scores (objective.COST_WARNINGS), and for GlobalCache.cachedData.MAIN, which a what-if's cost check reads
-- (setCostShort). PoB's own calcFullDPS does the same work on ONE environment, reset between skills with its `accelerate` table
-- (Calcs.lua 420-432): BRIDGE_COST_LOOP = "shared" (POE2_COST_LOOP, builder/pob/engine.py) runs the loop that way. A skill keeps
-- its own environment where calcFullDPS gives it one (another weapon set) and where the setup itself depends on the group asked
-- for (CalcSetup.lua 2181 / 2250 / 2380: a disabled main group is set up only while it is the main one; checked: every
-- "mainSocketGroup" in Modules/Calc*.lua). Each cache entry keeps its own output and skill (the shared environment moves on).
-- One write of that setup lasts: made with the skill's own group as the main one, it holds the group's chosen skill to the group's
-- skills (CalcSetup.lua 2397-2399), and the saved code carries the choice, so the shared loop writes it too (POE2T37077: "nil" for
-- "1" in the code of a group never made main; a choice past a shrunken group's last skill would have stayed past it).
-- "own": PoB untouched. The equality check: POE2_CALCS_PASS=check, which shares it in one of its two PoBs.
BRIDGE_COST_LOOP = BRIDGE_COST_LOOP or "own"
BRIDGE_COST_COUNT = { shared = 0, own = 0 }
;(function()  -- (a function: the main chunk is at LuaJIT's 200-local limit)
	local calcs = require("Modules.CalcBase")
	local ALL = { nodeAlloc = true, requirementsItems = true, requirementsGems = true, skills = true, everything = true }
	local inside = 0  -- (calcs.perform running: a trigger's or a mirage's own request, not the loop's)
	local held  -- (the shared environment of the buildOutput under way)
	local function guarded(real, before, after)
		return function(...)
			local kept = before()
			local out = { pcall(real, ...) }
			after(kept)
			if not out[1] then
				error(out[2], 0)
			end
			return unpack(out, 2, table.maxn(out))
		end
	end
	local function shared(env, mode, skill, uuid)
		local group, owner = skill.socketGroup, env.build
		local main = owner.skillsTab.socketGroupList[env.mainSocketGroup]
		if not (group and group.usingSkillSet == env.weaponSet and main and main.enabled) or env.weaponSetEnvs or (held and held.no) then
			return false
		end
		if held then
			held.env = calcs.initEnv(owner, mode, env.override, held.spec)
		else
			local own, player, enemy, minion = calcs.initEnv(owner, mode, env.override)
			held = { env = own, spec = { cachedPlayerDB = player, cachedEnemyDB = enemy, cachedMinionDB = minion, accelerate = ALL } }
		end
		local own = held.env
		held.spec.env = own
		if own.weaponSetEnvs or own.weaponSet ~= env.weaponSet then
			held.no = true
			return false
		end
		own.buildBreakdown = false
		own.limitedSkills = { }
		for id in pairs(env.limitedSkills or { }) do
			own.limitedSkills[id] = true
		end
		for _, active in ipairs(own.player.activeSkillList) do
			if cacheSkillUUID(active, own) == uuid then
				if group.displaySkillList and #group.displaySkillList > 0 then
					group.mainActiveSkill = math.min(#group.displaySkillList, group.mainActiveSkill or 1)
				end
				own.player.mainSkill = active
				calcs.perform(own, true)
				local entry = GlobalCache.cachedData[mode][uuid]
				if entry then
					entry.Env = setmetatable({ player = setmetatable({ output = own.player.output, mainSkill = active },
						{ __index = own.player }) }, { __index = own })
				end
				return true
			end
		end
		return false
	end
	-- (a new build's CalcsTab loads Modules/Calcs.lua again, CalcsTab.lua 29, which writes its functions anew into the one CalcBase
	-- table: buildOutput and buildActiveSkill are hooked again before a recalculation that finds them bare; perform is
	-- CalcPerform.lua's, loaded once)
	local output, one
	local function install()
		if calcs.buildOutput ~= output then
			output = guarded(calcs.buildOutput, function()
				local kept = { held, inside }
				held, inside = nil, 0
				return kept
			end, function(kept) held, inside = kept[1], kept[2] end)
			calcs.buildOutput = output
		end
		if calcs.buildActiveSkill ~= one then
			local real = calcs.buildActiveSkill
			one = function(env, mode, skill, uuid, limited)
				if mode == "MAIN" and inside == 0 and not limited and uuid and shared(env, mode, skill, uuid) then
					BRIDGE_COST_COUNT.shared = BRIDGE_COST_COUNT.shared + 1
					return
				end
				BRIDGE_COST_COUNT.own = BRIDGE_COST_COUNT.own + 1
				return real(env, mode, skill, uuid, limited)
			end
			calcs.buildActiveSkill = one
		end
	end
	local hooked = false
	local class = common.classes.CalcsTab
	local buildOutput = class.BuildOutput
	class.BuildOutput = function(self, ...)
		if BRIDGE_COST_LOOP == "shared" then
			if not hooked then
				calcs.perform = guarded(calcs.perform, function() inside = inside + 1 end, function() inside = inside - 1 end)
				hooked = true
			end
			install()
		end
		return buildOutput(self, ...)
	end
end)()

-- (R10 TREE1; 1.0.0 line 1514, an OVERCOUNT fix) "The effect Radius of all Jewels that modify Passives in a radius has been
-- lowered by 30%. This includes Unique items, and existing items will be affected by this change." PoB (0.5 code) keeps
-- the 0.5 radii (Data.lua jewelRadii "0_1": Small 1000 / Medium 1150 / Large 1300 / Very Large 1500, x the game constant
-- PassiveTreeJewelDistanceMultiplier 1.2) and builds each socket's and keystone's nodesInRadius from them when a tree
-- loads. Under the 1.0 rules (BRIDGE_RULES10 before each call; until it is set, POE2_RULES at start: builder/rules10.py)
-- every radius's squared bounds are taken x 0.7^2 (the radius x 0.7), the "Variable" rings' inner bound too (the HEADLINE:
-- RESEARCH101 R101-29, MEDIUM-LOW: PassiveJewelRadii holds a ring's inner and outer edges in one row, e.g. Small ring
-- 800-1100 -> 560-770; cutting only the outer edge would empty every ring from Small up), and the trees already loaded
-- are re-read. The ROW (rings untouched: both edges at 0.5's) rides on radiusInfo as `ringRow` (the 11 Dec table settles it).
-- Every reader
-- of the radius goes through outerSquared / innerSquared (PassiveTree, the bridge's radiusInfo and enlargedNodes), so one
-- place. Only while PoB's table still holds the 0.5 numbers: once a PoB or a 1.0 export changes them (or the multiplier),
-- the data is taken as already 1.0 and nothing is scaled twice. The 1.0 tree's own layout (812-848) comes with its data
BRIDGE_RADIUS_SCALE = 1
;(function()  -- (a function: the main chunk is at LuaJIT's 200-local limit)
	local SCALE = 0.7
	-- (the process environment through the Windows API: LuaJIT's os.getenv may read another C runtime's copy, which
	-- misses a variable Python set after start, e.g. a test that starts its engine under POE2_RULES=0.5)
	local function env(name)
		local ok, value = pcall(function()
			local ffi = require("ffi")
			pcall(ffi.cdef, "uint32_t GetEnvironmentVariableA(const char *name, char *buffer, uint32_t size);")
			local buffer = ffi.new("char[?]", 256)
			local size = ffi.C.GetEnvironmentVariableA(name, buffer, 256)
			return size > 0 and size < 256 and ffi.string(buffer, size) or nil
		end)
		if ok then
			return value
		end
		return os.getenv(name)
	end
	local startRules = (env("POE2_RULES") or "1.0"):match("^%s*(.-)%s*$")
	-- (AUDIT67 A67-30, the manager's ruling: ONE switch) The rules in force: BRIDGE_RULES10, which the engine sets from
	-- builder.rules10 before each call (ITEMS1's PobEngine.sync_rules), and until that flag is set, POE2_RULES at start
	-- (the manager 21:11: the ONE accessor is REL1's global rules10_on(), which honours BRIDGE_RULES10; until r10-rel is
	-- on this branch, the same reading here; delete the fallback at the merge)
	local function rulesOn()
		-- (TRAIN171: through REL1's one accessor; the per-call flag first, else TREE1's start value read through the
		-- Windows API, passed to the accessor as its value)
		if rawget(_G, "BRIDGE_RULES10") ~= nil then
			return rules10_on()
		end
		return rules10_on(startRules)
	end
	local function radiiOf05()
		local list = data.jewelRadius
		return list and list[1] and list[1].outer == 1000 and list[2] and list[2].outer == 1150 and list[3]
			and list[3].outer == 1300 and list[4] and list[4].outer == 1500
			and data.gameConstants["PassiveTreeJewelDistanceMultiplier"] == 1.2
	end
	local function wanted()
		return (rulesOn() and radiiOf05()) and SCALE or 1
	end
	BRIDGE_TREE1_RULES_ON = rulesOn  -- (the Unravelling block below reads the same switch)
	-- the squared bounds at the wanted scale (at 1: PoB's own numbers again, so a switch back to 0.5 restores them)
	local function scaleRadii()
		local scale = wanted()
		if data.jewelRadius and radiiOf05() then
			local m = data.gameConstants["PassiveTreeJewelDistanceMultiplier"]
			for _, info in ipairs(data.jewelRadius) do
				info.outerSquared = (info.outer * scale * m) ^ 2
				info.innerSquared = (info.inner * scale * m) ^ 2
				local ring = scale ~= 1 and info.inner > 0  -- (R101-29's ROW: the 0.5 ring)
				info.ringRowInnerSquared = ring and (info.inner * m) ^ 2 or nil
				info.ringRowOuterSquared = ring and (info.outer * m) ^ 2 or nil
			end
		end
		BRIDGE_RADIUS_SCALE = scale
	end
	local function inRadius(centre, tree, sockets)
		local out = { }
		for index, info in ipairs(data.jewelRadius) do
			out[index] = { }
		end
		for _, node in pairs(tree.nodes) do
			if node.x and node.y and node ~= centre and not node.isBlighted and node.group and not node.isProxy
				and not node.group.isProxy and (sockets and not node.isMastery or not sockets and not node.OnlyImage
				and not node.isSocket) then
				local dx, dy = node.x - centre.x, node.y - centre.y
				local d2 = dx * dx + dy * dy
				for index, info in ipairs(data.jewelRadius) do
					if d2 <= info.outerSquared and info.innerSquared <= d2 then
						out[index][node.id] = node
					end
				end
			end
		end
		return out
	end
	local function reread(tree)
		for _, socket in pairs(tree.sockets or { }) do
			if socket.nodesInRadius and socket.x and socket.y then
				socket.nodesInRadius = inRadius(socket, tree, true)
			end
		end
		for _, keystone in pairs(tree.keystoneMap or { }) do
			if keystone.nodesInRadius and keystone.x and keystone.y then
				keystone.nodesInRadius = inRadius(keystone, tree, false)
			end
		end
	end
	-- each loaded tree is re-read when its radius sets were read at another scale (main:Init loads the latest tree before
	-- this file, at PoB's 1; a rules switch changes the scale): done[tree] = the scale its sets hold
	local done = setmetatable({ }, { __mode = "k" })
	local function rereadLoaded()
		for _, tree in pairs(__mainObject__.main.tree or { }) do
			if (done[tree] or 1) ~= BRIDGE_RADIUS_SCALE then
				reread(tree)
			end
			done[tree] = BRIDGE_RADIUS_SCALE
		end
	end
	local realSet = data.setJewelRadiiGlobally
	data.setJewelRadiiGlobally = function(...)
		local out = { realSet(...) }
		scaleRadii()
		rereadLoaded()
		return unpack(out)
	end
	if not data.jewelRadius and data.jewelRadii and latestTreeVersion then
		data.setJewelRadiiGlobally(latestTreeVersion)  -- (Data.lua keeps no table: its setter returns nothing)
	elseif data.jewelRadius then
		scaleRadii()
		rereadLoaded()
	end
	-- (A67-30) before each bridge call: a rules switch since the last call re-scales, re-reads the trees, drops the
	-- bridge's enlarged-radius sets and recalculates the build
	local realDispatch = bridge_dispatch
	function bridge_dispatch(method, jsonArgs)
		if data.jewelRadius and wanted() ~= BRIDGE_RADIUS_SCALE then
			scaleRadii()
			rereadLoaded()
			for spec in pairs(enlargedCache) do
				enlargedCache[spec] = nil
			end
			if build then
				recalc()
			end
		end
		return realDispatch(method, jsonArgs)
	end
end)()

-- (R10 TREE1) The jewel radius scale in force: 0.7 under the 1.0 rules (1.0.0 line 1514), 1 under 0.5 or 1.0 data
function bridge.radiusScale()
	local rings = { }
	for index, info in ipairs(data.jewelRadius or { }) do
		if info.inner > 0 then
			rings[#rings + 1] = { index = index, inner = math.sqrt(info.innerSquared), outer = math.sqrt(info.outerSquared),
				rowInner = info.ringRowInnerSquared and math.sqrt(info.ringRowInnerSquared) or nil,
				rowOuter = info.ringRowOuterSquared and math.sqrt(info.ringRowOuterSquared) or nil }
		end
	end
	return { scale = BRIDGE_RADIUS_SCALE, rings = rings }
end

-- (R10 TREE1; 1.0.0 lines 787-792, UNDER / NEW) The Unravelling under 1.0: "now requires Waking Dream, and is now a
-- multi-choice Passive with 4 options available. One of these options grants the previous benefits from Unravelling, with
-- the other 3 being: Your Chaos Damage also contributes to Freeze Buildup. / ... to Flammability and Ignite Magnitudes. /
-- ... to Shock Chance." and (line 792) "The Inner Turmoil Ascendancy Passive Skill has been removed." In PoB's 0.5 tree
-- The Unravelling's only way in is through Inner Turmoil (Volatility -> Inner Turmoil -> Chaos Damage -> Unravelling),
-- so with Inner Turmoil gone it could never be taken. Until the 1.0 tree comes (11 Dec), under the 1.0 rules: the Chaos
-- Damage small passive before it hangs off Waking Dream instead of Inner Turmoil (the same 4 points from the start as in
-- 0.5; best judgment, RE-CHECK at the 1.0 tree export), and the node carries the chosen option's lines: option 1 PoB's
-- own ("Grants Unravelling"), 2-4 the notes' texts, which MECH148's conditions.unravelling_10_mods reads. The search picks
-- the option (tree.py unravelling_choice). Only on a tree whose Unravelling is the 0.5 single node next to Inner Turmoil:
-- a 1.0 tree's own options and links are its own. Under 0.5 every change is put back.
BRIDGE_UNRAVELLING_OPTION = 1
;(function()
	local OPTIONS = {
		false,
		{ "Your Chaos Damage also contributes to Freeze Buildup" },
		{ "Your Chaos Damage also contributes to Flammability and Ignite Magnitudes" },
		{ "Your Chaos Damage also contributes to Shock Chance" },
	}
	local function named(tree, name)
		for _, node in pairs(tree.nodes) do
			if node.dn == name and node.ascendancyName == "Acolyte of Chayula" then
				return node
			end
		end
	end
	-- {unravelling, chaos, turmoil, waking} of a 0.5-shaped tree, else nil (cached per tree)
	local shapes = setmetatable({ }, { __mode = "k" })
	local function shape(tree)
		if shapes[tree] == nil then
			local unr, turmoil, waking = named(tree, "Unravelling"), named(tree, "Inner Turmoil"), named(tree, "Waking Dream")
			local chaos
			for _, id in ipairs(unr and turmoil and waking and not unr.isMultipleChoice and unr.linkedId or { }) do
				for _, other in ipairs(turmoil.linkedId) do
					if other == id then
						chaos = tree.nodes[id]
					end
				end
			end
			shapes[tree] = chaos and { unr = unr, chaos = chaos, turmoil = turmoil, waking = waking,
				sd = unr.sd } or false
		end
		return shapes[tree] or nil
	end
	local function unlink(a, b)
		for i = #a.linked, 1, -1 do
			if a.linked[i] == b then
				table.remove(a.linked, i)
			end
		end
	end
	local function link(a, b)
		unlink(a, b)
		a.linked[#a.linked + 1] = b
	end
	-- the spec's links: 1.0 (Chaos Damage on Waking Dream) or 0.5 (on Inner Turmoil)
	local specState = setmetatable({ }, { __mode = "k" })
	local function relink(spec, on)
		local sh = spec and spec.tree and shape(spec.tree)
		if not sh or (specState[spec] or false) == on then
			return false
		end
		local chaos, turmoil, waking = spec.nodes[sh.chaos.id], spec.nodes[sh.turmoil.id], spec.nodes[sh.waking.id]
		if not (chaos and turmoil and waking) then
			return false
		end
		if on then
			unlink(chaos, turmoil); unlink(turmoil, chaos); link(chaos, waking); link(waking, chaos)
		else
			unlink(chaos, waking); unlink(waking, chaos); link(chaos, turmoil); link(turmoil, chaos)
		end
		specState[spec] = on
		return true
	end
	-- the tree node's lines: the option's under 1.0, PoB's own under 0.5 (the spec takes them at BuildAllDependsAndPaths)
	local treeOption = setmetatable({ }, { __mode = "k" })
	local function relabel(tree, option)
		local sh = shape(tree)
		if not sh or (treeOption[tree] or 1) == option then
			return false
		end
		local lines = OPTIONS[option]
		local sd = { }
		for _, line in ipairs(lines or sh.sd) do
			sd[#sd + 1] = line
		end
		sh.unr.sd = lines and sd or sh.sd
		tree:ProcessStats(sh.unr)
		treeOption[tree] = option
		return true
	end
	-- the rules and the option in force on the build's spec: true when anything changed (the caller recalculates)
	local function sync()
		local spec = build and build.spec
		if not spec or not spec.tree then
			return false
		end
		local on = BRIDGE_TREE1_RULES_ON()
		local option = on and BRIDGE_UNRAVELLING_OPTION or 1
		local a = relink(spec, on)
		local b = relabel(spec.tree, option)
		if a or b then
			spec:BuildAllDependsAndPaths()
			return true
		end
		return false
	end
	local realDispatch = bridge_dispatch
	function bridge_dispatch(method, jsonArgs)
		if sync() then
			recalc()
		end
		return realDispatch(method, jsonArgs)
	end
	-- (tests and tree.py) set the option (1-4; nil: read only): {option, lines, applies (the 0.5-shaped tree under 1.0)}
	function bridge.unravellingOption(args)
		local k = args and tonumber(args.option)
		if k and OPTIONS[k] ~= nil then
			BRIDGE_UNRAVELLING_OPTION = k
			if sync() then
				recalc()
			end
		end
		local sh = build and build.spec and build.spec.tree and shape(build.spec.tree)
		return { option = BRIDGE_UNRAVELLING_OPTION, applies = (sh and BRIDGE_TREE1_RULES_ON()) and true or false,
			lines = sh and sh.unr.sd or { }, count = #OPTIONS }
	end
end)()

-- (R10 REL1, the manager 9 Dec 08:02, TREE1's turn 6; 1.0.0 line 1514) An imported 0.5 build under the 1.0 rules: the
-- passives its code allocated (args.ids) that PoB no longer holds after the load, each with the radius jewel that held it
-- at the 0.5 radius and not at the 1.0 one. PoB prunes an allocated passive it can't connect to the start unless an
-- Intuitive Leap-like jewel's or a From Nothing keystone's radius covers it (PassiveSpec BuildAllDependsAndPaths
-- 1953-2005), so the 30% smaller radius (TREE1's block above: BRIDGE_RADIUS_SCALE) drops such passives at load. `jewel`
-- is nil for a passive dropped for another reason (e.g. an ascendancy passive 1.0 removed). The 0.5 radius is the radius
-- in force / 0.7 under the 1.0 rules, whether TREE1's block scaled PoB's 0.5 table or PoB / the export carries 1.0's own
-- radii (then BRIDGE_RADIUS_SCALE is 1): so this keeps naming the jewel after 11 Dec; under 0.5, the radius in force.
function bridge.radiusDropped(args)
	local spec = build.spec
	local scale = rules10_on() and 0.7 or 1
	local holders = { }
	for socketId, itemId in pairs(spec.jewels or { }) do
		local socket = spec.nodes[socketId]
		local item = itemId and itemId ~= 0 and build.itemsTab.items[itemId]
		local jd = item and item.jewelData
		local info = item and item.jewelRadiusIndex and data.jewelRadius and data.jewelRadius[item.jewelRadiusIndex]
		if socket and socket.alloc and jd and info then
			if jd.intuitiveLeapLike then
				holders[#holders + 1] = { centre = socket, item = item, info = info }
			end
			for keyName in pairs(jd.fromNothingKeystones or { }) do
				for _, node in pairs(spec.nodes) do
					if node.type == "Keystone" and node.name and node.name:lower() == keyName then
						holders[#holders + 1] = { centre = node, item = item, info = info }
					end
				end
			end
		end
	end
	local out = { }
	for _, id in ipairs(args.ids or { }) do
		local node = spec.nodes[id]
		if node and not spec.allocNodes[id] then
			local row = { id = id, name = node.dn or node.name, type = node.type }
			for _, h in ipairs(holders) do
				if node.x and h.centre.x then
					local dx, dy = node.x - h.centre.x, node.y - h.centre.y
					local d2 = dx * dx + dy * dy
					local s2 = scale * scale
					local inOld = d2 <= h.info.outerSquared / s2 and h.info.innerSquared / s2 <= d2
					local inNow = d2 <= h.info.outerSquared and h.info.innerSquared <= d2
					if inOld and not inNow then
						row.jewel = h.item.title or h.item.name
						row.centre = h.centre.dn or h.centre.name
						break
					end
				end
			end
			out[#out + 1] = row
		end
	end
	table.sort(out, function(a, b) return a.id < b.id end)
	return { dropped = out, scale = scale }
end

-- (GGG1, the 1.0 rule "never waiting on PoB") PoB's passive tree "1_0", made from GGG's own 1.0 tree export
-- (github.com/grindinggear/poe2-skilltree-export, "1.0.0 preview" 73854d1, 11 Dec 2026) by builder/pob/ggg_tree.py into
-- the folder builder/pob/engine.py names in BRIDGE_TREE10_DIR (builder/pob/tree10.py: data/pob-tree-1_0). No PoB file is
-- written: PoB reads "TreeData/<version>/tree.lua" with io.open from its src folder, so the read of "TreeData/1_0/tree.lua"
-- is sent to that folder and every other "TreeData/1_0/<file>" (the art) to PoB's own 0_5 copy (the 1.0 export's nodes
-- name the same sprites; new ascendancies draw with a sibling's frames). The version is registered (treeVersionList /
-- treeVersions) whenever the file is there, so a build saved on 1_0 loads. NEW builds (PoB's newBuild / a new spec use
-- latestTreeVersion) are made on 1_0 only while the 1.0 rules are on (rules10_on, read at every bridge call) AND
-- POE2_TREE asks for 1.0 (read once at start, as TREE10UI's page switch: builder.data.tree_switch): otherwise PoB's own latest (0_5) as before.
BRIDGE_TREE10 = { version = "1_0", base = latestTreeVersion, loaded = false }
;(function()
	local dir = rawget(_G, "BRIDGE_TREE10_DIR")
	if type(dir) ~= "string" or not treeVersions then
		return
	end
	local probe = io.open(dir .. "/tree.lua", "r")
	if not probe then
		return
	end
	probe:close()
	local VERSION = BRIDGE_TREE10.version
	if not treeVersions[VERSION] then
		treeVersions[VERSION] = { display = VERSION, num = 1.0 }
		table.insert(treeVersionList, VERSION)
	end
	local realOpen = io.open
	io.open = function(path, mode, ...)
		if type(path) == "string" then
			local rest = path:match("^TreeData[/\\]1_0[/\\](.+)$")
			if rest then
				if rest == "tree.lua" then
					if mode and mode:find("[wa]") then
						return nil, "tree 1_0 is read only (GGG1: builder/pob/tree10.py makes it)"
					end
					return realOpen(dir .. "/tree.lua", mode, ...)
				end
				return realOpen("TreeData/0_5/" .. rest, mode, ...)
			end
		end
		return realOpen(path, mode, ...)
	end
	-- The 1.0 classes PoB has no unarmed "weapon" for (Data.lua's data.unarmedWeaponData, keyed by the class's
	-- integerId; a class without one stops every calculation at CalcSetup.lua 2120 / CalcPerform.lua 287). From the
	-- game's Characters table (data/game-26650308 Characters.json: IntegerId, MinDamage, MaxDamage, WeaponSpeed 606 ms
	-- = PoB's 1.65 attacks/s): Duelist 3: 2-6, Shadow 4: 2-5, Templar 5: 2-6. Rows PoB has are left alone.
	if data and data.unarmedWeaponData and data.characterConstants then
		for id, range in pairs({ [3] = { 2, 6 }, [4] = { 2, 5 }, [5] = { 2, 6 } }) do
			if not data.unarmedWeaponData[id] then
				data.unarmedWeaponData[id] = { type = "None", AttackRate = 1.65,
					CritChance = data.characterConstants["unarmed_base_critical_strike_chance"] / 100,
					PhysicalMin = range[1], PhysicalMax = range[2] }
			end
		end
	end
	BRIDGE_TREE10.loaded = true
	BRIDGE_TREE10.dir = dir
	-- (GGG2; AUDIT76 A67-124) builder/pob/engine.py sets BRIDGE_TREE10_WANTED from builder.data.tree_switch (the ONE
	-- reader of POE2_TREE: "1.0" / "1_0" / "1"); the env read is kept only for a state booted without it
	local wanted = rawget(_G, "BRIDGE_TREE10_WANTED")
	if wanted == nil then
		local raw = (bridge_env("POE2_TREE") or ""):match("^%s*(.-)%s*$")
		wanted = raw == "1.0" or raw == "1_0" or raw == "1"
	end
	BRIDGE_TREE10.env = wanted and true or false
	local function current()
		return (BRIDGE_TREE10.env and rules10_on()) and VERSION or BRIDGE_TREE10.base
	end
	-- PoB loads a tree version lazily (main:LoadTree, from a spec's Init), but a new build reads
	-- main.tree[latestTreeVersion] before any spec exists (Modules/Build.lua 520: buildMode.latestTree, read by
	-- ItemsTab.lua 333), so a version is loaded before it becomes the latest. LoadTree also sets the jewel radii to
	-- that version's: the open build's own are put back.
	local function use(v)
		local main = __mainObject__ and __mainObject__.main
		if main and main.tree and not main.tree[v] then
			main:LoadTree(v)
			if build and build.spec and build.spec.treeVersion and data and data.setJewelRadiiGlobally then
				data.setJewelRadiiGlobally(build.spec.treeVersion)
			end
		end
		latestTreeVersion = v
	end
	use(current())
	local realDispatch = bridge_dispatch
	function bridge_dispatch(method, jsonArgs)
		local v = current()
		if v ~= latestTreeVersion then
			use(v)
		end
		return realDispatch(method, jsonArgs)
	end
end)()

-- (GGG1) Which tree new builds get and whether the 1_0 tree is available: { latest, loaded, wanted, dir, spec }
function bridge.treeVersion10()
	return {
		latest = latestTreeVersion,
		loaded = BRIDGE_TREE10.loaded,
		wanted = BRIDGE_TREE10.env or false,
		dir = BRIDGE_TREE10.dir,
		spec = build and build.spec and build.spec.treeVersion or nil,
		-- (Launch.lua 113: an error in PoB's OnFrame, a build's Init among them, is kept here, not raised)
		prompt = __mainObject__ and __mainObject__.promptMsg or nil,
	}
end

-- (REQ1; THE USER 18 Dec 2026: "we need to add item rarity as an optional requirement") ItemRarityIncrease: the
-- build's increased Rarity of Items found, as the game applies it, for the request's item rarity floor
-- (Floors.item_rarity). PoB sums every LootRarity modifier it parses (gear, passives, jewels, flasks / charms as its
-- config uses them) into output.EffectiveLootRarityMod (CalcPerform 1450, calcLib.mod: (1 + INC) x MORE); this is that,
-- minus 1, x 100, with the two rarity lines PoB leaves unparsed (ModCache: nil, so never applied) put right:
-- - "Your other Modifiers to Rarity of Items found do not apply" (unique_gloves_item_rarity_only_+% /
--   unique_body_armour_item_rarity_only_+%: Gravebind, and Loreweave's Andvarius rolls; checked: Mods.json /
--   ModType.json of game-27491293 and poe2db's Gravebind / Andvarius / Loreweave pages, 18 Dec): PoB parses the rarity
--   line above it and keeps every other rarity modifier, an OVERCOUNT. With such an item applied only that item's own
--   LootRarity counts (two such items: both items' own, summed; UNVERIFIED how the game combines two, LOW);
-- - "You cannot increase the Rarity of Items found" (cannot_increase_rarity_of_dropped_items: NoItemRarity /
--   UniqueNoItemRarity1 in the game's Mods; no current item found on poe2db, 18 Dec): an increase reads 0 (a
--   reduction still counts).
-- Written in every pass (this env's own items: a gear what-if reads its trial item's lines), where calcs.perform ends.
-- (TRAIN187A FIX REQUEST, 19 Dec: no new top-level locals in this chunk, LuaJIT's limit of 200; kept in the bridge
-- namespace, as MECHR45 did with HAND_MEAN_FIELDS)
bridge.RARITY = {
	exclusive = "your other modifiers to rarity of items found do not apply",
	blocked = "you cannot increase the rarity of items found",
	lines = { "implicitModLines", "explicitModLines", "enchantModLines", "runeModLines" },
}
function bridge.setItemRarity(env)
	local player = env and env.player
	if not (player and player.modDB and player.output) then
		return
	end
	local modDB = player.modDB
	local increase = (calcLib.mod(modDB, nil, "LootRarity") - 1) * 100
	local exclusive, blocked = nil, false
	for _, item in pairs(player.itemList or { }) do
		if type(item) == "table" then
			for _, key in ipairs(bridge.RARITY.lines) do
				for _, modLine in ipairs(item[key] or { }) do
					local text = tostring(modLine.line or ""):lower()
					local active = not item.CheckModLineVariant or item:CheckModLineVariant(modLine)
					if active and text:find(bridge.RARITY.exclusive, 1, true) then
						exclusive = exclusive or { }
						exclusive[tostring(item.modSource or "")] = true
					elseif active and text:find(bridge.RARITY.blocked, 1, true) then
						blocked = true
					end
				end
			end
		end
	end
	if exclusive then
		local own = 0
		for _, entry in ipairs(modDB:Tabulate("INC", nil, "LootRarity")) do
			if entry.mod and exclusive[tostring(entry.mod.source or "")] then
				own = own + (entry.value or 0)
			end
		end
		increase = own
	end
	if blocked and increase > 0 then
		increase = 0
	end
	player.output.ItemRarityIncrease = increase
	player.output.ItemRarityExclusive = exclusive and 1 or 0
	player.output.ItemRarityBlocked = blocked and 1 or 0
end
