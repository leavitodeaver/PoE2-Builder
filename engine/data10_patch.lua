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
		-- (MISSING6, U96: Electrocution Trap's and Weaver Trap's alternate quality) as the trap weapons' "Traps have N%
		-- Surpassing Chance to Rearm" (builder/preview/traps.py); and a hired companion's Life
		["trap_rearm_surpassing_%_chance"] = {
			mod("HazardRearmChance", "BASE", nil),
		},
		["companion_maximum_life_+%"] = {
			mod("MinionModifier", "LIST", { mod = mod("Life", "INC", nil) }),
		},
		-- (MISSING6, U96: Flicker Strike's alternate quality, mapped by nothing) "30% more Damage with Hits against Enemies that
		-- are on Full Life"
		["active_skill_damage_+%_final_against_enemies_on_full_life"] = {
			mod("Damage", "MORE", nil, ModFlag.Hit, 0, { type = "ActorCondition", actor = "enemy", var = "FullLife" }),
		},
		-- (MECHR47, REFBUILD1 row (n), the manager 19 Dec 20:41; an UNDERCOUNT x2 where it applies) 1.0's skills that hit
		-- with BOTH weapons carry display_skill_hits_with_both_weapons_when_dual_wielding ("Both weapons [Hit] separately
		-- while Dual Wielding", skill_stat_descriptions.csd 40862; 58 sets in game-27491293). PoB doubles a skill's hits
		-- through skill_double_hits_when_dual_wielding or active_skill_damage_+%_final_while_dual_wielding (SkillStatMap
		-- 284 / 1055); 43 of the 58 sets carry the latter, so PoB already scores them as two hits. The other 15 don't, and
		-- PoB alternates their hands: Cyclone (Cyclone, Sand-, Blood-Enhanced: it has a 35% less attack speed line instead),
		-- Blade Conduit, Gladiator's Prowess' Strike, Eviscerate, Earthshatter (Slam, Explosion), Volcanic Fissure,
		-- Guillotine, Shade Dash and the Sword Slash shockwaves (two of those can't be dual wielded).
		-- (checked: the 1.0 export's Skills/*.lua per set; poe2db 1.0 pages, 19 Dec: Gladiator's Prowess, Cyclone ("While
		-- Dual Wielding, 35% less attack speed and both weapons Hit separately"), Blade Conduit, Eviscerate (1.0.0C: the
		-- line added as a description fix), Boneshatter ("... with 30% less damage"); 1.0.0 notes lines 577 / 599 / 1680;
		-- PoB-PoE2 dev at ce3850661 (19 Dec) maps no display stat either.)
		-- PoB's own reading of the flag is each hand hitting separately with its own damage: (MH + OH) / 2 a hit, two hits a
		-- use at 2 / (1/MH + 1/OH) speed (CalcOffence 1287 / 3208 / 4832), each hand's crit, ailments and leech its own.
		["display_skill_hits_with_both_weapons_when_dual_wielding"] = {
			skill("doubleHitsWhenDualWielding", true),
		},
		-- (MECHR67 row 10, FRESHFIX1 D29; an OVERCOUNT) Innervate's 1.0 cost, "Supported Skills have 50% less chance to
		-- Shock" (support_innervate_chance_to_shock_+%_final -50, sup_dex.lua's constantStats in game-27491293; poe2db's
		-- Innervate page the same words, FRESHPLAN1's read). The export maps the same stat of Lasting Shock and
		-- Conduction to EnemyShockChance MORE in their own statMaps, and this one nowhere, so both the Shocks and
		-- innervate_10's up-time (which reads ShockChancePerHit) came from the whole chance.
		["support_innervate_chance_to_shock_+%_final"] = {
			mod("EnemyShockChance", "MORE", nil),
		},
		-- (MISSING4; an UNDERCOUNT, up to x2 on its Poison) Viper Strike, "Targets can be affected by +1 Poison from this Skill
		-- at the same time while you are Dual Wielding" (number_of_additional_poison_stacks_while_dual_wielding 1). PoB maps
		-- Escalating Poison's number_of_additional_poison_stacks to these two; this one is mapped nowhere, so its second
		-- Poison was never counted.
		["number_of_additional_poison_stacks_while_dual_wielding"] = {
			mod("PoisonStacks", "BASE", nil, 0, 0, { type = "Condition", var = "DualWielding" }),
			mod("PoisonCanStack", "FLAG", true, 0, 0, { type = "Condition", var = "DualWielding" }),
		},
		-- (MISSING4; an UNDERCOUNT, up to x1.3 on the disks) the Sandstorm support, "Sand Disks created by Supported Skills Gain
		-- 30% of damage as extra Lightning damage". Every Sand Disk part of a skill carries is_sand_disk_stat_set (12 player
		-- skills on 27643583) and no other part does, so the mark switches the gain on for that part only.
		["is_sand_disk_stat_set"] = {
			mod("Condition:SandDiskSet", "FLAG", true),
		},
		["sand_disk_non_skill_physical_damage_%_to_gain_as_lightning"] = {
			mod("DamageGainAsLightning", "BASE", nil, 0, 0, { type = "Condition", var = "SandDiskSet" }),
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
			-- (U399, FIX3 31 Dec 2026) What the game's row leaves out of an added set (`ignored`). Acidic Concoction's cloud and Explosion
			-- had the flask's radius, 1.8 m: the game names 1.5 m for the cloud (its "secondary" radius; poe2db Acidic_Concoction, 30 Dec
			-- 2026, "Cloud radius is 1.5 metres") and none for the Explosion, which is of that cloud: 1.5 m for both, the Explosion's
			-- UNVERIFIED. It moves the clear rating alone. The two others it leaves out stay as they were: the flask charges of a throw
			-- (a reader asks the part that is counted, and the throw is paid either way) and "Poisons you inflict can stack infinitely".
			-- POE2_PART_IGNORES=0: as before.
			local RADIUS, cloud = "active_skill_base_area_of_effect_radius", nil
			for _, add in ipairs(want.add) do
				for _, pair in ipairs(add.constantStats) do
					cloud = pair[1] == "active_skill_base_secondary_area_of_effect_radius" and pair[2] or cloud
				end
			end
			local ignores = (bridge_env or os.getenv)("POE2_PART_IGNORES") ~= "0"
			for _, add in ipairs(want.add) do
				local set = copy(base)
				set.label = add.label
				set.baseEffectiveness = add.baseEffectiveness
				set.incrementalEffectiveness = add.incrementalEffectiveness
				set.baseFlags = copy(add.baseFlags)
				set.statMap = nil
				set.constantStats = set.constantStats or { }
				for _, name in ipairs(ignores and add.ignored or { }) do
					for _, have in ipairs(set.constantStats) do
						if have[1] == name and name == RADIUS and cloud then
							have[2] = cloud
						end
					end
				end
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
	M.weaponParry(file, skills)
	M.bloodforged(file, skills)
	return skills
end

-- 6. BLOODFORGED_10 (ROLES13; ROLES12's sweep, scratch/roles12/sweep.txt): three live Bloodforged prefixes grant a
--    trigger-only skill PoB's 1.0 export lacks, and PoB's "Grants Skill: <name>" lookup lands on the SUPPORT gem of that
--    name, so PoB built nothing (score 0). Each is the game's own effect (game 27491293 GrantedEffects /
--    GrantedEffectStatSets / ...PerLevel, scratch/roles13/bf.py + consts.py), built on a copy of PoB's support-granted
--    twin, which has the same per-level damage, constant stats and effectiveness:
--    - TriggeredElementalDischargeOnConsumeIgnitePlayer (Mods ConquerorsGrantsTriggerElementalDischargeOnConsumeIgnite1,
--      "Trigger Elemental Discharge when you Consume Ignite"): TriggeredElementalDischargePlayer's damage table at every
--      level (BaseEffectiveness 2, the same FloatStats), but "to deal Fire Damage" only (ActiveSkills
--      triggered_elemental_discharge_on_consume_ignite's description; the support's deals the types consumed), so it
--      deals no Cold or Lightning (DealNoCold / DealNoLightning beside the set's own DealNoPhysical / DealNoChaos), and
--      its Cooldown 1 s, 1 stored use at EVERY level (the support's twin has it at level 1 only)
--    - TriggeredAcceleratedGrowthOnDrenchPlayer (ConquerorsGrantsTriggerAcceleratedGrowthOnDrench1, "Trigger Accelerated
--      Growth when you Drench an enemy"): the tier-2 plant, TriggeredExplosiveGrowthPlayerTwo's numbers exactly
--      (BaseEffectiveness 1.5, radius 25, secondary 20, 3000 ms delay; 225-338 Physical at level 20), no Cooldown.
--      From patch 1.0.1 it is the tier-1 plant, TriggeredExplosiveGrowthPlayer's numbers exactly (BaseEffectiveness 1,
--      18, 10, 1200 ms; 150-225): its notes, "Fixed a bug where the Accelerated Growth skill granted by modifiers was
--      using the stats granted by the Malignant Growth skill instead", and game 27643583's stat set, all 40 levels
--      (PATCH101's find; scratch/roles18/grow.py). `since101` names it; the overlay's own game build decides
--    - TriggeredCraterFromEnduranceChargePlayer (ConquerorsGrantsSpendEnduranceChargeToTriggerCraterOnSlamLanding1,
--      "Spend an Endurance Charge if able when you Slam to Trigger Crater"): TriggeredCraterPlayer's numbers exactly (3
--      Fissures, limit 9, 80% Physical to Fire, radius 15, 10 s; the same BaseMultiplier per level), no Cooldown
--    Each copy loses SkillGrantedBySupport and the support-trigger stat, and is fromItem; the bridge grants it to an item
--    carrying the line (bridge.bloodforgedGrants), marked triggered. Added only while PoB lacks the id (nothing twice).
M.LAST_1_0_0_BUILD = 27491293  -- (builder/search/live_stats.py's: the last build whose data is 1.0.0's)

-- The game build PoB's data was made from: the overlay's manifest.json, as builder/live_build.py reads it (0: none).
local gameBuild
function M.gameBuild()
	if gameBuild == nil then
		local f = BRIDGE_DATA10 and BRIDGE_DATA10.dir and io.open(BRIDGE_DATA10.dir .. "/manifest.json", "rb")
		gameBuild = f and tonumber(f:read("*a"):match('"game_build"%s*:%s*"?(%d+)')) or 0
		if f then
			f:close()
		end
	end
	return gameBuild
end

M.BLOODFORGED_10 = {
	TriggeredElementalDischargeOnConsumeIgnitePlayer = { file = "sup_int", from = "TriggeredElementalDischargePlayer",
		name = "Elemental Discharge", label = "Elemental Discharge", dropStat = "triggered_by_supported_spell_consuming_ignite_freeze_shock_on_hit",
		noDamage = { "Cold", "Lightning" }, cooldown = 1, storedUses = 1 },
	TriggeredAcceleratedGrowthOnDrenchPlayer = { file = "sup_int", from = "TriggeredExplosiveGrowthPlayerTwo",
		since101 = "TriggeredExplosiveGrowthPlayer",
		name = "Accelerated Growth", label = "Accelerated Growth", dropStat = "skill_triggered_by_support_which_grants_it" },
	TriggeredCraterFromEnduranceChargePlayer = { file = "sup_str", from = "TriggeredCraterPlayer",
		name = "Crater", label = "Crater", dropStat = "skill_triggered_by_support_which_grants_it" },
}
M.applied.bloodforged = 0

function M.bloodforged(file, skills)
	for id, want in pairs(M.BLOODFORGED_10) do
		local fromId = want.since101 and M.gameBuild() > M.LAST_1_0_0_BUILD and want.since101 or want.from
		local from = want.file == file and skills[fromId]
		if from and skills[id] == nil and from.statSets and from.statSets[1] then
			local g = copy(from)
			g.name = want.name
			g.hidden = nil
			g.fromItem = true
			g.bloodforged10 = { from = fromId }
			if SkillType and g.skillTypes then
				g.skillTypes[SkillType.SkillGrantedBySupport] = nil
			end
			for _, row in pairs(g.levels or { }) do
				if want.cooldown then
					row.cooldown = want.cooldown
					row.storedUses = want.storedUses
				end
			end
			for _, set in ipairs(g.statSets) do
				set.label = want.label
				local kept = { }
				for _, name in ipairs(set.stats or { }) do
					if name ~= want.dropStat then
						table.insert(kept, name)  -- (the flag stats sit after the per-level values': positions stay)
					end
				end
				set.stats = kept
				local entry = want.noDamage and set.statMap and set.statMap["elemental_discharge_no_physical_chaos_damage"]
				if entry and entry[1] then
					for _, kind in ipairs(want.noDamage) do
						local m = copy(entry[1])
						m.name = "DealNo" .. kind
						table.insert(entry, m)
					end
				end
			end
			skills[id] = g
			M.applied.bloodforged = M.applied.bloodforged + 1
		end
	end
end

-- 4. engine/data10_parry.lua (tools/pbexport/weapon_parry10.py, from the game files; PBEXPORT9, ITEMS26's UNDERCOUNT):
--    the game's WEAPON Parry skills (ParrySwordTwoHandPlayer, ParryDaggerPlayer), which PoB's 1.0 export lacks. Each is
--    built on a copy of PoB's own ParryPlayer (the sets share its statMap, baseMods, flags and implicit stats), with the
--    game's own constant stats, per-level BaseMultiplier and crit (none: the weapon's own), without the buckler's
--    per-level "added Physical per 5 shield Armour and Evasion" stats and without the ShieldSkill / ReadiedSkill types.
--    The two-hand sword's is no shieldAttack (a Weapon 1 attack with the sword). The off-hand dagger's stays a Weapon 2
--    attack (PoB has no other off-hand-only attack), and engine/bridge.lua lets it past PoB's shield check
--    (weaponParry10.offHand). Added only while PoB's data has ParryPlayer and not the skill itself (nothing twice).
--    Granted where PoB's "Grants Skill: Parry" on an item of one of the skill's bases (weaponParry10.bases, the game's
--    BaseItemTypes carrying the grant implicit) gave the buckler's ParryPlayer (bridge installLedgerSkill), or from an
--    item line tagged {tags:LedgerSkill_<id>}.
local parry
local function parryData()
	if parry == nil then
		local chunk = loadfile((BRIDGE_DATA10_PATCH_DIR or ".") .. "/data10_parry.lua")
		parry = chunk and chunk() or { skills = { } }
	end
	return parry
end
M.applied.weaponParry = 0

function M.weaponParry(file, skills)
	local data = parryData()
	local from = data.from and skills[data.from]
	if not from or not from.statSets or not from.statSets[1] then
		return
	end
	for id, want in pairs(data.skills or { }) do
		if want.file == file and skills[id] == nil then
			local g = copy(from)
			g.fromTree = nil
			g.fromItem = true
			g.weaponParry10 = { offHand = want.offHand, from = data.from, bases = copy(want.bases or { }) }
			for _, name in ipairs(want.dropTypes or { }) do
				if SkillType and SkillType[name] then
					g.skillTypes[SkillType[name]] = nil
				end
			end
			for level, row in pairs(g.levels or { }) do
				row.baseMultiplier = want.baseMultiplier[level]
				row.critChance = want.critChance and want.critChance[level] or nil
			end
			local set = g.statSets[1]
			set.constantStats = copy(want.constantStats)
			if not want.offHand and set.baseFlags then
				set.baseFlags.shieldAttack = nil
			end
			-- drop the buckler-only stats and their per-level values (a level row holds one value per leading stat,
			-- in order, with statInterpolation alongside)
			local drop = { }
			for _, name in ipairs(want.dropStats or { }) do
				drop[name] = true
			end
			local kept, keptAt = { }, { }
			for i, name in ipairs(set.stats or { }) do
				if not drop[name] then
					table.insert(kept, name)
					table.insert(keptAt, i)
				end
			end
			for level, row in pairs(set.levels or { }) do
				local out = { }
				for k, v in pairs(row) do
					if type(k) ~= "number" and k ~= "statInterpolation" then
						out[k] = v
					end
				end
				local interp = { }
				for newIndex, oldIndex in ipairs(keptAt) do
					if row[oldIndex] ~= nil then
						out[newIndex] = row[oldIndex]
						interp[newIndex] = row.statInterpolation and row.statInterpolation[oldIndex] or nil
					end
				end
				if next(interp) then
					out.statInterpolation = interp
				end
				set.levels[level] = out
			end
			set.stats = kept
			skills[id] = g
			M.applied.weaponParry = M.applied.weaponParry + 1
			M.addedParry = M.addedParry or { }
			M.addedParry[id] = true
		end
	end
end

-- 4b. (PBEXPORT11, REFBUILD1's row: THE USER's dual-sword Parry group was dropped at load) the GEM of a weapon Parry
--    the game grants as a weapon pair's default skill (data10_parry.lua `gem`: ParrySwordPlayer, SkillGemParrySword,
--    in CharacterMeleeSkills for One Hand Sword + One Hand Sword and Two Hand Sword + One Hand Sword). PoB's 1.0
--    CharacterMeleeSkills.lua names the gem but its Gems.lua lacks it, so Data.lua resolved that pair's Parry to false
--    and a saved group holding it (gemId Metadata/Items/Gem/SkillGemParrySword) lost its skill. Added as a copy of
--    PoB's own buckler Parry gem (its tags / type) under the game's id, variant and name, only while Gems.lua lacks it
--    and the skill was added (section 4). Its name is "Parry" as in the game: engine/bridge.lua keeps the buckler's
--    gem first for the name (gemForBaseName) and leaves this one out of the gem dump (weaponParry10Gem).
--    (U393, FIX3 31 Dec 2026; an UNDERCOUNT) The same for the two that an item grants (the two-handed sword's and the off-hand
--    dagger's: weaponPairs 0; the game has a gem for each, SkillGems 1012 and 1013, 27643583). PoB gives "+N to Level of all Melee
--    Skills" to a granted skill through its gem alone (CalcSetup, applyGemMods), so without one the sword's Parry stayed at level 1:
--    50 % of the weapon's damage for the 76 % of level 6. The buckler's Parry and Raise Shield have theirs, and all 40 levels, in the
--    1.0 data (checked: other.lua and Gems.lua of game-27643583; PoB's own 0.5 data has one level). POE2_PARRY_GEMS=0: as before.
M.applied.weaponParryGems = 0

function M.gems(gems)
	local data = parryData()
	local buckler
	for _, gem in pairs(gems) do
		if type(gem) == "table" and gem.grantedEffectId == data.from then
			buckler = gem
		end
	end
	for id, want in pairs(data.skills or { }) do
		local spec = want.gem
		local wanted = spec and ((spec.weaponPairs or 0) > 0 or (bridge_env or os.getenv)("POE2_PARRY_GEMS") ~= "0")
		if wanted and buckler and M.addedParry and M.addedParry[id] and gems[spec.id] == nil then
			local gem = copy(buckler)
			gem.name, gem.baseTypeName = spec.name, spec.name
			gem.gameId, gem.variantId, gem.grantedEffectId = spec.gameId, spec.variantId, id
			gem.additionalStatSet1, gem.grantedEffectDisplayOrder = nil, nil
			gem.weaponParry10Gem = true
			gems[spec.id] = gem
			M.applied.weaponParryGems = M.applied.weaponParryGems + 1
		end
	end
end

-- 4c. (MISSING_LIST U231, E0's find, an UNDERCOUNT) a weapon's own attack (Quarterstaff Strike, Bow Shot, Mace Strike ...)
--    when the off hand has no row of its own. 1.0's CharacterMeleeSkills files such an off hand under the weapon class
--    "Any" (the game's table: OffHand 30 on every main hand); 0.5 filed it under "Unarmed", and that is the word this
--    PoB's CalcSetup asks for, so every two-handed weapon, bow and crossbow, a single weapon with a shield, and a Spear
--    with a Buckler had no "Default Attack" group on live data. Now an off hand without its own row reads the "Any" row,
--    as PoB's own later code does (dev branch, itemLib.getDefaultSkills: skills[offType] or skills.Any). A row with its
--    own entry keeps it. By a metatable, not a second entry: Data.lua resolves each list once, in place, with pairs().
--    (FIX2, U358, an UNDERCOUNT) TrapTool too: it stood out because its bases' implicit "Grants Skill: Shrapnel Trap" would
--    give the same skill, but this PoB doesn't load those bases (POE2T38701) and the ones builder/preview/traps.py makes
--    carry no such line, so no plain trap weapon had its free Shrapnel Trap (0 Mana, 3 s, 4 uses). A unique's own text has
--    the line (Rune Gear): engine/bridge.lua reads it as display text, as PoB does a Spear's "Grants Skill: Spear Throw".
--    Left as it is: this PoB calls a shield "Unarmed" too, so a One Hand Sword or Spear beside a shield reads its
--    empty-hand row, not "Any"; the two sword skills have the same numbers, the two spear skills differ by 0.4 m of reach
--    (Skills/other.lua of game-27643583).
M.applied.defaultAttackRows = 0

function M.characterMeleeSkills(byMainHand)
	for _, byOffHand in pairs(byMainHand) do
		local any = type(byOffHand) == "table" and byOffHand.Any
		if any then
			setmetatable(byOffHand, { __index = function()
				return any
			end })
			M.applied.defaultAttackRows = M.applied.defaultAttackRows + 1
		end
	end
	return byMainHand
end

-- 5. WEAPON_ROWS_10 (PBEXPORT9; ITEMS26's find, an UNDERCOUNT): weapon rows PoB's base export wrote with a damage key
--    twice (the converted base damage, then the hidden added damage as its own key: Lua keeps the last), so the row
--    lost the converted part. tools/pbexport/regen_pob_data.py's fix_bases_damage_sum makes the export write one sum
--    per type from now on; the live overlay's rows are put right here. Each fix applies only while the loaded row
--    still holds exactly the wrong values (`wrong`): a regenerated row, or a game change to the base, is left alone.
--    The sweep (scratch/pbexport9/base_sweep.py: every 1.0 weapon row of game-27464856 against the game's WeaponTypes
--    damage split by its hidden conversion implicits plus its hidden added implicits) found this one row; every other
--    row of the 393 matches the game.
M.WEAPON_ROWS_10 = {
	-- (WeaponTypes 25-230 Lightning after CrossbowImplicit's 100%-less-Physical conversion, plus the hidden implicit
	-- CrossbowImplicitLightningDamageUnique1's added 0-67: 25-297; PoB wrote "LightningMax = 230, LightningMax = 67")
	["Runeforged Sturdy Crossbow"] = { file = "crossbow", wrong = { LightningMin = 25, LightningMax = 67 },
		right = { LightningMin = 25, LightningMax = 297 } },
}
M.applied.weaponRows = 0

function M.bases(file, itemBases)
	for name, fix in pairs(M.WEAPON_ROWS_10) do
		local base = fix.file == file and itemBases[name]
		local weapon = base and base.weapon
		if weapon then
			local still = true
			for k, v in pairs(fix.wrong) do
				still = still and weapon[k] == v
			end
			if still then
				for k, v in pairs(fix.right) do
					weapon[k] = v
				end
				M.applied.weaponRows = M.applied.weaponRows + 1
			end
		end
	end
	return itemBases
end

return M
