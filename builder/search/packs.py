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

MAP_PACKS = os.environ.get("POE2_MAP_PACKS", "1") != "0"
PACK_MONSTERS = 5.0  # (MEDIUM) median expected monsters a pack, 1.0 MonsterPacks (the note above)
MONSTER_HIT_EVERY = 1.44  # (MEDIUM) s between one monster's hits: 1.0 MonsterVarieties.AttackSpeed, weighted (the note)
MONSTER_LIFE_MULT = 1.20  # (MEDIUM) pack members' MonsterVarieties.LifeMultiplier, weighted (120.4%; map packs 123.3%)
RARITY_LIFE = {"Normal": 1.0, "Magic": 2.48, "Rare": 8.0}  # (HIGH) 1.0 Mods MonsterMagic2 / MonsterRare2 (148 / 700)
RARITY_SHARES = {"Normal": 5 / 8, "Magic": 2 / 8, "Rare": 1 / 8}  # (LOW) the PLAIN map's mix: the clear score's own
APPLIED = "_map_packs"  # stats key: the pack reading (a dict) once with_map_packs has rewritten the hit fields
PINNACLE_SKILL_TIME = "_pinnacle_enemySkillTime"  # stats key: PoB's own enemySkillTime before the rewrite (the row)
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


def _num(value: object) -> float:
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


def clear_cycle(stats: dict) -> dict | None:
    """The build's map clear, from its own damage and reach (the note above): {"fight": s a pack's fight lasts,
    "travel": s to the next pack, "targets", "size", "on_you": monsters hitting you on average during the fight (the
    ranged share from the start, the melee ones after APPROACH_S), "kills": kills a second, "life": an average monster's
    Life, "damage", "shares", "juice"}; None without the level, the tables or any damage."""
    from builder.search import objective, recovery

    level = _num((stats or {}).get(recovery.MAPPING_KEY))
    life = monster_life(level, stats) if level > 0 else 0.0
    damage = objective.main_dps(stats)
    if life <= 0 or damage <= 0:
        return None
    shares, size, density = mix(stats)
    parts = objective.clear_estimate(stats, damage)
    targets = min(max(_num(parts["targets"]), 1.0), size)
    speed = _num(parts["uses_per_second"]) or 1.0
    movement = max(_num(parts["movement_speed"]) or 1.0, 0.1)
    fight = size / targets * (life / damage + 1.0 / speed)
    travel = objective.TRAVEL_SECONDS / movement / density  # (more packs on the same ground: less walking, LOW)
    seconds = RANGED_SHARE * exposure(size, targets, fight, 0.0) + (1 - RANGED_SHARE) * exposure(size, targets, fight,
                                                                                                 APPROACH_S)
    return {"fight": fight, "travel": travel, "targets": targets, "size": size, "on_you": seconds / fight,
            "kills": size / (fight + travel), "life": life, "damage": damage, "shares": shares,
            "juice": juice(stats.get(JUICE_KEY))[0]}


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
    cycle = clear_cycle(stats)
    dmg = juice(stats.get(JUICE_KEY))[1][3]  # (the juice's monster damage)
    hits = {k: v * dmg for k, v in recovery.mapping_hits(_num(stats.get(recovery.MAPPING_KEY))).items()}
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
        stats = {**build.call("stats", fields=[*fields, "EffectiveMovementSpeedMod"]), **build.boss_stats}
    except Exception:  # (a test double without a bridge: the boss preset's, said)
        return {**base, "_map_kills_how": "map packs: the build's stats couldn't be read (the boss preset's kills)"}
    rate, how = kill_rate(stats)
    cycle = clear_cycle(stats)
    out = {bosses.KILLS_STAT: rate, bosses.CULLS_STAT: rate, bosses.ADD_LIFE_STAT: cycle["life"] if cycle else 0.0,
           "_map_kills_how": how}
    try:
        setattr(build, KILLS_CACHE, out)
    except Exception:
        pass
    return {**base, **out}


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
                      f"read: atlas passives, extra monster levels, map monsters' telegraphed attacks. {SOURCE}."),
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
