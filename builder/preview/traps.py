"""1.0 traps (NEWS1; AUDIT67 A67-9): trap weapons PoB can score, from poe2db's 1.0 pages (8 Dec 2026, PROVISIONAL).

1.0.0 line 84 "Added over 20 Trap base item types"; poe2db's Keywords: "Traps are Two-Handed ranged weapons that require
Dexterity and Intelligence to equip", "Traps cannot be used to Attack directly"; a thrown trap is detonated manually or
by nearby enemies. PoB 0.5 has the 13 trap bases (Data/Bases/traptool.lua, type "TrapTool") with NO weapon data and no
weapon type, so no skill can use one.

What is scored now: the two unique traps whose poe2db cards show weapon numbers (8 Dec):
- Rune Gear (Spike Trap): Physical 19-32, Critical Hit Chance 10%, 1.70 Attacks per Second, and no line that changes
  them (+63 Accuracy, +1 to Level of all Trap Skills, Impale +1, Mana leech, Mana on kill): so the Spike Trap base is
  taken to be 19-32 / 10% / 1.70 (MEDIUM-LOW: inferred from the unique's card).
- Miracle Apparatus (header "Brazier Trap", not among the 13 plain bases): Physical 32-54 with "Adds 18 to 35 Physical
  Damage" -> base 14-19; 1.85 a second with "12% increased Attack Speed" -> base 1.65 (rounded); crit 10% (LOW: inferred).
  Its card shows Fire 7-10 with no line for it: the Brazier Trap base's own local Fire 7-10 (RESEARCH101 R101-33,
  MEDIUM: Brazier Trap is a unique-only base, not on poe2db's Traps list; RE-CHECK at 1.0: the base's WeaponTypes row).
How fast a trap skill goes (RESEARCH101 R101-31, MEDIUM): the trap BASE's Throw Time (0.80 s on every listed base but
Clay Trap's 0.75 s, poe2db's Traps page, 8 Dec), NOT the card's Attacks per Second ("Traps cannot be used to Attack
directly"): PoB's weapon rate is set to 1 / Throw Time (AttackRateBase), so the cards' 1.70 / 1.85 are kept only as the
numbers they show. The skill's cooldown and uses bind first on every scored trap (PoB: one throw a cooldown sustained), so
this moves no trap DPS today. RE-CHECK at 1.0: whether "% increased Attack Speed" shortens the throw (PoB lets it: the
row, MEDIUM-LOW; the headline reading is a fixed throw) and whether stored uses recharge one at a time (PoB) or together.
The other 12 plain bases' numbers are unpublished: they stay without weapon data (a trap skill on one is disabled in PoB,
scores 0, and is never offered as a guess); the 11 Dec export's WeaponTypes rows replace all of this.

Each number is one named constant below; release day replaces them (data/game-<build> WeaponTypes, PoB 1.0).
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

TRAP_TYPE = "TrapTool"  # (PoB 0.5's item type for the 13 trap bases)
# (poe2db 1.0, 8 Dec 2026, provisional) the trap bases with published weapon numbers, from their unique's card
# (RECHECK2 P3, 11 Dec: the installed 1.0 build 27312575, snapshot-27312575) WeaponTypes row 440 (BaseItemTypes 2264
# FourTrap7 'Spike Trap'): DamageMin 21 / DamageMax 43, CritChance 1000, Speed 588 ms; implicit Mods 1923
# (local_impaling_hits_impales_inflicted_+ 1: "Impaling Hits with this Weapon Impale +1 time") + 1999 (a display row).
# Was 19-32 (Rune Gear's card less its lines): an UNDERCOUNT of the base. The implicit isn't installed on the base (PoB's
# uniques carry their own implicit lines; a rare Spike Trap's +1 Impale is an UNDERCOUNT named in the note).
SPIKE_TRAP_PHYS = (21, 43)
SPIKE_TRAP_CRIT = 10.0
SPIKE_TRAP_SPEED = 1.70  # (Rune Gear's card APS: not the throw rate, R101-31; kept as shown)
# (RECHECK2 P3) WeaponTypes row 438 (BaseItemTypes 2262 FourTrap5 'Brazier Trap', a normal drop base, DropLevel 21):
# DamageMin 22 / DamageMax 37, CritChance 1000, Speed 606 ms; implicit 1922 TrapImplicitFireDamageAndSpread1 =
# local_weapon_implicit_hidden_%_base_damage_is_fire 35 (+ ignite_proliferation_radius 15). Read: 35% of the base's
# 22-37 is Fire instead of Physical (LOW: how the game splits the hidden 35% isn't in the files): Physical 14.3-24.05,
# Fire 7.7-12.95. Was 14-19 Physical + 7-10 Fire (the card less its lines; R101-33): an UNDERCOUNT.
BRAZIER_TRAP_BASE = (22, 37)
BRAZIER_TRAP_FIRE_SHARE = 0.35
BRAZIER_TRAP_PHYS = tuple(round(x * (1 - BRAZIER_TRAP_FIRE_SHARE), 2) for x in BRAZIER_TRAP_BASE)
BRAZIER_TRAP_CRIT = 10.0
BRAZIER_TRAP_SPEED = 1.65  # (Miracle Apparatus's 1.85 less its 12%: not the throw rate, R101-31; kept as shown)
TRAP_THROW_TIME = 0.80  # (R101-31, MEDIUM: poe2db Traps page, 8 Dec: every listed base but Clay Trap's 0.75 s)
TRAP_THROW_RATE = 1 / TRAP_THROW_TIME  # (PoB's AttackRateBase for a trap: throws a second before cooldowns)
BRAZIER_TRAP_FIRE = tuple(round(x * BRAZIER_TRAP_FIRE_SHARE, 2) for x in BRAZIER_TRAP_BASE)  # (RECHECK2 P3, LOW split)
# (RECHECK2 P3) AttributeRequirements 1770: Dex 23 / Int 23; level = BaseItemTypes DropLevel 21 (was 53, Miracle
# Apparatus's card: the unique's level, not the base's)
BRAZIER_TRAP_REQ = {"level": 21, "dex": 23, "int": 23}
# (RECHECK2 P3) AttributeRequirements 1772: Dex 34 / Int 34; level = BaseItemTypes DropLevel 33 (was 43, Rune Gear's card)
SPIKE_TRAP_REQ = {"level": 33, "dex": 34, "int": 34}
# (RECHECK2B, AUDIT80 A80-16: "the other trap bases' 1.0 WeaponTypes rows aren't installed" was false; an UNDERCOUNT
# ~x2.4 of a trap build's base damage fixed) EVERY trap base of the installed 1.0 (build 27312575, data/snapshot-27312575):
# WeaponTypes rows 434-455 (DamageMin / DamageMax, CritChance / 100), BaseItemTypes (FourTrap1..13, FourTrap3..13Endgame;
# item class TrapTool; DropLevel), AttributeRequirements (Dex / Int), the implicit Mods' hidden elemental share
# (TrapImplicitFireDamageAndSpread1 local_weapon_implicit_hidden_%_base_damage_is_fire 35; TrapImplicitLightningDamage1
# ..._is_lightning 25; the split LOW, as Brazier's). Each has a DropLevel and no unique-only / no-drop marker in the
# files (scratch/recheck2b/tools/traps_dump.py), so all 22 are offered as plain bases (checked, second source:
# poe2db.tw/us/Traps read 11 Dec 2026: "Traps Item /22", the same numbers and splits, none marked unique-only or legacy).
# name: (DamageMin, DamageMax, crit %, DropLevel, Dex, Int, hidden element, its share)
TRAP_BASES_10 = {
    "Basket Trap": (6, 9, 10.0, 1, 0, 0, None, 0.0),
    "Clay Trap": (8, 14, 10.0, 5, 9, 9, None, 0.0),
    "Clamping Trap": (11, 20, 10.0, 11, 14, 14, None, 0.0),
    "Urn Trap": (13, 20, 10.0, 16, 19, 19, None, 0.0),
    "Brazier Trap": (22, 37, 10.0, 21, 23, 23, "Fire", 0.35),
    "Bladed Trap": (18, 33, 14.0, 26, 28, 28, None, 0.0),
    "Spike Trap": (21, 43, 10.0, 33, 34, 34, None, 0.0),
    "Conduit Trap": (20, 59, 10.0, 38, 39, 39, "Lightning", 0.25),
    "Snare Trap": (28, 47, 10.0, 45, 45, 45, None, 0.0),
    "Lead Trap": (40, 61, 10.0, 48, 48, 48, None, 0.0),
    "Medallion Trap": (34, 56, 12.0, 54, 53, 53, None, 0.0),
    "Clockwork Trap": (31, 58, 10.0, 57, 56, 56, None, 0.0),
    "Refined Trap": (36, 59, 10.0, 61, 54, 64, None, 0.0),
    "Jaw Trap": (39, 73, 10.0, 67, 67, 67, None, 0.0),
    "Amphora Trap": (46, 69, 10.0, 72, 79, 79, None, 0.0),
    "Arsonist's Trap": (59, 98, 10.0, 75, 85, 85, "Fire", 0.35),
    "Lethal Trap": (36, 67, 14.0, 74, 83, 83, None, 0.0),
    "Voltaic Trap": (34, 102, 10.0, 78, 91, 91, "Lightning", 0.25),
    "Hook Trap": (40, 67, 10.0, 76, 87, 87, None, 0.0),
    "Heavy Trap": (59, 88, 10.0, 77, 89, 89, None, 0.0),
    "Mechanised Trap": (41, 75, 10.0, 79, 93, 93, None, 0.0),
    "Masterwork Trap": (43, 71, 10.0, 78, 86, 100, None, 0.0),
}
# (RECHECK2B, the manager's 11:17 NEXT: model them from the 1.0 files) each base's implicit lines, the game's wording
# (BaseItemTypes Implicit_Mods -> Mods -> stats; the text as poe2db's Traps page shows it, 11 Dec 2026). The hidden
# elemental shares are in the weapon numbers above, not here. What PoB makes of each (traps.INSTALLER's parse hook,
# only while a trap weapon is held, on trap skills: the hook's holdsTrap / trapSkill tags):
# - "Traps have 100% Surpassing Chance to Rearm" (Lead, Heavy; trap_rearm_surpassing_%_chance 100) -> PoB's
#   HazardRearmChance 100 (CalcOffence 1648-1649: DPS MORE by the chance, capped at 100): each trap detonates once
#   more (KeywordPopups Surpassing: 100% = exactly once more). Its 4 s re-arm time (trap_implicit_trap_rearm_time_
#   override_ms 4000): missing6.trap_rearm (MISSING6, U93), the second detonation only on a target still there.
# - "Skills which Throw Traps have +1 Cooldown Uses" (Clockwork, Mechanised; trap_skill_added_cooldown_count 1) -> PoB's
#   AdditionalCooldownUses 1: one more stored use; PoB recharges uses one at a time, so the sustained throw rate is
#   unchanged (how 1.0 recharges stored uses isn't in the files: UNVERIFIED, R101-31's open question).
# - "+1 to Trap Limit" (Refined, Masterwork; base_number_of_traps_allowed 1) -> ActiveTrapLimit 1 (on 1.0's 5, A80-22).
# - "Physical Damage is Pinning" (Clamping, Jaw) -> PoB's own parse (Pin build-up; no DPS on its own).
# - "Impaling Hits with this Weapon Impale +1 times" (Spike) -> LedgerImpaleExtraCount 1: bridge setImpale's Impales a
#   hit (Rune Gear's same line, a unique on this base, too).
# - "Snares targets Hit" (Snare, Hook): Snare = Maim + 20% increased MELEE damage taken (KeywordPopups Snare); a trap
#   isn't a Melee weapon (weaponTypeInfo melee = false), so 0 for the trap skill; a Melee main skill of the same build
#   gains it: missing6.snared (MISSING6, U93).
# - "Ignites you inflict spread ..." (Brazier, Arsonist's): spreads to OTHER enemies: 0 on a lone boss, read on maps.
# - The granted skills: the 1.0 files' ItemInherentSkills (not a Mod: no trap implicit is in ModGrantedSkills; checked
#   ItemInherentSkills, ModGrantedSkills, PassiveSkills.GrantedSkill, 11 Dec 2026) give Urn / Amphora Trap Release
#   Toxins (SkillGemReleaseToxins, ReleaseToxinsPlayer: a gas cloud when a trap triggers, 4 s cooldown) and Conduit /
#   Voltaic Trap Conduit (SkillGemTrapConduit, TrapConduitBeamPlayer: a chaining Lightning beam when a trap triggers,
#   1 s cooldown); neither gem has CraftingTypes (no gem drop). Written in PoB 1.0's own form for a base's granted skill
#   ("Grants Skill: Level (1-20) X", its sceptre / wand / amulet bases), read at PoB's middle roll (models.granted_level):
#   the files give no level for an inherent skill (LOW). PoB 0.5 lacks both skills: with the 1.0 overlay off the
#   installer drops the line (no skill; an UNDERCOUNT, as before).
REARM_LINE = "Traps have 100% Surpassing Chance to Rearm"
TRAP_IMPLICITS_10 = {
    "Clamping Trap": ["Physical Damage is Pinning"],
    "Jaw Trap": ["Physical Damage is Pinning"],
    "Spike Trap": ["Impaling Hits with this Weapon Impale +1 times"],
    "Snare Trap": ["Snares targets Hit"],
    "Hook Trap": ["Snares targets Hit"],
    "Lead Trap": ["Trap Rearm time is 4 seconds", REARM_LINE],
    "Heavy Trap": ["Trap Rearm time is 4 seconds", REARM_LINE],
    "Clockwork Trap": ["Skills which Throw Traps have +1 Cooldown Uses"],
    "Mechanised Trap": ["Skills which Throw Traps have +1 Cooldown Uses"],
    "Refined Trap": ["+1 to Trap Limit"],
    "Masterwork Trap": ["+1 to Trap Limit"],
    "Brazier Trap": ["Ignites you inflict spread to other Enemies that stay within 1.5 metres for 0.5 seconds"],
    "Arsonist's Trap": ["Ignites you inflict spread to other Enemies that stay within 1.5 metres for 0.5 seconds"],
    "Urn Trap": ["Grants Skill: Level (1-20) Release Toxins"],
    "Amphora Trap": ["Grants Skill: Level (1-20) Release Toxins"],
    "Conduit Trap": ["Grants Skill: Level (1-20) Conduit"],
    "Voltaic Trap": ["Grants Skill: Level (1-20) Conduit"],
}


def _weapon(name: str) -> dict:
    lo, hi, crit, _drop, _dex, _int, element, share = TRAP_BASES_10[name]
    out = {"PhysicalMin": round(lo * (1 - share), 2), "PhysicalMax": round(hi * (1 - share), 2),
           "CritChanceBase": crit, "AttackRateBase": TRAP_THROW_RATE, "Range": 11}
    if element:
        out[f"{element}Min"], out[f"{element}Max"] = round(lo * share, 2), round(hi * share, 2)
    return out


TRAP_BASES = {name: _weapon(name) for name in TRAP_BASES_10}
# (PoB 0.5's Data/Bases/traptool.lua has 13 names: Clay, Clamping, Shrapnel, Urn, Incense, Bladed, Dart, Spike, Coiled,
# Lead, Medallion, Intricate, Refined; only Incense carries an implicit line, and it is not a 1.0 base) a 1.0 base PoB's
# file lacks is a copy of Spike Trap
POB_05_TRAP_BASES = ("Clay Trap", "Clamping Trap", "Shrapnel Trap", "Urn Trap", "Incense Trap", "Bladed Trap",
                     "Dart Trap", "Spike Trap", "Coiled Trap", "Lead Trap", "Medallion Trap", "Intricate Trap",
                     "Refined Trap")
NEW_BASES = {name: "Spike Trap" for name in TRAP_BASES_10 if name not in POB_05_TRAP_BASES}
# PoB has no ModFlag for traps, so trap weapons get a free bit as their own weapon flag ("with Traps" lines) and match no
# other weapon's lines. (OLD1, U278 (4); E3's finding) The bit stays under 0x80000000, the one it was until 31 Dec: PoB joins
# flags in 32-bit halves (Data/Global.lua or2) and LuaJIT's bit functions give a negative number for that bit, so every
# joining took one from the upper half, where one- and two-handed, melee and ranged stand: a trap counted passives "with
# One Handed Weapons" and not those "with Two Handed Weapons". 0x4000 is free in PoB's list (checked: Data/Global.lua's ModFlag, PoB's own and the 1.0 data's; no other
# ModFlag is added in engine/ or builder/)
TRAP_FLAG_BIT = 0x4000
TRAP_TAGS = ["default", "ranged", "trap", "two_hand_weapon", "twohand", "weapon"]


INSTALLER = r"""
if not PREVIEW_TRAPS_INSTALLED then
	if not ModFlag.Trap then
		ModFlag.Trap = %(bit)s
	end
	data.weaponTypeInfo[%(type)s] = data.weaponTypeInfo[%(type)s]
		or { oneHand = false, melee = false, flag = "Trap", label = "Trap" }
	-- PoB 0.5 ships Data/Bases/traptool.lua but doesn't load it (Modules/Data.lua's itemTypes has no "traptool")
	if not data.itemBases["Spike Trap"] then
		local trapBases = { }
		LoadModule("Data/Bases/traptool")(trapBases)
		for name, base in pairs(trapBases) do
			if not data.itemBases[name] then
				base.hidden = true
				data.itemBases[name] = base
			end
		end
	end
	-- (RECHECK2B, 11 Dec) every 1.0 trap base PoB's data lacks is made here: a copy of its template where PoB has one,
	-- else a plain TrapTool base. PoB's 1.0 overlay (data/pob-data-1_0/game-27312575, current since 11:02) ships an
	-- EMPTY Data/Bases/traptool.lua, so on it no trap base exists to copy (the old copy-only path errored at boot).
	for name in pairs(%(bases)s) do
		if not data.itemBases[name] then
			local like = (%(new)s)[name]
			local base
			if like and data.itemBases[like] then
				base = copyTable(data.itemBases[like])
				base.implicit = nil
			else
				base = { type = %(type)s, quality = 20, tags = { default = true, trap = true, twohand = true },
					implicitModTypes = { }, req = { } }
			end
			data.itemBases[name] = base
		end
	end
	for name, weapon in pairs(%(bases)s) do
		local base = data.itemBases[name]
		if base and not base.weapon then
			-- a base PoB already gives weapon numbers keeps them (release day: PoB 1.0's real data)
			base.type = %(type)s
			base.weapon = copyTable(weapon)
			base.req = copyTable((%(reqs)s)[name])
			local lines = (%(implicits)s)[name]
			if lines then
				-- a granted skill PoB's data lacks (PoB 0.5: Conduit, Release Toxins) is left off, not an unparsed line
				local known, kept = { }, { }
				for _, gem in pairs(data.gems) do
					known[gem.name] = true
				end
				for _, line in ipairs(lines) do
					local skill = line:match("^Grants Skill: Level %%S+ (.+)$")
					if not skill or known[skill] then
						table.insert(kept, line)
					end
				end
				lines = kept
			end
			if lines and #lines > 0 then
				base.implicit = table.concat(lines, "\n")
				base.implicitModTypes = { }
				for i = 1, #lines do
					base.implicitModTypes[i] = { }
				end
			end
			base.tags = base.tags or { }
			for _, tag in ipairs(%(tags)s) do
				base.tags[tag] = true
			end
		end
	end
	-- (RECHECK2B) the 1.0 trap implicits PoB 0.5 doesn't parse (TRAP_IMPLICITS_10's notes), each only while a trap
	-- weapon is held (Condition UsingTrap: CalcPerform sets Using<weaponTypeInfo flag>) and on the skills it is for: not
	-- ModFlag.Trap, since PoB sums HazardRearmChance / AdditionalCooldownUses with skillCfg, which carries no weapon
	-- flags (only weapon1Cfg does; probe POE2T21063 read 0 with the flag). Trap skills = Hazard (Fire Trap's 1.0
	-- preview) or ThrowsTrap (the 1.0 data's own type, where the overlay defines it). TrapBaseNoBossEffect = parsed, a
	-- FLAG nothing reads (no effect on a lone boss)
	local holdsTrap = { type = "Condition", var = "UsingTrap" }
	local trapSkill = { type = "SkillType", skillTypeList = { SkillType.Hazard, SkillType.ThrowsTrap, SkillType.TriggeredByTrap } }
	-- (RECHECK2B, POE2T21070) the 1.0 data splits a trap into its throw (ThrowsTrap, Hazard) and the damage the trap
	-- triggers (TriggeredByTrap): PoB applies HazardRearmChance only behind the CanCreateHazards flag (CalcOffence
	-- 1647-1649), which the 1.0 export gives no trap skill (checked: grep of the 27335028 overlay's Data/Skills, one hit, a
	-- Shard set in act_str; PoB 0.5 the same one); so the Rearm line also gives
	-- the trap-triggered damage skill that flag (a trap that re-arms triggers its damage again). PoB 0.5 has no
	-- TriggeredByTrap type: the list is empty there and its preview Fire Trap carries the flag already.
	local trapDamage = { type = "SkillType", skillTypeList = { SkillType.TriggeredByTrap } }
	local trapAttack = { type = "SkillType", skillType = SkillType.Attack }
	local trapForms = {
		{ "^Traps have (%%d+)%%%% Surpassing Chance to Rearm$", function(n)
			return { modLib.createMod("HazardRearmChance", "BASE", tonumber(n), "Trap base: Rearm", 0, 0, holdsTrap, trapSkill),
				modLib.createMod("CanCreateHazards", "FLAG", true, "Trap base: Rearm", 0, 0, holdsTrap, trapDamage) } end },
		{ "^Trap Rearm time is (%%d+) seconds$", function() return { modLib.createMod("TrapBaseNoBossEffect", "FLAG", true, "Trap base: no effect on a lone boss") } end },
		-- (PATCH101) 1.0.1 writes "Cooldown use" (stat_descriptions, trap_skill_added_cooldown_count): either form
		{ "^Skills which Throw Traps have %%+(%%d+) Cooldown [Uu]ses?$", function(n)
			return { modLib.createMod("AdditionalCooldownUses", "BASE", tonumber(n), "Trap base: Cooldown Use", 0, 0, holdsTrap, trapSkill) } end },
		{ "^%%+(%%d+) to Trap Limit$", function(n)
			return { modLib.createMod("ActiveTrapLimit", "BASE", tonumber(n), "Trap base: Trap Limit") } end },
		{ "^Impaling Hits with this Weapon Impale %%+(%%d+) times?$", function(n)
			return { modLib.createMod("LedgerImpaleExtraCount", "BASE", tonumber(n), "Trap base: Impale", 0, 0, holdsTrap, trapAttack) } end },
		{ "^Snares targets Hit$", function() return { modLib.createMod("TrapBaseNoBossEffect", "FLAG", true, "Trap base: no effect on a lone boss") } end },
		{ "^Ignites you inflict spread to other Enemies that stay within [%%d%%.]+ metres for [%%d%%.]+ seconds?$",
			function() return { modLib.createMod("TrapBaseNoBossEffect", "FLAG", true, "Trap base: no effect on a lone boss") } end },
	}
	local parseBefore = modLib.parseMod
	modLib.parseMod = function(line, ...)
		local list, extra = parseBefore(line, ...)
		if (not list or extra) and type(line) == "string" then
			for _, form in ipairs(trapForms) do
				local n = line:match(form[1])
				if n then
					return form[2](n), nil
				end
			end
		end
		return list, extra
	end
	PREVIEW_TRAPS_INSTALLED = true
end
"""


def _reqs() -> dict:
    return {name: {"str": 0, "level": row[3], "dex": row[4], "int": row[5]} for name, row in TRAP_BASES_10.items()}


def installer() -> str:
    from builder.preview.lua import lua_value

    return INSTALLER % {"bit": hex(TRAP_FLAG_BIT), "type": lua_value(TRAP_TYPE), "new": lua_value(NEW_BASES),
                        "bases": lua_value(TRAP_BASES), "reqs": lua_value(_reqs()), "tags": lua_value(TRAP_TAGS),
                        "implicits": lua_value(TRAP_IMPLICITS_10)}


def install(engine: Any) -> None:
    """Give this engine's PoB a trap weapon type and the provisional trap bases (once per Lua state; before or after the
    preview gems' installer, builder/preview/lua.py)."""
    engine.lua.run(installer(), "preview_1_0_traps")


def add_bases(data: Any) -> Any:
    """Put every 1.0 trap base into a GameData's base list (RECHECK2B A80-16: all 22, offered as plain bases; were the
    two with published numbers, hidden). PoB's dump has no trap base (PoB 0.5 never loads them). Returns it."""
    there = {base["name"] for base in data.bases}
    new = [{"name": name, "type": TRAP_TYPE, "req": dict(_reqs()[name]), "socketLimit": 0,
            "tags": list(TRAP_TAGS), "weapon": dict(weapon), "hidden": False, "preview": True,
            **({"implicit": "\n".join(TRAP_IMPLICITS_10[name])} if name in TRAP_IMPLICITS_10 else {})}
           for name, weapon in TRAP_BASES.items() if name not in there]
    if new:
        data.__dict__["bases"] = list(data.bases) + new
    return data


def note() -> str:
    return (f"Trap weapons{ASTERISK}: all {len(TRAP_BASES_10)} 1.0 trap bases carry the game files' weapon numbers "
            f"(WeaponTypes rows 434-455, build 27312575: e.g. Spike Trap {SPIKE_TRAP_PHYS[0]}-{SPIKE_TRAP_PHYS[1]}, "
            f"Arsonist's Trap 59-98 with 35% as Fire, Voltaic Trap 34-102 with 25% as Lightning: the splits LOW); a "
            f"trap skill throws at the base's {TRAP_THROW_TIME:.2f} s Throw Time (R101-31), not the card's Attacks per "
            f"Second, and its cooldown binds first. Their implicits (RECHECK2B): Lead / Heavy Trap's 100% Surpassing "
            f"Rearm = each trap detonates twice (PoB's Rearm: x2 DPS), the second time 4 s later if its target is still "
            f"there (missing6.trap_rearm); Clockwork / Mechanised +1 Cooldown Use (one more stored throw; the sustained "
            f"rate unchanged, UNVERIFIED how 1.0 recharges uses); Refined / Masterwork +1 Trap Limit; Spike Trap +1 "
            f"Impale a hit; Pin (Clamping, Jaw) through PoB; Snare (Snare, Hook): 20% more Melee damage taken, 0 for a "
            f"trap (not Melee), counted for a Melee main skill (missing6.snared); Ignite spread: other enemies only, 0 on a "
            f"lone boss, read on maps. Urn / Amphora Trap grant Release Toxins and Conduit / Voltaic Trap grant Conduit (the 1.0 files' "
            f"ItemInherentSkills), at PoB's middle roll of Level (1-20) (LOW: the files give no level); with PoB's 1.0 "
            f"data off they are absent (an UNDERCOUNT)")


# (NEWS1, 9 Dec) Scrap Collector, a 30-Spirit Persistent buff (1.0.0 line 105; poe2db 1.0, 8 Dec 2026, provisional): "58%
# Surpassing Chance to spawn a Scrap Part Remnant when one of your Grenades or Traps Detonates"; Remnants 8 s; an Ordnance
# per 4 Scrap Parts (up to 3); "Ordnance bypasses Grenade / Trap cooldowns". Read (best judgment, RE-CHECK at 1.0): one
# detonation a throw of the main trap / grenade skill, every part picked up (LOW: within 8 s, next to the boss), an
# Ordnance = one more throw past the cooldown, which detonates too (its own parts): throws x 1 / (1 - 0.58 / 4) when the
# skill's cooldown is what holds it back. No cooldown, or not a trap / grenade: 0, with a note.
SCRAP_COLLECTOR = "Scrap Collector"
SCRAP_PART_CHANCE = 0.58  # (L6-7's; the default when no gem level is read)
# (RECHECK2 P3, 11 Dec: the installed 1.0 files) GrantedEffectStatSetsPerLevel ScrapCollectorPlayer
# surpassing_chance_%_to_gain_x_scrap_part_remnants_on_grenade_or_trap_detonation: 45 + 2 x level (L1 47 .. L20 85), +1 a
# level past 20; skill_buff_grants_maximum_ordnance_+ 1 from L11 (the Ordnance cap isn't what binds here).


def scrap_part_chance(level: float | None) -> float:
    """Scrap Collector's Surpassing chance of a Scrap Part a detonation at gem `level`, as a fraction."""
    if not level:
        return SCRAP_PART_CHANCE
    n = max(1, int(round(level)))
    return (45 + 2 * n if n <= 20 else 85 + (n - 20)) / 100
SCRAP_PARTS_PER_ORDNANCE = 4


def scrap_more(chance: float = SCRAP_PART_CHANCE, parts: int = SCRAP_PARTS_PER_ORDNANCE) -> float:
    """Throws a second over the cooldown's: each throw adds chance / parts of an Ordnance throw, which adds its own."""
    each = max(0.0, chance) / parts
    return 1 / (1 - each) if each < 1 else 1.0


def scrap_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods on the main skill, notes) for the build's Scrap Collector."""
    from builder.search import models

    if main is None or main.name == SCRAP_COLLECTOR:
        return [], []
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    if not any(gem.get("name") == SCRAP_COLLECTOR and gem.get("enabled", True) for g in groups for gem in g.get("gems") or []):
        return [], []
    from builder.search.context import gem_named

    gem = (gem_named(getattr(build, "ctx", None), main.name) or
           next((r for r in _preview_rows() if r.get("name") == main.name), {}))
    label = f"Scrap Collector's Ordnance{ASTERISK}"
    if TRAP_TYPE not in (gem.get("weaponTypes") or []) and "Grenade" not in (gem.get("skillTypes") or []):
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"its Scrap Parts come from Grenades and Traps detonating; {main.name} is neither: 0{ASTERISK}"}]
    group = next((g for g in groups if any(x.get("name") == main.name for x in g.get("gems") or [])), None)
    row = next((r for r in build.call("useRates", indices=[group["index"]])["rates"]
                if r.get("name") == main.name), None) if group else None
    cooldown = models.number((row or {}).get("cooldown"))
    if cooldown <= 0:
        return [], [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": (f"an Ordnance bypasses the cooldown, and {main.name} has none here (no cooldown read): "
                               f"0{ASTERISK}")}]
    chance = scrap_part_chance(next((float(gem.get("level") or 0) for g in groups for gem in g.get("gems") or []
                                     if gem.get("name") == SCRAP_COLLECTOR), None))
    from builder.search import missing6  # (U96: 15% more on its alternate quality)

    chance = max(chance, missing6.own_stat(build, SCRAP_COLLECTOR, missing6.SCRAP_ALT) / 100)
    k = scrap_more(chance)
    return ([models.raw_mod("DPS", "MORE", 100 * (k - 1), main.name)],
            [{"label": label, "value": f"x{k:.3f} throws", "confidence": "LOW",
              "basis": (f"each detonation of {main.name} (one a throw) has a {chance:.0%} chance of a Scrap "
                        f"Part; {SCRAP_PARTS_PER_ORDNANCE} make an Ordnance, a throw past its {cooldown:g} s cooldown, "
                        f"which detonates too: x{k:.3f} throws (the chance at the gem's level, the 1.0 files). Every part taken as "
                        f"picked up within its 8 s (LOW). Rows: parts left on the ground x1.000; side traps' "
                        f"detonations not counted (an UNDERCOUNT). RE-CHECK at 1.0: one detonation a throw, an Ordnance "
                        f"= one throw{ASTERISK}"),
              "play": (f"Throw {main.name} at the boss and walk over the Scrap Parts it leaves: every 4 give an Ordnance "
                       f"throw that ignores the cooldown. Without them: one throw a cooldown{ASTERISK}")}])



# (RECHECK2B, the manager's 12:50 NEXT; THE USER's "no flat rates where the build decides") the skills a trap base grants
# (the 1.0 files' ItemInherentSkills: TRAP_IMPLICITS_10's "Grants Skill" lines) fire when a TRAP TRIGGERS (their
# descriptions: "Releases a Lightning beam at a nearby enemy when a Trap is Triggered"; "Releases a cloud of Poisonous gas
# when a Trap is Triggered"), so their rate is the build's own trap triggers: the main trap skill's throws a second (PoB's
# Speed, its cooldown and stored uses included), one trigger a throw at a boss standing in it, plus the re-arm's second
# trigger (PoB's HazardRearmChance), capped by the granted skill's own cooldown (PoB's Cooldown for the item's group; the
# 1.0 export's level table: Conduit 1 s, Release Toxins 4 s). Damage a use: PoB's own calculation of the item's group
# (useRates' combinedDPS, else totalDPS, over its speed: hits, and its Poison for Release Toxins). Its level: the base's
# "Level (1-20)" at PoB's middle roll (LOW: the files give no level for an inherent skill).
TRAP_GRANTED_10 = {"Conduit": 1.0, "Release Toxins": 4.0}  # (name -> the 1.0 export's cooldown, s: the fallback)


def granted_rate(throws: float, rearm: float, cooldown: float) -> tuple[float, float]:
    """(uses a second, trap triggers a second): one trigger a throw, x (1 + the re-arm chance), at most 1 / cooldown."""
    triggers = max(0.0, throws) * (1 + max(0.0, min(rearm, 100.0)) / 100)
    return (min(triggers, 1 / cooldown) if cooldown > 0 else triggers), triggers


def held_base_notes(build: Any, main: Any) -> list[dict]:
    """(the manager's 12:50: the labels in the RESULT's notes) the held trap base's re-arm (Lead, Heavy: x2, LOW) and
    extra Cooldown Use (Clockwork, Mechanised: UNVERIFIED recharge), each with what changes it."""
    held = (getattr(build, "equipped", None) or {}).get("Weapon 1")
    base = getattr(held, "base", None) or ""
    lines = TRAP_IMPLICITS_10.get(base) or []
    notes = []
    if REARM_LINE in lines:
        notes.append({"label": f"{base}'s re-arm{ASTERISK}", "value": "x2 trap detonations", "confidence": "LOW",
                      "basis": (f"100% Surpassing Chance to Rearm (the 1.0 files): each trap of {main.name} goes off "
                                f"twice (PoB's Rearm: x2 DPS), its re-arm after 4 s taken as the boss staying on the trap "
                                f"that long (LOW). Rows: a boss that moves off the trap within 4 s x1 (the second "
                                f"detonation lost); a boss standing still x2{ASTERISK}"),
                      "play": (f"Throw {main.name} under the boss where it stays: a trap re-arms after 4 s and goes off "
                               f"again{ASTERISK}")})
    if any("Cooldown Use" in line for line in lines):
        notes.append({"label": f"{base}'s extra Cooldown Use{ASTERISK}", "value": "+1 stored throw",
                      "confidence": "UNVERIFIED",
                      "basis": (f"+1 Cooldown Use for skills which throw traps (the 1.0 files): one more stored throw of "
                                f"{main.name}, a burst at the start; PoB recharges uses one at a time, so the sustained "
                                f"throws a second are unchanged (how 1.0 recharges uses is UNVERIFIED: if all recharge "
                                f"together, more throws a second, an UNDERCOUNT here){ASTERISK}")})
    return notes


def throw_speed(build: Any, groups: list[dict]) -> float | None:
    """The main group's trap THROW uses a second (PoB's 1.0 data: its <X>TrapThrowPlayer skill, useRates speed), or
    None when the group has no separate throw skill (PoB 0.5's preview traps are one skill)."""
    group = next((g for g in groups if g.get("main")), None)
    if group is None:
        return None
    k = next((i for i, s in enumerate(group.get("skills") or [], 1) if "TrapThrow" in (s.get("id") or "")), None)
    if k is None:
        return None
    rows = build.call("useRates", indices=[group["index"]], actives=[k])["rates"]
    return float(rows[0].get("speed") or 0.0) if rows else None


def granted_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) for the skills the build's trap weapon grants (Conduit, Release Toxins)."""
    from builder.search import models

    if main is None:
        return [], [], 0.0
    base_notes = held_base_notes(build, main)
    half_mods, half_notes = granted_main(build, main, stats)  # (U411)
    if half_notes:
        return half_mods, base_notes + half_notes, 0.0
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    granted = [(g, s["name"]) for g in groups if g.get("fromItem") and not g.get("main")
               for s in g.get("skills") or [] if s.get("name") in TRAP_GRANTED_10]
    if not granted:
        return [], base_notes, 0.0
    from builder.search.context import gem_named

    gem = (gem_named(getattr(build, "ctx", None), main.name) or
           next((r for r in _preview_rows() if r.get("name") == main.name), {}))
    from builder.search.context import has_type  # (FIXUP2: 1.0's ThrowsTrap is PoB's Trapped; lazy import)

    is_trap = TRAP_TYPE in (gem.get("weaponTypes") or []) or has_type(gem.get("skillTypes"), "ThrowsTrap")
    share = models.at_main_share(stats, per_use=False)  # (A80-32: throws are USES, one trap each; not hits a use)
    throws = models.number(share.get("Speed")) if is_trap else 0.0
    # (RECHECK2B, POE2T21070) on PoB's 1.0 data the main skill is the damage the trap triggers (FireTrapPlayer, read at
    # its cast rate, no cooldown) and the THROW (<X>TrapThrowPlayer, every 1.0 ThrowsTrap skill's id) holds the
    # cooldown: the throws are that skill's uses (its useRates speed), at the main skill's share of the fight
    throw = throw_speed(build, groups) if is_trap else None
    if throw is not None:
        main_speed = models.number(stats.get("Speed"))
        throws = throw * (models.number(share.get("Speed")) / main_speed if main_speed > 0 else 1.0)
    rearm = models.number(stats.get("HazardRearmChance"))
    mods, notes, added = [], list(base_notes), 0.0
    for group, name in granted:
        label = f"{name} (granted by the trap weapon){ASTERISK}"
        if group.get("fullDPS"):  # (PoB already counts it in Full DPS: not twice)
            notes.append({"label": label, "value": "in Full DPS", "confidence": "LOW",
                          "basis": f"the item's {name} group is ticked for Full DPS, so PoB counts it; not added again"})
            continue
        if not is_trap:
            notes.append({"label": label, "value": 0, "confidence": "MEDIUM",
                          "basis": (f"{name} fires when a Trap is triggered; the main skill {main.name} throws no trap, "
                                    f"so no source: 0{ASTERISK}")})
            continue
        row = next((r for r in build.call("useRates", indices=[group["index"]])["rates"] if r.get("name") == name),
                   None) or {}
        cooldown = models.number(row.get("cooldown")) or TRAP_GRANTED_10[name]
        speed = models.number(row.get("speed"))
        damage = models.number(row.get("combinedDPS") or row.get("totalDPS"))
        per_use = damage / speed if speed > 0 else 0.0
        used, triggers = granted_rate(throws, rearm, cooldown)
        dps = per_use * used
        added += dps
        level = next((x.get("level") for x in group.get("gems") or [] if x.get("name") == name), None)
        notes.append({"label": label, "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                      "basis": (f"{used:.3f} uses a second = the trap triggers of {main.name} ({throws:.3f} throws a "
                                f"second x {1 + min(rearm, 100) / 100:g} for the re-arm = {triggers:.3f}), at most one a "
                                f"{cooldown:g} s cooldown; {per_use:,.0f} damage a use (PoB's own calculation of the "
                                f"weapon's {name}, level {level or '?'}: the base's Level (1-20) at PoB's middle roll, LOW "
                                f"until a source gives it). One trigger a throw, the boss standing in the trap (LOW: a "
                                f"boss that moves off it triggers fewer); other trap skills of the build not counted (an "
                                f"UNDERCOUNT){ASTERISK}"),
                      "play": (f"Throw {main.name} where the boss stands: each trap that goes off fires the weapon's "
                               f"{name} (at most once every {cooldown:g} s). Without traps going off: no {name}"
                               f"{ASTERISK}")})
    if added > 0:
        mods.append(models.added_input("PreviewTrapGranted", added))
    return mods, notes, added


# (U411; an OVERCOUNT, the whole number: AUD1's sample build 1269, 488 DPS without a Trap) A trap weapon's own skill as the build's main
# skill: PoB fires it at your weapon's speed; the game when a Trap goes off, thrown from the same Weapon Set
# (skill_is_triggered_after_trap_from_same_weapon_set).
TRAP_HALVES = {"TrapConduitBeamPlayer": "Conduit", "ReleaseToxinsPlayer": "Release Toxins"}


def granted_main(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(U411) (mods, notes): Conduit or Release Toxins as the main skill, at the triggers of the build's own Traps (follow_ups.fed_by),
    one a cooldown at most; 0 without a Trap skill, or without a trap weapon that grants it in hand."""
    from builder.search import follow_ups, models

    name = TRAP_HALVES.get(getattr(main, "skill_id", None) or "")
    if name is None or not follow_ups.scored(build, main.skill_id):
        return [], []
    held = (getattr(build, "equipped", None) or {}).get("Weapon 1")
    bases = sorted(base for base, lines in TRAP_IMPLICITS_10.items()
                   if any(line.startswith("Grants Skill") and line.endswith(name) for line in lines))
    grants = getattr(held, "base", None) in bases or bool((build.main_group() or {}).get("fromItem"))
    throws, _, how, best = (follow_ups.fed_by(build, main, lambda s: "TrapThrow" in (s.get("id") or "")) if grants
                            else (0.0, 0.0, "", ""))
    info = next((s for s in build.call("activeSkills")["skills"]
                 if s.get("group") == main.group and s.get("skillId") == main.skill_id), None) or {}
    cooldown = (models.number(info.get("cooldown")) or TRAP_GRANTED_10[name]) / (models.number(info.get("cooldownRecovery")) or 1.0)
    rearm = models.number(stats.get("HazardRearmChance"))
    used, triggers = granted_rate(throws, rearm, cooldown)
    if used <= 0:
        basis = f"it fires when a Trap goes off. Here: {'no Trap skill in the build' if grants else 'no weapon in hand that grants it'}, so 0"
        play = f"{name} needs a weapon that grants it in hand ({' or '.join(bases)}) and a Trap skill to throw"
    else:
        basis = (f"it fires when a Trap goes off: {how}, x{1 + min(rearm, 100) / 100:g} for the re-arm = {triggers:.3f} a second, at most "
                 f"one a {cooldown:g} s cooldown. One trigger a throw, the boss standing in the Trap (LOW)")
        play = f"Throw {best} where the boss stands: each Trap that goes off fires {name}, at most once every {cooldown:g} s. Without Traps: 0"
    return follow_ups.at_rate(main.name, used, main.group), [{
        "label": f"{name}: only when a Trap goes off{ASTERISK}", "value": f"{used:.3f} a second", "confidence": "LOW" if used > 0 else "MEDIUM",
        "basis": basis + ASTERISK, "play": play + ASTERISK}]


def _preview_rows() -> list[dict]:
    from builder.preview import gem_rows

    return gem_rows()
