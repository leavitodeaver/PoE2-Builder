"""(FIX3, U418; AUD1, 31 Dec: an OVERCOUNT of about x5 to x10) Snap as the main skill: what each cast finds on the boss to Consume.

The game (ActiveSkills snap, 27643583): "Consume the elemental energy from a Frozen, Shocked or Ignited enemy, creating an elemental blast
...  Can also be cast on a Frostbolt to create a larger cold blast"; its own hits never Freeze, Shock or Ignite (never_freeze, never_shock,
never_ignite on every set). Its three stat sets are the three blasts: Cold (Frozen), Lightning (Shocked), Fire (Ignited). Path of Building
scores the chosen set at every cast, whatever the boss carries, and the search kept the strongest: 25,770 DPS from the Cold set for a build
that never Freezes. Snap beside another main skill was held to what it finds already (Assumptions.consume_cap); the main skill wasn't
(checked: every "Snap" and CONSUME_TO_USE in builder/, engine/bridge.lua and ledger; poe2db's Snap has the same text).

The casts a second that find each ailment, from the build's own appliers (you wait for the ailment, so a cast comes as soon as it is there):
- Shock, Ignite: a Consumed one leaves him immune 1 s (KeywordPopups Consume), then comes back after 1 / a on average (a: the build's
  applications a second, taken as random), so one a max(cast, 1 s + the wait); under your Shocked Ground, or an aura that Ignites, for the
  share g of the fight he stands in it, at once: one a max(cast, 1 s).
- Freeze: a Unique boss's takes models.consumes_to_remove Consumes (3), so 3 a Freeze, and at most what you cast while he is Frozen.
- More than you can cast: all scaled down alike (which of two ailments a cast takes isn't known: UNVERIFIED).
- What is left goes on your Frostbolts, one a bolt (the Cold set; whether a bolt takes a second Snap is UNVERIFIED).
MEDIUM-LOW. POE2_SNAP_SETS=0: the chosen set at every cast, as before."""
from __future__ import annotations

import math
import os

from builder.search import models
from builder.search.models import number

SNAP_SETS = os.environ.get("POE2_SNAP_SETS", "1") != "0"
ENTRY = "model-fix3-snap-sets"
SETS = {"Freeze": "Cold", "Shock": "Lightning", "Ignite": "Fire"}


def every(cast: float, applied: float, ground: float) -> float:
    """Consumptions a second of an Ignite or Shock that comes back `applied` times a second, and at once for the share `ground` of the
    fight, by casts of `cast` seconds."""
    immune = models.CONSUME_IMMUNE
    free = max(cast - immune, 0.0)  # (the part of a cast in which it can come back)
    waits = 1.0 / (max(cast, immune) + math.exp(-applied * free) / applied) if applied > 0 else 0.0
    return ground / max(cast, immune) + (1.0 - ground) * waits


def finds(uses: float, sources: dict, bolts: float = 0.0) -> dict[str, float]:
    """{stat set: the share of the casts that deal it}. `uses` casts a second; `sources`: {"Shock" / "Ignite": (share of the fight up,
    applications a second, the share a ground or aura keeps on), "Freeze": (share Frozen, Freezes a second, Consumes that end one)};
    `bolts` Frostbolts a second."""
    if uses <= 0:
        return dict.fromkeys(SETS.values(), 0.0)
    got = {}
    for ailment in SETS:
        up, applied, third = (max(number(x), 0.0) for x in sources.get(ailment) or (0.0, 0.0, 0.0))
        up = min(up, 1.0)
        if up <= 0:
            got[ailment] = 0.0
        elif ailment == "Freeze":
            got[ailment] = min(up * uses, max(third, 1.0) * applied) if applied > 0 else up * uses
        else:
            ground = min(third, up)
            # (up without an applier read: as if it came back at once for that share, "Targets you Electrocute are Shocked")
            got[ailment] = every(1.0 / uses, applied, ground if applied > 0 else up)
    total = sum(got.values())
    scale = min(1.0, uses / total) if total > 0 else 0.0
    out = {SETS[a]: x * scale / uses for a, x in got.items()}
    left = max(1.0 - sum(out.values()), 0.0)
    out["Cold"] += min(left, max(bolts, 0.0) / uses)
    return out


def sources(build, stats: dict) -> dict:
    """finds' `sources` for this build: assumptions.snap_stats (the other consumers' cuts in, Snap's own out)."""
    from builder.search import assumptions, conditions

    rates = assumptions.snap_reapply_rates(stats)
    burning = min(1.0, max(0.0, number(((stats.get("_ailment_ground") or {}).get("Ignite") or (0.0,))[0])))
    return {"Freeze": (models.immobilised_share(stats, "Freeze")[0], rates.get("Frozen"), models.consumes_to_remove("Freeze", stats)),
            "Shock": (conditions.shock_share(stats), rates.get("Shocked"), conditions._ground_shocked(stats)[0]),
            "Ignite": (conditions.ailment_uptime(stats, "Ignite"), rates.get("Ignited"), burning)}


def bolts(build, main) -> tuple[float, str]:
    """(Frostbolts a second the build casts beside a main Snap, how)."""
    from builder.search import follow_ups

    uses, _, how, _ = follow_ups.fed_by(build, main, lambda s: s.get("name") == models.FROSTBOLT)
    return uses, how


def model(main, scored: str | None, sets: list[dict], uses: float, found: dict, bolted: tuple[float, str], forbidden=frozenset(),
          previous: list[dict] | None = None, beside: bool = False) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for a Snap: `sets` the bridge's setRates, `found` sources(), `bolted` bolts(). `beside`: pressed beside the main skill,
    whose uses consume_cap holds to what they find already, so only WHICH blast they make is told here."""
    if not SNAP_SETS or ENTRY in forbidden or uses <= 0:
        return [], []
    dps = models.unscale_own(sets, previous, ENTRY)
    if scored not in dps or dps.get(scored, 0.0) <= 0:
        return [], []
    share = finds(uses, found, bolted[0])
    any_found = sum(share.values())
    if beside:
        if any_found <= 0:
            return [], []
        share = {k: v / any_found for k, v in share.items()}
    total = sum(dps.get(label, 0.0) * s for label, s in share.items())
    factor = max(total / dps[scored], models.AILMENT_FLOOR)  # (ailment_set_model's note: 0 would hide the sets from the next pass)
    mods = [models.with_per_use(models.raw_mod("DPS", "MORE", 100 * (factor - 1), main.name, tag=ENTRY),
                                max(sum(share.values()), models.AILMENT_FLOOR))] if abs(factor - 1) > 1e-9 else []
    has = "; ".join(f"{SETS[a]} {dps.get(SETS[a], 0.0):,.0f} x {share[SETS[a]]:.0%} of casts"
                    + (f" ({a} up {number(v[0]):.0%} without Snap, applied {number(v[1]):.2f} times a second)" if number(v[0]) > 0 else f" (no {a})")
                    for a, v in ((a, found.get(a) or (0.0, 0.0, 0.0)) for a in SETS))
    return mods, [{
        "label": f"{main.name}: each cast needs an ailment on the boss to Consume*", "value": f"x{factor:.3f}", "confidence": "MEDIUM-LOW",
        "entry": ENTRY, "set_shares": share,
        "basis": (f"PoB scored the {scored} set at every cast ({dps[scored]:,.0f} DPS) whatever the boss carries. The game: a cast Consumes a "
                  f"Freeze (Cold blast), Shock (Lightning) or Ignite (Fire), and its own hits apply none. At {uses:.2f} casts a second: {has}"
                  + (f"; on your Frostbolts: {bolted[1]}" if bolted[0] > 0 else "") + f": {total:,.0f} DPS"
                  + (", of the casts that find one (its uses are held to those already)" if beside else "")
                  + ". A Consumed Shock or Ignite can't come back for 1 s; a Unique boss's Freeze takes 3 Consumes"),
        "play": ("Snap needs another skill that Freezes, Shocks or Ignites the boss (or Frostbolts to cast it on), and deals that ailment's "
                 f"blast. Without one: 0; with this build's: {total:,.0f}.")}]
