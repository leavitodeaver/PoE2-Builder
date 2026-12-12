"""Blade Plunge's Buried Blade explosions (R10 NEWD1; 1.0.0 line 56 "New Skill: Blade Plunge."). poe2db's 1.0 page (read
8 Dec 2026, provisional until the 11 Dec game files): "Plunge your blade into the ground, damaging nearby targets and
sending out multiple fissures that Trigger Buried Blade when they end. All Buried Blades explode after you finish
Channelling. Channelling for an additional attack time primes the Buried Blades, causing their explosions to deal more
damage in a larger area." Creates 3 fissures; maximum Channelling time 4 s; explosion 244% (the plunge 155%), radius
1.7 m; primed explosions 100% more, +0.6 m; Blades: Limit 10 active.

The model (the plunge's own hits are PoB's, as the main skill; this adds the explosions). ONE reading for hits and
Blades (AUDIT67 A67-16: the priming time was read two ways, a PoB plunge hit but no Blades, an OVERCOUNT of ~x1.33 on
the hits at 3 plunges): EVERY attack time of the channel is a plunge (PoB's hit, which it counts at every attack time)
that sends 3 fissures (Blades up to the limit 10); a Blade is primed once the channel goes on one more attack time after
it was made, so at release the Blades of all but the last plunge are primed (100% more), the last plunge's not:
- a channel of n attack times: min(10, 3 (n-1)) primed Blades and the rest of min(10, 3 n) unprimed; the play picks n for
  the most explosion damage per attack time within the 4 s maximum channel (3 plunges: 6 primed + 3 unprimed, 5 units of
  one unprimed explosion an attack time; the search's own choice of play, said in the play line; not a flat rate);
- explosions on the boss: where the fissures end relative to the boss is unpublished (THE USER's rule: shapes from
  visuals, never from stat names): the headline counts the aimed fissure's Blade only (1 of 3 a plunge, LOW, the lower
  reading); a row counts all three (fissures ending under a large boss);
- each explosion: the plunge's hit (PoB's AverageHit x hit chance) x 244 / 155 (two parts of one gem at the same level,
  taken to scale alike, LOW), x2 if primed.
Not counted, said: Charged Blades' lightning bolts (they need Lightning beams), Blood / Sand Stance pools and disks
(Stances aren't modelled), Galvanising Blades on these Blades (supports.py counts Buried Blade carriers on its own).
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

PLUNGE = "Blade Plunge"
FISSURES = 3
LIMIT = 10
MAX_CHANNEL_S = 4.0
EXPLOSION_PCT, PLUNGE_PCT = 244.0, 155.0
PRIMED_MORE = 2.0  # "Primed blade explosions deal 100% more damage"
AIMED_SHARE = 1.0 / FISSURES  # the headline: the aimed fissure's Blade on the boss (LOW); the row: all of them


def channel_units(n: int, limit: int = LIMIT) -> float:
    """Explosion damage of a channel of n plunges, in unprimed explosions: the Blades of all but the last plunge primed.
    `limit`: the Buried Blade Limit (10, + the build's '+N to Buried Blade Limit': r10_models10.blade_limit_bonus)."""
    made, primed = min(limit, FISSURES * n), min(limit, FISSURES * (n - 1))
    return PRIMED_MORE * primed + (made - primed)


def best_channel(speed: float, limit: int = LIMIT) -> tuple[int, float]:
    """(plunges a channel, unprimed-explosion units an attack time) for the most explosion damage per attack time, the
    channel (n plunges, each an attack time) within MAX_CHANNEL_S at `speed` attacks a second."""
    if speed <= 0:
        return 0, 0.0
    best = (0, 0.0)
    for n in range(1, limit + 1):
        if n / speed > MAX_CHANNEL_S:
            break
        per = channel_units(n, limit) / n
        if per > best[1] + 1e-9:
            best = (n, per)
    return best


def plunge_dps(uses: float, hit: float, share: float = AIMED_SHARE, limit: int = LIMIT) -> tuple[float, int, float]:
    """(added DPS, plunges a channel, explosion units an attack) for `uses` plunge attacks a second of hit `hit`."""
    n, per = best_channel(uses, limit)
    each = max(0.0, hit) * EXPLOSION_PCT / PLUNGE_PCT
    return uses * per * share * each, n, per


def plunge_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) for Blade Plunge as the main skill."""
    from builder.search import models

    if main is None or main.name != PLUNGE:
        return [], [], 0.0
    uses = models.number(models.at_main_share(stats).get("Speed"))
    hit = models.number(stats.get("AverageHit") or stats.get("MainHand.AverageHit"))
    hit *= min(models.number(stats.get("HitChance")) or 100.0, 100.0) / 100
    from builder.search import r10_models10  # (R10 MODEL10: 1.0's '+N to Buried Blade Limit')

    bonus = r10_models10.blade_limit_bonus(r10_models10.build_lines(build))
    limit = LIMIT + bonus
    dps, k, per = plunge_dps(uses, hit, limit=limit)
    every, _, _ = plunge_dps(uses, hit, 1.0, limit)
    note = {"label": f"Blade Plunge's Buried Blade explosions{ASTERISK}", "value": f"{dps:,.0f} DPS", "confidence": "LOW",
            "basis": (f"a channel of {k} plunge(s) (each attack time a plunge, PoB's hit, 3 fissures, Blades up to "
                      f"{limit}" + (f", {LIMIT} + {bonus} from the build's Buried Blade Limit lines, "
                                    f"{r10_models10.PREVIEW}" if bonus else "")
                      + f"); Blades made before the last attack time are primed (100% more): "
                      f"{min(limit, FISSURES * (k - 1))} primed + {min(limit, FISSURES * k) - min(limit, FISSURES * (k - 1))} "
                      f"unprimed, {per:.2f} unprimed-explosion units an attack at {uses:.2f} attacks a second. Each "
                      f"explosion {EXPLOSION_PCT:g}% against the plunge's {PLUNGE_PCT:g}%, from its hit {hit:,.0f}. On the "
                      f"boss: the aimed fissure's Blade only (1 of 3, LOW: where fissures end isn't published). Row: all 3 "
                      f"under the boss, {every:,.0f} DPS. Not counted: Charged Blades' bolts, Stance pools / disks "
                      f"(UNDERCOUNTs). poe2db 1.0, 8 Dec 2026, provisional{ASTERISK}"),
            "play": (f"Channel Blade Plunge for {k} plunge(s), then release next to the boss (all but the last "
                     f"plunge's Blades are primed){ASTERISK}")}
    from builder.preview.buried import plunge_combo_dps  # (R101-52 / -53: other makers' Blades, each exploded once)

    combo, combo_how = plunge_combo_dps(build, main, stats, hit)
    if combo > 0:
        note["value"] = f"{dps + combo:,.0f} DPS"
        note["basis"] = note["basis"].replace(ASTERISK, "", 1).rstrip() + (
            f"; plus {combo:,.0f} DPS from the build's other Buried Blades: {combo_how} (RESEARCH101 R101-52 / -53, "
            f"MEDIUM-LOW){ASTERISK}")
    return [], [note], dps + combo
