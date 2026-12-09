"""Blade Plunge's Buried Blade explosions (R10 NEWD1; 1.0.0 line 56 "New Skill: Blade Plunge."). poe2db's 1.0 page (read
8 Dec 2026, provisional until the 11 Dec game files): "Plunge your blade into the ground, damaging nearby targets and
sending out multiple fissures that Trigger Buried Blade when they end. All Buried Blades explode after you finish
Channelling. Channelling for an additional attack time primes the Buried Blades, causing their explosions to deal more
damage in a larger area." Creates 3 fissures; maximum Channelling time 4 s; explosion 244% (the plunge 155%), radius
1.7 m; primed explosions 100% more, +0.6 m; Blades: Limit 10 active.

The model (the plunge's own hits are PoB's, as the main skill; this adds the explosions):
- a channel of k plunges (k attacks at the plunge's own speed) makes min(LIMIT, 3 k) Blades; one more attack time primes
  them (100% more); release: they all explode. The play picks k for the most explosions per attack time, within the
  4 s maximum channel (the search's own choice of play, said in the play line; not a flat rate);
- explosions on the boss: where the fissures end relative to the boss is unpublished (THE USER's rule: shapes from
  visuals, never from stat names): the headline counts the aimed fissure's Blade only (1 of 3 a plunge, LOW, the lower
  reading); a row counts all three (fissures ending under a large boss);
- each explosion: the plunge's hit (PoB's AverageHit x hit chance) x 244 / 155 (two parts of one gem at the same level,
  taken to scale alike, LOW) x 2 primed.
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


def best_channel(speed: float) -> tuple[int, float]:
    """(plunges a channel, Blades a plunge-or-prime attack) that give the most Blades per attack time, the channel
    (k plunges + 1 priming attack) within MAX_CHANNEL_S at `speed` attacks a second."""
    if speed <= 0:
        return 0, 0.0
    best = (0, 0.0)
    for k in range(1, LIMIT + 1):
        if (k + 1) / speed > MAX_CHANNEL_S:
            break
        per = min(LIMIT, FISSURES * k) / (k + 1)
        if per > best[1] + 1e-9:
            best = (k, per)
    return best


def plunge_dps(uses: float, hit: float, share: float = AIMED_SHARE) -> tuple[float, int, float]:
    """(added DPS, plunges a channel, Blades an attack) for `uses` plunge attacks a second of hit `hit`."""
    k, per = best_channel(uses)
    each = max(0.0, hit) * EXPLOSION_PCT / PLUNGE_PCT * PRIMED_MORE
    return uses * per * share * each, k, per


def plunge_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) for Blade Plunge as the main skill."""
    from builder.search import models

    if main is None or main.name != PLUNGE:
        return [], [], 0.0
    uses = models.number(models.at_main_share(stats).get("Speed"))
    hit = models.number(stats.get("AverageHit") or stats.get("MainHand.AverageHit"))
    hit *= min(models.number(stats.get("HitChance")) or 100.0, 100.0) / 100
    dps, k, per = plunge_dps(uses, hit)
    every, _, _ = plunge_dps(uses, hit, 1.0)
    note = {"label": f"Blade Plunge's Buried Blade explosions{ASTERISK}", "value": f"{dps:,.0f} DPS", "confidence": "LOW",
            "basis": (f"a channel of {k} plunge(s) makes {min(LIMIT, FISSURES * k)} Blades (3 fissures each, limit "
                      f"{LIMIT}); one more attack time primes them (100% more); release: all explode, {per:.2f} Blades "
                      f"an attack at {uses:.2f} attacks a second. Each explosion {EXPLOSION_PCT:g}% against the plunge's "
                      f"{PLUNGE_PCT:g}% x2 primed, from its hit {hit:,.0f}. On the boss: the aimed fissure's Blade only "
                      f"(1 of 3, LOW: where fissures end isn't published). Row: all 3 under the boss, {every:,.0f} DPS. "
                      f"Not counted: Charged Blades' bolts, Stance pools / disks (UNDERCOUNTs). poe2db 1.0, 8 Dec 2026, "
                      f"provisional{ASTERISK}"),
            "play": (f"Channel Blade Plunge for {k} plunge(s) and one more attack time to prime the Blades, then "
                     f"release next to the boss{ASTERISK}")}
    return [], [note], dps
