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
# (RECHECK2B) the bases' other implicits, NOT counted (each an UNDERCOUNT for a build that uses it; a row in note()):
# Clamping / Jaw "Physical damage can Pin"; Spike "+1 Impale"; Snare / Hook Snare on hit; Lead / Heavy re-arm (100%
# Surpassing chance, after 4 s: a second detonation); Clockwork / Mechanised +1 trap Cooldown use; Refined / Masterwork
# +1 Trap limit; Brazier / Arsonist's Ignite spread (15); Medallion's life on kill (0 in the files).
TRAP_IMPLICITS_NOT_COUNTED = ("Pin (Clamping, Jaw)", "+1 Impale (Spike)", "Snare (Snare, Hook)",
                              "re-arm after 4 s (Lead, Heavy)", "+1 Cooldown use (Clockwork, Mechanised)",
                              "+1 Trap limit (Refined, Masterwork)", "Ignite spread (Brazier, Arsonist's)",
                              "granted skill Release Toxins (Urn, Amphora)", "granted skill Conduit (Conduit, Voltaic)")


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
# PoB has no ModFlag for traps; the free bit between Talisman (0x40000000) and WeaponMelee (0x100000000), so trap
# weapons get their own weapon flag ("with Traps" lines) and match no other weapon's lines
TRAP_FLAG_BIT = 0x80000000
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
	for name, like in pairs(%(new)s) do
		if not data.itemBases[name] then
			if not data.itemBases[like] then
				error("preview_1_0_traps: no base " .. like)
			end
			local base = copyTable(data.itemBases[like])
			base.implicit = nil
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
			base.tags = base.tags or { }
			for _, tag in ipairs(%(tags)s) do
				base.tags[tag] = true
			end
		end
	end
	PREVIEW_TRAPS_INSTALLED = true
end
"""


def _reqs() -> dict:
    return {name: {"str": 0, "level": row[3], "dex": row[4], "int": row[5]} for name, row in TRAP_BASES_10.items()}


def installer() -> str:
    from builder.preview.lua import lua_value

    return INSTALLER % {"bit": hex(TRAP_FLAG_BIT), "type": lua_value(TRAP_TYPE), "new": lua_value(NEW_BASES),
                        "bases": lua_value(TRAP_BASES), "reqs": lua_value(_reqs()), "tags": lua_value(TRAP_TAGS)}


def install(engine: Any) -> None:
    """Give this engine's PoB a trap weapon type and the provisional trap bases (once per Lua state; before or after the
    preview gems' installer, builder/preview/lua.py)."""
    engine.lua.run(installer(), "preview_1_0_traps")


def add_bases(data: Any) -> Any:
    """Put every 1.0 trap base into a GameData's base list (RECHECK2B A80-16: all 22, offered as plain bases; were the
    two with published numbers, hidden). PoB's dump has no trap base (PoB 0.5 never loads them). Returns it."""
    there = {base["name"] for base in data.bases}
    new = [{"name": name, "type": TRAP_TYPE, "req": dict(_reqs()[name]), "socketLimit": 0,
            "tags": list(TRAP_TAGS), "weapon": dict(weapon), "hidden": False, "preview": True}
           for name, weapon in TRAP_BASES.items() if name not in there]
    if new:
        data.__dict__["bases"] = list(data.bases) + new
    return data


def note() -> str:
    return (f"Trap weapons{ASTERISK}: all {len(TRAP_BASES_10)} 1.0 trap bases carry the game files' weapon numbers "
            f"(WeaponTypes rows 434-455, build 27312575: e.g. Spike Trap {SPIKE_TRAP_PHYS[0]}-{SPIKE_TRAP_PHYS[1]}, "
            f"Arsonist's Trap 59-98 with 35% as Fire, Voltaic Trap 34-102 with 25% as Lightning: the splits LOW); a "
            f"trap skill throws at the base's {TRAP_THROW_TIME:.2f} s Throw Time (R101-31), not the card's Attacks per "
            f"Second, and its cooldown binds first. Their other implicits aren't counted (UNDERCOUNTS): "
            + "; ".join(TRAP_IMPLICITS_NOT_COUNTED))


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
    gem = ((getattr(build, "ctx", None) and build.ctx.gems.get(main.name)) or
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


def _preview_rows() -> list[dict]:
    from builder.preview import gem_rows

    return gem_rows()
