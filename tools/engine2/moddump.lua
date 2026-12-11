-- ENGINE3 (PLAN §3.3, the modifier level): bridge.engine3ModDump, added at RUN TIME by tools/engine2/record_golden.py
-- (engine/bridge.lua is not edited: it is at Lua's 200-local limit). It reads PoB's last full calculation,
-- build.calcsTab.mainEnv (what bridge.stats / facts read), and returns every modifier in its stores with its source:
--   actors.player / enemy / minion: env.<actor>.modDB's mods (ModDB: mods[name] = {mod, ...}) plus its conditions and
--     multipliers tables, and the parent store's mods if it has one (ModStore.parent);
--   skills: each entry of env.player.activeSkillList, its skillModList (a ModList: an array of mods) and its name.
-- Each mod: name, type, value, flags, keywordFlags, source and its tags (Modules/ModTools.lua modLib.createMod).
-- Functions and cycles become "<function>" / "<deep>". Order is PoB's table order (it varies between processes:
-- compare.py sorts each source's mods); nothing here changes the build.
-- Everything is inside the assignment (no new top-level local).
bridge.engine3ModDump = function(args)
	local function clean(v, depth)
		local t = type(v)
		if t == "function" then return "<function>" end
		if t == "userdata" or t == "thread" then return "<" .. t .. ">" end
		if t ~= "table" then
			if t == "number" and (v ~= v or v == math.huge or v == -math.huge) then return tostring(v) end
			return v
		end
		if depth > 6 then return "<deep>" end
		local n, keys = #v, 0
		for _ in pairs(v) do keys = keys + 1 end
		if n > 0 and keys == n then
			local out = { }
			for i = 1, n do out[i] = clean(v[i], depth + 1) end
			return out
		end
		local out = { }
		for k, x in pairs(v) do
			if type(k) ~= "table" and type(k) ~= "function" then
				out[type(k) == "string" and k or ("[" .. tostring(k) .. "]")] = clean(x, depth + 1)
			end
		end
		return out
	end
	local function mod(m)
		local tags = { }
		for i, tag in ipairs(m) do tags[i] = clean(tag, 1) end
		return { name = m.name, type = m.type, value = clean(m.value, 1), flags = m.flags or 0,
			keywordFlags = m.keywordFlags or 0, source = m.source or "", tags = tags }
	end
	local function store(db)
		local out = { }
		if db == nil then return out end
		if db.mods then  -- a ModDB
			for _, list in pairs(db.mods) do
				for _, m in ipairs(list) do out[#out + 1] = mod(m) end
			end
		else  -- a ModList
			for _, m in ipairs(db) do out[#out + 1] = mod(m) end
		end
		return out
	end
	local env = build.calcsTab and build.calcsTab.mainEnv
	if not env then return { error = "no mainEnv" } end
	local actors = { }
	for _, which in ipairs({ "player", "enemy", "minion" }) do
		local actor = env[which]
		if actor and actor.modDB then
			local db = actor.modDB
			actors[which] = { mods = store(db), conditions = clean(db.conditions or { }, 1),
				multipliers = clean(db.multipliers or { }, 1),
				parent = db.parent and store(db.parent) or nil }
		end
	end
	-- A skill's skillModList is a ModList whose parent is its baseSkillModList (CalcPerform.lua 1205,
	-- CalcActiveSkill.lua 290), whose parent is the actor's modDB (CalcActiveSkill.lua 510-512): the skill's own
	-- modifiers are the chain up to (not including) the actor's modDB, dumped above. POE2T19609 dumped skillModList
	-- alone (5 modifiers for Boneshatter): `base` adds the rest of the chain.
	local skills = { }
	for i, skill in ipairs(env.player and env.player.activeSkillList or { }) do
		local effect = skill.activeEffect and skill.activeEffect.grantedEffect
		local actorDB = skill.actor and skill.actor.modDB or (env.player and env.player.modDB)
		local base, depth, list = { }, 0, skill.skillModList and skill.skillModList.parent
		while list and list ~= actorDB and depth < 8 do
			for _, m in ipairs(store(list)) do base[#base + 1] = m end
			list, depth = list.parent, depth + 1
		end
		skills[#skills + 1] = { index = i, name = effect and effect.name or "?",
			slot = skill.slotName or (skill.socketGroup and skill.socketGroup.slot) or "",
			main = (skill == env.player.mainSkill), mods = store(skill.skillModList), base = base }
	end
	return { actors = actors, skills = skills }
end
