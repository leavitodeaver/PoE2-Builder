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
SPIKE_TRAP_PHYS = (19, 32)
SPIKE_TRAP_CRIT = 10.0
SPIKE_TRAP_SPEED = 1.70  # (Rune Gear's card APS: not the throw rate, R101-31; kept as shown)
BRAZIER_TRAP_PHYS = (14, 19)
BRAZIER_TRAP_CRIT = 10.0
BRAZIER_TRAP_SPEED = 1.65  # (Miracle Apparatus's 1.85 less its 12%: not the throw rate, R101-31; kept as shown)
TRAP_THROW_TIME = 0.80  # (R101-31, MEDIUM: poe2db Traps page, 8 Dec: every listed base but Clay Trap's 0.75 s)
TRAP_THROW_RATE = 1 / TRAP_THROW_TIME  # (PoB's AttackRateBase for a trap: throws a second before cooldowns)
BRAZIER_TRAP_FIRE = (7, 10)  # (R101-33, MEDIUM: Miracle Apparatus's Fire 7-10, its base's own; RE-CHECK at 1.0)
BRAZIER_TRAP_REQ = {"level": 53, "dex": 23, "int": 23}
TRAP_BASES = {
    "Spike Trap": {"PhysicalMin": SPIKE_TRAP_PHYS[0], "PhysicalMax": SPIKE_TRAP_PHYS[1],
                   "CritChanceBase": SPIKE_TRAP_CRIT, "AttackRateBase": TRAP_THROW_RATE, "Range": 11},
    "Brazier Trap": {"PhysicalMin": BRAZIER_TRAP_PHYS[0], "PhysicalMax": BRAZIER_TRAP_PHYS[1],
                     "FireMin": BRAZIER_TRAP_FIRE[0], "FireMax": BRAZIER_TRAP_FIRE[1],
                     "CritChanceBase": BRAZIER_TRAP_CRIT, "AttackRateBase": TRAP_THROW_RATE, "Range": 11},
}
NEW_BASES = {"Brazier Trap": "Spike Trap"}  # (a base PoB's trap file lacks: a copy of the named one)
SPIKE_TRAP_REQ = {"level": 43, "dex": 34, "int": 34}  # (Rune Gear's card; the plain Spike Trap page: level 38, LOW)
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
	-- (BUILDTEST8 F15, 11 Dec) a base to copy that this PoB data lacks is skipped, not an error: PoB's data regenerated
	-- from the 1.0 export (data/pob-data-1_0/game-27312575, on by default from ~11:44) has an EMPTY Bases/traptool.lua,
	-- and the error here failed every engine on the 1.0 rules ("every search task failed", POE2T20685). The trap
	-- uniques on such a base then stay unscored, as the plain trap bases already are
	for name, like in pairs(%(new)s) do
		if not data.itemBases[name] and data.itemBases[like] then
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
    return {"Spike Trap": {"str": 0, **SPIKE_TRAP_REQ}, "Brazier Trap": {"str": 0, **BRAZIER_TRAP_REQ}}


def installer() -> str:
    from builder.preview.lua import lua_value

    return INSTALLER % {"bit": hex(TRAP_FLAG_BIT), "type": lua_value(TRAP_TYPE), "new": lua_value(NEW_BASES),
                        "bases": lua_value(TRAP_BASES), "reqs": lua_value(_reqs()), "tags": lua_value(TRAP_TAGS)}


def install(engine: Any) -> None:
    """Give this engine's PoB a trap weapon type and the provisional trap bases (once per Lua state; before or after the
    preview gems' installer, builder/preview/lua.py)."""
    engine.lua.run(installer(), "preview_1_0_traps")


def add_bases(data: Any) -> Any:
    """Put the two trap bases with published numbers into a GameData's base list, hidden (they carry their uniques and
    are never offered as rares: the plain trap bases' damage is unpublished). PoB's dump has no trap base (PoB 0.5 never
    loads them). Returns it."""
    there = {base["name"] for base in data.bases}
    new = [{"name": name, "type": TRAP_TYPE, "req": {"str": 0, **_reqs()[name]}, "socketLimit": 0,
            "tags": list(TRAP_TAGS), "weapon": dict(weapon), "hidden": True, "preview": True}
           for name, weapon in TRAP_BASES.items() if name not in there]
    if new:
        data.__dict__["bases"] = list(data.bases) + new
    return data


def note() -> str:
    return (f"Trap weapons{ASTERISK}: only Rune Gear (Spike Trap: 19-32 Physical, 10% crit) and Miracle Apparatus "
            f"(Brazier Trap: 14-19 Physical + its own 7-10 Fire (R101-33), 10% crit) have weapon numbers (checked: "
            f"poe2db 1.0's Traps page and both cards, 8 Dec, provisional, inferred from the cards); a trap skill throws "
            f"at the base's {TRAP_THROW_TIME:.2f} s Throw Time (R101-31), not the card's Attacks per Second, and its "
            f"cooldown binds first; the other trap bases wait for the 1.0 game files")


# (NEWS1, 9 Dec) Scrap Collector, a 30-Spirit Persistent buff (1.0.0 line 105; poe2db 1.0, 8 Dec 2026, provisional): "58%
# Surpassing Chance to spawn a Scrap Part Remnant when one of your Grenades or Traps Detonates"; Remnants 8 s; an Ordnance
# per 4 Scrap Parts (up to 3); "Ordnance bypasses Grenade / Trap cooldowns". Read (best judgment, RE-CHECK at 1.0): one
# detonation a throw of the main trap / grenade skill, every part picked up (LOW: within 8 s, next to the boss), an
# Ordnance = one more throw past the cooldown, which detonates too (its own parts): throws x 1 / (1 - 0.58 / 4) when the
# skill's cooldown is what holds it back. No cooldown, or not a trap / grenade: 0, with a note.
SCRAP_COLLECTOR = "Scrap Collector"
SCRAP_PART_CHANCE = 0.58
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
    k = scrap_more()
    return ([models.raw_mod("DPS", "MORE", 100 * (k - 1), main.name)],
            [{"label": label, "value": f"x{k:.3f} throws", "confidence": "LOW",
              "basis": (f"each detonation of {main.name} (one a throw) has a {SCRAP_PART_CHANCE:.0%} chance of a Scrap "
                        f"Part; {SCRAP_PARTS_PER_ORDNANCE} make an Ordnance, a throw past its {cooldown:g} s cooldown, "
                        f"which detonates too: x{k:.3f} throws (poe2db 1.0, 8 Dec, provisional). Every part taken as "
                        f"picked up within its 8 s (LOW). Rows: parts left on the ground x1.000; side traps' "
                        f"detonations not counted (an UNDERCOUNT). RE-CHECK at 1.0: one detonation a throw, an Ordnance "
                        f"= one throw{ASTERISK}"),
              "play": (f"Throw {main.name} at the boss and walk over the Scrap Parts it leaves: every 4 give an Ordnance "
                       f"throw that ignores the cooldown. Without them: one throw a cooldown{ASTERISK}")}])


def _preview_rows() -> list[dict]:
    from builder.preview import gem_rows

    return gem_rows()
