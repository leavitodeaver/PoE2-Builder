"""Build builder/data/beast_mods.json: the monster modifiers a tamed Rare Beast (Tame Beast) or bound Rare Undead (His
Grave Command) can keep, and which Beast / Undead can roll each (BEAST1; design scratch/manager/BEAST_MODS_DESIGN.md,
research R79-3 / R79-4). Generated from the game files, never hand-typed.

Sources (game build 26650308):
- data/game-26650308/tables: Mods.json (Domain 3 = MONSTER; GenerationType 1 = PREFIX, 2 = SUFFIX), Stats.json, Tags.json, ModType.json (each mod's
  label: its ModType id in words, as Mods' Name is "TBD" on most prefixes).
- MonsterVarieties.json: RESEARCH80's export of 1 Dec 2026 (scratch/research80/gf1, the fixed export: 2,794 rows; its
  Tags and MonsterType columns are identical to research64's 26 Nov copy, checked row by row). MonsterTypes.json:
  RESEARCH79's export (scratch/research79/gf1). BuffTemplates / BuffDefinitions: RESEARCH76's (scratch/research76/gf2).
  These export folders are scratch (not committed), so the output is.

A mod is KEEPABLE when its PlayerMonster<id> twin exists (R79-3 (b): the game's built-in way to carry a monster mod onto a
player-owned monster, MEDIUM-HIGH; the 4 affixes with no twin are listed as not kept, UNVERIFIED). The twin's stats,
buff and object file are what the companion carries (the values match the monster's: R79-3, all 91 pairs checked).

KIND (how the tool can count it):
- "stat": the twin's stats act on the beast itself, no buff and no object file (read by models.BEAST_STAT_LINES).
- "ally_aura": the twin's buff template has a definition whose text names Allies (the player and the player's other
  minions within its AuraRadius; R79-3 (c), MEDIUM).
- "ground" (BEAST2): the twin's daemon lays Shocked Ground whose magnitude, duration and trigger are in the game data
  (shocked_ground_base_magnitude_override on the daemon's skill): "periodic" off its 10 s skill (Electrocuting: poe2db's
  plate for the mod AND its player twin is "Periodically unleashes Lightning"; the on-death ground is the separate MINION
  mod's, ArchnemesisMinionMod -> MonsterShockedGroundOnDeathMinion1) or "move" (Trail of Lightning: "leaves a trail of
  Shocked Ground as they move", KeywordPopups).
- "enemy_aura" (BEAST2): a debuff on Enemies within its radius whose stats are on the twin (Temporal Bubble).
- "self_buff" (BEAST2): the game text (KeywordPopups) gives the buff's numbers though its object file holds no stat
  (Frenzied: "Enraged" / "Periodically Enrages").
- "object": the effect lives in an object file (MonsterMetadata), or its stats only drive one (the stat ids listed in
  OBJECT_STATS), or a hostile aura whose twin carries no buff: not read, scored 0 with a "not read (object file)" note.
- "reported": players report it does nothing on a companion (GGG forum 3868463, Oct 2025, user reports, UNVERIFIED):
  counted per its data, with a row saying so.

Eligibility: a monster's spawn tags are its MonsterVarieties Tags plus its MonsterTypes Tags and its MonsterCategories Tag (MEDIUM: the union; the game
rolls a Rare's mods against them as an item's against its base's tags), plus "rare" for a Rare (and "boss" where the
variety carries it). A mod's first spawn tag that the monster has decides (weight 0 bars it), as for items; "default"
matches every monster. All weights are 0 or 1 (R79-3 (a), HIGH), so every eligible mod is equally likely.

Run: python tools/build_beast_mods.py [MonsterVarieties dir] [MonsterTypes dir] [BuffTemplates dir] [--game data/game-<build>]
[--out <file>]. With each game build: --game data/snapshot-<build>, which holds every table it reads, the monster packs too
(MON1: the monsters' campaign areas come from them; without them from RESEARCH80's list of 0.5).
(R10 REL1) --game defaults to the newest data/game-* export (the first build used 26650308). The three table folders
default to that export's own tables when it holds MonsterVarieties / MonsterTypes / BuffTemplates, else to the scratch
exports below.
"""
from __future__ import annotations

import ast
import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = Path(r"C:\PROJECTS\PoE2 Builder\scratch")
VARIETIES = SCRATCH / "research80" / "gf1" / "tables"
TYPES = SCRATCH / "research79" / "gf1" / "tables"
BUFFS = SCRATCH / "research76" / "gf2" / "tables"
OUT = ROOT / "builder" / "data" / "beast_mods.json"


def game_tables(arg: str | None = None) -> Path:
    """(R10 REL1, 11 Dec readiness) The game export's tables folder: --game <data/game-<build> or its tables>, else the
    newest data/game-<build>/tables holding Mods.json (by build number)."""
    if arg:
        folder = Path(arg)
        return folder / "tables" if (folder / "tables").is_dir() else folder
    found = [p for p in (ROOT / "data").glob("game-*/tables") if (p / "Mods.json").exists()]
    found.sort(key=lambda p: int(p.parent.name.split("-", 1)[1]) if p.parent.name.split("-", 1)[1].isdigit() else -1)
    if not found:
        raise SystemExit("no data/game-*/tables export (python -m builder.data.gamefiles)")
    return found[-1]


def take_flag(argv: list[str], flag: str) -> str | None:
    """Removes `flag <value>` (or `flag=<value>`) from argv and returns the value (None without it)."""
    for i, a in enumerate(argv):
        if a == flag and i + 1 < len(argv):
            value = argv[i + 1]
            del argv[i:i + 2]
            return value
        if a.startswith(flag + "="):
            del argv[i]
            return a.split("=", 1)[1]
    return None


GAME: Path = game_tables()  # (main() resets it from --game)
# (turn 2) each species' areas (WorldAreas id, name, level) from RESEARCH80's table, built from the full WorldAreas /
# MonsterPacks export (scratch/research80/gf7; R80-4): which species live in campaign areas, where Respawn at Checkpoint
# re-rolls a Rare (R80-2, MEDIUM-HIGH; not in maps, 0.2.0e).
AREAS = SCRATCH / "manager" / "research" / "beast-tags-r80.json"
MAP_LEVEL = 65  # (waystone maps open at area level 65: an area below it is a campaign area)
# (BEAST3; R82-8, the manager's 17:50 / 20:18 rulings) GeometryAttack, RESEARCH80's export (scratch/research80/gf8; not in
# data/): a daemon skill's area by its GrantedEffects SkillID: _unnamed6 the radius in tenths of a metre, _unnamed5 where
# it is centred (2 = on the caster, 4 = at the target: R82-2's decode, MEDIUM), _unnamed3 its delay in ms, GroundEffect
# the GroundEffectTypes row it lays (RESEARCH82's export: 0 IgnitedGround, 1 ChilledGround, 7 ShockedGround).
GEOMETRY = SCRATCH / "research80" / "gf8" / "tables" / "GeometryAttack.json"
GROUND_TYPES = {0: "Ignited", 1: "Chilled", 7: "Shocked"}
# A trail's ground (CGE... skills, no GeometryAttack row) by its art stat.
GROUND_ART = {"ground_lightning_art_variation": "Shocked", "ground_fire_art_variation": "Ignited",
              "ground_ice_art_variation": "Chilled", "ground_maelstrom_art_variation": "Chilled"}
# Grounds whose trigger reading is weaker than the others' (R82-8): Heated's twin's plate reads "Burning Ground on Death"
# while the monster's reads "Periodically unleashes Fire" and Bombardier's twin carries "Periodically unleashes [Fire]":
# the two fire plates look swapped in ArchnemesisMods; its daemon has the same 10 s frame as Electrocuting's / Frosted's.
TRIGGER_CONFIDENCE = {"MonsterBurningGroundOnDeath1": (
    "MEDIUM-LOW", "its twin's plate reads \"Burning Ground on Death\", the two fire plates look swapped in the game's "
    "ArchnemesisMods (R82-8); the same 10 s daemon frame as Electrocuting's, so periodic")}
# (BEAST3; R82-8: "R80-3's 0 for Beacons is wrong") families whose twin's daemon places a delayed explosion off its own
# cooldown: "Periodic <element> Explosions" on the twin's plate.
BURST_FAMILIES = ("MonsterModMinionBeacon",)
# (BEAST9; COVU4's blind-spot survey, family 3, the manager 5 Dec 17:32: "object" mods that HIT THE BOSS read 0) the
# object families whose twin's daemon also places a hit off its own trigger skill's cooldown, at the target (origin 4):
# Storm Herald's Lightning Storms (GTPlayerMonsterModLightningStorm 3.25 s -> GSPlayerMonsterModLightningStorm, 1 m),
# Elemental Waller's storm part (the same two skills; its Glacial Prison / Flamewaller parts hold no hit), the Crystalline
# Barrier's mines (GTPlayerMonsterModAbyssalCrystalMines 15 s -> GSPlayerMonsterModAbyssCrystalMine, 1.9 m) and
# Bombardier's shells (GTPlayerMonsterModBombardment* 6 s -> MPSPlayerMonsterModBombardier's hit landing in
# GSPlayerMonsterModBombardierProjImpact's 1.2 m). Elemental Waller: (BEAST10, RESEARCH94 R93-25, MEDIUM) the storm on
# its OWN 3.25 s clock (its GT storm is CooldownGroup 2; Glacial Prison / Flamewaller share group 3's 10 s and hold no
# hit), read as burst_of's shortest cooldown (was BEAST9's longest, 10 s, the lower reading). Bombardier's three barrage
# triggers share group 2: one barrage every 6 s (MEDIUM). One hit a trigger (how many storms / mines / shells a trigger
# places is in the server-side .ais, not the client files: R93-25; the lower reading, UNVERIFIED). A family member with no cooldown in its daemon (Eruption
# of Souls, Meteoric Demise) stays an object (no rate: 0).
# (BEAST11; COVU6's spec, the manager 5 Dec 19:32) Volatile Plants: the daemon's GeometryTrigger places a plant every 5 s
# (GTPlayerMonsterModVolatilePlants(2) Cooldown 5000); the plant's own skill is the orb (its GrantedEffect, not in the
# daemon's list): Chaos, BaseEffectiveness 5.5 / 9, spell_maximum_action_distance_+% -96 (it fires only at an enemy
# beside it). One orb a plant (the headline, LOW: the count isn't in the exported tables); the plant stands by the beast
# (UNVERIFIED: the placement is server-side), so the boss is reached only when the beast fights beside it.
PLANT_ORBS = {"MonsterVolatilePlants1": "MonsterModPlantPlayerVolatile1",
              "MonsterVolatilePlants2": "MonsterModPlantPlayerVolatile2"}
# (BEAST11; RESEARCH96 R95-23 (g)) a burst's count as a ROW beside the one-hit headline: Amanamu's Tithe's crystal wall,
# GeometryTrigger 1351's first field 12 (the spectre version's 4; the fields are unnamed, LOW)
BURST_COUNT_ROWS = {"MonsterAbyssalCrystalMineWall1": (12, "12 mines a wall (GeometryTrigger 1351's field, R96, LOW)")}
PLANT_REACH = 1.0  # m round the plant (its -96% action distance: beside it; LOW)
# (RESEARCH99 R99-3 (d), HIGH / MEDIUM) each plant fires TWO orbs (patch 0.2.1: 3 -> 2, no later change); the orbs SEEK
# enemies and explode beside them (the plant's spot only delays them), so the boss is reached wherever the beast stands;
# plants vanish when the beast dies (its alive share)
PLANT_ORB_COUNT = 2
# (BEAST12; RESEARCH94 R93-23, beast-volatile-rocks-r94.md, the manager's R93-23 line) Volatile Crag: the player twin's
# spawner (Player/VolatileRocks, NoAi, EnemyInRange) makes one homing rock monster at a time that explodes on top of its
# target (its GS skill: spell_maximum_action_distance -90%). The rate is server-side (.ais not in the client files); a
# 0.4 clip (FrostyFire10 NNgJbVcelKI, a melee companion) shows one crag at a time bursting on the boss 7.0 s / 4.0 s
# apart: HEADLINE one burst every 5.5 s (LOW: 2 gaps, one fight), the beast beside the boss (the clip's; the spawner
# fires with an enemy in range, UNVERIFIED: the lower reading); rows 4 s, 7 s and 0 (forum reports, pre-0.4).
ROCK_SKILLS = {"MonsterVolatileRocks1": "GSMonsterModVolatileRockExplodePlayer",
               "MonsterVolatileRocks2": "GSMonsterModVolatileRockExplode2Player",
               "MonsterAbyssVolatileRocks1": "GSMonsterModAbyssVolatileRockExplodePlayer"}
ROCK_EVERY = 5.5  # s (the clip's mean gap, LOW)
ROCK_RADIUS = 2.0  # m (the clip's fireball, ~2-2.5 m, LOW)
ROCK_ROWS = [[4.0, "a crag every 4 s (the clip's shorter gap)"], [7.0, "every 7 s (its longer gap)"],
             [0.0, "0 (GGG forum 3868463, Oct 2025: 'do nothing', pre-0.4)"]]
BURST_OBJECT_FAMILIES = ("MonsterModStormHerald", "MonsterModElementalWaller", "MonsterAbyssalCrystalMineWall",
                         "MonsterModFireMortar")

# Monster categories (MonsterCategories, R79-3 (d)): 4 = Beast. Undead's index is read from the table by its Id.
# poe2db's Monster Modifiers page (BEAST2, saved 1 Dec 2026): each mod's plate text, where KeywordPopups has no entry.
POE2DB = SCRATCH / "beast2" / "poe2db_Monster_Modifiers_1dec.html"
# Mods whose buff's numbers are in their KeywordPopups text: (stat, the text's pattern).
TEXT_STATS = (("damage_+%", r"gaining (\d+)% increased Damage"),
              ("attack_and_cast_speed_+%", r"(\d+)% increased \[SkillSpeed\|Skill\]"))
TEXT_MODS = ("MonsterPeriodicEnrage1", "MonsterPeriodicEnrage2")
TEXT_SHARE = r"for (\d+) seconds every (\d+) seconds"

# (BEAST2, R81-7; THE USER's ruling of 1 Dec 2026) the hunting setup: what makes a map's Rares more and fuller. Tablet
# mods (Mods Domain 34 with a spawn weight) and atlas passives (PassiveSkills; "[DNT]" ones are not in the game's text)
# holding these stats -> the catalog's "hunting" lists.
HUNT_STATS = {
    "map_rare_monster_modifier_cap_+": "maximum", "map_rare_monster_modifier_min_+": "minimum",
    "map_rare_monster_modifiers_chance_%": "chance", "map_rare_beast_monster_modifiers_chance_%": "beast_chance",
    "map_number_of_rare_packs_+%": "packs", "map_additional_rare_in_rare_pack_chance_+%": "extra_rare",
    "map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%": "rarity",
    "map_forest_additional_rogue_exiles_and_extra_rare_beasts_chance_%": "extra_beasts"}

# (MON1) a tablet modifier of every build: its Domain is the tablets' (34 in 0.5, 36 since 1.0, where 34 is another's)
TABLET_MOD = "TowerRarePackIncrease1"

CATEGORY_NAMES = ("Beast", "Undead")
# Stats that only drive an object-file or AI behaviour (no player-side reading): their mods are "object".
OBJECT_STATS = frozenset({
    "retaliation_godmode_ghost_duration_ms", "corpse_cannot_be_destroyed", "cannot_be_dominated",  # Last Gasp
    "monster_allies_cannot_take_damage_pulse_owner",  # Immune Aura (its pulse is an object's)
    "ignore_cannot_be_damaged_by_enemies",  # Ethereal / Abyss immune (a proximity shield)
    "grant_actor_scale_+%_to_aura_owner_on_death", "grant_attack_speed_+%_to_aura_owner_on_death",
    "grant_damage_reduction_%_to_aura_owner_on_death", "soul_is_consumed_on_death",  # Soul Eater / Pit Splitting
    "damage_removed_from_pack_minions_before_life_or_es_%",  # minions take damage first (its pack)
    "cannot_recover_life_or_energy_shield_above_%", "generate_x_charges_for_any_flask_per_minute",  # hostile auras
    "cannot_be_damaged_by_things_outside_radius",
})
# Players report these do nothing on a companion (GGG forum 3868463, Oct 2025: "Powerful Minions, Reviving Minions,
# damage taken from minions first, Lightning Mirage ... dont actually work"; 3757352, Apr 2025: "no minion modifiers I
# have tried so far seemed to have any effect"). User reports: UNVERIFIED.
REPORTED = {
    "MonsterStrongerMinions1": "Powerful Minions", "MonsterRevivesMinions1": "Reviving Minions",
    "MonsterRevivesMinions2": "Reviving Minions", "MonsterMinionsTakeLifeInstead1": "minions take damage first",
    "MonsterLightningMirage1": "Lightning Mirage", "MonsterLightningMirage2": "Lightning Mirage",
}
REPORTED_SOURCE = "GGG forum 3868463 (Oct 2025) and 3757352 (Apr 2025), user reports (UNVERIFIED)"


def _v(x):
    if isinstance(x, str) and x[:1] in "[(":
        return ast.literal_eval(x)
    return x


def _int(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def _load(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def _stats(row: dict, stats: list[dict]) -> dict[str, float]:
    out = {}
    for k in range(1, 9):
        sid = _int(row.get(f"Stat{k}"))
        if sid is None:
            continue
        lo, hi = _v(row.get(f"Stat{k}Value") or "[0, 0]")
        out[stats[sid]["Id"]] = hi if lo == hi else [lo, hi]
    return out


def poe2db_plates(path: Path = POE2DB) -> dict[str, str]:
    """{mod id: the plate text} from poe2db's saved page ({} without it)."""
    if not path.exists():
        return {}
    import html
    text, out = path.read_text(encoding="utf-8", errors="replace"), {}
    pattern = r'<div class="strong">((?:(?!class="strong").)*?)</div><i data-hover="[?]s=Data%5CMods%2F(\w+)"'
    for m in re.finditer(pattern, text, re.S):
        out.setdefault(m.group(2), html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip())
    return out


def build(varieties_dir: Path = VARIETIES, types_dir: Path = TYPES, buffs_dir: Path = BUFFS) -> dict:
    mods, stats, tags = _load(GAME / "Mods.json"), _load(GAME / "Stats.json"), _load(GAME / "Tags.json")
    templates, definitions = _load(buffs_dir / "BuffTemplates.json"), _load(buffs_dir / "BuffDefinitions.json")
    tag = [t["Id"] for t in tags]
    modtypes = _load(GAME / "ModType.json")
    family_ids = [f["Id"] for f in _load(GAME / "ModFamily.json")]

    def label(row: dict) -> str:  # (Mods' Name is "TBD" on most prefixes: the ModType id in words, "Always Shock")
        t = _int(row.get("ModType"))
        words = re.sub(r"^(MonsterMod|Monster)", "", re.sub(r"^MonsterMod", "", modtypes[t]["Name"])) if t is not None else row["Id"]
        return re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=[0-9])", " ", words).strip()
    by_id = {m["Id"]: m for m in mods}
    varieties = {v["Id"]: v for v in _load(varieties_dir / "MonsterVarieties.json")}
    effects, sets, levels = (_load(GAME / f"{t}.json") for t in ("GrantedEffects", "GrantedEffectStatSets",
                                                                  "GrantedEffectsPerLevel"))
    cooldowns: dict[int, int] = {}
    for r in levels:
        cooldowns[r["GrantedEffect"]] = max(cooldowns.get(r["GrantedEffect"], 0), _int(r.get("Cooldown")) or 0)
    popups = {k["Id"]: (k.get("Term") or "", k.get("Definition") or "") for k in _load(GAME / "KeywordPopups.json")}
    plates = poe2db_plates()

    geometry = {r["Id"]: r for r in _load(GEOMETRY)} if GEOMETRY.exists() else {}
    first_level: dict[int, dict] = {}
    all_levels: dict[int, list[dict]] = {}  # (BEAST11, R96: the actor level picks the row: every row kept)
    for r in _load(GAME / "GrantedEffectStatSetsPerLevel.json"):
        first_level.setdefault(_int(r.get("StatSet")), r)
        all_levels.setdefault(_int(r.get("StatSet")), []).append(r)

    def resolved_damage(level: dict) -> tuple[dict, dict]:
        """(hit {element: [min, max]}, dot {element: per second}) a level row's BaseResolvedValues resolve."""
        resolved = dict(zip((stats[x]["Id"] for x in _v(level.get("FloatStats") or [])),
                            _v(level.get("BaseResolvedValues") or [])))
        hit: dict[str, list] = {}
        dot: dict[str, float] = {}
        for sid, v in resolved.items():
            if (found := re.match(r"spell_(minimum|maximum)_base_(\w+)_damage$", sid)):
                hit.setdefault(found.group(2).capitalize(), [0, 0])[found.group(1) == "maximum"] = v
            elif (found := re.match(r"base_(\w+)_damage_to_deal_per_minute$", sid)):
                dot[found.group(1).capitalize()] = round(v / 60, 2)
        return hit, dot

    def daemon(path: str) -> list[dict]:
        """The helper monster's skills: id, cooldown s, constant stats; (BEAST3) its area (GeometryAttack: radius m,
        origin, delay s, the ground type it lays) and the damage its level row resolves (hit: {element: [min, max]},
        dot: {element: per second}; BaseResolvedValues, the level they're resolved at UNVERIFIED)."""
        out = []
        for g in _v((varieties.get(path) or {}).get("GrantedEffects") or []):
            e = effects[g]
            s = sets[e["StatSet"]] if _int(e.get("StatSet")) is not None else {}
            row = {"skill": e["Id"], "cooldown": cooldowns.get(g, 0) / 1000,
                   "stats": {stats[x]["Id"]: v for x, v in zip(s.get("ConstantStats") or [],
                                                               s.get("ConstantStatsValues") or [])}}
            area = geometry.get(_int(e.get("SkillID")) or -1)
            if area is not None:
                row["geometry"] = {"radius": (_int(area.get("_unnamed6")) or 0) / 10,
                                   "origin": _int(area.get("_unnamed5")),
                                   "delay": (_int(area.get("_unnamed3")) or 0) / 1000,
                                   "ground": GROUND_TYPES.get(_int(area.get("GroundEffect"))
                                                              if area.get("GroundEffect") is not None else -1)}
            set_id = _int(e.get("StatSet"))
            level = first_level.get(set_id if set_id is not None else -1) or {}
            hit, dot = resolved_damage(level)
            # (BEAST11) the hit / DoT above resolve at the row's actor level (1 for every single-row set); the game (and
            # PoB, CalcTools 185-193: an interpolation-3 stat = SkillDamageBaseEffectiveness x BaseEffectiveness x
            # (1 + IncrementalEffectiveness x (L - 1)) x (1 + DamageIncrementalEffectiveness)^(L - 1) x its value) grows
            # them with the actor's level L: kept for models.beast_level_scale
            if (hit or dot) and s.get("IncrementalEffectiveness") is not None:
                row["growth"] = [round(float(s.get("IncrementalEffectiveness") or 0), 6),
                                 round(float(s.get("DamageIncrementalEffectiveness") or 0), 6),
                                 _int(level.get("ActorLevel")) or 1]
            if dot:
                row["dot"] = dot
            if hit:
                row["hit"] = hit
            # (BEAST11, R96: "the actor level sets the level") every level row: its actor level, the damage it resolves
            # and its additional stats (Magma Barrier's absorb limit), for models.beast_level_row
            rows_all = sorted(all_levels.get(set_id if set_id is not None else -1) or [],
                              key=lambda r: _int(r.get("ActorLevel")) or 0)
            if len(rows_all) > 1:
                row["levels"] = []
                for r in rows_all:
                    h, d = resolved_damage(r)
                    extra = {stats[x]["Id"]: v for x, v in zip(_v(r.get("AdditionalStats") or []),
                                                               _v(r.get("AdditionalStatsValues") or []))}
                    row["levels"].append({"actor": _int(r.get("ActorLevel")) or 0, "hit": h, "dot": d,
                                          "stats": extra})
            out.append(row)
        return out

    def ground_of(mod_id: str, skills: list[dict]) -> dict | None:
        """(BEAST2; BEAST3 for every ground type) The ground the twin's daemon lays: its type (the GeometryAttack's
        GroundEffect, else the skill's art stat), seconds, cooldown, Shock magnitude (shocked_ground_base_magnitude_
        override, else None), radius (GeometryAttack; None for a trail), the nova's own hit and the ground's damage a
        second."""
        lays = next((s for s in skills if "base_skill_effect_duration" in s["stats"]
                     and ((s.get("geometry") or {}).get("ground") or set(s["stats"]) & set(GROUND_ART))), None)
        if lays is None:
            return None
        kind = ((lays.get("geometry") or {}).get("ground")
                or next(GROUND_ART[x] for x in lays["stats"] if x in GROUND_ART))
        every = max((s["cooldown"] for s in skills), default=0.0)
        out = {"type": kind, "seconds": lays["stats"]["base_skill_effect_duration"] / 1000, "every": every,
               "magnitude": lays["stats"].get("shocked_ground_base_magnitude_override"),
               "trigger": "periodic" if every > 0 else "move", "skill": lays["skill"],
               "radius": (lays.get("geometry") or {}).get("radius") or None,
               "hit": lays.get("hit") or {}, "dot": lays.get("dot") or {}}
        for key in ("levels", "growth"):  # (BEAST11: models.beast_level_scale, the beast's actor level)
            if lays.get(key):
                out[key] = lays[key]
        if mod_id in TRIGGER_CONFIDENCE:
            out["trigger_confidence"], out["trigger_why"] = TRIGGER_CONFIDENCE[mod_id]
        return out

    def burst_of(skills: list[dict], shortest: bool = False) -> dict | None:
        """(BEAST3) A daemon that places a delayed explosion off its own cooldown (the Beacons): every (s), radius,
        delay, origin and the hit. (BEAST10, R94 R93-25) `shortest`: the hit's own trigger clock, the shortest
        cooldown (an object family's hazards sit on separate cooldown groups: Elemental Waller's storm 3.25 s, group 2;
        its walls 10 s, group 3)."""
        clocks = [s["cooldown"] for s in skills if s["cooldown"] > 0]
        every = (min if shortest else max)(clocks, default=0.0)
        boom = next((s for s in skills if s.get("hit") and s.get("geometry")), None)
        if boom is None:  # (BEAST9: Bombardier: a projectile's hit, landing in an impact skill's area with no hit)
            shell = next((s for s in skills if s.get("hit") and not s.get("geometry")), None)
            impact = next((s for s in skills if s.get("geometry") and not s.get("hit")), None)
            if shell is not None and impact is not None:
                boom = {**impact, "hit": shell["hit"], "skill": f"{shell['skill']} / {impact['skill']}",
                        "levels": shell.get("levels"), "growth": shell.get("growth")}
        if every <= 0 or boom is None:
            return None
        g = boom["geometry"]
        out = {"every": every, "skill": boom["skill"], "hit": boom["hit"], "radius": g["radius"], "delay": g["delay"],
               "origin": g["origin"]}
        for key in ("levels", "growth"):  # (BEAST11: models.beast_level_scale, the beast's actor level)
            if boom.get(key):
                out[key] = boom[key]
        return out

    def plant_orb(orb_id: str, skills: list[dict], every: float | None = None) -> dict | None:
        """(BEAST11) A Volatile Plants burst: the plant's orb (its GrantedEffect by id) every the daemon's cooldown.
        (BEAST12) `every`: a rate given (Volatile Crag's, ROCK_EVERY)."""
        if every is None:
            every = max((x["cooldown"] for x in skills), default=0.0)
        e = next((x for x in effects if x["Id"] == orb_id), None)
        if e is None or every <= 0:
            return None
        s = sets[e["StatSet"]]
        level = first_level.get(_int(e.get("StatSet")) or -1) or {}
        hit, _ = resolved_damage(level)
        if not hit:
            return None
        return {"every": every, "skill": orb_id, "hit": hit, "radius": PLANT_REACH, "delay": 0.0, "origin": 2,
                "count": PLANT_ORB_COUNT,
                "growth": [round(float(s.get("IncrementalEffectiveness") or 0), 6),
                           round(float(s.get("DamageIncrementalEffectiveness") or 0), 6),
                           _int(level.get("ActorLevel")) or 1]}

    def buff(row: dict) -> dict | None:
        t = _int(row.get("BuffTemplate"))
        if t is None:
            return None
        tpl = templates[t]
        d = _int(tpl.get("BuffDefinition"))
        definition = definitions[d] if d is not None else {}
        return {"template": tpl["Id"], "definition": definition.get("Id"), "name": definition.get("Name") or "",
                "text": definition.get("Description") or "", "radius": _int(tpl.get("AuraRadius")) or 0,
                "stats": [stats[s]["Id"] for s in _v(tpl.get("Stats") or "[]")]}

    catalog, unkept = {}, []
    for m in mods:
        if _int(m.get("Domain")) != 3 or _int(m.get("GenerationType")) not in (1, 2) or m["Id"].startswith("PlayerMonster"):
            continue
        twin = by_id.get("Player" + m["Id"])  # (Monster<x> -> PlayerMonster<x>)
        spawn = [[tag[t], w] for t, w in zip(_v(m["SpawnWeight_Tags"]), _v(m["SpawnWeight_Values"]))]
        entry = {"name": m.get("Name") or "", "label": label(m), "affix": "prefix" if _int(m["GenerationType"]) == 1 else "suffix",
                 "spawn": spawn, "level": [_int(m.get("Level")) or 1, _int(m.get("MaxLevel")) or 100],
                 "families": [family_ids[f] for f in _v(m.get("Families") or "[]")],
                 "stats": _stats(m, stats), "object": m.get("MonsterMetadata") or "",
                 "plate": popups.get(m["Id"], ("",))[0] or plates.get("Player" + m["Id"]) or plates.get(m["Id"]) or ""}
        if twin is None:
            unkept.append({"id": m["Id"], **entry,
                           "why": "no PlayerMonster twin: not kept or does nothing (R79-3 (b), UNVERIFIED)"})
            continue
        # (BEAST7; RESEARCH90 R90-3, the manager's ruling of 4 Dec 22:13) where the game has a third row
        # PlayerMonster<x>Minion<n> (the player's MINION copy: Tame Beast, His Grave Command; the plain PlayerMonster<x>
        # row is the STOLEN copy, Headhunter / Behead / Executioner), a tamed beast carries the Minion row: its stats
        # and buff are the headline (MEDIUM: no file says which row Tame Beast picks), the plain twin's stats a row
        # ("player_twin_stats"). Haste Aura 20 / 10 (not 25 / 25), Energy Shield Aura 20 (not 30), Temporal Bubble
        # 12% slow / -20% cooldown speed (not 25 / -60). (checked: every Mods id starting PlayerMonster and holding
        # "Minion" in 26650308: these three, PeriodicEnrageMinion2 (no stats, its own object file: below) and four
        # with no plain Monster mod of the pattern (StrongerMinions1, RevivesMinions1 / 2, MinionsTakeLifeInstead1).)
        minion = by_id.get(re.sub(r"(\d+)$", r"Minion\1", "Player" + m["Id"]))
        player_twin = None
        if minion is not None and minion is not twin:
            player_twin, twin = twin, minion
        own = _stats(twin, stats)
        aura = buff(twin)
        obj = twin.get("MonsterMetadata") or ""
        skills = daemon(obj) if obj else []
        ground = ground_of(m["Id"], skills)
        text = popups.get(m["Id"], ("", ""))[1]
        plate = entry["plate"]
        extra: dict = {}
        if m["Id"] in REPORTED:
            kind, basis = "reported", f"players report {REPORTED[m['Id']]} does nothing on a companion ({REPORTED_SOURCE})"
        elif aura and "allies" in (aura["text"] + " " + aura["name"]).lower():
            kind, basis = "ally_aura", f"buff {aura['template']}: \"{aura['text'] or aura['name']}\" (radius {aura['radius']})"
        elif ground and (ground["trigger"] == "periodic" or "as they move" in text or plate.startswith("Trail of")):
            kind, extra = "ground", {"ground": ground}
            basis = (f"its player twin's helper monster ({obj}) lays {ground['type']} Ground ({ground['skill']}): "
                     + (f"{ground['magnitude']:g}% Shock, " if ground["magnitude"] else "")
                     + f"{ground['seconds']:g} s, "
                     + (f"{ground['radius']:g} m round the beast (GeometryAttack), " if ground["radius"] else "")
                     + (f"every {ground['every']:g} s (its own skill's cooldown; the plate: \"{plate}\""
                        + (f"; {ground['trigger_why']}, {ground['trigger_confidence']}" if ground.get("trigger_why")
                           else "") + ")"
                        if ground["trigger"] == "periodic" else f"as it moves (\"{text or plate}\")"))
        elif m["Id"] in ROCK_SKILLS and (rock := plant_orb(ROCK_SKILLS[m["Id"]], skills, ROCK_EVERY)):
            rock.update(radius=ROCK_RADIUS, count=1, near_beast=True, every_rows=ROCK_ROWS)
            kind, extra = "burst", {"burst": rock}  # (BEAST12: R93-23)
            basis = (f"its player twin's spawner ({obj}) makes one homing Volatile Crag at a time that explodes on top "
                     f"of its target ({rock['skill']}: " + ", ".join(f"{lo:g}-{hi:g} {el}" for el, (lo, hi) in rock["hit"].items())
                     + f" at actor level 1, {ROCK_RADIUS:g} m); the rate is server-side: HEADLINE one burst every "
                     f"{ROCK_EVERY:g} s with the beast beside the boss (RESEARCH94 R93-23: a 0.4 clip, gaps 7.0 / 4.0 s, "
                     "LOW); rows 4 s, 7 s and 0 (pre-0.4 forum reports)"
                     + ("; the Abyssal crag's 4 s burning ground under it: a row (UNVERIFIED)"
                        if "Abyss" in m["Id"] else "")
                     + ("; Empowering: it also buffs YOU in its blast (forum, ~10-20%, LOW): a row"
                        if m["Id"].endswith("2") else ""))
        elif m["Id"] in PLANT_ORBS and (orb := plant_orb(PLANT_ORBS[m["Id"]], skills)):
            kind, extra = "burst", {"burst": orb}  # (BEAST11: COVU6's spec)
            basis = (f"its player twin's daemon ({obj}) places a plant every {orb['every']:g} s (its GeometryTrigger's "
                     f"cooldown; the plate: \"{plate}\"); the plant fires orbs ({orb['skill']}: "
                     + ", ".join(f"{lo:g}-{hi:g} {el}" for el, (lo, hi) in orb["hit"].items())
                     + f" at actor level 1) x {PLANT_ORB_COUNT} a plant (patch 0.2.1's 3 -> 2, RESEARCH99 R99-3 (d), "
                     "HIGH / MEDIUM); the orbs seek enemies and explode beside them, so the boss is reached wherever the "
                     "beast stands; plants vanish when it dies")
        elif set(entry["families"]) & set(BURST_OBJECT_FAMILIES) and (burst := burst_of(skills, shortest=True)):
            if m["Id"] in BURST_COUNT_ROWS:  # (BEAST11: a row, conditions.beast_ground_damage)
                burst["count_row"] = list(BURST_COUNT_ROWS[m["Id"]])
            kind, extra = "burst", {"burst": burst}  # (BEAST9: an object family's hit at the target, BURST_OBJECT_FAMILIES)
            basis = (f"its player twin's daemon ({obj}) places a hit ({burst['skill']}) every {burst['every']:g} s (its "
                     f"trigger skill's cooldown; the plate: \"{plate}\"), {'at the target' if burst['origin'] == 4 else 'on the beast'} "
                     f"(GeometryAttack origin {burst['origin']}, R82-2's decode, MEDIUM), landing {burst['delay']:g} s later in "
                     f"{burst['radius']:g} m: " + ", ".join(f"{lo:g}-{hi:g} {el}" for el, (lo, hi) in burst["hit"].items())
                     + "; one hit a trigger (how many it places isn't in the exported tables: the lower reading, UNVERIFIED)")
        elif set(entry["families"]) & set(BURST_FAMILIES) and (burst := burst_of(skills)):
            kind, extra = "burst", {"burst": burst}
            basis = (f"its player twin's helper monster ({obj}) places an explosion ({burst['skill']}) every "
                     f"{burst['every']:g} s (its own skill's cooldown; the plate: \"{plate}\"; R82-8: periodic, not on "
                     f"its pack's deaths) that lands {burst['delay']:g} s later in {burst['radius']:g} m: "
                     + ", ".join(f"{lo:g}-{hi:g} {el}" for el, (lo, hi) in burst["hit"].items()))
        elif m["Id"] in TEXT_MODS:
            kind = "self_buff"
            values = {sid: float(g.group(1)) for sid, pat in TEXT_STATS if (g := re.search(pat, text))}
            share = re.search(TEXT_SHARE, text)
            extra = {"text_stats": values, "text_share": int(share.group(1)) / int(share.group(2)) if share else 1.0}
            basis = f"KeywordPopups: \"{text}\""
        elif aura and "debuff_time_passed_+%" in own:
            kind = "enemy_aura"
            basis = f"buff {aura['template']} on Enemies (radius {aura['radius']}); KeywordPopups: \"{text}\""
        elif obj or not own or set(own) & OBJECT_STATS or aura:
            kind = "object"
            basis = (f"object file {obj}" if obj else "its stats drive an object / AI behaviour" if own
                     else "no stats on the twin: its effect lives in an object file")
            if aura:
                basis += f"; buff {aura['template']} \"{aura['text'] or aura['name']}\" (whom it reaches: UNVERIFIED)"
        else:
            kind, basis = "stat", "the twin's stats act on the beast itself"
        if player_twin is not None:  # (BEAST7, R90-3: the Minion row read; the plain player row a row)
            extra["player_twin"] = player_twin["Id"]
            extra["player_twin_stats"] = _stats(player_twin, stats)
            if extra["player_twin_stats"] or own:
                basis += (f"; the MINION row {twin['Id']} (R90-3, MEDIUM; the plain {player_twin['Id']} "
                          + ", ".join(f"{k} {v:g}" for k, v in extra["player_twin_stats"].items()) + " a row)")
            else:  # (PeriodicEnrageMinion2: no stats on either row, the effect in each one's own object file)
                basis += (f"; the MINION row {twin['Id']} (R90-3) holds no stats: RESEARCH91 R91-3 (the manager's ruling "
                          "of 5 Dec 11:47) reads it as the Berserking tier-2 Minion row, ALWAYS ON (MEDIUM-LOW; the "
                          "numbers from the keyword text only, UNVERIFIED: no table holds them); row, periodic 5 s of "
                          "every 10 s (tier 1's pattern; the Minion object file lacks tier 2's permanent-visual preload)")
        catalog[m["Id"]] = {**entry, "twin": twin["Id"], "twin_stats": own, "buff": aura, "twin_object": obj,
                            "kind": kind, "basis": basis, "daemon": skills, **extra}

    category_rows = _load(types_dir / "MonsterCategories.json")
    want = {k: c["Name"] for k, c in enumerate(category_rows) if c.get("Name") in CATEGORY_NAMES}
    category_tag = {k: tag[_int(c["Tag"])] for k, c in enumerate(category_rows) if _int(c.get("Tag")) is not None}
    mtypes = _load(types_dir / "MonsterTypes.json")
    monsters = {}
    for v in varieties.values():
        cat = _int(v.get("MonsterCategory"))
        if cat not in want:
            continue
        own = [tag[t] for t in _v(v.get("Tags") or "[]")]
        t = _int(v.get("MonsterType"))
        type_tags = [tag[x] for x in _v(mtypes[t].get("Tags") or "[]")] if t is not None and t < len(mtypes) else []
        monsters[v["Id"]] = {"name": v.get("Name") or "", "category": want[cat],
                             "tags": sorted(set(own) | set(type_tags) | ({category_tag[cat]} if cat in category_tag else set())),
                             "boss_bar": str(v.get("BossHealthBar")) == "True",
                             "speed": (_int(v.get("MovementSpeed")) or 0) / 10}
    areas = pack_areas(GAME)
    if areas is None:  # (an export without the packs: RESEARCH80's list of 1 Dec, 0.5's areas)
        areas = {x["id"]: x.get("areas") or [] for x in json.loads(AREAS.read_text(encoding="utf-8"))["species"]} \
            if AREAS.exists() else {}
    for mid, m in monsters.items():
        places = areas.get(mid, [])
        m["campaign_areas"] = sorted({a[1] for a in places if (a[2] or 0) < MAP_LEVEL})  # ([id, name, level])
    hunting: dict[str, list] = {k: [] for k in HUNT_STATS.values()}
    tablet = next((_int(m.get("Domain")) for m in mods if m["Id"] == TABLET_MOD), 34)
    for m in mods:
        if _int(m.get("Domain")) == tablet and any(_v(m.get("SpawnWeight_Values") or "[]")):
            for sid, value in _stats(m, stats).items():
                if sid in HUNT_STATS:
                    hunting[HUNT_STATS[sid]].append({"name": m["Name"], "value": value, "kind": "tablet", "count": 1})
    graph = atlas_graph(GAME)
    for p in _load(GAME / "PassiveSkills.json"):
        if graph is not None and struct.pack("<I", _int(p.get("PassiveSkillGraphId")) or 0) not in graph:
            continue  # (MON1: not on the atlas tree the game draws: 1.0 keeps the old tree's rows in the table)
        for k, sid in enumerate(_v(p.get("Stats") or "[]"), 1):
            key = HUNT_STATS.get(stats[sid]["Id"])
            if key and not (p.get("Name") or "").startswith("[DNT"):  # ("[DNT]", "[DNT-UNUSED]")
                value = p.get(f"Stat{k}Value")
                same = next((x for x in hunting[key] if x["kind"] == "atlas" and x["name"] == p["Name"]
                             and x["value"] == value), None)
                if same:
                    same["count"] += 1
                else:
                    hunting[key].append({"name": p["Name"], "value": value, "kind": "atlas", "count": 1})
    return {"hunting": hunting, "source": {"game": GAME.parent.name.split("-", 1)[-1], "areas": str(AREAS), "MonsterVarieties": str(varieties_dir), "MonsterTypes": str(types_dir),
                       "BuffTemplates": str(buffs_dir)},
            "mods": catalog, "not_kept": unkept, "monsters": monsters}


def atlas_graph(tables: Path) -> bytes | None:
    """(MON1) The atlas tree the game draws (PassiveSkillTrees "Atlas": AtlasSkillGraph.psg, its nodes' PassiveSkillGraphId as
    4-byte numbers) from the build's saved files; None when they hold none (0.5's export: every row of the table counts)."""
    build = tables.parent.name.split("-", 1)[-1]
    for folder in (tables.parent / "files", tables.parent / "raw", ROOT / "data" / f"game-{build}" / "files",
                   ROOT / "data" / f"game-{build}" / "raw"):
        for path in folder.rglob("*.psg") if folder.is_dir() else ():
            if path.name.lower() == "atlasskillgraph.psg":
                return path.read_bytes()
    return None


def pack_areas(tables: Path) -> dict[str, list] | None:
    """(MON1) {monster id: [[area id, name, level], ...]} from the export's own MonsterPacks (its entries, bosses and
    added monsters), so a new build's monsters have their areas; None when the export lacks a table."""
    names = ("WorldAreas", "MonsterPacks", "MonsterPackEntries", "MonsterVarieties")
    if not all((tables / f"{n}.json").exists() for n in names):
        return None
    areas, packs, entries, varieties = (_load(tables / f"{n}.json") for n in names)
    held: dict[int, set] = {}
    for k, p in enumerate(packs):
        held.setdefault(k, set()).update(_int(x) for part in ("BossMonsters", "AdditionalMonsters") for x in _v(p.get(part) or "[]"))
    for e in entries:
        pack, monster = _int(e.get("MonsterPacksKey")), _int(e.get("MonsterVarietiesKey"))
        if pack is not None and monster is not None:
            held.setdefault(pack, set()).add(monster)
    out: dict[str, list] = {}
    for k, p in enumerate(packs):
        for a in (areas[_int(x)] for x in _v(p.get("WorldAreas") or "[]")):
            if a.get("Name") in (None, "", "NULL") or "DNT" in a["Name"] or str(a.get("IsTown")) == "True":
                continue  # (no real place; the endgame town stands for "any map" in the map packs)
            for monster in held.get(k, ()):
                row = [a["Id"], a["Name"], _int(a.get("AreaLevel")) or 0]
                mine = out.setdefault(varieties[monster]["Id"], [])
                if row not in mine:
                    mine.append(row)
    return out


def main(argv: list[str]) -> None:
    global GAME, OUT
    argv = list(argv)
    if out := take_flag(argv, "--out"):
        OUT = Path(out)
    GAME = game_tables(take_flag(argv, "--game"))
    dirs = [Path(a) for a in argv[1:4]]
    for i, (table, fallback) in enumerate((("MonsterVarieties", VARIETIES), ("MonsterTypes", TYPES),
                                           ("BuffTemplates", BUFFS))):
        if len(dirs) <= i:
            dirs.append(GAME if (GAME / f"{table}.json").exists() else fallback)
    print(f"game tables {GAME}; MonsterVarieties {dirs[0]}; MonsterTypes {dirs[1]}; BuffTemplates {dirs[2]}")
    data = build(*dirs)
    OUT.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    kinds: dict[str, int] = {}
    for m in data["mods"].values():
        kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    print(f"{len(data['mods'])} keepable, {len(data['not_kept'])} not kept, kinds {kinds}, "
          f"{len(data['monsters'])} Beast / Undead varieties -> {OUT}")


if __name__ == "__main__":
    main(sys.argv)
