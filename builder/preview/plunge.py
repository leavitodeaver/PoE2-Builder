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
  the most explosion damage per attack time within the 4 s maximum channel (3 plunges: 6 primed + 3 unprimed, 6 units of
  one unprimed explosion an attack time at 1.0's x2.5 primed; the search's own choice of play, said in the play line; not a flat rate);
- explosions on the boss: where the fissures end relative to the boss is unpublished (THE USER's rule: shapes from
  visuals, never from stat names): the headline counts the aimed fissure's Blade only (1 of 3 a plunge, LOW, the lower
  reading); a row counts all three (fissures ending under a large boss);
- each explosion: the plunge's hit (PoB's AverageHit x hit chance) x the 1.0 Explosion set's damage over the plunge's at
  the gem's level (explosion_ratio: x1.18 at 13, x1.28 at 20; MECHR7, was poe2db's provisional 244 / 155), x2.5 if primed.
Charged Blades' 60% conversion and lightning bolts: missing10.charged_plunge. Not counted, said: Blood / Sand Stance pools and disks
(Stances aren't modelled), Galvanising Blades on these Blades (supports.py counts Buried Blade carriers on its own).
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

PLUNGE = "Blade Plunge"
FISSURES = 3
LIMIT = 10  # (1.0.0's; blade_limit() reads the newest export's)
MAX_CHANNEL_S = 4.0
EXPLOSION_PCT, PLUNGE_PCT = 244.0, 155.0  # (poe2db 8 Dec, provisional; superseded by the 1.0 tables below)
# (MECHR7, an OVERCOUNT of ~3% at gem level 20 and ~11% at 13: 244 / 155 = 1.57 and x2 primed were poe2db's provisional
# numbers) 1.0 game files (data/pob-data-1_0/game-27404403 Data/Skills/act_str.lua, Blade Plunge): both stat sets are
# attacks with the same incrementalEffectiveness 0.055, so an explosion is the plunge's hit x the Explosion set's
# baseMultiplier / the Blade Plunge set's, at the gem's level; the Explosion set's plunging_blade_damage_+%_final_at_max_charge
# 150 makes a primed explosion x2.5.
PLUNGE_MULT = (0.3, 0.33, 0.36, 0.4, 0.43, 0.46, 0.49, 0.52, 0.55, 0.57, 0.6, 0.63, 0.66, 0.7, 0.73, 0.77, 0.81, 0.85,
               0.89, 0.94, 0.98, 1.03, 1.08, 1.14, 1.19, 1.25, 1.32, 1.38, 1.45, 1.52, 1.6, 1.68, 1.76, 1.85, 1.95, 2.04,
               2.14, 2.25, 2.36, 2.48)
EXPLOSION_MULT = (0.33, 0.36, 0.4, 0.44, 0.47, 0.51, 0.55, 0.58, 0.62, 0.65, 0.69, 0.73, 0.78, 0.82, 0.87, 0.93, 0.99,
                  1.05, 1.12, 1.2, 1.27, 1.36, 1.45, 1.55, 1.65, 1.76, 1.88, 2.0, 2.14, 2.28, 2.43, 2.59, 2.76, 2.95,
                  3.14, 3.35, 3.58, 3.82, 4.07, 4.34)
PRIMED_MORE = 2.5  # (1.0 Explosion set: plunging_blade_damage_+%_final_at_max_charge 150)


def explosion_ratio(level: int | None) -> float:
    """An explosion's damage over the plunge's hit at Blade Plunge's gem level (1-40; unknown: 20)."""
    i = min(max(int(level or 20), 1), len(PLUNGE_MULT)) - 1
    return EXPLOSION_MULT[i] / PLUNGE_MULT[i]
AIMED_SHARE = 1.0 / FISSURES  # the headline: the aimed fissure's Blade on the boss (LOW); the row: all of them


# (MECHR40, GEMR33's note; an UNDERCOUNT on the "all under the boss" row, the Limit filling sooner on the headline) 1.0's
# BladePlungePlayer (game 27491293 overlay act_str.lua): base_number_of_fissures 3 + 0.05 a quality (qualityStats: 4 at
# quality 20), and as a Fissure skill (CreatesFissure) the supports' base_number_of_additional_fissures (Upheaval I 1,
# Upheaval II 2, Kaom's Madness 3: sup_str.lua) and the build's additional-Fissure chances (models.fissure_extra_chance)
# reach it. Each Fissure triggers a Buried Blade, so a plunge makes that many Blades (was a fixed 3). The headline still
# takes the aimed Fissure's Blade only (one a plunge, LOW); the row all of them.
def fissures_a_plunge(level_stats: dict | None, support_stats: dict | None, texts: list[str]) -> float:
    """Fissures (Blades) a plunge: the skill's own count with its quality (PoB's level stats; 3 without them) + its
    supports' additional Fissures + the expected extra one from the build's chance lines."""
    from builder.search import models

    level_stats, support_stats = level_stats or {}, support_stats or {}
    base = models.number(level_stats.get(models.FISSURE_BASE_STAT)) or float(FISSURES)
    extra = models.number(support_stats.get(models.FISSURE_EXTRA_STAT))
    chance = models.fissure_extra_chance(texts, models.number(level_stats.get(models.FISSURE_CHANCE_STAT)))
    return max(base + extra + chance, 1.0)


def blade_limit() -> int:
    """(REL10, patch 1.0.1: "The default Limit of Buried Blades is now 12 (from 10)") the newest export's base Limit."""
    from builder.search import live_stats

    return int(live_stats.blade_limit(LIMIT))


def channel_units(n: int, limit: int = LIMIT, fissures: float = FISSURES) -> float:
    """Explosion damage of a channel of n plunges, in unprimed explosions: the Blades of all but the last plunge primed.
    `limit`: the Buried Blade Limit (10, + the build's '+N to Buried Blade Limit': r10_models10.blade_limit_bonus);
    `fissures`: Blades a plunge (fissures_a_plunge)."""
    made, primed = min(limit, fissures * n), min(limit, fissures * (n - 1))
    return PRIMED_MORE * primed + (made - primed)


def best_channel(speed: float, limit: int = LIMIT, fissures: float = FISSURES) -> tuple[int, float]:
    """(plunges a channel, unprimed-explosion units an attack time) for the most explosion damage per attack time, the
    channel (n plunges, each an attack time) within MAX_CHANNEL_S at `speed` attacks a second."""
    if speed <= 0:
        return 0, 0.0
    best = (0, 0.0)
    for n in range(1, limit + 1):
        if n / speed > MAX_CHANNEL_S:
            break
        per = channel_units(n, limit, fissures) / n
        if per > best[1] + 1e-9:
            best = (n, per)
    return best


def plunge_dps(uses: float, hit: float, share: float = AIMED_SHARE, limit: int = LIMIT,
               level: int | None = None, fissures: float = FISSURES) -> tuple[float, int, float]:
    """(added DPS, plunges a channel, explosion units an attack) for `uses` plunge attacks a second of hit `hit`, at
    Blade Plunge's gem `level` (explosion_ratio); `share` of the Blades on the boss."""
    n, per = best_channel(uses, limit, fissures)
    each = max(0.0, hit) * explosion_ratio(level)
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
    limit = blade_limit() + bonus
    level = getattr(main, "gem_level", None)
    ratio = explosion_ratio(level)
    try:
        rows = build.call("activeSkills", levelStats=[PLUNGE], supportStats=[models.FISSURE_EXTRA_STAT])["skills"]
    except Exception:  # (a stand-in build in pure tests: the base 3)
        rows = []
    group = getattr(main, "group", None)
    got = next((x for x in rows if x.get("name") == PLUNGE and (group is None or x.get("group") == group)), {})
    fis = fissures_a_plunge(got.get("levelStats"), got.get("supportStats"), r10_models10.build_lines(build))
    dps, k, per = plunge_dps(uses, hit, 1.0 / fis, limit, level, fis)  # (the headline: the aimed Fissure's Blade)
    made_n, primed_n = (min(limit, fis * k), min(limit, fis * (k - 1))) if k else (0, 0)  # (none fits: 0, 0)
    every, _, _ = plunge_dps(uses, hit, 1.0, limit, level, fis)
    note = {"label": f"Blade Plunge's Buried Blade explosions{ASTERISK}", "value": f"{dps:,.0f} DPS", "confidence": "LOW",
            "basis": (f"a channel of {k} plunge(s) (each attack time a plunge, PoB's hit, {fis:g} fissures: its own "
                      f"count with quality, + its supports' and chance lines' (MECHR40), Blades up to "
                      f"{limit}" + (f", {limit - bonus} + {bonus} from the build's Buried Blade Limit lines, "
                                    f"{r10_models10.PREVIEW}" if bonus else "")
                      + f"); Blades made before the last attack time are primed (150% more, 1.0): "
                      f"{primed_n:g} primed + {made_n - primed_n:g} "
                      f"unprimed, {per:.2f} unprimed-explosion units an attack at {uses:.2f} attacks a second. Each "
                      f"explosion x{ratio:.3f} the plunge's hit {hit:,.0f} (1.0 game files: the Explosion set's damage over "
                      f"the plunge's at gem level {int(level or 20)}). On the "
                      f"boss: the aimed fissure's Blade only (1 of {fis:g}, LOW: where fissures end isn't published). "
                      f"Row: all {fis:g} "
                      f"under the boss, {every:,.0f} DPS. Not counted: Charged Blades' bolts, Stance pools / disks "
                      f"(UNDERCOUNTs){ASTERISK}"),
            "play": (f"Channel Blade Plunge for {k} plunge(s), then release next to the boss (all but the last "
                     f"plunge's Blades are primed){ASTERISK}")}
    from builder.preview.buried import plunge_combo_dps  # (R101-52 / -53: other makers' Blades, each exploded once)

    combo, combo_how = plunge_combo_dps(build, main, stats, hit)
    if combo > 0:
        note["value"] = f"{dps + combo:,.0f} DPS"
        note["basis"] = note["basis"].replace(ASTERISK, "", 1).rstrip() + (
            f"; plus {combo:,.0f} DPS from the build's other Buried Blades: {combo_how} (RESEARCH101 R101-52 / -53, "
            f"MEDIUM-LOW){ASTERISK}")
    charged = 0.0
    beams, sets, taken = getattr(build, "plunge_beams", None) or (None, {}, 0.0)  # (MISSING10 U73: set by Assumptions.models)
    if beams and k and uses > 0:
        from builder.search import mechr1, missing10

        rate, rate_how = mechr1.blade_beam_rate(beams, made_n)
        charged, charged_how = missing10.charged_plunge(sets, level, missing10.charged_share(rate, k / uses, taken),
                                                        dps + combo, uses * made_n / k / fis)
        if charged_how:
            note["value"] = f"{dps + combo + charged:,.0f} DPS"
            note["basis"] = note["basis"].replace("Charged Blades' bolts, ", "").rstrip(ASTERISK) + (
                f"; {charged_how}. Charges: {rate_how}{ASTERISK}")
    return [], [note], dps + combo + charged
