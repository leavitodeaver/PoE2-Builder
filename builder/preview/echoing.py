"""Echoing Strikes (R10 NEWD1; 1.0.0 line 61 "New Skill: Echoing Strikes."): a sword Spell (cooldown 12.8 s, cast 0.8 s)
that consumes your Frenzy Charges to Empower your next Strike, which creates afterimages using that same Strike: "Creates
2 afterimages and 1 additional afterimage per Frenzy Charge Consumed", "50% less damage with Afterimages", Empower
10 s (poe2db's 1.0 page, read 8 Dec 2026: provisional until the 11 Dec game files).

The model (no flat rates; each number from the build):
- uses a second: the Echoing Strikes group's own use rate (conditions.skill_use_rate: on its cooldown, PoB's cooldown
  recovery included), never faster than the main Strike's own uses (one Empower is spent by one Strike);
- afterimages a use: 2 + the Frenzy Charges it consumes. Those come from MECH-C's charge model
  (conditions.charges_reaching(build, "Frenzy", "Echoing Strikes"): the Frenzy flow that reaches it a second, times the
  seconds between uses, at most the build's maximum). Echoing Strikes isn't registered as a Frenzy consumer there yet,
  so that is 0 today (FOR MECHCB1), said; a row shows the build's maximum Frenzy Charges consumed each use (the upper
  case);
- each afterimage: the main Strike's average hit (PoB's AverageHit x its hit chance) at 50% less (LOW: the afterimage
  taken to carry the Strike's modifiers, one hit each, all on the boss).
Gaps, labelled: the Frenzy Charges the cast removes from their own buff aren't taken away in the charge model (an
OVERCOUNT for a build that keeps Frenzy Charges for their bonus and also casts this; FOR MECHCB1); afterimages "in
additional locations" taken to reach the boss (LOW).
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

ECHOING = "Echoing Strikes"
BASE_AFTERIMAGES = 2.0
AFTERIMAGE_LESS = 0.5  # "50% less damage with Afterimages"
FIELDS = ["AverageHit", "MainHand.AverageHit", "Speed", "HitChance", "FrenzyChargesMax"]


def is_strike(build: Any, name: str) -> bool:
    """(FIXUP2 row 1) the gem tag or the Strike type (PoB's MeleeSingleTarget), also for a granted Strike:
    context.is_strike."""
    from builder.search.context import is_strike as _is_strike  # (lazy: context imports search modules)

    return _is_strike(build.ctx, name)


def afterimages(frenzy: float) -> float:
    return BASE_AFTERIMAGES + max(0.0, frenzy)


def echo_dps(uses: float, hit: float, frenzy: float) -> float:
    """Added DPS: Echoing Strikes uses a second x afterimages a use x the Strike's hit at 50% less."""
    return max(0.0, uses) * afterimages(frenzy) * (1 - AFTERIMAGE_LESS) * max(0.0, hit)


def echo_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) for an Echoing Strikes group beside a main Strike."""
    from builder.preview.duplicity import _group
    from builder.search import conditions, models

    if main is None or main.name == ECHOING or _group(build, ECHOING) is None:
        return [], [], 0.0
    label = f"Echoing Strikes' afterimages{ASTERISK}"
    if not is_strike(build, main.name):
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"Echoing Strikes Empowers your next Strike; {main.name} isn't a Strike: 0{ASTERISK}"}], 0.0
    group = _group(build, ECHOING)
    stats = {**build.call("stats", fields=["FrenzyChargesMax"]), **stats}
    rates = build.call("useRates", indices=[group["index"]])["rates"]
    rate = next((r for r in rates if r.get("name") == ECHOING), rates[0] if rates else {})
    used, how, _low = conditions.skill_use_rate(rate, models.press_choices(build))
    main_uses = models.number(models.at_main_share(stats).get("Speed"))
    used = min(used, main_uses)
    hit = models.number(stats.get("AverageHit") or stats.get("MainHand.AverageHit"))
    hit *= min(models.number(stats.get("HitChance")) or 100.0, 100.0) / 100
    flow, flow_how = conditions.charges_reaching(build, "Frenzy", ECHOING)
    most = models.number(stats.get("FrenzyChargesMax"))
    frenzy = min(most, flow / used) if used > 0 else 0.0
    dps = echo_dps(used, hit, frenzy)
    upper = echo_dps(used, hit, most)
    note = {"label": label, "value": f"{dps:,.0f} DPS", "confidence": "LOW",
            "basis": (f"{used:.3f} uses a second ({how}; at most {main.name}'s own uses), each Empowering the next "
                      f"{main.name} with {afterimages(frenzy):g} afterimages (2 + {frenzy:.1f} Frenzy Charges consumed: "
                      f"{flow_how}), each the Strike's hit {hit:,.0f} at 50% less (poe2db 1.0, 8 Dec 2026, provisional; "
                      f"the afterimages taken to reach the boss and carry the Strike's modifiers, LOW). Row: the build's "
                      f"maximum {most:g} Frenzy Charges consumed each use, {upper:,.0f} DPS. Gap: the charges it "
                      f"consumes still count for their own buff (an OVERCOUNT where the build keeps Frenzy Charges for "
                      f"their bonus){ASTERISK}"),
            "play": f"Cast Echoing Strikes on cooldown, then use {main.name} within 10 s{ASTERISK}"}
    mods = [models.added_input("PreviewEchoingStrikes", dps)] if dps > 0 else []
    return mods, [note], dps
