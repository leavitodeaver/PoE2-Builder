"""Duplicity and Engulf in Darkness's Darkness (PREVIEW5; every number '1.0 preview, subject to change').

poe2db, read 24 Nov 2026 (https://poe2db.tw/us/Duplicity, https://poe2db.tw/us/Engulf_in_Darkness; text paraphrased,
numbers exact): Duplicity (Attack; AoE, Trigger, Duration, Channelling, Remnant; level 9 shown; 125%; Dagger & Parrying
Shield or Dual Daggers): "Prepare yourself to bait an attack": the next time a nearby enemy would Hit you, Engulf in
Darkness is Triggered on them and others within 2.5 m, you teleport behind them in Stealth, and a Shade (327 Life) is left
in your place to take the Hit and retaliate. Avoiding damage this way builds Heavy Stun, and nothing else happens if the
Hit Heavy Stuns you. No cost, cast time, cooldown, duration or Shade limit is shown. Engulf in Darkness (the Duplicity /
Blade of Night block: 94%; its own level-18 page: 127%: the triggered Engulf follows the triggering gem's level, 9-13
shown on those pages vs 18, R65-18 MEDIUM; 94% kept): 6 s; explodes when the target dies or is Immobilised; the
explosion (1.8 m) leaves a Remnant (12 s) that grants 3 Darkness when collected (the 1.0 files; the card said 5); Impaling an Engulfed enemy grants 1
Darkness.

No flat rate (CLAUDE.md): a Duplicity trigger needs a press (the search's chosen press rate for its group: the existing
press model, which also takes the press's time off the main skill) AND a boss Hit that would land, so the rate is the
lower of the two. The boss's hits are bosses.benefit_skill_time's "when hit" cadence x boss_hits.land_share (red-flash hits
land; the rest after PoB's evade and block roll). The user's 2-in-3 movement dodge is NOT applied: a player who takes
Duplicity stands in the attack on purpose, since the Shade takes the Hit (a play strategy; the play guide says so).
Rows: every boss hit (no evade or block), and the press rate alone.
LOW / UNVERIFIED, each labelled: no wait between the press and the Hit (pressed as the boss's attack is telegraphed;
row: half the boss's cadence); the Heavy Stun clause not counted (an OVERCOUNT on a build a pinnacle hit Heavy Stuns);
Duplicity's own 125% read as its Shade's retaliation (RESEARCH65 R65-18, MEDIUM-LOW: the Engulf part is listed apart at
94%, so the 125% is the Shade's), one hit a trigger, scored against the main skill's damage effectiveness at its gem level
(the bridge's LedgerBaseMultiplier; the Shade taken to carry the main skill's modifiers, LOW; row: 0); its Shade taken to die
to the Hit it takes (327 Life against a pinnacle hit), so it doesn't repeat Ambushes (row: it lives 6 s, as Shroud's).
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

DUPLICITY = "Duplicity"
BLADE_OF_NIGHT = "Blade of Night"
SHADOW_EXTRACTION = "Shadow Extraction"  # (NEWS1; skills.SHADOW_EXTRACTION, the same name)
ENGULF_SECONDS = 6.0
ENGULF_PCT = 94.0
RETALIATION_PCT = 125.0  # (R65-18: the Shade's retaliation, MEDIUM-LOW; the level-9 card's: used only when no level is read)
# (GEMR38, FIXUP10 (3), an UNDERCOUNT up to x2.1 at gem 20) the 125% is the level-9 card's baseMultiplier; the 1.0 game
# files scale it by Duplicity's gem level: DuplicityPlayer's levels' baseMultiplier, levels 1-40 (game-27491293 overlay
# act_dex.lua; 1.25 at 9, 2.65 at 20). The level is PoB's (the bridge's activeSkills gemLevel, +level lines applied), else
# the socketed gem's; none read: the old 125%.
DUPLICITY_MULT = (0.65, 0.72, 0.79, 0.87, 0.94, 1.02, 1.1, 1.18, 1.25, 1.33, 1.42, 1.52, 1.62, 1.73, 1.85, 1.99, 2.13, 2.29,
                  2.46, 2.65, 2.86, 3.08, 3.32, 3.57, 3.85, 4.15, 4.47, 4.81, 5.19, 5.59, 6.02, 6.48, 6.99, 7.53, 8.11, 8.73,
                  9.41, 10.14, 10.92, 11.76)
# (GEMR39, RESEARCH130 Q4 + its poe2db pass, MEDIUM-HIGH) a PRESSED Duplicity deals no hit of its own: a held bait stance
# (Channel; one stat set, one damage line = the Shade's retaliation), so duplicity_rate is the baited boss hits (pressed
# AND a landing boss Hit), the retaliation once a trigger at DUPLICITY_MULT, and Grasp of Darkness's explosion only on
# a kill / Immobilise / Consume of the Engulf (skills.py: the build's Immobilises; Shadow Extraction's Backstab consumes
# it). The explosion's damage follows the triggering gem's level too (poe2db Duplicity: "Triggers Grasp of Darkness ...
# Attack Damage (48-102)% of base" at levels 9-20, the overlay act_dex.lua EngulfedInDarknessPlayer's baseMultiplier
# 0.48 at 9 to 1.02 at 20): the fixed 94% (ENGULF_PCT, ~level 18.5) read x1.96 at gem 9 (an OVERCOUNT) and x0.92 at
# gem 20 (an UNDERCOUNT). GRASP_MULT holds its 40 levels; engulf_pct reads Duplicity's gem level, none read: 94%.
GRASP_MULT = (0.25, 0.28, 0.3, 0.33, 0.36, 0.39, 0.42, 0.45, 0.48, 0.51, 0.55, 0.58, 0.62, 0.67, 0.71, 0.76, 0.82, 0.88,
              0.95, 1.02, 1.1, 1.18, 1.28, 1.37, 1.48, 1.6, 1.72, 1.85, 1.99, 2.15, 2.32, 2.49, 2.69, 2.89, 3.12, 3.36,
              3.62, 3.9, 4.2, 4.52)
# (RECHECK2 P3, 11 Dec) ActiveSkills engulfed_in_darkness (the installed 1.0 files, 27312575): the explosion "leaves
# behind a Remnant that grants 3 Darkness when collected" (was poe2db's 5: an OVERCOUNT)
REMNANT_DARKNESS = 3.0
IMPALE_DARKNESS = 1.0
SHADE_LIFE = 327
FIELDS = ["enemySkillTime", "EvadeChance", "EffectiveBlockChance", "EffectiveProjectileBlockChance", "LedgerImpaleChance", "LedgerBaseMultiplier",
          "AverageHit", "MainHand.AverageHit", "Speed", "HitChance"]


def _group(build: Any, name: str) -> dict | None:
    """The first enabled group holding the gem `name`; not one whose off hand refuses it (MECHR67, D114: Duplicity with a
    focus, a tower shield or an empty off hand can't be used at all: bridge offHandRefused)."""
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False
              and not any(s.get("name") == name and s.get("offHandRefused") for s in g.get("skills") or [])]
    return next((g for g in groups for gem in g.get("gems") or []
                 if gem.get("name") == name and gem.get("enabled", True)), None)


def boss_hit_rate(stats: dict) -> tuple[float, float, str]:
    """(boss Hits a second that would land on you, every boss Hit a second, how): the "when hit" cadence, no dodge."""
    from builder.search import boss_hits, bosses

    every = bosses.benefit_skill_time(stats)
    if every <= 0:
        return 0.0, 0.0, "no boss cadence read"
    land = boss_hits.land_share(stats)
    return (land / every, 1 / every,
            f"{bosses.of(stats).name} hits every {every:.2f} s (the 'when hit' cadence), {land:.0%} landing after your "
            f"evade and block (red-flash hits always), none dodged: you stand in the attack for the Shade to take it")


def duplicity_rate(build: Any, stats: dict) -> tuple[float, dict]:
    """(Duplicity triggers a second, details) for the build's enabled Duplicity group; 0 without one.
    details: 'pressed', 'hits', 'all_hits', 'how', 'group'."""
    from builder.search import conditions, models

    group = _group(build, DUPLICITY)
    if group is None:
        return 0.0, {}
    row = next((r for r in build.call("useRates", indices=[group["index"]])["rates"]
                if str(r.get("name") or "").startswith(DUPLICITY)), None)
    pressed, why, _ = (conditions.skill_use_rate(row, models.press_choices(build)) if row
                       else (0.0, "no rate read", True))
    hits, all_hits, how = boss_hit_rate(stats)
    rate = min(pressed, hits)
    return rate, {"pressed": pressed, "press_how": why, "hits": hits, "all_hits": all_hits, "how": how,
                  "group": group, "speed": models.number((row or {}).get("speed"))}


def gem_level(build: Any, name: str = DUPLICITY) -> float:
    """(GEMR38) Duplicity's gem level (GEMR39: or another gem's, `name`): PoB's (activeSkills gemLevel, +level lines
    applied), else the socketed gem's; 0 unread."""
    from builder.search import models

    try:
        rows = build.call("activeSkills")["skills"]
        level = max((models.number(r.get("gemLevel")) for r in rows if r.get("name") == name), default=0.0)
    except Exception:  # (a stand-in build)
        level = 0.0
    if level > 0:
        return level
    group = _group(build, name) if hasattr(build, "call") else None
    try:
        return max((models.number(g.get("level")) for g in (group or {}).get("gems") or []
                    if g.get("name") == name), default=0.0)
    except Exception:
        return 0.0


def retaliation_pct(level: float) -> tuple[float, str]:
    """(GEMR38, FIXUP10 (3)) (the Shade's retaliation %, how) at Duplicity's gem level: the 1.0 baseMultiplier; none
    read: the level-9 card's 125%."""
    if not level or level <= 0:
        return RETALIATION_PCT, "125%, the level-9 card's (no gem level read)"
    lvl = min(max(int(round(level)), 1), len(DUPLICITY_MULT))
    pct = DUPLICITY_MULT[lvl - 1] * 100
    return pct, f"{pct:g}% at gem level {lvl} (its 1.0 baseMultiplier)"


def engulf_pct(level: float) -> tuple[float, str]:
    """(GEMR39) (Duplicity's Grasp of Darkness explosion %, how) at Duplicity's gem level (GRASP_MULT); none read: 94%."""
    if not level or level <= 0:
        return ENGULF_PCT, f"{ENGULF_PCT:g}% (no gem level read)"
    lvl = min(max(int(round(level)), 1), len(GRASP_MULT))
    pct = GRASP_MULT[lvl - 1] * 100
    return pct, f"{pct:g}% at gem level {lvl} (Grasp of Darkness's 1.0 baseMultiplier)"


def retaliation(hit: float, own_pct: float, rate: float, pct: float = RETALIATION_PCT) -> float:
    """(R65-18) DPS of Duplicity's Shade retaliating once a trigger at `pct` (its gem level's, retaliation_pct) against
    the main skill's own damage effectiveness (`own_pct`, %); 0 without a yardstick."""
    return rate * hit * pct / own_pct if own_pct > 0 and rate > 0 else 0.0


def idle_play(d: dict, main_name: str, ambush: float, darkness: float, conceal: bool, retaliate: float = 0.0,
              pct_how: str = "125%") -> str:
    """(PREVIEW6; the manager, 26 Nov 06:32) The play line for a Duplicity the build holds but never presses (the search
    tried its press rates and kept 0): why, with the without / with numbers. `ambush` = the average more damage the main
    skill would get from Ambushes with Duplicity pressed on each of the boss's landing Hits (stealth.ambush_more);
    each press takes 1 / its speed from the main skill (as the press model charges it)."""
    rate, speed = d.get("hits", 0.0), d.get("speed", 0.0)
    busy = min(1.0, rate / speed) if speed > 0 else 1.0
    net = (1 + ambush + retaliate) * (1 - busy) - 1
    lead = ("Don't press Duplicity here: the search tried it and kept 0 presses" if net <= 0 else
            "Duplicity isn't pressed in this build (no press rate chosen for it), though pressing it would pay")
    return (f"{lead}. Without it: {main_name} as it is "
            f"(+0%). With it pressed on each of the boss's landing Hits ({rate:.3f}/s): Ambushes add {ambush:+.1%} to "
            f"{main_name} ({darkness:.3g} Darkness an Ambush{'' if conceal else ', no Conceal on it'}; its Shade is taken "
            f"to die to the Hit, so no Shade repeats) and its Shade's retaliation {retaliate:+.1%} ({pct_how}, R65-18's "
            f"reading, MEDIUM-LOW), but the presses take {busy:.0%} of the time ({1 / speed if speed > 0 else 0:.2f} s "
            f"each, the weapon's attack time: Duplicity's own use time isn't published, LOW): {net:+.1%} in all{ASTERISK}")


def duplicity_note(rate: float, d: dict) -> dict:
    if not d:
        return {}
    if rate <= 0:
        basis = (f"Duplicity is in the build, but it triggers only when pressed and then Hit: pressed {d['pressed']:.3f}/s "
                 f"({d['press_how']}); boss hits landing {d['hits']:.3f}/s ({d['how']}): 0")
    else:
        basis = (f"pressed {d['pressed']:.3f}/s ({d['press_how']}) and triggered by the boss's next landing Hit "
                 f"({d['hits']:.3f}/s: {d['how']}): {rate:.3f} triggers a second, each Engulfing the boss (6 s) and "
                 f"putting you in Stealth (LOW: no wait between the press and the Hit; the Heavy Stun clause not counted, "
                 f"an OVERCOUNT where the Hit Heavy Stuns you; its attack damage counted as its Shade's retaliation in skills.py). Rows: every boss hit "
                 f"{min(d['pressed'], d['all_hits']):.3f}/s; a wait of half the boss's cadence a trigger")
    return {"label": f"Duplicity's triggers{ASTERISK}", "value": round(rate, 3), "confidence": "LOW",
            "basis": basis + ASTERISK,
            "play": (f"Press Duplicity as the boss winds up an attack and stand in it: the Shade takes the Hit, you "
                     f"reappear behind the boss in Stealth. Without it: no Duplicity Stealth{ASTERISK}")}


def engulf_uptime(main_name: str, duplicity: float, uses: float = 0.0) -> tuple[float, str]:
    """(share of the fight the boss is Engulfed, how): Blade of Night as the main skill Engulfs on every hit (1);
    else Duplicity's triggers, 6 s each. (NEWS1, RESEARCH101 R101-34) Shadow Extraction as the main skill CONSUMES each
    Engulf with its next hit (one Backstab): one consumer per Engulf, and the play picks the Backstab (177% against the
    explosion's 94-145%), so only the Engulfs beyond its uses (`uses` a second) stay on the boss for an Immobilise."""
    if main_name == BLADE_OF_NIGHT:
        return 1.0, "Blade of Night Engulfs on every hit"
    if main_name == SHADOW_EXTRACTION:
        left = max(0.0, duplicity - max(0.0, uses))
        if left <= 0:
            return 0.0, ""
        return min(1.0, left * ENGULF_SECONDS), (f"Duplicity's {left:.3f} triggers/s left over from Shadow Extraction's "
                                                 f"{uses:.3f} uses/s (each use consumes one: R101-34) x 6 s")
    if duplicity > 0:
        return min(1.0, duplicity * ENGULF_SECONDS), f"Duplicity's {duplicity:.3f} triggers/s x 6 s"
    return 0.0, ""


def side_impales(build: Any) -> float:
    """(MECHR64) The Impales a second the build's other skills put on the boss (vortex.impale_inflow); 0 where a build
    can't be read (a stand-in)."""
    from builder.preview.vortex import impale_inflow

    try:
        return max(0.0, impale_inflow(build)[0])
    except Exception:  # noqa: BLE001
        return 0.0


def darkness_gain(stats: dict, main_name: str, duplicity: float, explosions: float,
                  side: float = 0.0) -> tuple[float, str]:
    """(Darkness gained a second, how) from Engulf: each explosion's Remnant (+3, collected: LOW) and each Impale on an
    Engulfed boss (+1; one Impale a hit at the main skill's Impale chance; MECHR64, an UNDERCOUNT: and `side`, the build's
    other skills' Impales a second, side_impales)."""
    from builder.search import models

    uptime, how = engulf_uptime(main_name, duplicity, models.number(models.at_main_share(stats).get("Speed")))
    if uptime <= 0:
        return 0.0, ""
    hits = models.number(models.at_main_share(stats).get("Speed")) * models.hit_fraction(stats)
    impales = (hits * min(models.number(stats.get("LedgerImpaleChance")), 100.0) / 100 + max(0.0, side)) * uptime
    gain = explosions * REMNANT_DARKNESS + impales * IMPALE_DARKNESS
    parts = []
    if explosions > 0:
        parts.append(f"{explosions:.3f} Engulf explosions/s x {REMNANT_DARKNESS:g} (their Remnants, taken as collected: LOW)")
    if impales > 0:
        parts.append(f"{impales:.3f} Impales/s on the Engulfed boss x 1 ({how}, {uptime:.0%} Engulfed)")
    return gain, "; ".join(parts)


def engulf_explosions(stats: dict, main_name: str, duplicity: float) -> tuple[float, str]:
    """(Engulf explosions a second, how): the build's own Immobilises while the boss is Engulfed."""
    from builder.search import models
    from builder.preview.skills import IMMOBILISE

    uptime, how = engulf_uptime(main_name, duplicity, models.number(models.at_main_share(stats).get("Speed")))
    if uptime <= 0:
        return 0.0, ""
    rate, why = models.immobilise_rate(stats, IMMOBILISE)
    return rate * uptime, f"{why or 'no Immobilise'} while Engulfed ({how}, {uptime:.0%})"


# (NEWS1, RESEARCH101 R101-17) Engulfed in Darkness applications on the boss a second, from the build's own sources, for
# Shadow Extraction's Backstab (its hit consumes the debuff). Sources: Blade of Night (every hit), Duplicity (each trigger)
# (R101-17, poe2db 1.0 pages) and Null Trap (its card's "Engulf in Darkness 145%" block, poe2db 1.0, read 8 Dec,
# provisional: a third source R101-17 didn't list; how it applies, UNVERIFIED: taken as once a throw). No source: 0.
NULL_TRAP = "Null Trap"
ENGULF_SIDE_SKILLS = (BLADE_OF_NIGHT, NULL_TRAP)


# (MECHR16; real PoB POE2T31242, the 1.0 overlay game-27434897) PoB gives Null Trap's own rows (the Throw and the trap's
# hit) Speed 0 and no Cooldown on a Dagger skeleton, so conditions.skill_use_rate read 0 throws and Shadow Extraction's
# Backstabs counted no Null Trap Engulf (an UNDERCOUNT). Its triggered Grasp of Darkness row in the same group carries the
# throw's cooldown (5.016 s with the build's recovery; Speed 0.199 = 1 / 5.016): the throws are read there, on cooldown
# as every cooldown skill is (skill_use_rate). Null Trap's own row first when it has a rate.
def null_trap_rate(build: Any, group: dict, asked: bool = False) -> tuple[float, str]:
    """(Null Trap throws a second, why) from its group's rows: its own row's rate, else its Grasp of Darkness row's
    cooldown (the Engulf it triggers once a throw), else 0. (MECHR64, A67-544) Where a Shadow Extraction main's own model
    pays the throws (null_trap_unpaid), the throws it makes; `asked`: what the trap could be thrown, whoever pays."""
    from builder.search import conditions, models

    if not asked and (paid := getattr(build, THROWS, None)) is not None:
        return paid, "the throws Shadow Extraction's own model makes and charges"
    choices = models.press_choices(build)
    rows = []
    for k, skill in enumerate(group.get("skills") or [], start=1):
        if skill.get("name") in (NULL_TRAP, GRASP_NAME):
            rows += [(skill.get("name"), r) for r in
                     build.call("useRates", indices=[group["index"]], actives=[k]).get("rates") or []]
    if not rows:  # (a group listing no skills: its calculated row, as before)
        rows = [(NULL_TRAP, r) for r in build.call("useRates", indices=[group["index"]]).get("rates") or []
                if str(r.get("name") or "").startswith(NULL_TRAP)]
    for name, row in sorted(rows, key=lambda nr: nr[0] != NULL_TRAP):
        rate, why, _ = conditions.skill_use_rate(row, choices)
        if rate > 0:
            return rate, (why if name == NULL_TRAP else f"{why}, read off its Grasp of Darkness row: Null Trap's own "
                          f"row has no rate in PoB (LOW)")
    return 0.0, "no rate read: 0"


GRASP_NAME = "Grasp of Darkness"
NULL_TRAP_THROW = "NullTrapThrowPlayer"  # (the skill you press; NullTrapPlayer is the trap it throws, which costs nothing)
# (MECHR65, A67-551, an UNDERCOUNT that also never came to rest) The Mana now is weighed: Assumptions.mana_cap publishes what
# the main has left for its uses, the throws' own Mana put back, and a use's cost (MANA_PAY), so both choices are read from
# the same state: Shadow Extraction at the uses each one leaves it in time AND in Mana (extraction_paid), the higher taken.
# The uses weighed are those it has TIME for (extraction_asked): the model's own `uses` hold the last pass's Mana cut
# already, so either choice read as paid in full, and at 60% less Mana Regeneration the trap was thrown for 11.2 DPS where
# not throwing it gives 15.9 (real PoB POE2T37259 / 37261). LOW: the starting Mana pool isn't in it (the cap spreads it
# over the fight).
MANA_PAY = "null_trap_mana_pay"  # (the build attribute: (Mana a second for the main without the throws, Mana a use))


def extraction_paid(build: Any, uses: float, throw_mana: float = 0.0) -> float:
    """(MANA_PAY's note) The share of `uses` a second the Mana left after `throw_mana` a second of throws pays; 1 unread."""
    income, each = getattr(build, MANA_PAY, None) or (0.0, 0.0)
    if uses <= 0 or each <= 0:
        return 1.0
    return max(0.0, min(1.0, (income - max(throw_mana, 0.0)) / (each * uses)))


TIME_SHARE = "_main_time_share"  # (the stats key: assumptions.main_time_share without the cost cut)


def extraction_asked(build: Any, stats: dict, uses: float) -> float:
    """(MANA_PAY's note) The uses a second Shadow Extraction has time for, before its Mana cuts them; `uses` (what the model
    counts, the cut in it) where no Mana was read (extraction_paid weighs none then) or no time share came with the stats."""
    share = stats.get(TIME_SHARE)
    if share is None or not (getattr(build, MANA_PAY, None) or (0.0, 0.0))[1] > 0:
        return uses
    return max(float(stats.get("Speed") or 0.0) * float(share), uses)


THROWS = "null_trap_throws"  # (the build attribute: the throws a second a Shadow Extraction main's model makes and pays, 0
# where they cost more than they give; None: it pays none, the group is somebody else's. Set each pass by skills.skill_model)


# (MECHR64; AUDIT108 A67-544, an OVERCOUNT; real PoB POE2T32179 / 37138) A Null Trap OUTSIDE Full DPS Engulfed the boss for a
# Shadow Extraction main at a throw every 5 s, at no time and no Mana: 93.7 DPS against 47.4 with the group off. The press
# model charges a pressed group in Full DPS alone (press_charge's note), so every choice the search makes at rest saw the
# Engulfs free (which of the two to tick among them: ticked, the same throws cost 17% of the time); its kept-up round
# (Search.upkeep_round) charged the time afterwards, by the trap's row (0.77 s) and not the throw's (0.85 s), and never the
# Mana. Now the model that reads the Engulfs pays for them: each throw's time off the main skill, its Mana through
# press_charge (assumptions.side_mana_spend, the throw's own cost), or no throw at all where the time costs the main
# skill more than the Backstabs and explosions give (skills.null_trap_worth, the Mana weighed: MANA_PAY's note). Not thrown, it says nothing to press_charge: ticking the group is
# then the search's own trial (Search.include_in_full_dps), the trap's damage for its time as any other skill's.
# Another main's readers of the trap (skills.engulf_side_model, a side Shadow Extraction, the Ambush's Darkness) still
# leave the charge to the kept-up round, as it does for the other cooldown skills it finds used outside Full DPS.
def set_throws(build: Any, throws: float | None) -> None:
    """(MECHR64) THROWS on the build, read by null_trap_rate; the readers that run before the model see the last pass's."""
    try:
        setattr(build, THROWS, throws)
    except AttributeError:  # (a stand-in build)
        pass


def throw_mana(build: Any, group: dict | None) -> float:
    """(MECHR65) Mana a second the throws PAID last pass cost (THROWS x the throw's own cost), 0 with none."""
    throws = getattr(build, THROWS, None)
    if group is None or not throws:
        return 0.0
    return float(throws) * throw_cost(build, group)


def throw_cost(build: Any, group: dict) -> float:
    """(MECHR65) Mana one throw of the build's Null Trap costs (its throw row's; the trap's own is 0)."""
    at = next((k for k, s in enumerate(group.get("skills") or [], start=1) if s.get("id") == NULL_TRAP_THROW), None)
    row = (build.call("useRates", indices=[group["index"]], actives=[at]).get("rates") or [{}])[0] if at else {}
    return max(float(row.get("manaCost") or 0.0), 0.0)


def null_trap_unpaid(build: Any) -> tuple[dict | None, float, float]:
    """(the build's Null Trap group whose throws are yours and that nobody else charges, its throws a second, the seconds
    each takes); (None, 0, 0) without one: none in the build, in Full DPS (the press model charges it), or thrown by a
    totem or a meta skill (no press of yours)."""
    from builder.search import assumptions, models, press_charge

    group = _group(build, NULL_TRAP) if press_charge.PRESS_CHARGE else None
    gems = getattr(getattr(build, "ctx", None), "gems", None)
    if group is None or not gems or group.get("index") == build.call("groups").get("mainSocketGroup"):
        return None, 0.0, 0.0
    if not assumptions.pressed_group({**group, "enabled": True, "fullDPS": True, "fromItem": False}, gems):
        return None, 0.0, 0.0
    full = getattr(getattr(build, "objective", None), "full", False)
    if group.get("fullDPS") and models.ledger_charges_presses(full):
        return None, 0.0, 0.0
    at = next((k for k, s in enumerate(group.get("skills") or [], start=1) if s.get("id") == NULL_TRAP_THROW), None)
    row = (build.call("useRates", indices=[group["index"]], actives=[at]).get("rates") or [{}])[0] if at else {}
    return group, null_trap_rate(build, group, asked=True)[0], models.press_action(row)


def engulf_applications(build: Any, stats: dict, main_name: str) -> tuple[float, list[str]]:
    """(Engulf applications on the boss a second, how): each side skill's own use rate (conditions.skill_use_rate:
    its cooldown, the press model) plus Duplicity's triggers; the main skill itself is never counted here."""
    from builder.search import conditions, models

    total, parts = 0.0, []
    for name in ENGULF_SIDE_SKILLS:
        if name == main_name:
            continue
        group = _group(build, name)
        if group is None:
            continue
        if name == NULL_TRAP:  # (MECHR16: its own row has no speed or cooldown in PoB: null_trap_rate)
            rate, why = null_trap_rate(build, group)
            total += rate
            parts.append(f"{name} {rate:.3f}/s ({why})")
            continue
        row = next((r for r in build.call("useRates", indices=[group["index"]])["rates"]
                    if str(r.get("name") or "").startswith(name)), None)
        rate, why, _ = (conditions.skill_use_rate(row, models.press_choices(build)) if row
                        else (0.0, "no rate read", True))
        total += rate
        parts.append(f"{name} {rate:.3f}/s ({why})")
    if main_name != DUPLICITY and _group(build, DUPLICITY) is not None:
        baited, _ = duplicity_rate(build, {**build.call("stats", fields=FIELDS), **stats})
        total += baited
        parts.append(f"Duplicity {baited:.3f}/s (pressed into the boss's landing Hits)")
    return total, parts
