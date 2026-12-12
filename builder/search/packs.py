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
  eight): RARITY_SHARES, LOW, for THE USER.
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
- KILLS (for on-kill effects): PACK_MONSTERS per cycle; RARITY_SHARES of them Magic / Rare.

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
RARITY_SHARES = {"Normal": 5 / 8, "Magic": 2 / 8, "Rare": 1 / 8}  # (LOW, for THE USER) the clear score's own mix
APPLIED = "_map_packs"  # stats key: the pack reading (a dict) once with_map_packs has rewritten the hit fields
PINNACLE_SKILL_TIME = "_pinnacle_enemySkillTime"  # stats key: PoB's own enemySkillTime before the rewrite (the row)
SOURCE = "1.0 export snapshot-27340507 (MonsterPacks, MonsterVarieties, Mods MonsterMagic / MonsterRare)"


def _num(value: object) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


def active(stats: dict) -> bool:
    """Whether `stats` are a mapping request's (recovery.MAPPING_KEY set) with the pack model on."""
    from builder.search import recovery

    return MAP_PACKS and recovery.MOM_MAPPING_PROFILE and _num((stats or {}).get(recovery.MAPPING_KEY)) > 0


@functools.lru_cache(maxsize=4)
def _life_table(path: str) -> tuple[float, ...]:
    text = Path(path).read_text(encoding="utf-8")
    m = re.search(r"data\.monsterLifeTable\s*=\s*\{([^}]*)\}", text)
    return tuple(float(v) for v in m.group(1).split(",") if v.strip()) if m else ()


def monster_life(level: float) -> float:
    """An average map monster's Life at `level` (the rarity mix in it; the note above); 0 without PoB's table."""
    from builder.pob import data10
    from builder.search import recovery

    table = _life_table(str(data10.pob_data_file("Misc.lua")))
    if not table:
        return 0.0
    lv = int(min(max(round(level), 1), recovery.MAPPING_MAX_LEVEL, len(table)))
    mix = sum(RARITY_SHARES[r] * RARITY_LIFE[r] for r in RARITY_SHARES)
    return table[lv - 1] * MONSTER_LIFE_MULT * mix


def survive_hits(level: float) -> dict[str, float]:
    """{type: one map monster's biggest ordinary hit of that type} for the survive floor (one monster's whole hit in
    that type: PoB's non-boss enemy's total, recovery.mapping_hits summed, Chaos at PoB's 1 / 2.5; a Rare's hit is a
    Normal one's, monster_rarity_damage_+%_final 0; MEDIUM-LOW: a Rare's own damage modifiers aren't read)."""
    from builder.search import recovery

    hits = recovery.mapping_hits(level)
    if not hits:
        return {}
    whole = sum(v for t, v in hits.items() if t != "Chaos")
    return {t: (whole / 2.5 if t == "Chaos" else whole) for t in hits}


def clear_cycle(stats: dict) -> dict | None:
    """The build's map clear, from its own damage and reach (the note above): {"fight": s a pack's fight lasts,
    "travel": s to the next pack, "targets", "on_you": monsters on you on average during the fight, "kills": kills a
    second, "life": an average monster's Life, "damage"}; None without the level, the tables or any damage."""
    from builder.search import objective, recovery

    level = _num((stats or {}).get(recovery.MAPPING_KEY))
    life = monster_life(level) if level > 0 else 0.0
    damage = objective.main_dps(stats)
    if life <= 0 or damage <= 0:
        return None
    parts = objective.clear_estimate(stats, damage)
    targets = min(max(_num(parts["targets"]), 1.0), PACK_MONSTERS)
    speed = _num(parts["uses_per_second"]) or 1.0
    movement = max(_num(parts["movement_speed"]) or 1.0, 0.1)
    fight = PACK_MONSTERS / targets * (life / damage + 1.0 / speed)
    travel = objective.TRAVEL_SECONDS / movement
    return {"fight": fight, "travel": travel, "targets": targets, "on_you": (PACK_MONSTERS + targets) / 2,
            "kills": PACK_MONSTERS / (fight + travel), "life": life, "damage": damage}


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
    hits = recovery.mapping_hits(_num(stats.get(recovery.MAPPING_KEY)))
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
    return (f"map packs (LOW-MEDIUM): level-{reading['level']} packs of {PACK_MONSTERS:g} (1.0 MonsterPacks' median), "
            f"{RARITY_SHARES['Magic']:.0%} Magic / {RARITY_SHARES['Rare']:.1%} Rare (LOW, the clear score's mix), "
            f"{reading['life']:,.0f} Life a monster on average; you reach {reading['targets']:.1f} a use, so a pack dies "
            f"in {reading['fight']:.2f} s and the next is {reading['travel']:.1f} s away: {reading['kills']:.2f} kills/s; "
            f"{reading['on_you']:.1f} monsters on you on average while a pack lives, each hitting every "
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
    return {"label": "Mapping: map packs at your clear speed",
            "value": f"level {level}; {number(kills.get(bosses.KILLS_STAT)):.2f} kills/s",
            "basis": (f"{kills.get('_map_kills_how') or ''}. Defences, the recovery and survive floors, Mind over "
                      f"Matter's drain, recovery and on-kill effects read these packs, not the pinnacle boss (THE USER, "
                      f"12 Dec: 'Use the mapping profile'): the monsters of the pack you're fighting that are still "
                      f"alive ({PACK_MONSTERS:g} at first, (pack + reached a use) / 2 on average) each hit you every "
                      f"{MONSTER_HIT_EVERY:g} s for {hit:,.0f} (every type in one hit, PoB's non-boss enemy at level "
                      f"{level}), nothing hits you between packs, none dodged; the survive floor is one map monster's "
                      f"whole hit in each type ({sum(v for t, v in recovery.mapping_hits(level).items() if t != 'Chaos'):,.0f}"
                      f"). Faster clear means fewer hits taken and more kills. Not read: map / Waystone / tablet / "
                      f"atlas lines (pack size, rarity, monster damage, extra levels), Rare monsters' own modifiers, "
                      f"red-flash-style telegraphs of map monsters. {SOURCE}."),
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
    return cycle["kills"], (f"map packs (LOW-MEDIUM): {PACK_MONSTERS:g} monsters a pack (1.0 MonsterPacks' median), "
                            f"{cycle['life']:,.0f} Life each on average, {cycle['targets']:.1f} reached a use: a pack in "
                            f"{cycle['fight']:.2f} s + {cycle['travel']:.1f} s to the next = {cycle['kills']:.2f} kills/s "
                            f"(the build's own clear speed; {RARITY_SHARES['Rare']:.1%} of them Rare, LOW)")
