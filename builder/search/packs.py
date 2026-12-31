"""(R10 MAP1; THE USER's 12 Dec card, memory mapping-requests-packs: "all mapping requests should use a model that mimics
packs of monsters and how fast you clear, not just MoM builds"; their defence floors: "Use the mapping profile") The MAP
PACK model for a request whose objective is "mapping" and that names no boss (recovery.MAPPING_KEY in the stats, put
there by inner.boss_stats at the request's level capped at recovery.MAPPING_MAX_LEVEL, 80: 1.0's highest map area level).

What a mapping build faces is packs of map monsters, engaged at the pace the build CLEARS them, not the pinnacle boss
(MODEL22's first profile, mom21 41c0d1a7e, was one monster every 0.7 s, and read each hit at a fifth of its size: AUDIT91
A67-232). Each part, labelled:

- THE PACK (MEDIUM): PACK_MONSTERS monsters, the median expected size over the 1.0 export's 1,095 ordinary MonsterPacks
  rows (snapshot-27340507: (MinCount + MaxCount) / 2 + the leader at its BossMonsterSpawnChance + AdditionalCounts; mean
  5.34; the 34 ordinary packs that name a real map area: median 5.00, mean 4.69; league / encounter packs (Expedition,
  Ritual, Abyss, Breach, ...) left out). Map lines and atlas / tablet lines that raise pack size aren't read (a low side).
- RARITY (the Life multipliers HIGH; the shares LOW): the 1.0 Mods rows MonsterMagic2 / MonsterRare2 give
  monster_life_+%_final_from_rarity 148 / 700 (x2.48 / x8.0) and MonsterMagic5 / MonsterRare5 monster_rarity_damage_+%_final
  0 (a Magic or Rare monster's hit is a Normal one's: HIGH; a Rare's own damage modifiers aren't read, a low side). How
  many map monsters are Magic or Rare isn't in the export (checked: WorldAreas, MonsterPacks, MonsterPackEntries and
  Rarity columns, snapshot-27340507; RESEARCH81 R81-7 lists only the lines that RAISE the counts: tablets, atlas,
  Waystones), so the shares are the clear score's own (objective.MONSTER_LIFE's note: five Normal, two Magic, one Rare in
  eight): RARITY_SHARES, LOW, the PLAIN map's; MAP JUICE (the request's map_juice, default a tier-15
  Waystone + 3 tablets: JUICE's note) adds pack size and Magic / Rare packs.
- A MONSTER (MEDIUM): Life = PoB's monsterLifeTable[level] (Data/Misc.lua) x MONSTER_LIFE_MULT (the pack members'
  MonsterVarieties.LifeMultiplier, weighted by the packs' entries: 120.4% over every ordinary pack, 123.3% over the map
  ones) x the rarity mix; its hit = MODEL22's profile, PoB's own non-boss enemy (recovery.mapping_hits: each of Physical
  / Fire / Cold / Lightning monsterDamageTable[level] x 1.5 / 4.40, Chaos over 2.5), ALL types in one hit as PoB's
  enemy deals them (CalcDefence 2663 sums every type's TakenHit: AUDIT91 A67-232 fixed here); one hit every
  MONSTER_HIT_EVERY s (the pack members' MonsterVarieties.AttackSpeed, ms: weighted mean rate 0.696 hits/s, one every
  1.44 s; median 1,500 ms; the column read by its name, MEDIUM), the build's Slows on the enemy kept as MODEL22 kept them.
- THE CLEAR (the build's own; its constants LOW as the clear score's): one use reaches objective.clear_estimate's
  `targets` of the pack (area, projectiles, chain, pierce, fork); killing them takes the hits its damage needs plus one
  use; so a pack dies in PACK_MONSTERS / targets x (Life / damage + 1 / uses a second) s, then the build walks
  objective.TRAVEL_SECONDS / movement speed to the next. Damage is the main skill's (objective.main_dps, the clear
  score's damage without Full DPS's other entries: the slower side, so more hits taken, fewer kills).
- HOW MANY HIT YOU AT ONCE (LOW-MEDIUM, said in the play guide): every monster of the engaged pack still alive hits at
  its own pace from the pack's first moment (no approach or wind-up delay: the cautious side) and stops when it dies.
  They die in batches of `targets`, so a pack gives PACK_MONSTERS x (PACK_MONSTERS + targets) / 2 / PACK_MONSTERS monster-
  seconds per second of its fight: (N + targets) / 2 monsters on you on average while it lasts.
- THE PACE ON YOU: those hits over the whole cycle (the pack's fight + the walk to the next: nothing hits you on the way,
  LOW-MEDIUM; your pools refill there too), evaded / blocked / avoided whole as PoB rolls them, no unavoidable (red-flash)
  share read (UNVERIFIED: rare monster modifiers and some map monsters telegraph big attacks too), none dodged
  (no source gives a dodge share for map monsters: (UNVERIFIED) the user's 2 in 3 is from pinnacle fights).
- KILLS (for on-kill effects): the juiced pack per cycle; the juiced shares of them Magic / Rare.
- PASS 2 (THE USER via the manager 16:33): JUICE; only a SHARE of the pack hits at once (RANGED_SHARE /
  APPROACH_S); the survive floor = several hits + a Rare's mods (survive_hits); the notes above where they
  differ are pass 1's.

POE2_MAP_PACKS=0: off (mapping requests read MODEL22's one-monster profile, its 1/5 fixed); POE2_MOM_MAPPING_PROFILE=0
turns every mapping profile off (the pinnacle, as before MODEL22)."""

from __future__ import annotations

import functools
import math
import os
import re
from pathlib import Path

from builder.search.traced import Traced

MAP_PACKS = os.environ.get("POE2_MAP_PACKS", "1") != "0"
PACK_MONSTERS = 5.0  # (MEDIUM) median expected monsters a pack, 1.0 MonsterPacks (the note above)
MONSTER_HIT_EVERY = 1.44  # (MEDIUM) s between one monster's hits: 1.0 MonsterVarieties.AttackSpeed, weighted (the note)
MONSTER_LIFE_MULT = 1.20  # (MEDIUM) pack members' MonsterVarieties.LifeMultiplier, weighted (120.4%; map packs 123.3%)
# (MISSING11, U139's open question; the manager 25 Dec 13:50: "Monster Power on a map is to be counted from our own packs") HOW MANY MONSTERS
# A MAP HOLDS (LOW). Counted: a player's tier-15 Augury, with no league content and no pack lines on its Waystone, held 347 monsters
# after patch 0.3.1, 326 at tier 1 (pathofexile.com/forum/view-thread/3862939, 1 Oct 2025; how they counted isn't said, and it is
# the one count two web searches found, 25 Dec 2026). Augury is a small map: WorldAreas (snapshot 27331740) holds one number an area that
# grows with the area as a monster count would (its 45th column, no name in the schema: 6,000 on the first beach, 12,000 in Clearfell, 25,000 in
# Augury, median 40,000 over the 166 maps that have one, 13,000 to 74,000), so the median map is read at 347 x 40 / 25 = 555. That the
# column counts monsters is a reading of ours (UNVERIFIED). Its Power: these packs' own rarities x KeywordPopups Power ("Normal: 1, Magic: 2,
# Rare: 5"; a species' own 0.5 to 3 isn't read), the juice's bigger and extra packs in. Every monster is taken as slain.
AREA_MONSTERS = 347 * 40_000 / 25_000
MONSTER_POWER = {"Normal": 1.0, "Magic": 2.0, "Rare": 5.0}
RARITY_LIFE = {"Normal": 1.0, "Magic": 2.48, "Rare": 8.0}  # (HIGH) 1.0 Mods MonsterMagic2 / MonsterRare2 (148 / 700)
RARITY_SHARES = {"Normal": 5 / 8, "Magic": 2 / 8, "Rare": 1 / 8}  # (LOW) the PLAIN map's mix: the clear score's own
APPLIED = "_map_packs"  # stats key: the pack reading (a dict) once with_map_packs has rewritten the hit fields
ALL_TYPES = "_map_all_types"  # stats key: on_you_view's, each {Type}TakenHit a map monster's WHOLE part (R10 MAP2)
PINNACLE_SKILL_TIME = "_pinnacle_enemySkillTime"  # stats key: PoB's own enemySkillTime before the rewrite (the row)
HIT_EVERY = "_map_hit_every"  # stats key (hit_every): seconds between two map monsters' hits at you, before avoidance (U342)
JUICE_KEY = "_map_juice"  # stats key: the request's map_juice (inner.boss_stats); absent = the default
SOURCE = "1.0 export snapshot-27340507 (MonsterPacks, MonsterVarieties, Mods MonsterMagic / MonsterRare / Tower / Map)"

# (R10 MAP1 pass 2; THE USER 12 Dec, via the manager 16:33: "add the juice setting, but use whatever density a t15 map
# with 3 tablets spawns, roughly, as the default") MAP JUICE, a request option (schema.MapJuice, request.map_juice):
# {juice: (pack size x, Magic packs x, Rare packs x, monster damage x, how)}. From the 1.0 export's Mods (snapshot-
# 27340507), each line at the middle of its range:
# - tablets (3, one density line each, LOW which lines a player takes): TowerPackSizeIncrease1 map_pack_size_+% 5-7,
#   TowerMagicPackIncrease1 map_number_of_magic_packs_+% 30-40, TowerRarePackIncrease1 map_number_of_rare_packs_+% 25-35;
# - a tier-15 Waystone's own lines (LOW which roll; the count UNVERIFIED): two whose density part is
#   map_pack_size_+%_final_from_map 6-9 (MapMonsterSpeed / Crit / DamageAsLightning ...: x1.08 each), one whose part is
#   map_number_of_magic_and_rare_packs_+%_final_..._from_map 18-25 (MapMonsterLife / ArmourBreak / DamageIncrease: x1.21),
#   that last one MapMonsterDamageIncrease3's map_monsters_damage_+% 15-19 (x1.17).
# Atlas passives aren't read (a low side; RESEARCH81 R81-7 lists them). Second source (poe2db's tablet / Waystone pages):
# not read this pass (UNVERIFIED). "More Magic / Rare packs" read as MORE packs on the same ground (density), not as
# Normal packs turned Magic (LOW).
JUICE = {"plain": (1.0, 1.0, 1.0, 1.0, "a Waystone with no density lines, no tablets"),
         "t15_3_tablets": (1.06 * 1.08 * 1.08, 1.35 * 1.21, 1.30 * 1.21, 1.17,
                           "a tier-15 Waystone (two pack-size lines x1.08, one Magic and Rare packs line x1.21 with "
                           "+17% monster damage) and 3 tablets (+6% pack size, +35% Magic packs, +30% Rare packs)")}
DEFAULT_JUICE = "t15_3_tablets"
# (THE USER, via the manager 16:33: "maybe some percentage of the pack instead of the entire pack") Of a pack's members,
# RANGED_SHARE attack from range (MonsterVarieties.MaximumAttackDistance > 15, weighted as the pack members above:
# 16.9%; > 10: 53%, > 20: 6.9%; the column read by its name, MEDIUM-LOW) and hit from the pack's first moment; the rest
# are melee and hit only once they've reached you, APPROACH_S after it starts (LOW, for THE USER: MovementSpeed's units
# aren't known), so a build that kills a pack faster than that takes their hits from none of it. In the survive burst
# (survive_hits) half the melee members are on you at once (LOW).
RANGED_SHARE = 0.169
APPROACH_S = 1.0
BURST_MELEE_SHARE = 0.5
# (THE USER: "Several hits + Rare mods") The survive floor: one Rare's hit with its damage modifiers + the others on you
# at once. 1.0 monster mods (Domain 3, spawnable): MonsterPhysicalDamage1 "Savage" damage_+% 25; MonsterDamageGainedAs
# Fire1 / Cold1 / Lightning1 / Chaos1 non_skill_base_all_damage_%_to_gain_as_<type> 40 (one of its ~4 mods each, LOW
# which a Rare rolls): x1.25 x1.40.
RARE_HIT_MULT = 1.25 * 1.40

# (R10 MAP2; the manager's 16:33 RULING: "mapping requests' clear damage is measured against MAP MONSTERS' resistances
# at the area level (not the pinnacle's), labelled") THE MAP ENEMY PoB scores a mapping request's damage against
# (map_enemy_config, through inner.boss_config -> bridge.resetConfig), in place of the worst-case pinnacle:
# - "not a boss" (PoB's enemyIsBoss "None": no Unique / Pinnacle conditions, no boss Warcry Power; curses / exposure /
#   Slows weaker by the Magic / Rare monsters' share, DEBUFF_LESS, MECHR67), at the map's area level. PoB reads ONE enemy as Normal, so "against Rare or Unique enemies" lines
#   aren't counted for the Rares (about half a juiced pack's Life: an UNDERCOUNT of those lines, LOW, named in the note).
# - RESISTANCES (base HIGH, the mods LOW): the 1.0 export's MonsterVarieties -> MonsterTypes.MonsterResistances rows
#   (their by-level column and its area-level starts, bosses.py's note), over the members of every ordinary MonsterPacks
#   row weighted as PACK_MONSTERS / MONSTER_LIFE_MULT were and by their Life (scratch/map1/resist_research.py):
#   MAP_BASE_RESISTS, the Life share at each base value, from area level 64 and from 76 (the "Minor" rows 20 -> 45, the
#   "Major" 50 -> 90). No pack member has a Chaos resistance row (checked: MonsterResistances over the 2,565 member rows
#   of every ordinary pack, snapshot-27340507; the MinorChaosResist / MajorChaosResist rows exist but no pack member
#   names them; poe2db not read: UNVERIFIED). Over that base, at random, each labelled:
#   - a Magic / Rare monster's own resistance suffix (1.0 Mods domain 3, spawnable: MonsterFireResistance1 /
#     ColdResistance1 / LightningResistance1 +50% and +10% maximum, MonsterChaosResistance1 +50%; weight 1 each of the
#     suffix pool's 30): a Rare rolls MOD_SUFFIXES["Rare"] suffixes, a Magic one MOD_SUFFIXES["Magic"] (LOW: the count
#     isn't in the export; MAP1's "~4 mods" for a Rare);
#   - a Rare's MonsterResistanceAura1 prefix (+35% to all elemental resistances, an aura: magic weight 0; weight 1 of the
#     prefix pool's 40; MOD_PREFIXES Rare 2, LOW) read as reaching its whole pack;
#   - the juice's Waystone suffix MapMonsterElementalResistances3 (+30-34%, mid 32: a tier-15 Waystone is map_key_high,
#     BaseItemTypes MapKeyTier15) at JUICE_RESIST's chance, 17.05% = the chance one of 3 suffixes (LOW, the T15 mod
#     count UNVERIFIED as JUICE's) drawn by weight from the 16 suffix families (weight 18) at map_key_high is it.
#   Each monster's resistance capped at the monsters' 75% (PoB's EnemyMaxResist; 85% with the suffix's +10% maximum).
#   The clear's resistance per type is the one that gives the same TIME to deal the pack's Life in that type:
#   1 - sum(Life) / sum(Life / (1 - resistance)) (the Life-weighted harmonic: a few 90% monsters weigh as they slow
#   the clear). Level 76-80 plain: Fire 10.5 / Cold 14.4 / Lightning 7.4 / Chaos 0 (base only).
# - ARMOUR / EVASION (MEDIUM): PoB's monsterArmourTable / monsterEvasionTable at the area level x (1 + the members'
#   MonsterTypes Armour / Evasion %, Life-weighted: +17.5% / +14.9%), bosses.defence_vars' reading of those columns.
#   The Waystone suffixes that add monster Armour / Evasion / Energy Shield (MapMonsterArmoured1 / Evasive1 /
#   EnergyShield1) and less curse effect (MapMonstersCurseEffectOnSelf3) aren't read (a low side for monster toughness).
# - CULLING STRIKE (HIGH for the thresholds: KeywordPopups CullingStrike, 1.0: Normal 35%, Magic 20%, Rare 10%, Unique
#   5%, = PoB's Data/Misc.lua): PoB's one Normal enemy would cull at 35%; the threshold written is the Life-weighted one
#   over the juiced rarity mix (the Life a cull saves over the pack's Life), as PoB's CullingStrikeNormalThreshold.
# - Its HITS stay the worst-case pinnacle's (bosses.config_vars(bosses.DEFAULT): its hit sizes, enemySpeed, no
#   penetration): with_map_packs rescales PoB's TakenHit from those to a map monster's.
# POE2_MAP_ENEMY=0: off (the pinnacle enemy, as before MAP2).
MAP_ENEMY = os.environ.get("POE2_MAP_ENEMY", "1") != "0"
MAP_BASE_RESISTS = {
    64: {"Fire": {-15: 0.1171, 0: 0.7594, 15: 0.0072, 20: 0.0996, 50: 0.0167},
         "Cold": {-30: 0.0035, -15: 0.03, 0: 0.7864, 15: 0.0072, 20: 0.1589, 50: 0.014},
         "Lightning": {-15: 0.0552, 0: 0.8457, 15: 0.0072, 20: 0.0873, 50: 0.0046}, "Chaos": {0: 1.0}},
    76: {"Fire": {-15: 0.1171, 0: 0.7594, 15: 0.0072, 45: 0.0996, 90: 0.0167},
         "Cold": {-30: 0.0035, -15: 0.03, 0: 0.7864, 15: 0.0072, 45: 0.1589, 90: 0.014},
         "Lightning": {-15: 0.0552, 0: 0.8457, 15: 0.0072, 45: 0.0873, 90: 0.0046}, "Chaos": {0: 1.0}}}
MAP_ARMOUR_PCT, MAP_EVASION_PCT = 17.5, 14.9
MONSTER_MAX_RESIST = 75.0
MOD_SUFFIXES = {"Normal": 0, "Magic": 1, "Rare": 2}  # (LOW) monster mod suffixes rolled
# (R10 MAP3; the manager 18:08 (b)) A Magic monster's ONE mod (poe2db Monster_Modifiers: "Magic Monsters will normally
# have a single Monster Modifier") is drawn from the prefixes and suffixes together: the 1.0 monster pool (Mods Domain 3,
# not the tamed-beast PlayerMonster twins) holds 40 prefixes and 29 suffixes, each at weight 1 under "default", no spawn
# tag limiting either to a rarity (checked: scratch/map3/monster_mod_gen.py, snapshot-27340507; poe2db gives no split:
# second source UNVERIFIED), so it is a suffix MAGIC_SUFFIX_SHARE of the time (was: always, an overcount of the Magic
# monsters' resistance suffix, so of the map's resistance).
MAGIC_SUFFIX_SHARE = 29 / 69
MOD_PREFIXES_RARE = 2  # (LOW) a Rare's prefixes
SUFFIX_POOL_WEIGHT, PREFIX_POOL_WEIGHT = 30.0, 40.0  # (1.0 Mods domain 3, spawnable: suffix / prefix default weights)
OWN_RESIST, OWN_MAX, AURA_RESIST = 50.0, 10.0, 35.0
JUICE_RESIST = {"plain": (0.0, 0.0), "t15_3_tablets": (0.1705, 32.0)}  # (chance, +% elemental) the Waystone suffix
CULL = {"Normal": 35.0, "Magic": 20.0, "Rare": 10.0}
ELEMENTS = ("Fire", "Cold", "Lightning")


def _pick(weight: float, draws: int, pool: float) -> float:
    """Chance a weight-`weight` family is among `draws` drawn by weight without replacement from `pool` (each draw
    removing about one family's weight: the pool's mean, LOW-exact)."""
    miss = 1.0
    for k in range(draws):
        miss *= 1 - weight / max(pool - k * weight, weight)
    return 1 - miss


def map_resists(level: float, juice_value: object = None) -> dict[str, float]:
    """{type: the clear's resistance %} of the map's monsters at `level` and the juice (the note above)."""
    shares, size, _ = mix({JUICE_KEY: juice_value})
    name = juice(juice_value)[0]
    p_way, way = JUICE_RESIST.get(name, (0.0, 0.0))
    base = MAP_BASE_RESISTS[76 if level >= 76 else 64]
    p_rare_pack = min(shares["Rare"] * size, 1.0)
    p_aura = p_rare_pack * _pick(1.0, MOD_PREFIXES_RARE, PREFIX_POOL_WEIGHT)
    out = {}
    for typ, hist in base.items():
        life = time = 0.0
        for rarity, share in shares.items():
            weight = share * RARITY_LIFE[rarity]
            p_own = _pick(1.0, MOD_SUFFIXES[rarity], SUFFIX_POOL_WEIGHT)
            if rarity == "Magic":  # (R10 MAP3: its one mod a suffix only MAGIC_SUFFIX_SHARE of the time)
                p_own *= MAGIC_SUFFIX_SHARE
            for b, h in hist.items():
                for own in (0, 1):
                    for aura in ((0, 1) if typ in ELEMENTS else (0,)):
                        for ways in ((0, 1) if typ in ELEMENTS else (0,)):
                            p = ((p_own if own else 1 - p_own) * ((p_aura if aura else 1 - p_aura) if typ in ELEMENTS
                                                                   else 1.0)
                                 * ((p_way if ways else 1 - p_way) if typ in ELEMENTS else 1.0))
                            if p <= 0:
                                continue
                            cap = MONSTER_MAX_RESIST + (OWN_MAX if own and typ in ELEMENTS else 0.0)
                            r = min(b + own * OWN_RESIST + aura * AURA_RESIST + ways * way, cap)
                            time += weight * h * p / (1 - r / 100)
            life += weight
        out[typ] = round(100 * (1 - life / time), 2) if time > 0 else 0.0
    return out


def map_cull(juice_value: object = None) -> float:
    """The Culling Strike threshold % over the juiced rarity mix, Life-weighted (the note above)."""
    shares = mix({JUICE_KEY: juice_value})[0]
    life = sum(s * RARITY_LIFE[r] for r, s in shares.items())
    return round(100 * (1 - sum(s * RARITY_LIFE[r] * (1 - CULL[r] / 100) for r, s in shares.items()) / life), 4)


# (R10 MAP3) Map monsters' Poise (their Heavy Stun / Freeze / Electrocute / Pin threshold, as a % of the level's base):
# PoB scores a mapping request's map enemy as not a boss (map_enemy_config: enemyIsBoss None, PoB's own 100%), while
# bosses.threshold_scale rescaled PoB's buildup by 938 / the pinnacle's Poise as if PoB scored its Pinnacle enemy.
# POISE_COLUMN: the pack members' MonsterVarieties.PoiseThreshold column, weighted by the pack entries x the members'
# Life, harmonic (the bar's fill time), over every ordinary pack: 105.7% (mean 110.4; the 34 packs naming a real map:
# 108.1 / 113.4; 24% of the Life at the plain 100) (1.0 export snapshot-27340507: scratch/map3/poise_members.py, MEDIUM:
# the same weighting as MONSTER_LIFE_MULT). POISE_RARITY: the 1.0 Mods' poise_threshold_+%_final_from_rarity, MonsterMagic2
# +26 / MonsterRare2 +125 (Unique +500, RareMonsterPack +70 not read: a Rare's pack-mates' line, UNVERIFIED which
# monsters carry it) (checked: every Mods row holding that stat, scratch/map3/poise_rarity.py; HIGH). A Rare's own
# monster mods that raise Poise not read (a low side of the threshold).
POISE_COLUMN = 105.7
POISE_RARITY = {"Normal": 1.0, "Magic": 1.26, "Rare": 2.25}


def map_poise(juice_value: object = None) -> float:
    """The map monsters' Poise % over the juice's rarity mix, weighted by Life, harmonic (the note above)."""
    shares = mix({JUICE_KEY: juice_value})[0]
    life = {r: s * RARITY_LIFE[r] for r, s in shares.items()}
    return sum(life.values()) / sum(w / (POISE_COLUMN * POISE_RARITY[r]) for r, w in life.items())


def poise_scale(stats: dict | None) -> float | None:
    """bosses.threshold_scale on a mapping request's stats (MAPPING_KEY set, as dazed_stats carries it) with the map
    enemy on: PoB's 100% (not a boss) / map_poise; None otherwise (the boss preset's)."""
    if not (MAP_ENEMY and active(stats or {})):
        return None
    return 100.0 / map_poise((stats or {}).get(JUICE_KEY))


# (R10 MAP3; the manager 17:43: the map Heavy Stun OVERCOUNT) A map monster's Heavy Stun lasts MAP_HEAVY_STUN_S: the
# pack members' .ot chain (set_base_heavy_stun_duration_ms, else Monster.ot's base_heavy_stun_duration_ms 2000; the
# boss's BossBase.ot 4000 is a boss's), weighted by the pack entries x expected size x Life over every ordinary pack
# (1,930 member rows; by count 2.51 s; the 34 packs naming a real map 2.45 / 2.47 s; 15% at Monster.ot's 2.0 s, the most
# common override 3.0 s) (1.0 export snapshot-27340507, scratch/map3/stun_members.py; MEDIUM: rarity's effect on the
# duration not read, UNVERIFIED whether Magic / Rare mods change it). MAP_PRIMED: the Primed-for-Stun share of the bar
# (KeywordPopups PrimedStun: Normal 40% / Magic 50% / Rare 60%), Life-weighted over the juice's rarity mix.
MAP_HEAVY_STUN_S = 2.54
PRIMED_BY_RARITY = {"Normal": 0.40, "Magic": 0.50, "Rare": 0.60}
ALIVE_KEY = "_map_alive"  # stats key (models.dazed_stats): seconds a map monster lives under the build's damage


def map_primed(juice_value: object = None) -> float:
    shares = mix({JUICE_KEY: juice_value})[0]
    life = {r: s * RARITY_LIFE[r] for r, s in shares.items()}
    return sum(w * PRIMED_BY_RARITY[r] for r, w in life.items()) / sum(life.values())


def monster_alive(build) -> float | None:
    """(R10 MAP3) Seconds a map monster lives under the build's damage on a mapping build: an average map monster's
    Life (monster_life) / the main skill's damage on it (objective.main_dps of build.stats: an area hit lands its whole
    damage on each monster it reaches; the Cull's earlier end not taken off, the longer side). None when not mapping or
    nothing is read."""
    from builder.search import objective, recovery

    if not (MAP_ENEMY and is_mapping_build(build)):
        return None
    stats = {**(getattr(build, "stats", None) or {}), **build.boss_stats}
    life = monster_life(_num(stats.get(recovery.MAPPING_KEY)), stats)
    damage = objective.main_dps(stats)
    return life / damage if life > 0 and damage > 0 else None


def stun_cycles(alive: float, first: float, d: float, every: float) -> float:
    """Heavy Stuns of one map monster in its `alive` s: the first when its bar first fills (`first` s), then one every
    `every` s (the stun's `d` s + the refill); 0 when it dies first."""
    if alive <= 0 or first >= alive:
        return 0.0
    return 1.0 + max(0.0, alive - first - d) / every if every > 0 else 1.0


def cull_target(build) -> dict | None:
    """(R10 MAP3; the manager 17:20 (1)) What the Culling models (Murderous Intent's Empowered Cull, the Mist Raven's
    Cull, Culled on Block, Lightning Warp's Shocked Ground window) read on a mapping build with the map enemy on, in
    place of the boss preset's threshold / Life bars / pool: {"threshold": map_cull's Life-weighted share (the one PoB's
    CullMultiplier is given, map_enemy_config), "bars": 1.0 (a map monster dies once: EVERY monster gets its own Cull
    window, so the saving is per monster, at its own fight time pool / DPS: an area skill's DPS lands on each monster it
    hits, MEDIUM), "pool": an average map monster's Life (monster_life, the juice's rarity mix: one average monster, not
    each rarity apart, LOW-MEDIUM), "hit_every": one monster's seconds between hits on you (MONSTER_HIT_EVERY), "name",
    "how"}. None when not mapping (the boss preset's, unchanged)."""
    from builder.search import recovery

    if not (MAP_ENEMY and is_mapping_build(build)):
        return None
    stats = build.boss_stats
    level = _num(stats.get(recovery.MAPPING_KEY))
    life = monster_life(level, stats)
    if life <= 0:
        return None
    t = map_cull(stats.get(JUICE_KEY))
    return {"threshold": t / 100.0, "bars": 1.0, "pool": life, "hit_every": MONSTER_HIT_EVERY, "name": "map monsters",
            "how": (f"map monsters (a mapping request): each its own Cull window at {t:.1f}% (Normal 35% / Magic 20% / "
                    f"Rare 10% over the pack's Life), an average monster's {life:,.0f} Life at level "
                    f"{int(min(max(round(level), 1), recovery.MAPPING_MAX_LEVEL))} ({juice(stats.get(JUICE_KEY))[0]} "
                    f"juice), not the pinnacle's last bar (LOW-MEDIUM: one average monster)")}


@functools.lru_cache(maxsize=8)
def _table(path: str, name: str) -> tuple[float, ...]:
    text = Path(path).read_text(encoding="utf-8")
    m = re.search(r"data\." + name + r"\s*=\s*\{([^}]*)\}", text)
    return tuple(float(v) for v in m.group(1).split(",") if v.strip()) if m else ()


def low_life_damage_share(hit: float, low: float = 0.35, cull: float = 0.0) -> float:
    """(R10 MAP4; the manager 13 Dec 08:13, per-monster Low Life) The share of the damage that counts against one map
    monster on Low Life (its last `low` of its Life, KeywordPopups LowLife), for hits of `hit` of its Life each, the
    fight ending at `cull` (the Cull's threshold): a hit counts on Low Life when it LANDS with the monster at `low` or
    less, and only up to what is left above the cull (overkill isn't dealt). A build that kills from above `low` in one
    hit deals nothing on Low Life (a one-shot: 0); a small hit tends to (low - cull) / (1 - cull), the boss reading."""
    low, cull = min(max(low, 0.0), 1.0), min(max(cull, 0.0), 0.99)
    smooth = max(low - cull, 0.0) / (1.0 - cull)
    if hit <= 1e-3:
        return smooth
    left, on_low, total, steps = 1.0, 0.0, 0.0, 0
    while left > cull + 1e-12 and steps < 10_000:
        dealt = min(hit, left - cull)
        if left <= low + 1e-12:
            on_low += dealt
        total += dealt
        left -= hit
        steps += 1
    return on_low / total if total > 0 else 0.0


# (MECHR67, FRESHFIX1 D23; an OVERCOUNT) Magic and Rare monsters take less from Curses, Exposure and Slows, as a boss does:
# 1.0 Mods MonsterMagic12-14 (slow_potency / curse_effect_on_self / exposure_effect_on_self _+%_final_from_rarity) -15 and
# MonsterRare13 / 15 / 16 -30 (MonsterUnique11 / 13 / 14 -50, PoB's boss preset) (checked: game-27491293 tables/Mods.json,
# scratch/mechr67/mm.py; 0.5's rows the same by FRESHPLAN1's read; poe2db not read: HIGH for the numbers). The map enemy
# is one Normal monster, so all of them counted in full. The Life-weighted mean over the juice's rarity mix is put on it
# as PoB's boss preset puts its own (engine/bridge.lua's config hook: CurseEffectOnSelf / ExposureEffectOnSelf /
# SlowEffectOnSelf MORE). MEDIUM: one average monster, the Rares' Life share LOW as RARITY_SHARES.
DEBUFF_LESS = {"Normal": 0.0, "Magic": 15.0, "Rare": 30.0}
DEBUFF_KEY = "ledgerMapDebuffLess"  # (resetConfig's input the config hook reads: % less)


def map_debuff_less(juice_value: object = None) -> float:
    """% less Curse / Exposure / Slow effect on the map's monsters, Life-weighted over the juice's rarity mix."""
    shares = mix({JUICE_KEY: juice_value})[0]
    life = {r: s * RARITY_LIFE[r] for r, s in shares.items()}
    return round(sum(w * DEBUFF_LESS[r] for r, w in life.items()) / sum(life.values()), 2)


def map_enemy_config(level: float, juice_value: object = None) -> dict:
    """bridge.resetConfig's `boss` for a mapping request (the note above): the worst-case pinnacle's hits and pace, the
    map monsters' resistances / Armour / Evasion / Culling threshold, not a boss, at the area level."""
    from builder.pob import data10
    from builder.search import bosses, recovery

    lv = int(min(max(round(level), 1), recovery.MAPPING_MAX_LEVEL))
    path = str(data10.pob_data_file("Misc.lua"))
    armour, evasion = _table(path, "monsterArmourTable"), _table(path, "monsterEvasionTable")
    out = {k: v for k, v in bosses.config_vars(bosses.DEFAULT).items()
           if k not in ("enemyArmour", "enemyEvasion", "cullingStrikeUniqueThreshold")}
    res = map_resists(lv, juice_value)
    out.update({"enemyIsBoss": "None", "enemyLevel": lv, "enemyFireResist": res["Fire"],
                "enemyColdResist": res["Cold"], "enemyLightningResist": res["Lightning"],
                "enemyChaosResist": res["Chaos"], "cullingStrikeNormalThreshold": map_cull(juice_value),
                # (rare_credit's box read: the same threshold, so ticking "Is the enemy Rare?" moves only Rare lines)
                "cullingStrikeRareThreshold": map_cull(juice_value), DEBUFF_KEY: map_debuff_less(juice_value)})
    if len(armour) >= lv and len(evasion) >= lv:
        out["enemyArmour"] = round(armour[lv - 1] * (1 + MAP_ARMOUR_PCT / 100))
        out["enemyEvasion"] = round(evasion[lv - 1] * (1 + MAP_EVASION_PCT / 100))
    return out


def taken_view(build, seen: dict) -> dict:
    """(R10 MAP2) `seen` (a reader's own PoB stats for objective.boss_taken: the recovery income's Soul Tether, Temporal
    Rift reset, The Black Doubt cap, the Overflow rows, Everlasting Sacrifice) through with_map_packs on a mapping build,
    at the build's clear (its clear fields read once): the same packs objective.prepare gives the defences. Unchanged
    when not mapping, a boss named in `seen`, or no clear is read."""
    from builder.search import objective

    if not is_mapping_build(build) or (seen or {}).get("_boss") or (seen or {}).get(APPLIED):
        return seen
    fields = [p + f for p in ("", "Minion.") for f in (*KILL_FIELDS, *objective.CLEAR_PARTS)]
    try:
        extra = build.call("stats", fields=[*fields, "EffectiveMovementSpeedMod", USE_SHARE, COST_SHARE])  # (MECHR45)
    except Exception:  # (a test double without a bridge)
        extra = {}
    read = with_map_packs({**extra, **own_chains(build), **seen, **build.boss_stats})
    return read if read.get(APPLIED) else seen


def when_hit_view(build, seen: dict) -> dict:
    """(R10 MAP3; the manager 17:20 (2)) taken_view for a "when hit" reader (bosses.benefit_skill_time's callers that
    read PoB's own stats): on a mapping build the request's DEFAULT boss a caller put in `_boss` (a mapping request names
    no boss: `request.boss or DEFAULT`) is taken out first, so the packs' pace is read. Unchanged otherwise."""
    if is_mapping_build(build) and (seen or {}).get("_boss"):
        seen = {k: v for k, v in seen.items() if k != "_boss"}
    return taken_view(build, seen)


def hit_every(build, seen: dict) -> dict:
    """(FIX2, U342) {HIT_EVERY: seconds between two hits at you} for a reader of its own PoB stats (`seen`) that can't take the
    whole when_hit_view, on a mapping build: the packs' pace at the build's clear, as the defences read it. The states'
    evidence (conditions.Conditions.evidence) has the request's level but not the build's damage, so "Been Hit Recently",
    "Blocked Recently" and every other gain from hits there took the pinnacle boss's pace on a map. {} otherwise. (Averaged
    over the fight and the walk to the next pack, as every reader of the packs' pace: MEDIUM)"""
    read = when_hit_view(build, seen)
    every = _num(read.get("enemySkillTime"))
    return {HIT_EVERY: every} if read.get(APPLIED) and every > 0 else {}


def on_you_view(build, seen: dict) -> dict:
    """(R10 MAP2; the manager's 16:33: "the remaining pinnacle readers on mapping requests read the packs") `seen` (the
    Assumptions pass's own stats for the readers of what the enemy does to you: its Ignites / Shock / Poison / Bleed
    on you, Chill / Freeze, Light Stun) on a mapping build: through with_map_packs at the build's clear (its clear
    fields read once), then each {Type}TakenHit put back to the map monster's WHOLE part of the type (with_map_packs
    divides by the boss's type share for boss_taken's weighted sum) and ALL_TYPES set: every map hit carries every type
    (PoB's non-boss enemy, A67-232), so boss_hits.kind_hit reads each type in every landed hit, ailment_hits the
    packs' pace (enemySkillTime = one monster hit before avoidance), recovery._light_stuns each hit once at its whole
    size. Unchanged when not mapping or no clear is read. The MoM readers keep `seen` (they rewrite it themselves)."""
    from builder.search import boss_hits, objective

    read = taken_view(build, seen)
    if read is seen or not read.get(APPLIED):
        return seen
    shares = boss_hits.type_shares(boss_hits.boss_name(read))
    out = dict(read)
    for t in objective.RECOVERY_DAMAGE_TYPES:
        out[f"{t}TakenHit"] = _num(read.get(f"{t}TakenHit")) * shares.get(t, 0.0)
    out[ALL_TYPES] = True
    return out


def all_types_hit(stats: dict) -> float:
    """The map monster's whole hit after mitigation (every type's part) in an on_you_view; 0 otherwise."""
    from builder.search import objective

    if not (stats or {}).get(ALL_TYPES):
        return 0.0
    return sum(max(_num(stats.get(f"{t}TakenHit")), 0.0) for t in objective.RECOVERY_DAMAGE_TYPES)


def enemy_note(build) -> dict | None:
    """(the report's row in place of bosses.note on a mapping build with the map enemy on) What PoB scores the damage
    against; None otherwise."""
    from builder.search import bosses, recovery

    if not (MAP_ENEMY and is_mapping_build(build)):
        return None
    stats = build.boss_stats
    cfg = map_enemy_config(_num(stats.get(recovery.MAPPING_KEY)), stats.get(JUICE_KEY))
    name = juice(stats.get(JUICE_KEY))[0]
    worst = bosses.config_vars(bosses.DEFAULT)
    return {"label": "Enemy: map monsters (not a boss)",
            "value": f"Fire {cfg['enemyFireResist']:g}% / Cold {cfg['enemyColdResist']:g}% / Lightning "
                     f"{cfg['enemyLightningResist']:g}% / Chaos {cfg['enemyChaosResist']:g}%",
            "basis": (f"a mapping request's damage is scored against the map's monsters at area level "
                      f"{cfg['enemyLevel']} ({name} juice), not the pinnacle (the manager's ruling, 12 Dec): their "
                      f"resistances from the 1.0 monster tables over every ordinary pack's members, weighted by Life "
                      f"(HIGH), with Magic / Rare monsters' resistance mods and a Rare's resistance aura at assumed mod "
                      f"counts and the Waystone's monster-resistance line at its chance (LOW); the clear's resistance is "
                      f"the one that takes the same time to kill them all. Armour {cfg.get('enemyArmour', 0):,} / Evasion "
                      f"{cfg.get('enemyEvasion', 0):,} (PoB's monster tables + the members' Armour / Evasion %, MEDIUM). "
                      f"Culling Strike at {cfg['cullingStrikeNormalThreshold']:.1f}% (Normal 35% / Magic 20% / Rare 10% "
                      f"over the pack's Life). Curses, Exposure and Slows {cfg[DEBUFF_KEY]:.1f}% weaker (Magic "
                      f"monsters take 15% less of them, Rares 30%, by their share of the pack's Life). PoB reads one "
                      f"Normal enemy: 'against Rare or Unique enemies' lines aren't counted for the Rares here (their "
                      f"own row, LOW). Not read: the Waystone's monster Armour / Evasion / Energy Shield and "
                      f"less-curse-effect lines. Without it (the pinnacle): Fire {worst['enemyFireResist']}% / Cold "
                      f"{worst['enemyColdResist']}% / Lightning {worst['enemyLightningResist']}% / Chaos "
                      f"{worst['enemyChaosResist']}%, Armour {worst['enemyArmour']:,}, Culling "
                      f"{worst['cullingStrikeUniqueThreshold']:.1f}%. {SOURCE}."),
            "confidence": "MEDIUM-LOW"}


RARE_CREDIT_KEY = "Map Rares: 'against Rare or Unique' lines"  # (objective.whole_scales key, R10 MAP2)
RARE_CONDITION = "RareOrUnique"
RARE_BOX = "conditionEnemyRareOrUnique"  # (PoB's "Is the enemy Rare?" box: Condition:RareOrUnique on the enemy)


def rare_life_share(juice_value: object = None) -> float:
    """The Rares' share of the juiced pack's Life (RARITY_SHARES x RARITY_LIFE)."""
    shares = mix({JUICE_KEY: juice_value})[0]
    life = {r: s * RARITY_LIFE[r] for r, s in shares.items()}
    return life["Rare"] / sum(life.values())


# (MISSING6, U104) The credit's two whole calculations only for a build that has something reading the enemy's Rare or Unique
# condition (bridge.conditionRead). POE2T38054: they were 11% of a map-side jewel step's time, in a build with no such line
RARE_ASKED_FIRST = os.environ.get("POE2_RARE_ASKED_FIRST", "1") != "0"


def _rare_asked(build) -> bool:
    """Whether the build holds a modifier that asks if the enemy is Rare or Unique; True where that can't be told."""
    try:
        return bool(build.call("conditionRead", var=RARE_CONDITION)["read"])
    except Exception:  # (a test double, recorded answers from before this call)
        return True


def rare_credit(build) -> dict | None:
    """(R10 MAP2; the manager 17:12 (1)) PoB scores a mapping request against ONE Normal monster, so "against Rare or
    Unique enemies" lines (and anything else reading the enemy's Condition:RareOrUnique) got no credit for the map's
    Rares, about half a juiced pack's Life. Read the main DPS once with PoB's "Is the enemy Rare?" box on and once off
    (bridge.setConfig, the box put back off), and blend by the time to deal the pack's Life: Normal / Magic Life at the
    plain DPS, the Rares' (rare_life_share) at the box-on DPS: factor = 1 / ((1 - w) + w x plain / rare), put in
    objective.whole_scales[RARE_CREDIT_KEY] (1.0 when not mapping or nothing moves). The map enemy's Rare Culling
    threshold equals its Normal one (map_enemy_config), so the box moves only the Rare lines (MEDIUM: Magic monsters
    have no PoB condition; the Rares' Life share LOW as RARITY_SHARES). Returns the play-guide row, or None."""
    from builder.search import objective

    scales = getattr(getattr(build, "objective", None), "whole_scales", None)
    if not (MAP_ENEMY and is_mapping_build(build)):
        if isinstance(scales, dict):
            scales.pop(RARE_CREDIT_KEY, None)
        return None
    if RARE_ASKED_FIRST and not _rare_asked(build):
        if isinstance(scales, dict):
            scales.pop(RARE_CREDIT_KEY, None)
        return None
    fields = [p + f for p in ("", "Minion.") for f in KILL_FIELDS]
    try:
        on = build.call("setConfig", vars={RARE_BOX: True}, fields=fields)["stats"]
        off = build.call("setConfig", vars={RARE_BOX: False}, fields=fields)["stats"]
    except Exception:  # (a test double without a bridge)
        return None
    plain, rare = objective.main_dps(off), objective.main_dps(on)
    w = rare_life_share(build.boss_stats.get(JUICE_KEY))
    factor = 1.0 / ((1 - w) + w * plain / rare) if plain > 0 and rare > 0 else 1.0
    if isinstance(scales, dict):
        if abs(factor - 1.0) > 1e-9:
            scales[RARE_CREDIT_KEY] = factor
        else:
            scales.pop(RARE_CREDIT_KEY, None)
    if abs(factor - 1.0) <= 1e-9:
        return None
    return {"label": "Map Rares: 'against Rare or Unique enemies' lines",
            "value": f"x{factor:.3f} damage",
            "basis": (f"PoB scores one Normal map monster; the Rares hold {w:.0%} of a pack's Life ({juice(build.boss_stats.get(JUICE_KEY))[0]} "
                      f"juice, LOW shares). Your damage against a Rare (PoB's 'Is the enemy Rare?' box on): "
                      f"{rare:,.0f} vs {plain:,.0f}; blended by the time to kill the pack's Life: x{factor:.3f}. "
                      f"Without it: x1.000. Magic monsters read as Normal (PoB has no Magic condition)"),
            "confidence": "MEDIUM-LOW"}


def enemy_resist(build, typ: str, default: float) -> float:
    """A model's enemy resistance of `typ` ("fire"...): the map monsters' on a mapping build with the map enemy on,
    else `default` (the boss preset's)."""
    from builder.search import recovery

    if not (MAP_ENEMY and is_mapping_build(build)):
        return default
    stats = build.boss_stats
    return map_resists(_num(stats.get(recovery.MAPPING_KEY)), stats.get(JUICE_KEY)).get(typ.capitalize(), default)


def _num(value: object) -> float:
    if value.__class__ is Traced:  # (MISSING11, U182)
        return value
    return float(value) if isinstance(value, (int, float)) else 0.0


def juice(value: object = None) -> tuple[str, tuple]:
    """(the juice's name, its JUICE row) for a request's / the stats' value; unknown or absent: the default."""
    name = str(getattr(value, "value", value) or DEFAULT_JUICE)
    return (name, JUICE[name]) if name in JUICE else (DEFAULT_JUICE, JUICE[DEFAULT_JUICE])


def mix(stats: dict | None = None) -> tuple[dict[str, float], float, float]:
    """(rarity shares of the monsters, pack size, packs on the same ground x) at the stats' juice."""
    _, (size, magic, rare, _, _) = juice((stats or {}).get(JUICE_KEY))
    weights = {"Normal": RARITY_SHARES["Normal"], "Magic": RARITY_SHARES["Magic"] * magic,
               "Rare": RARITY_SHARES["Rare"] * rare}
    total = sum(weights.values())
    return {k: v / total for k, v in weights.items()}, PACK_MONSTERS * size, total


def area_power(stats: dict | None = None) -> float:
    """The Monster Power a whole map holds at the stats' juice (AREA_MONSTERS' note)."""
    shares, size, ground = mix(stats)
    return AREA_MONSTERS * size / PACK_MONSTERS * ground * sum(share * MONSTER_POWER[r] for r, share in shares.items())


def active(stats: dict) -> bool:
    """Whether `stats` are a mapping request's (recovery.MAPPING_KEY set) with the pack model on."""
    from builder.search import recovery

    return MAP_PACKS and recovery.MOM_MAPPING_PROFILE and _num((stats or {}).get(recovery.MAPPING_KEY)) > 0


@functools.lru_cache(maxsize=4)
def _life_table(path: str) -> tuple[float, ...]:
    text = Path(path).read_text(encoding="utf-8")
    m = re.search(r"data\.monsterLifeTable\s*=\s*\{([^}]*)\}", text)
    return tuple(float(v) for v in m.group(1).split(",") if v.strip()) if m else ()


def monster_life(level: float, stats: dict | None = None) -> float:
    """An average map monster's Life at `level` (the juice's rarity mix in it; the note above); 0 without PoB's table."""
    from builder.pob import data10
    from builder.search import recovery

    table = _life_table(str(data10.pob_data_file("Misc.lua")))
    if not table:
        return 0.0
    lv = int(min(max(round(level), 1), recovery.MAPPING_MAX_LEVEL, len(table)))
    shares = mix(stats)[0]
    return table[lv - 1] * MONSTER_LIFE_MULT * sum(shares[r] * RARITY_LIFE[r] for r in shares)


def rare_life(level: float) -> float:
    """One Rare map monster's Life at `level` (monster_life's table, at a Rare's own Life); 0 without PoB's table."""
    from builder.pob import data10
    from builder.search import recovery

    table = _life_table(str(data10.pob_data_file("Misc.lua")))
    lv = int(min(max(round(level), 1), recovery.MAPPING_MAX_LEVEL, max(len(table), 1)))
    return table[lv - 1] * MONSTER_LIFE_MULT * RARITY_LIFE["Rare"] if table else 0.0


def rare_wait(build) -> float:
    """(FIX2, U338) The seconds a map's Rare stands near you before you turn to it, on average, by the clear's own fight
    (kill_stats): a pack dies in size / targets rounds, and the Rare is in any of them alike. 0 where one round takes the
    whole pack. (MEDIUM-LOW: a player who takes the Rare first waits 0, one who leaves it for last twice this)"""
    seen = kill_stats(build)
    fight, size, targets = (_num(seen.get(k)) for k in ("_map_fight", "_map_size", "_map_targets"))
    rounds = size / targets if targets > 0 else 0.0
    return fight * (1 - 1 / rounds) / 2 if rounds > 1 else 0.0


def survive_hits(level: float, juice_value: object = None) -> dict[str, float]:
    """{type: the survive floor's burst of that type} (THE USER: "Several hits + Rare mods"): one Rare's whole hit with
    its damage modifiers (RARE_HIT_MULT) + the other members on you at once (the ranged ones + BURST_MELEE_SHARE of the
    melee ones, of the juiced pack), each a Normal monster's whole hit in that type (PoB's non-boss enemy's total,
    recovery.mapping_hits summed; Chaos at PoB's 1 / 2.5; a Rare's base hit is a Normal one's, monster_rarity_damage_+%_
    final 0), x the juice's monster damage. Hits summed as one (Armour against several smaller hits understated: the
    cautious side). LOW-MEDIUM."""
    from builder.search import recovery

    hits = recovery.mapping_hits(level)
    if not hits:
        return {}
    _, (size, _, _, damage, _) = juice(juice_value)
    at_once = max(round(PACK_MONSTERS * size * (RANGED_SHARE + (1 - RANGED_SHARE) * BURST_MELEE_SHARE)), 1)
    whole = sum(v for t, v in hits.items() if t != "Chaos")
    burst = (RARE_HIT_MULT + (at_once - 1)) * whole * damage
    return {t: (burst / 2.5 if t == "Chaos" else burst) for t in hits}


def burst_count(juice_value: object = None) -> int:
    """The hits landing together in survive_hits' burst."""
    _, (size, _, _, _, _) = juice(juice_value)
    return max(round(PACK_MONSTERS * size * (RANGED_SHARE + (1 - RANGED_SHARE) * BURST_MELEE_SHARE)), 1)


def exposure(size: float, targets: float, fight: float, delay: float) -> float:
    """Monster-seconds of a pack's members on you from `delay` s after it starts: they die in batches of `targets` every
    fight / (size / targets) s."""
    if fight <= 0 or size <= 0:
        return 0.0
    batches = max(size / max(targets, 1e-9), 1.0)
    tau = fight / batches
    total, k = 0.0, 0
    while k * tau < fight and k < 10_000:
        start, end = max(k * tau, delay), min((k + 1) * tau, fight)
        if end > start:
            total += max(size - k * targets, 0.0) * (end - start)
        k += 1
    return total


USE_SHARE = "LedgerUseShare"  # (the bridge's share of the main's uses its cost cap / Combo cuts leave: [0, 1], absent 1)


def use_share(stats: dict) -> float:
    """(R10 MAP4, AUDIT91 A67-246) The share of PoB's uses a second the main skill really makes under the search's cuts
    on its USES (the cost cap, Assumptions.mana_cap; the Combo / walking share): the bridge's LedgerUseShare. The cap
    reaches the clear's damage already (a "DPS" MORE line PoB holds, read a pass behind as every model reads PoB), but
    PoB's Speed stays uncut, so a capped build's time a use read too short. A minion main isn't capped: 1."""
    from builder.search import objective

    minion = objective.per_second(stats, "Minion.") > objective.per_second(stats)
    return objective.use_share(stats, "Minion." if minion else "")  # (one reading: clear_estimate's, A67-259)


# (MECHR45 row 3; ROLES11's note 19 Dec 08:30, POE2T34250, an OVER of the hits taken where a cost cap binds) The hits a
# mapping build takes (with_map_packs: the share of the clear spent in a pack's fight) read the pack's fight time from
# the main's DPS in PoB's output, which holds the cost cap's own cut (Assumptions.mana_cap's ManaCap "DPS" MORE). With
# Mind over Matter the cap reads those hits' Mana drain, so a cut lengthened the fight, raised the drain and deepened
# the cut a pass later: the cap fed itself, and where a pass ever held a low cut the build stayed there (THE USER's run1
# + Lightning Coil with a 25% Mind over Matter ring: the mapping score fell to nothing, "a pack dies in 299.19 s" where
# the uncut DPS kills it in ~7 s). The boss fight's length is already read at the main's FULL pace for the same cap
# (flasks.FULL_PACE, R10 MODEL16: a fixed point, the answer not depending on the cut held); the pack's fight now is too:
# its damage and uses / the cost caps' own share (the bridge's LedgerCostShare: the Mana and Runic Ward caps' lines, not
# the Combo / walking share, which is time the player really spends). Kills a second (kill_rate) keep the capped
# clear: that is how fast the build really clears. Not fed back: the slower clear where the cap binds lengthens the
# fights and the hits taken (an UNDERCOUNT of the drain there, as the boss fight's reading); a cut held at x0 can't be
# divided out (the main's damage reads 0): the cycle as PoB gives it, said. POE2_PACK_FULL_PACE=0: before.
FULL_PACE_HITS = os.environ.get("POE2_PACK_FULL_PACE", "1") != "0"
COST_SHARE = "LedgerCostShare"


def cost_share(stats: dict) -> float:
    """(FULL_PACE_HITS's note) the cost caps' share of the main's uses in [0, 1] (none read: 1)."""
    value = (stats or {}).get(COST_SHARE)
    return 1.0 if value is None else min(max(_num(value), 0.0), 1.0)


def clear_cycle(stats: dict, full_pace: bool = False) -> dict | None:
    """The build's map clear, from its own damage and reach (the note above): {"fight": s a pack's fight lasts,
    "travel": s to the next pack, "targets", "size", "on_you": monsters hitting you on average during the fight (the
    ranged share from the start, the melee ones after APPROACH_S), "kills": kills a second, "life": an average monster's
    Life, "damage", "shares", "juice"}; None without the level, the tables or any damage."""
    from builder.search import objective, recovery, usage

    level = _num((stats or {}).get(recovery.MAPPING_KEY))
    life = monster_life(level, stats) if level > 0 else 0.0
    damage = objective.main_dps(stats)
    if life <= 0 or damage <= 0:
        return None
    shares, size, density = mix(stats)
    parts = objective.clear_estimate(stats, damage)
    # (MECHR45: FULL_PACE_HITS) the cost caps' cut out of the main's damage and uses, for the hits taken; a minion main
    # isn't capped (objective.use_share)
    k = cost_share(stats) if full_pace and FULL_PACE_HITS and objective.per_second(stats) >= objective.per_second(
        stats, "Minion.") else 1.0
    pace = 1.0 / k if 1e-6 < k < 1.0 else 1.0
    damage *= pace
    targets = min(max(_num(parts["targets"]), 1.0), size)
    speed = (_num(parts["uses_per_second"]) or 1.0) * pace  # (the cap's use share already in it: objective.use_share)
    movement = max(_num(parts["movement_speed"]) or 1.0, 0.1)
    fight = size / targets * (life / damage + 1.0 / speed)
    travel = objective.TRAVEL_SECONDS / movement / density  # (more packs on the same ground: less walking, LOW)
    # (R10 MAP4) metres walked to the next pack: the travel time at the base run speed x the build's movement speed
    walk = travel * usage.BASE_RUN * movement
    # (MISSING6, O9: a totem main's placing, pack by pack; in "travel", as no monster of the next pack is on you yet)
    travel += objective.pack_wait(fight + travel, _num(parts.get("pack_place")), _num(parts.get("pack_every")))
    seconds = RANGED_SHARE * exposure(size, targets, fight, 0.0) + (1 - RANGED_SHARE) * exposure(size, targets, fight,
                                                                                                 APPROACH_S)
    return {"fight": fight, "travel": travel, "walk": walk, "targets": targets, "size": size, "on_you": seconds / fight,
            "kills": size / (fight + travel), "life": life, "damage": damage, "shares": shares,
            "juice": juice(stats.get(JUICE_KEY))[0], "pace": pace}


def landed(stats: dict, cycle: dict) -> tuple[float, float, float]:
    """(landed hits a second over the clear cycle, monster hits a second before avoidance, the Slow factor) for the pack
    model (the note above): the monsters on you x their pace x the fight's share of the cycle, then evade / block /
    whole-hit avoidance as PoB rolls them (MODEL22's reading), the build's Slows on the enemy as PoB scored them."""
    from builder.search import boss_hits, bosses

    scored = _num(stats.get(PINNACLE_SKILL_TIME) or stats.get("enemySkillTime"))
    name = boss_hits.boss_name(stats)
    slowed = scored / bosses.defence_hit_every(name) if scored > 0 else 1.0
    share = cycle["fight"] / (cycle["fight"] + cycle["travel"])
    raw = cycle["on_you"] / (MONSTER_HIT_EVERY * max(slowed, 1e-9)) * share
    evade, block = boss_hits.evade_block(stats)
    return raw * (1 - evade) * (1 - block) * boss_hits.hit_avoid_kept(stats), raw, slowed


def map_hit_sizes(stats: dict) -> dict[str, float]:
    """{type: that part of one map monster's hit before your mitigation} on a mapping request, the juice's damage in it; {} otherwise."""
    from builder.search import recovery

    if not active(stats):
        return {}
    dmg = juice(stats.get(JUICE_KEY))[1][3]  # (the juice's monster damage)
    return {k: v * dmg for k, v in recovery.mapping_hits(_num(stats.get(recovery.MAPPING_KEY))).items()}


def with_map_packs(stats: dict) -> dict:
    """(the note above) A mapping request's stats with the enemy-hit fields every boss_taken reader uses rewritten to
    the map packs: each {Type}TakenHit at a map monster's hit (PoB's reading at the pinnacle hit it was given, scaled
    linearly per type: Armour against the smaller Physical hit understated, LOW-MEDIUM, as MODEL22's), ALL types in one
    hit (A67-232), and enemySkillTime at the packs' landed pace; the reading under APPLIED, PoB's own enemySkillTime under
    PINNACLE_SKILL_TIME. Unchanged when not a mapping request, already rewritten, or the build deals no damage."""
    from builder.search import boss_hits, objective, recovery

    if not active(stats) or APPLIED in stats:
        return stats
    scored = _num(stats.get("enemySkillTime"))
    cycle = clear_cycle(stats, full_pace=True)  # (MECHR45: FULL_PACE_HITS, the hits at the main's full pace)
    hits = map_hit_sizes(stats)
    if cycle is None or not hits or scored <= 0:
        return stats
    name = boss_hits.boss_name(stats)
    given = boss_hits.mean_hits(name)
    shares = boss_hits.type_shares(name)  # (boss_taken weights by these; your own type avoidance stays in its weights)
    out = dict(stats)
    for t in objective.RECOVERY_DAMAGE_TYPES:
        if f"{t}TakenHit" in stats and given.get(t, 0) > 0 and shares.get(t, 0) > 0:
            # (the map monster's hit over PoB's; / the boss's type share, so boss_taken's weighted sum reads every type
            # at its whole size: all of them in one hit, PoB's enemy)
            out[f"{t}TakenHit"] = _num(stats[f"{t}TakenHit"]) * hits[t] / given[t] / shares[t]
        else:
            out[f"{t}TakenHit"] = 0.0
    out[PINNACLE_SKILL_TIME] = scored
    out[APPLIED] = {}  # (from here boss_hits.shares reads no unavoidable share: none read for map monsters, UNVERIFIED)
    land, raw, slowed = landed(out, cycle)
    # (boss_taken lands land_share / enemySkillTime hits a second, on_block blocks block_share / enemySkillTime: so the
    # time is one monster hit before avoidance, and PoB's evade / block / avoidance roll as for the boss)
    out["enemySkillTime"] = 1 / raw if raw > 0 else 1e12
    out[APPLIED] = {**cycle, "landed": land, "raw": raw, "slowed": slowed,
                    "level": int(min(max(round(_num(stats.get(recovery.MAPPING_KEY))), 1), recovery.MAPPING_MAX_LEVEL)),
                    "hit": sum(hits.values())}
    return out


def describe(reading: dict) -> str:
    """The play guide's / report's sentence for a with_map_packs reading."""
    if not reading:
        return ""
    return (f"map packs (LOW-MEDIUM): level-{reading['level']} packs of {reading['size']:.1f} ({reading['juice']} juice; 1.0 MonsterPacks' "
            f"median 5), {reading['shares']['Magic']:.0%} Magic / {reading['shares']['Rare']:.0%} Rare (LOW), "
            f"{reading['life']:,.0f} Life a monster on average; you reach {reading['targets']:.1f} a use, so a pack dies "
            f"in {reading['fight']:.2f} s and the next is {reading['travel']:.1f} s away: {reading['kills']:.2f} kills/s; "
            f"{reading['on_you']:.1f} monsters hitting you on average while a pack lives (ranged ones at once, melee "
            f"ones after {APPROACH_S:g} s), each hitting every "
            f"{MONSTER_HIT_EVERY:g} s" + (f" x{reading['slowed']:.2f} (your Slows)" if abs(reading['slowed'] - 1) > 1e-9
                                         else "")
            + f" for {reading['hit']:,.0f} (all types in one hit, PoB's non-boss enemy): {reading['landed']:.2f} landed "
            f"hits/s over the clear (no hits while walking; none dodged; {SOURCE})")


KILL_FIELDS = ("CombinedDPS", "ShowAverage", "CullMultiplier", "ReservationDpsMultiplier", "TotalDPS", "AverageDamage",
               "TotalDotDPS", "LedgerNoHit")  # (objective.per_second's fields, own and the minion's)
KILLS_CACHE = "_map_kills"  # build attribute: (the pass's kill_stats answer) set by Assumptions.models each resolve


def is_mapping_build(build) -> bool:
    """Whether `build` is scored for a mapping request with the packs on (its boss_stats carry recovery.MAPPING_KEY)."""
    return active(getattr(build, "boss_stats", None) or {})


def own_chains(build) -> dict:
    """(FIX2, U346) The Chains of the main skill that PoB doesn't count, as objective.clear_estimate reads them: those it has
    against Bleeding enemies and those its conditions pay for (below 0 where PoB counts too many), as the last pass found
    them. The build's score had them (state.added_stats); a reader with stats of its own cleared a pack without them, so
    the same build killed fewer monsters a second for its Onslaught and its "Recently" lines than in its own score."""
    from builder.search import models

    bleed, cond = _num(getattr(build, "bleed_chains", 0.0)), _num(getattr(build, "cond_chains", 0.0))
    return {**({models.BLEED_CHAIN_FIELD: bleed} if bleed > 0 else {}), **({models.COND_CHAIN_FIELD: cond} if cond else {})}


def kill_stats(build, boss: str | None = None, fresh: bool = False) -> dict:
    """bosses.kill_stats for `build`'s request: the boss preset's (add kills, Culls, add Life), or for a mapping request
    (is_mapping_build) the map packs at the build's own clear: KILLS_STAT = CULLS_STAT = the kills a second (whether the
    build can Cull is the reader's check, as for the presets), ADD_LIFE_STAT = an average map monster's Life, "_map_kills_
    how" the reading. Read from the build's current PoB state (one stats call), cached on the build (KILLS_CACHE) until
    `fresh` (Assumptions.models asks fresh once a resolve)."""
    from builder.search import bosses, objective

    boss = boss or bosses.DEFAULT
    base = bosses.kill_stats(boss)
    if not is_mapping_build(build):
        return base
    cached = getattr(build, KILLS_CACHE, None)
    if cached is not None and not fresh:
        return {**base, **cached}
    fields = [p + f for p in ("", "Minion.") for f in (*KILL_FIELDS, *objective.CLEAR_PARTS)]
    try:
        stats = {**build.call("stats", fields=[*fields, "EffectiveMovementSpeedMod", USE_SHARE]), **own_chains(build),
                 **build.boss_stats}
        for key, name in ((objective.PACK_PLACE, "pack_place"), (objective.PACK_EVERY, "pack_every")):
            if _num(getattr(build, name, 0.0)) > 0:  # (MISSING6, O9)
                stats[key] = _num(getattr(build, name))
    except Exception:  # (a test double without a bridge: the boss preset's, said)
        return {**base, "_map_kills_how": "map packs: the build's stats couldn't be read (the boss preset's kills)"}
    first = ""
    if (needs := getattr(build, "corpse_main", None)) is not None:  # (MISSING6, U107: its own damage waits for the first kills)
        from builder.search import missing6

        stats, first = missing6.first_kills(build, stats, *needs)
    else:  # (MISSING10, U127: what your other skills kill, and the time their presses take off the main)
        from builder.search import missing10

        stats, first = missing10.every_kill(build, stats, getattr(build, "kills_skill", None))
    rate, how = kill_rate(stats)
    how += first
    cycle = clear_cycle(stats)
    out = {bosses.KILLS_STAT: rate, bosses.CULLS_STAT: rate, bosses.ADD_LIFE_STAT: cycle["life"] if cycle else 0.0,
           "_map_kills_how": how, "_map_targets": cycle["targets"] if cycle else 0.0,
           "_map_size": cycle["size"] if cycle else 0.0,
           "_map_fight": cycle["fight"] if cycle else 0.0, "_map_travel": cycle["travel"] if cycle else 0.0,
           "_map_walk": cycle["walk"] if cycle else 0.0,  # (R10 MAP4: the walk between packs, assumptions.roll_rate)
           "_map_main_share": _num(stats.get("_map_main_share", 1.0))}  # (missing10.MAIN_KILLS)
    try:
        setattr(build, KILLS_CACHE, out)
    except Exception:
        pass
    return {**base, **out}


def rare_kills(build, kills: float) -> float:
    """(MISSING6, U89) The map Rares among `kills` a second (0 off a mapping request: a preset's adds are Normal, charm_feed's
    RESEARCH129 note): what fires a Golden Charm's "Used when you kill a Rare or Unique enemy"."""
    if kills <= 0 or not is_mapping_build(build):
        return 0.0
    seen = {**(getattr(build, "stats", None) or {}), **(getattr(build, "boss_stats", None) or {})}
    return kills * mix(seen)[0]["Rare"]


def near_kills(build) -> tuple[float, float, str] | None:
    """(R10 MAP3; the manager 17:20 (1): Frozen Spite, and any "% of the slain enemy's Life" source that hits the
    monsters next to the one slain) (kills a second whose dying monster still has a living pack member next to it, an
    average slain monster's Life, how) on a mapping build; None otherwise (the boss preset's adds, unchanged). The pack
    dies in batches of the build's `targets` (clear_cycle): every batch but the last leaves living members beside the
    slain, so that share of the kills is 1 - targets / pack size (0 where one use reaches the whole pack). A pack's
    members stand within a few metres of each other (taken as within Frozen Spite's 1.5 m blast of where a fragment
    lands: LOW-MEDIUM, the upper side; MonsterPacks gives no spacing). The slain monster's Life is the kills' average
    (Normal / Magic / Rare at the juice's count shares x their Life: monster_life)."""
    from builder.search import bosses

    if not is_mapping_build(build):
        return None
    kills = kill_stats(build)
    rate, life = _num(kills.get(bosses.KILLS_STAT)), _num(kills.get(bosses.ADD_LIFE_STAT))
    size, targets = _num(kills.get("_map_size")), _num(kills.get("_map_targets"))
    share = max(0.0, 1.0 - targets / size) if size > 0 else 0.0
    return rate * share, life, (f"map packs: {rate:.2f} kills/s, {share:.0%} of them with a pack member still alive "
                                f"beside the slain (batches of {targets:.1f} of {size:.1f} a pack; the pack's spacing "
                                f"taken as within the blast, LOW-MEDIUM); an average slain monster's {life:,.0f} Life "
                                f"({kills.get('_map_kills_how') or ''})")


# (PARSE16; the manager 17 Dec 07:50 (2), MECHR21's MAPPING UNDERCOUNT; THE USER's 12 Dec rule: mapping requests model
# packs at the build's clear speed) The on-kill explosion readers (Burning / Bleeding / Shocked enemies explode, Zealous
# Inquisition, Penance, Bursting Fen Toad, Plague Burst, Combust) were written for a boss fight: the preset's adds dying
# near the boss (bosses.adds_near / bosses.Kills). On a mapping request they read the same boss-preset placement (the
# default preset's adds, mostly 0 in reach) while the kills a second are the packs' (kill_stats): no explosion reached
# the clear. Frozen Spite alone switched to the packs (R10 MAP3, near_kills). map_near / map_kill_rows give every such
# reader the packs instead: the kills a second whose dying monster has a living pack member beside it (near_kills: 1 -
# targets / pack size of them; the pack's spacing taken as within the blast, LOW-MEDIUM, the upper side), an average map
# monster's Life, and its explosion lands on that neighbour. The explosion's damage reaches the clear as the readers'
# added DPS (objective.clear_damage's LedgerAddedDPS), one neighbour a blast (the lower reading: an area blast can hit
# several). (checked: git grep adds_near / preset.kills in builder/search on parse-3: these readers and Frozen Spite.)
def map_near(build) -> tuple[tuple[float, float, str], float] | None:
    """(PARSE16, the note above) ((kills a second beside a living pack member, 1.0, how), an average map monster's Life)
    on a mapping build, the shape bosses.adds_near / bosses.add_life give; None otherwise (the boss's adds, unchanged)."""
    near = near_kills(build)
    if near is None:
        return None
    return (near[0], 1.0, near[2]), near[1]


def map_kill_rows(build) -> list | None:
    """(PARSE16, the note above) One bosses.Kills-shaped row for the map packs (what / wave / share / every / life /
    near / near_how), for the readers that walk a boss preset's kills (Zealous Inquisition, Penance); None when not
    mapping or no kills."""
    from types import SimpleNamespace

    got = map_near(build)
    if got is None or got[0][0] <= 0:
        return None
    (rate, _, how), life = got
    return [SimpleNamespace(what="map pack monsters (beside a living pack member)", wave=1, share=1.0,
                            every=1.0 / rate, life=life, near=[(0.0, 1.0)], near_how=how)]


def note(build) -> dict | None:
    """(the play guide's first row for a mapping request: what the numbers assume) None when not mapping."""
    from builder.search import bosses, recovery

    if not is_mapping_build(build):
        return None
    level = int(min(max(round(_num(build.boss_stats.get(recovery.MAPPING_KEY))), 1), recovery.MAPPING_MAX_LEVEL))
    kills = kill_stats(build)
    hit = sum(recovery.mapping_hits(level).values())
    name, row = juice(build.boss_stats.get(JUICE_KEY))
    floor = survive_hits(level, name)
    return {"label": "Mapping: map packs at your clear speed",
            "value": f"level {level}, {name} juice; {number(kills.get(bosses.KILLS_STAT)):.2f} kills/s",
            "basis": (f"{kills.get('_map_kills_how') or ''}. Juice: {row[4]} (LOW; the request's map_juice). "
                      f"Defences, the recovery and survive floors, Mind over Matter's drain, recovery and on-kill "
                      f"effects read these packs, not the pinnacle boss (THE USER, 12 Dec: 'Use the mapping profile'): "
                      f"the pack's ranged members ({RANGED_SHARE:.0%}) hit you from its first moment and the melee ones "
                      f"after {APPROACH_S:g} s (LOW), each every {MONSTER_HIT_EVERY:g} s for {hit * row[3]:,.0f} (every "
                      f"type in one hit, PoB's non-boss enemy at level {level}) until it dies; nothing hits you between "
                      f"packs, none dodged. The survive floor: {burst_count(name)} hits landing together, one a Rare's "
                      f"with its damage modifiers (x{RARE_HIT_MULT:.2f}), {floor.get('Fire', 0):,.0f} in one type "
                      f"(Chaos {floor.get('Chaos', 0):,.0f}). Faster clear means fewer hits taken and more kills. Not "
                      f"read: atlas passives, extra monster levels, map monsters' telegraphed attacks. Heavy Stuns: each "
                      f"monster its own bar from empty, stunned {MAP_HEAVY_STUN_S:g} s (the 1.0 monster files), never "
                      f"if it dies first. Dodge-roll effects (Mirror of Refraction, Volcanic Steps, Walking Calamity, "
                      f"the channel wind-up, Volcano, Visage, Corpsewade) keep the pinnacle's dodge pace: no figure for "
                      f"how often you roll through map packs (UNVERIFIED; asked). {SOURCE}."),
            "confidence": "LOW-MEDIUM"}


def number(value: object) -> float:
    return _num(value)


def kill_rate(stats: dict) -> tuple[float, str]:
    """(kills a second while mapping, how) from the build's own clear (clear_cycle), 0 without one."""
    if not active(stats):
        return 0.0, ""
    cycle = clear_cycle(stats)
    if cycle is None:
        return 0.0, "map packs: the build's clear wasn't read (no damage or level): 0"
    return cycle["kills"], (f"map packs (LOW-MEDIUM): {cycle['size']:.1f} monsters a pack ({cycle['juice']} juice), "
                            f"{cycle['life']:,.0f} Life each on average, {cycle['targets']:.1f} reached a use: a pack in "
                            f"{cycle['fight']:.2f} s + {cycle['travel']:.1f} s to the next = {cycle['kills']:.2f} kills/s "
                            f"(the build's own clear speed; {cycle['shares']['Rare']:.0%} of them Rare, LOW)")
