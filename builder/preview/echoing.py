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

(GEMR22, MECHR18's unread skill_echoing_strikes_duplicant_damage_+%_final / _spawn_x_duplicants_per_frenzy_charge_consumed;
the 1.0 game files replace poe2db's preview numbers) EchoingStrikesPlayer (the 1.0 overlay act_str.lua, game 27434897):
skill_echoing_strikes_spawn_x_duplicants 1 ("Creates {1} afterimage"), _per_frenzy_charge_consumed 1 ("plus {0} additional
afterimage per Frenzy Charge Consumed"), skill_echoing_strikes_duplicant_damage_+%_final 0 (its text "{0}% less / more
damage with Afterimages"; 0 at every level, +0.5 a point of its alternate quality), active_skill_requires_X_frenzy_charges
1 ("Requires at least one Frenzy Charge to use"). So: afterimages a use = 1 + the charges consumed, each at the Strike's
full hit (x(1 + the stat / 100), read from the gem's level stats); uses a second at most the Frenzy Charges reaching it
(one is needed a use: with none, 0, no flat rate). Before, 2 + charges at 50% less: an OVERCOUNT with no Frenzy Charge
(it can't be used), an UNDERCOUNT with them (x(1 + F) vs (2 + F) / 2). Echoing Strikes IS a Frenzy consumer of the charge
model (its SkillConsumesFrenzyChargesOnUse type, conditions' type loop), so charges_reaching reads its share.

(GEMR24, the manager's DECISION 17 Dec 08:10) "Consume ALL Frenzy Charges" (its 1.0 description): the charge model took
it as one charge a use like every SkillConsumes<Kind>ChargesOnUse skill, so frenzy = flow / uses came to ~1 a use (an
UNDERCOUNT: 1 + 1 afterimages where the build holds more). It is now in conditions.CONSUMES_ALL["Frenzy"] (as Slicing
Winds, Wind Serpent's Fury): a use spends what the other consumers leave, at most its uses x the maximum held
(conditions.consume_all_split, build.consume_all["Frenzy"]["Echoing Strikes"] = (charges a second, uses a second, how)),
and what it spends isn't held for the charges' own bonus. Charges a use = those charges a second / its uses (at most the
maximum); uses at most the charges a second (one needed a use). Without the consume_all entry: charges_reaching, as before.

(MISSING10 U152, an OVERCOUNT x2) The afterimages "Echo the Strike" (its 1.0 description), and an Echo deals 50% less damage
(KeywordPopups Echo, game 27643583; poe2db Echoing_Skills the same). The player's skill_echoing_strikes_duplicant_damage_+%_final
is 0 because the keyword holds that half now: the rogue exile's copy of the skill still carries -50 there. GEMR22 read the 0 as
full damage. Each afterimage is an Echo at half, times the stat (its alternate quality's more); full damage is a row. Their hits
count for what each of your hits gives (missing10.add_echo).
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

ECHOING = "Echoing Strikes"
BASE_AFTERIMAGES = 1.0  # (GEMR22) skill_echoing_strikes_spawn_x_duplicants, when the level stats aren't read
PER_CHARGE_AFTERIMAGES = 1.0  # skill_echoing_strikes_spawn_x_duplicants_per_frenzy_charge_consumed
AFTERIMAGE_LESS = 0.0  # 1.0: skill_echoing_strikes_duplicant_damage_+%_final 0 (poe2db's preview read 50% less)
REQUIRED_FRENZY = 1.0  # active_skill_requires_X_frenzy_charges
STAT_BASE = "skill_echoing_strikes_spawn_x_duplicants"
STAT_PER = "skill_echoing_strikes_spawn_x_duplicants_per_frenzy_charge_consumed"
STAT_DAMAGE = "skill_echoing_strikes_duplicant_damage_+%_final"
FIELDS = ["AverageHit", "MainHand.AverageHit", "Speed", "HitChance", "FrenzyChargesMax"]


def is_strike(build: Any, name: str) -> bool:
    """(FIXUP2 row 1) the gem tag or the Strike type (PoB's MeleeSingleTarget), also for a granted Strike:
    context.is_strike."""
    from builder.search.context import is_strike as _is_strike  # (lazy: context imports search modules)

    return _is_strike(build.ctx, name)


def afterimages(frenzy: float, base: float = BASE_AFTERIMAGES, per: float = PER_CHARGE_AFTERIMAGES) -> float:
    return base + per * max(0.0, frenzy)


def echo_dps(uses: float, hit: float, frenzy: float, base: float = BASE_AFTERIMAGES,
             per: float = PER_CHARGE_AFTERIMAGES, more: float = -100 * AFTERIMAGE_LESS) -> float:
    """Added DPS: Echoing Strikes uses a second x afterimages a use x half the Strike's hit (an Echo) x (1 + more / 100)."""
    from builder.search import missing10

    return max(0.0, uses) * afterimages(frenzy, base, per) * missing10.ECHO_SIZE * max(0.0, 1 + more / 100) * max(0.0, hit)


def echo_uses(cooldown_uses: float, main_uses: float, flow: float) -> float:
    """(GEMR22) uses a second: its own rate, at most the Strike's uses and the Frenzy Charges reaching it (one a use)."""
    return max(0.0, min(cooldown_uses, main_uses, flow / REQUIRED_FRENZY))


def echo_flow(build: Any) -> tuple[float, str]:
    """(GEMR24) The Frenzy Charges a second Echoing Strikes consumes, how: its consume-all spend from the charge model's
    last round (build.consume_all, conditions.consume_all_split) when there, else charges_reaching (one a use)."""
    from builder.search import conditions, models

    spend = ((getattr(build, "consume_all", None) or {}).get("Frenzy") or {}).get(ECHOING)
    if spend:
        return models.number(spend[0]), str(spend[2])
    return conditions.charges_reaching(build, "Frenzy", ECHOING)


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
    hit = models.number(stats.get("AverageHit") or stats.get("MainHand.AverageHit"))
    hit *= min(models.number(stats.get("HitChance")) or 100.0, 100.0) / 100
    flow, flow_how = echo_flow(build)
    most = models.number(stats.get("FrenzyChargesMax"))
    level = next((r.get("levelStats") or {} for r in build.call("activeSkills", levelStats=[ECHOING])["skills"]
                  if r.get("name") == ECHOING and r.get("levelStats")), {})  # (GEMR22: the 1.0 game numbers)
    base = models.number(level.get(STAT_BASE)) if STAT_BASE in level else BASE_AFTERIMAGES
    per = models.number(level.get(STAT_PER)) if STAT_PER in level else PER_CHARGE_AFTERIMAGES
    more = models.number(level.get(STAT_DAMAGE)) if STAT_DAMAGE in level else -100 * AFTERIMAGE_LESS
    cooldown_uses = used
    used = echo_uses(used, main_uses, flow)
    frenzy = min(most, flow / used) if used > 0 else 0.0
    dps = echo_dps(used, hit, frenzy, base, per, more)
    upper = echo_dps(min(cooldown_uses, main_uses), hit, most, base, per, more)
    # (GEMR24 row 5) the 1.0 texts set no order between two spenders (KeywordPopups Charges: "can be consumed to fuel
    # many skills"; its "Consume" priority rule is for Debuffs on enemies; game 27464856): which gets a charge is the
    # player's press order. (GEMR25 row 1, the manager 17 Dec 09:10) the SEARCH picks it (Search.consume_order_round:
    # models.CONSUME_FIRST, both orders scored for real, the better kept): the headline is the chosen order's spend
    # (echo_flow: the charge model's split in that order), and the other order is the row (build.consume_alt, the same
    # split the other way; before it, as GEMR24: the whole flow made, at most its uses x the maximum).
    first = bool(models.number(models.press_choices(build).get(models.CONSUME_FIRST)))
    alt = ((getattr(build, "consume_alt", None) or {}).get("Frenzy") or {}).get(ECHOING)
    total_flow = models.number(((getattr(build, "charge_flow", None) or {}).get("Frenzy") or (0.0,))[0])
    if alt is None and not first and total_flow > flow + 1e-9 and cooldown_uses > 0:
        alt = min(total_flow, cooldown_uses * most) if most > 0 else total_flow
    order = ("pressed BEFORE the one-a-use Frenzy spenders (the search's choice: it scored higher)" if first
             else "pressed AFTER the one-a-use Frenzy spenders (the search's choice; ties keep this order)")
    first_row = ""
    if alt is not None and abs(models.number(alt) - flow) > 1e-9 and cooldown_uses > 0:
        alt = models.number(alt)
        alt_used = echo_uses(cooldown_uses, main_uses, alt)
        alt_frenzy = min(most, alt / alt_used) if alt_used > 0 else 0.0
        alt_dps = echo_dps(alt_used, hit, alt_frenzy, base, per, more)
        first_row = (f" Row (the other press order, Echoing Strikes "
                     f"{'after' if first else 'before'} the one-a-use spenders): {alt:.3f} Frenzy Charges a second, "
                     f"{alt_used:.3f} uses with {alt_frenzy:.1f} charges each: {alt_dps:,.0f} DPS from the afterimages "
                     f"(the whole build's score in that order is the search's trial, consume_order_rows).")
    note = {"label": label, "value": f"{dps:,.0f} DPS", "confidence": "LOW",
            "basis": (f"{used:.3f} uses a second ({how}; at most {main.name}'s own uses and the {flow:.3f} Frenzy "
                      f"Charges a second reaching it, one needed a use: {flow_how}), each Empowering the next "
                      f"{main.name} with {afterimages(frenzy, base, per):g} afterimages ({base:g} + {per:g} x "
                      f"{frenzy:.1f} Frenzy Charges consumed), each half the Strike's hit {hit:,.0f} (an Echo: 50% less) "
                      f"x{1 + more / 100:g} (at full damage: {2 * dps:,.0f} DPS; the afterimages taken to reach the boss and carry the Strike's "
                      f"modifiers, LOW). Row: the build's maximum {most:g} Frenzy Charges consumed each use, at its "
                      f"cooldown, {upper:,.0f} DPS. It consumes ALL Frenzy Charges a use (GEMR24: the charge model's "
                      f"consume-all split, what the other consumers leave; what it spends isn't held for the "
                      f"charges' own bonus). Order: {order}.{first_row}{ASTERISK}"),
            "play": (f"Cast Echoing Strikes with Frenzy Charges up (it needs one; each adds an afterimage), then use "
                     f"{main.name} within 10 s{ASTERISK}")}
    mods = [models.added_input("PreviewEchoingStrikes", dps)] if dps > 0 else []
    if dps > 0 and main_uses > 0:
        from builder.search import missing10

        missing10.add_echo(build, getattr(main, "group", None), main.name, used * afterimages(frenzy, base, per) / main_uses)
    return mods, [note], dps
