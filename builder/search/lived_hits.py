"""(MISSING13, U272; AUDIT113's A67-686, an OVERCOUNT; the manager's ruling of 26 Dec 14:00 under CLAUDE.md's "No flat rates where the
build decides the rate") How many of the boss's attacks the build can stand in.

What a hit on you gives (Deadly Resolve's slashes, Rage and charges when hit, Barrier Invocation's Energy, Blocks, charms, "Hit
Recently") was counted at every attack of the boss, whatever the build can take: 0.467 landed hits a second on a build with 3,021 Life
that recovers 42 a second and loses about 2,012 a hit. Over its 155 s fight it lives through about 0.03 a second; the player walks out
of the rest, and those give nothing.

THE RULE. The build stands in the most attacks a second, u, at which its net loss over the fight stays within what it can lose:
    (the boss's damage at u - all recovery at u) x the fight's seconds  <=  the pool.
- The boss's damage and the recovery are objective.boss_recovery's, asked at u attacks a second: every recovery source the build has
  counts there once (regeneration, leech, on hit, on kill, Remnants, charms, flasks, Recoup, on Block, both Recharges, Mana up to what
  Mind over Matter takes: THE USER, 12 Nov, "regen is not the only source of recovery"), and fewer hits taken mean less Recoup and more
  Recharge. Runic Ward's income (build.ward_sustain, or PoB's regeneration) and Darkness, which comes back after 5 s, are added here.
- The pool is PoB's own {Type}TotalHitPool, weighed by the damage each type deals: Life, Energy Shield less what bypasses it, Mana
  under Mind over Matter, Runic Ward, Guard; with Darkness, less what Cat O' Nine Tails' cap, a Dark Pact on your own Life or your
  Ward-cost skills keep empty (models.pool_missing). It is lost once a fight.
- The fight's length: the boss's Life and Energy Shield / the build's own DPS (objective.dps), so it moves with the build.
- One attack that costs the whole pool: 0, the build can take none.
- A build whose recovery pays for every hit (the recovery floor at 100%) is not capped: no field, no change.

WHERE IT ACTS. bosses.benefit_skill_time is the one pace every "when hit" gain reads: it is no faster than one attack each 1 / u s.
boss_hits.hit_recently_share and Adaptive Skin's share read the same. The boss's full pace stays (benefit_skill_time's `stand` False):
- where a hit is a harm: Tailwind, Wind Dancer's and Arctic Armour's stages lost when hit, the Energy Shield hits take from Eldritch
  Empowerment, and every defence reader (damage taken, Recharge resets), which ask what happens if you do stand there;
- where the attack costs you nothing: a raised shield, Parry, Runic Reprieve, the dodge rolls away from it, and the boss's attacks on
  something else (a Frozen Locus crystal, a Shield Wall).
The number travels as the field below beside PoB's enemySkillTime in every reading of the build
(Build.call "stats", Build.added_stats), a pass behind, as the build's other worked-out values.

Caveats checked: a gain that heals (Ghost Dance's, Recoup's) lowers the loss it is paid from, one pass later; each pass is a step
toward one point while a hit costs more than it gives back, and above that the build isn't capped. The gain raises the DPS, which
shortens the fight and spreads the pool over fewer seconds: a small rise of u, bounded by the boss's own pace. u is kept to three
digits, so a pass that moves nothing changes nothing. A mapping request has no one fight and heals between packs: not capped (LOW, its
"when hit" gains keep the packs' pace). LOW: the attacks taken at their average size, all types alike (a player can choose the weaker
ones: more hits than counted); Mana taken as full when Mind over Matter needs it (fewer)."""
from __future__ import annotations

from typing import Any

FIELD = "LivedBossUses"  # the boss's attacks a second the build can stand in; no field: all of them
ENTRY = "lived-hits"  # (request.forbid_ledger_entries: every attack counts, as before)
OFF = "lived_hits_off"  # (the finish's reading "if you live through every hit": Build attribute)
NEVER = 1e6  # (seconds: the pace of a build that can take no hit, about none a fight; finite, so no reader divides by infinity)
DARKNESS_SECONDS = 5.0  # (poe2db Embrace_the_Darkness: the reservation of Darkness lasts 5 s, 1.0's Nightguard too; models.night_pool)
STEPS = 24  # (at most; it takes about 5 on the way to three digits: most_uses)
CLOSE = 1e-4  # (two guesses this near each other, relative: the pace has its three digits)


def _number(value: Any) -> float:
    from builder.search.objective import number

    return number(value)


def pool(stats: dict) -> float:
    """What the build can lose in a fight without dying (the note above)."""
    from builder.search import models, objective

    taken, _, _ = objective.boss_taken(stats)
    total = sum(taken.values())
    plain = _number(stats.get("Life")) + _number(stats.get("EnergyShield"))
    if total <= 0:
        return plain
    extra = models.night_pool(stats) - models.pool_missing(stats, models.LIFE_SPENT)  # (U616: 1.0's Nightguard)
    return sum(value * max((_number(stats.get(f"{kind}TotalHitPool")) or plain) + extra
                           - models.mana_missing(stats, kind, models.MANA_SPENT), 0.0) for kind, value in taken.items()) / total  # (U425)


def loss(stats: dict, uses: float, ward: float = 0.0) -> float:
    """What the build loses a second, net of every recovery, standing in `uses` of the boss's attacks a second."""
    from builder.search import models, objective

    scored = 1 / (_number(stats.get("enemySkillTime")) or 0.7)
    read = {**stats, "enemySkillTime": 1 / max(uses, 1e-9)}
    if _number(stats.get(objective.BOSS_IGNITE_PER_SECOND)) > 0:  # (its Ignites come from the same hits)
        read[objective.BOSS_IGNITE_PER_SECOND] = _number(stats[objective.BOSS_IGNITE_PER_SECOND]) * min(uses / scored, 1.0)
    got = objective.boss_recovery(read, rows=False)
    darkness = min(models.night_pool(stats) / DARKNESS_SECONDS, sum(objective.boss_taken(read)[0].values()))
    return got["incoming"] - got["recovery"] - max(ward, 0.0) - max(darkness, 0.0)


def most_uses(stats: dict, seconds: float, ward: float = 0.0) -> float | None:
    """The most of the boss's attacks a second the build lives through over a fight of `seconds` (0 or less: no end to it, so what
    it recovers alone); None: all of them. Ends at every input: STEPS at most.

    The loss is close to a straight line in the pace (each hit costs the same; Recharge, Recoup and the caps bend it), so each guess is
    where the line between the two ends crosses what it can spare (the end that stays put counts half, Illinois), with a halving
    every fourth step for a bent or broken line. 18 halvings asked every recovery source 20 times a pass: 0.08 s of processor time on
    top of a pass's 0.22 s (real PoB, POE2T39408)."""
    from builder.search import objective

    taken, hits, _ = objective.boss_taken(stats)
    if sum(taken.values()) <= 0 or hits <= 0:
        return None
    full, held = 1 / (_number(stats.get("enemySkillTime")) or 0.7), pool(stats)
    if held <= 0:
        return 0.0
    if sum(taken.values()) / hits >= held:
        return 0.0
    spare = held / seconds if seconds > 0 else 0.0
    # (what the build loses with no boss at all, its own damage on itself, is for the sustain rows: here it only uses up recovery)
    idle = loss(stats, 0.0, ward)
    spare += max(idle, 0.0)
    over = loss(stats, full, ward) - spare
    if over <= 0:
        return None
    low, under, high, last, side = 0.0, idle - spare, full, None, 0
    for step in range(1, STEPS + 1):
        at = (low + high) / 2 if step % 4 == 0 else (low * over - high * under) / (over - under)
        if last is not None and abs(at - last) <= CLOSE * at or high - low <= CLOSE * high:
            break
        last, value = at, loss(stats, at, ward) - spare
        if value <= 0:
            low, under, over, side = at, value, over / 2 if side < 0 else over, -1
        else:
            high, over, under, side = at, value, under / 2 if side > 0 else under, 1
    return float(f"{at:.3g}")


def ward_income(build: Any) -> float:
    """Runic Ward a second after what the build spends of it: its ward ledger's income, else PoB's regeneration."""
    held = getattr(build, "ward_sustain", None) or {}
    if "WardRecoveryPerSecond" in held:
        from builder.search import recovery

        if recovery.ward_emptied(1.0, held):  # (U412: Wardbound Minions spend what is left as well)
            return 0.0
        spent = sum(_number(v[1]) * _number(v[2]) for k, v in held.items()
                    if not k.startswith("_") and isinstance(v, (tuple, list)) and len(v) == 3)
        return max(_number(held["WardRecoveryPerSecond"]) - spent, 0.0)
    return _number(build.call("stats", fields=["WardRegenRecovery"]).get("WardRegenRecovery"))


def fight(build: Any, stats: dict) -> tuple[float, str]:
    """(the fight's seconds, the boss's name): its pool / the build's own DPS; 0 with no DPS."""
    from builder.search import bosses, conditions

    name = bosses.of({"_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT}).name
    dps = float(build.objective.dps(stats))
    return (conditions.boss_pool(name) / dps if dps > 0 else 0.0), name


def read(build: Any, stats: dict) -> dict | None:
    """{uses, of, seconds, pool, loss, ward} for the build as PoB holds it (`stats`: its prepared stats), or None: every attack counts."""
    from builder.search import packs

    request = getattr(getattr(build, "ctx", None), "request", None)
    if (not stats or getattr(build, OFF, False) or packs.is_mapping_build(build)
            or ENTRY in (getattr(request, "forbid_ledger_entries", None) or ())):
        return None
    stats = {k: v for k, v in stats.items() if k != FIELD}
    if _number(stats.get("enemySkillTime")) <= 0:
        return None
    seconds, _ = fight(build, stats)
    ward = ward_income(build)
    uses = most_uses(stats, seconds, ward)
    if uses is None:
        return None
    from builder.search import objective

    taken, hits, _ = objective.boss_taken(stats)
    return {"uses": uses, "of": 1 / _number(stats["enemySkillTime"]), "seconds": seconds, "pool": pool(stats), "ward": ward,
            "hit": sum(taken.values()) / hits, "land": hits * _number(stats["enemySkillTime"])}


def capped(every: float, stats: dict | None) -> float:
    """`every`, the boss's gain pace, no faster than the build can stand in (NEVER: it can stand in none)."""
    uses = (stats or {}).get(FIELD)
    if uses is None:
        return every
    return max(every, 1 / float(uses) if float(uses) > 0 else NEVER)


def recently(chance: float, seconds: float, every: float) -> float:
    """The share of the fight with at least one of the boss's attacks, each doing it at `chance`, in the past `seconds`, one attack
    each `every` s: 1 - (1 - chance)^(seconds / every) while one falls in every window; fewer than that (the attacks a frail build
    stands in), the share of the time a window holds one x its chance (the power read 100% there at a chance of 1)."""
    if every <= 0:
        return 0.0
    times = seconds / every
    return chance * times if times < 1 else 1 - (1 - chance) ** times


def note(row: dict, dps: float, without: float) -> dict:
    """The finished build's row: what is counted, and the DPS if you live through every hit."""
    landed = row["uses"] * row["land"]
    fits = f"{landed * row['seconds']:.0f} hits over the {row['seconds']:.0f} s fight" if row["seconds"] > 0 else "what it recovers from alone"
    return {"label": "Gains when the boss hits you: only the hits you live through*", "value": f"{landed:.3g} a second",
            "entry": ENTRY, "confidence": "MEDIUM (the hits at their average size: LOW)",
            "basis": (f"you can lose {row['pool']:,.0f} (Life, Energy Shield, Runic Ward, what Mind over Matter takes from Mana) and "
                      f"everything you recover, and a hit costs about {row['hit']:,.0f}: {fits}. The rest you have to walk out of, and "
                      f"they give nothing. If you live through every hit: {without:,.0f} DPS instead of {dps:,.0f}"),
            "play": (f"Take about {landed * 60:.2g} hits a minute from the boss and avoid the rest. More recovery, Life or mitigation "
                     f"lets you take more, up to {without:,.0f} DPS if you live through every hit")}
