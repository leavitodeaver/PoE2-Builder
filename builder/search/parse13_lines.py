"""PARSE13: 1.0 item lines PoB 1.0 can't read (the parse lane, after PARSE12), pure parts.

Siegebreaker (Ornate Belt, 1.0; "Grants Skill: Level (1-20) Bunkerbuster" and "-1.5 seconds to Minion Revival timer when
you cast Bunkerbuster", mod UniqueMinionResummonTimeBunkerbuster1, stat minion_resummon_time_ms_removed_on_bunkerbuster_use
(game 27434897 Stats; PoB overlay ModItemExclusive 6361: one carrier there; poe2db not checked, UNVERIFIED second source).
PoB 1.0 has no reader for the stat and nothing of ours read it (checked: git grep of the open tips for "Bunkerbuster",
"Siegebreaker", "Revival timer" over builder / engine, 17 Dec).

Bunkerbuster (PoB overlay Skills/other.lua BunkerbusterPlayer; the game's text there): "Target a location to send the
closest reviving Minion moving towards it ... then consume that minion to create a powerful explosion". Cooldown 4 s, 3
stored uses, 0.5 s cast; the gem is Tier 0, so not a drop (checked: Gems.lua; the one granting mod found is
UniqueGrantsSkillBunkerbuster1, Mods.json ids holding "Bunker"; poe2db not checked, UNVERIFIED). So each cast consumes one of your Reviving minions: a minion
death that models.minion_deaths didn't count (an OVERCOUNT of the minions' uptime for a build that casts it), now one
of its sources at the build's own Bunkerbuster casts a second (the player-time ledger's presses x its useRates speed, as
the side Minion Pacts are read; the main skill's own Speed when it is the main skill; 0 when not cast).
The line: each cast takes 1.5 s off the revival timer. Read as every minion then waiting to revive (the stat's id says
"minion resummon time removed on use", no single target named: MEDIUM-LOW, UNVERIFIED; the row: only the minion it
consumes, whose own timer starts after the cast, so the cut would reach it only from later casts). With c casts a second
and a cut of k s a cast, a waiting minion's timer runs down at 1 + k c seconds a second, so its wait R becomes
R / (1 + k c) (casts taken as spread evenly over the wait; never below 0).
"""
from __future__ import annotations

import re

BUNKERBUSTER = "Bunkerbuster"
SIEGEBREAKER_CUT = re.compile(r"^-(\d+(?:\.\d+)?) seconds? to Minion Revival timer when you cast Bunkerbuster$", re.I)
BUNKER_STAT = "_bunker_casts"  # stats key: (casts a second, seconds cut a cast, how) (Assumptions.bunker_casts)


def revival_cut(texts: list[str]) -> float:
    """Seconds taken off the Minion Revival timer per Bunkerbuster cast, summed over the build's lines (0 without)."""
    return sum(float(m.group(1)) for t in texts if (m := SIEGEBREAKER_CUT.match(str(t).strip())))


def cut_revive(revive: float, casts: float, cut: float) -> tuple[float, str]:
    """(a waiting minion's revival time with the cut, how): revive / (1 + cut x casts); unchanged without casts or cut."""
    if revive <= 0 or casts <= 0 or cut <= 0:
        return revive, ""
    seconds = revive / (1 + cut * casts)
    return seconds, (f"; Siegebreaker's -{cut:g} s to the Minion Revival timer a Bunkerbuster cast ({casts:.2f} casts/s): "
                     f"{revive:.3g} s -> {seconds:.3g} s (every waiting minion's timer read as cut: MEDIUM-LOW; the row, "
                     f"only the consumed one: {revive:.3g} s)")


# Solerai's "Targets Blinded by you cannot inflict Damaging Ailments" (boss_hits.BLIND_KEPT's note)
SOLERAI_BLIND = re.compile(r"^Targets Blinded by you cannot inflict Damaging Ailments$", re.I)


# The Watcher in the Dark (Rotwood Oar, 1.0; offered from builder/preview/uniques.json: PoB 1.0's Uniques don't hold it):
# "Minions explode on death, dealing (8-12)% of their maximum life as Physical Damage to enemies within 2 metres" (mod
# UniqueMinionsExplodeAsPercentPhysicalOnDeath1, overlay ModItemExclusive 5321: one carrier there; poe2db not checked,
# UNVERIFIED second source). PoB 1.0 doesn't read it and nothing of ours did (checked: git grep of HEAD + the 8 open tips
# for "explode on death"; the preview card names it not modelled). Read as Bone Offering's explosion is
# (models.bone_offering_explosion_model): each of your Reviving minions' deaths a second (models.minion_deaths: the build's
# own sources, 0 without one) shared over the minion copies by count (LOW: the boss kills melee ones more), each death
# dealing N% of that minion's maximum Life (PoB's minionLife) as one Physical hit, through the boss's Armour
# (A / (A + 10 x hit)) and Physical reduction, unscaled by your minion modifiers (the lower reading, as Explosive Demise's
# Life part); only a minion standing within the 2 m (a melee one at the boss; a ranged one by its attack range: x0 past
# 2 m, the boss's own radius not added, the lower reading). Not counted: temporary minions expiring, minions outside
# minion_boss_kill_rates' copies (Raise Zombie, own-count minions): each an UNDERCOUNT, said.
WATCHER = re.compile(r"^Minions explode on death, dealing (?:(\d+(?:\.\d+)?)|\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\))% of their "
                     r"maximum life as Physical Damage to enemies within (\d+(?:\.\d+)?) metres$", re.I)
WATCHER_INPUT = "MinionDeathExplosion"


def watcher_line(texts: list[str]) -> tuple[float, float] | None:
    """(% of maximum Life, radius m) summed over the build's Watcher lines (a range read at its middle), or None."""
    pct, radius = 0.0, 0.0
    for t in texts:
        if m := WATCHER.match(str(t).strip()):
            pct += float(m.group(1)) if m.group(1) else (float(m.group(2)) + float(m.group(3))) / 2
            radius = max(radius, float(m.group(4)))
    return (pct, radius) if pct > 0 else None


def watcher_explosion(line: tuple[float, float], deaths: float, deaths_how: str, reviving: float, places: list[dict],
                      armour: float, phys_reduction: float) -> tuple[float, list[dict]]:
    """(added DPS, notes) for the minions' death explosions (see above). `deaths`: Reviving minions Killed a second over
    `reviving` minions; `places`: {"name", "count", "life", "melee", "range" (m)} a copy (minion_boss_kill_rates')."""
    pct, radius = line
    resist = 1 - min(max(phys_reduction, 0.0), 100.0) / 100
    total, parts = 0.0, []
    for row in places:
        count, life = max(float(row.get("count") or 0.0), 0.0), max(float(row.get("life") or 0.0), 0.0)
        if count <= 0 or life <= 0 or reviving <= 0:
            continue
        rate = deaths * count / reviving
        hit = pct / 100 * life
        cut = armour / (armour + 10 * hit) if armour > 0 and hit > 0 else 0.0
        taken = hit * (1 - cut) * resist
        reach = 1.0 if row.get("melee") or float(row.get("range") or 0.0) <= radius else 0.0
        dps = rate * taken * reach
        total += dps
        parts.append(f"{row.get('name')}: {rate:.3f} deaths/s x {pct:g}% of {life:,.0f} Life = {hit:,.0f} Physical "
                     f"({taken:,.0f} after the boss's Armour {armour:,.0f}"
                     + (f" and {phys_reduction:g}% Physical reduction" if phys_reduction else "") + ")"
                     + ("" if reach else f", x0: it stands {float(row.get('range') or 0.0):.1f} m off, beyond the "
                        f"{radius:g} m") + f" = {dps:,.1f}")
    if deaths <= 0:
        basis = f"no minion of yours dies: 0 ({deaths_how})"
    elif not parts:
        basis = "no placed Reviving minion with a Life read: 0 (an UNDERCOUNT if one dies)"
    else:
        basis = ("each Reviving minion's death explodes (the deaths shared over your minions by count, LOW): "
                 + "; ".join(parts) + f". Deaths: {deaths_how}. Unscaled by your minion modifiers (the lower reading); "
                 "temporary minions expiring not counted (an UNDERCOUNT)")
    return total, [{"label": "Minions explode on death (The Watcher in the Dark; added to the boss DPS)*",
                    "value": f"+{total:,.1f} DPS", "confidence": "MEDIUM-LOW", "basis": basis,
                    "play": ("Your minions' deaths feed the explosion: the build's own death sources "
                             f"(without them: none) at +{total:,.1f} DPS" if total > 0 else "")}]
