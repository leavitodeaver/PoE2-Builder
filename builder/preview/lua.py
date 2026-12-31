"""The Lua that adds the 1.0 preview gems (gems.json) to PoB's data, as engine/bridge.lua adds Untether (COV34): each
skill set up as PoB's Data.lua sets up the skills it loads (929-965) and each gem as its setupGem does (980-1052).

Levels: a gem is revealed at one level (model.shown_level). Damage and cost at the other levels follow the curve
reference's (gems.json curve_reference, a 0.5.5 attack's, LOW): value(L) = shown value x ref(L) / ref(shown). Level
requirements and each stat set's actorLevel / effectiveness come from the reference too. Attack speed is a constant
(poe2db's "Attack Speed: N% of base" is PoB's attackSpeedMultiplier N - 100, as Boneshatter's -40 is the game's 60%).
"""

from __future__ import annotations

import json
from functools import cache

from builder.preview import _gems_file, base_rows, gem_rows
from builder.preview.readings import payoff_stage, stage_damage


def lua_value(value) -> str:
    """A Python value (dict / list / str / number / bool) as a Lua literal."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value)  # JSON string escapes are valid Lua escapes for this text (no \u past ASCII used)
    if isinstance(value, dict):
        return "{ " + " ".join(f"[{lua_value(k)}] = {lua_value(v)}," for k, v in value.items()) + " }"
    if isinstance(value, (list, tuple)):
        return "{ " + " ".join(f"{lua_value(v)}," for v in value) + " }"
    raise TypeError(f"no Lua literal for {value!r}")


INSTALLER = r"""
if not PREVIEW_1_0_INSTALLED then
	local refName = %(ref)s
	local ref = data.skills[refName]
	if not ref then
		error("preview_1_0: the curve reference skill " .. refName .. " is missing from PoB's data")
	end
	local refSet = ref.statSets[1]
	-- (PREVIEW3) "skills that enter Stealth" (Conceal's requirement): PoB has no such skill type, so the preview adds one
	-- past PoB's last number, carried only by preview skills that enter Stealth (gems.json: Shroud)
	-- (PREVIEW4) likewise the skills that create Shades (Volatile Shades), Sand Disks (Sandstorm) and Buried Blades
	-- (Galvanising Blades), carried only by the preview skills whose text says so (gems.json)
	for _, name in ipairs({ "PreviewStealth", "PreviewShades", "PreviewSandDisks", "PreviewBuriedBlades" }) do
		if not SkillType[name] then
			local last = 0
			for _, number in pairs(SkillType) do
				if type(number) == "number" and number > last then
					last = number
				end
			end
			SkillType[name] = last + 1
		end
	end
	local function setUp(skill, id)
		-- as Data.lua 929-965 sets up every skill it loads
		skill.id = id
		skill.modSource = "Skill:" .. id
		skill.statSets = skill.statSets or { }
		for _, statSet in pairs(tableConcat({ skill }, skill.statSets)) do
			statSet.statMap = statSet.statMap or { }
			setmetatable(statSet.statMap, data.skillStatMapMeta)
			statSet.statMap._grantedEffect = skill
		end
		data.skills[id] = skill
	end
	local function addGem(row, skill)
		-- as Data.lua's setupGem
		local gem = {
			name = row.name, baseTypeName = row.name, gameId = row.id, variantId = row.grantedEffectId,
			grantedEffectId = row.grantedEffectId, tags = row.tags, gemType = row.gemType, tagString = row.tagString,
			weaponRequirements = row.weaponRequirements, reqStr = row.reqStr, reqDex = row.reqDex, reqInt = row.reqInt,
			Tier = row.tier, naturalMaxLevel = row.support and 1 or 20, preview = true,
		}
		gem.id = row.id
		gem.grantedEffect = skill
		gem.additionalGrantedEffects = { }
		gem.grantedEffectList = { skill }
		data.gems[row.id] = gem
		data.gemForSkill[skill] = row.id
		data.gemsByGameId[gem.gameId] = data.gemsByGameId[gem.gameId] or { }
		data.gemsByGameId[gem.gameId][gem.variantId] = gem
		data.gemNameForModSource[skill.modSource] = gem.name
		local baseName = row.support and (row.name .. " Support") or row.name
		data.gemForBaseName[baseName:lower()] = row.id
		data.gemForBaseName[row.name:lower()] = data.gemForBaseName[row.name:lower()] or row.id
	end
	local function types(list)
		local out = { }
		for _, name in ipairs(list) do
			if not SkillType[name] then
				error("preview_1_0: no SkillType " .. name)
			end
			out[SkillType[name]] = true
		end
		return out
	end
	local function keyset(list)
		local out = { }
		for _, name in ipairs(list) do
			out[name] = true
		end
		return out
	end
	local function addActive(row)
		local m = row.model
		local shown = ref.levels[m.shown_level]
		local levels, setLevels = { }, { }
		for level = 1, 40 do
			local r = ref.levels[level]
			-- (R10 NEWD1) a cost a use (Mana), a channelled skill's cost a second (PoB's ManaPerMinute, Data/Costs.lua
			-- Divisor 60; AUDIT67 A67-8), or none (a Spirit-reserving skill: model.spirit, PoB's spiritReservationFlat
			-- as act_int.lua's persistent skills; NEWS1's Grim Bargain, Cloak of Darkness, Scrap Collector)
			local cost = { }
			if m.mana then
				local scaled = m.mana * r.cost.Mana / shown.cost.Mana
				if m.cost_per_second then
					cost.ManaPerMinute = math.max(1, math.floor(scaled * 60 + 0.5))
				else
					cost.Mana = math.max(1, math.floor(scaled + 0.5))
				end
			end
			levels[level] = {
				-- (a buff skill with no damage: no damage_pct, no baseMultiplier)
				-- (RECHECK2B A80-17) model.damage_by_level: the files' own damage by level (1-40), no curve scaling
				baseMultiplier = (m.damage_by_level and m.damage_by_level[level] and m.damage_by_level[level] / 100)
					or (m.damage_pct and (m.damage_pct / 100 * r.baseMultiplier / shown.baseMultiplier)) or nil,
				attackSpeedMultiplier = m.attack_speed_pct and (m.attack_speed_pct - 100) or nil,
				levelRequirement = r.levelRequirement,
				cost = cost, spiritReservationFlat = m.spirit,
				cooldown = m.cooldown, storedUses = m.storedUses,
			}
			setLevels[level] = { actorLevel = refSet.levels[level].actorLevel }
			-- (R10 NEWD3) a damage-over-time skill (Soul Extraction): model.dot_per_minute at the shown level, other
			-- levels on model.dot_curve's first stat (a PoB skill's own level curve), the first stat of model.stats
			if m.dot_per_minute then
				local curve = data.skills[m.dot_curve].statSets[1].levels
				setLevels[level][1] = m.dot_per_minute * curve[level][1] / curve[m.shown_level][1]
				setLevels[level].statInterpolation = { 1 }
			end
		end
		local skill = {
			name = row.name, baseTypeName = row.name, color = row.color, description = row.description,
			-- (R10 NEWD3) no weapon list: nil, as PoB's spells (an empty table made PoB refuse every weapon: "Main Hand
			-- weapon is not usable with this skill", probe POE2T15061)
			skillTypes = types(row.skillTypes), weaponTypes = row.weaponTypes and keyset(row.weaponTypes) or nil,
			castTime = m.attack_time_ms and (m.attack_time_ms / 1000) or 1, preview = true,
			qualityStats = { }, levels = levels,
			statSets = {
				[1] = {
					label = row.name,
					incrementalEffectiveness = refSet.incrementalEffectiveness,
					statDescriptionScope = "skill_stat_descriptions",
					baseFlags = keyset(m.baseFlags),
					constantStats = m.constantStats,
					stats = m.stats,
					levels = setLevels,
				},
			},
		}
		setUp(skill, row.grantedEffectId)
		addGem(row, skill)
	end
	local function typeList(list)
		-- (a support's require / exclude lists in PoB's form: SkillType numbers, any of them)
		local out = { }
		for _, name in ipairs(list) do
			if not SkillType[name] then
				error("preview_1_0: no SkillType " .. name)
			end
			table.insert(out, SkillType[name])
		end
		return out
	end
	local function addSupport(row)
		local m = row.model
		local skill = {
			name = row.name, description = row.description, color = row.color, support = true, preview = true,
			requireSkillTypes = typeList(m.requireSkillTypes),
			addSkillTypes = { }, excludeSkillTypes = typeList(m.excludeSkillTypes or { }), gemFamily = row.families,
			ignoreMinionTypes = m.ignoreMinionTypes,
			levels = { [1] = { levelRequirement = 0, manaMultiplier = m.manaMultiplier }, },
			statSets = {
				[1] = {
					label = row.name,
					incrementalEffectiveness = refSet.incrementalEffectiveness,
					statDescriptionScope = "gem_stat_descriptions",
					baseFlags = { },
					constantStats = m.constantStats,
					stats = { },
					levels = { [1] = { actorLevel = 1 }, },
				},
			},
		}
		setUp(skill, row.grantedEffectId)
		addGem(row, skill)
	end
	for _, row in ipairs(%(rows)s) do
		-- a gem PoB already has by that name wins (release day: PoB's real 1.0 data replaces the preview row)
		local taken = data.gemForBaseName[(row.support and (row.name .. " support") or row.name):lower()]
		if not data.skills[row.grantedEffectId] and not taken then
			if row.support then
				addSupport(row)
			else
				addActive(row)
			end
		end
	end
	for _, row in ipairs(%(bases)s) do
		-- a base PoB already has wins (release day); else a copy of its nearest base with the card's numbers
		if not data.itemBases[row.name] then
			-- (ITEMS10, TRAIN179B's 'no base Montante') the template under any name it has (as given, its 1.0 name, its
			-- 0.5 name: like_names): the first this engine's own PoB data holds, whatever the process-wide reading said
			local like
			for _, name in ipairs(row.likes or { row.like }) do
				like = like or data.itemBases[name]
			end
			if not like then
				error("preview_1_0: no base " .. table.concat(row.likes or { row.like }, " / "))
			end
			local base = copyTable(like)
			base.implicit = nil
			base.req = row.req
			if row.weapon then
				for key, value in pairs(row.weapon) do
					base.weapon[key] = value
				end
			end
			if row.armour and base.armour then -- (FIX2: a body armour's own defences, Runemastered Maji Platemail)
				for key, value in pairs(row.armour) do
					base.armour[key] = value
				end
			end
			if row.flask and base.flask then -- (ITEMS14: a preview flask base's own numbers, Anemic Flask)
				for key, value in pairs(row.flask) do
					base.flask[key] = value
				end
			end
			data.itemBases[row.name] = base
		end
	end
	PREVIEW_1_0_INSTALLED = true
	-- (TRAIN171's blocker) the bridge's gem-name index, if a call built it before this install, is rebuilt
	GEM_DATA_VERSION = (GEM_DATA_VERSION or 0) + 1
end
"""

COLORS = {"str": 1, "dex": 2, "int": 3}


def _lua_row(row: dict) -> dict:
    out = {k: row[k] for k in ("name", "grantedEffectId", "id", "gemType", "support", "tagString", "skillTypes",
                               "reqStr", "reqDex", "reqInt", "tier", "description") if k in row}
    out["tags"] = {tag: True for tag in row["tags"]}
    if row.get("weaponTypes"):
        out["weaponTypes"] = row["weaponTypes"]
        out["weaponRequirements"] = ", ".join(row["weaponTypes"])
    if row.get("families"):
        out["families"] = row["families"]
    reqs = {"str": row.get("reqStr", 0), "dex": row.get("reqDex", 0), "int": row.get("reqInt", 0)}
    out["color"] = COLORS[max(reqs, key=reqs.get)]
    model = dict(row["model"])
    held = model.pop("held_stages", None)
    if held and model.get("damage_pct") is not None:  # a staged channel, as one release at its payoff stage (readings.py): the hold's damage over the hold's time
        stage = payoff_stage(held["maximum"], held["more_per_additional_pct"])
        model["damage_pct"] = model["damage_pct"] * stage_damage(stage, held["more_per_additional_pct"])
        if model.get("damage_by_level"):
            model["damage_by_level"] = [v * stage_damage(stage, held["more_per_additional_pct"]) for v in model["damage_by_level"]]
        model["attack_time_ms"] = held["attack_time_ms"] * stage
        # (PoB reads a skill's own attack time from castTime under this stat, CalcOffence 2737-2739; level.attackTime is
        # only read on its off-hand path, so a Worldcutter using it scored at the weapon's speed)
        model["stats"] = [*model["stats"], "cast_time_overrides_attack_duration"]
    if "constantStats" in model:
        model["constantStats"] = [list(pair) for pair in model["constantStats"]]
    out["model"] = model
    return out


def like_names(like: str) -> list[str]:
    """(ITEMS10, TRAIN179B 13 Dec 01:10: 'preview_1_0: no base Montante') Every name a preview base row's template base
    may carry: `like` as given first, then its 1.0 name and its 0.5 name (renames10.base_renames, GAP4's table by
    BaseItemTypes Id). base_rows() names it by a PROCESS-wide reading (rules10.on() and not models.pob_data_05()), which
    can disagree with an engine's own PoB data (a test's override, the cached installer); the install takes the first
    name the engine's data holds. Unambiguous for today's rows: no template is a name 1.0 swaps (Ultra Greatsword ->
    Montante, Pious Sceptre -> Chronal Sceptre; the rest unrenamed; checked: scratch/items10/likes.py over
    base_renames_1_0.json). A branch without the table: `like` alone."""
    try:
        from builder.renames10 import base_renames

        table = base_renames()
    except (ImportError, AttributeError, OSError):
        table = {}
    names = [like, table.get(like)] + [old for old, new in table.items() if new == like]
    return list(dict.fromkeys(n for n in names if n))


@cache
def installer() -> str:
    """The Lua chunk that installs every preview gem (idempotent per Lua state)."""
    rows = [_lua_row(row) for row in gem_rows()]
    bases = [{k: base[k] for k in ("name", "like", "req", "weapon", "armour", "flask") if k in base} | {"likes": like_names(base["like"])}
             for base in base_rows()]
    return INSTALLER % {"ref": lua_value(_gems_file()["curve_reference"]["skill"]), "rows": lua_value(rows),
                        "bases": lua_value(bases)}
