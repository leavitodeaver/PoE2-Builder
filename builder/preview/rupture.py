"""Haemorrhage's Rupture (PREVIEW3; the manager's ruling, 23 Nov 14:53: a labelled model instead of 0, CLAUDE.md's
never-zero rule; every number '1.0 preview, subject to change').

poe2db Haemorrhage (level 20, read 23 Nov 2026, paraphrased): Bleeding targets it Hits have their Bleeding Ruptured,
"causing the Bleeding damage to be dealt more quickly"; each strike Ruptures Bleeding equal to 200% of its Physical Hit
damage dealt, 400% on the Final Strike (one strike in three). No game definition of Rupture exists yet (UNVERIFIED;
RESEARCH55 R55-10, research/haemorrhage-rupture-r55.md).

Headline, R55-10's working reading (MEDIUM-LOW): a Bleed's own total doesn't change, it is dealt sooner. That is still
damage, because Bleeds don't stack: only the strongest deals damage, so a Bleed replaced while it still has damage left
never deals the rest. Rupture drains the active Bleed at each strike, up to its limit, so the Bleeds a build inflicts
deal their whole total instead. PoB scores the strongest Bleed as always active (CalcOffence's BleedDPS, no uptime), so
the damage recovered over PoB's number is

    BleedDPS x max(0, Bleeds a second x Bleed duration - 1)

(each Bleed's total = BleedDPS x duration, LOW: PoB's strongest-Bleed size for every Bleed), and never more than the
strikes' Rupture limit: hits a second x 266.7% (the three strikes' average) x the Physical Hit after mitigation
(PhysicalHitAverage, non-critical: the lower limit). The strike is read to Rupture the old Bleed before its own new
Bleed lands (UNVERIFIED).

Rows: 0 (if a replaced Bleed's damage isn't lost after all, Rupture only moves damage earlier); the "adds" reading (each
strike deals its limit as extra Bleeding damage while a Bleed is active), the upper case. No flat rate: the hits, Bleed
chance and duration are the build's own (PoB's Speed, HitChance, BleedChancePerHit, BleedDuration).

(MISSING6, U106; an UNDERCOUNT to 0 for every Haemorrhage build) The installed 1.0 (27491293 and 27643583, HaemorrhagePlayer):
- all three stat sets carry cannot_cause_bleeding (PoB's CannotBleed), so its own Bleed chance is 0 and the model above always read
  0: the Bleeding it Ruptures is another skill's. It is read now: PoB's Best Bleed DPS and the other groups' Bleeds a second
  (conditions.bleed_others: their use rates, Bleed chances and durations);
- KeywordPopups Rupture settles R55-10's working reading: "Rupturing Bleeding does not change the total amount of damage dealt by
  the affected Bleeding Debuff. It just causes it to be dealt more quickly, and the Bleeding to expire sooner as a result", over 0.1
  s, "capped by the remaining damage or duration of the affected Bleeding Debuff". The "adds" row stays off for these;
- the third set, Explosion: "Hitting a Bleeding target causes its blood to erupt in an explosion of gore" (15% to 41% Attack damage by
  level, 1.4 m): PoB scores one set, so nothing counted it. One a Hit on a Bleeding target: a Bleed lasts until its damage is
  Ruptured, so at most the Hits that drain it (its total / the Rupture limit a Hit, at least one), and never more than the Hits;
- its alternate quality adds to the 200% / 400% (apply_ruptured_bleeding_as_%_of_physical_damage_dealt, 20 at quality 20), read
  from the skill's own stats.
"""

from __future__ import annotations

import math
from typing import Any

from builder.preview import ASTERISK

SKILL = "Haemorrhage"
LIMIT = (2.0 + 2.0 + 4.0) / 3  # 200% on two strikes, 400% on the Final Strike (poe2db)
LABEL = f"Haemorrhage's Rupture{ASTERISK}"
FIELDS = ["Speed", "HitChance", "BleedDPS", "BleedDuration", "BleedChancePerHit", "PhysicalHitAverage",
          "MainHand.PhysicalHitAverage", "OffHand.PhysicalHitAverage"]  # (MECHR29: an Attack's are per hand)


def rupture_gain(bleed_dps: float, duration: float, hits: float, chance: float, physical_hit: float,
                 limit: float = LIMIT) -> tuple[float, float, float]:
    """(headline Bleeding damage a second recovered, the 'adds' reading's, Bleeds a second). `chance` is 0-1."""
    if bleed_dps <= 0 or duration <= 0 or hits <= 0 or chance <= 0:
        return 0.0, 0.0, 0.0
    bleeds = hits * min(chance, 1.0)
    cap = hits * limit * physical_hit if physical_hit > 0 else math.inf
    headline = min(bleed_dps * max(0.0, bleeds * duration - 1.0), cap)
    active = 1.0 - math.exp(-bleeds * duration)  # (a Bleed live at a strike: Bleeds as random arrivals)
    adds = hits * limit * physical_hit * active if physical_hit > 0 else headline
    return headline, max(adds, headline), bleeds


RUPTURE_STAT, EXPLOSION_SET = "apply_ruptured_bleeding_as_%_of_physical_damage_dealt", "Explosion"
RUPTURE_ENTRY = "model-missing6-haemorrhage"


def rupture_limit(stat: float) -> float:
    """The three strikes' average Rupture a Hit, as a share of its Physical damage; `stat` one set's value (its alternate quality is
    what it holds past 200 or 400)."""
    extra = stat - 400 if stat >= 400 else stat - 200 if stat >= 200 else 0.0
    return LIMIT + max(extra, 0.0) / 100


def side_bleeding(build: Any, main: Any) -> tuple[float, float, float, str]:
    """(the strongest Bleed's DPS as Full DPS counts it, Bleeds a second, their duration in s, how) of the other skills."""
    from builder.search import conditions, models
    from builder.search.assumptions import full_dps_entry

    best = full_dps_entry(build, "Best Bleed DPS")
    if best <= 0:
        return 0.0, 0.0, 0.0, ""
    groups = build.call("groups")["groups"]
    held = [g for g in groups if g.get("enabled") is not False and g.get("index") != getattr(main, "group", None)]
    names = {x.get("name") for g in held for x in g.get("gems") or [] if not x.get("support")}
    rows = {r.get("index"): r for r in build.call("useRates", indices=[g["index"] for g in held])["rates"]} if held else {}
    found, how = conditions.bleed_others(rows, groups, names, getattr(main, "group", None), models.press_choices(build))
    rate = sum(hits * chance for _n, hits, chance, _d in found)
    lasts = sum(hits * chance * d for _n, hits, chance, d in found) / rate if rate > 0 else 0.0
    return best, rate, lasts, how


def explosions_a_second(hits: float, bleeds: float, duration: float, total: float, drained: float) -> float:
    """Hits a second that find the target Bleeding: each Bleed (its `total` damage) lasts for the Hits that drain it (`drained`
    damage a Hit, at least one Hit), at most its duration."""
    if hits <= 0 or bleeds <= 0:
        return 0.0
    each = max(1.0, total / drained) if drained > 0 else math.inf
    return min(hits, bleeds * min(each, max(hits * duration, 1.0)))


def side_rupture(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(MISSING6, U106) (mods, notes): the other skills' Bleeding Ruptured by Haemorrhage, and its gore explosions."""
    from builder.search import models

    n = models.number
    ctx = getattr(build, "ctx", None)
    if RUPTURE_ENTRY in (getattr(getattr(ctx, "request", None), "forbid_ledger_entries", None) or ()):
        return [], []
    best, bleeds, duration, how = side_bleeding(build, main)
    hits = models.hits_per_second(models.at_main_share(stats))
    if best <= 0 or bleeds <= 0 or hits <= 0:
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM", "entry": RUPTURE_ENTRY,
                     "basis": (f"{SKILL} can't cause Bleeding itself, and no other skill of the build Bleeds the target: nothing to "
                               "Rupture and no gore explosion: 0"),
                     "play": f"Give {SKILL} something to Rupture: a second skill that makes the enemy Bleed. Without one: 0."}]
    physical = n(stats.get("PhysicalHitAverage")) or models.typed_averages(stats)["Physical"][0]
    level = next((x.get("levelStats") or {} for x in build.call("activeSkills", levelStats=[SKILL])["skills"]
                  if x.get("name") == SKILL), {})
    limit = rupture_limit(n(level.get(RUPTURE_STAT)))
    dealt = min(best * max(0.0, bleeds * duration - 1.0), hits * limit * physical if physical > 0 else math.inf)
    sets = build.call("setRates", index=main.group, active=1)["sets"] if getattr(main, "group", None) else []
    gore = n(next((s for s in sets if s.get("label") == EXPLOSION_SET), {}).get("AverageDamage"))
    blasts = explosions_a_second(hits, bleeds, duration, best * duration, limit * physical)
    mods = [models.added_input(name, dps) for name, dps in (("HaemorrhageRupture", dealt), ("HaemorrhageGore", blasts * gore))
            if dps > 0]
    return mods, [{
        "label": LABEL, "value": f"{dealt + blasts * gore:,.1f} DPS", "confidence": "LOW-MEDIUM", "entry": RUPTURE_ENTRY,
        "basis": (f"{SKILL} can't cause Bleeding itself; it Ruptures the other skills': {how}. {bleeds:.2f} Bleeds a second of "
                  f"{duration:.1f} s, the strongest {best:,.1f} DPS: they don't stack, so without Rupture a replaced one's rest is lost; "
                  f"Ruptured, each deals its whole damage in 0.1 s (KeywordPopups Rupture), up to {limit:.0%} of the Hit's Physical "
                  f"damage: +{dealt:,.1f} DPS. Each Hit on a Bleeding target also explodes ({gore:,.1f} damage, 1.4 m): "
                  f"{blasts:.2f} a second, +{blasts * gore:,.1f} DPS. LOW: every Bleed at the strongest one's size"),
        "play": (f"Keep the enemy Bleeding with your other skill and strike it with {SKILL}: with it +{dealt + blasts * gore:,.1f} DPS; "
                 "against a target that isn't Bleeding: 0")}]


def rupture_model(build: Any, main: Any) -> tuple[list[dict], list[dict]]:
    """The main skill's Bleeding damage x (1 + Rupture's share), with the readings as rows; (MISSING6, U106) its own Bleed chance 0,
    as the installed 1.0 has it: the other skills' Bleeding (side_rupture)."""
    from builder.search import models

    if main is None or main.name != SKILL:
        return [], []
    stats = build.call("stats", fields=FIELDS)
    if models.number(stats.get("BleedChancePerHit")) <= 0:
        from builder.search import assumptions  # (TRAIN193A, 24 Dec, an OVERCOUNT: beside a pressed skill its Hits ran at the full
        # pace, since these stats held no share: 2.55 explosions a second where it gets 31.7% of the time)
        return side_rupture(build, main, assumptions.with_main_share(build, stats, main))
    n = models.number
    bleed, duration = n(stats.get("BleedDPS")), n(stats.get("BleedDuration"))
    hits = models.hits_per_second(stats)
    chance = min(max(n(stats.get("BleedChancePerHit")), 0.0), 100.0) / 100
    # (MECHR29, an OVERCOUNT: Haemorrhage is an Attack, and PoB keeps an Attack's PhysicalHitAverage per hand only, so
    # the top level read 0 and the Rupture limit fell away: the headline uncapped and "adds" = the headline)
    physical = n(stats.get("PhysicalHitAverage")) or models.typed_averages(stats)["Physical"][0]
    headline, adds, bleeds = rupture_gain(bleed, duration, hits, chance, physical)
    if headline <= 0 and adds <= 0:
        why = ("the build inflicts no Bleeding" if bleed <= 0 or chance <= 0 else
               f"{bleeds:.2f} Bleeds a second of {duration:.2f} s never overlap, so none is cut short")
        return [], [{"label": LABEL, "value": 0, "confidence": "LOW",
                     "basis": f"Rupture: {why}: 0{ASTERISK}"}]
    share, upper = headline / bleed, adds / bleed
    basis = (f"Rupture drains the active Bleed at each strike (up to {LIMIT:.0%} of the Physical Hit on average): "
             f"{hits:.2f} hits a second, {chance:.0%} Bleed chance, {bleeds:.2f} Bleeds a second of {duration:.2f} s. "
             f"Bleeds don't stack, so without it a replaced Bleed's rest is never dealt; with it each Bleed's whole "
             f"total is dealt: +{share:.0%} Bleeding damage. Reading: the same total dealt sooner (RESEARCH55 R55-10, "
             f"MEDIUM-LOW; no game definition, UNVERIFIED), the old Bleed Ruptured before the strike's own (UNVERIFIED), "
             f"each Bleed at PoB's strongest-Bleed size (LOW). Rows: +0% if a replaced Bleed's damage isn't lost; "
             f"+{upper:.0%} if each strike adds its Rupture limit as extra damage (the upper case){ASTERISK}")
    note = {"label": LABEL, "value": round(share, 3), "confidence": "LOW", "basis": basis,
            "play": f"Keep hitting a Bleeding boss with Haemorrhage: each strike Ruptures the Bleed it has. Without "
                    f"Rupture: +0%; with it: +{share:.0%} Bleeding damage (if it adds damage: +{upper:.0%}){ASTERISK}"}
    if share <= 0:
        return [], [note]
    return [models.line("1% more Damage with Bleeding", 100 * share, skill=SKILL)], [note]
